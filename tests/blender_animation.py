"""Blender owns these files. Compare them with a separate native range and frozen MCP jobs."""
import json
import os
from pathlib import Path
import re
import shutil
import signal
import statistics
import subprocess
import sys
import tempfile
import time

from mcp_client import Client

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT/"build/mote-render"
HOST = os.environ.get("BLENDER", "/Applications/Blender.app/Contents/MacOS/Blender")
FRAMES = [3, 6, 9, 12]


def native(out):
    # One Blender pose plus independently specified keys, never the per-frame worker inputs.
    data = json.loads((out/"pose.json").read_bytes())
    basis = data["instances"][1]["transform"]
    assert basis[3][0] == -.25
    keys = [dict(time=f, value=basis[:3] + [[x, *basis[3][1:]]])
            for f, x in zip(FRAMES, [-.75, -.25, .25, .75], strict=True)]
    data["animation"] = dict(start=3, end=13, step=3, fps=[24000, 1001],
                             tracks=[dict(path="/instances/1/transform", keys=keys)])
    shot = out/"Move.mote"
    shot.write_text(json.dumps(data))
    cmd = [CLI, "sequence", shot, "--output", out/"native", "--spp", "32", "--seed", "42",
           "--aovs", "all", "--format", "raw"]
    def run(*more):
        log = subprocess.check_output([*cmd, *more], text=True, timeout=30)
        return json.loads(log.splitlines()[-1])
    assert run("--limit", "1")["state"] == "paused"
    manifest = run("--resume")
    assert manifest["reused"] == 1 and manifest["completed"] == 4
    assert len({(out/f"native/frame-{f}/frame.rgba").read_bytes() for f in FRAMES}) == 4
    return shot


def agent(out, shot, blend):
    report = json.loads(subprocess.check_output([CLI, "import-scene", blend, "--report"], timeout=45))
    plan = report["report"]["blender_output"]
    assert plan == json.loads((out/"plan.json").read_bytes())
    assert plan["frame"] == 6 and plan["subframe"] == 0
    assert "Linear plates" not in json.dumps(report)
    assert [plan[k] for k in ("start", "end", "step", "last", "count", "width", "height",
                              "save_output", "overwrite", "placeholder", "fps")] == [
                                  3, 13, 3, 12, 4, 160, 120, True, False, True, 24]
    assert abs(plan["fps_base"]-1.001) < 1e-6
    with subprocess.Popen([sys.executable, ROOT/"tools/mote_mcp.py", "--scene", shot,
                           "--blender-scene", blend], cwd=out, stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, text=True) as proc:
        try:
            c = Client(proc)
            c.send("initialize", dict(protocolVersion="2025-11-25", capabilities={},
                                      clientInfo=dict(name="host-output", version="1")))
            c.send("notifications/initialized", notify=True)
            blend.rename(out/"archived.blend")
            result = c.call("import_scene", scene="Study", dry_run=True)
            assert result["report"]["blender_output"] == plan
            c.call("import_scene", scene="Study", filepath="/tmp", error=True)
            opts = dict(scene="Move", format="raw", spp=32, seed=42, aovs="all")
            assert c.call("sequence", plan=True, **opts)["fps"] == [24000, 1001]
            job = c.call("sequence", limit=1, **opts)["job"]
            assert c.wait(job)["state"] == "paused"
            c.call("resume", job=job)
            state = c.wait(job)
            assert state["state"] == "complete" and state["reused"] == 1
            for f in FRAMES:
                for ext in ("rgba", "geom", "stats"):
                    assert c.read(job, ext, frame=f) == (out/f"native/frame-{f}/frame.{ext}").read_bytes()
        finally:
            proc.stdin.close()
            assert proc.wait(timeout=10) == 0
            if not blend.exists():
                (out/"archived.blend").rename(blend)
    print("Frozen host plan, private MCP frames, raw geometry and sampling PASS")


