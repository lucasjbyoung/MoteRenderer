"""Compare fixed and turned Solstice grids on the same rays and time Metal."""
import argparse
import json
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory

from strands import CLI, ROOT, draw


def compare(folder, before):
    base = json.loads((ROOT / "fixtures/solstice.mote").read_bytes())
    paths = {}
    for label, angles, storage in (("original",None,"dense"), ("zero",[0,0,0],"dense"),
                                    ("dense",[12,-25,18],"dense"), ("sparse",[12,-25,18],"sparse")):
        field = base["medium"]
        field["density"] = dict(profile="wisps",scale=1.5,storage=storage)
        if angles is not None:
            field["rotation"] = angles
        path = folder / (label+".mote")
        path.write_text(json.dumps(base))
        paths[label] = path
    if before:
        paths["previous"] = paths["original"]
    for backend, width, height, spp in (("cpu",80,50,16),("metal",480,300,64)):
        times = {label:[] for label in paths}
        ref = {}
        for i in range(7 if backend=="metal" else 1):
            labels = list(paths)
            if i%2:
                labels.reverse()
            for label in labels:
                name = f"{backend}-{i}-{label}"
                film,gpu = draw(folder,paths[label],name,width,height,spp,backend=backend,
                                cli=before if label=="previous" else CLI,quiet=True)
                # Spin the field, never the glass geometry. Compare raw bytes.
                key = "rotated" if label in ("dense","sparse") else "unrotated"
                assert film == ref.setdefault(key,film),name
                if i:
                    times[label].append(gpu)
        assert ref["rotated"][0]!=ref["unrotated"][0]
        assert ref["rotated"][1]==ref["unrotated"][1]
        print(backend,"identity, dense/sparse and geometry exact PASS",flush=True)
        if backend=="metal":
            for name,values in times.items():
                print(name,"median GPU ms",round(median(values),3),"samples",values,flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--before",type=Path,help="Earlier CLI and matching shaders with Wisps support")
    args=p.parse_args()
    with TemporaryDirectory(dir=ROOT/"build") as folder:
        compare(Path(folder),args.before.resolve() if args.before else None)
