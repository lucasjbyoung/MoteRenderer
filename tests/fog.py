"""Bounded homogeneous fog. CLI / MCP equivalence and independent lighting integrals."""
from array import array
import json
import math
from pathlib import Path
import subprocess
import sys

from mcp_client import Client

ROOT = Path(__file__).resolve().parents[1]


def sky_slab(work, command):
    # Isotropic 1-event slab against a constant sky. Integrate over optical
    # depth analytically for each exit cosine, then use midpoint quadrature.
    # At a half-width of 10000 m the side contribution is negligible.
    tau, albedo, count = .4, .75, 4096
    def contribution(u):
        near = -math.expm1(-tau*(1+1/u))/(1+1/u)
        far = math.exp(-tau)*(-math.expm1(-tau*(1/u-1)))/(1/u-1)
        return .5*(near+far)
    truth = math.exp(-tau)+albedo*sum(contribution((i+.5)/count) for i in range(count))/count
    doc = json.loads((ROOT/"fixtures/studio.mote").read_bytes())
    doc.pop("light")
    doc["camera"].update(eye=[0,0,2],right=[.0001,0,0],up=[0,.0001,0])
    doc.update(width=32,height=32,instances=[dict(mesh=0,material=0,mask=0)],
               medium=dict(center=[0,0,0],size=[20000,20000,1],extinction=tau,albedo=albedo,g=0),
               environment=dict(width=1,height=1,pixels=[[1,1,1]]))
    path = work/"sky-slab.mote"
    path.write_text(json.dumps(doc))
    for backend in ("metal","cpu"):
        folder = work/("sky-slab-"+backend)
        command("render",path,"--backend",backend,"--depth","1","--spp","256","--seed","42",
                "--format","raw","--output",folder)
        values = array("f",(folder/"frame.rgba").read_bytes())[::4]
        measured = sum(values)/len(values)
        print(f"Fog sky {backend} expected {truth:.8f} observed {measured:.8f}")
        # Isotropic phase and uniform sky use identical PDFs. Complementary
        # MIS weights are 1/2, so each sample lies in [0,1]. Five worst-case SE.
        assert abs(measured-truth) < .005


def layered_slab(work, command):
    # Optional layered Metal library has its own specialisation cache. Look
    # through a metre of absorber at a unit-radiance emissive surface.
    surface = dict(kind="open_pbr_surface",inputs=dict(base_weight=0,specular_weight=0,
                   emission_color=[1,1,1],emission_luminance=1))
    doc = dict(version=1,width=16,height=16,materials=[surface],
               camera=dict(eye=[0,0,2],forward=[0,0,-1],right=[.0001,0,0],up=[0,.0001,0]),
               meshes=[dict(vertices=[[-2,-2,0],[2,-2,0],[0,2,0]],indices=[0,1,2])],
               instances=[dict(mesh=0,material=0)],
               medium=dict(center=[0,0,1],size=[2,2,1],extinction=.4,albedo=0,g=0))
    path = work/"layered-slab.mote"
    path.write_text(json.dumps(doc))
    for backend in ("metal","cpu"):
        target = work/("layered-slab-"+backend)
        command("render",path,"--backend",backend,"--spp","8","--depth","1",
                "--format","raw","--output",target)
        rgb = array("f",(target/"frame.rgba").read_bytes())
        # The near-axial slant changes the unit length by at most 1e-8.
        error = max(abs(x-math.exp(-.4)) for i,x in enumerate(rgb) if i%4!=3)
        print(f"Fog over emissive OpenPBR {backend} maximum error {error:.8g}")
        assert error < 1e-6
    surface["inputs"] = dict(transmission_weight=1,transmission_depth=.62,transmission_color=[.4,.6,.83])
    # Use a validated closed shell. An open triangle would fail earlier
    # regardless of fog and would not test the incompatible interior.
    doc["meshes"] = [json.loads((ROOT/"fixtures/solstice.mote").read_bytes())["meshes"][1]]
    doc["medium"]["extinction"] = 0
    path.write_text(json.dumps(doc))
    command("validate",path)
    doc["medium"]["extinction"] = .4
    path.write_text(json.dumps(doc))
    command("validate",path,fail=True)


