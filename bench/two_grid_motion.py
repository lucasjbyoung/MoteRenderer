"""Check native paired shutters against separate bakes and analytic radiance."""
from array import array
import argparse
import json
import math
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

ROOT=Path(__file__).resolve().parents[1]
CLI=ROOT/"build/mote-render"
TIMES=(.25,.75,1.25,1.75)


def shifted(values,cells):
    # Unit-width overlaps with each destination. Lost mass leaves the volume.
    return [sum(v*max(0,1-abs(i+cells-j)) for i,v in enumerate(values)) for j in range(4)]


def integrate(a,b,rule):
    # Nine eighth-metre slices, viewed from +Z. The overlapping boxes
    # occupy [0,1] and [-1/8,7/8]. Start with white behind both boxes.
    rgb=[1.]*3
    for i in range(-1,8):
        x=a[i//2] if i>=0 and (rule!="second" or i==7) else 0
        y=b[(i+1)//2] if i<7 and (rule!="first" or i<0) else 0
        rate=.5*x+1.25*y
        light=(.75*x,.125*x+.25*y,.5*y)
        response=-math.expm1(-rate/8)/rate if rate else .125
        rgb=[v*math.exp(-rate/8)+q*response for v,q in zip(rgb,light)]
    return rgb


def average(vectors):
    return [sum(row)/len(row) for row in zip(*vectors)]


def run(folder):
    doc=json.loads((ROOT/"fixtures/studio.mote").read_bytes())
    doc.pop("light")
    doc["camera"].update(eye=[0,0,2],right=[1e-5,0,0],up=[0,1e-5,0])
    doc.update(width=8,height=8,instances=[dict(mesh=0,material=0,mask=0)],
               environment=dict(width=1,height=1,pixels=[[1]*3]))
    path=folder/"source.mote"
    def render(out,backend):
        subprocess.run([CLI,"render",path,"--format","raw","--spp","8","--seed","42",
                        "--depth","4","--backend",backend,"--aovs","none","--output",out],
                       check=True,stdout=subprocess.DEVNULL)
        film=array("f",(out/"frame.rgba").read_bytes())
        assert len(film)==8*8*4 and all(map(math.isfinite,film))
        return film

    sources=[]
    def field(z,rate,values,light,speed):
        m=dict(center=[0,0,z],size=[1]*3,extinction=rate,albedo=0,g=0,emission=light,
               density=dict(profile="custom",resolution=[1,1,4],storage="sparse",values=values))
        track=dict(keys=[dict(time=0)],velocity=dict(vector=[0,0,speed]))
        sources.append((m,track))
        clip=dict(start=0,end=2,tracks=[],fps=[2,1],density=track)
        path.write_text(json.dumps(dict(doc,medium=m,animation=clip)))
        for t in TIMES:
            pose=json.loads(subprocess.check_output([CLI,"evaluate",path,"--time",str(t)]))["medium"]
            target=shifted(values,4*speed*t/2)
            assert pose["density"]["values"]==target
            yield pose,target

    for speed in (0,-.5):
        sources.clear()
        left=tuple(field(.5,.5,[0,1,2,3],[.75,.125,0],.5))
        right=tuple(field(.375,1.25,[3,0,1,.5],[0,.25,.5],speed))
        for rule in ("add","first","second"):
            targets=[integrate(x,y,rule) for (_,x),(_,y) in zip(left,right)]
            expected=average(targets)
            collapsed=integrate(average([x for _,x in left]),average([y for _,y in right]),rule)
            bias=max(abs(x-y) for x,y in zip(expected,collapsed))
            if rule=="add":
                assert bias>.001
            for backend in ("cpu","metal"):
                frames=[]
                worst=0
                for idx,((a,_),(b,_)) in enumerate(zip(left,right)):
                    path.write_text(json.dumps(dict(doc,medium=dict(a,second=b,overlap=rule))))
                    out=folder/f"{speed}-{rule}-{backend}-{idx}"
                    film=render(out,backend)
                    frames.append(film)
                    worst=max(worst,max(abs(v-targets[idx][j%4]) for j,v in enumerate(film) if j%4!=3))
                error=max(abs(v-expected[j%4]) for j,v in enumerate(average(frames)) if j%4!=3)
                assert max(worst,error)<2e-6,(backend,speed,rule,worst,error)
                (m,first),(n,second)=sources
                pair=dict(first=first)
                if speed:
                    pair["second"]=second
                clip=dict(start=0,end=2,frame=1,fps=[2,1],tracks=[],density_pair=pair,
                          shutter=dict(open=-1,close=1,slices=4,pattern="midpoint"))
                path.write_text(json.dumps(dict(doc,medium=dict(m,second=n,overlap=rule),animation=clip)))
                out=folder/f"{speed}-{rule}-{backend}-native"
                native=render(out,backend)
                stats=json.loads((out/"result.json").read_bytes())["medium_stats"]
                for bank,moves in ((stats,True),(stats["second"],bool(speed))):
                    motion=bank["density"].get("motion")
                    assert bool(motion)==moves
                    if moves:
                        assert motion["velocity"]["escaped_sum"]>0
                actual=max(abs(v-expected[j%4]) for j,v in enumerate(native) if j%4!=3)
                delta=max(abs(v-u) for v,u in zip(native,average(frames)))
                assert max(actual,delta)<2e-6,(backend,speed,rule,actual,delta)
                print(backend,speed,rule,"worst pose",worst,"shutter",error,"native",actual,
                      "vs bakes",delta,"collapsed bias",bias)


def capacity(folder):
    # Measure a fresh worker, including its framework overhead. macOS time
    # reports peak resident bytes. This is separate from packed buffer sizes.
    doc=json.loads((ROOT/"fixtures/studio.mote").read_bytes())
    doc.pop("light")
    def track(sign):
        return dict(keys=[dict(time=i,offset=[0,sign*i,0]) for i in range(8)],
                    velocity=dict(vector=[0,sign*.125,0]))
    pair=dict(first=track(1),second=track(-1))
    box=dict(center=[0,0,0],size=[2,2,2],extinction=.5,albedo=0,g=0,
             density=dict(profile="wisps",storage="dense"))
    clip=dict(start=0,end=7,frame=3.5,tracks=[],fps=[24,1],density_pair=pair,
              shutter=dict(open=-.5,close=.5,slices=4,pattern="midpoint"))
    doc.update(width=32,height=20,animation=clip,instances=[dict(mesh=0,material=0,mask=0)],
               environment=dict(width=1,height=1,pixels=[[1]*3]),
               medium=dict(box,second=dict(box,extinction=.75),overlap="add"))
    path=folder/"capacity.mote"
    for hot in (False,True):
        if hot:
            for name,bank,k in (("first",doc["medium"],1800),("second",doc["medium"]["second"],2200)):
                bank["temperature"]=dict(values=[k]*64**3,strength=.25)
                pair[name]["temperature_transport"]="follow"
        path.write_text(json.dumps(doc,separators=(",",":")))
        films=[]
        for backend in ("cpu","metal"):
            out=folder/f"capacity-{backend}-{hot}"
            proc=subprocess.run(["/usr/bin/time","-l",CLI,"render",path,"--format","raw","--spp","8",
                                 "--seed","42","--depth","4","--backend",backend,"--aovs","none","--output",out],
                                text=True,capture_output=True)
            assert proc.returncode==0,proc.stderr
            rss=int(re.search(r"(\d+)\s+maximum resident set size",proc.stderr)[1])
            stats=json.loads((out/"result.json").read_bytes())["medium_stats"]
            banks=[b["density"] for b in (stats,stats["second"])]
            source=sum(d["motion"]["key_bytes"] for d in banks)
            packed=sum(d["render_bytes"] for d in banks)
            assert source==16*1024**2 and packed==(8 if hot else 2)*1024**2,(source,packed)
            films.append(array("f",(out/"frame.rgba").read_bytes()))
            print(backend,"follow",hot,"key scalars",source,"packed",packed,"peak MiB",round(rss/1024**2,1))
        assert all(len(f)==32*20*4 and all(map(math.isfinite,f)) for f in films)
        error=max(abs(a-b) for a,b in zip(*films))
        assert error<2e-6,error
        print("Capacity maximum CPU/Metal difference",error)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capacity",action="store_true",help="Measure full-size paired key memory on macOS")
    args=parser.parse_args()
    with TemporaryDirectory(dir=ROOT/"build") as folder:
        (capacity if args.capacity else run)(Path(folder))
