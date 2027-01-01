"""Split detectors, balanced sky and reverse point lights for multiple scattering."""
import argparse
from math import cos, fsum, hypot, pi, radians, sin, sqrt
import json
import struct
from pathlib import Path
from statistics import median, stdev
import subprocess
from tempfile import TemporaryDirectory

from rough import CASES, CLI, ROOT, SEEDS, chart, check_geometry, render


def estimate(rows):
    return fsum(rows)/len(rows), stdev(rows)/sqrt(len(rows))


def compare(a, b, context, allowance=1e-4):
    gap = abs(a[0]-b[0])
    assert gap < 6*hypot(a[1], b[1])+allowance, (context, a, b, gap)
    return gap


def reference(params, count, grid=1024):
    angle, width, ratio, bound, split = params
    text = f"{angle} {width} {ratio} {count}\n"
    row = subprocess.check_output([ROOT/"build/facet-reference"],input=text,text=True)
    *bins, longest = map(int,row.split())
    assert len(bins)==8 and sum(bins[:4])==count and all(0<=b<=a for a,b in zip(bins,bins[4:]))
    # Compare the independent disk walk to the deterministic slope integral
    # after analytically integrating the first collision's height.
    rows = [" ".join(map(str,(*params,n))) for n in (grid,2*grid)]
    coarse, fine = [list(map(float,line.split())) for line in subprocess.check_output(
        [ROOT/"build/rough-reference","--correlated"],input="\n".join(rows),text=True).splitlines()]
    drift = max(abs(a-b) for a,b in zip(coarse,fine))
    assert drift<2e-5 and abs(fine[4]-1)<2e-6, (params,drift,fine)
    def proportion(n):
        p = n/count
        return p, sqrt(p*(1-p)/count)
    for i, n in enumerate([*bins[4:7],sum(bins[4:])]):
        compare(proportion(n),(fine[i],0),(params,i),2*drift+2/count)
    if angle==75 and width==.7 and ratio==1.5:
        # Brightness compensation cannot recover the angular split.
        assert fine[0]/fine[3]<.05 and bins[0]/count>.3
        print("Left detector, renormalised first order vs walk", fine[0]/fine[3],bins[0]/count)
    return [proportion(n) for n in bins[:3]],longest


def split_tests(folder,seeds,check):
    times = {"cpu":[], "metal":[], "beauty":[]}
    errors = []
    for case in (CASES[2:3]+CASES[-1:] if check else CASES):
        doc,params = chart(*case)
        doc["materials"][0]["glass_scattering"]="multiple"
        targets, longest = reference(params,1 << (18 if check else 21))
        results = []
        for backend in ("cpu","metal"):
            channels = [[],[],[]]
            for seed in seeds:
                film,geom,info,_ = render(folder,doc,backend,seed)
                check_geometry(geom,False)
                for c,samples in enumerate(channels):
                    samples.extend(film[c::4])
                times[backend].append(info["render_ms"])
                if backend=="metal":
                    times["beauty"].append(info["performance"]["metal"]["beauty_ms"])
            rgb = list(map(estimate,channels))
            for i,(m,t) in enumerate(zip(rgb,targets)):
                errors.append(compare(m,t,(case,backend,i)))
            results.append([m[0] for m in rgb])
        delta=max(abs(a-b) for a,b in zip(*results))
        assert delta<3e-4,(case,delta)
        print(case,"disk, CPU, Metal",*[list(map(lambda x:round(x,7),row)) for row in
              [[v[0] for v in targets],*results]],"paired",delta,"longest reference",longest,flush=True)
    print("Worst independent difference",max(errors),"median ms",{k:median(v) for k,v in times.items()})


