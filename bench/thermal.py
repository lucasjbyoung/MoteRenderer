"""Measure temperature transport and optionally check an external 1 nm observer."""
from array import array
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
from statistics import median
import subprocess
from tempfile import TemporaryDirectory

from strands import ROOT, draw


def observer(folder,path):
    # Optional independent input, never part of a build. See docs/DEPENDENCIES.md.
    assert hashlib.sha256(path.read_bytes()).hexdigest()=="fa663e3535a7e0763a745993a1f0a192eb0275ac46ad2d1befd7626841e713c1"
    with path.open() as f:
        rows=[list(map(float,line)) for line in csv.reader(f)]
    assert len(rows)==471
    weights=[(1.438776877503934e7/nm,(560/nm)**5,x,y,z) for nm,x,y,z in rows]
    def xyz(t):
        a=b=c=0.
        for exponent,factor,x,y,z in weights:
            power=factor/math.expm1(exponent/t)
            a+=x*power
            b+=y*power
            c+=z*power
        return a,b,c
    reference=xyz(3000)[1]
    probe=folder/"observer"
    subprocess.run(["clang++","-std=c++17","-O2","-ffp-contract=off","-I",ROOT/"src","-x","c++","-","-o",probe],
                   input="""#include "temperature.h"
#include <cstdio>
int main() {
    for(int k=1000;k<=12000;++k) {
        auto rgb=mote::blackbodyRGB(k);
        fwrite(&rgb,sizeof(float),3,stdout);
    }
}""",text=True,check=True)
    values=array("f",subprocess.check_output([probe]))
    assert len(values)==11001*3
    def luminance(v):
        return .21263901*v[0]+.71516868*v[1]+.07219232*v[2]
    errors=[]
    for i,t in enumerate(range(1000,12001)):
        x,y,z=[a/reference for a in xyz(t)]
        rgb=[max(0,3.24096994*x-1.53738318*y-.49861076*z),max(0,-.96924364*x+1.87596750*y+.04155506*z),
             max(0,.05563008*x-.20397696*y+1.05697151*z)]
        expected=[v*y/luminance(rgb) for v in rgb]
        actual=values[3*i:3*i+3]
        errors.append((math.dist(actual,expected)/math.hypot(*expected),abs(luminance(actual)/y-1),t))
    for i,name in enumerate(("linear RGB","Y")):
        peak=max(errors,key=lambda e:e[i])
        print(name,"relative error",peak[i],"at",peak[2],"K, median",median(e[i] for e in errors))
        assert peak[i]<.008
    for t in (1000,1800,2200,3000,6500,12000):
        print(t,"K RGB and Y relative errors",errors[t-1000][:2])


def reflection(root):
    # Force the ordered walk to see a constant source in a reflective part
    # of Ember. Compare with the original homogeneous source on each device.
    from runpy import run_path
    doc=run_path(str(ROOT/"fixtures/ember.py"))["study"]()
    fog=doc["medium"]
    path=root/"ember.mote"
    cli=ROOT/"build/mote-render"
    for backend in ("cpu","metal"):
        folder=root/backend
        folder.mkdir()
        for mode in ("ramp","manual"):
            if mode=="ramp":
                fog.pop("emission",None)
                fog["temperature"]=dict(kelvin=3000,base_kelvin=3000,strength=1)
            else:
                del fog["temperature"]
                fog["emission"]=[1.769931078,.8447036743,.2706384659]
            path.write_text(json.dumps(doc))
            subprocess.run([cli,"render",path,"--width","320","--height","320",
                            "--region","134","221","16","16","--backend",backend,
                            "--spp","512","--seed","42","--hit-order","stable",
                            "--format","raw","--aovs","geometry","--output",folder/mode],
                           check=True,stdout=subprocess.DEVNULL)
        report=json.loads(subprocess.check_output([cli,"compare",folder/"manual",folder/"ramp"]))
        print(backend,"Ember constant source vs ramp relative L2",report["relative_l2"])
        assert report["relative_l2"]<1e-6
        assert (folder/"manual/frame.geom").read_bytes()==(folder/"ramp/frame.geom").read_bytes()


