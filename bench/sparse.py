"""Paired CPU/Metal density tests. Compare raw films before reporting timing."""
import argparse
from array import array
import json
import math
from pathlib import Path
from statistics import median
import tempfile

from density_capacity import fixture
from strands import ROOT, CLI, draw


def scene(folder, name):
    if name == "wisps":
        doc = json.loads((ROOT / "fixtures/solstice.mote").read_bytes())
        doc["medium"].update(density=dict(profile="wisps",scale=1.5),
                             emission=[.11,.032,.008],scattering=[.02,.05,.09],absorption=[.24,.08,.02])
        return doc
    doc = json.loads(fixture(folder, int(name) if name.isdigit() else 4).read_bytes())
    if name == "oblique":
        doc["camera"].update(right=[.34,0,0],up=[0,.21,0])
    field = doc["medium"]["density"]
    if name == "empty":
        field["values"] = [0]*64**3
    if name == "scattered":
        # Same 6.25% occupied cells as four full slices, but every tile is active.
        # Every ray crosses four occupied cells in the axial limit.
        field["values"] = [16 if (z%16)==(x%4)+4*(y%4) else 0
                           for z in range(64) for y in range(64) for x in range(64)]
    return doc


def compare(root,name,before,rounds):
    doc = scene(root,name)
    paths = {}
    for mode in ("auto","dense","sparse"):
        f = root / (name+"-"+mode+".mote")
        if mode != "auto":
            doc["medium"]["density"]["storage"] = mode
        f.write_text(json.dumps(doc))
        paths[mode] = f
    ref = {}
    times = {"dense":[], "sparse":[]}
    def run(mode,tag,backend="metal",program=CLI):
        label = f"{name}-{tag}-{mode}"
        w,h,n = (80,50,16) if backend=="cpu" else (512,320,64)
        film,gpu = draw(root,paths[mode],label,w,h,n,backend=backend,cli=program,quiet=True)
        if backend in ref:
            assert film == ref[backend], (label,backend,"RGBA or geometry diverged")
        else:
            ref[backend] = film
        report = json.loads((root/label/"result.json").read_bytes())
        stats = report["medium_stats"]["density"]
        if program==CLI:
            layout=stats["layout"]
            assert stats["storage"]==mode and (mode=="auto" or layout==mode)
            size=4*(stats["tile_count"]+64*stats["active_tiles"]) if layout=="sparse" else stats["bytes"]
            assert stats["render_bytes"]==size
            if backend=="metal":
                assert f"bytes={size} storage={layout}" in (root/(label+".log")).read_text()
        return gpu,stats
    if before and name!="wisps":
        run("auto","previous",program=before)
    for mode in times:
        run(mode,"warm")
    for i in range(rounds):
        for mode in list(times)[::1 if i%2==0 else -1]:
            times[mode].append(run(mode,i)[0])
    _,info = run("auto","selected")
    assert info["layout"]==("sparse" if name in ("empty","4","16") else "dense")
    for mode in times:
        run(mode,"cpu",backend="cpu")
    if name not in ("wisps","oblique"):
        expected=math.exp(-.8) if name!="empty" else 1
        for backend,(film,_) in ref.items():
            error=max(abs(x-expected) for i,x in enumerate(array('f',film)) if i%4!=3)
            assert error<2e-6,(name,backend,error)
    dense,sparse=(median(v) for v in times.values())
    print(f"{name} cells {info['active_cells']} tiles {info['active_tiles']}/{info['tile_count']} "
          f"auto {info['layout']} dense {info['bytes']} sparse {4*(info['tile_count']+64*info['active_tiles'])} B "
          f"GPU {dense:.3f} / {sparse:.3f} ms {dense/sparse:.2f}x, exact RGBA and geometry",flush=True)
    print(times,flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--before",type=Path,help="Previous CLI with original shaders for custom fields")
    p.add_argument("--rounds",type=int,default=6)
    args=p.parse_args()
    if args.rounds<1:
        p.error("At least one timed round")
    for case in ("empty","4","16","64","scattered","oblique","wisps"):
        with tempfile.TemporaryDirectory(dir=ROOT/"build") as temp:
            compare(Path(temp),case,args.before.resolve() if args.before else None,args.rounds)
