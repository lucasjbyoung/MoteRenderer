"""Independent swept-ball references and native strand controls over stdio."""
from array import array
import copy
import json
import math
from pathlib import Path
import struct
import subprocess
import sys

from mcp_client import Client

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT/"fixtures/whiskers.mote"
GROUP = json.loads(SOURCE.read_bytes())["meshes"][0]["strands"]


def reference(x, y, widths, scale, near):
    # Minimize the squared distance minus squared radius over the family
    # of balls. Find entry/exit by bisection in axial depth, independently
    # of the production tangent cone and the two cap intersections.
    sx, sy, sz = scale
    dx, dy = x/sx, y/sy
    radius, tip = [w*.5 for w in widths]
    dr = tip-radius
    def field(z, normal=False):
        px, py, pz = dx*z, dy*z+.73, (4-z)/sz
        u = min(1, max(0, (py*1.46+radius*dr)/(1.46**2-dr**2)))
        py -= u*1.46
        if normal:
            return [px/sx,py/sy,pz/sz]
        return px*px+py*py+pz*pz-(radius+u*dr)**2
    lo, hi = near, 6.
    if field(lo) <= 0:
        lo, hi = hi, lo
    else:
        # The test directions have positive curvature in each interval.
        for _ in range(39):
            a, b = (2*lo+hi)/3, (lo+2*hi)/3
            if field(a) < field(b):
                hi = b
            else:
                lo = a
        if field(hi)>0:
            return None
        lo = near
    for _ in range(48):
        mid = (lo+hi)*.5
        if field(mid)>0:
            lo = mid
        else:
            hi = mid
    n = field(hi, True)
    return [hi]+[q/math.hypot(*n) for q in n]


