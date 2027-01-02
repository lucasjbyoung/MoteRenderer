"""Time the moving lake, then compare raw linear films, frozen geometry and phase reversal."""

from array import array
import json
import math
from pathlib import Path
from statistics import median
from struct import iter_unpack
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "build/mote-render"


def measure(work):
    source = work / "Breeze.mote"
    source.write_bytes(subprocess.check_output([sys.executable, ROOT / "fixtures/wild.py", "Breeze"]))
    assert source.stat().st_size <= 8 * 1024**2
    scene = json.loads(source.read_bytes())
    sheet = scene["animation"]["waves"]
    print("Breeze bytes", source.stat().st_size, flush=True)

    def frame(name, time, path=source, backend="metal", extra=()):
        out = work / name
        args = [] if time is None else ["--time", str(time)]
        subprocess.run([CLI, "render", path, "--backend", backend, "--hit-order", "stable", "--spp", "64",
                        "--width", "192", "--height", "108", "--format", "raw", "--depth", "8", "--seed", "42",
                        "--aovs", "geometry", "--output", out, *args, *extra],
                       stdout=subprocess.DEVNULL, check=True)
        raw, geom = [(out / ("frame." + ext)).read_bytes() for ext in ("rgba", "geom")]
        assert len(raw) == 192 * 108 * 16 and len(geom) == len(raw) * 2
        stats = json.loads((out / "result.json").read_bytes())
        return (raw, geom), stats

    def delta(ref, candidate):
        a, b = (array("f", v[0]) for v in (ref, candidate))
        energy = math.fsum(x*x for i, x in enumerate(a) if i % 4 < 3)
        diff = math.fsum((x-y)**2 for i, (x, y) in enumerate(zip(a, b)) if i % 4 < 3)
        assert 0 < energy < math.inf and math.isfinite(diff)
        return math.sqrt(diff / energy)

    hold = work / "still.mote"
    hold.write_bytes(subprocess.check_output([CLI, "evaluate", source, "--time", "47"]))
    reversed_scene = work / "reverse.mote"
    sheet["reverse"] = True
    reversed_scene.write_text(json.dumps(scene))
    sheet["reverse"] = False
    scene["animation"]["end"] = 97
    loop = work / "loop.mote"
    loop.write_text(json.dumps(scene))
    ref, stats = frame("warm", 47)
    assert stats["wave_stats"]["fraction"] == 46/96
    assert frame("freeze", None, hold)[0] == ref
    assert frame("reverse", 51, reversed_scene)[0] == ref
    start = frame("begin", 1)[0]
    assert frame("closure", 97, loop)[0] == start and ref[1] != start[1]
    assert delta(ref, start) > 0
    print("Pose, reverse, loop, geometry PASS. Frame 1 vs 47 relative L2", delta(ref, start), flush=True)
    timings = {False: [], True: []}
    shutter = ("--shutter", json.dumps(dict(open=-0.5, close=0.5, slices=4, pattern="midpoint")))
    for i in range(6):
        for active in (bool(i % 2), not bool(i % 2)):
            pair, info = frame(f"time-{i}-{active}", 47, extra=shutter if active else ())
            if i:
                assert pair == (blur if active else ref)
                perf = info["performance"]
                metal = perf["metal"]
                timings[active].append([info["render_ms"], perf["load_ms"], metal["acceleration_ms"], metal["beauty_ms"]])
            elif active:
                blur = pair
                assert blur[1] == ref[1] and delta(blur, ref) > 0
    for key, rows in timings.items():
        print("Four slices" if key else "Single pose", "median ms elapsed / load / build / beauty",
              *[round(median(col), 3) for col in zip(*rows)], flush=True)
    cpu, stats = frame("cpu", 47, backend="cpu")
    ids = sum(a != b for a, b in zip(iter_unpack("16x4I", ref[1]), iter_unpack("16x4I", cpu[1])))
    print("CPU ms", stats["render_ms"], "CPU vs Metal relative L2", delta(ref, cpu),
          "pixel ID disagreements", ids, "shutter change", delta(ref, blur))


if __name__ == "__main__":
    with TemporaryDirectory(dir=ROOT / "build") as folder:
        measure(Path(folder))
