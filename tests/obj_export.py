"""Wavefront OBJ and MTL publication, relocated rendering and paged MCP reads."""
import base64
import json
import math
import struct
import zlib
from array import array

from gltf_export import chart, transfer
from usd_export import CLI, ROOT, STUDIO, film, invoke


def check_obj(c,folder):
    for options in [dict(time=1),dict(output="file"),dict(dry_run=False),dict(allow_lossy=1)]:
        c.call("export_scene",scene="chart",format="obj",error=True,**options)
    pose = c.call("export_scene",scene="motion",format="obj",time=12.5)
    assert pose["time"]==12.5 and any("pose" in loss for loss in pose["losses"])
    rev = c.call("edit",scene="chart",changes=[
        dict(op="replace",path="/materials/0/color",value=[.125,1,0])])["revision"]
    edited = c.call("export_scene",scene="chart",format="obj",allow_lossy=True,dry_run=False,revision=rev)
    assert edited["revision"]==rev and edited["files"][1]=="Scene.mtl"
    mtl = c.call("export_file",export=edited["export"],file=1)
    assert b"Kd 0.125 1 0\n" in base64.b64decode(mtl["base64"])
    large = c.call("export_scene",scene="many",format="obj",allow_lossy=True,dry_run=False)
    data = bytearray()
    while True:
        page = c.call("export_file",export=large["export"],file=0,offset=len(data))
        assert page["name"]=="Scene.obj" and page["offset"]==len(data)
        data.extend(base64.b64decode(page["base64"],validate=True))
        if page["next"] is None:
            break
        assert len(data)==page["next"]
    assert len(data)>48*1024 and data.count(b"\no ")==480 and data.count(b"\nf ")==2240
    local = folder/"many-obj"
    invoke("export-scene",folder/"many.mote","--format","obj","--allow-lossy","--output",local,program=CLI)
    assert data==(local/"Scene.obj").read_bytes()


