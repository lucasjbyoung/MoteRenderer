"""Relative-index rough glass inside a second closed, absorbing dielectric."""
import argparse
from math import cos, exp, fsum, log, pi, radians, sin, sqrt
from pathlib import Path
from tempfile import TemporaryDirectory
from statistics import median
import json
import struct
import subprocess

from facets import compare, estimate, reference
from rough import chart, render, check_geometry, ROOT, CLI, SEEDS, box

CRYSTAL, LIQUID = 1.52, 1.33


def layers(angle, width, inside, outer=CRYSTAL, inner=LIQUID):
    # The camera and all three detectors sit inside the enclosing box.
    doc,params=chart(angle,width,inside,index=inner/outer)
    doc["materials"][0].update(ior=inner,glass_scattering="nested")
    doc["materials"].append(dict(kind="dielectric",color=[1]*3,ior=outer))
    doc["meshes"].append(box([-7,-7,-2],[7,7,2]))
    doc["instances"].append(dict(mesh=1,material=1))
    return doc,params


def draw(folder,doc,backend,seed,inside,spp=512):
    film,geom,info,_=render(folder,doc,backend,seed,spp=spp,order="stable")
    stats=info["interior_stats"]
    assert stats["camera_instance"]==(1 if inside else 2),stats
    row=next(r for r in stats["boundaries"] if r["instance"]==1)
    assert row["outside_instance"]==2
    assert abs(row["inside_ior"]-doc["materials"][0]["ior"])<2e-7
    assert abs(row["outside_ior"]-doc["materials"][1]["ior"])<2e-7
    check_geometry(geom,False)
    return film,geom


def detectors(folder,seeds,check):
    errors=[]
    cases=[(45,.35,False),(70,.7,True)]
    if not check:
        cases.extend([(0,.35,False),(59,.25,False),(65,.25,False),(25,.2,True)])
    for angle,alpha,inside in cases:
        doc,params=layers(angle,alpha,inside)
        # Normal incidence at 1.33/1.52 needs finer slope quadrature
        # to meet the same drift tolerance around total reflection.
        targets,_=reference(params,1<<(18 if check else 21),grid=2048 if angle==0 else 1024)
        pair=[]
        for backend in ("cpu","metal"):
            channels=[[],[],[]]
            for seed in seeds:
                rgba,_=draw(folder,doc,backend,seed,inside)
                for c in range(3):
                    channels[c].extend(rgba[c::4])
            samples=list(map(estimate,channels))
            for i in range(3):
                errors.append(compare(samples[i],targets[i],(angle,inside,backend,i)))
            pair.append([m for m,_ in samples])
        gap=max(abs(v-w) for v,w in zip(*pair))
        assert gap<3e-4,(params,gap)
        print("Split",angle,alpha,"inside",inside,"disk and Metal",*[list(map(lambda x:round(x,7),v))
              for v in ([m for m,_ in targets],pair[1])],"paired",gap,flush=True)
    print("Maximum independent error",max(errors))


def points(folder,seeds):
    # Blue measures the unattenuated response. Red and green each
    # measure distance through a different medium on the same path.
    for transmit in (False,True):
        for backend in ("cpu","metal"):
            lobes=[]
            errors=[]
            for reverse in (False,True):
                a,b=(20,60) if reverse else (60,20)
                inside=transmit and reverse
                doc,_=layers(a,.7,inside)
                doc["materials"][0]["absorption"]=[0,2,0]
                doc["materials"][1]["absorption"]=[3,0,0]
                t=.1/cos(radians(a))
                distances=[.25,t] if inside else [t,.25] if transmit else [t+.25,0.]
                c=cos(radians(b))
                doc["lights"]=[dict(kind="point",center=[.25*sin(radians(b)),0,(-.25 if transmit else .25)*c],
                                    intensity=[.0625]*3)]
                scale=c*((LIQUID/CRYSTAL)**2 if transmit and reverse else 1)
                channels=[[],[],[]]
                for seed in seeds:
                    film,_=draw(folder,doc,backend,seed,inside)
                    for k in range(3):
                        channels[k].extend(x/scale for x in film[k::4])
                blue=estimate(channels[2])
                assert blue[0]>0
                for k,rate in enumerate((3,2)):
                    length=-log(estimate(channels[k])[0]/blue[0])/rate
                    errors.append(abs(length-distances[k]))
                lobes.append(blue)
            compare(*lobes,(transmit,backend))
            assert max(errors)<1e-5,errors
            print("Point transmission",transmit,backend,*lobes,"worst length error",max(errors),flush=True)


