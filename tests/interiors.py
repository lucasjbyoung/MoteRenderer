"""Nested native glass through both public entry points. See boundaries.mm for the slab oracle."""
from array import array
import json
import math
from pathlib import Path
import subprocess
import sys

from mcp_client import Client

ROOT=Path(__file__).resolve().parents[1]


def exercise(work,command):
    path=ROOT/"fixtures/tidepool.mote"
    crystal=ROOT/"fixtures/stillwater.mote"
    probe=work/"layers.mote"
    doc=json.loads(path.read_bytes())
    # Equal, tangent, partly overlapping and sub-offset gaps are ambiguous.
    for size,x in [(1,0),(.5,.5),(.5,.75),(.5,1.5),(.5,.4999999)]:
        candidate=json.loads(path.read_bytes())
        candidate["instances"]=candidate["instances"][:2]
        candidate["instances"][1]["transform"]=[[size,0,0],[0,size,0],[0,0,size],[x-.49,1,0]]
        probe.write_text(json.dumps(candidate))
        command("validate",probe,fail=True)
    opts=dict(width=96,height=60,spp=32,seed=42,aovs="geometry",format="raw")
    def render(scene,label,backend):
        output=work/label
        args=[item for k,v in opts.items() for item in ("--"+k,str(v))]
        command("render",scene,"--output",output,"--backend",backend,*args)
        return [(output/("frame."+ext)).read_bytes() for ext in ("rgba","geom")]

    def interior(scene):
        line=next(line for line in command("validate",scene).splitlines() if line.startswith("interior_stats "))
        return json.loads(line.split(" ",1)[1])

    # Adding mist preserves glass membership and all geometric outputs.
    # Repeat the test on a mixed mesh and sphere hierarchy.
    for source in (path,crystal):
        candidate=json.loads(source.read_bytes())
        candidate["medium"]=dict(extinction=.1,albedo=.5,g=0)
        probe.write_text(json.dumps(candidate))
        assert interior(probe)==interior(source)
        for backend in ("cpu","metal"):
            label=source.stem+"-atmosphere-"+backend
            baseline,geometry=render(source,label+"-clear",backend)
            mist,ids=render(probe,label,backend)
            assert mist!=baseline and ids==geometry
        candidate["materials"][0]["alpha"]=.15
        probe.write_text(json.dumps(candidate))
        command("validate",probe,fail=True)
    # Swapping declaration order must not change which medium encloses the liquid.
    candidate=json.loads(crystal.read_bytes())
    objects=candidate["instances"]
    objects[0],objects[1]=objects[1],objects[0]
    probe.write_text(json.dumps(candidate))
    by_id={row["instance"]:row for row in interior(probe)["boundaries"]}
    assert [by_id[i]["outside_instance"] for i in (1,2,3)]==[2,0,1]
    # Mesh crossing a mesh, then sphere crossing a mesh.
    for index in (1,2):
        candidate=json.loads(crystal.read_bytes())
        candidate["instances"][index]["transform"][3][0]=.28
        probe.write_text(json.dumps(candidate))
        command("validate",probe,fail=True)
    # At the long octagonal edge the sphere overlaps the projections on
    # both neighbouring face normals. Separation needs the edge axis.
    candidate=json.loads(crystal.read_bytes())
    mesh,bead=candidate["instances"][0],candidate["instances"][2]
    candidate["instances"]=[bead,mesh]
    mesh.pop("transform")
    centre=[1+.1*math.cos(math.pi/8),0,.5+.1*math.sin(math.pi/8)]
    for radius in (.095,.1,.105,2):
        bead["transform"]=[[radius,0,0],[0,radius,0],[0,0,radius],[0,0,0] if radius==2 else centre]
        probe.write_text(json.dumps(candidate))
        if radius in (.1,.105):
            command("validate",probe,fail=True)
        else:
            parents={row["instance"]:row["outside_instance"] for row in interior(probe)["boundaries"]}
            assert parents=={1:0,2:int(radius==2)}
    for problem in ("concavity","winding","faces"):
        candidate=json.loads(crystal.read_bytes())
        mesh=candidate["meshes"][2]
        if problem=="concavity":
            mesh["vertices"][8][0]=.4
        elif problem=="winding":
            mesh["indices"].reverse()
        else:
            candidate["instances"][5]["mesh"]=2
        probe.write_text(json.dumps(candidate))
        fallback=interior(probe)
        assert fallback["model"]=="isolated" and ("128" if problem=="faces" else "convex") in fallback["reason"]

    with subprocess.Popen([sys.executable,ROOT/"tools/mote_mcp.py","--scene",path,"--scene",crystal,"--scene",probe],
                          cwd=work,text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        try:
            c=Client(proc)
            c.send("initialize",dict(protocolVersion="2025-11-25",capabilities={},
                                     clientInfo=dict(name="glass-test",version="1")))
            c.send("notifications/initialized",notify=True)
            schema=c.call("describe",section="snapshot")["snapshot"]
            assert schema==json.loads(command("schema"))["snapshot"]
            spec=schema["properties"]["materials"]["items"]["properties"]
            assert "enclosing glass" in spec["ior"]["description"]
            assert c.call("inspect",scene="tidepool",path="/materials")["value"]==doc["materials"]
            def replace(key,value):
                return dict(op="replace",path=key,value=value)
            for invalid in (replace("/materials/0/ior",1),replace("/materials/1/absorption",[-1,0,0]),
                            replace("/instances/1/transform",doc["instances"][0]["transform"])):
                c.call("edit",scene="tidepool",changes=[invalid],error=True)
            assert c.call("validate",scene="layers")["interior_stats"]==fallback
            def replay(revision,source,scene="tidepool"):
                stats=c.call("validate",scene=scene,revision=revision)["interior_stats"]
                assert stats==interior(source)
                frames=[]
                for backend in ("cpu","metal"):
                    raw,geom=render(source,f"{scene}-{revision}-{backend}",backend)
                    job=c.call("render",scene=scene,revision=revision,backend=backend,**opts)["job"]
                    result=c.wait(job)
                    assert result["state"]=="complete" and result["interior_stats"]==stats
                    assert c.read(job,"rgba")==raw and c.read(job,"geom")==geom
                    frames.append(array("f",raw))
                a,b=frames
                rgb=[i for i in range(len(a)) if i%4!=3]
                err=math.sqrt(sum((a[i]-b[i])**2 for i in rgb)/sum(a[i]**2 for i in rgb))
                print(f"{scene} revision {revision} CPU/Metal linear RGB L2 {err:.8g}")
                # Independent analytic thresholds live in boundaries.mm.
                # Keep the off-axis, finite-sample backend comparison separate.
                assert err<1.e-4
                return raw,geom
            original,geometry=replay(0,path)
            changes=[replace("/materials/1/ior",1.52),replace("/materials/0/absorption",[.05,.9,.15])]
            rev=c.call("edit",scene="tidepool",changes=changes)["revision"]
            for change in changes:
                assert c.call("inspect",scene="tidepool",revision=rev,path=change["path"])["value"]==change["value"]
            probe.write_bytes(c.snapshot("tidepool",rev))
            edited,unchanged=replay(rev,probe)
            assert edited!=original and unchanged==geometry
            assert render(path,"glass-repeat","metal")==[original,geometry]
            pose=json.loads(crystal.read_bytes())
            stats=interior(crystal)
            assert stats["camera_instance"]==0 and stats["sampled_origin"] is False
            lagoon=next(row for row in stats["boundaries"] if row["instance"]==2)
            assert lagoon["shape"]=="convex_mesh" and lagoon["outside_instance"]==1
            assert math.isclose(lagoon["inside_ior"],1.33,rel_tol=1e-6)
            assert math.isclose(lagoon["outside_ior"],1.52,rel_tol=1e-6)
            crossing=replace("/instances/1/transform/3/0",.28)
            c.call("edit",scene="stillwater",changes=[crossing],error=True)
            view,clear_picks=replay(0,crystal,"stillwater")
            inside=dict(pose["camera"],eye=[-.49,.88,0],near_clip=.01,radius=.025,focus=.6)
            previous=rev
            rev=c.call("edit",scene="stillwater",changes=[replace("/camera",inside)])["revision"]
            assert rev==previous+1  # A rejected edit must not consume a session revision.
            probe.write_bytes(c.snapshot("stillwater",rev))
            stats=interior(probe)
            assert stats["camera_instance"]==2 and stats["sampled_origin"] is True
            new,_=replay(rev,probe,"stillwater")
            assert view!=new
            def add(key,value):
                return dict(op="add",path=key,value=value)
            edits=[add("/materials/1/alpha",.2),add("/materials/1/glass_scattering","nested")]
            for invalid in (crossing,add("/materials/0/alpha",.2),
                            add("/medium",dict(extinction=.1,albedo=.5,g=0))):
                c.call("edit",scene="stillwater",revision=0,changes=edits+[invalid],error=True)
            rough=c.call("edit",scene="stillwater",revision=0,changes=edits)["revision"]
            assert rough==rev+1
            assert c.call("inspect",scene="stillwater",revision=rough,view="resolved",
                          path="/materials/1/glass_scattering")["value"]=="nested"
            probe.write_bytes(c.snapshot("stillwater",rough))
            assert interior(probe)==interior(crystal)
            frosted,picks=replay(rough,probe,"stillwater")
            assert frosted!=view and picks==clear_picks
        finally:
            proc.stdin.close()
            assert proc.wait(timeout=10)==0
    print("Nested sphere and mesh validation, absolute index, absorption, geometry and MCP replay PASS")