def furnace(folder,check):
    # Rotate the interface to Y up. Put eta^2 radiance on the opposite
    # hemisphere, so every path returns unit radiance regardless of order.
    cases = [(75,.7,1.5),(39,.25,1/1.5),(89,1.,1/1.01)]
    if not check:
        cases += [(0,.02,3.),(89,1.,1.01),(60,.45,1/3)]
    for angle,width,ratio in cases:
        doc,_ = chart(angle,width,ratio<1)
        doc.pop("lights")
        doc["materials"][0].update(ior=max(ratio,1/ratio),glass_scattering="multiple")
        doc["camera"]={k:[x,z,-y] for k,(x,y,z) in doc["camera"].items()}
        q=[0,1,2,0,2,3]
        doc["meshes"]=[dict(vertices=[[-5,0,5],[5,0,5],[5,0,-5],[-5,0,-5]],
                            indices=q if ratio>1 else q[::-1])]
        doc["environment"]=dict(width=1,height=2,pixels=[[1]*3,[ratio**2]*3])
        for backend in ("cpu","metal"):
            for bsdf in (True,False):
                if bsdf: doc["environment"]["sampling"]="bsdf"
                else: doc["environment"].pop("sampling")
                film,_,_,_ = render(folder,doc,backend)
                m=estimate(film[::4])
                if bsdf:
                    assert max(abs(x-1) for x in film[::4])<2e-6,(angle,ratio,backend,m)
                else:
                    compare(m,(1,0),(angle,ratio,backend))
            print("Furnace",angle,width,ratio,backend,"sky MIS",m,flush=True)


def opaque(folder):
    # The old Metal path returned the back face on 23 centre rays. A
    # point source cannot be seen directly, even when the front is missed.
    doc,_=chart(70,.7,False)
    doc["materials"]=[dict(kind="diffuse", color=[1]*3)]
    c=cos(radians(15))
    doc["lights"]=[dict(kind="point",center=[.25*sin(radians(15)),0,.25*c],intensity=[.0625]*3)]
    depth=.1/cos(radians(70))
    for offset in (0,.137):
        doc["camera"]["eye"][1]=doc["lights"][0]["center"][1]=offset
        for backend,order in (("cpu","fast"),("metal","fast"),("metal","stable")):
            film,geom,_,_=render(folder,doc,backend,spp=64,order=order)
            assert max(abs(x-c/pi) for x in film[::4])<5e-6,(offset,backend,order)
            for hit in struct.iter_unpack("<4f4I",geom):
                assert abs(hit[0]-depth)<1e-5 and hit[3]>.999 and hit[4]==1,hit
    print("Opaque front face, translated control and depth PASS")


def point(folder,seeds):
    # Impulse illumination tests the evaluator without BSDF-hit light
    # contributions. Compare the adjoint after exchanging source and view.
    for transmit in (False,True):
        for a,b in [(25,40),(70,15)]:
            for backend in ("cpu","metal"):
                estimates=[]
                for reverse in (False,True):
                    v,l = (b,a) if reverse else (a,b)
                    doc,_=chart(v,.7,transmit and reverse)
                    doc["materials"][0]["glass_scattering"]="multiple"
                    c=cos(radians(l))
                    doc["lights"]=[dict(kind="point",center=[.25*sin(radians(l)),0,(-.25 if transmit else .25)*c],
                                        intensity=[.0625]*3)]
                    scale=c*(1.5**2 if transmit and reverse else 1)
                    samples=[]
                    for seed in seeds:
                        film,_,_,_=render(folder,doc,backend,seed)
                        samples.extend(x/scale for x in film[::4])
                    estimates.append(estimate(samples))
                assert min(x[0] for x in estimates)>0
                compare(*estimates,(transmit,a,b,backend))
                print("Reverse point",transmit,a,b,backend,*estimates,flush=True)


