"""Stage the private OpenUSD reader in a copy of the local development app."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

SYSTEM = ("/usr/lib/", "/System/Library/")
LIBRARY = re.compile(r"(libusd_\w+|libtbb\.12|libosdCPU\.3\.7\.0)\.dylib")


def run(*args):
    return subprocess.check_output(args, text=True)


def deps(binary):
    names = [line.strip().split(" (compatibility version")[0]
             for line in run("otool", "-L", binary).splitlines()[1:]]
    if binary.suffix == ".dylib":
        if Path(names.pop(0)).name != binary.name:
            raise ValueError(f"Unexpected library ID for {binary}")
    return [path for path in names if not path.startswith(SYSTEM)]


def rpaths(binary):
    return re.findall(r"cmd LC_RPATH\n\s*cmdsize \d+\n\s*path (.*) \(offset", run("otool", "-l", binary))


def stage_code(prefix, contents, helper):
    libs = prefix / "lib"
    frameworks = contents / "Frameworks"
    frameworks.mkdir()
    reader = contents / "MacOS" / helper.name
    shutil.copy2(helper, reader)
    pending, included = [reader], set()
    while pending:
        binary = pending.pop()
        options = [] if binary == reader else ["-id", "@rpath/" + binary.name]
        for path in rpaths(binary):
            options.extend(["-delete_rpath", path])
        for original in deps(binary):
            name = Path(original).name
            if not LIBRARY.fullmatch(name) or original not in ("@rpath/" + name, str(libs / name)):
                raise ValueError(f"Unapproved dependency {original} in {binary}")
            source, dest = libs / name, frameworks / name
            if source.resolve(strict=True).parent != libs:
                raise ValueError(f"Outside portable SDK: {source}")
            if name not in included:
                shutil.copyfile(source, dest)
                dest.chmod(0o755)
                pending.append(dest)
                included.add(name)
            options.extend(["-change", original, "@loader_path/" + os.path.relpath(dest, binary.parent)])
        run("install_name_tool", *options, binary)
        run("codesign", "--force", "-s", "-", binary)
    return included


def stage_data(sdk, contents, included):
    resources = contents / "Resources"
    root = resources / "OpenUSD"
    root.mkdir()
    indices = []
    for lib in sorted(included):
        if not lib.startswith("libusd_"):
            continue
        name = lib[len("libusd_"):-len(".dylib")]
        source = sdk / "install/lib/usd" / name / "resources"
        if not source.is_dir():
            continue
        dest = root / name / "resources"
        index = dest / "plugInfo.json"
        # Only schema data and registration metadata. No imaging plug-ins,
        # Python packages, shader sources, templates or external search roots.
        dest.mkdir(parents=True)
        for schema in source.glob("*.usda"):
            shutil.copyfile(schema, dest / schema.name)
        data = json.loads("\n".join(line for line in (source / index.name).read_text().splitlines()
                                     if not line.lstrip().startswith("#")))
        if set(data) != {"Plugins"}:
            raise ValueError(f"Unexpected plug-in index for {name}")
        for plugin in data["Plugins"]:
            if (plugin["Type"], plugin["Root"], plugin["LibraryPath"], plugin["ResourcePath"]) != (
                    "library", "..", "../../" + lib, "resources"):
                raise ValueError(f"Unexpected plug-in path for {name}")
            plugin["LibraryPath"] = os.path.relpath(contents / "Frameworks" / lib, dest.parent)
        index.write_text(json.dumps(data, indent=2) + "\n")
        indices.append(str(index.relative_to(root)))
    (root / "plugInfo.json").write_text(json.dumps({"Includes": indices}, indent=2) + "\n")
    for project in ("OpenUSD", "OpenSubdiv", "oneTBB"):
        notices = ("LICENSE.txt", "third-party-programs.txt" if project == "oneTBB" else "NOTICE.txt")
        for notice in notices:
            shutil.copyfile(sdk / project / notice, resources / (project + "-" + notice))
    (resources / "OpenUSD-changes.txt").write_text(
        "Mote packages the OpenUSD reader separately. Library install names and plugInfo.json "
        "paths are relocated inside Mote.app. Environment plug-in lookup is disabled. Only required libraries and schema resources "
        "are included. Original licences and notices accompany this file.\n")
    print(len(included), "relocated libraries,", len(indices), "resource indices")


def main(sdk):
    output = Path("build/portable")
    with tempfile.TemporaryDirectory(dir=output) as folder:
        app = Path(folder) / "Mote.app"
        shutil.copytree("build/Mote.app", app)
        contents = app / "Contents"
        included = stage_code(sdk / "install", contents, output / "mote-render-usd")
        stage_data(sdk, contents, included)
        run("codesign", "--force", "-s", "-", app)
        run("codesign", "--verify", "--deep", "--strict", app)
        target = output / app.name
        if target.exists():
            shutil.rmtree(target)
        app.rename(target)


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve(strict=True))
