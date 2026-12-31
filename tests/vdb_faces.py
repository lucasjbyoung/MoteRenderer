"""Opposite-face reconstruction, emission masks and independent shutter replays."""
from array import array
import json
import math
from pathlib import Path
import subprocess
import sys

from mcp_client import Client

ROOT = Path(__file__).resolve().parents[1]


def outside_smoke(work,command,read,opts):
    """Keep the density-only import control separate from native volume references."""
    unit=[1.769931078,.8447036743,.2706384659]  # 3000 K, tests/thermal.py
    def source(mask):
        return [mask*v for v in unit]

    # By default, smoke alone sets the bounds. A weighting edit after import
    # cannot recover the lights outside them or undo a mass-weighted mix.
    halo=read("Halo",*opts)["snapshot"]["medium"]
    assert halo["density"]["values"]==[1] and halo["temperature"]["radiance"]==[source(0)]
    command("import-vdb",work/"HaloClear.vdb",*opts,fail=True)
    wide=read("HaloWide",*opts)["snapshot"]["medium"]
    rho=[.5]+[0]*62+[.5]
    assert wide["density"]["values"]==rho
    rgb=wide["temperature"]["radiance"]
    assert rgb[:-1]==[source(0)]*63
    assert all(math.isclose(a,b,abs_tol=1e-8) for a,b in zip(rgb[-1],source(.5)))

    # Independently reconstruct the desired sources from the authored
    # voxel coordinates. These three scenes do not use the reader's data.
    fixture=json.loads((ROOT/"fixtures/studio.mote").read_bytes())
    fixture.pop("light")
    fixture.update(width=16,height=16,instances=[dict(mesh=0,material=0,mask=0)],
                   environment=dict(width=1,height=1,pixels=[[0,0,0]]))
    fixture["camera"].update(eye=[0,0,130],right=[.0001,0,0],up=[0,.0001,0])
    def chart(name,center,length,values,masks,mu,expected):
        temp=dict(values=[3000 if v else 0 for v in masks],radiance=list(map(source,masks)),
                  strength=1,weighting="independent")
        fixture["medium"]=dict(center=[0,0,center],size=[1,1,length],extinction=mu,albedo=0,g=0,
                               density=dict(profile="custom",resolution=[1,1,len(values)],values=values),
                               temperature=temp)
        imported=read(name,*opts,"--strength","1","--weighting","independent")
        assert imported["report"]["light_only_cells"]==sum(m>0 and d==0 for m,d in zip(masks,values))
        medium=imported["snapshot"]["medium"]
        assert medium["density"]==fixture["medium"]["density"] and medium["size"]==[1,1,length]
        assert medium["temperature"]["values"]==temp["values"]
        converted=work/(name+"-import.mote")
        converted.write_text(json.dumps(dict(fixture,medium=dict(medium,extinction=mu,albedo=0,g=0))))
        path=work/(name+".mote")
        path.write_text(json.dumps(fixture))
        for device in ("cpu","metal"):
            out=work/(name+"-"+device)
            command("render",path,"--backend",device,"--spp","8","--seed","42",
                    "--format","raw","--output",out)
            data=array("f",(out/"frame.rgba").read_bytes())
            actual=work/(name+"-import-"+device)
            command("render",converted,"--backend",device,"--spp","8","--seed","42",
                    "--format","raw","--output",actual)
            assert (actual/"frame.rgba").read_bytes()==data.tobytes()
            target=source(expected)
            error=max(abs(v-target[i%4]) for i,v in enumerate(data) if i%4<3)
            assert error<3e-6,(name,device,error)
            print(name,device,"native reference maximum absolute error",error)
    # The near 3/4 source sees no attenuation. Only the far 1/4 crosses smoke.
    chart("Halo",0,3,[0,1,0],[.25,0,.75],math.log(2),.75+.25/2)
    chart("HaloClear",0,3,[0,0,0],[.25,0,.75],math.log(2),1)
    # Two metres per reduced cell, with half of each cell glowing.
    chart("HaloWide",63.5,128,rho,[.5]+[0]*62+[.25],0,1.5)


