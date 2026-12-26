"""Stage a relocatable arm64 baseline, never sign for distribution or publish."""
import argparse
import base64
import hashlib
import os
from pathlib import Path
import plistlib
import re
import shutil
import subprocess
import tempfile
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT/"build"/"updates"
VERSION = "2.11.1"
DIGEST = "d1ab0b72bb04127d1bc3c530a65521a69399149c772d18937e4b5a18a73ade98"


def run(*args,**options):
    subprocess.run(args,check=True,**options)


def unpack(destination,fetch=False):
    archive = BUILD/f"Sparkle-{VERSION}.tar.xz"
    if not archive.exists() and fetch:
        url = f"https://github.com/sparkle-project/Sparkle/releases/download/{VERSION}/{archive.name}"
        with tempfile.NamedTemporaryFile(dir=BUILD) as tmp:
            run("curl","--proto","=https","--proto-redir","=https","-fsSL",url,"-o",tmp.name)
            if hashlib.sha256(Path(tmp.name).read_bytes()).hexdigest()!=DIGEST:
                raise ValueError("Unexpected Sparkle download")
            shutil.copyfile(tmp.name,archive)
    if not archive.is_file() or hashlib.sha256(archive.read_bytes()).hexdigest()!=DIGEST:
        raise ValueError("Missing or invalid Sparkle archive. Pass --fetch to download a missing archive.")
    destination.mkdir()
    run("tar","xf",archive,"-C",destination)
    run("codesign","--verify","--deep","--strict",destination/"Sparkle.framework")


def minimum_os(app):
    output = subprocess.check_output(["vtool","-arch","arm64","-show-build",app/"Contents/MacOS/Mote"],text=True)
    version, = re.findall(r"^\s*minos\s+([0-9]+(?:\.[0-9]+){1,2})\s*$",output,re.M)
    def components(value):
        parts = tuple(map(int,value.split(".")))
        return parts+(0,)*(3-len(parts))
    if components(version)<(15,0,0):
        raise ValueError("The current Metal compiler options require macOS 15 or newer")
    requested = os.environ.get("MACOSX_DEPLOYMENT_TARGET")
    if requested and components(version)!=components(requested):
        raise ValueError(f"Requested macOS {requested}, but the arm64 executable targets {version}")
    return version


def build(work,checks=False,fetch=False,upgrade=False):
    """No ambient SDK detection, cached objects, optional PBR or Homebrew dependencies."""
    run("make","check-guide",cwd=ROOT)
    sdk = work/"sdk"
    unpack(sdk,fetch)
    source = work/"source"
    source.mkdir()
    manual = Path("output/pdf/Mote-User-Guide.pdf")
    (source/manual).parent.mkdir(parents=True)
    shutil.copyfile(ROOT/manual,source/manual)
    for directory in ("app","src","fixtures","blender"):
        shutil.copytree(ROOT/directory,source/directory,ignore=shutil.ignore_patterns("__pycache__",".DS_Store"))
    # Use only verified parser sources in the isolated build. Never copy objects.
    if fetch:
        run("python3","tools/fetch_ufbx.py",cwd=ROOT)
    for name in ("Makefile","LICENSE","LICENSES/ufbx.txt","tools/fetch_ufbx.py",
                 "build/ufbx/ufbx.c","build/ufbx/ufbx.h"):
        (source/name).parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(ROOT/name,source/name)
    # Resolve -F from the private build tree, even if the checkout contains spaces.
    flags = "-DMOTE_SPARKLE -F ../sdk -framework Sparkle -Xlinker -rpath -Xlinker @executable_path/../Frameworks"
    if checks:
        flags += " -DMOTE_UPDATE_CHECKS"
    if upgrade:
        shutil.copyfile(ROOT/"tests/PrivateUpgrade.swift",source/"app/PrivateUpgrade.swift")
        flags += " -DMOTE_PRIVATE_UPGRADE"
    run("make","-j5","app","HAVE_EXR=no","UPDATE_FLAGS="+flags,cwd=source)
    return source/"build/Mote.app",sdk