def exercise(folder,command):
    folder.mkdir()
    source = folder/"chart.mote"
    shot = chart()
    source.write_text(json.dumps(shot))
    def export(path,*flags,**options):
        return json.loads(command("export-scene",path,"--format","obj",*flags,**options) or "{}")
    target = folder/"Copy"
    plan = export(source)
    assert plan["dry_run"] and not plan["ready"] and not plan["blocked"]
    assert (plan["triangles"],plan["instances"],plan["materials"],plan["maps"])==(14,3,2,1)
    assert all(any(word in s for s in plan["losses"]) for word in ("Cameras","Metal","roughness","trilinear"))
    export(source,"--output",target,fail=True)
    save = ("--allow-lossy","--output",target)
    assert not target.exists()
    assert export(source,*save)==dict(plan,ready=True,dry_run=False,allow_lossy=True)
    export(source,*save,fail=True)
    moved = target.rename(folder/"Moved together")
    target.symlink_to(folder/"missing")
    export(source,*save,fail=True)
    assert target.is_symlink()
    target.unlink()
    files = {k:(moved/k).read_bytes() for k in plan["files"]}
    assert list(files)==["Scene.obj","Scene.mtl","Map_0.png"]
    assert set(files)=={p.name for p in moved.iterdir()}
    obj = files["Scene.obj"].decode()
    assert "mtllib Scene.mtl\n" in obj and "f 1/1/1 2/2/1 3/3/1\nf 1/1/2 3/5/1 4/4/1\n" in obj
    assert "v 1.625 0.125 0.75\n" in obj and "f 10 14 11\n" in obj
    assert b"Kd 0.25 0.5 1\nmap_Kd -clamp on Map_0.png\n" in files["Scene.mtl"]
    png = files["Map_0.png"]
    assert png[37:41]==b"IDAT"
    assert zlib.decompress(png[41:41+int.from_bytes(png[33:37],"big")])==bytes([0,0,0,255,255,255,255,0,255,0,0,0,255,0])
    copy = json.loads(command("import-obj",moved/"Scene.obj"))
    assert copy["textures"]==[dict(shot["textures"][0],filter="trilinear")]
    assert copy["materials"][0]==dict(kind="diffuse",color=[.25,.5,1],maps=dict(color=0))
    export(source,*save)
    assert files=={k:(target/k).read_bytes() for k in files}
    target.rename(folder/"Replay")
    transfer(folder,source,{"obj":files},check_obj)

    # Separate placements with UV-only and normal-only corner records.
    simple = chart()
    simple["materials"][0]["maps"] = dict(color=0,uv_set="paper")
    del simple["meshes"][0]["normals"]
    simple["meshes"][1]["normals"] = dict(values=[[0,1,0]],indices=[0]*18)
    simple["instances"].append(dict(mesh=0,material=2))
    simple["materials"].append(dict(kind="diffuse",color=[1,1,1],maps=dict(color=0,uv_set="paper")))
    source.write_text(json.dumps(simple))
    assert export(source,*save)["maps"]==1
    separate = target.rename(folder/"Separate")
    text = (separate/"Scene.obj").read_text()
    assert "f 1/1 2/2 3/3" in text and "f 5//1 6//1 9//1" in text
    assert "f 10//2 14//2 11//2" in text and "f 15/6 16/7 17/8" in text
    assert (separate/"Scene.mtl").read_text().count("Map_0.png")==2
    # Non-uniform shear and reflection. The transformed normal must be
    # orthogonal to (-2,1,0) and (0,0,1) and still point upwards.
    shot["instances"][0]["transform"] = [[-2,1,0],[0,3,0],[0,0,1],[0,0,0]]
    source.write_text(json.dumps(shot))
    export(source,*save)
    text = (target.rename(folder/"Mirror")/"Scene.obj").read_text()
    assert "f 1/1/1 3/3/1 2/2/1\n" in text
    nx,ny,nz = map(float,next(s for s in text.splitlines() if s.startswith("vn ")).split()[1:])
    assert ny>0 and nz==0 and ny==2*nx and math.isclose(math.hypot(nx,ny),1,rel_tol=2**-23)
    shot["instances"][0]["transform"][-1]=[1e10,1e10,1e10]
    source.write_text(json.dumps(shot))
    # World-space collapse fails snapshot validation before the format check.
    export(source,*save,fail=True)
    reeds = ROOT/"fixtures/reeds.mote"
    assert export(reeds,"--allow-lossy")["blocked"]
    export(reeds,*save,fail=True)
    assert not target.exists() and not list(folder.glob(".mote-export-*"))
    for name in ("identity","mapped","placed"):
        original = json.loads(STUDIO.read_bytes())
        if name!="placed":
            del original["instances"][1]["transform"]
        if name=="mapped":
            original["textures"]=[dict(shot["textures"][0],filter="trilinear")]
            original["materials"][0]=dict(kind="diffuse",color=[.25,.5,1],maps=dict(uv_set="paper",color=0))
            original["meshes"][0]=simple["meshes"][0]
        source.write_text(json.dumps(original))
        export(source,*save)
        path = target.rename(folder/name)/"Scene.obj"
        back = folder/"back.mote"
        def restore(normals):
            copy = json.loads(command("import-obj",path,"--normals",normals))
            del copy["lights"]
            for key in ("camera","light","width","height"):
                copy[key]=original[key]
            back.write_text(json.dumps(copy))
        restore("authored")
        a,g = film(folder,name+"-original",source)
        b,h = film(folder,name+"-restored",back)
        assert (b,h)==film(folder,name+"-repeat",back)
        if name!="placed":
            assert (a,g)==(b,h)
        else:
            # Compare against independently baked Studio positions with
            # implicit face normals on both sides. No image tolerance.
            def f32(v):
                return struct.unpack("f",struct.pack("f",v))[0]
            x,y,z,p = original["instances"][1].pop("transform")
            mesh = original["meshes"][1]
            mesh["vertices"] = [[f32(f32(x[i])*u+f32(y[i])*v+f32(z[i])*w+f32(p[i]))
                                 for i in range(3)] for u,v,w in mesh["vertices"]]
            source.write_text(json.dumps(original))
            restore("flat")
            assert film(folder,"baked",source)==film(folder,"flat",back)
        # Flattening rounds world positions once. Compare discrete IDs
        # exactly and report raw colour and depth drift separately.
        assert len(g)==len(h) and all(g[i+16:i+32]==h[i+16:i+32] for i in range(0,len(g),32))
        z = max(abs(x[0]-y[0]) for x,y in zip(struct.iter_unpack("8f",g),struct.iter_unpack("8f",h)))
        x,y = [[v for i,v in enumerate(array("f",rgba)) if i%4!=3] for rgba in (a,b)]
        error = math.sqrt(sum((u-v)**2 for u,v in zip(x,y))/sum(u*u for u in x))
        print(f"OBJ {name} linear RGB relative L2 {error:.9g}, max depth drift {z:.9g}, exact IDs and replay")
    print("OBJ, MTL, corner indices, mirrored winding, RGB map, strict export and MCP revisions PASS")
