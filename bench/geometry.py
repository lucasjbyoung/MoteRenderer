"""Measure optional geometry outputs on a matched scene, checking byte identity."""
import json
from pathlib import Path
from statistics import median
import subprocess
import sys
import tempfile
import time

root = Path(__file__).resolve().parents[1]
cli = root / "build/mote-render"
with tempfile.TemporaryDirectory(dir=root / "build") as name:
    folder = Path(name)
    scene = folder / "jade.mote"
    with scene.open("w") as stream:
        subprocess.run([sys.executable, root / "fixtures/atelier.py", "--tinted"], stdout=stream, check=True)
    measurements = {"none": [], "geometry": []}
    reference = None
    for i, seed in enumerate((42, 7919, 15838, 31676, 63352, 126704)):
        beauty = None
        for mode in list(measurements)[::(-1 if i%2 else 1)]:
            out = folder / f"{seed}-{mode}"
            start = time.monotonic()
            run = subprocess.run([cli, "render", scene, "--aovs", mode, "--output", out, "--format", "all",
                                  "--spp", "128", "--seed", str(seed), "--width", "640", "--height", "400"],
                                 capture_output=True, text=True, check=True, timeout=90)
            wall = (time.monotonic()-start)*1000
            info = json.loads((out / "result.json").read_text())
            assert info["aovs"] == mode and info["backend"] == "metal"
            def gpu(prefix):
                return sum(float(line.split("command=")[1].split()[0]) for line in run.stdout.splitlines()
                           if line.startswith(prefix))
            shade = gpu("Mote Metal samples=")
            aux = gpu("Mote Metal geometry ")
            assert shade > 0 and (aux > 0) == (mode == "geometry")
            measurements[mode].append((wall, info["render_ms"], shade, aux))
            pixels = (out / "frame.rgba").read_bytes()
            if beauty is not None:
                assert beauty == pixels
            beauty = pixels
            if mode == "geometry":
                geometry = (out / "frame.geom").read_bytes()
                assert len(geometry) == 640*400*32 and (reference is None or reference == geometry)
                reference = geometry
    for mode, records in measurements.items():
        wall, render, shade, aux = map(median, zip(*records))
        print(f"{mode} median wall={wall:.3f} ms render={render:.3f} ms beauty GPU={shade:.3f} ms "
              f"geometry GPU={aux:.3f} ms")
    print("Six identical beauty pairs, geometry invariant across all seeds PASS")