def test(work, command):
    work = work/"strand-tests"
    work.mkdir()
    source = work/"probe.mote"
    def draw(name,doc,backend="metal",spp=8):
        source.write_text(json.dumps(doc))
        out = work/name
        log = command("render",source,"--backend",backend,"--spp",str(spp),"--format","raw",
                      "--aovs","geometry","--output",out)
        if backend=="metal":
            assert "Mote Metal tapered strands" in log and "Mote Metal geometry pixels" in log
        return tuple((out/f"frame.{k}").read_bytes() for k in ["rgba","geom"])

    doc = json.loads(SOURCE.read_bytes())
    sample = copy.deepcopy(doc)
    sample.update(width=69,height=55,instances=[dict(mesh=0,material=0)])
    sample["camera"].update(right=[.41,0,0],up=[0,.34,0])
    for label,widths,scale,near in [
            ("constant",[.62,.62],[1,1,1],0), ("taper",[.81,.13],[1,1,1],0),
            ("mirror",[.18,.72],[-1.31,.83,.7],0), ("clipped",[.78,.25],[1,1,1],4)]:
        sample["meshes"]=[dict(strands=dict(counts=[2],points=[[0,-.73,0],[0,.73,0]],
                                             widths=widths[:1] if label=="constant" else widths))]
        sx,sy,sz = scale
        sample["instances"][0]["transform"]=[[sx,0,0],[0,sy,0],[0,0,sz],[0,0,0]]
        sample["camera"]["near_clip"]=near
        ref = [reference((2*((i%69)+.5)/69-1)*.41, (1-2*(i//69+.5)/55)*.34, widths, scale, near)
               for i in range(69*55)]
        for backend in ("cpu","metal"):
            _, geom = draw(label+backend,sample,backend)
            count, worst = 0,0
            for i, (hit, expected) in enumerate(zip(struct.iter_unpack("<4f4I",geom),ref,strict=True)):
                if expected is None:
                    assert hit[4]==0, (label,backend,i,hit)
                else:
                    assert hit[4:7]==(1,1,1), (label,backend,i,hit)
                    count+=1
                    worst=max(worst, math.dist(hit[:4],expected))
            assert count and worst<.00015, (backend,label,worst)
            print("Strands",label,backend,count,"hits, worst depth/normal",worst)

    # Axial rays, a fully contained tip and duplicate segments. Coincident
    # surfaces must choose the first segment, even after mesh refinement.
    sample = copy.deepcopy(doc)
    sample.update(width=17,height=17,instances=[dict(mesh=0,material=0),dict(mesh=1,material=1)])
    sample["meshes"][1]=dict(vertices=[[2,0,0],[3,0,0],[3,1,0]],indices=[0,1,2],refinement=dict(levels=1))
    for label,end,widths,depth in [("axial",1,[.4,.1],2.95),("nested",.05,[.4,.1],3.8)]:
        sample["meshes"][0]=dict(strands=dict(counts=[2,2],points=[[0,0,0],[0,0,end]]*2,widths=widths*2))
        for backend in ("cpu","metal"):
            name=label+backend
            _, geom=draw(name,sample,backend)
            hit=struct.unpack_from("<4f4I",geom,(17*8+8)*32)
            assert hit[4:7]==(1,1,1) and math.dist(hit[:4],[depth,0,0,1])<1e-5,hit
            stats=json.loads((work/name/"result.json").read_bytes())["refinement_stats"]
            assert stats["instanced_triangles"]==4 and stats["vertices"]==6,stats

    # A transformed line has different support distances along each axis.
    sample["instances"][0]["transform"]=[[-2,0,0],[0,3,0],[0,0,1],[3,-1,2]]
    for scale in (1,2):
        sample["meshes"][0]=dict(strands=dict(counts=[2],points=[[0,-1,0],[0,1,0]],widths=[.4],width_scale=scale))
        source.write_text(json.dumps(sample))
        camera=json.loads(command("navigate",source,"--frame","selection","--target","0"))["camera"]
        r=.2*scale
        distance=1.08*math.hypot(2*r,3+3*r,r)*math.hypot(1,.3)/.3
        assert math.dist(camera["eye"],[3,-1,2+distance])<1e-5,camera
    print("Strands axial ray, containment, ties, mixed refinement and selection bounds PASS")

    # Two copies share geometry. One sweeps in X while the other stays
    # still. A unit frame advances the moving hit by width*dx/(2*right*z).
    def pose(x,shear=0):
        return [[1,0,0],[shear,1,0],[0,0,1],[x,0,0]]
    sample=copy.deepcopy(doc)
    sample.update(width=64,height=40,meshes=[dict(strands=dict(counts=[2],points=[[0,-.7,0],[0,.7,0]],
                                                               widths=[.22,.08]))],
                  instances=[dict(mesh=0,material=0,transform=pose(-.6)),
                             dict(mesh=0,material=1,transform=pose(.6,.12))],
                  animation=dict(start=0,end=2,frame=1,tracks=[dict(path="/instances/0/transform",
                      keys=[dict(time=0,value=pose(-.9)),dict(time=2,value=pose(-.3))])]))
    for backend in ("cpu","metal"):
        sharp,geom=draw("sharp-"+backend,sample,backend)
        out=work/("shutter-"+backend)
        command("render",source,"--backend",backend,"--spp","8","--format","raw","--aovs","motion",
                "--shutter",'{"open":-0.5,"close":0.5,"slices":4,"pattern":"midpoint"}',"--output",out)
        assert (out/"frame.geom").read_bytes()==geom and (out/"frame.rgba").read_bytes()!=sharp
        objects=set()
        vectors=struct.iter_unpack("<4fI",(out/"frame.motion").read_bytes())
        for hit,v in zip(struct.iter_unpack("<4f4I",geom),vectors,strict=True):
            if not hit[4]:
                assert v[4]==0
                continue
            objects.add(hit[4])
            dx=64*.3/(2*.48*hit[0]) if hit[4]==1 else 0
            assert v[4]==3 and math.dist(v[:4],[-dx,0,dx,0])<1e-5,(hit,v)
        assert objects=={1,2}
    print("Shared sheared strand, shutter, centre matte and motion vectors PASS")

    bad = [dict(counts=[1,6]),dict(counts=[4,2]),dict(counts=[4,4]),dict(widths=[.1,.2]),
           dict(widths=[0]),dict(widths=[True]),dict(width_scale=.009),dict(width_scale=11),
           dict(points=[GROUP["points"][0]]*7),dict(basis="cubic")]
    for change in bad:
        sample = copy.deepcopy(doc)
        sample["meshes"][0]["strands"].update(change)
        source.write_text(json.dumps(sample))
        command("validate",source,fail=True)
    for invalid in [dict(primitive="disc"),dict(vertices=[],indices=[]),dict(refinement=dict(levels=1))]:
        sample=copy.deepcopy(doc)
        sample["meshes"][0].update(invalid)
        source.write_text(json.dumps(sample))
        command("validate",source,fail=True)
    sample=copy.deepcopy(doc)
    sample["materials"][0]=dict(kind="dielectric",ior=1.5,color=[1,1,1])
    source.write_text(json.dumps(sample))
    command("validate",source,fail=True)
    if "openpbr=1" in command("info"):
        material=dict(kind="open_pbr_surface",inputs=dict(base_color=[.12,.55,.9],specular_roughness=.45))
        sample["materials"][0]=material
        sample.update(width=80,height=50)
        for backend in ("cpu","metal"):
            rgba,geom=draw("coated-"+backend,sample,backend)
            assert any(x[4]==1 for x in struct.iter_unpack("<4f4I",geom))
            assert all(math.isfinite(x) for x in array("f",rgba))
        for field in ("geometry_opacity","transmission_weight","subsurface_weight"):
            material["inputs"]={field:.5}
            source.write_text(json.dumps(sample))
            command("validate",source,fail=True)

    frame=draw("metal",doc,spp=32)
    cpu=draw("cpu",doc,"cpu",32)
    a,b=[array("f",f[0]) for f in [frame,cpu]]
    error=math.dist(a,b)/math.sqrt(sum(x*x for i,x in enumerate(b) if i%4!=3))
    assert error<.001,error
    assert all(x[4:]==y[4:] for x,y in zip(*(struct.iter_unpack("<4f4I",f[1]) for f in (frame,cpu)),strict=True))
    assert {x[6] for x in struct.iter_unpack("<4f4I",frame[1]) if x[4]==1}==set(range(1,6))
    print("Whiskers CPU/Metal relative L2",error,"exact IDs")
    with subprocess.Popen([sys.executable,ROOT/"tools/mote_mcp.py","--scene",SOURCE],cwd=work,
                          text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        try:
            c=Client(proc)
            c.send("initialize",dict(protocolVersion="2025-11-25",capabilities={},clientInfo=dict(name="strands",version="1")))
            c.send("notifications/initialized",notify=True)
            base="/meshes/0/strands"
            scene=dict(scene="whiskers")
            fields=c.call("describe",section="snapshot")["snapshot"]["properties"]["meshes"]["items"]["properties"]
            assert set(fields["strands"]["properties"])==set(GROUP)|{"width_scale"}
            assert c.call("inspect",**scene,view="resolved",path="/meshes/0")["value"]==dict(strands=dict(GROUP,width_scale=1))
            assert c.call("inspect",**scene,path=base)["value"]==GROUP
            for change in bad:
                c.call("edit",**scene,changes=[dict(op="replace",path=base,value=GROUP|change)],error=True)
            for field,value in [("width_scale",1.6),("widths",[.14]),("counts",[3,4]),
                                ("points",[[0,-.88,0]]+GROUP["points"][1:])]:
                change=dict(op="add" if field=="width_scale" else "replace",path=base+"/"+field,value=value)
                rev=c.call("edit",**scene,changes=[change])["revision"]
                args=dict(scene="whiskers",revision=rev)
                assert c.call("inspect",**args,path=base+"/"+field)["value"]==value
                new=copy.deepcopy(doc)
                new["meshes"][0]["strands"][field]=value
                expected=draw("direct-"+field,new,spp=32)
                assert all(x!=y for x,y in zip(frame,expected))
                for _ in range(2):
                    job=c.call("render",**args,spp=32,aovs="geometry",format="raw")["job"]
                    assert c.wait(job)["state"]=="complete"
                    assert tuple(c.read(job,k) for k in ("rgba","geom"))==expected
            assert c.call("inspect",**scene,path=base)["value"]==GROUP
        finally:
            proc.stdin.close()
            assert proc.wait(timeout=10)==0
    print("Native strands, widths, taper, topology edits and MCP replay PASS")
