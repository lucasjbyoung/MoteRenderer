"""Exercise the isolated Ogawa reader with no DCC available at import time."""
from array import array
import argparse
import json
import math
import os
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
import time
import zipfile

from alembic_sdk import generate, ROOT
from mcp_client import Client


def exercise(work, command):
    if "--existing" in sys.argv:
        folder = Path(sys.argv[sys.argv.index("--existing")+1])
        for name in ("Flag.abc","Sail.abc"):
            shutil.copyfile(folder/name,work/name)
    else:
        generate(work)
    os.environ["BLENDER"] = "/unavailable"
    flag,sail = work/"Flag.abc",work/"Sail.abc"
    schema = json.loads(command("schema"))["import_abc"]

    def convert(path,*args):
        return json.loads(command("import-abc",path,"--report",*args))

    def film(scene, label, backend="metal"):
        source = scene
        if isinstance(scene,dict):
            source = work/(label+".mote")
            source.write_text(json.dumps(scene))
        out = work/label
        command("render",source,"--backend",backend,"--spp","8","--seed","42","--width","96",
                "--height","60","--format","all","--aovs","geometry","--output",out)
        return tuple((out/("frame."+ext)).read_bytes() for ext in ("rgba","geom"))

    initial = convert(flag)
    report = initial["report"]
    assert report["settings"] == {k:v["default"] for k,v in schema.items() if "default" in v}
    assert report["start"] == report["seconds"] == 1/24 and report["end"] == 3/24
    assert report["reader"]=="Alembic Ogawa" and report["objects"]==["/Flag/FlagMesh"]
    assert report["triangles"]==report["meshes"]==1
    command("validate",flag)
    base = film(flag,"default")
    assert base == film(initial["snapshot"],"explicit")
    for frame in (1,1.5,2,3):
        x = (frame-1)/2
        pose = convert(flag,"--seconds",str(frame/24))["snapshot"]
        mesh = pose["meshes"][0]
        assert mesh["indices"] == [2,0,1]
        assert mesh["normals"]["values"] == [[0,0,1]]*3
        points = [[x,0,0],[1+x,0,0],[x,2+x,0]]
        for expected,actual in zip(points,mesh["vertices"],strict=True):
            assert math.dist(expected,actual)<1e-12
        if frame==1.5:
            # The camera and lights stay fixed. Construct the control triangle
            # from the fixture equations in the same cyclic vertex order so
            # barycentric interpolation rounds identically. Omit normal arrays.
            reference = dict(pose,meshes=[dict(vertices=points,indices=[2,0,1])])
            sampled = film(pose,"subframe")
            assert sampled[0]!=base[0]
            assert sampled == film(reference,"control")
            cpu = film(pose,"cpu","cpu")
            assert cpu == film(reference,"control-cpu","cpu")
            a,b = (array("f",v[0]) for v in (cpu,sampled))
            energy = sum(v*v for i,v in enumerate(a) if i%4!=3)
            l2 = math.sqrt(sum((x-y)**2 for i,(x,y) in enumerate(zip(a,b,strict=True)) if i%4!=3)/energy)
            assert l2 < 1e-5,l2
            print(f"Flag independent pose RGBA + geometry replay PASS, CPU vs Metal RGB L2 {l2:.3g}")

    options = dict(seconds=.0625,units="cm",up_axis="z",normals="flat",view="front")
    edited = convert(flag,*[t for k,v in options.items() for t in ("--"+k.replace("_","-"),str(v))])
    assert edited["report"]["settings"]==options
    mesh = edited["snapshot"]["meshes"][0]
    assert "normals" not in mesh and math.dist(mesh["vertices"][2],[.0025,0,-.0225])<1e-12
    assert edited["snapshot"]["camera"]["forward"]==[0,0,-1]
    for key,value in (("seconds","0"),("seconds","0.13"),("seconds","inf"),("up-axis","x"),
                      ("units","yards"),("normals","smooth"),("view","back")):
        command("import-abc",flag,"--"+key,value,fail=True)
    broken=work/"Broken.abc"
    for data in (b"not an archive",flag.read_bytes()[:16]):
        broken.write_bytes(data)
        command("import-abc",broken,fail=True)
    with broken.open("wb") as f:
        f.truncate(32*1024*1024+1)
    command("import-abc",broken,fail=True)

    timings=[]
    for i in range(6):
        start = time.monotonic()
        doc = convert(sail,"--seconds",".5")
        timings.append(1000*(time.monotonic()-start))
        if i==0:
            first = doc
        assert doc==first
    print(f"Sail {sail.stat().st_size} bytes, first {timings[0]:.2f} ms, median next five "
          f"{statistics.median(timings[1:]):.2f} ms including CLI, helper and JSON")
    assert doc["report"]["triangles"]==3744 and doc["report"]["objects"]==["/Rig/Sail/Silk"]
    sheet=doc["snapshot"]["meshes"][0]
    uv=sheet["uv_sets"][0]
    assert uv["name"]=="st" and len(uv["indices"])==3*3744
    assert math.dist(sheet["vertices"][0],[.5,0,0])<1e-7
    for i,p in enumerate(sheet["indices"]):
        assert math.dist(uv["values"][uv["indices"][i]],[p%53/52,(p//53)/36])<1e-6
    # Under the reflected parent every geometric face must still agree
    # with the authored smooth normal at the first triangle corner.
    for i in range(0,len(sheet["indices"]),3):
        a,b,c=[sheet["vertices"][j] for j in sheet["indices"][i:i+3]]
        n=sheet["normals"]["values"][sheet["normals"]["indices"][i]]
        assert (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])>0 and n[2]>0
    assert film(doc["snapshot"],"middle")[0]!=film(sail,"start")[0]

    config = json.loads(subprocess.check_output([sys.executable,ROOT/"tools/mcp_config.py",
                                                 "json","--scene",flag]))["mcpServers"]["mote"]
    assert config["args"][-2:]==["--scene",str(flag)]
    extension=work/"Mote Scene"
    with zipfile.ZipFile(ROOT/"mcp/Mote-Scene.mcpb") as bundle:
        bundle.extractall(extension)
    settings=json.loads((extension/"manifest.json").read_bytes())["server"]["mcp_config"]
    launch=[settings["command"]]+[arg.replace("${__dirname}",str(extension))
            .replace("${user_config.checkout}",str(ROOT)).replace("${user_config.scene}",str(flag))
            for arg in settings["args"]]
    with subprocess.Popen(launch,cwd=work,text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        try:
            c=Client(proc)
            c.send("initialize",dict(protocolVersion="2025-11-25",capabilities={},
                                      clientInfo=dict(name="alembic",version="1")))
            c.send("notifications/initialized",notify=True)
            tools={t["name"]:t for t in c.send("tools/list")["tools"]}
            assert c.call("info")["origins"]=={"Flag":"abc_snapshot"}
            flag.unlink()
            fields=tools["mote_import_abc"]["inputSchema"]["properties"]
            assert fields==dict(schema,scene=fields["scene"],dry_run=fields["dry_run"])
            assert c.call("describe",section="import_abc")["import_abc"]==schema
            dry=c.call("import_abc",scene="Flag",dry_run=True)
            assert dry["revision"] is None and dry["report"]==report
            for bad in (dict(seconds=0),dict(seconds=.2),dict(seconds=True),dict(view="none"),
                        dict(normals="smooth"),dict(units="km"),dict(up_axis="x"),dict(path="other")):
                c.call("import_abc",scene="Flag",error=True,**bad)
            change=c.call("import_abc",scene="Flag",**options)
            assert change["revision"]==1 and change["report"]==edited["report"]
            assert json.loads(c.snapshot("Flag",1))==edited["snapshot"]
            rev=c.call("import_abc",scene="Flag",seconds=.0625)["revision"]
            assert rev==2
            for revision,expected in [(rev,sampled),(0,base)]:
                job=c.call("render",scene="Flag",revision=revision,backend="metal",width=96,height=60,
                           spp=8,seed=42,format="all",aovs="geometry")["job"]
                assert c.wait(job)["state"]=="complete"
                assert c.read(job,"rgba")==expected[0] and c.read(job,"geom")==expected[1]
        finally:
            proc.stdin.close()
            proc.wait(timeout=10)
    print("Native Alembic CLI and MCP sampling, reflection, UVs and frozen replay PASS")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--fixtures",type=Path,required=True)
    folder=parser.parse_args().fixtures.resolve()
    folder.mkdir(parents=True,exist_ok=True)
    generate(folder)
