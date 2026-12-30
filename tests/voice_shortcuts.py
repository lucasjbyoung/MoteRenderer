"""Exercise the two packaged App Shortcuts in an isolated, fresh Mac process."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

from presets import ROOT, STUDIO, server

sys.path.insert(0, str(ROOT))
from tools.app_intents import verify


def launch(app, work, *options):
    stdout, stderr = work/"stdout", work/"stderr"
    stdout.unlink(missing_ok=True)
    stderr.unlink(missing_ok=True)
    start = time.monotonic()
    subprocess.run(["/usr/bin/open", "-n", "-g", "-W", "-a", app, "--stdout", stdout, "--stderr", stderr,
                    "--env", f"MOTE_APP_CHECKS={work}", "--args", "--app-test", "--shortcuts", "--voice",
                    *options], check=True, timeout=90)
    log = stdout.read_text()
    print("\n".join(line for line in log.splitlines() if line.startswith(
        ("Voice ", "App check failed", "Mote shortcuts"))))
    print(f"Through exit {(time.monotonic()-start)*1000:.2f} ms")
    assert "Mote shortcuts PASS" in log and "WINDOW" not in log, log[-900:] + stderr.read_text()[-600:]
    return log


def run(app, work):
    verify(app)
    catalog = json.loads((app/"Contents/Resources/Metadata.appintents/extract.actionsdata").read_bytes())
    # The metadata processor accepts unknown symbol names. Resolve the actual
    # exported icons in AppKit so an empty tile cannot pass the packaging check.
    symbols = [tile["systemImageName"] for tile in catalog["autoShortcuts"]]
    subprocess.run(["swift", "-e", """
        import AppKit
        for name in CommandLine.arguments.dropFirst() {
            guard NSImage(systemSymbolName:name, accessibilityDescription:nil) != nil else {
                print("Missing App Shortcut icon", name)
                exit(1)
            }
            print("App Shortcut icon", name, "PASS")
        }
        """, *symbols], check=True, timeout=30)
    cli = ROOT/"build/mote-render"
    drift = app/"Contents/Resources/Examples/Drift.mote"
    saved = json.loads(drift.read_bytes())
    # Freeze an explicit fractional pose, then remove the original. The user's
    # own scene directory, app settings and Shortcuts library stay untouched.
    saved["animation"]["frame"] = 22.5
    scene = work/"Drift.mote"
    scene.write_text(json.dumps(saved, separators=(",", ":")))
    shutil.copyfile(STUDIO, work/"Studio.mote")
    assert launch(app, work).count("Voice rejected") == 5
    library = work/"App Shortcuts"
    assert library.stat().st_mode & 0o077 == 0
    assert sorted(p.name for p in library.iterdir()) == ["Allow Status", "Favourite.plist"]
    scene.unlink()
    (work/"Studio.mote").unlink()
    assert launch(app, work, "--restart").count("Voice rejected") == 2
    assert not list(library.iterdir())
    assert (work/"drift.png").read_bytes() == (work/"restart.png").read_bytes()
    assert (work/"drift.rgba").read_bytes() == (work/"restart.rgba").read_bytes()

    with server(work, "--scene", STUDIO, "--scene", drift) as mcp:
        for name, source, width, height in [("small", STUDIO, 160, 120), ("drift", drift, 512, 288)]:
            settings = dict(scene=source.stem, preset="Draft", format="all", aovs="none")
            flags = []
            if name == "drift":
                settings.update(width=width, height=height, time=22.5)
                flags = ["--width", str(width), "--height", str(height), "--time", "22.5"]
            out = work/(name+"-cli")
            subprocess.run([cli, "render", source, "--preset", "Draft", "--aovs", "none",
                            "--format", "all", *flags, "--output", out], check=True, stdout=subprocess.DEVNULL)
            job = mcp.call("render", **settings)["job"]
            assert mcp.wait(job)["state"] == "complete"
            assert (work/f"{name}.rgba").stat().st_size == width * height * 16
            for ext in ("rgba", "png"):
                expected = (out/f"frame.{ext}").read_bytes()
                assert (work/f"{name}.{ext}").read_bytes() == expected == mcp.read(job, ext), (name, ext)
    print("App Shortcuts, CLI and MCP linear and PNG replay PASS")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--bundle", type=Path, default=ROOT/"build/Mote.app")
    with tempfile.TemporaryDirectory(prefix="mote-app-voice-") as scratch:
        run(parser.parse_args().bundle.resolve(), Path(scratch))
