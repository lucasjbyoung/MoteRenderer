"""Analytic two-grid chords. Interleave local Z and rotated X on a 1/16 m ruler."""
from array import array
from copy import deepcopy
import json
import math

from fog_bank import scaled
from fog_overlap import reference


def check_scattering(scene,render,reverse):
    # Unit-thickness slab viewed along -Z, no surfaces. Integrate camera depth
    # analytically at each outgoing cosine, then use midpoint angular quadrature.
    def slab(n,t,albedo,g):
        return dict(center=[.5]*3,size=[20000,20000,1],extinction=t,albedo=albedo,g=g,
                    density=dict(profile="custom",resolution=[1,1,n],values=[1]*n))
    a,b=slab(3,.2,.8,.55),slab(5,.3,.6,-.35)
    medium=dict(a,second=b,overlap="add")
    def phase(mu):
        return sum(m["extinction"]*m["albedo"]*.5*(1-m["g"]**2)/
                   (1+m["g"]**2+2*m["g"]*mu)**1.5 for m in (a,b))
    def integral(r):
        return -math.expm1(-r)/r
    count,tau=8192,.5
    sky,sun=math.exp(-tau),0
    for i in range(count):
        mu=(i+.5)/count
        front=phase(mu)*integral(tau*(1+1/mu))
        back=phase(-mu)*math.exp(-tau)*integral(tau*(1/mu-1))
        sky+=(front+back)/count
        if mu>.5:
            sun+=front/count
    for name,target in (("sky",sky),("disk",sun)):
        doc=dict(scene,width=48,height=48,medium=medium)
        if name=="disk":
            doc.pop("environment")
            doc["light"]=dict(kind="sun",direction=[0,0,1],angle=2*math.pi/3,irradiance=[.75*math.pi]*3)
        else:
            doc["environment"]=dict(width=4,height=2,pixels=[[1]*3]*8)
        for backend in ("cpu","metal"):
            raw=render(doc,backend,256,1)[0]
            assert raw==render(reverse(doc),backend,256,1)[0]
            rgb=array("f",raw)
            error=max(abs(sum(rgb[k::4])/(48*48)-target) for k in range(3))
            assert error<.005,(backend,name,target,error)
            print("Two grids",backend,name,"target",target,"absolute error",error)


