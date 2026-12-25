"""Check point instancing, time, replay, readback and rejection over CLI and MCP."""
import copy
import json
import math
from pathlib import Path
import subprocess
import sys

from mcp_client import Client

ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/"fixtures/particles.mote"
PRIMITIVES=[dict(primitive=shape) for shape in ("sphere","disc")]


def test(work,command):
    work=work/"particle-tests"
    work.mkdir()
    doc=json.loads(SOURCE.read_bytes())
    points=doc["animation"]["points"]
    def pose(t,source=SOURCE):
        return json.loads(command("evaluate",source,"--time",str(t)))
    assert [v["id"] for v in pose(0)["instances"][1:]]==["point-9","point-14","point-67","point-100","point-105"]
    assert pose(3.999)["instances"][2]["mask"]==0 and pose(4)["instances"][2]["mask"]==255
    assert pose(36.99)["instances"][3]["mask"]==255 and pose(37)["instances"][3]["mask"]==0
    p=pose(12)["instances"][1]["transform"]
    assert math.dist(p[3],[-.14,1.82,0])<1e-6 and math.dist(p[0],[.5*math.cos(1),.5*math.sin(1),0])<1e-6
    fixture=work/"changed-points.mote"
    for key,bad in (("indices",3),("ids",9),("ids",True),("radii",0),("velocities",[1,2]),
                    ("orientations",[1,1,0,0]),("angular_velocities",[True,0,0]),("deaths",-1)):
        changed=copy.deepcopy(doc)
        changed["animation"]["points"][key][0]=bad
        fixture.write_text(json.dumps(changed))
        command("validate",fixture,fail=True)
    changed=copy.deepcopy(doc)
    for key,values in changed["animation"]["points"].items():
        if key not in ("prototypes","origin"):
            values.reverse()
    fixture.write_text(json.dumps(changed))
    assert pose(12,fixture)==pose(12)
    baked=work/"point-pose.mote"
    baked.write_text(json.dumps(pose(12)))
    def draw(label,source,backend,extra=(),active=5):
        folder=work/label
        command("render",source,"--spp","8","--format","raw","--aovs","geometry",
                "--output",folder,"--backend",backend,*extra)
        stats=json.loads((folder/"result.json").read_bytes())
        if source!=baked:
            assert stats["point_stats"]["active"]==active and stats["point_stats"]["prototypes"]==3
        return tuple((folder/f"frame.{k}").read_bytes() for k in ("rgba","geom"))
    for backend in ("cpu","metal"):
        frame=draw("point-"+backend,SOURCE,backend)
        assert frame==draw("baked-"+backend,baked,backend)
        assert frame==draw("reordered-"+backend,fixture,backend)
    opts=dict(scene="particles",format="raw",spp=8,aovs="geometry")
    with subprocess.Popen([sys.executable,ROOT/"tools/mote_mcp.py","--scene",SOURCE],
                          cwd=work,text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        try:
            c=Client(proc)
            c.send("initialize",dict(protocolVersion="2025-11-25",capabilities={},
                                     clientInfo=dict(name="points",version="1")))
            c.send("notifications/initialized",notify=True)
            schema=c.call("describe",section="snapshot")["snapshot"]["properties"]
            assert set(schema["animation"]["properties"]["points"]["properties"])==set(points)
            path="/animation/points"
            assert c.call("inspect",scene="particles",path=path)["value"]==points
            assert c.call("inspect",scene="particles",time=12,path="/instances/1")["value"]==pose(12)["instances"][1]
            change=dict(op="replace",path=path+"/radii/0",value=.4)
            c.call("edit",scene="particles",changes=[dict(change,value=-.1)],error=True)
            revision=c.call("edit",scene="particles",changes=[change])["revision"]
            job=c.call("render",**opts)["job"]
            assert c.wait(job)["point_stats"]["active"]==5
            assert tuple(c.read(job,k) for k in ("rgba","geom"))==frame
            altered=c.call("render",revision=revision,**opts)["job"]
            assert c.wait(altered)["state"]=="complete"
            assert c.read(altered,"rgba")!=frame[0] and c.read(altered,"geom")!=frame[1]
            primitive=schema["meshes"]["items"]["properties"]["primitive"]
            assert primitive["enum"]==["sphere","disc"]
            previous=frame
            for primitive in PRIMITIVES:
                shape=primitive["primitive"]
                patch=dict(op="replace",path="/meshes/1",value=primitive)
                for invalid in (dict(primitive="cube"),dict(primitive=shape,vertices=[])):
                    c.call("edit",scene="particles",changes=[dict(patch,value=invalid)],error=True)
                rev=c.call("edit",scene="particles",changes=[patch])["revision"]
                args=dict(scene="particles",revision=rev)
                assert c.call("inspect",**args,path="/meshes/1")["value"]==patch["value"]
                path_doc=copy.deepcopy(doc)
                path_doc["meshes"][1]=patch["value"]
                fixture.write_text(json.dumps(path_doc))
                direct=draw(shape,fixture,"metal")
                assert direct[0]!=previous[0] and direct[1]!=previous[1]
                for _ in range(2):
                    job=c.call("render",revision=rev,**opts)["job"]
                    assert c.wait(job)["state"]=="complete"
                    assert tuple(c.read(job,k) for k in ("rgba","geom"))==direct
                previous=direct
            shutter=dict(open=-.25,close=.25,slices=4,pattern="midpoint")
            run=c.call("sequence",start=4,end=12,step=8,shutter=shutter,**opts)["job"]
            assert c.wait(run)["completed"]==2
            for t in (4,12):
                blur=draw(f"point-shutter-{t}",SOURCE,"metal",("--time",str(t),"--shutter",json.dumps(shutter)),active=4 if t==4 else 5)
                assert tuple(c.read(run,k,frame=t) for k in ("rgba","geom"))==blur
        finally:
            proc.stdin.close()
            assert proc.wait(timeout=10)==0
    print("Points stable IDs, velocity, spin, lifespan, baked meshes, MCP, shutter sequence PASS")
