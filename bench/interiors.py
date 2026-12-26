"""Run after make app. Use a baseline build with its matching src directory."""
import argparse
import json
from pathlib import Path
from statistics import median
import tempfile

from strands import CLI, ROOT, compare_existing, draw


def measure(folder,scene):
    print(scene.stem,flush=True)
    for backend,width,height,spp in [("cpu",160,100,64),("metal",160,100,64),("metal",640,400,256)]:
        reference=None
        render,gpu=[],[]
        for i in range(6):
            name=f"{scene.stem}-{backend}-{width}-{i}"
            film,ms=draw(folder,scene,name,width,height,spp,backend,quiet=True)
            if i==0:
                reference=film
                continue
            assert reference==film,(backend,width,i)
            render.append(json.loads((folder/name/"result.json").read_bytes())["render_ms"])
            if ms is not None:
                gpu.append(ms)
        print(f"{backend} {width}x{height} {spp} spp seed 42 identical replay, "
              f"median render {median(render):.3f} ms"+
              (f", GPU beauty {median(gpu):.3f} ms" if gpu else ""),flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before",type=Path,help="Compare Studio and Particles with a previous mote-render")
    args=parser.parse_args()
    with tempfile.TemporaryDirectory(dir=ROOT/"build") as temp:
        if args.before:
            assert args.before.resolve()!=CLI.resolve()
            compare_existing(Path(temp),args.before.resolve())
        for scene in ("tidepool","stillwater"):
            measure(Path(temp),ROOT/f"fixtures/{scene}.mote")
