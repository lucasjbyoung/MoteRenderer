"""Independent finite cell overlaps, signed translations and shutter transmission."""
from array import array
import itertools
import json
import math
from pathlib import Path
import subprocess
import sys

from mcp_client import Client

ROOT = Path(__file__).resolve().parents[1]


def reference(dims,values,velocities,seconds,size):
    # Brute force pairwise intersection volumes in metres, independent of
    # the renderer's neighbour selection, storage order and packing.
    width = [s/n for s,n in zip(size,dims)]
    origins = [[i*dx for i,dx in zip(reversed(cell),width)]
               for cell in itertools.product(*(range(n) for n in reversed(dims)))]
    result = []
    for dst in origins:
        total = 0
        for src,rho,wind in zip(origins,values,velocities):
            fraction = 1
            for a,b,v,dx in zip(src,dst,wind,width):
                lo = a+v*seconds
                fraction *= max(0,min(lo+dx,b+dx)-max(lo,b))/dx
            total += rho*fraction
        result.append(total)
    return result


def test(work,command):
    path = work/"wind.mote"
    doc = json.loads((ROOT/"fixtures/studio.mote").read_bytes())
    doc.pop("light")
    # Local +X is world +Y. The camera looks down -Z through the centre
    # of the second cell. The slab has unit depth along this direction.
    eye = [0,-.5,2]
    doc["camera"].update(eye=eye,right=[.0001,0,0],up=[0,.0001,0])
    field = dict(profile="custom",resolution=[4,1,1],values=[0,2,0,0],storage="sparse")
    flow = dict(vector=[1,0,0])
    track = dict(keys=[dict(time=0)],velocity=flow)
    fog = dict(center=[0,0,0],size=[4,2,1],rotation=[0,0,90],extinction=.8,albedo=0,g=0,density=field)
    clip = dict(start=-2,end=6,frame=0,tracks=[],fps=[2,1],density=track)
    doc.update(width=16,height=16,instances=[dict(mesh=0,material=0,mask=0)],medium=fog,
               environment=dict(width=1,height=1,pixels=[[1,1,1]]),animation=clip)
    def save():
        path.write_text(json.dumps(doc))
        return path
    def evaluate(t):
        return json.loads(command("evaluate",save(),"--time",str(t)))["medium"]["density"]["values"]
    def stats(t):
        data = command("validate",save(),"--time",str(t))
        return next(json.loads(line.split(" ",1)[1])["density"]["motion"]["velocity"]
                    for line in data.splitlines() if line.startswith("medium_stats "))
    assert evaluate(-1)==[1,1,0,0] and evaluate(1.5)==[0,.5,1.5,0]
    assert evaluate(2)==[0,0,2,0] and evaluate(0)==field["values"]
    assert stats(-1)["lower_shift"]==[-.5,0,0]
    assert stats(2)["escaped_sum"]==0 and stats(2)["source_sum"]==2
    assert evaluate(5)==[0,0,0,1] and stats(5)["escaped_sum"]==1
    assert evaluate(6)==[0]*4 and stats(6)["escaped_sum"]==2
    flow["scale"] = -1
    assert evaluate(1)==[1,1,0,0]
    flow["scale"] = 0
    assert evaluate(4)==field["values"]
    del flow["scale"]
    clip["fps"] = [24000,1001]
    assert math.isclose(stats(1.5)["lower_seconds"],1.5*1001/24000)
    assert abs(evaluate(1.5)[2]-2*1.5*1001/24000)<1e-7
    clip["fps"] = [2,1]
    track["keys"].append(dict(time=4,offset=[2,0,0]))
    # Both reconstructions meet at the translated position, including hold.
    assert evaluate(2)==[0,0,2,0] and stats(2)["upper_shift"]==[-1,0,0]
    track["interpolation"] = "hold"
    assert evaluate(2)==[0,0,2,0]
    del track["interpolation"]
    flow["scale"] = 0
    assert evaluate(2)==[0,1,0,1]
    del flow["scale"]
    track["keys"].pop()
    for bad in ([],None,dict(axis=1),dict(scale=True),dict(scale=100.01),dict(scale=-101),
                dict(vector=[0,0]),dict(vector=[True,0,0]),dict(vector=[0,-1000001,0]),
                dict(vectors=[]),dict(vectors=[[0]*3]*3),dict(vectors=[[0]*3]*3+[[1,2]]),
                dict(scale=0,vectors=[[0]*3]*3+[[1,2,False]])):
        track["velocity"] = bad
        command("validate",save(),fail=True)
    track["velocity"] = flow

    flags = ["--spp","8","--seed","42","--format","raw","--aovs","none"]
    def film(backend,label,t=0,source=None):
        folder = work/f"wind-{backend}-{label}"
        command("render",source or save(),"--backend",backend,"--output",folder,"--time",str(t),*flags)
        return (folder/"frame.rgba").read_bytes()
    def slab(backend,label,t,rhos):
        rgb = array("f",film(backend,label,t))
        expected = sum(math.exp(-.8*rho) for rho in rhos)/len(rhos)
        # Near-axis unit path, slant below 1e-8. Allow FP32 exp and summation.
        error = max(abs(v-expected) for i,v in enumerate(rgb) if i%4!=3)
        assert error<2e-6,(label,rgb[0],expected,error)
        return error
    for backend in ("cpu","metal"):
        errors = [slab(backend,"quarter",.5,[1.5]),slab(backend,"vacuum",2,[0])]
        clip["shutter"] = dict(open=-1,close=1,slices=4,pattern="midpoint")
        errors.append(slab(backend,"time",0,[1.25,1.75,1.75,1.25]))
        # At frame 2 the centre ray is clear, but the leading shutter
        # samples still see fog. Force the full camera evaluation path too.
        errors.append(slab(backend,"tail",2,[.75,.25,0,0]))
        clip["tracks"] = [dict(path="/camera/eye",keys=[dict(time=0,value=eye)])]
        errors.append(slab(backend,"camera",2,[.75,.25,0,0]))
        clip["tracks"] = []
        del clip["shutter"]
        print("Velocity slab",backend,"maximum error",max(errors))

    vel = [[0,0,0],[1,0,0],[0,0,0],[-1,0,0]]
    flow.update(vector=[0,0,0],vectors=vel)
    field["values"] = [0,3,0,4]
    assert evaluate(2)==[0,0,7,0]
    field["values"] = [0,9,0,8]
    command("validate",save(),"--time","2",fail=True)
    field["values"] = [0,3,0,4]
    dest = work/"wind-range"
    run = ["sequence",save(),"--backend","metal","--output",dest,*flags]
    command(*run,"--limit","2")
    flow["scale"] = -1
    save()
    command(*run,"--resume",fail=True)
    del flow["scale"]
    save()
    command(*run,"--resume")
    for t in (6,-2,0,3,2):
        assert film("metal","range"+str(t),t)==(dest/f"frame-{t}/frame.rgba").read_bytes()
    agent(work,path,command,film)
    dims = [5,3,2]
    values = [(i*7%9)*.25 for i in range(30)]
    field.update(resolution=dims,values=values,scale=1.5)
    fog.update(size=[3,5,7],rotation=[12,-25,18])
    flow.update(vector=[.2,-.1,0],scale=-.75,
                vectors=[[i%4-.75,i%3-1.5,i%2-.25] for i in range(30)])
    vels = [[(x+y)*flow["scale"] for x,y in zip(v,flow["vector"])] for v in flow["vectors"]]
    for t in (-1.5,0,.125,1.25,6):
        ref = reference(dims,values,vels,t/2,fog["size"])
        actual = evaluate(t)
        assert max(abs(a-b) for a,b in zip(actual,ref))<5e-7
        s = stats(t)
        assert s["vector_count"]==30 and abs(s["source_sum"]-sum(values))<1e-10
        assert abs(s["escaped_sum"]+sum(ref)-sum(values))<1e-10
    for backend in ("cpu","metal"):
        field["storage"] = "dense"
        direct = film(backend,"dense",1.25)
        field["storage"] = "sparse"
        assert direct==film(backend,"sparse",1.25)
        baked = work/f"wind-baked-{backend}.mote"
        baked.write_text(command("evaluate",save(),"--time","1.25"))
        target = work/f"wind-flat-{backend}"
        command("render",baked,"--backend",backend,"--output",target,*flags)
        assert direct==(target/"frame.rgba").read_bytes()
    clip["fps"] = [1,1000000]
    flow.update(vector=[1000000,0,0],scale=-100)
    assert evaluate(6)==[0]*30
    print("Velocity signed transport, overlap, conservation, exits, range, CPU/Metal and MCP PASS")


