"""Run the native Mac window, then compare the published film to the CLI and MCP."""
import json
import os
from pathlib import Path
import resource
import shutil
import subprocess
import sys
import tempfile
import threading
import time

from mcp_client import Client

root = Path(__file__).resolve().parents[1]
bundle = root / "build/Mote.app"
cli = root / "build/mote-render"
studio = root / "fixtures/studio.mote"


def window(work):
    subprocess.run(["codesign", "--verify", "--strict", bundle], check=True)
    for fixture in ("fold", "knot", "interchange"):
        subprocess.run([sys.executable, root/f"fixtures/{fixture}.py", work], check=True)
    shutil.copyfile(root / "fixtures/studio.usda", work / "studio.usda")
    if "openpbr=1" in subprocess.check_output([cli, "info"], text=True):
        glaze = json.loads(subprocess.check_output([sys.executable, root/"fixtures/glaze.py"]))
        glaze.update(width=160, height=100)
        (work/"glaze.mote").write_text(json.dumps(glaze))
    env = dict(os.environ, MOTE_APP_CHECKS=str(work))
    capture = env.get("MOTE_CAPTURE") == "1"
    start = time.monotonic()
    log = []
    args = [bundle / "Contents/MacOS/Mote", "--app-test"]
    if "--launch-model" in sys.argv:
        args.append(work / "Galleria.glb")
    with subprocess.Popen(args, env=env, cwd=work,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) as proc:
        timer = threading.Timer(90, proc.kill)
        timer.start()
        try:
            for line in proc.stdout:
                log.append(line)
                if line.startswith("WINDOW "):
                    number = int(line.split()[1])
                    print(f"Process to window {1000*(time.monotonic()-start):.2f} ms")
                if line.startswith("CHECK ") and capture:
                    out = root / "build/app-captures"
                    out.mkdir(exist_ok=True)
                    path = out / (line.split()[1] + ".png")
                    subprocess.run(["screencapture", "-x", "-o", "-l", str(number), path], check=True)
                if line.startswith(("RENDER ", "Free view", "Settled Metal", "3DS ", "MODEL ", "First drawable", "Cancelled after", "Edit through", "Mote app")):
                    print(line.rstrip())
            assert proc.wait(timeout=5) == 0, "".join(log[-20:])
        finally:
            timer.cancel()
            if proc.poll() is None:
                proc.kill()
    text = "".join(log)
    if "--launch-model" in sys.argv:
        assert "Cancelled initial model preview" in text
    for token in ("Metal RT device=", "Mote Metal samples=[0,13)", "Mote Metal geometry pixels=307200",
                  "Mote app PASS", "CHECK Light", "CHECK Compare"):
        assert token in text, token
    print("Peak child RSS %.1f MiB" % (resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss / 2**20))


def direct(work, name, scene, **settings):
    dest = work / (name + "-cli")
    opts = [part for key, val in settings.items() for part in ("--"+key.replace("_", "-"), str(val))]
    program = root / "build/mote-render-usd" if scene.suffix == ".usda" else cli
    subprocess.run([program, "render", scene, "--format", "all", "--output", dest, *opts],
                   stdout=subprocess.DEVNULL, timeout=30, check=True)
    exts = ["rgba"]
    if name == "baseline":
        exts += ["png", "geom"]
        if (dest / "frame.exr").exists():
            exts.append("exr")
    for ext in exts:
        actual = (work / (name+"."+ext)).read_bytes()
        reference = (dest / ("frame."+ext)).read_bytes()
        assert actual == reference and len(reference), (name, ext, len(actual), len(reference))
    info = json.loads((dest/"result.json").read_text())
    print(f'{name} CLI {info["render_ms"]:.2f} ms, app equals CLI {", ".join(exts)} PASS')