def exercise(work, command):
    sky_slab(work,command)
    if "openpbr=1" in command("info"):
        layered_slab(work,command)
    path = ROOT/"fixtures/solstice.mote"
    doc = json.loads(path.read_bytes())
    probe = work/"haze.mote"
    fog = doc["medium"]
    options = dict(width=80,height=50,spp=32,seed=42,aovs="geometry",format="raw")
    with subprocess.Popen([sys.executable,ROOT/"tools/mote_mcp.py","--scene",path],
                          cwd=work,text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        try:
            c = Client(proc)
            c.send("initialize",dict(protocolVersion="2025-11-25",capabilities={},
                                     clientInfo=dict(name="fog-test",version="1")))
            c.send("notifications/initialized",notify=True)
            def call(tool,**args):
                return c.call(tool,scene="solstice",**args)
            def change(field,value):
                return dict(op="replace",path=field,value=value)
            spec = c.call("describe",section="snapshot")["snapshot"]["properties"]["medium"]
            assert spec == json.loads(command("schema"))["snapshot"]["properties"]["medium"]
            assert set(spec["properties"]) == set(fog)
            assert "center" not in spec["required"] and "size" not in spec["required"]
            assert call("inspect",path="/medium")["value"] == fog
            for invalid in (dict(op="remove",path="/medium/center"),dict(op="remove",path="/medium/size"),
                            change("/medium/size",[1,0,1]),change("/medium/size",[-1,1,1]),
                            change("/medium/center",[1,2]),change("/medium/center",[1e15,0,0]),
                            change("/medium/g",-.951),change("/medium/albedo",1.01),
                            change("/medium/extinction",-1),dict(op="add",path="/materials/0/alpha",value=.1)):
                call("edit",changes=[invalid],error=True)
            assert call("validate")["medium_stats"]["eye_in_fog"] is False

            def render(rev,backend,label):
                probe.write_bytes(c.snapshot("solstice",rev))
                validation = call("validate",revision=rev)
                stats = validation.get("medium_stats")
                raw = command("validate",probe)
                assert stats == next((json.loads(s.split(" ",1)[1]) for s in raw.splitlines()
                                      if s.startswith("medium_stats ")),None)
                target = work/f"fog-{label}-{backend}"
                flags = [item for k,v in options.items() for item in ("--"+k,str(v))]
                command("render",probe,"--backend",backend,"--output",target,*flags)
                job = call("render",revision=rev,backend=backend,**options)["job"]
                status = c.wait(job)
                assert status["state"] == "complete" and status.get("medium_stats") == stats
                film = [(target/("frame."+k)).read_bytes() for k in ("rgba","geom")]
                assert film == [c.read(job,k) for k in ("rgba","geom")]
                return film

            original,geometry = render(0,"metal","initial")
            cpu,_ = render(0,"cpu","initial")
            a,b = array("f",cpu),array("f",original)
            error = math.sqrt(sum((x-y)**2 for x,y in zip(a,b))/sum(x*x for i,x in enumerate(a) if i%4!=3))
            print(f"Solstice CPU/Metal linear RGB relative L2 {error:.8g}")
            assert error < 1e-4
            for key,value in dict(extinction=0,albedo=.31,g=-.4,center=[0,1.45,0],size=[2,2,1]).items():
                rev = call("edit",changes=[change("/medium/"+key,value)])["revision"]
                assert call("inspect",path="/medium/"+key,revision=rev)["value"] == value
                edited,ids = render(rev,"metal",key)
                assert edited != original and ids == geometry
                if key == "extinction":
                    off = call("edit",changes=[dict(op="remove",path="/medium")])["revision"]
                    assert render(off,"metal","removed") == [edited,geometry]
            for eye,inside in [([0,2,-.5],True),([.27,.9241,-.1],False)]:
                rev = call("edit",changes=[change("/camera/eye",eye)])["revision"]
                report = call("validate",revision=rev)
                assert report["medium_stats"]["eye_in_fog"] is inside
            assert render(0,"metal","repeat") == [original,geometry]
        finally:
            proc.stdin.close()
            assert proc.wait(timeout=10)==0
    print("Local fog validation, field effects, geometry and exact CLI/MCP replay PASS")