def agent(work,path,command,film):
    with subprocess.Popen([sys.executable,ROOT/"tools/mote_mcp.py","--scene",path],
                          cwd=work,text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        try:
            c = Client(proc)
            c.send("initialize",dict(protocolVersion="2025-11-25",capabilities={},
                                     clientInfo=dict(name="velocity",version="1")))
            c.send("notifications/initialized",notify=True)
            def call(tool,**args):
                return c.call(tool,scene="wind",**args)
            base = "/animation/density/velocity"
            schema = c.call("describe",section="snapshot")["snapshot"]
            assert schema == json.loads(command("schema"))["snapshot"]
            fields = schema["properties"]["animation"]["properties"]["density"]["properties"]["velocity"]["properties"]
            assert set(fields)=={"vector","vectors","scale"}
            assert fields["vector"]["default"]==[0,0,0]
            assert call("inspect",path=base,view="resolved")["value"]["scale"]==fields["scale"]["default"]==1
            def change(key,v):
                return dict(op="add" if key=="scale" else "replace",path=base+"/"+key,value=v)
            for k,v in (("scale",-101),("vector",[1,2]),("vectors/0",[True,0,0])):
                call("edit",changes=[change(k,v)],error=True)
            rev = call("edit",changes=[change("vector",[1,0,0]),change("scale",-.5),
                                      change("vectors/1",[0,0,0])])["revision"]
            assert rev==1
            edited = call("inspect",path=base,revision=rev)["value"]
            assert edited["vectors"][1]==[0,0,0] and edited["scale"]==-.5
            for backend in ("metal","cpu"):
                films = []
                for r in (0,rev):
                    opts = dict(revision=r,time=2,backend=backend,spp=8,seed=42,aovs="none",format="raw")
                    stats = call("validate",**opts)["medium_stats"]
                    assert stats["density"]["motion"]["velocity"]["lower_shift"]==([-.5,0,0] if r else [0,0,0])
                    job = call("render",**opts)["job"]
                    assert c.wait(job)["medium_stats"]==stats
                    films.append(c.read(job,"rgba"))
                    copy = work/f"wind-rev-{r}.mote"
                    copy.write_bytes(c.snapshot("wind",r))
                    assert films[-1]==film(backend,"agent"+str(r),2,copy)
                assert films[0]!=films[1]
        finally:
            proc.stdin.close()
            assert proc.wait(timeout=10)==0
