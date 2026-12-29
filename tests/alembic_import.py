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
        for name in ("Flag.abc","Sail.abc","Fin.abc","Changing.abc","Hidden.abc"):
            shutil.copyfile(folder/name,work/name)
    else:
        generate(work)
    os.environ["BLENDER"] = "/unavailable"
    flag,sail = work/"Flag.abc",work/"Sail.abc"
    schema = json.loads(command("schema"))["import_abc"]

    def convert(path,*args):
        return json.loads(command("import-abc",path,"--report",*args))

    def film(scene, label, backend="metal", spp=8, seed=42):
        source = scene
        if isinstance(scene,dict):
            source = work/(label+".mote")
            source.write_text(json.dumps(scene))
        out = work/label
        command("render",source,"--backend",backend,"--spp",str(spp),"--seed",str(seed),"--width","96",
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
    assert edited["report"]["settings"]==dict(options, mode="pose", fps="24")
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

    # The signed transform and mesh must remain separate. Evaluate the
    # independent source equations at both ends and between sample times.
    def evaluate(doc,name,time):
        path=work/(name+".mote")
        path.write_text(json.dumps(doc))
        return json.loads(command("evaluate",path,"--time",str(time)))

    animated=convert(flag,"--mode","animation","--seconds",".0625")
    shot=animated["snapshot"]
    clip=shot["animation"]
    assert clip["frame"]==1.5 and clip["start"]==1 and clip["end"]==3 and clip["fps"]==[24,1]
    assert animated["report"]["bounds"]==[[0,0,0],[2,3,0]]
    assert len(clip["tracks"])==2 and "animation" not in initial["snapshot"]
    for frame in (1,1.5,2,3):
        pose=evaluate(shot,"flag-motion",frame)
        x=(frame-1)/2
        assert pose["meshes"][0]["vertices"]==[[0,0,0],[1,0,0],[0,2+x,0]]
        assert pose["instances"][0]["transform"][3]==[x,0,0]
    # Same fixed rig, manually posed geometry, identical linear output.
    control=dict(shot)
    del control["animation"]
    control["instances"]=[dict(shot["instances"][0],transform=[[1,0,0],[0,1,0],[0,0,1],[.25,0,0]])]
    control["meshes"]=[dict(shot["meshes"][0],vertices=[[0,0,0],[1,0,0],[0,2.25,0]])]
    moving=film(shot,"moving")
    assert moving==film(control,"motion-control")
    assert film(shot,"cpu-moving","cpu")==film(control,"cpu-motion-control","cpu")
    blurred=dict(shot,animation=dict(clip,shutter=dict(open=-.5,close=.5,slices=4,pattern="midpoint")))
    blur=film(blurred,"blur")
    assert blur[0]!=moving[0] and blur==film(blurred,"blur-replay")
    # Midpoints of four equal strata. Construct the static scenes directly
    # from the writer equations and average linear values in float32 order.
    total=array("f",[0])*(96*60*4)
    for i in range(4):
        x=(i+.5)/8
        s=i
        for k,shift in [(0x7feb352d,16),(0x846ca68b,15)]:
            s=((s^(s>>shift))*k)&0xffffffff
        seed=42^s^(s>>16)
        instant=dict(control,instances=[dict(mesh=0,material=0,transform=[[1,0,0],[0,1,0],[0,0,1],[x,0,0]])],
                     meshes=[dict(control["meshes"][0],vertices=[[0,0,0],[1,0,0],[0,2+x,0]])])
        pixels=array("f",film(instant,"slice"+str(i),spp=2,seed=seed)[0])
        for k,v in enumerate(pixels):
            total[k]+=v*.25
    assert total.tobytes()==blur[0],"Imported shutter differs from independent static exposures"
    for flags in (("--mode","loop"),("--fps","25"),("--mode","animation","--fps","0"),
                  ("--mode","animation","--seconds","-1")):
        command("import-abc",flag,*flags,fail=True)
    # Z-up conjugates both axes of the transform. Test a non-uniform,
    # mirrored rotation at an authored key where the static path is exact.
    fin_z=convert(work/"Fin.abc","--mode","animation","--units","cm","--up-axis","z")["snapshot"]
    last=evaluate(fin_z,"fin-z",13)
    baked=convert(work/"Fin.abc","--seconds",".25","--units","cm","--up-axis","z")["snapshot"]
    x,y,z,p=last["instances"][0]["transform"]
    for v,q in zip(last["meshes"][0]["vertices"],baked["meshes"][0]["vertices"],strict=True):
        assert math.dist(q,[p[j]+sum(v[i]*axis[j] for i,axis in enumerate([x,y,z])) for j in range(3)])<1e-12
    for name in ["Changing.abc","Hidden.abc"]:
        command("import-abc",work/name,"--mode","animation",fail=True)
    for rate,n,d in [("24",24,1),("25",25,1),("30000/1001",30000,1001)]:
        fin=convert(work/"Fin.abc","--mode","animation","--units","cm","--seconds","0","--fps",rate)
        motion=fin["report"]["motion"]
        assert motion["peak_local_speed_m_s"]==1 and motion["sample_times"]==3 and motion["fps"]==[n,d]
        assert motion["frame"]==1+.25*n/d and motion["last_sample_frame"]==1+.5*n/d
        doc=fin["snapshot"]
        assert doc["animation"]["end"]==math.ceil(1+.5*n/d)
        for u in (0,.25,.5,1):
            pose=evaluate(doc,"fin",1+u*.5*n/d)
            a=u*math.pi/2
            x,y,z,p=pose["instances"][0]["transform"]
            assert math.dist(x,[(1+u)*math.cos(a),(1+u)*math.sin(a),0])<1e-12
            assert math.dist(y,[-math.sin(a),math.cos(a),0])<1e-12
            assert math.dist(z,[0,0,-1])<1e-12 and math.dist(p,[u,0,0])<1e-12
            assert math.dist(pose["meshes"][0]["vertices"][2],[0,1+u*.5,0])<1e-12
        assert evaluate(doc,"fin",math.ceil(1+.5*n/d))==pose
    print("Alembic endpoints, mixed clocks, signed rotation, velocity, visibility, topology and four independent shutter poses PASS")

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

    start=time.monotonic()
    gust=convert(sail,"--mode","animation","--seconds",".5")
    stamp=1000*(time.monotonic()-start)
    tracks=gust["snapshot"]["animation"]["tracks"]
    assert [k["path"] for k in tracks]==["/meshes/0/vertices","/meshes/0/normals/values","/instances/0/transform"]
    assert all(len(k["keys"])==25 for k in tracks)
    assert gust["snapshot"]["animation"]["frame"]==13
    print(f"Sail 25 samples, 3 tracks, CLI + helper + Python decode {stamp:.2f} ms")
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
            native=command("import-abc",flag,"--mode","animation","--seconds",".0625").encode()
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
            select=dict(scene="Flag",mode="animation",seconds=.0625)
            for bad in [dict(fps="23"),dict(fps=24),dict(mode="still")]:
                c.call("import_abc",error=True,**(select|bad))
            dry=c.call("import_abc",dry_run=True,fps="25",**select)
            assert dry["revision"] is None and dry["report"]["motion"]["fps"]==[25,1]
            change=c.call("import_abc",**select)
            assert change["revision"]==3 and change["report"]==animated["report"]
            data=c.snapshot("Flag",3)
            assert data==native
            assert json.loads(data)==shot
            for revision,expected in [(3,moving),(rev,sampled),(0,base)]:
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
