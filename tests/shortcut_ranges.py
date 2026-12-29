"""Exercise durable Shortcuts jobs in isolated app launches and compare every frame."""
import argparse
import fcntl
import os
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

from presets import ROOT, server

sys.path.insert(0, str(ROOT))
from tools.app_intents import verify


def launch(app, work, *options):
    stdout, stderr = work/"stdout", work/"stderr"
    stdout.unlink(missing_ok=True)
    stderr.unlink(missing_ok=True)
    start = time.monotonic()
    subprocess.run(["/usr/bin/open", "-n", "-g", "-W", "-a", app, "--stdout", stdout, "--stderr", stderr,
                    "--env", f"MOTE_APP_CHECKS={work}", "--args", "--app-test", "--shortcuts", "--ranges",
                    *options], check=True, timeout=90)
    log = stdout.read_text()
    print("\n".join(line for line in log.splitlines() if line.startswith(
        ("Paused", "Rejected", "Leaving active", "Resumed", "Mote shortcuts", "App check failed"))))
    print(f"Background launch through exit {(time.monotonic()-start)*1000:.2f} ms")
    assert "Mote shortcuts PASS" in log and "WINDOW" not in log, stderr.read_text()[-1500:]
    return log


def run(app, work):
    verify(app)
    cli = ROOT/"build/mote-render"
    source = app/"Contents/Resources/Examples/Drift.mote"
    drift = work/"Drift.mote"
    shutil.copyfile(source, drift)
    (work/"Presets").mkdir()
    preset = work/"Presets/daily.motepreset"
    preset.write_bytes(subprocess.check_output([
        cli, "preset", "Dailies", "--preset", "Draft", "--spp", "64", "--width", "256",
        "--height", "144", "--seed-mode", "per_frame", "--hit-order", "stable", "--filter", "tent",
        "--filter-radius", "1100", "--seed", "765", "--aovs", "none", "--format", "all"]))
    output = work/"Output"
    output.mkdir()
    (work/"Link").symlink_to(output, target_is_directory=True)
    locked = work/"Locked"
    locked.mkdir(mode=0o500)
    try:
        initial = launch(app, work)
        assert initial.count("Rejected") == 6 and "Leaving active job" in initial
        assert not list(locked.iterdir())
    finally:
        locked.chmod(0o700)
    job, = (work/"Shortcut Jobs").iterdir()
    folder, = output.iterdir()
    assert folder.name == "Mote-" + job.name
    assert job.stat().st_mode & 0o077 == 0
    assert (job/"scene.mote").read_bytes() == drift.read_bytes()
    assert json.loads((job/"render.motepreset").read_bytes()) == json.loads(preset.read_bytes())
    first = folder/"frame-1/frame.png"
    assert first.read_bytes() == (work/"first.png").read_bytes()
    drift.unlink()
    preset.rename(work/"reference.motepreset")
    owner = os.open(job, os.O_DIRECTORY | os.O_RDONLY)
    try:
        fcntl.flock(owner, fcntl.LOCK_EX | fcntl.LOCK_NB)
        assert "Rejected second owner" in launch(app, work, "--restart", "--another-owner")
    finally:
        os.close(owner)
    resumed = launch(app, work, "--restart")
    assert resumed.count("Rejected") == 3 and "12 complete" in resumed
    assert not drift.exists() and not preset.exists()
    assert sorted(p.name for p in job.iterdir()) == ["job.json"]
    record = json.loads((job/"job.json").read_bytes())
    assert record["state"] == "complete" and 0 < record["reused"] < 12 and record["completed"] == 12
    assert (work/"partial.png").read_bytes() != (work/"complete.png").read_bytes()
    assert (work/"last.rgba").read_bytes() == (folder/"frame-23/frame.rgba").read_bytes()
    ref = work/"reference.motepreset"
    start = time.monotonic()
    subprocess.run([cli, "sequence", source, "--preset", ref, "--start", "1", "--end", "23",
                    "--step", "2", "--retries", "1", "--keep-going", "--output", work/"cli"],
                   check=True, stdout=subprocess.DEVNULL)
    print(f"Cold CLI sequence {(time.monotonic()-start)*1000:.2f} ms")
    subprocess.run([cli, "contact-sheet", work/"cli", "--output", work/"review"], check=True,
                   stdout=subprocess.DEVNULL)
    sheet = (work/"complete.png").read_bytes()
    assert sheet == (work/"review/contact.png").read_bytes()
    with server(work, "--scene", source, "--preset", ref) as mcp:
        start = time.monotonic()
        handle = mcp.call("sequence", scene="Drift", preset="Dailies", start=1, end=23, step=2,
                          retries=1, keep_going=True)["job"]
        assert mcp.wait(handle)["state"] == "complete"
        print(f"MCP through completion {(time.monotonic()-start)*1000:.2f} ms")
        assert mcp.call("contact_sheet", job=handle) == sheet
        for frame in range(1, 24, 2):
            for ext in ("rgba", "png"):
                path = Path(f"frame-{frame}/frame.{ext}")
                expected = (work/"cli"/path).read_bytes()
                assert (folder/path).read_bytes() == expected == mcp.read(handle, ext, frame=frame), path
    print("Shortcuts recovery, CLI and MCP linear films, PNG and contact sheet exact PASS")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--bundle", type=Path, default=ROOT/"build/Mote.app")
    with tempfile.TemporaryDirectory(prefix="mote-app-ranges-") as scratch:
        run(parser.parse_args().bundle.resolve(), Path(scratch))
