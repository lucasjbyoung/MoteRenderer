"""OpenVDB import through the file, snapshot and frozen stdio interfaces."""
from array import array
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

from mcp_client import Client

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT/"build"


def test(work, command):
    subprocess.run([BUILD/"vdb-fixtures",work],check=True)
    def read(name,*args):
        return json.loads(command("import-vdb",work/(name+".vdb"),"--report",*args))
    plume = work/"Plume.vdb"
    schema = json.loads(command("schema"))["import_vdb"]
    data = read("Plume")
    r = data["report"]
    defaults = dict(grid="density",units="m",up_axis="y",sampling="fit",view="perspective")
    defaults.update(weighting="density",velocity_layout="auto",flame_kelvin=3000,temperature_mode="kelvin",kelvin_min=1200,kelvin_max=3200,strength=.25,
                    velocity_units="world",velocity_scale=1,start_frame=1,frame_step=1,duration=25,
                    interpolation="linear",fps="24")
    assert {k:v["default"] for k,v in schema.items() if "default" in v} == defaults == r["settings"]
    assert r["grids"]==["density","thin smoke"] and r["active_voxels"]==3
    assert r["index_bounds"]==[[-2,-1,2],[0,0,3]] and r["bounds"]==[[4.5,-7,16],[10.5,-1,24]]
    # Hand-derived native fog, including the half-cell borders and holes.
    reference = dict(center=[7.5,-4,20],size=[6,6,8],rotation=[0,0,90],albedo=.92,g=.18,extinction=1.25,
                     density=dict(profile="custom",resolution=[3,2,2],values=[.25,0,0,0,.75,0,0,0,0,0,0,1.5]))
    assert data["snapshot"]["medium"]==reference
    native = work/"independent.mote"
    native.write_text(json.dumps(dict(data["snapshot"],medium=reference)))
    def render(path,backend,name):
        out = work/name
        command("render",path,"--backend",backend,"--width","96","--height","60","--spp","32",
                "--seed","42","--format","raw","--output",out)
        return (out/"frame.rgba").read_bytes()
    films={}
    for backend in ("cpu","metal"):
        films[backend]=render(plume,backend,"direct-"+backend)
        assert films[backend]==render(native,backend,"native-"+backend)
        assert max(array("f",films[backend])[::4])>.1
    def rgb(b):
        return [v for i,v in enumerate(array("f",b)) if i%4!=3]
    a,b=map(rgb,films.values())
    error=math.sqrt(sum((v-w)**2 for v,w in zip(a,b))/sum(v*v for v in a))
    print(f"OpenVDB exact CPU and Metal native replay, cross-backend relative L2 {error:.6g}")
    assert error<1e-4
    options=dict(grid="thin smoke",view="front",up_axis="z",units="cm",sampling="exact")
    flags=[v for k,value in options.items() for v in ("--"+k.replace("_","-"),value)]
    variant=read("Plume",*flags)
    report=variant["report"]
    assert report["settings"]==dict(defaults,**options) and report["reflected"] and report["value_type"]=="double"
    assert report["center"]==[-.005,0,0] and report["size"]==[.02,.02,.01] and report["rotation"]==[-90,0,0]
    assert variant["snapshot"]["medium"]["density"]["values"]==[.5,.125]
    raw=command("import-vdb",plume,*flags).encode()
    other=work/"other.mote"
    other.write_bytes(raw)
    edited=render(other,"metal","changed")
    assert edited!=films["metal"]
    tile=read("Tiles")
    assert tile["report"]["active_tiles"]==2
    assert tile["snapshot"]["medium"]["density"]["values"]==([1]*8+[0]*8+[.5]*8)*64
    assert read("Mixed")["snapshot"]==data["snapshot"]
    command("import-vdb",work/"Mixed.vdb","--grid","vel",fail=True)
    single=work/"Named.vdb"
    missing=subprocess.run([BUILD/"mote-render","import-vdb",single],capture_output=True,text=True)
    assert missing.returncode==1 and "thin smoke" in missing.stderr
    assert command("import-vdb",single,*flags).encode()==raw
    # Mixed 8-cube tile and a far corner, each axis reduced by a different ratio.
    oblique=read("Oblique")["snapshot"]["medium"]
    assert oblique["rotation"]==[0,90,0] and oblique["size"]==[67,69,71]
    voxels=oblique["density"]["values"]
    ratio=67*69*71/64**3
    assert len(voxels)==64**3 and abs(sum(voxels)*ratio-(512*.75+2))<1e-5
    assert abs(voxels[-1]*ratio-2)<1e-6 and voxels[0]==.75
    result=read("Line")
    line=result["snapshot"]["medium"]["density"]["values"]
    assert result["report"]["reduced"] and len(line)==64 and abs(sum(line)*65/64-6)<1e-6
    assert max(abs(line[i]-w/65) for i,w in [(0,64),(31,64),(32,64),(63,192)])<1e-7
    nimbus=read("Nimbus")
    assert nimbus["report"]["resolution"]==[64,58,64] and nimbus["report"]["reduced"]
    (work/"Broken.vdb").write_bytes(plume.read_bytes()[:12])
    with (work/"Huge.vdb").open("wb") as stream:
        stream.truncate(32*1024*1024+1)
    for name in ("Background","Inactive","Negative","High","Zero","Nan","Shear","Frustum","Level",
                 "Oversize","Empty","Vector","Broken","Huge"):
        command("import-vdb",work/(name+".vdb"),fail=True)
    command("import-vdb",work/"Line.vdb","--sampling","exact",fail=True)
    for key,value in (("grid",""),("grid","x"*129),("grid","missing"),("sampling","nearest"),("units","km")):
        command("import-vdb",plume,"--"+key,value,fail=True)
    bare=work/"bare"
    shutil.copyfile(BUILD/"mote-render",bare)
    bare.chmod(0o755)
    assert "make openvdb" in subprocess.run([bare,"import-vdb",plume],capture_output=True,text=True).stderr
    config=json.loads(subprocess.check_output([sys.executable,ROOT/"tools/mcp_config.py","json","--scene",plume]))
    assert config["mcpServers"]["mote"]["args"][-1]==str(plume)
    extension=work/"Mote Scene"
    with zipfile.ZipFile(ROOT/"mcp/Mote-Scene.mcpb") as bundle:
        bundle.extractall(extension)
    settings=json.loads((extension/"manifest.json").read_bytes())["server"]["mcp_config"]
    launch=[settings["command"]]+[arg.replace("${__dirname}",str(extension))
            .replace("${user_config.checkout}",str(ROOT)).replace("${user_config.scene}",str(plume))
            for arg in settings["args"]]
    for args in ([sys.executable,ROOT/"tools/mote_mcp.py","--scene",single,"--vdb-grid","thin smoke"],launch):
        with subprocess.Popen(args,cwd=work,text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
            try:
                c=Client(proc)
                c.send("initialize",dict(protocolVersion="2025-11-25",capabilities={},
                                         clientInfo=dict(name="vdb",version="1")))
                c.send("notifications/initialized",notify=True)
                fields={t["name"]:t for t in c.send("tools/list")["tools"]}["mote_import_vdb"]["inputSchema"]["properties"]
                assert fields==dict(schema,scene=fields["scene"],dry_run=fields["dry_run"])
                assert c.call("describe",section="import_vdb")["import_vdb"]==schema
                if args!=launch:
                    single.unlink()
                    assert json.loads(c.snapshot("Named"))==read("Plume","--grid","thin smoke")["snapshot"]
                    continue
                assert c.call("info")["origins"]=={"Plume":"vdb_snapshot"}
                plume.unlink()
                dry=c.call("import_vdb",scene="Plume",dry_run=True)
                assert dry["revision"] is None and dry["report"]==r
                for bad in (dict(path="other"),dict(grid=""),dict(grid="missing"),dict(grid=None),
                            dict(grid="x"*129),dict(up_axis="x"),dict(sampling="crop"),dict(view="back")):
                    c.call("import_vdb",scene="Plume",error=True,**bad)
                change=c.call("import_vdb",scene="Plume",**options)
                assert change["revision"]==1 and change["report"]==report
                assert c.snapshot("Plume",1)==raw
                for rev,expected in ((1,edited),(0,films["metal"])):
                    job=c.call("render",scene="Plume",revision=rev,backend="metal",width=96,height=60,
                               spp=32,seed=42,format="raw")["job"]
                    assert c.wait(job)["state"]=="complete"
                    assert c.read(job,"rgba")==expected
            finally:
                proc.stdin.close()
                proc.wait(timeout=10)
    # The extension can freeze a file even when the first density grid is empty.
    clear=work/"HaloClear.vdb"
    clear_source=clear.read_bytes()
    expected=command("import-vdb",clear,"--temperature-grid","temperature","--flame-grid","flame",
                     "--weighting","independent").encode()
    env={**os.environ,**{k:v.replace("${user_config.vdb_temperature}","temperature")
                               .replace("${user_config.vdb_flame}","flame") for k,v in settings["env"].items()}}
    with subprocess.Popen([*launch[:-1],clear],cwd=work,env=env,text=True,
                          stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        try:
            c=Client(proc)
            c.send("initialize",dict(protocolVersion="2025-11-25",capabilities={},clientInfo=dict(name="clear",version="1")))
            c.send("notifications/initialized",notify=True)
            assert c.snapshot("HaloClear")==expected
            clear.unlink()
            c.call("import_vdb",scene="HaloClear",weighting="independent",error=True)
            rev=c.call("import_vdb",scene="HaloClear",weighting="independent",
                       temperature_grid="temperature",flame_grid="flame")["revision"]
            assert rev==1 and c.snapshot("HaloClear",rev)==expected
        finally:
            proc.stdin.close()
            proc.wait(timeout=10)
    clear.write_bytes(clear_source)
    cloud=work/"Nimbus.vdb"
    wire=command("import-vdb",cloud).encode()
    assert len(wire)>48*1024
    with subprocess.Popen([sys.executable,ROOT/"tools/mote_mcp.py","--scene",cloud],cwd=work,text=True,
                          stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        try:
            c=Client(proc)
            c.send("initialize",dict(protocolVersion="2025-11-25",capabilities={},
                                     clientInfo=dict(name="cloud",version="1")))
            c.send("notifications/initialized",notify=True)
            assert c.call("info")["origins"]=={"Nimbus":"vdb_snapshot"}
            cloud.unlink()
            rev=c.call("import_vdb",scene="Nimbus",sampling="fit")["revision"]
            assert c.snapshot("Nimbus",rev)==wire
            new=c.call("edit",scene="Nimbus",revision=rev,
                       changes=[dict(op="add",path="/medium/density/scale",value=.5)])["revision"]
            expected=json.loads(wire)
            expected["medium"]["density"]["scale"]=.5
            assert json.loads(c.snapshot("Nimbus",new))==expected
            path=work/"scaled.mote"
            path.write_text(json.dumps(expected))
            job=c.call("render",scene="Nimbus",revision=new,backend="metal",width=96,height=60,
                       spp=32,seed=42,format="raw")["job"]
            assert c.wait(job)["state"]=="complete"
            assert c.read(job,"rgba")==render(path,"metal","scaled")
        finally:
            proc.stdin.close()
            proc.wait(timeout=10)
    print("OpenVDB cells, tiles, bounds, reduction, invalid inputs, MCPB, paged edit and frozen replay PASS")
