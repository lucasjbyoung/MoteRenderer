"""Opposite-face reconstruction, emission masks and independent shutter replays."""
import json
import math
from pathlib import Path
import subprocess
import sys

from mcp_client import Client

ROOT = Path(__file__).resolve().parents[1]


def test(work,command):
    def path(name):
        return work/(name+".vdb")

    def read(name,*opts):
        return json.loads(command("import-vdb",path(name),"--report",*opts))

    def vectors(doc):
        return doc["animation"]["density"]["velocity"]["vectors"]

    def luminance(rgb):
        return sum(a*b for a,b in zip(rgb,[.21263901,.71516868,.07219232]))

    vel=("--velocity-grid","vel")
    mask=("--flame-grid","flame")
    temp=("--temperature-grid","temperature")
    fields=(*vel,*mask,"--strength","4")
    centered=("--velocity-layout","centered")
    forced=("--velocity-layout","staggered")
    a=read("FaceSlab",*fields)
    doc=a["snapshot"]
    r=a["report"]
    assert r["velocity_tag"]==r["velocity_layout"]=="staggered"
    assert r["vector_grids"]==["vel"] and set(r["scalar_grids"])=={"density","temperature","flame"}
    assert r["peak_flame"]==.25 and r["peak_kelvin"]==3000
    assert vectors(doc)==[[0,0,0]]*2+[[1,0,0]]+[[0,0,0]]*2
    assert math.isclose(luminance(doc["medium"]["temperature"]["radiance"][2]),.25,rel_tol=2e-6)
    assert read("FaceSlab",*fields,*temp)["snapshot"]==doc
    assert read("Untagged",*fields,*forced)["snapshot"]==doc
    frozen=read("FaceSlab",*fields,*centered)
    assert frozen["report"]["velocity_tag"]=="staggered" and frozen["report"]["velocity_layout"]=="centered"
    assert vectors(frozen["snapshot"])[2]==[0,0,0] and read("Untagged",*fields)["snapshot"]==frozen["snapshot"]
    frames=read("FaceSlab",*fields,"--next",path("Untagged"))
    assert [f["velocity_layout"] for f in frames["report"]["frames"]]==["staggered","centered"]
    assert frames["snapshot"]["animation"]["density"]["keys"][1]["vectors"][2]==[0,0,0]
    assert vectors(read("ReflectedFaces",*vel)["snapshot"])[2]==[2,-1,3]
    reflected=read("ReflectedFaces",*vel,"--velocity-units","index","--units","cm","--up-axis","z")
    assert vectors(reflected["snapshot"])[2]==[-.04,-.03,.12]
    reduced=read("FaceFit",*fields,*temp)["snapshot"]
    assert vectors(reduced)[0]==[5.25,0,0] and vectors(reduced)[-1]==[.5,0,0]
    assert reduced["medium"]["density"]["values"]==[2]+[0]*62+[.5]
    light=reduced["medium"]["temperature"]["radiance"]
    assert math.isclose(luminance(light[0]),.625,rel_tol=2e-6) and light[-1]==[0,0,0]
    for name,opts in [("BadMask",mask),("StaggeredScalar",()),("FaceSlab",forced),
                      ("FaceSlab",[*mask,"--flame-kelvin","999"]),("FaceSlab",["--flame-grid","density"]),
                      ("FaceSlab",[*temp,"--flame-grid","temperature"]),("FaceSlab",["--flame-grid","vel"]),
                      ("FaceSlab",[*temp,*mask,"--flame-kelvin","2500"]),("FaceSlab",[*vel,"--velocity-layout","mac"])]:
        command("import-vdb",path(name),*opts,fail=True)

    source=work/"faces.mote"
    for sign,expected in [(1,[0,0,.5,.5,0]),(-1,[0,.5,.5,0,0])]:
        source.write_text(json.dumps(read("FaceSlab",*fields,"--velocity-scale",str(sign))["snapshot"]))
        assert json.loads(command("evaluate",source,"--time","13"))["medium"]["density"]["values"]==expected

    def draw(scene,tag,backend,blur=False):
        target=work/("faces-"+backend+tag)
        if blur:
            scene=json.loads(json.dumps(scene))
            scene["animation"]["shutter"]=dict(open=-.5,close=.5,slices=4,pattern="midpoint")
        source.write_text(json.dumps(scene))
        command("render",source,"--backend",backend,"--width","80","--height","48","--spp","64","--seed","42",
                "--format","raw","--time","13","--output",target)
        return (target/"frame.rgba").read_bytes()

    # Independent cell-centred velocity and unmasked thermal source at one quarter strength.
    reference=read("Untagged",*temp,*vel,"--strength","1")["snapshot"]
    vectors(reference)[2]=[1,0,0]
    alternate=read("FaceSlab",*fields,"--flame-kelvin","2400",*forced)
    for backend in ("cpu","metal"):
        film=draw(doc,"auto",backend)
        assert film==draw(reference,"reference",backend)
        assert film!=draw(frozen["snapshot"],"fixed",backend)
        assert film!=draw(alternate["snapshot"],"warm",backend)
        assert film!=draw(doc,"blur",backend,True)==draw(reference,"blurred-reference",backend,True)
    wire=command("import-vdb",path("FaceSlab"),*fields).encode()
    with subprocess.Popen([sys.executable,ROOT/"tools/mote_mcp.py","--scene",path("FaceSlab")],
                          cwd=work,text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        try:
            c=Client(proc)
            c.send("initialize",dict(protocolVersion="2025-11-25",capabilities={},clientInfo=dict(name="faces",version="1")))
            c.send("notifications/initialized",notify=True)
            c.call("info")
            path("FaceSlab").unlink()
            opt=dict(scene="FaceSlab",velocity_grid="vel",flame_grid="flame",strength=4)
            for bad in [dict(flame_grid="density"),dict(flame_kelvin=12001),dict(velocity_layout="corner")]:
                c.call("import_vdb",error=True,**dict(opt,**bad))
            assert c.call("import_vdb",dry_run=True,velocity_layout="staggered",flame_kelvin=2400,
                          **opt)["report"]==alternate["report"]
            rev=c.call("import_vdb",**opt)["revision"]
            assert rev==1 and c.snapshot("FaceSlab",rev)==wire
            job=c.call("render",scene="FaceSlab",revision=rev,time=13,width=80,height=48,spp=64,seed=42,
                       backend="metal",format="raw")["job"]
            assert c.wait(job)["state"]=="complete" and c.read(job,"rgba")==film
        finally:
            proc.stdin.close()
            proc.wait(timeout=10)
    print("Staggered faces, reflected axes, weighted flame, shutter reference and frozen MCP PASS")
    # Exercise the actual five-file example close to the default 8 MiB
    # revision limit, including the frozen sources and paged scene output.
    files=[path(f"Beacon-{i:02}") for i in range(1,6)]
    flags=[*temp,"--temperature-mode","normalized",*mask,*vel,"--strength","2","--frame-step","4"]
    wire=command("import-vdb",files[0],*flags,*[v for f in files[1:] for v in ("--next",f)]).encode()
    source.write_bytes(wire)
    target=work/"beacon-reference"
    command("render",source,"--time","8.5","--width","96","--height","60","--spp","32",
            "--seed","42","--backend","metal","--format","raw","--output",target)
    launch=[sys.executable,ROOT/"tools/mote_mcp.py","--scene",files[0],
            *[v for f in files[1:] for v in ("--vdb-next",f)]]
    with subprocess.Popen(launch,cwd=work,text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        try:
            c=Client(proc)
            c.send("initialize",dict(protocolVersion="2025-11-25",capabilities={},clientInfo=dict(name="beacon",version="1")))
            c.send("notifications/initialized",notify=True)
            c.call("info")
            for f in files:
                f.unlink()
            opt=dict(scene="Beacon-01",temperature_grid="temperature",temperature_mode="normalized",
                     flame_grid="flame",velocity_grid="vel",velocity_layout="auto",strength=2,frame_step=4)
            preview=c.call("import_vdb",dry_run=True,**opt)["report"]
            assert [f["time"] for f in preview["frames"]]==[1,5,9,13,17]
            assert all(f["velocity_layout"]=="staggered" and 0<f["peak_flame"]<=1 for f in preview["frames"])
            rev=c.call("import_vdb",**opt)["revision"]
            assert rev==1 and c.snapshot("Beacon-01",rev)==wire
            # The mask and source are already integrated. A temperature
            # remap would flatten the flame into the cold smoke.
            c.call("edit",scene="Beacon-01",revision=rev,error=True,changes=[
                dict(op="add",path="/medium/temperature/colour_ramp",
                     value=[dict(kelvin=1000,rgb=[0]*3),dict(kelvin=3000,rgb=[1]*3)])])
            assert c.snapshot("Beacon-01",rev)==wire
            job=c.call("render",scene="Beacon-01",revision=rev,time=8.5,width=96,height=60,spp=32,
                       seed=42,backend="metal",format="raw")["job"]
            assert c.wait(job,timeout=45)["state"]=="complete" and c.read(job,"rgba")==(target/"frame.rgba").read_bytes()
        finally:
            proc.stdin.close()
            proc.wait(timeout=10)
    print("Beacon five-file MCP preflight, paged snapshot and exact subframe film PASS")
