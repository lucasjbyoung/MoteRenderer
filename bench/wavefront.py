"""Native Wavefront source-to-snapshot time, process RSS and Metal replay."""
import json
import os
from pathlib import Path
import re
import runpy
import statistics
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT/"build/mote-render"
ENV = dict(os.environ, BLENDER="/unavailable")


def benchmark(folder):
    path = runpy.run_path(str(ROOT/"fixtures/ripple.py"))["write"](folder)
    print(f"Ripple {path.stat().st_size} bytes, 327680 quads, 655360 triangles")
    films = {}
    for mode in ("authored","smooth","flat"):
        elapsed, rss = [], []
        scene = folder/(mode+".mote")
        for i in range(6):
            start = time.monotonic()
            run = subprocess.run(["/usr/bin/time","-l",CLI,"import-obj",path,"--normals",mode],
                                 env=ENV,capture_output=True,check=True,timeout=60)
            elapsed.append(1000*(time.monotonic()-start))
            rss.append(int(re.search(rb"(\d+)\s+maximum resident set size",run.stderr)[1]))
            if i == 0:
                scene.write_bytes(run.stdout)
            assert scene.read_bytes() == run.stdout
        target = folder/mode
        subprocess.run([CLI,"render",scene,"--backend","metal","--width","320","--height","200",
                        "--spp","32","--seed","42","--format","all","--aovs","geometry","--output",target],
                       env=ENV,check=True,timeout=60,stdout=subprocess.DEVNULL)
        films[mode] = [(target/("frame."+ext)).read_bytes() for ext in ("rgba","geom")]
        render = json.loads((target/"result.json").read_bytes())["render_ms"]
        print(f"{mode} {scene.stat().st_size} bytes, first {elapsed[0]:.2f} ms, "
              f"median next five {statistics.median(elapsed[1:]):.2f} ms, "
              f"max RSS {max(rss)/1048576:.1f} MiB, Metal {render:.2f} ms")
    assert films["authored"] == films["smooth"]
    assert films["authored"][0] != films["flat"][0]
    print("Authored and smooth RGBA + geometry identical, flat shading distinct")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(dir=ROOT/"build") as folder:
        benchmark(Path(folder))