def validate(feed,public_key,version,number,checks=False):
    parsed = urlsplit(feed)
    if (parsed.scheme!="https" or not parsed.hostname or parsed.username or parsed.password
            or parsed.query or parsed.fragment or not parsed.path.endswith(".xml")):
        if not checks or not re.fullmatch(r"http://127\.0\.0\.1:[0-9]+/appcast\.xml",feed):
            raise ValueError("Expected an HTTPS XML appcast URL")
    if len(base64.b64decode(public_key,validate=True))!=32:
        raise ValueError("Expected a 32-byte base64 Sparkle public key")
    if not re.fullmatch(r"\d+\.\d+\.\d+(-beta\.[1-9]\d*)?",version) or not 1<=number<=2147483647:
        raise ValueError("Expected a semantic version and positive build number")


def stage(app,sdk,out,feed,public_key,version,number,checks=False):
    validate(feed,public_key,version,number,checks)
    if out.exists() or out.suffix!=".app":
        raise ValueError("Use a new .app output path")
    shutil.copytree(app,out,symlinks=True)
    contents = out/"Contents"
    info = contents/"Info.plist"
    settings = plistlib.loads(info.read_bytes())
    settings["LSMinimumSystemVersion"] = minimum_os(out)
    print("App deployment target",settings["LSMinimumSystemVersion"])
    if checks:
        settings["CFBundleIdentifier"] += ".Rehearsal"
    settings.update(CFBundleVersion=str(number),CFBundleShortVersionString=version,
                    SUFeedURL=feed,SUPublicEDKey=public_key,SUEnableAutomaticChecks=False,
                    SUAutomaticallyUpdate=False,SUAllowsAutomaticUpdates=True,
                    SURequireSignedFeed=True,SUVerifyUpdateBeforeExtraction=True,SURequireFeedBundleIdentifier=True,
                    SUSendProfileInfo=False,MoteBundledAdapter=True)
    info.write_bytes(plistlib.dumps(settings))
    resources = contents/"Resources"
    run("cmp",ROOT/"output/pdf/Mote-User-Guide.pdf",resources/"Mote-User-Guide.pdf")
    adapter = resources/"Blender"
    adapter.mkdir()
    shutil.copyfile(ROOT/"blender/mote_engine.py",adapter/"mote_engine.py")
    shutil.copyfile(ROOT/"LICENSES/GPL-3.0-or-later.txt",adapter/"GPL-3.0-or-later.txt")
    shutil.copyfile(sdk/"LICENSE",resources/"Sparkle-LICENSE.txt")
    shutil.copytree(sdk/"Sparkle.framework",contents/"Frameworks/Sparkle.framework",symlinks=True)
    run("codesign","--force","-s","-",out)
    run("codesign","--verify","--deep","--strict",out)
    binary = contents/"MacOS/Mote"
    run("lipo","-verify_arch","arm64",binary)
    libraries = subprocess.check_output(["otool","-L",binary],text=True).splitlines()[1:]
    if any(not entry.strip().startswith(("/usr/lib/","/System/Library/","@rpath/Sparkle.framework/",
                                         "@rpath/libswift")) for entry in libraries):
        raise ValueError("Unexpected linked library. Inspect otool -L.")
    print("Ad hoc staging only",out)


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch",action="store_true")
    parser.add_argument("--feed",required=True)
    parser.add_argument("--public-key",required=True)
    parser.add_argument("--version",required=True)
    parser.add_argument("--build",required=True,type=int)
    parser.add_argument("--output",required=True,type=Path)
    args = parser.parse_args()
    validate(args.feed,args.public_key,args.version,args.build)
    BUILD.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=BUILD) as folder:
        app,sdk = build(Path(folder),fetch=args.fetch)
        stage(app,sdk,args.output,args.feed,args.public_key,args.version,args.build)
