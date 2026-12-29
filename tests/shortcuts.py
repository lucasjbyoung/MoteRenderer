"""Exercise the packaged App Intent without writing to a user's Shortcuts library."""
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


def run(app, work):
    verify(app)
    cli = ROOT/"build/mote-render"
    drift = work/"Drift.mote"
    shutil.copyfile(app/"Contents/Resources/Examples/Drift.mote", drift)
    shutil.copyfile(STUDIO, work/"Studio.mote")
    store = work/"Presets"
    store.mkdir()
    custom = store/"daily.motepreset"
    custom.write_bytes(subprocess.check_output([
        cli, "preset", "Dailies", "--preset", "Draft", "--spp", "64", "--width", "256",
        "--height", "144", "--seed-mode", "per_frame", "--hit-order", "stable",
        "--filter", "tent", "--filter-radius", "1100", "--seed", "765", "--aovs", "all"]))
    small = work/"small.motepreset"
    small.write_bytes(subprocess.check_output([
        cli, "preset", "Small CPU", "--preset", "Draft", "--backend", "cpu", "--format", "raw",
        "--width", "96", "--height", "54"]))
    shutil.copyfile(small, store/small.name)
    (store/"broken.motepreset").write_text('{"name":"Broken"}')
    before = drift.read_bytes(), custom.read_bytes()
    stdout, stderr = work/"stdout", work/"stderr"
    start = time.monotonic()
    subprocess.run(["/usr/bin/open", "-n", "-g", "-W", "-a", app, "--stdout", stdout, "--stderr", stderr,
                    "--env", f"MOTE_APP_CHECKS={work}", "--args", "--app-test", "--shortcuts"],
                   check=True, timeout=90)
    log = stdout.read_text()
    print("\n".join(s for s in log.splitlines() if s.startswith(("Intent ", "Rejected ", "App check failed", "No workspace", "Mote shortcuts"))))
    print(f"Background launch through exit {(time.monotonic()-start)*1000:.2f} ms")
    assert "Mote shortcuts PASS" in log and "WINDOW" not in log, stderr.read_text()[-1500:]
    assert log.count("Rejected") == 6 and "Frame outside authored range" in log
    assert "Drift-22.5.png" in log and "Studio.png" in log
    assert before == (drift.read_bytes(), custom.read_bytes())
    assert not (store/small.name).exists()
    with server(work, "--scene", STUDIO, "--scene", drift, "--preset", small, "--preset", custom) as mcp:
        for key, scene, preset, frame in [("still", STUDIO, "Draft", None), ("saved", drift, small, None),
                                           ("fraction", drift, custom, 22.5), ("changed", drift, custom, 31)]:
            options = ["--time", str(frame)] if frame is not None else []
            name = preset if isinstance(preset, str) else json.loads(preset.read_bytes())["name"]
            subprocess.run([cli, "render", scene, "--preset", preset, "--aovs", "none", "--format", "all",
                            "--output", work/key, *options], check=True, stdout=subprocess.DEVNULL)
            args = dict(scene=scene.stem, preset=name, aovs="none", format="all")
            if frame is not None:
                args["time"] = frame
            job = mcp.call("render", **args)["job"]
            assert mcp.wait(job)["state"] == "complete"
            for ext in ("rgba", "png"):
                result = (work/f"{key}.{ext}").read_bytes()
                assert result == (work/key/f"frame.{ext}").read_bytes(), (key, ext, "CLI")
                assert result == mcp.read(job, ext), (key, ext, "MCP")
    assert (work/"fraction.rgba").read_bytes() != (work/"changed.rgba").read_bytes()
    print("Intent, CLI and MCP CPU and Metal films and PNG exact PASS")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--bundle", type=Path, default=ROOT/"build/Mote.app")
    with tempfile.TemporaryDirectory(prefix="mote-app-shortcuts-") as scratch:
        run(parser.parse_args().bundle.resolve(), Path(scratch))
