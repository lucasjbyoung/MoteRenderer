"""Binary PLY/STL controls, independent record checks and restored Metal film."""
import base64
import json
import math
import runpy
import struct
import subprocess

from gltf_export import chart, transfer
from usd_export import CLI, ROOT, STUDIO, film


def read_ply(data):
    head,body = data.split(b"end_header\n",1)
    assert head.startswith(b"ply\nformat binary_little_endian 1.0\n")
    count = int(head.split(b"element vertex ")[1].splitlines()[0])
    size = head.count(b"property float ")
    row = 4*size
    points = list(struct.iter_unpack("<"+"f"*size,body[:count*row]))
    faces = list(struct.iter_unpack("<B3i",body[count*row:]))
    assert all(n==3 and min(ids)>=0 and max(ids)<count for n,*ids in faces)
    assert len(faces)==int(head.split(b"element face ")[1].splitlines()[0])
    return points,[item[1:] for item in faces]


def read_stl(data):
    count, = struct.unpack_from("<I",data,80)
    assert not data.startswith(b"solid") and len(data)==84+count*50
    faces = []
    for values in struct.iter_unpack("<12fH",data[84:]):
        n,a,b,c = [values[i:i+3] for i in range(0,12,3)]
        u,v = [tuple(x-y for x,y in zip(p,a)) for p in (b,c)]
        cross = [u[i-2]*v[i-1]-u[i-1]*v[i-2] for i in range(3)]
        length = math.hypot(*cross)
        assert length>0 and values[-1]==0
        assert math.dist(n,[v/length for v in cross]) <= 2**-24
        faces.append((a,b,c))
    return faces


def check_agent(c,folder):
    schema = c.call("describe",section="export_scene")["export_scene"]
    assert schema["units"]["enum"]==["m","cm","mm","in","ft"] and schema["up_axis"]["enum"]==["y","z"]
    for opts in [dict(format="stl",units="bad"),dict(format="ply",up_axis="x"),
                 dict(format="obj",units="ft"),dict(format="ply",dry_run=False)]:
        c.call("export_scene",scene="chart",error=True,**opts)
    revision = c.call("edit",scene="many",changes=[
        dict(op="replace",path="/meshes/0/vertices/0/0",value=-6)])["revision"]
    for kind,unit,axis in [("ply","m","y"),("stl","mm","z")]:
        pose = c.call("export_scene",scene="motion",format=kind,time=12.5)
        assert (pose["time"],pose["units"],pose["up_axis"])==(12.5,unit,axis)
        args = dict(scene="many",revision=revision,format=kind,units="cm",up_axis="z")
        report = c.call("export_scene",**args,allow_lossy=True,dry_run=False)
        assert report["revision"]==revision and report["units"]=="cm" and report["up_axis"]=="z"
        assert report["size_xyz"][0]==1000 and report["bytes"]==report["file_bytes"]>48*1024
        data = bytearray()
        while True:
            chunk = c.call("export_file",export=report["export"],file=0,offset=len(data))
            assert chunk["name"]=="Scene."+kind and chunk["offset"]==len(data)
            data.extend(base64.b64decode(chunk["base64"],validate=True))
            if chunk["next"] is None:
                break
            assert chunk["next"]==len(data)
        assert len(data)==report["bytes"]
        if kind=="ply":
            points,faces = read_ply(data)
            assert points[0][:3]==(-600,-400,0)
        else:
            faces = read_stl(data)
            assert faces[0][0]==(-600,-400,0)
        assert len(faces)==2240


