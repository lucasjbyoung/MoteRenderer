"""Send real document events to a specific, unmodified Mote.app on a Mac desktop."""
from pathlib import Path
import plistlib
import runpy
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]


def check(app, work):
    action = app/"Contents/PlugIns/Inspect.appex"
    identity = plistlib.loads((action/"Contents/Info.plist").read_bytes())["CFBundleIdentifier"]
    subprocess.run(["codesign","--verify","--deep","--strict",app],check=True)
    sender = work/"Sender.app"
    binary = sender/"Contents/MacOS/Sender"
    binary.parent.mkdir(parents=True)
    files = sender/"Contents/Resources"
    files.mkdir()
    settings = dict(CFBundleExecutable="Sender",CFBundlePackageType="APPL",LSUIElement=True,
                    CFBundleIdentifier="com.moterenderer.Mote.TestSender",CFBundleVersion="1")
    (sender/"Contents/Info.plist").write_bytes(plistlib.dumps(settings))
    runpy.run_path(str(ROOT/"fixtures/spiral.py"))["generate"](work)
    for ext in ("ply","stl"):
        shutil.copyfile(work/("Spiral."+ext),files/("Spiral #1."+ext))
    subprocess.run(["swiftc","-swift-version","5","-parse-as-library","-application-extension",
                    ROOT/"app/InspectionIdentity.swift",ROOT/"app/action/Handoff.swift",
                    ROOT/"tests/finder_sender.swift","-o",binary],check=True)
    subprocess.run(["codesign","-fs","-","--entitlements",ROOT/"app/action/Inspect.entitlements",sender],check=True)
    out, err = work/"stdout",work/"stderr"
    args = ["/usr/bin/open","-n","-W","-a",app,"--stdout",out,"--stderr",err,
            "--env","MOTE_APP_CHECKS="+str(work),"--args","--app-test","--finder-handoff",ROOT/"fixtures/studio.mote"]
    with subprocess.Popen(args) as process:
        try:
            for ext in ("ply","stl"):
                deadline = time.monotonic()+45
                while not (work/("ready-"+ext)).exists():
                    assert process.poll() is None and time.monotonic() < deadline, "App not ready for "+ext
                    time.sleep(.05)
                start = time.monotonic()
                subprocess.run([binary,action,identity,ext],check=True,timeout=20)
                print(ext, "sender process through open callback %.2f ms" % ((time.monotonic()-start)*1000))
            assert process.wait(timeout=40) == 0
            log = out.read_text()
            for ext in ("ply","stl"):
                assert f"Sandbox handoff {ext} import and cancel PASS" in log
                assert (files/("Spiral #1."+ext)).read_bytes() == (work/("Spiral."+ext)).read_bytes()
            assert "Mote app PASS" in log
            print(log,end="")
        except Exception:
            for path in (out,err):
                if path.exists():
                    print(path.read_text()[-1000:],file=sys.stderr)
            raise


if __name__ == "__main__":
    bundle = Path(sys.argv[1] if len(sys.argv)>1 else ROOT/"build/Mote.app").resolve(strict=True)
    with tempfile.TemporaryDirectory(prefix="mote-app-",dir=ROOT/"build") as folder:
        check(bundle,Path(folder))
