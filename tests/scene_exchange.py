"""Use original data through separately installed Blender. Never touch a user session."""
import base64
import json
import math
import struct
import zlib
import os
from pathlib import Path
import subprocess
import sys
import time

from mcp_client import Client

ROOT = Path(__file__).resolve().parents[1]


def exercise(work, command):
    host = os.environ.get("BLENDER","/Applications/Blender.app/Contents/MacOS/Blender")
    env = dict(os.environ, MOTE_BLENDER_OUT=str(work), TMPDIR=str(work),
               BLENDER_USER_RESOURCES=str(work/"env"), PYTHONDONTWRITEBYTECODE="1")
    for mode in ("exchange","groom-exchange"):
        subprocess.run([host,"--background","--factory-startup","--offline-mode","--disable-autoexec",
                        "--python-exit-code","1","--python",ROOT/"tests/blender.py"], cwd=work,env=dict(env,MOTE_TEST=mode),
                       check=True,timeout=60,stdout=subprocess.DEVNULL)
    reeds = work/"Reeds.blend"
    ref = ROOT/"fixtures/reeds.mote"
    source = json.loads(ref.read_bytes())["meshes"][1]["strands"]
    result = json.loads(command("import-scene",reeds,"--lighting","source","--report"))
    report, snapshot = result["report"], result["snapshot"]
    assert (report["strands"],report["segments"],report["triangles"])==(3,6,2)
    assert abs(report["bounds"][1][1]-3.085)<1e-5
    group = snapshot["meshes"][1]["strands"]
    assert group==dict(source,points=[[x,-z,y] for x,y,z in source["points"]])
    isolated = json.loads(command("import-scene",work/"Single.blend","--report"))
    assert isolated["report"]["triangles"]==0 and isolated["snapshot"]["meshes"]==[dict(strands=group)]
    native = work/"reeds.mote"
    native.write_text(json.dumps(snapshot))
    def draw(name, path, backend):
        out = work/name
        command("render",path,"--width","160","--height","120","--backend",backend,"--spp","8",
                "--aovs","geometry","--format","raw","--output",out)
        return [(out/("frame."+fmt)).read_bytes() for fmt in ("rgba","geom")]
    for backend in ("cpu","metal"):
        actual = draw("converted-"+backend,native,backend)
        expected = draw("reference-"+backend,ref,backend)
        rgb = [[v for r,g,b,a in struct.iter_unpack("<4f",raw) for v in (r,g,b)]
               for raw in (actual[0],expected[0])]
        error = math.dist(*rgb)/math.sqrt(sum(x*x for x in rgb[1]))
        assert error < .001,error
        assert all(a[4:]==b[4:] for a,b in zip(*(struct.iter_unpack("<4f4I",geom)
                   for geom in (actual[1],expected[1])),strict=True))
        print("Reeds exchange",backend,"linear RGB relative L2",error,"exact IDs")
    schema = json.loads(command("schema"))["import_scene"]
    originals = {}
    for ext in ("blend","fbx","abc","usd","usda","usdc","usdz","obj","ply","stl"):
        source = work/("studio."+ext)
        start = time.perf_counter()
        result = json.loads(command("import-scene",source,"--report"))
        elapsed = (time.perf_counter()-start)*1000
        report = result["report"]
        if ext == "fbx":
            assert report["reader"].startswith("ufbx ") and "blender" not in report
            assert report["objects"] == sorted(report["objects"])
            assert result == json.loads(command("import-scene",source,"--report"))
        assert report["triangles"] == 8 and not report["discarded"], report
        assert report["settings"] == {k:v["default"] for k,v in schema.items()}
        for actual,expected in zip(report["bounds"],[[-4,0,-3],[4,2.41,4]]):
            assert all(abs(a-b) < 1e-5 for a,b in zip(actual,expected))
        doc = result["snapshot"]
        assert report["selected"] == (0 if ext in ("ply","obj","stl") else 1)
        scene = work/(ext+".mote")
        scene.write_text(json.dumps(doc))
        output = work/ext
        log = command("render",scene,"--output",output,"--width","96","--height","72",
                      "--spp","8","--aovs","geometry","--format","all")
        assert "Mote Metal samples=" in log and "Mote Metal geometry pixels=" in log
        assert any((output/"frame.geom").read_bytes())
        originals[ext] = (output/"frame.rgba").read_bytes()
        assert len(set(originals[ext][0::16])) > 2
        print("Exchange %s %.2f ms, %s PASS" % (ext,elapsed,log.splitlines()[-1].split("output=")[0]))
    assert originals["usdc"] == originals["usdz"] == originals["usd"]
    # Independent Blender writers export these two geometry files in metres
    # with Z up. Compare the native readers at the same physical scale.
    native_frames=[]
    for ext in ("ply","stl"):
        doc=json.loads(command("import-"+ext,work/("studio."+ext),"--units","m","--up-axis","z",
                               "--normals","flat","--report"))
        assert doc["report"]["triangles"]==8
        size=doc["report"]["dimensions_m"]
        assert size["width"]==8 and size["depth"]==7 and abs(size["height"]-2.41)<1e-6
        scene=work/("native-"+ext+".mote")
        scene.write_text(json.dumps(doc["snapshot"]))
        native_frames.append(draw("native-"+ext,scene,"metal")[0])
    assert native_frames[0]==native_frames[1]
    print("Independent Blender PLY and STL writers, native dimensions and Metal RGBA PASS")
    textile = work/"textile.blend"
    linked = json.loads(command("import-scene",textile,"--report"))
    assert linked["report"]["full_resolution_maps"]==1
    tex = linked["snapshot"]["textures"][0]
    assert (tex["width"],tex["height"],tex["space"],tex["filter"],tex["wrap"])==(513,7,"srgb","nearest","clamp")
    payload = tex["tiles"][0]["pixels"]
    assert payload["encoding"]=="rgb8" and payload["count"]==513*7
    bytes_ = zlib.decompress(base64.b64decode(payload["zlib"]))
    assert bytes_==bytes(c for y in reversed(range(7)) for x in range(513) for c in (x%256,10*y,128))
    (work/"stripes.png").unlink()
    packed = work/"packed.blend"
    assert json.loads(command("import-scene",packed))==linked["snapshot"]
    missing = json.loads(command("import-scene",textile,"--report"))
    assert any("stripes" in msg and "unavailable" in msg for msg in missing["report"]["warnings"])
    assert not missing["report"]["full_resolution_maps"]
    layered = "openpbr" in schema["shading"]["enum"]
    if layered:
        layer = json.loads(command("import-scene",packed,"--shading","openpbr"))
        floor = next(m for m in layer["materials"] if m.get("nodes"))
        assert floor["kind"]=="open_pbr_surface" and abs(floor["inputs"]["specular_ior"]-1.42)<1e-5
        assert abs(floor["inputs"]["base_metalness"]-.3)<1e-5
        assert floor["nodes"]["albedo"]["inputs"]["texture"]==0
        assert floor["nodes"]["finish"]["inputs"]["texture"]==1
        assert layer["textures"][1]["space"]=="raw"
        parsed = work/"surface.mote"
        parsed.write_text(json.dumps(layer))
        for backend in ("cpu","metal"):
            command("render",parsed,"--backend",backend,"--width","96","--height","72","--spp","8",
                    "--format","raw","--output",work/("surface-"+backend))
    else:
        command("import-scene",packed,"--shading","openpbr",fail=True)
    print("Native 513 x 7 sRGB texels, missing link diagnostic and packed replay PASS")
    sunroom = work/"sunroom.blend"
    frozen = work/"sunroom.moteimport"
    frozen.write_text(command("import-scene",sunroom,"--report"))
    result = json.loads(frozen.read_text())
    report = result["report"]
    assert (report["glass_parts"],report["shadow_bypasses"],report["emission_maps"]) == (1,1,1)
    assert report["normal_parts"]>=1 and report["settings"]["normals"]=="source"
    assert "environment" not in result["snapshot"] and len(result["snapshot"]["lights"]) == 1
    daylight = json.loads(command("import-scene",frozen,"--lighting","source"))
    flat = json.loads(command("import-scene",frozen,"--lighting","source","--normals","flat"))
    assert all("normals" not in mesh for mesh in flat["meshes"])
    command("import-scene",frozen,"--normals","unavailable",fail=True)
    floor = daylight["meshes"][report["objects"].index("Floor")]
    def unpack(field,code):
        data = zlib.decompress(base64.b64decode(field["zlib"]))
        parts = list(struct.iter_unpack("<"+code,data))
        if field.get("delta"):
            value=0
            for i,(step,) in enumerate(parts):
                value=(value+step) & 0xffffffff
                parts[i]=value
        return parts
    ns = floor["normals"]
    normals = unpack(ns["values"],"3f")
    # The same vertex has two normals. Inverse transpose of scale (-2,1,1)
    # produces directions proportional to (-.3,.8,0) and (+.3,.8,0).
    for i,index in enumerate(unpack(ns["indices"],"I")):
        x,y,z = normals[index]
        assert abs(x/y-(-.375 if i<3 else .375))<.001 and y>0 and abs(z)<.001, (i,x,y,z)
    vertices = unpack(floor["vertices"],"3f")
    for index in (0,3):
        a,b,c = [vertices[j] for j in unpack(floor["indices"],"I")[index:index+3]]
        assert (b[2]-a[2])*(c[0]-a[0])-(b[0]-a[0])*(c[2]-a[2])>0
    lamps = {v.get("kind","rectangle"):v for v in daylight["lights"]}
    assert len(lamps)==3 and lamps["sun"]["direction"]==[0,1,0]
    assert lamps["sun"]["irradiance"]==[2]*3 and abs(lamps["sun"]["angle"]-.1)<1e-6
    assert lamps["point"]["center"]==[0,3,1] and abs(lamps["point"]["radius"]-.2)<1e-6
    assert max(abs(c-1) for c in lamps["point"]["intensity"])<1e-6
    assert daylight["environment"]["intensity"]==.5
    glass = next(i for i in daylight["instances"] if "visibility" in i)
    mat = daylight["materials"][glass["material"]]
    assert mat["kind"]=="dielectric" and abs(mat["ior"]-1.52)<1e-6 and mat["alpha"]==.0625
    assert glass["visibility"]=={"shadow":False}
    glow = next(m for m in daylight["materials"] if "emission" in m)
    assert glow["emission"]==[3]*3
    tile = daylight["textures"][glow["maps"]["emission"]]
    pixels = zlib.decompress(base64.b64decode(tile["tiles"][0]["pixels"]["zlib"]))
    assert tile["tiles"][0]["pixels"]["encoding"]=="rgb16f"
    rgb = struct.unpack_from("<3e",pixels,len(pixels)//2+tile['width']//2*6)
    # Use the centre of the chart, away from both rasterized tile edges.
    # Allow 0.005% relative RGB for the external image and colour round trip.
    assert max(abs(a/b-1) for a,b in zip(rgb,(.5,1,4)))<5e-5,rgb
    solid = json.loads(command("import-scene",frozen,"--shading","solid","--lighting","source"))
    assert "textures" not in solid and not any("emission" in m for m in solid["materials"])
    clay = json.loads(command("import-scene",frozen,"--shading","clay","--lighting","source"))
    assert "textures" not in clay and all("visibility" not in i for i in clay["instances"])
    scene = work/"daylight.mote"
    scene.write_text(json.dumps(daylight))
    log = command("render",scene,"--output",work/"daylight","--spp","8","--width","96","--height","72",
                  "--format","raw","--aovs","geometry")
    assert "Mote Metal samples=" in log
    linear = (work/"daylight/frame.rgba").read_bytes()
    assert max(pixel[2] for pixel in struct.iter_unpack("<4f",linear))>=12
    scene.write_text(json.dumps(flat))
    command("render",scene,"--output",work/"flat","--spp","8","--width","96","--height","72",
            "--format","raw","--aovs","geometry")
    assert (work/"flat/frame.rgba").read_bytes()!=linear
    assert (work/"flat/frame.geom").read_bytes()==(work/"daylight/frame.geom").read_bytes()
    print("Mirrored split corner normals, nonuniform scale, flat override and geometric passes PASS")
    print("Packed HDR chart, glass, shadow override, source sun, point and World PASS")
    blend = work/"studio.blend"
    args = ["--camera","2","--shading","clay","--lighting","source"]
    edit = json.loads(command("import-scene",blend,*args))
    assert abs(edit["camera"]["near_clip"]-.25)<1e-6
    assert abs(edit["camera"]["far_clip"]-234.5)<1e-6
    assert edit["materials"][0]["color"] == [.55]*3 and len(edit["lights"]) == 1
    scene = work/"edited.mote"
    scene.write_text(json.dumps(edit))
    command("import-scene",blend,"--camera","5000",fail=True)
    command("import-scene",scene,fail=True)
    with subprocess.Popen([sys.executable,ROOT/"tools/mote_mcp.py","--blender-scene",blend,"--blender-scene",sunroom,
                           "--blender-scene",packed,"--blender-scene",reeds,"--max-scene-mib","32"],
                          cwd=work,text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as p:
        try:
            c = Client(p)
            c.send("initialize",dict(protocolVersion="2025-11-25",capabilities={},
                                     clientInfo=dict(name="exchange",version="1")))
            c.send("notifications/initialized",notify=True)
            tools = {t["name"]:t for t in c.send("tools/list")["tools"]}
            props = tools["mote_import_scene"]["inputSchema"]["properties"]
            assert {k:props[k] for k in schema} == schema
            assert c.call("info")["origins"]["studio"] == "blender_snapshot"
            blend.unlink()  # No source access from now on.
            frozen.unlink()
            sunroom.unlink()
            packed.unlink()
            reeds.unlink()
            revision = c.call("import_scene",scene="Reeds",lighting="source")["revision"]
            assert json.loads(c.snapshot("Reeds",revision))==snapshot
            args = dict(scene="Reeds",revision=revision)
            assert c.call("strand",**args,instance=2,primitive=4)==dict(mesh=1,strand=1,segment=1,id=19,root_uv=[.5,.5])
            job = c.call("render",**args,spp=8,width=160,height=120,aovs="geometry",format="raw")["job"]
            assert c.wait(job)["state"]=="complete"
            for fmt in ("rgba","geom"):
                assert c.read(job,fmt)==(work/"converted-metal"/("frame."+fmt)).read_bytes()
            if layered:
                published = c.call("import_scene",scene="packed",shading="openpbr")["revision"]
                assert json.loads(c.snapshot("packed",published))==layer
                for backend in ("cpu","metal"):
                    job = c.call("render",scene="packed",revision=published,backend=backend,spp=8,
                                 width=96,height=72,format="raw")["job"]
                    assert c.wait(job)["state"]=="complete"
                    assert c.read(job,"rgba")== (work/("surface-"+backend)/"frame.rgba").read_bytes()
                print("OpenPBR colour, metalness, IOR and mapped roughness via CLI and frozen MCP PASS")
            source = c.call("import_scene",scene="sunroom",lighting="source")
            assert "pixels" not in source["report"]["source_environment"]
            variant = source["revision"]
            c.call("import_scene",scene="sunroom",normals="unknown",error=True)
            faceted = c.call("import_scene",scene="sunroom",lighting="source",normals="flat")
            assert json.loads(c.snapshot("sunroom",faceted["revision"]))==flat
            assert json.loads(c.snapshot("sunroom",variant))==daylight
            job = c.call("render",scene="sunroom",revision=variant,spp=8,width=96,height=72,aovs="geometry")["job"]
            assert c.wait(job)["state"]=="complete" and c.read(job,"rgba")==linear
            def convert(**kwargs):
                return c.call("import_scene",scene="studio",**kwargs)
            assert convert(dry_run=True)["report"]["selected"] == 1
            assert convert(view="fit",dry_run=True)["report"]["selected"] == 0
            for kwargs in [dict(path="/tmp"),dict(camera=45),dict(view="fit",camera=1),
                           dict(shading="wrong"),dict(lighting="sun")]:
                convert(error=True,**kwargs)
            rev = convert(camera=2,shading="clay",lighting="source")["revision"]
            assert json.loads(c.snapshot("studio",rev)) == edit
            for backend in ("metal","cpu"):
                dest = work/("external-"+backend)
                command("render",scene,"--backend",backend,"--format","all","--output",dest,
                        "--width","96","--height","72","--spp","8","--aovs","geometry")
                job = c.call("render",scene="studio",revision=rev,backend=backend,spp=8,width=96,height=72,
                             aovs="geometry")["job"]
                assert c.wait(job)["state"]=="complete"
                for fmt in ("rgba","geom"):
                    assert c.read(job,fmt) == (dest/("frame."+fmt)).read_bytes()
                assert c.read(job,"rgba") != originals["blend"]
            job = c.call("render",scene="studio",spp=8,width=96,height=72)["job"]
            assert c.wait(job)["state"]=="complete" and c.read(job,"rgba")==originals["blend"]
            print("Scene camera, source lights, clay, frozen MCP edits and CPU/Metal replay PASS")
        finally:
            p.stdin.close()
            assert p.wait(timeout=10)==0