def replay(work, cases):
    scenes = dict.fromkeys(source for _,source,_ in cases)
    inputs = [arg for file in scenes for arg in ("--scene",file)]
    with subprocess.Popen([sys.executable, root / "tools/mote_mcp.py", *inputs], cwd=work, text=True,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
        try:
            client = Client(proc)
            client.send("initialize", dict(protocolVersion="2025-11-25", capabilities={},
                                           clientInfo=dict(name="mac-app", version="1")))
            client.send("notifications/initialized", notify=True)
            for name, scene, settings in cases:
                job = client.call("render", scene=scene.stem, format="raw", **settings)["job"]
                result = client.wait(job)
                assert result["state"] == "complete", result
                for ext in (["rgba", "geom"] if name == "baseline" else ["rgba"]):
                    assert client.read(job, ext) == (work/(name+"."+ext)).read_bytes(), (name, ext)
                print(name, "app equals MCP PASS")
        finally:
            proc.stdin.close()
            assert proc.wait(timeout=10) == 0


def run():
    with tempfile.TemporaryDirectory(prefix="mote-app-", dir=root/"build") as tmp:
        work = Path(tmp)
        window(work)
        edited = json.loads(studio.read_text())
        edited.update(width=640, height=480)
        edited["camera"]["shift"] = [.21, -.12]
        scene = work/"edited.mote"
        assert json.loads(scene.read_text()) == edited
        direct(work, "atelier", bundle/"Contents/Resources/Examples/Atelier.mote",
               backend="metal", spp=1024, seed=42, aovs="geometry")
        atelier = bundle/"Contents/Resources/Examples/Atelier.mote"
        pose = json.loads(subprocess.check_output([cli,"navigate",atelier,"--yaw","15","--pan-x",".08","--dolly",".92"]))
        view = work/"explore.mote"
        view.write_text(json.dumps(dict(json.loads(atelier.read_text()),camera=pose["camera"])))
        direct(work, "explore", view, backend="metal", width=640, height=400, spp=256, seed=42, aovs="geometry")
        cases = [
            ("baseline", studio, dict(backend="metal", width=640, height=480, spp=128, seed=42, aovs="geometry")),
            ("edited", scene, dict(backend="metal", spp=32, seed=42, aovs="geometry")),
            ("cpu", scene, dict(backend="cpu", width=160, height=120, spp=4, seed=42, aovs="geometry")),
            ("adaptive", scene, dict(backend="metal", width=160, height=120, spp=64,
                                    seed=97, noise_permille=50, sampler="independent", aovs="none")),
        ]
        if (work/"glaze.mote").exists():
            direct(work, "glaze", work/"glaze.mote", backend="metal", spp=32, seed=42, aovs="geometry")
        for name, source, settings in cases:
            direct(work, name, source, **settings)
        if (bundle/"Contents/MacOS/mote-render-usd").is_file():
            direct(work, "usd", work/"studio.usda", backend="metal", spp=32, seed=42, aovs="geometry")
        fold = work/"fold.3ds"
        native = json.loads(subprocess.check_output([cli,"import-3ds",fold]))
        assert native == json.loads((work/"baked.mote").read_text())
        view = json.loads(subprocess.check_output([cli,"navigate",work/"baked.mote","--frame","selection",
                         "--target","0","--yaw","25","--pitch","-12","--pan-x",".03","--pan-y","-.04","--dolly",".92"]))
        assert json.loads((work/"framed.mote").read_text()) == dict(native, camera=view["camera"])
        settings = dict(backend="metal", spp=32, seed=42, aovs="geometry")
        direct(work, "fold", fold, **settings)
        direct(work, "framed", work/"framed.mote", **settings)
        knot = work/"Knot.3ds"
        direct(work, "Knot", knot, **settings)
        cases.extend([("fold",fold,settings), ("Knot",knot,settings)])
        for file in ("Arcade.obj","Cards.gltf","Galleria.glb"):
            source = work/file
            name = source.stem
            kind = "import-obj" if source.suffix == ".obj" else "import-gltf"
            snapshot = json.loads(subprocess.check_output([cli,kind,source]))
            assert snapshot == json.loads((work/(name+".mote")).read_text())
            direct(work,name,source,**settings)
            cases.append((name,source,settings))
        replay(work,cases)


if __name__ == "__main__":
    run()
