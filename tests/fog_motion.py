"""Compare animated density with Beer transmission, static fields and frozen agent revisions."""
from array import array
from copy import deepcopy
import json
import math
from pathlib import Path
import subprocess
import sys

from mcp_client import Client

ROOT = Path(__file__).resolve().parents[1]


def test(work,command):
    scene = json.loads((ROOT/"fixtures/studio.mote").read_bytes())
    scene.pop("light")
    scene["camera"].update(eye=[0,0,2],right=[.0001,0,0],up=[0,.0001,0])
    field = dict(profile="custom",resolution=[1,1,4],values=[0]*4)
    track = dict(keys=[dict(time=-1),dict(time=1,values=[2]*4)])
    scene.update(width=16,height=16,instances=[dict(mesh=0,material=0,mask=0)],
                 environment=dict(width=1,height=1,pixels=[[1,1,1]]),
                 medium=dict(center=[0,0,0],size=[2,2,1],extinction=.8,albedo=0,g=0,density=field),
                 animation=dict(start=-2,end=2,frame=0,tracks=[],density=track))
    path = work/"lift.mote"
    def save(doc=scene):
        path.write_text(json.dumps(doc))
        return path
    def bake(t):
        return json.loads(command("evaluate",save(),"--time",str(t)))
    def stats(t):
        out = command("validate",save(),"--time",str(t))
        return next(json.loads(line.split(" ",1)[1])["density"] for line in out.splitlines()
                    if line.startswith("medium_stats "))
    for t in (-2,-1,-.375,0,.25,1,2):
        fixed = bake(t)
        assert "animation" not in fixed
        assert fixed["medium"]["density"]["values"] == [max(0,min(t+1,2))]*4
    assert stats(0)["motion"] == dict(keys=2,key_bytes=32,frame=0,lower=-1,upper=1,mix=.5,interpolation="linear")
    assert stats(-2)["active_cells"] == 0 and stats(1)["active_cells"] == 4
    for bad in ({},None,dict(keys=[]),dict(keys=[{}]),dict(keys=[dict(time=i) for i in range(257)]),
                dict(track,interpolation="curve"),dict(keys=track["keys"][::-1]),dict(keys=track["keys"]*2)):
        command("validate",save(dict(scene,animation=dict(scene["animation"],density=bad))),fail=True)
    for bad in (dict(weight=True),dict(weight=-.01),dict(weight=1.1),dict(offset=[0,1]),
                dict(offset=[1,0,.5]),dict(offset=[65,0,0]),dict(values=[1]),dict(extra=1),
                dict(values=[0,0,0,16.01],weight=0,offset=[0,0,64]),dict(time=1e6+1),dict(time=True)):
        invalid = deepcopy(scene)
        invalid["animation"]["density"]["keys"][-1].update(bad)
        command("validate",save(invalid),fail=True)
    for medium in (None,dict(extinction=1,g=0,albedo=0),dict(scene["medium"],density=dict(profile="bank"))):
        command("validate",save(dict(scene,medium=medium)),fail=True)
    full = deepcopy(scene)
    full["medium"]["density"] = dict(profile="wisps")
    many = [dict(time=i) for i in range(16)]
    full["animation"]["density"]["keys"] = many
    command("validate",save(full))
    many.append(dict(time=16))
    command("validate",save(full),fail=True)

    flags = ["--format","raw","--spp","8","--seed","42","--aovs","none"]
    def film(backend,label,t=None,source=path):
        dest = work/("lift-"+backend+"-"+label)
        args = [] if t is None else ["--time",str(t)]
        command("render",source,"--backend",backend,"--output",dest,*flags,*args)
        return (dest/"frame.rgba").read_bytes()
    def slab(backend,label,densities,t=0):
        truth = sum(math.exp(-.8*rho) for rho in densities)/len(densities)
        values = array("f",film(backend,label,t))
        # Unit path, slant below 1e-8. Allow float exp and film summation roundoff.
        error = max(abs(v-truth) for i,v in enumerate(values) if i%4!=3)
        assert error < 2e-6,(backend,label,values[0],truth,error)
        return error
    for backend in ("cpu","metal"):
        save()
        errors = [slab(backend,"single"+str(t),[max(0,min(2,t+1))],t) for t in (-2,-.375,0,.25,2)]
        track["interpolation"] = "hold"
        save()
        errors.append(slab(backend,"held",[0],.999))
        errors.append(slab(backend,"exact",[2],1))
        del track["interpolation"]
        # Four independent shutter samples cross a fractional key. A blend
        # of rendered images, or a single playhead field, gives another answer.
        track["keys"].insert(1,dict(time=.25,weight=.5,values=[1]*4))
        scene["animation"]["shutter"] = dict(open=-1,close=1,slices=4,pattern="midpoint")
        save()
        errors.append(slab(backend,"window",[.1,.3,.5,1.5]))
        scene["animation"]["tracks"] = [dict(path="/camera/eye",keys=[dict(time=0,value=[0,0,2])])]
        save()
        errors.append(slab(backend,"pose",[.1,.3,.5,1.5]))
        print("Fog motion",backend,"worst transmission error",max(errors))
        scene["animation"]["tracks"] = []
        del scene["animation"]["shutter"]
        del track["keys"][1]

    # The sparse playhead is vacuum, but every off-centre shutter sample
    # needs an occupied tile. Never reuse playhead occupancy for a pose.
    field["storage"] = "sparse"
    track["keys"][0]["values"] = [2]*4
    track["keys"].insert(1,dict(time=0,weight=0))
    scene["animation"]["shutter"] = dict(open=-1,close=1,slices=4,pattern="midpoint")
    assert stats(0)["active_tiles"] == 0 and stats(.25)["active_tiles"] == 1
    for backend in ("cpu","metal"):
        error = slab(backend,"empty-centre",[1.5,.5,.5,1.5])
        print("Vacuum playhead",backend,"shutter error",error)
    del track["keys"][0]["values"]
    del track["keys"][1]
    del scene["animation"]["shutter"]

    # Signed shifts follow box axes. Baking keeps the original scale separate.
    field.update(resolution=[2,2,2],values=list(range(1,9)),scale=.75)
    scene["medium"]["rotation"] = [12,-25,18]
    track["keys"][0].update(offset=[1,-1,0])
    track["keys"][1].update(values=[2]*8,weight=.5,offset=[0,0,1])
    fixed = bake(0)
    assert fixed["medium"]["density"]["values"] == [0,1.5,0,0,.5,4,.5,.5]
    assert fixed["medium"]["density"]["scale"] == .75
    field["scale"] = 0
    assert stats(0)["active_cells"] == 0
    assert bake(0)["medium"]["density"]["values"] == fixed["medium"]["density"]["values"]
    field["scale"] = .75
    ref = work/"baked.mote"
    ref.write_text(json.dumps(fixed))
    for backend in ("cpu","metal"):
        field["storage"] = "dense"
        save()
        dense = film(backend,"dense",0)
        field["storage"] = "sparse"
        save()
        assert dense == film(backend,"sparse",0) == film(backend,"baked",source=ref)
    dest = work/"fog-queue"
    run = ["sequence",path,"--backend","metal","--output",dest,*flags]
    command(*run,"--limit","2")
    track["keys"][1]["weight"] = .75
    save()
    command(*run,"--resume",fail=True)
    track["keys"][1]["weight"] = .5
    save()
    command(*run,"--resume")
    for t in range(-2,3):
        assert film("metal","queue"+str(t),t) == (dest/f"frame-{t}/frame.rgba").read_bytes()
    agent(work,path,command,film)
    print("Fog density keys, signed offsets, shutter, exact bake, range resume and MCP PASS")


