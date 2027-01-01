"""Ordered transport through separated volumes, checked in linear RGB."""
from array import array
from copy import deepcopy
import json
import math
from pathlib import Path
import subprocess
import sys

from convex_fog import TETRA
from mcp_client import Client

ROOT=Path(__file__).resolve().parents[1]


def test(work,command):
    a=dict(center=[.5,.5,.5],size=[1]*3,extinction=.35,albedo=0,g=0,
           absorption=[.1,0,.7],emission=[.75,.1,0])
    b=dict(center=[.5,.5,-1],size=[1]*3,extinction=0,albedo=0,g=0,
           absorption=[0,.4,.6],emission=[0,.25,1.25])
    scene=dict(version=1,width=8,height=8,
               camera=dict(eye=[.25,.125,2],forward=[0,0,-1],right=[1e-5,0,0],up=[0,1e-5,0]),
               meshes=[dict(vertices=[[-5,-5,-2],[5,-5,-2],[0,5,-2]],indices=[0,1,2])],
               materials=[dict(kind="diffuse",color=[.5]*3)],
               instances=[dict(mesh=0,material=0,mask=0)],
               environment=dict(width=1,height=1,pixels=[[1,1,1]]),
               medium=dict(a,second=b))
    path=work/"pair.mote"
    def save(doc):
        path.write_text(json.dumps(doc))
        return path
    def render(doc,backend,spp=8,depth=4):
        nonlocal serial
        serial+=1
        out=work/f"pair-{serial}"
        log=command("render",save(doc),"--backend",backend,"--format","raw","--spp",str(spp),
                    "--depth",str(depth),"--roulette","5","--seed","42","--aovs","none","--output",out)
        if backend=="metal" and "second" in doc["medium"]:
            assert "Metal paired fog triangles=" in log
            if any("density" in m for m in (doc["medium"],doc["medium"]["second"])):
                assert "Metal fog density cells=" in log
        return (out/"frame.rgba").read_bytes(),json.loads((out/"result.json").read_bytes())["medium_stats"]
    serial=0
    def reverse(doc):
        x=deepcopy(doc)
        far=x["medium"].pop("second")
        mode=x["medium"].pop("overlap",None)
        x["medium"]=dict(far,second=x["medium"])
        if mode:
            x["medium"]["overlap"]={"first":"second","second":"first"}.get(mode,mode)
        clip=x.get("animation",{})
        if "density_pair" in clip:
            clip["density_pair"]={("second" if key=="first" else "first"):v for key,v in clip["density_pair"].items()}
        return x
    def reference(layers):
        rgb=[1.]*3
        for m,d in reversed(layers):
            for k in range(3):
                t=m["extinction"]+m["absorption"][k]
                source=-math.expm1(-t*d)/t if t else d
                rgb[k]=math.exp(-t*d)*rgb[k]+source*m["emission"][k]
        return rgb
    def check(name,doc,layers,eye=0,tol=2e-6):
        target=reference(layers)
        error=0
        for backend in ("cpu","metal"):
            raw,stats=render(doc,backend)
            assert stats["eye_region"]==eye and stats["eye_in_fog"]==bool(eye)
            assert raw==render(reverse(doc),backend)[0],(backend,name,"order")
            values=array("f",raw)
            assert all(map(math.isfinite,values))
            error=max(error,max(abs(v-target[i%4]) for i,v in enumerate(values) if i%4!=3))
            assert error<tol,(backend,name,error,target,values[:4])
        print(f"Fog pair {name}, both orders, maximum absolute error {error:.3g}")
    check("forward",scene,[(a,1),(b,1)])
    d=deepcopy(scene)
    d["camera"].update(eye=[.25,.125,-3],forward=[0,0,1],right=[-1e-5,0,0])
    check("reverse",d,[(b,1),(a,1)])
    d["camera"]["eye"][2]=-1
    check("inside second",d,[(b,.5),(a,1)],2)
    d=deepcopy(scene)
    d["camera"]["near_clip"]=1.75
    check("clipped",d,[(a,.25),(b,1)])
    d=deepcopy(scene)
    d["medium"]["boundary"]=TETRA
    d["medium"]["second"]["boundary"]=dict(TETRA,mirror="z")
    check("two tetrahedra",d,[(a,.625),(b,.625)],tol=1e-4)
    d["medium"]["second"].pop("boundary")
    d["medium"]["second"].update(size=[.5,1,1],rotation=[0,90,0])
    check("mixed rotated",d,[(a,.625),(b,.5)],tol=1e-4)
    d=deepcopy(scene)
    # White light reaches a half-albedo card from inside the far volume.
    # Neither box crosses the camera segment and the emitter clips one.
    del d["environment"]
    d["camera"]["eye"][2]=-1.75
    d["medium"]["emission"]=d["medium"]["second"]["emission"]=[0]*3
    d["instances"][0]["mask"]=255
    d["light"]=dict(kind="point",center=[.25,.125,.5],intensity=[2*math.pi*2.5**2]*3)
    check("finite shadow",d,[(dict(a,emission=[0]*3),.5),(dict(b,emission=[0]*3),1)])
    # A nearly index-matched glass ball removes 0.25 m of the second region.
    d=deepcopy(scene)
    d.update(meshes=[dict(primitive="sphere")],materials=[dict(kind="dielectric",color=[1]*3,ior=1.01)],
             instances=[dict(mesh=0,material=0,transform=[[.125,0,0],[0,.125,0],[0,0,.125],[.25,.125,-1]])])
    check("glass",d,[(a,1),(b,.75)],tol=1e-5)
    if "openpbr=1" in command("info"):
        d=deepcopy(scene)
        del d["environment"]
        d["instances"][0]["mask"]=255
        d["materials"]=[dict(kind="open_pbr_surface",inputs=dict(base_weight=0,specular_weight=0,
                        emission_color=[1,1,1],emission_luminance=1))]
        check("layered",d,[(a,1),(b,1)])
    # Parallel slabs separated by vacuum have the same optical coordinate
    # as a single infinite slab. Integrate over both uniform exit hemispheres.
    def slab(z):
        return dict(center=[0,0,z],size=[20000,20000,.5],extinction=.4,albedo=.75,g=0)
    d=dict(scene,width=32,height=32,medium=dict(slab(.5),second=slab(-.5)))
    def integrate(u):
        near=-math.expm1(-.4*(1+1/u))/(1+1/u)
        far=math.exp(-.4)*(-math.expm1(-.4*(1/u-1)))/(1/u-1)
        return .5*(near+far)
    truth=math.exp(-.4)+.75*sum(integrate((i+.5)/4096) for i in range(4096))/4096
    for backend in ("cpu","metal"):
        raw,_=render(d,backend,256,1)
        assert raw==render(reverse(d),backend,256,1)[0]
        values=array("f",raw)[::4]
        mean=sum(values)/len(values)
        assert abs(mean-truth)<.005,(truth,mean)
        print(f"Fog pair scattering {backend} expected {truth:.8f} observed {mean:.8f}")
    # Two thin parallel diagonal boxes have overlapping world AABBs.
    strip=dict(a,rotation=[0,0,45],center=[0]*3,size=[4,.2,.2])
    command("validate",save(dict(scene,medium=dict(strip,second=dict(strip,center=[0,1,0])))))
    for other in (dict(b,center=[.5,.5,-.5]),dict(b,center=[.5,.5,-.49]),dict(b,center=a["center"],size=[.1]*3),
                  dict(b,center=[.5,.5,-.6],rotation=[45,0,0]),dict(b,second=a),dict(b,albedo=1.1),
                  dict(b,g=-1),dict(b,rotation=[361,0,0]),dict(b,emission=[1,1,-1]),dict(b,size=[0]*3),
                  dict(b,temperature=dict(kelvin=3000)),dict(b,density=dict(profile="unknown"))):
        command("validate",save(dict(scene,medium=dict(a,second=other))),fail=True)
    for first in (dict(extinction=.1,albedo=1,g=0),dict(a,density=dict(profile="custom")),dict(a,temperature=dict(kelvin=2400))):
        command("validate",save(dict(scene,medium=dict(first,second=b))),fail=True)
    import fog_overlap
    fog_overlap.test(scene,render,reverse,command,save)
    import fog_bank
    fog_bank.test(scene,render,reverse,command,save)
    import dual_fog
    dual_fog.test(scene,render,reverse,command,save)
    import paired_motion
    paired_motion.test(work,command,save,render,reverse)
    import layered_motion
    layered_motion.test(work,command,save,render,reverse)
    layered_motion.distant_probe(render,reverse)
    doc=deepcopy(scene)
    doc["medium"]["second"].update(boundary=TETRA)
    with subprocess.Popen([sys.executable,ROOT/"tools/mote_mcp.py","--scene",save(doc)],
                          cwd=work,text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        try:
            c=Client(proc)
            c.send("initialize",dict(protocolVersion="2025-11-25",capabilities={},clientInfo=dict(name="pair",version="1")))
            c.send("notifications/initialized",notify=True)
            def call(tool,**args):
                return c.call(tool,scene="pair",**args)
            fields=c.call("describe",section="snapshot")["snapshot"]["properties"]["medium"]["properties"]
            assert fields==json.loads(command("schema"))["snapshot"]["properties"]["medium"]["properties"]
            assert fields["overlap"]["enum"]==["separate","add","first","second"]
            assert fields["overlap"]["default"]=="separate"
            assert call("inspect",path="/medium/overlap",view="resolved")["value"]=="separate"
            base="/medium/second"
            resolved=call("inspect",path=base,view="resolved")["value"]
            assert resolved==dict(b,boundary=dict(TETRA,mirror="none"),rotation=[0]*3,scattering=[0]*3)
            assert set(resolved) | {"density","temperature"} == set(fields["second"]["properties"])
            assert fields["density"]==fields["second"]["properties"]["density"]
            path.unlink()
            call("edit",changes=[dict(op="replace",path=base+"/center",value=a["center"])],error=True)
            changed=dict(b,center=[.5,.5,-1.2],size=[1,1,.9],extinction=.23,albedo=.7,g=.56,
                         rotation=[0,0,7],absorption=[.14,.08,.11],scattering=[.2,.1,.35],
                         emission=[.4,.2,.3],boundary=dict(TETRA,mirror="z"))
            rev=call("edit",changes=[dict(op="replace",path=base,value=changed)])["revision"]
            assert rev==1 and call("inspect",path=base,revision=rev)["value"]==changed
            for backend in ("cpu","metal"):
                films=[]
                for r in (0,rev):
                    frozen=json.loads(c.snapshot("pair",r))
                    direct,stats=render(frozen,backend)
                    assert render(reverse(frozen),backend)[0]==direct
                    assert call("validate",revision=r)["medium_stats"]==stats
                    job=call("render",revision=r,backend=backend,spp=8,seed=42,depth=4,roulette=5,format="raw")["job"]
                    assert c.wait(job)["medium_stats"]==stats
                    films.append(c.read(job,"rgba"))
                    assert films[-1]==direct
                assert films[0]!=films[1]
            # The source file is gone. Move the tetrahedron and enable
            # overlap atomically, then switch priority on frozen revisions.
            move=dict(op="replace",path=base+"/center",value=a["center"])
            rule="/medium/overlap"
            call("edit",changes=[move,dict(op="add",path=rule,value="blend")],error=True)
            revisions=[]
            for mode in ("add","first","second"):
                changes=[move,dict(op="add",path=rule,value=mode)]
                r=call("edit",changes=changes)["revision"]
                assert r==len(revisions)+2
                revisions.append(r)
                assert call("inspect",path=rule,view="resolved",revision=r)["value"]==mode
                call("edit",revision=r,changes=[dict(op="remove",path=rule)],error=True)
                call("edit",revision=r,changes=[dict(op="remove",path=base)],error=True)
            for backend in ("cpu","metal"):
                images=set()
                for r in revisions:
                    frozen=json.loads(c.snapshot("pair",r))
                    direct,stats=render(frozen,backend)
                    assert call("validate",revision=r)["medium_stats"]==stats
                    job=call("render",revision=r,backend=backend,spp=8,seed=42,depth=4,roulette=5,format="raw")["job"]
                    assert c.wait(job)["medium_stats"]==stats
                    assert c.read(job,"rgba")==direct
                    images.add(direct)
                assert len(images)==3
            cutout=dict(b,center=a["center"],emission=[0]*3,absorption=[0]*3)
            cleared=call("edit",changes=[dict(op="replace",path=base,value=cutout),
                                         dict(op="add",path=rule,value="second")])["revision"]
            validation=call("validate",revision=cleared)
            assert base not in validation["inactive"]
            # Author the grid in the nested record. Preserve that order on
            # inspection and in reports, even when rendering an earlier edit.
            field=dict(profile="custom",resolution=[1,1,4],values=[0,2,0,.5])
            nested=dict(b,center=a["center"],density=field)
            gridPath=base+"/density"
            placed=call("edit",revision=cleared,changes=[dict(op="replace",path=base,value=nested),
                                        dict(op="replace",path=rule,value="add")])["revision"]
            assert call("inspect",revision=placed,path=gridPath,view="resolved")["value"]==dict(field,storage="auto",scale=1)
            call("edit",revision=placed,changes=[dict(op="add",path="/medium/density",value=dict(field,scale=17))],error=True)
            call("edit",revision=placed,changes=[dict(op="replace",path=gridPath+"/values/2",value=17)],error=True)
            scaled=call("edit",revision=placed,changes=[dict(op="add",path=gridPath+"/storage",value="sparse"),
                                       dict(op="add",path=gridPath+"/scale",value=.5)])["revision"]
            assert scaled==placed+1
            zero=call("edit",revision=scaled,changes=[
                dict(op="replace",path=gridPath+"/scale",value=0),
                dict(op="replace",path=rule,value="second")])["revision"]
            inactive=call("validate",revision=zero)["inactive"]
            assert gridPath in inactive and base not in inactive and "/medium" not in inactive
            firstGrid=call("edit",revision=zero,changes=[
                dict(op="remove",path=gridPath),
                dict(op="add",path="/medium/density",value=dict(field,values=[0]*4))])["revision"]
            inactive=call("validate",revision=firstGrid)["inactive"]
            assert "/medium/density" in inactive and base not in inactive and "/medium" not in inactive
            for backend in ("cpu","metal"):
                films=[]
                for r in (placed,scaled):
                    frozen=json.loads(c.snapshot("pair",r))
                    direct,stats=render(frozen,backend)
                    assert stats["second"]["density"]["layout"]==("dense" if r==placed else "sparse")
                    assert stats["density"]["layout"]=="uniform"
                    job=call("render",revision=r,backend=backend,spp=8,seed=42,depth=4,roulette=5,format="raw")["job"]
                    assert c.wait(job)["medium_stats"]==call("validate",revision=r)["medium_stats"]==stats
                    assert c.read(job,"rgba")==direct
                    films.append(direct)
                assert films[0]!=films[1]
            dual_fog.mcp(call,c,scaled,field,render,reverse)
            # The density track targets the sole grid in either author order.
            heatPath=base+"/temperature"
            heat=dict(values=[1200,0,0,2400],weighting="independent",
                      colour_ramp=[dict(kelvin=1200,rgb=[1,.25,0]),dict(kelvin=2400,rgb=[0,1,0])])
            clip=dict(start=0,end=2,frame=1,fps=[2,1],tracks=[],
                      shutter=dict(open=-1,close=1,slices=4,pattern="midpoint"),
                      density=dict(keys=[dict(time=0)],velocity=dict(vector=[0,0,.25]),
                                   temperature_transport="follow"))
            hot=call("edit",revision=scaled,changes=[dict(op="add",path=heatPath,value=heat),
                     dict(op="add",path="/animation",value=clip)])["revision"]
            def inspect(path):
                return call("inspect",revision=hot,path=path,view="resolved")["value"]
            assert inspect(heatPath)["strength"]==.25 and inspect("/animation/density/velocity")["scale"]==1
            for change in [dict(op="remove",path=base),dict(op="remove",path=gridPath),
                           dict(op="add",path="/medium/temperature",value=heat),
                           dict(op="replace",path=heatPath+"/values/0",value=-1)]:
                call("edit",revision=hot,changes=[change],error=True)
            flipped=call("edit",revision=hot,changes=[
                dict(op="add",path="/animation/density/velocity/scale",value=-1)])["revision"]
            dark=call("edit",revision=flipped,changes=[dict(op="add",path=heatPath+"/strength",value=0)])["revision"]
            assert heatPath in call("validate",revision=dark)["inactive"]
            for backend in ("cpu","metal"):
                images=set()
                for r in (hot,flipped,dark):
                    opts=dict(revision=r,backend=backend,spp=8,seed=42,depth=4,roulette=5,aovs="none",format="raw")
                    frozen=json.loads(c.snapshot("pair",r))
                    direct,stats=render(frozen,backend)
                    assert render(reverse(frozen),backend)[0]==direct
                    assert call("validate",**opts)["medium_stats"]==stats
                    job=call("render",**opts)["job"]
                    assert c.wait(job)["medium_stats"]==stats and c.read(job,"rgba")==direct
                    images.add(direct)
                assert len(images)==3
            print("MCP paired heat and signed motion, defaults, invalid edits and frozen replay PASS")
        finally:
            proc.stdin.close()
            assert proc.wait(timeout=10)==0
    print("Fog pair separation, MCP edits and replay PASS")
