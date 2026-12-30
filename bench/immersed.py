"""Compare global and bounded atmospheres against a preserved CLI and within each backend."""
import argparse
from array import array
import json
import math
from pathlib import Path
from statistics import median
import struct
import tempfile

from strands import CLI, ROOT, draw


def run(work, cli, before):
    local = json.loads((ROOT/"fixtures/solstice.mote").read_bytes())
    studio = json.loads((ROOT/"fixtures/studio.mote").read_bytes())
    medium = {k:local["medium"][k] for k in ("extinction","albedo","g")}
    global_scene = dict(local, medium=medium)
    clipped = dict(global_scene, camera=dict(local["camera"], near_clip=5.8))
    for name, scene in (("studio-global",dict(studio,medium=medium)), ("local",local),
                        ("global",global_scene), ("clipped",clipped)):
        source = work/f"{name}.mote"
        source.write_text(json.dumps(scene))

        def render(worker, backend, iteration):
            label = f"{name}-{backend}-{iteration}"
            film,gpu = draw(work,source,label,192,120,64,backend=backend,cli=worker,quiet=True)
            timing = json.loads((work/label/"result.json").read_bytes())["render_ms"]
            return film,timing,gpu

        films = {}
        for backend in ("metal","cpu"):
            film,_,_ = render(cli,backend,"warm")
            if before and name in ("studio-global","local"):
                assert render(before,backend,"before")[0] == film, (name,backend,"changed control")
            timings = []
            commands = []
            for i in range(3):
                replay,elapsed,gpu = render(cli,backend,i)
                assert replay == film, (name,backend,i)
                timings.append(elapsed)
                commands.append(gpu)
            films[backend] = film
            print(name,backend,"render ms",round(median(timings),3),
                  "GPU beauty ms",round(median(commands),3) if backend=="metal" else "-",flush=True)
        rgb = [(a,b) for i,(a,b) in enumerate(zip(array("f",films["cpu"][0]),
                  array("f",films["metal"][0]),strict=True)) if i%4!=3]
        l2 = math.sqrt(sum((a-b)**2 for a,b in rgb)/sum(a*a for a,_ in rgb))
        assert math.isfinite(l2)
        # The depth and normal are floats. Compare integer IDs separately
        # from their rounding differences and shared primitive boundaries.
        geom = [list(struct.iter_unpack("<4f4I",films[k][1])) for k in ("cpu","metal")]
        pairs = list(zip(*geom,strict=True))
        assert len(pairs)==192*120
        mismatch = [sum(a[i]!=b[i] for a,b in pairs) for i in range(4,8)]
        assert not any(mismatch),(name,mismatch)
        print(name,"relative linear L2",f"{l2:.8g}","ID mismatches",mismatch,flush=True)
    print("Exact colour and geometry replay PASS", "including earlier controls" if before else "")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli",type=Path,default=CLI)
    parser.add_argument("--before",type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(dir=ROOT/"build") as folder:
        run(Path(folder),args.cli,args.before)