def exercise(work,command):
    work.mkdir()
    shot = chart()
    source = work/"chart.mote"
    source.write_text(json.dumps(shot))
    def run(path,kind,*args,**opts):
        return json.loads(command("export-scene",path,"--format",kind,*args,**opts) or "{}")
    dest = work/"new"
    save = ("--allow-lossy","--output",dest)
    for fmt,key,value in [("obj","units","m"),("glb","up-axis","z"),("stl","units","yd"),("ply","up-axis","x")]:
        run(source,fmt,"--"+key,value,*save,fail=True)
    expected = {}
    for fmt in ("ply","stl"):
        ply = fmt=="ply"
        name = "Scene."+fmt
        blocked = ROOT/"fixtures/reeds.mote"
        assert run(blocked,fmt,"--allow-lossy")["blocked"]
        run(blocked,fmt,*save,fail=True)
        plan = run(source,fmt)
        assert not plan["ready"] and plan["dry_run"] and not plan["blocked"] and plan["losses"]
        assert plan["triangles"]==14 and plan["files"]==[name] and plan["instances"]==3
        assert plan["vertex_normals"]==plan["vertex_uvs"]==ply
        assert (plan["units"],plan["up_axis"])==(("m","y") if ply else ("mm","z"))
        run(source,fmt,"--output",dest,fail=True)
        assert not dest.exists()
        done = run(source,fmt,*save)
        assert done==dict(plan,dry_run=False,ready=True,allow_lossy=True)
        run(source,fmt,*save,fail=True)
        path = dest.rename(work/("moved "+fmt))/name
        dest.symlink_to(work/"missing")
        run(source,fmt,*save,fail=True)
        assert dest.is_symlink()
        dest.unlink()
        data = path.read_bytes()
        assert len(data)==done["file_bytes"]
        expected[fmt] = {name:data}
        if ply:
            points,faces = read_ply(data)
            assert points[0]==(-4,0,4,0,1,0,0,0)
            assert points[faces[1][1]][6:]==(.5,.25)
            assert faces[1][1]!=faces[0][2]
            assert [points[k][:3] for k in faces[8]]==[(1.625,.125,.75),(1.125,1.125,.25),(.625,.125,.75)]
        else:
            faces = read_stl(data)
            assert faces[8]==((1625,-750,125),(1125,-250,1125),(625,-750,125))
        assert len(faces)==14
        for unit,m in (("cm",.01),("mm",.001),("m",1),("in",.0254),("ft",.3048)):
            axis = "z" if ply else "y"
            flags = ("--units",unit,"--up-axis",axis)
            plan = run(source,fmt,*flags,*save)
            assert (plan["units"],plan["up_axis"])==(unit,axis)
            restored = json.loads(command("import-"+fmt,dest.rename(work/(fmt+unit))/name,*flags,"--report"))
            assert math.isclose(restored["report"]["dimensions_m"]["width"],8,rel_tol=2**-23)
            assert math.isclose(plan["size_xyz"][1 if ply else 2]*m,7,rel_tol=2**-23)
        proc = subprocess.run([CLI,"export-scene",source,"--format",fmt,*save],capture_output=True,check=True)
        assert b"Export time " in proc.stderr and (dest.rename(work/("repeat-"+fmt))/name).read_bytes()==data
    transfer(work,source,expected,check_agent)
    assert not list(work.glob(".mote-export-*"))
    # One contiguous, neutral mesh avoids identity changes from merging objects.
    doc = json.loads(STUDIO.read_bytes())
    doc.update(instances=doc["instances"][:1],materials=doc["materials"][:1],meshes=doc["meshes"][:1])
    source.write_text(json.dumps(doc))
    control = film(work,"single",source)
    for fmt in ("ply","stl"):
        assert run(source,fmt,*save)["vertices"]==4
        copy = json.loads(command("import-"+fmt,dest.rename(work/("one-"+fmt))/("Scene."+fmt)))
        del copy["lights"]
        for k in ("camera","light","materials","width","height"):
            copy[k] = doc[k]
        restored = work/(fmt+".mote")
        restored.write_text(json.dumps(copy))
        assert control==film(work,"restored-"+fmt,restored)
    runpy.run_path(str(ROOT/"fixtures/spiral.py"))["generate"](work)
    spiral = work/"Spiral.mote"
    rig = json.loads(command("import-ply",work/"Spiral.ply"))
    rig.update(width=96,height=60)
    spiral.write_text(json.dumps(rig))
    control = film(work,"spiral-control",spiral)
    for fmt in ("ply","stl"):
        plan = run(spiral,fmt,*save)
        assert (plan["vertices"],plan["triangles"])==(7682,15360)
        result = json.loads(command("import-"+fmt,dest.rename(work/("spiral-"+fmt))/("Scene."+fmt),"--report"))
        assert math.isclose(result["report"]["dimensions_m"]["height"],.12,rel_tol=2**-23)
        # Fitting the camera afresh can shift a boundary pixel as the original
        # double coordinates are rounded to the renderer’s binary32 mesh.
        restored = work/("spiral-copy-"+fmt+".mote")
        copy = result["snapshot"]
        for k in ("width","height","camera","lights"):
            copy[k] = rig[k]
        restored.write_text(json.dumps(copy))
        assert control==film(work,"spiral-check-"+fmt,restored)
    print("Binary mesh export, independent facets and seams, scale, exact Metal, Spiral and MCP pages PASS")