def mapped(folder):
    # A constant roughness texture must replace a zero scalar and select
    # exactly the same paths as the corresponding positive GGX width.
    doc=json.loads((ROOT/"fixtures/studio.mote").read_bytes())
    doc.update(width=48,height=36)
    mat=dict(kind="dielectric",color=[1]*3,ior=1.5,glass_scattering="multiple")
    doc["materials"][1]=mat
    obj=doc["meshes"][1]
    obj["uv_sets"]=[dict(name="st",values=[[0,0],[1,0],[0,1]],indices=[0,1,2]*(len(obj["indices"])//3))]
    doc["textures"]=[dict(width=1,height=1,space="raw",wrap="repeat",filter="nearest",
                         tiles=[dict(number=1001,pixels=[[.5]*3])])]
    src=folder/"mapped.mote"
    def run(backend,alpha,texture):
        mat["alpha"]=alpha
        if texture: mat["maps"]=dict(roughness=0)
        else: mat.pop("maps",None)
        src.write_text(json.dumps(doc))
        with TemporaryDirectory(dir=folder) as work:
            out=Path(work)/"out"
            subprocess.run([CLI,"render",src,"--backend",backend,"--spp","32","--hit-order","stable",
                            "--aovs","sampling","--noise-permille","80","--min-spp","4","--pilot-spp","16",
                            "--format","raw","--output",out],check=True,stdout=subprocess.DEVNULL)
            info=json.loads((out/"result.json").read_bytes())
            assert info["interior_stats"]["model"]=="isolated"
            assert info["sample_stats"]["pilot_paths"]==16*48*36
            return (out/"frame.rgba").read_bytes(),(out/"frame.stats").read_bytes()
    for layered in (False,True):
        if layered:
            if "openpbr=1" not in subprocess.check_output([CLI,"info"],text=True):
                continue
            doc["materials"][0]=dict(kind="open_pbr_surface",inputs=dict(base_color=[.4,.5,.6]))
        for backend in ("cpu","metal"):
            a,b=run(backend,0,True),run(backend,.25,False)
            assert a==b and a!=run(backend,.7,False)
            print("Mapped glass, adaptive film and moments",backend,"layered",layered,"PASS")


def lake(folder,example):
    # Pair the two modes at the same roughness, shutter and sample count.
    # Warm each pipeline once. Alternate launch order and keep the seed fixed.
    doc=json.loads(example.read_bytes())
    assert doc["materials"][0]["kind"]=="dielectric" and doc["instances"][0]["id"]=="Lake surface"
    doc.update(width=512,height=288)
    data={}
    for n in range(6):
        for mode in (["single","multiple"] if n%2==0 else ["multiple","single"]):
            doc["materials"][0].update(alpha=.2,glass_scattering=mode)
            src=folder/"water.mote"
            src.write_text(json.dumps(doc))
            with TemporaryDirectory(dir=folder) as temp:
                out=Path(temp)/"out"
                subprocess.run([CLI,"render",src,"--backend","metal","--spp","128","--seed","42",
                                "--hit-order","stable","--aovs","geometry","--format","raw","--output",out],
                               check=True,stdout=subprocess.DEVNULL)
                rgba=(out/"frame.rgba").read_bytes()
                geom=(out/"frame.geom").read_bytes()
                perf=json.loads((out/"result.json").read_bytes())["performance"]["metal"]
                if not n:
                    data[mode]=(rgba,geom,[])
                else:
                    assert data[mode][:2]==(rgba,geom)
                    data[mode][2].append(perf["beauty_ms"])
    a,b=data.values()
    assert a[0]!=b[0] and a[1]==b[1]
    for mode,(rgba,_,times) in data.items():
        print("Alpenglow",mode,"median beauty ms",median(times),"stable replay PASS")
    print("Water colour changed, geometry invariant")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check",action="store_true",help="quick check on one seed and two cases")
    parser.add_argument("--lake",type=Path,help="also benchmark the generated Alpenglow.mote")
    args=parser.parse_args()
    seeds=SEEDS[:1] if args.check else SEEDS
    with TemporaryDirectory(dir=ROOT/"build") as work:
        folder=Path(work)
        opaque(folder)
        mapped(folder)
        split_tests(folder,seeds,args.check)
        furnace(folder,args.check)
        point(folder,seeds)
        if args.lake:
            lake(folder,args.lake)
    print("Multiple glass PASS")
