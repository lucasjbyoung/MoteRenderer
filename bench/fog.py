"""Compare Solstice with no fog or added RGB fog, optionally checking an earlier worker."""
import argparse
from array import array
import json
import math
from pathlib import Path
from statistics import mean, median
import tempfile

from strands import CLI, ROOT, draw


def compare(folder, earlier):
    # No medium in these scenes. Keep all materials and settings fixed.
    for name in ("studio","stillwater"):
        ref=None
        times=[[],[]]
        w,h=(160,120) if name=="studio" else (320,200)
        for i in range(7):
            for k in ((1,0) if i%2 else (0,1)):
                film,gpu=draw(folder,ROOT/f"fixtures/{name}.mote",f"{name}-{i}-{k}",w,h,256,
                              cli=(earlier,CLI)[k],quiet=True)
                if ref is None:
                    ref=film
                assert film==ref,(name,i,k)
                if i:
                    times[k].append(gpu)
        print(name,"exact colour and geometry, GPU median ms",*[round(median(t),3) for t in times],flush=True)


def convergence(folder, scene, colour=False):
    """Measure noise on linear films against a separate finite-sample estimate."""
    def rgb(spp,seed):
        (raw,_),_=draw(folder,scene,f"quality-{spp}-{seed}",128,80,spp,seed=seed,quiet=True)
        values=[x for i,x in enumerate(array("f",raw)) if i%4!=3]
        assert all(math.isfinite(x) for x in values)
        return values
    reference=rgb(8192,2026)
    norm=sum(x*x for x in reference)
    name = "RGB Solstice" if colour else "Solstice"
    print(f"{name} Metal 128x80 8192 spp seed 2026 linear RGB mean {mean(reference):.8f}",flush=True)
    for spp in (64,256,1024):
        errors=[]
        for seed in (42,7919,15838):
            film=rgb(spp,seed)
            errors.append(sum((x-y)**2 for x,y in zip(film,reference))/norm)
        print(f"{spp} spp RMS relative L2 {math.sqrt(mean(errors)):.7f}",flush=True)


def measure(folder,colour=False,earlier=None):
    scene=ROOT/"fixtures/solstice.mote"
    doc=json.loads(scene.read_bytes())
    if colour:
        doc["medium"].update(absorption=[.24,.08,.02],scattering=[.02,.05,.09],emission=[.11,.032,.008])
        names=("grey","rgb")
    else:
        del doc["medium"]
        names=("dry","grey")
    alternative=folder/"variant.mote"
    alternative.write_text(json.dumps(doc))
    sources=(scene,alternative) if colour else (alternative,scene)
    for backend,w,h,spp in [("cpu",128,80,64),("metal",128,80,64),("metal",480,300,256)]:
        render,gpu=[[],[]],[[],[]]
        films=[None,None]
        for i in range(6):
            for k in ((1,0) if i%2 else (0,1)):
                name=f"{backend}-{w}-{i}-{k}"
                film,ms=draw(folder,sources[k],name,w,h,spp,backend,quiet=True)
                if i==0:
                    films[k]=film
                    continue
                assert film==films[k],name
                render[k].append(json.loads((folder/name/"result.json").read_bytes())["render_ms"])
                if ms is not None:
                    gpu[k].append(ms)
        assert films[0][0]!=films[1][0] and films[0][1]==films[1][1]
        if colour and earlier:
            old,_=draw(folder,scene,f"old-{backend}-{w}",w,h,spp,backend,cli=earlier,quiet=True)
            assert old==films[0],"Grey fog changed"
        for k in (0,1):
            print(f"{backend} {w}x{h} {spp} spp seed 42 {names[k]} replay identical, "
                  f"median render {median(render[k]):.3f} ms"+
                  (f", GPU beauty {median(gpu[k]):.3f} ms" if gpu[k] else ""),flush=True)
    return alternative if colour else scene


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--colour",action="store_true",help="Compare original Solstice to the guide's RGB settings")
    parser.add_argument("--convergence",action="store_true",help="Also compare three seeds to 8192 spp")
    parser.add_argument("--before",type=Path,help="Earlier worker with its matching shader sources")
    args=parser.parse_args()
    with tempfile.TemporaryDirectory(dir=ROOT/"build") as tmp:
        if args.before:
            assert args.before.resolve()!=CLI.resolve()
            compare(Path(tmp),args.before.resolve())
        medium = measure(Path(tmp),args.colour,args.before.resolve() if args.before else None)
        if args.convergence:
            convergence(Path(tmp),medium,args.colour)