def test():
    out = Path(tempfile.mkdtemp(prefix="blender-output-", dir=ROOT/"build"))
    print("Blender animation directory", out, flush=True)
    blend = out/"Study.blend"
    base = [HOST, "--background", "--factory-startup", "--offline-mode", "--disable-autoexec",
            "--python-exit-code", "1"]
    script = ["--python", ROOT/"tests/blender.py"]
    saved = ["--python", ROOT/"blender/mote_engine.py", blend, "-E", "MOTE"]

    def run(name, args, frames=(), jobs=1, interrupt=False):
        env = dict(os.environ, BLENDER_USER_RESOURCES=str(out/"resources"), TMPDIR=str(out),
                   MOTE_BLENDER_OUT=str(out), MOTE_TEST="output-"+name, PYTHONDONTWRITEBYTECODE="1")
        path = out/(name+".log")
        start = time.monotonic()
        with path.open("x") as stream, subprocess.Popen([*base, *args], env=env, cwd=out, stdout=stream,
                                                        stderr=subprocess.STDOUT) as child:
            try:
                if interrupt:
                    while time.monotonic()-start < 25 and child.poll() is None:
                        if "Mote Blender submitted frame 6" in path.read_text() and any(
                                p.read_text().count("progress ") >= 2 for p in out.glob("mote-blender-*/worker.log")):
                            child.send_signal(signal.SIGINT)
                            break
                        time.sleep(.01)
                    else:
                        raise AssertionError("No live second frame")
                code = child.wait(timeout=60)
            finally:
                if child.poll() is None:
                    child.kill()
        log = path.read_text()
        assert (interrupt or code == 0) and "Traceback" not in log, log[-1300:]
        assert not list(out.glob("mote-blender-*")), "Worker directory leaked"
        published = re.findall(r"Mote Blender published Combined 160x120 32 spp frame (\d+)", log)
        assert list(map(int, published)) == list(frames), log[-1300:]
        if frames:
            assert log.count("Metal RT device=") == jobs and log.count("Mote Metal samples=[") >= len(frames)
            workers = [float(x) for x in re.findall(r"Mote Blender worker ([\d.]+) ms", log)]
            print(f"{name} wall {time.monotonic()-start:.3f} s, workers {workers}", flush=True)
            if name == "sequence":
                print("Warm median ms", statistics.median(workers[1:]))
                assert log.count("Metal reused mesh acceleration structures and rebuilt instances") == 3
        return log

    run("fixture", script)
    shot = native(out)
    run("sequence", saved+["-a"], FRAMES)
    plates = out/"Linear plates"
    paths = {f: plates/f"Move_{f:05}_main.exr" for f in FRAMES}
    assert set(plates.iterdir()) == set(paths.values())
    untouched = {f: (p.stat().st_mtime_ns, p.read_bytes()) for f, p in paths.items()}
    paths[9].unlink()
    run("skip", saved+["-a"], [9])
    for f, p in paths.items():
        if f != 9:
            assert (p.stat().st_mtime_ns, p.read_bytes()) == untouched[f]
    run("override", saved+["-o", "//Override/Alt-###", "-s", "6", "-e", "12", "-j", "6", "-a"], [6, 12])
    assert sorted(p.name for p in (out/"Override").iterdir()) == ["Alt-006.exr", "Alt-012.exr"]
    assert "Blender animation formats PASS" in run("formats", saved+script, FRAMES*5, jobs=5)
    if os.environ.get("MOTE_VERIFY_EXR") == "yes":
        for f in FRAMES:
            check = out/f"check-{f}"
            check.mkdir()
            (check/"reference").symlink_to(out/f"native/frame-{f}")
            (check/"passes.exr").symlink_to(out/f"Layers/Shot_{f:02}.exr")
            (check/"final.exr").symlink_to(paths[f])
            subprocess.run([ROOT/"build/pass-test", check], check=True, timeout=10)
    movie = out/"Playback/Move0003-0013.mp4"
    if shutil.which("ffprobe"):
        info = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-count_frames",
            "-show_entries", "stream=codec_name,width,height,avg_frame_rate,nb_read_frames", "-of", "json",
            movie], timeout=15))
        assert info["streams"] == [dict(codec_name="h264", width=160, height=120,
                                        avg_frame_rate="24000/1001", nb_read_frames="4")], info
    assert "internal break event" in run("cancel", saved+script+["-a"], [3], interrupt=True)
    assert [p.name for p in (out/"Interrupted").iterdir()] == ["Shot_03.exr"]
    stamp = (out/"Interrupted/Shot_03.exr").stat().st_mtime_ns
    run("retry", saved+["-o", "//Interrupted/Shot_##", "-a"], [6, 9, 12])
    assert (out/"Interrupted/Shot_03.exr").stat().st_mtime_ns == stamp
    assert run("verify", script).count("Animation EXR exact") == 4
    agent(out, shot, blend)
    print("Blender animation output PASS")


if __name__ == "__main__":
    test()
