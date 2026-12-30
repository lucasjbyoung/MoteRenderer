"""Recover a real 48-frame workflow across pause-on-quit and a lost worker."""
import argparse
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time

from presets import ROOT, server

sys.path.insert(0, str(ROOT))
from tools.app_intents import verify


def launch(app, work, *flags):
    # Own just this subprocess. Never signal another copy, use the artist
    # library or request real notification permission from an automated test.
    command = [app/"Contents/MacOS/Mote", "--app-test", "--shortcuts", "--workflow", *flags]
    env = dict(os.environ, MOTE_APP_CHECKS=str(work))
    if "--stall" not in flags:
        result = subprocess.run(command, env=env, capture_output=True, timeout=65, text=True)
        assert result.returncode == 0 and "Mote shortcuts PASS" in result.stdout, (
            result.stdout[-800:], result.stderr[-450:])
        assert "WINDOW " not in result.stdout
        if not flags:
            assert "Quit gate blocked" in result.stdout
        print(next(line for line in result.stdout.splitlines() if line.startswith("Workflow ")))
        return

    record, = (work/"Shortcut Jobs").glob("*/job.json")
    with subprocess.Popen(command, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as child:
        try:
            deadline = time.monotonic() + 30
            while time.monotonic() < deadline:
                progress = json.loads(record.read_bytes())
                if progress["state"] == "running" and progress["completed"] >= 16:
                    break
                assert child.poll() is None, "Worker exited before suspension"
                time.sleep(.005)
            else:
                raise AssertionError("Missing frame 16")
            child.send_signal(signal.SIGSTOP)
            # Wait for the kernel to confirm suspension before inspecting bytes.
            pid, status = os.waitpid(child.pid, os.WUNTRACED)
            assert pid == child.pid and os.WIFSTOPPED(status)
            checkpoint = record.read_bytes()
            time.sleep(.4)
            assert record.read_bytes() == checkpoint
            child.send_signal(signal.SIGCONT)
            while time.monotonic() < deadline:
                current = json.loads(record.read_bytes())
                if current["completed"] > json.loads(checkpoint)["completed"]:
                    break
                time.sleep(.005)
            else:
                raise AssertionError("No saved frame after continuing")
            assert current["completed"] < 24 and current["state"] == "running"
        finally:
            child.kill()
            child.wait(timeout=10)
    print("Isolated worker suspended, continued and lost at", json.loads(record.read_bytes())["completed"])


def run(app, work, cli, full=False):
    verify(app)
    workflow = app/"Contents/Resources/Examples/Drift-Review.json"
    assert workflow.read_bytes() == (ROOT/"fixtures/Drift-Review.json").read_bytes()
    fields = json.loads(workflow.read_bytes())
    source = (app/"Contents/Resources/Examples/Drift.mote").read_bytes()
    doc = json.loads(source)
    scene = work/"Drift.mote"
    if full:
        scene.write_bytes(source)
    else:
        doc.update(width=320, height=180)
        scene.write_text(json.dumps(doc, separators=(",", ":")))
    (work/"Output").mkdir()
    common = [cli, "sequence", scene]
    flags = ["--workflow", workflow]
    explicit = ["--preset", "Draft", "--start", "1", "--end", "48", "--step", "1", "--retries", "1"]
    plans = [json.loads(subprocess.check_output([*common, *args, "--plan"])) for args in (flags, explicit)]
    assert plans[0] == plans[1] and plans[0]["count"] == 48
    assert all(plans[0]["settings"][k] == doc[k] for k in ("width", "height"))
    print("Drift Review", doc["width"], "×", doc["height"])
    bad = work/"bad.json"
    for changes in [dict(scene="other"), dict(destination="."), dict(start=True), dict(end=49),
                    dict(start=2.5), dict(keep_going=0), dict(step=0), dict(retries=4), dict(preset=str(bad))]:
        bad.write_text(json.dumps(dict(fields, **changes)))
        result = subprocess.run([*common, "--workflow", bad, "--plan"], capture_output=True)
        assert result.returncode > 0 and not result.stdout, changes
    for conflict in [["--step", "1"], ["--keep-going"], ["--preset", "Final"]]:
        assert subprocess.run([*common, *flags, *conflict, "--plan"], capture_output=True).returncode > 0
    launch(app, work)
    folder, = (work/"Output").iterdir()
    job, = (work/"Shortcut Jobs").iterdir()
    stamp = (folder/"frame-1/frame.rgba").stat().st_mtime_ns
    original = scene.read_bytes()
    scene.unlink()
    launch(app, work, "--restart", "--stall")
    assert not scene.exists()
    launch(app, work, "--restart")
    assert sorted(p.name for p in job.iterdir()) == ["job.json"]
    assert (folder/"frame-1/frame.rgba").stat().st_mtime_ns == stamp
    scene.write_bytes(original)
    start = time.monotonic()
    subprocess.run([*common, *flags, "--output", work/"cli"], stdout=subprocess.DEVNULL, check=True)
    print(f"Cold workflow CLI {(time.monotonic()-start)*1000:.2f} ms")
    with server(work, "--scene", scene) as mcp:
        start = time.monotonic()
        handle = mcp.call("sequence", scene="Drift", **fields)["job"]
        status = mcp.wait(handle, timeout=90 if full else 10)
        assert status["state"] == "complete" and status["completed"] == 48
        print(f"MCP to completion {(time.monotonic()-start)*1000:.2f} ms")
        for frame in range(1, 49):
            for ext in ("rgba", "png"):
                file = Path(f"frame-{frame}/frame.{ext}")
                assert (folder/file).read_bytes() == (work/"cli"/file).read_bytes() == mcp.read(handle, ext, frame=frame), file
        for page in range(1, 5):
            out = work/f"page-{page}"
            subprocess.run([cli, "contact-sheet", folder, "--page", str(page), "--output", out],
                           check=True, stdout=subprocess.DEVNULL)
            assert mcp.call("contact_sheet", job=handle, page=page) == (out/"contact.png").read_bytes()
    print("48 workflow frames, CLI, MCP, notifications and four review pages exact PASS")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--bundle", type=Path, default=ROOT/"build/Mote.app")
    parser.add_argument("--cli", type=Path, default=ROOT/"build/mote-render")
    parser.add_argument("--full", action="store_true", help="Use the original bundled Drift scene at full resolution")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="mote-app-workflow-") as tmp:
        run(args.bundle.resolve(), Path(tmp), args.cli.resolve(), args.full)