def light_motion(work,command,read,path,luminance,vel,mask,temp):
    """Active tile reduction, distinct light keys, outflow and MCP replay."""
    independent=("--weighting","independent")
    for name,extra in [("Halo",()),("HaloSpan",temp),("HaloWide",(*temp,"--sampling","exact")),
                       ("HaloConflict",(*temp,*mask,*vel)),("Cold",temp)]:
        command("import-vdb",path(name),*independent,*extra,fail=True)
    assert read("HaloConflict",*temp,*mask,*independent)["report"]["reduced"]
    assert read("HaloClear",*mask,*independent)["report"]["light_only_cells"]==2
    assert read("Halo",*temp,*mask,*independent,"--strength","0")["report"]["light_only_cells"]==2
    tile=read("HaloTile",*temp,*independent)
    assert tile["report"]["light_only_cells"]==512 and tile["report"]["source_resolution"]==[65,8,8]
    settings=tile["report"]["settings"]
    def transfer(sparse):
        return json.loads(subprocess.check_output([ROOT/"build/mote-vdb",path("HaloTile"),"density","1","y","fit",
                           json.dumps(dict(settings,sparse_transfer=sparse))]))
    dense,packed=transfer(False),transfer(True)
    assert packed["occupied"]==[i for i,(d,t) in enumerate(zip(dense["values"],dense["temperatures"])) if d or t]
    for key in ("values","temperatures","radiance"):
        assert packed[key]==[dense[key][i] for i in packed["occupied"]]
    # Every row spans 65 source voxels. Seven full cells plus 57/65 of
    # the eighth remain luminous in the 64-cell output.
    rgb=tile["snapshot"]["medium"]["temperature"]["radiance"]
    for offset in range(0,len(rgb),64):
        assert all(math.isclose(luminance(rgb[offset+i]),v,abs_tol=2e-6)
                   for i,v in enumerate([1]*7+[57/65]+[0]*56))
    glide=[path("GlideA"),path("GlideB")]
    # Without the second key the box is exactly one metre wide. A source
    # moving at 2 m/s is halfway out after 6 frames and gone after 12.
    exiting=work/"exit.mote"
    exiting.write_bytes(command("import-vdb",glide[0],*temp,*independent,*vel).encode())
    for t,remaining in [(7,.5),(13,0),(25,0)]:
        m=json.loads(command("evaluate",exiting,"--time",str(t)))["medium"]
        assert m["size"]==[1,1,1]
        assert math.isclose(luminance(m["temperature"]["radiance"][0]),remaining,abs_tol=2e-6)
    args=[*temp,*independent,"--next",glide[1],"--frame-step","24",*vel]
    wire=command("import-vdb",glide[0],*args).encode()
    scene=work/"glide.mote"
    scene.write_bytes(wire)
    for t,x in [(1,0),(7,0.5),(13,1),(19,1.5),(25,2)]:
        m=json.loads(command("evaluate",scene,"--time",str(t)))["medium"]
        assert m["density"]["values"]==[0]*3
        h=m["temperature"]
        assert h["weighting"]=="independent"
        if "radiance" in h:
            assert all(math.isclose(luminance(v),max(0,1-abs(i-x)),abs_tol=2e-6)
                       for i,v in enumerate(h["radiance"]))
        else:
            assert h["values"]==[3000 if i==x else 0 for i in range(3)]
    launch=[sys.executable,ROOT/"tools/mote_mcp.py","--scene",glide[0],"--vdb-next",glide[1],
            "--vdb-temperature-grid","temperature","--vdb-weighting","independent"]
    with subprocess.Popen(launch,cwd=work,text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        try:
            c=Client(proc)
            c.send("initialize",dict(protocolVersion="2025-11-25",capabilities={},clientInfo=dict(name="glide",version="1")))
            c.send("notifications/initialized",notify=True)
            assert json.loads(c.snapshot("GlideA"))["medium"]["temperature"]["weighting"]=="independent"
            for f in glide:
                f.unlink()
            opt=dict(scene="GlideA",temperature_grid="temperature",velocity_grid="vel",frame_step=24)
            for mode in ("density","unsupported"):
                c.call("import_vdb",weighting=mode,error=True,**opt)
            opt.update(weighting="independent")
            r=c.call("import_vdb",dry_run=True,**opt)["report"]
            assert [k["light_only_cells"] for k in r["frames"]]==[1,1]
            assert r["resolution"]==[3,1,1] and r["settings"]["weighting"]=="independent"
            rev=c.call("import_vdb",**opt)["revision"]
            assert rev==1 and c.snapshot("GlideA",rev)==wire
            for device in ("cpu","metal"):
                out=work/("glide-"+device)
                command("render",scene,"--time","13","--width","80","--height","48","--spp","16",
                        "--seed","42","--backend",device,"--format","raw","--output",out)
                job=c.call("render",scene="GlideA",revision=rev,time=13,width=80,height=48,spp=16,seed=42,
                           backend=device,format="raw")["job"]
                assert c.wait(job)["state"]=="complete" and c.read(job,"rgba")==(out/"frame.rgba").read_bytes()
        finally:
            proc.stdin.close()
            proc.wait(timeout=10)
    print("Independent VDB tiles, moving light, frozen MCP and raw replay PASS")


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
    outside_smoke(work,command,read,(*mask,*temp))
    light_motion(work,command,read,path,luminance,vel,mask,temp)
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
