"""Compare native animated mist with static fog, then layer two real cache sequences."""
import argparse
from copy import deepcopy
from array import array
import json
import math
from pathlib import Path
from statistics import median
import subprocess
from tempfile import TemporaryDirectory

ROOT=Path(__file__).resolve().parents[1]
CLI=ROOT/"build/mote-render"


def layer(doc):
    m=doc["medium"]
    box={k:m[k] for k in ("center","size","rotation","albedo","g") if k in m}
    m.update(second=dict(box,extinction=.5*m["extinction"] or .05),overlap="add")
    return doc


def cases(args):
    doc=json.loads((ROOT/"fixtures/studio.mote").read_bytes())
    doc.pop("light")
    doc.update(camera=dict(eye=[0,0,2],forward=[0,0,-1],right=[.48,0,0],up=[0,.3,0]),
               instances=[dict(mesh=0,material=0,mask=0)],
               environment=dict(width=1,height=1,pixels=[[.2,.4,.7]]),
               medium=dict(center=[0,0,0],size=[3,2,1],extinction=.7,albedo=.65,g=.2,
                           density=dict(profile="wisps",storage="sparse",scale=1.5)))
    layer(doc)
    if args.before:
        yield "before",args.before,doc
    yield "pair",CLI,doc
    # Compare the second grid against an equal-sized uniform bank. The
    # second field is rotated to prevent accidental index-wise blending.
    dual=deepcopy(doc)
    second=dual["medium"]["second"]
    second.update(rotation=[13,-27,8],density=dict(profile="billows",storage="dense"),g=-.25)
    yield "two-dense",CLI,dual
    second["density"]["storage"]="sparse"
    yield "two-sparse",CLI,dual
    moving=deepcopy(dual)
    pair=dict(first=dict(keys=[dict(time=1)],velocity=dict(vector=[0,.125,0])))
    moving["animation"]=dict(start=1,end=49,frame=25,tracks=[],fps=[24,1],density_pair=pair)
    yield "one-wind",CLI,moving
    pair["second"]=dict(keys=[dict(time=1)],velocity=dict(vector=[0,-.125,0]))
    yield "two-winds",CLI,moving
    moving["animation"]["shutter"]=dict(open=-1,close=1,slices=4,pattern="midpoint")
    yield "two-blur",CLI,moving
    second["temperature"]=dict(kelvin=1900,strength=.5,weighting="independent")
    dual["medium"]["temperature"]=dict(base_kelvin=1200,kelvin=3000,strength=.25)
    yield "two-hot",CLI,dual
    yield "two-hot-blur",CLI,dict(dual,animation=moving["animation"])
    track=dict(keys=[dict(time=1),dict(time=49,offset=[0,8,0])])
    doc["animation"]=dict(start=1,end=49,frame=25,tracks=[],density=track)
    yield "keys",CLI,doc
    track["velocity"]=dict(vector=[0,.125,0])
    yield "wind",CLI,doc
    doc["animation"]["shutter"]=dict(open=-1,close=1,slices=4,pattern="midpoint")
    yield "shutter",CLI,doc
    doc["medium"]["temperature"]=dict(base_kelvin=1200,kelvin=3000,strength=.25)
    yield "hot",CLI,doc
    if args.vdb:
        for name in ("Cinder","Beacon"):
            paths=sorted((ROOT/"build/guide-cache").glob(name+"-0?.vdb"))
            assert len(paths)==5,"Generate Cinder and Beacon first"
            cmd=[CLI,"import-vdb",paths[0],"--velocity-grid","vel","--temperature-grid","temperature",
                 "--temperature-mode","normalized","--strength","2","--frame-step","4"]
            if name=="Beacon":
                cmd+=["--flame-grid","flame"]
            for path in paths[1:]:
                cmd+=["--next",path]
            shot=json.loads(subprocess.check_output(cmd))
            shot["animation"]["frame"]=8.5
            yield name,CLI,shot
            yield name+"-bank",CLI,layer(shot)


def benchmark(folder,args):
    paths={}
    for name,worker,shot in cases(args):
        source=folder/(name+".mote")
        source.write_text(json.dumps(shot,separators=(",",":")))
        paths[name]=(worker,source)
    films={}
    for backend in ("cpu","metal"):
        stats={name:[] for name in paths}
        for trial in range(4):
            for name in (list(paths) if trial%2 else reversed(paths)):
                worker,source=paths[name]
                out=folder/f"{backend}-{name}-{trial}"
                subprocess.run([worker,"render",source,"--backend",backend,"--width","160","--height","100",
                                "--format","raw","--spp","32","--seed","42","--depth","4","--aovs","none",
                                "--output",out],check=True,stdout=subprocess.DEVNULL)
                report=json.loads((out/"result.json").read_bytes())
                raw=(out/"frame.rgba").read_bytes()
                assert films.setdefault((name,backend),raw)==raw
                p=report["performance"]
                cost=p["metal"]["beauty_ms"] if backend=="metal" else p["integration_ms"]
                if trial:
                    stats[name].append([p["load_ms"],report["render_ms"],p["integration_ms"],cost])
                if trial==0 and backend=="cpu":
                    density=report["medium_stats"]["density"]
                    other=report["medium_stats"].get("second",{}).get("density",{})
                    print(name,"grid",density["render_bytes"],"second",other.get("render_bytes",0),"density keys",sum(d.get("motion",{}).get("key_bytes",0) for d in (density,other)))
        if args.before:
            assert films["before",backend]==films["pair",backend]
        assert films["two-dense",backend]==films["two-sparse",backend]
        assert len({films[variant,backend] for variant in ("pair","two-dense","two-hot")})==3
        variants=("two-sparse","one-wind","two-winds","two-blur","two-hot","two-hot-blur")
        assert len({films[name,backend] for name in variants})==len(variants)
        for name,rows in stats.items():
            print(backend,name,"load / render / integration / device ms",
                  " ".join(f"{median(col):.2f}" for col in zip(*rows)))
        for name in ("Cinder","Beacon"):
            if args.vdb:
                assert films[name,backend]!=films[name+"-bank",backend]
    for name in paths:
        a,b=([x for i,x in enumerate(array("f",films[name,backend])) if i%4!=3] for backend in ("cpu","metal"))
        error=math.sqrt(math.fsum((x-y)**2 for x,y in zip(a,b))/math.fsum(x*x for x in a))
        assert math.isfinite(error) and error < 0.01,(name,error)
        print(name,"relative RGB L2",error)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before",type=Path)
    parser.add_argument("--vdb",action="store_true")
    with TemporaryDirectory(dir=ROOT/"build") as temp:
        benchmark(Path(temp),parser.parse_args())