def matched(folder):
    # With equal indices only Beer attenuation remains. Index equality
    # must preserve the change of medium on both sides of the surface.
    for inside in (False,True):
        doc,_=layers(45,.7,inside,inner=CRYSTAL)
        doc["materials"][0]["absorption"]=[0,2,0]
        doc["materials"][1]["absorption"]=[3,0,0]
        doc["lights"]=[dict(center=[0,0,-.25],u=[4,0,0],v=[0,4,0],emission=[1]*3)]
        steps=[x/cos(pi/4) for x in ((.25,.1) if inside else (.1,.25))]
        target=[exp(-3*steps[0]),exp(-2*steps[1]),1.]
        for backend in ("cpu","metal"):
            mat=doc["materials"][0]
            mat.update(ior=CRYSTAL,alpha=.7)
            a=draw(folder,doc,backend,42,inside,spp=32)
            mat.update(alpha=0)
            assert a==draw(folder,doc,backend,42,inside,spp=32)
            error=max(abs(x-target[i%4]) for i,x in enumerate(a[0]) if i%4!=3)
            assert error<8e-6,error
            # Approach from both sides with the adjacent stored indices.
            bits=struct.unpack("<I",struct.pack("<f",CRYSTAL))[0]
            for delta in (-1,1):
                mat.update(alpha=.7,ior=struct.unpack("<f",struct.pack("<I",bits+delta))[0])
                near=draw(folder,doc,backend,42,inside,spp=32)
                assert near!=a and near[1]==a[1]
                difference=max(abs(fsum(near[0][k::4])/len(near[0][k::4])-target[k]) for k in range(3))
                assert difference<2e-4,difference
            print("Matched through both media",inside,backend,"worst pixel",error,flush=True)


def stress():
    # Compare every exit, including paths that miss a finite detector.
    def moments(row,n):
        steps,squares,reflected,z,z2,highest=row
        assert 1<=highest<=32768
        def pair(total,total2):
            m=total/n
            return m,sqrt(max(0,total2/n-m*m)/(n-1))
        return pair(steps,squares),pair(reflected,reflected),pair(z,z2)
    cases=[]
    for line in subprocess.check_output([ROOT/"build/facet-stress"],text=True).splitlines():
        if not line.startswith("Moments "):
            print(line,flush=True)
            continue
        a,b,angle,n,*data=map(float,line.split()[1:])
        assert n==32768 and data[-2]<=16384
        cases.append((a,b,angle,int(n),data))
    assert len(cases)==12
    queries="".join(f"{angle} 1 {b/a:.17g} {n}\n" for a,b,angle,n,_ in cases)
    lines=subprocess.check_output([ROOT/"build/facet-reference","--orders"],input=queries,text=True)
    for (a,b,angle,n,data),line in zip(cases,lines.splitlines(),strict=True):
        disk=moments(map(float,line.split()),n)
        gpu=moments(data[:-1],n)
        for k,(expected,actual) in enumerate(zip(disk,gpu)):
            compare(expected,actual,(a,b,angle,k),allowance=1e-8)
        print("Grazing",a,b,angle,"max",int(data[-2]),"over 256",int(data[-1]),
              "disk, Metal",[(round(p[0],10),round(q[0],10)) for p,q in zip(disk,gpu)],flush=True)
    print("Grazing orders, reflection probability and signed exit cosine PASS")


def stillwater(folder):
    doc=json.loads((ROOT/"fixtures/stillwater.mote").read_bytes())
    doc.update(width=320,height=200)
    times={name:[] for name in ("smooth","nested")}
    films={}
    for index in range(7):
        for mode in (list(times) if index%2==0 else list(reversed(times))):
            doc["materials"][1].update(alpha=.2 if mode=="nested" else 0,glass_scattering="nested")
            source=folder/"stillwater.mote"
            source.write_text(json.dumps(doc))
            with TemporaryDirectory(dir=folder) as tmp:
                out=Path(tmp)/"out"
                subprocess.run([CLI,"render",source,"--output",out,"--spp","128","--seed","42",
                                "--backend","metal","--format","raw","--hit-order","stable","--aovs","geometry"],
                               check=True,stdout=subprocess.DEVNULL)
                pair=[(out/("frame."+ext)).read_bytes() for ext in ("rgba","geom")]
                if index:
                    assert pair==films[mode]
                    times[mode].append(json.loads((out/"result.json").read_bytes())["performance"]["metal"]["beauty_ms"])
                else:
                    films[mode]=pair
    assert films["smooth"][0]!=films["nested"][0] and films["smooth"][1]==films["nested"][1]
    print("Stillwater beauty ms", {m:median(t) for m,t in times.items()},"stable raw replay PASS")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check",action="store_true")
    p.add_argument("--stillwater",action="store_true")
    p.add_argument("--stress",action="store_true")
    args=p.parse_args()
    if args.stress:
        stress()
        raise SystemExit
    with TemporaryDirectory(dir=ROOT/"build") as work:
        folder=Path(work)
        seeds=SEEDS[:1] if args.check else SEEDS
        matched(folder)
        detectors(folder,seeds,args.check)
        points(folder,seeds)
        if args.stillwater:
            stillwater(folder)
    print("Nested rough glass PASS")
