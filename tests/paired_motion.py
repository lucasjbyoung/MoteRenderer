"""Motion in authored fog pairs, including both shutter pose paths."""
from array import array
from copy import deepcopy
import json
import math

from layered_motion import scene


def shot():
    # At two fps the first cell moves halfway into the next at t=1.
    # The second field has an unrelated resolution and interpolation.
    a=dict(center=[0,0,0],size=[4,2,1],extinction=.8,albedo=0,g=0,
           density=dict(profile="custom",resolution=[4,1,1],values=[0,2,0,0],storage="sparse"))
    b=dict(a,extinction=.4,density=dict(profile="custom",resolution=[1,1,2],values=[1,1]))
    pair=dict(first=dict(keys=[dict(time=0)],velocity=dict(vector=[1,0,0])),
              second=dict(keys=[dict(time=0),dict(time=1,weight=.25)],interpolation="hold"))
    clip=dict(start=0,end=2,frame=1,tracks=[],fps=[2,1],density_pair=pair)
    return dict(scene,camera=dict(scene["camera"],eye=[-.5,0,2]),medium=dict(a,second=b,overlap="add"),animation=clip)


def coincident(command,save,render,reverse):
    # All sort keys match until the velocities move the grids. Reverse the
    # sign of time to force each authored grid into the first shader slot.
    box=dict(center=[0,0,0],size=[2]*3,extinction=2,albedo=.85,g=.45,
             density=dict(profile="wisps",storage="dense"))
    pair={name:dict(keys=[dict(time=0)],velocity=dict(vector=[0,v,0]))
          for name,v in (("first",.25),("second",-.25))}
    clip=dict(start=-1,end=1,fps=[2,1],tracks=[],density_pair=pair)
    camera=dict(scene["camera"],eye=[0,0,2],right=[.4,0,0],up=[0,.4,0])
    track=dict(path="/camera/eye",keys=[dict(time=0,value=camera["eye"])])
    orders=[]
    for time in (-1,1):
        doc=dict(scene,camera=camera,medium=dict(box,second=box,overlap="add"),
                 animation=dict(clip,frame=time))
        baked=json.loads(command("evaluate",save(doc),"--time",str(time)))
        a=baked["medium"]["density"]["values"]
        b=baked["medium"]["second"]["density"]["values"]
        assert a!=b
        orders.append(a<b)
        for backend in ("cpu","metal"):
            raw=render(doc,backend)[0]
            assert len(set(array("f",raw)[0::4]))>8
            for other in (reverse(doc),baked):
                assert raw==render(other,backend)[0],(time,backend)
    assert orders[0]!=orders[1]
    # Only shutter samples use the fast retime path in a single CLI frame.
    blur=dict(clip,frame=0,shutter=dict(open=-1,close=1,slices=4,pattern="midpoint"))
    fast=dict(doc,animation=blur)
    full=dict(doc,animation=dict(blur,tracks=[track]))
    for backend in ("cpu","metal"):
        raw=render(fast,backend)[0]
        assert raw!=render(dict(fast,animation=dict(clip,frame=0)),backend)[0]
        for other in (reverse(fast),full,reverse(full)):
            assert raw==render(other,backend)[0],backend
    print("Coincident scattering grids, reversed pose order and baked replay PASS")