def test(scene,render,reverse,command,save):
    check_scattering(scene,render,reverse)
    first={k:v for k,v in scene["medium"].items() if k!="second"}
    first["density"]=dict(profile="custom",resolution=[1,1,4],values=[0,2,.25,1])
    second=dict(scene["medium"]["second"],center=first["center"],size=[.75,1,1],rotation=[0,90,0],
                density=dict(profile="custom",resolution=[4,1,1],values=[.5,0,1.5,.125]))
    doc=dict(scene,medium=dict(first,second=second,overlap="add"))
    command("validate",save(dict(doc,animation=dict(start=1,end=2,tracks=[],
            density=dict(keys=[dict(time=1)])))),fail=True)
    # Each interval is sampled at a strict interior point on the independent ruler.
    def cell(m,i):
        rho=m["density"]["values"][i]
        item=scaled(m,rho)
        if "temperature" in m:
            heat=m["temperature"]
            factor=heat["strength"]*(1 if heat["weighting"]=="independent" else rho)
            item["emission"]=[x+factor*y for x,y in zip(item["emission"],heat["radiance"][i])]
        return item

    def layers(a,b,mode):
        for i in range(16):
            row=[]
            if mode!="second" or not 2<=i<14:
                row.append(cell(a,3-i//4))
            if mode!="first" and 2<=i<14:
                row.append(cell(b,(i-2)//3))
            yield (1/16,*row)

    for case in ("absorption","heat","phase"):
        a,b=deepcopy(first),deepcopy(second)
        if case=="heat":
            for m,weight in ((a,"density"),(b,"independent")):
                m["temperature"]=dict(weighting=weight,values=[1800]*4,strength=.5,
                                       radiance=[[0,1,0],[1,.1,2],[.5,0,1],[0,0,.25]])
        phase=case=="phase"
        if phase:
            a.update(albedo=.55,g=.45,scattering=[.3,.12,0],emission=[0]*3)
            b.update(g=-.25,scattering=[0,.2,.4],emission=[0]*3)
        for mode in ("add","first","second"):
            image=dict(scene,medium=dict(a,second=b,overlap=mode))
            if phase:
                image.pop("environment")
                image.update(width=48,height=48,light=dict(kind="sun",direction=[0,0,1],irradiance=[4*math.pi]*3))
            target=reference(list(layers(a,b,mode)),0 if phase else 1,phase)
            worst=0
            for backend in ("cpu","metal"):
                baseline=None
                for ma,mb in [("dense","sparse"),("sparse","dense"),("sparse","sparse")]:
                    a["density"]["storage"]=ma
                    b["density"]["storage"]=mb
                    opts=(backend,256,1) if phase else (backend,8,4)
                    raw,stats=render(image,*opts)
                    assert stats["density"]["layout"]==ma and stats["second"]["density"]["layout"]==mb
                    if case=="heat":
                        assert stats["second"]["temperature"]["light_only_cells"]==1
                    assert raw==render(reverse(image),*opts)[0]
                    if baseline is not None:
                        assert raw==baseline
                    baseline=raw
                rgb=array("f",baseline)
                assert all(map(math.isfinite,rgb))
                if phase:
                    values=[sum(rgb[k::4])/(48*48) for k in range(3)]
                    error=max(abs(x-y) for x,y in zip(values,target))
                else:
                    error=max(abs(x-target[i%4]) for i,x in enumerate(rgb) if i%4!=3)
                assert error < (.006 if phase else 2e-6),(backend,case,mode,error,target,rgb[:4])
                worst=max(worst,error)
            print("Two grids",case,mode,"maximum absolute error",worst)
    # Only the first has zero density at the eye. An empty priority cell still displaces the other box.
    for mode,eye in (("add",2),("first",0),("second",2)):
        inside=dict(doc,camera=dict(scene["camera"],eye=[.25,.125,.1875]),medium=dict(doc["medium"],overlap=mode))
        for backend in ("cpu","metal"):
            assert render(inside,backend)[1]["eye_region"]==eye
    for backend in ("cpu","metal"):
        gap=dict(doc,medium=dict(first,second=dict(second,center=[.5,.5,-1])))
        assert render(gap,backend)[0]==render(reverse(gap),backend)[0]


def mcp(call,client,scaled,field,render,reverse):
    edits=[dict(op="add",path="/medium/density",value=field)]
    for path in ("/medium/temperature","/medium/second/temperature"):
        edits.append(dict(op="add",path=path,value=dict(kelvin=1900)))
    dual=call("edit",revision=scaled,changes=edits)["revision"]
    for change in edits[1:]:
        resolved=call("inspect",revision=dual,path=change["path"],view="resolved")["value"]
        assert resolved["strength"]==.25 and resolved["weighting"]=="density"
    call("edit",revision=dual,changes=[dict(op="add",path="/animation",
         value=dict(start=0,end=1,tracks=[],density=dict(keys=[dict(time=0)])))],error=True)
    call("edit",revision=dual,changes=[dict(op="replace",path="/medium/second/density/scale",value=-1)],error=True)
    zero=call("edit",revision=dual,changes=[dict(op="add",path="/medium/density/scale",value=0),
              dict(op="add",path="/medium/second/temperature/strength",value=0)])["revision"]
    notes=call("validate",revision=zero)["inactive"]
    assert "/medium/density" in notes and "/medium/second/temperature" in notes
    assert "/medium/second/density" not in notes and "/medium/temperature" not in notes
    for backend in ("cpu","metal"):
        films=set()
        for r in (zero,dual):
            frozen=json.loads(client.snapshot("pair",r))
            raw,stats=render(frozen,backend)
            assert render(reverse(frozen),backend)[0]==raw
            job=call("render",revision=r,backend=backend,spp=8,seed=42,depth=4,roulette=5,aovs="none",format="raw")["job"]
            assert client.wait(job)["medium_stats"]==stats==call("validate",revision=r)["medium_stats"]
            assert client.read(job,"rgba")==raw
            films.add(raw)
        assert len(films)==2
    import paired_motion
    paired_motion.mcp(call,client,dual,render)
    print("Two-grid MCP heat, scale, invalid edits, frozen films and statistics PASS")
