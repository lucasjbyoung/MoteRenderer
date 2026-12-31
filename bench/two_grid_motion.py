"""Reference for two moving grids. Bake each track separately, then render static pairs."""
from array import array
import json
import math
from pathlib import Path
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
    def field(z,rate,values,light,speed):
        m=dict(center=[0,0,z],size=[1]*3,extinction=rate,albedo=0,g=0,emission=light,
               density=dict(profile="custom",resolution=[1,1,4],storage="sparse",values=values))
        track=dict(keys=[dict(time=0)],velocity=dict(vector=[0,0,speed]))
        clip=dict(start=0,end=2,tracks=[],fps=[2,1],density=track)
        path.write_text(json.dumps(dict(doc,medium=m,animation=clip)))
        for t in TIMES:
            pose=json.loads(subprocess.check_output([CLI,"evaluate",path,"--time",str(t)]))["medium"]
            target=shifted(values,4*speed*t/2)
            assert pose["density"]["values"]==target
            yield pose,target

    for speed in (0,-.5):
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
                    subprocess.run([CLI,"render",path,"--format","raw","--spp","8","--seed","42",
                                    "--depth","4","--backend",backend,"--aovs","none","--output",out],
                                   check=True,stdout=subprocess.DEVNULL)
                    film=array("f",(out/"frame.rgba").read_bytes())
                    assert len(film)==8*8*4 and all(map(math.isfinite,film))
                    frames.append(film)
                    worst=max(worst,max(abs(v-targets[idx][j%4]) for j,v in enumerate(film) if j%4!=3))
                error=max(abs(v-expected[j%4]) for j,v in enumerate(average(frames)) if j%4!=3)
                assert max(worst,error)<2e-6,(backend,speed,rule,worst,error)
                print(backend,speed,rule,"worst pose",worst,"shutter",error,"collapsed bias",bias)


if __name__=="__main__":
    with TemporaryDirectory(dir=ROOT/"build") as folder:
        run(Path(folder))