def test(work,command,save,render,reverse):
    coincident(command,save,render,reverse)
    doc=shot()
    clip=doc["animation"]
    pair=clip["density_pair"]
    for bad in ({},{"third":pair["first"]},False,dict(first={}),dict(second=dict(keys=[dict(time=0,values=[1])]))):
        command("validate",save(dict(doc,animation=dict(clip,density_pair=bad))),fail=True)
    command("validate",save(dict(doc,animation=dict(clip,density=pair["first"]))),fail=True)
    command("validate",save(dict(doc,medium=scene["medium"])),fail=True)
    command("validate",save(dict(doc,medium=dict(doc["medium"],second=dict(scene["medium"],density=None)))),fail=True)
    # The 16 MiB key budget is shared, even if one track is on hold.
    box=dict(doc["medium"]["second"],density=dict(profile="wisps"))
    keys=[dict(time=i) for i in range(8)]
    full=dict(doc,medium=dict(box,second=box,overlap="add"),animation=dict(clip,density_pair=dict(
        first=dict(keys=keys),second=dict(keys=list(keys)))))
    command("validate",save(full))
    full["animation"]["density_pair"]["second"]["keys"].append(dict(time=8))
    command("validate",save(full),fail=True)

    times=(.25,.75,1.25,1.75)
    blur=dict(clip,shutter=dict(open=-1,close=1,slices=4,pattern="midpoint"))
    errs=[]
    for tracks in (dict(first=pair["first"]),dict(second=pair["second"]),pair):
        for mode in ("add","first","second"):
            testshot=dict(doc,medium=dict(doc["medium"],overlap=mode),animation=dict(blur,density_pair=tracks))
            # Inside both boxes over a metre. Empty priority cells still displace.
            def target(t):
                a=2-t if "first" in tracks else 2
                b=.25 if "second" in tracks and t>=1 else 1
                return math.exp(-(.8*a if mode!="second" else 0)-(.4*b if mode!="first" else 0))
            truth=sum(map(target,times))/4
            for backend in ("cpu","metal"):
                raw,stats=render(testshot,backend)
                swap,other=render(reverse(testshot),backend)
                assert raw==swap and stats["density"]==other["second"]["density"]
                for name,m in (("first",stats),("second",stats["second"])):
                    assert ("motion" in m["density"])==(name in tracks)
                if tracks==pair:
                    camera=dict(path="/camera/eye",keys=[dict(time=0,value=doc["camera"]["eye"])])
                    full=dict(testshot,animation=dict(blur,tracks=[camera]))
                    assert raw==render(full,backend)[0]
                errors=[abs(v-truth) for i,v in enumerate(array("f",raw)) if i%4!=3]
                assert all(e<2e-6 for e in errors),(backend,mode,truth,max(errors))
                errs.append(max(errors))
    print("Independent tracks, priority, one stationary field and two shutter paths PASS",max(errs))

    # Each heat channel travels with its source. The rear light is independent
    # of smoke and moves through an otherwise empty cell.
    hot=deepcopy(doc)
    for i,m in enumerate((hot["medium"],hot["medium"]["second"])):
        n=len(m["density"]["values"])
        m["temperature"]=dict(values=[2000]*n,strength=1,weighting=("density","independent")[i],
                              radiance=[[1-i,0,i]]+[[0,1,0]]*(n-1))
    hot["medium"]["second"]["density"]["values"]=[0,0]
    tracks=hot["animation"]["density_pair"]
    tracks["first"]["temperature_transport"]="follow"
    tracks["second"]=dict(keys=[dict(time=0)],temperature_transport="follow",velocity=dict(vector=[0,0,-.5]))
    fixed=json.loads(command("evaluate",save(hot),"--time","1"))
    a=fixed["medium"]
    b=a["second"]
    assert "animation" not in fixed and a["density"]["values"]==[0,1,1,0]
    assert a["temperature"]["radiance"][1:3]==[[0,1,0]]*2
    assert b["temperature"]["radiance"]==[[0,.5,.5],[0,.5,0]]
    for backend in ("cpu","metal"):
        raw,stats=render(hot,backend)
        assert raw==render(fixed,backend)[0]==render(reverse(hot),backend)[0]
        assert stats["second"]["temperature"]["light_only_cells"]==2
        assert stats["second"]["density"]["motion"]["velocity"]["lower_shift"]==[0,0,-.5]
        assert raw!=render(dict(hot,animation=dict(hot["animation"],frame=1.25)),backend)[0]
    folder=work/"two-winds"
    args=["sequence",save(hot),"--backend","metal","--output",folder,"--format","raw","--seed","42",
          "--spp","8","--depth","4","--roulette","5","--aovs","none"]
    command(*args,"--limit","1")
    changed=deepcopy(hot)
    changed["animation"]["density_pair"]["second"]["velocity"]["scale"]=-1
    save(changed)
    command(*args,"--resume",fail=True)
    save(hot)
    command(*args,"--resume")
    for t in range(3):
        fixed=json.loads(command("evaluate",save(hot),"--time",str(t)))
        assert render(fixed,"metal")[0]==(folder/f"frame-{t}/frame.rgba").read_bytes()
    print("Paired moving heat, empty light, fractional pose and verified resume PASS")


def mcp(call,client,revision,render):
    props=client.call("describe",section="snapshot")["snapshot"]["properties"]["animation"]["properties"]
    assert set(props["density_pair"]["properties"])=={"first","second"}
    # Author tracks after removing the original scene file. Leave the parent frozen.
    pair=dict(first=dict(keys=[dict(time=0)],velocity=dict(vector=[0,0,.25])),
              second=dict(keys=[dict(time=0),dict(time=2,weight=0)]))
    anim=dict(start=0,end=2,frame=1,fps=[2,1],tracks=[],density_pair=pair)
    moving=call("edit",revision=revision,changes=[dict(op="add",path="/animation",value=anim)])["revision"]
    base="/animation/density_pair"
    resolved=call("inspect",revision=moving,path=base,view="resolved")["value"]
    assert resolved["first"]["velocity"]["scale"]==1 and resolved["second"]["interpolation"]=="linear"
    for edit in [dict(op="remove",path="/medium/second/density"),
                 dict(op="add",path=base+"/second/interpolation",value="invalid"),
                 dict(op="add",path=base+"/first/velocity/scale",value=101)]:
        call("edit",revision=moving,changes=[edit],error=True)
    other=call("edit",revision=moving,changes=[dict(op="add",path=base+"/second/interpolation",value="hold")])["revision"]
    assert call("inspect",revision=other,path=base+"/second/interpolation")["value"]=="hold"
    for backend in ("cpu","metal"):
        films=[]
        for r in (other,moving):
            frozen=json.loads(client.snapshot("pair",r))
            raw,stats=render(frozen,backend)
            job=call("render",revision=r,backend=backend,spp=8,seed=42,depth=4,roulette=5,aovs="none",format="raw")["job"]
            assert client.wait(job)["medium_stats"]==stats==call("validate",revision=r)["medium_stats"]
            assert client.read(job,"rgba")==raw
            films.append(raw)
        assert films[0]!=films[1]
    assert "animation" not in json.loads(client.snapshot("pair",revision))
    print("MCP paired motion discovery, independent defaults, atomic edits and frozen replay PASS")
