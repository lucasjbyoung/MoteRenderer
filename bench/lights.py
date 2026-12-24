"""Compare selection strategies against independent diffuse quadrature at the 64-light limit."""
from array import array
import json
import math
from pathlib import Path
from statistics import mean, median
import subprocess
import tempfile
import time

root = Path(__file__).resolve().parents[1]
tiles = []
truth = 0.
for row in range(8):
    for col in range(8):
        x, y = (col-3.5)/4, (row-3.5)/4
        value = 1000 if (col, row) == (3, 4) else 1
        tiles.append(dict(center=[x,y,2], u=[.125,0,0], v=[0,-.125,0], emission=[value]*3))
        # Midpoint rule on each tile, 1024² nodes total, receiver at the origin.
        r = 128
        xx = [(x+(i+.5-r/2)/(4*r))**2 for i in range(r)]
        yy = [(y+(i+.5-r/2)/(4*r))**2 for i in range(r)]
        truth += .75*4*value*sum(1/(4+a+b)**2 for a in xx for b in yy)/(math.pi*16*r*r)

scene = dict(version=1, width=64, height=48, lights=tiles,
             camera=dict(eye=[0,0,1], forward=[0,0,-1], right=[.00001,0,0], up=[0,.00001,0]),
             materials=[dict(kind="diffuse", color=[.75]*3)], instances=[dict(mesh=0, material=0)],
             meshes=[dict(vertices=[[-2,-2,0],[2,-2,0],[2,2,0],[-2,2,0]], indices=[0,1,2,0,2,3])])


def run(mode, seed, spp, backend="metal"):
    out = work / f"{mode}-{seed}-{spp}-{backend}"
    start = time.monotonic()
    result = subprocess.run([root / "build/mote-render", "render", source, "--backend", backend,
                             "--seed", str(seed), "--spp", str(spp), "--light-sampling", mode,
                             "--output", out, "--format", "raw"], capture_output=True, text=True,
                            check=True, timeout=60)
    elapsed = 1000*(time.monotonic()-start)
    gpu = sum(float(line.split("command=")[1].split()[0]) for line in result.stdout.splitlines()
              if line.startswith("Mote Metal samples="))
    assert (gpu > 0) == (backend == "metal")
    assert json.loads((out / "result.json").read_text())["light_sampling"] == mode
    pixels = array("f", (out / "frame.rgba").read_bytes())
    assert len(pixels) == 4*64*48 and all(a == 1 for a in pixels[3::4])
    assert pixels[0::4] == pixels[1::4] == pixels[2::4]
    return pixels[::4], elapsed, gpu


with tempfile.TemporaryDirectory(dir=root / "build") as name:
    work = Path(name)
    source = work / "tiles.mote"
    source.write_text(json.dumps(scene))
    print(f"64 rectangles, 1000:1 radiance, 64x48, quadrature {truth:.8f}")
    for spp in (32, 128, 512):
        trials = {"uniform": [], "power": []}
        for i, seed in enumerate((42,7919,15838)):
            for mode in list(trials)[::(-1 if i%2 else 1)]:
                rgb, elapsed, gpu = run(mode, seed, spp)
                if spp == 32 and seed == 42:
                    cpu, _, _ = run(mode, seed, spp, "cpu")
                    delta = math.sqrt(sum((a-b)**2 for a,b in zip(cpu,rgb))/sum(a*a for a in cpu))
                    print(f"{mode} CPU / Metal L2 {delta:.8f}")
                    assert delta < .01
                trials[mode].append((elapsed, gpu, mean(rgb), mean((x/truth-1)**2 for x in rgb)))
        for mode, records in trials.items():
            wall, gpu, estimates, error = zip(*records)
            print(f"{mode} {spp} spp median wall={median(wall):.3f} ms gpu={median(gpu):.3f} ms "
                  f"mean={mean(estimates):.8f} RMS relative L2={math.sqrt(mean(error)):.7f}")
            if spp == 512:
                assert abs(mean(estimates)/truth-1) < .01
        assert sum(t[3] for t in trials['power']) < sum(t[3] for t in trials['uniform'])