def measure(folder,before):
    doc=json.loads((ROOT/"fixtures/solstice.mote").read_bytes())
    field=dict(profile="wisps",scale=1.5)
    doc["medium"]["density"]=field
    wind=dict(keys=[dict(time=1)],velocity=dict(vector=[0,.18125,0]))
    doc["animation"]=dict(start=1,end=49,frame=25,tracks=[],density=wind)
    heat=dict(kelvin=2200,base_kelvin=1200,strength=.25)
    path=folder/"study.mote"
    modes={"manual":None,"uniform":dict(kelvin=2200,strength=.25),"dense":heat,"sparse":heat}
    for backend,w,h,spp in (("cpu",80,50,16),("metal",480,300,64)):
        films={}
        times={name:[] for name in modes}
        for sweep in range(6 if backend=="metal" else 1):
            for name in (reversed(modes) if sweep%2 else modes):
                field["storage"]="sparse" if name=="sparse" else "dense"
                if modes[name] is None:
                    doc["medium"].pop("temperature",None)
                else:
                    doc["medium"]["temperature"]=modes[name]
                tag=f"{backend}-{sweep}-{name}"
                path.write_text(json.dumps(doc))
                film,gpu=draw(folder,path,tag,w,h,spp,backend=backend,quiet=True)
                assert film==films.setdefault(name,film)
                report=json.loads((folder/tag/"result.json").read_bytes())
                if sweep:
                    times[name].append((gpu,report["performance"]["load_ms"],report["render_ms"]))
                elif name=="manual":
                    if before:
                        old,_=draw(folder,path,tag+"-old",w,h,spp,backend=backend,cli=before,quiet=True)
                        assert old==film
                    doc["medium"]["temperature"]=dict(heat,strength=0)
                    path.write_text(json.dumps(doc))
                    zero,_=draw(folder,path,tag+"-zero",w,h,spp,backend=backend,quiet=True)
                    assert zero==film
                if not sweep and backend=="metal":
                    print(name,"grid bytes",report["medium_stats"]["density"]["render_bytes"])
        assert len({v[1] for v in films.values()})==1
        assert len({v[0] for v in films.values()})==3 and films["sparse"]==films["dense"]
        print(backend,"zero replay, geometry, changed heat and identical grid outputs PASS")
        if backend=="metal":
            for name,rows in times.items():
                print(name,len(rows),"medians ms (GPU, load, render)",
                      [round(median(column),3) for column in zip(*rows)])


def fire(folder,before):
    """Time the same Ember field with each shared colour response."""
    from runpy import run_path
    schema=json.loads(subprocess.check_output([ROOT/"build/mote-render","schema"]))
    field=schema["snapshot"]["properties"]["medium"]["properties"]["temperature"]
    presets=field["properties"]["colour_ramp"]["x-mote-presets"]
    doc=run_path(str(ROOT/"fixtures/ember.py"))["study"]()
    source=folder/"colour.mote"
    heat=doc["medium"]["temperature"]
    for device in ("cpu","metal"):
        times={name:[] for name in ["Blackbody",*sorted(presets)]}
        films={}
        for sweep in range(4):
            for name in (reversed(times) if sweep%2 else times):
                heat.pop("colour_ramp",None)
                if name in presets:
                    heat["colour_ramp"]=presets[name]
                source.write_text(json.dumps(doc,separators=(",",":")))
                tag=f"{device}-{name}-{sweep}"
                args=(folder,source,tag,128,128,32)
                film,gpu=draw(*args,backend=device,quiet=True)
                assert film==films.setdefault(name,film)
                info=json.loads((folder/tag/"result.json").read_bytes())
                temperature=info["medium_stats"]["temperature"]
                assert temperature["response"]==("ramp" if name in presets else "blackbody")
                assert temperature["extra_bytes"]==3*64**3*4
                if sweep:
                    times[name].append((info["render_ms"],gpu or 0))
                elif before and name=="Blackbody":
                    old,_=draw(folder,source,tag+"-old",128,128,32,device,before,quiet=True)
                    assert old==film
        assert len({v[0] for v in films.values()})==len(times)
        assert len({v[1] for v in films.values()})==1
        for name,values in times.items():
            print(device,name,"median render and GPU ms",*[round(median(x),3) for x in zip(*values)])
        print(device,"Ember raw repeats, distinct colours and fixed geometry PASS")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--before",type=Path)
    parser.add_argument("--cie",type=Path,help="Original CIE 1931 2 degree CSV, optional")
    parser.add_argument("--fire-only",action="store_true")
    parser.add_argument("--observer-only",action="store_true")
    args=parser.parse_args()
    if args.observer_only and not args.cie:
        parser.error("--observer-only needs --cie")
    with TemporaryDirectory(dir=ROOT/"build") as folder:
        if args.cie:
            observer(Path(folder),args.cie)
        if not args.observer_only:
            fire(Path(folder),args.before)
        if not args.observer_only and not args.fire_only:
            measure(Path(folder),args.before)
            reflection(Path(folder))
