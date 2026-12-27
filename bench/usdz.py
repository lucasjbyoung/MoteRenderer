"""Compare packaged and loose Mosaic with fresh reader processes on macOS."""
import argparse
from array import array
import json
import math
import os
from pathlib import Path
import re
import runpy
from statistics import median
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--reader", type=Path, default=ROOT/"build/mote-render-usd")
args = parser.parse_args()
env = dict(os.environ, BLENDER="/unavailable")


def capture(source):
    start = time.perf_counter()
    result = subprocess.run(["/usr/bin/time", "-l", args.reader.resolve(), "snapshot", source],
                            env=env, check=True, capture_output=True, timeout=60)
    elapsed = (time.perf_counter()-start)*1000
    rss = int(re.search(rb"(\d+)\s+maximum resident set size", result.stderr)[1])
    return result.stdout, elapsed, rss/1048576


def render(scene, backend, output):
    subprocess.run([ROOT/"build/mote-render", "render", scene, "--width", "160", "--height", "120",
                    "--spp", "8", "--seed", "42", "--backend", backend, "--format", "raw",
                    "--aovs", "geometry", "--output", output], check=True, env=env,
                   timeout=120, stdout=subprocess.DEVNULL)
    print(backend, "render %.2f ms" % json.loads((output/"result.json").read_bytes())["render_ms"])
    return tuple((output/("frame."+suffix)).read_bytes() for suffix in ("rgba", "geom"))


with tempfile.TemporaryDirectory(dir=ROOT/"build") as name:
    work = Path(name)
    package = runpy.run_path(str(ROOT/"fixtures/mosaic.py"))["generate"](work/"layers")
    package = package.rename(work/"Mosaic.usdz")
    sources = [package, work/"layers/Mosaic.usda"]
    times = {p: [] for p in sources}
    peak = {p: 0 for p in sources}
    frozen = work/"frozen.mote"
    for trial in range(6):
        for source in sources[::(-1 if trial%2 else 1)]:
            data, ms, rss = capture(source)
            if not frozen.exists():
                frozen.write_bytes(data)
            assert data == frozen.read_bytes(), "Snapshot mismatch"
            times[source].append(ms)
            peak[source] = max(peak[source], rss)
    for source, values in times.items():
        print(source.name, "first %.2f ms, next five median %.2f ms, peak %.1f MiB" %
              (values[0], median(values[1:]), peak[source]))
    print("Package %d bytes, identical snapshots %d bytes" % (package.stat().st_size, frozen.stat().st_size))
    cpu, ids = render(frozen, "cpu", work/"cpu")
    gpu, geom = render(frozen, "metal", work/"metal")
    assert (gpu, geom) == render(frozen, "metal", work/"repeat"), "Metal replay mismatch"
    a, b = array("f", cpu), array("f", gpu)
    assert len(a) == len(b) == 160*120*4 and len(ids) == len(geom) == 160*120*32
    error = math.sqrt(math.fsum((x-y)**2 for i,(x,y) in enumerate(zip(a,b)) if i%4!=3) /
                      math.fsum(x*x for i,x in enumerate(a) if i%4!=3))
    mismatches = sum(ids[i+16:i+32]!=geom[i+16:i+32] for i in range(0,len(ids),32))
    print("CPU vs Metal RGB relative L2 %.9g, ID record differences %d, exact Metal replay" %
          (error, mismatches))
    assert math.isfinite(error) and not mismatches