def agent(work,path,command,film):
    with subprocess.Popen([sys.executable,ROOT/"tools/mote_mcp.py","--scene",path],
                          cwd=work,text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        try:
            c = Client(proc)
            c.send("initialize",dict(protocolVersion="2025-11-25",capabilities={},
                                     clientInfo=dict(name="lift-test",version="1")))
            c.send("notifications/initialized",notify=True)
            def call(tool,**args):
                return c.call(tool,scene="lift",**args)
            spec = c.call("describe",section="snapshot")["snapshot"]
            assert spec == json.loads(command("schema"))["snapshot"]
            props = spec["properties"]["animation"]["properties"]["density"]["properties"]
            base = "/animation/density"
            resolved = call("inspect",path=base,view="resolved")["value"]
            assert resolved["temperature_transport"] == "fixed"
            assert resolved["interpolation"] == props["interpolation"]["default"] == "linear"
            assert resolved["keys"][0]["weight"] == 1
            def put(key,v):
                op = "add" if key in ("/interpolation","/keys/0/weight","/keys/0/values") else "replace"
                return dict(op=op,path=base+key,value=v)
            for key,v in (("/keys/1/offset",[0,0,65]),("/keys/0/time",1),("/keys/1/weight",2),
                          ("/interpolation","mix"),("/keys/1/values",[1,2])):
                call("edit",changes=[put(key,v)],error=True)
            changes = [put("/interpolation","hold"),put("/keys/0/time",-.5),put("/keys/0/weight",.25),
                       put("/keys/0/offset",[0,0,0]),put("/keys/0/values",[3]*8)]
            rev = call("edit",changes=changes)["revision"]
            assert rev == 1
            edited = call("inspect",path=base,revision=rev)["value"]
            assert edited["keys"][0] == dict(time=-.5,offset=[0,0,0],values=[3]*8,weight=.25)
            for backend in ("cpu","metal"):
                films = []
                for r in (0,rev):
                    copy = work/f"copy-{r}.mote"
                    copy.write_bytes(c.snapshot("lift",r))
                    stats = call("validate",revision=r)["medium_stats"]
                    assert stats["density"]["motion"]["interpolation"] == ("hold" if r else "linear")
                    job = call("render",revision=r,backend=backend,format="raw",spp=8,seed=42,aovs="none")["job"]
                    assert c.wait(job)["medium_stats"] == stats
                    films.append(c.read(job,"rgba"))
                    assert films[-1] == film(backend,f"revision-{r}",source=copy)
                assert films[0] != films[1]
        finally:
            proc.stdin.close()
            assert proc.wait(timeout=10) == 0
