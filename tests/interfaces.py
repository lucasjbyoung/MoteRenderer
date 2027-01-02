"""Exercise the native process and MCP over their public interfaces."""
from array import array
import json
import math
import os
from pathlib import Path
import subprocess
import struct
import sys
import tempfile
import time
import runpy

from mcp_client import Client
import performance
from two_lights import pair

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "build/mote-render"
STUDIO = ROOT / "fixtures/studio.mote"


def command(*args, fail=False, program=CLI):
    p = subprocess.run([program, *args], capture_output=True, text=True, cwd=work, timeout=30)
    if fail:
        assert p.returncode == 1 and "mote-render:" in p.stderr, (args, p.returncode, p.stderr)
    else:
        assert not p.returncode, p.stderr
    return p.stdout


def render(label, backend="metal", spp=32, program=CLI, scene=STUDIO, aovs=False):
    out = work / label
    log = command("render", scene, "--output", out, "--format", "all",
                  "--backend", backend, "--spp", str(spp), *(["--aovs", "geometry"] if aovs else []), program=program)
    assert json.loads((out / "result.json").read_text())["aovs"] == ("geometry" if aovs else "none")
    assert (out / "frame.geom").exists() == aovs
    if aovs and (out / "frame.exr").exists():
        assert "4 FLOAT + 4 UINT channels PASS" in log and (out / "frame.geometry.exr").is_file()
    assert ("Mote Metal geometry pixels=" in log) == (backend == "metal" and aovs)
    print(label, log.strip().splitlines()[-1])
    if backend == "metal":
        assert "Metal RT device=" in log and "Mote Metal samples=[" in log
    else:
        assert "Metal RT device=" not in log
    return (out / "frame.rgba").read_bytes()


def compare(a, b, label, studio=True):
    x, y = array("f", a), array("f", b)
    assert len(x) == len(y) == 160*120*4 and all(v == 1 for v in x[3::4] + y[3::4])
    a = [v for i, v in enumerate(x) if i%4 != 3]
    b = [v for i, v in enumerate(y) if i%4 != 3]
    err = math.sqrt(sum((u-v)**2 for u, v in zip(a,b))/sum(u*u for u in a))
    print(f"{label} linear RGB relative L2 {err:.9g}, mean {sum(a)/len(a):.9g}")
    assert err < .01
    if studio:
        assert abs(sum(a)/len(a)-.08628) < .0005


def minification_test():
    # A four-texel black and white checker tiled 256 times per axis.
    # Its final level must give exactly the same RGB as a constant 0.5 map.
    makers = runpy.run_path(str(ROOT / "fixtures/weave.py"))
    frame = makers["scene"](8)
    frame.update(width=32,height=16,materials=[dict(kind="diffuse",color=[.8]*3,maps=dict(color=0))])
    shape = frame["meshes"][0]
    del shape["normals"]
    shape["uv_sets"][0]["values"] = [[0,0],[256,0],[256,256],[0,256]]
    checker = [[v]*3 for v in (0,1,1,0)]
    source = work / "minified.mote"
    for backend in ("cpu","metal"):
        results = []
        for method,pixels in (("trilinear",checker),("linear",[[.5]*3]*4),("nearest",checker)):
            frame["textures"]=[makers["texture"](2,2,pixels,filtering=method)]
            source.write_text(json.dumps(frame))
            results.append(render("minified-"+backend+"-"+method,backend,4,scene=source))
        assert results[0] == results[1] and results[0] != results[2]
    print("Subpixel checker equals constant average on CPU and Metal PASS")

    # Both glass faces are between the camera and the emitter. Only paths
    # transmitted through both interfaces can reach the diffuse receiver.
    frame["materials"].append(dict(kind="dielectric",color=[1]*3,ior=1.5))
    for z,reverse in ((3.55,False),(3.1,True)):
        plane=[[x,y,z] for x,y,_ in shape["vertices"]]
        ix=shape["indices"]
        frame["meshes"].append(dict(vertices=plane,indices=ix[::-1] if reverse else ix))
        frame["instances"].append(dict(mesh=len(frame["meshes"])-1,material=1))
    for surface in ("flat","smooth"):
        if surface=="smooth":
            for sheet in frame["meshes"][1:]:
                sheet["normals"]=dict(indices=sheet["indices"],
                                      values=[[.11*x,.19*y,1] for x,y,_ in sheet["vertices"]])
        for backend in ("cpu","metal"):
            results=[]
            for method,pixels in (("trilinear",checker),("linear",[[.5]*3]*4),("nearest",checker)):
                frame["textures"]=[makers["texture"](2,2,pixels,filtering=method)]
                source.write_text(json.dumps(frame))
                out=work/f"through-glass-{surface}-{backend}-{method}"
                log=command("render",source,"--backend",backend,"--format","raw","--depth","3","--spp","8","--output",out)
                assert ("Mote Metal samples=" in log)==(backend=="metal")
                if backend=="metal":
                    gpu=json.loads((out/"result.json").read_text())["performance"]["metal"]
                    assert "layered" not in gpu
                    assert gpu["mapped"]==dict(anisotropic=False,glass_footprints=method=="trilinear")
                results.append((out/"frame.rgba").read_bytes())
            assert results[0]==results[1] and results[0]!=results[2] and max(array("f",results[0])[::4])>0
        print(f"Checker behind {surface} glass equals a constant on each native backend PASS")

    # A complete sample count alone cannot detect a missing RGB contribution.
    # Stress the two mapped glass variants in fresh processes, with and without
    # statistics. The final mip is constant even along the minor axis.
    frame.update(width=192,height=96)
    repeats=32 if "--stress" in sys.argv else 4
    def draw(method,iteration):
        pixels=[[.5]*3]*4 if method=="linear" else checker
        frame["textures"]=[makers["texture"](2,2,pixels,filtering=method)]
        source.write_text(json.dumps(frame))
        out=work/f"glass-repeat-{method}-{iteration}"
        log=command("render",source,"--backend","metal","--format","raw","--depth","3","--spp","32",
                    "--aovs","sampling" if iteration%2 else "none","--output",out)
        gpu=json.loads((out/"result.json").read_text())["performance"]["metal"]
        assert "Mote Metal samples=" in log and gpu["beauty_commands"]==1
        assert gpu["mapped"]==dict(anisotropic=method=="anisotropic4",glass_footprints=method!="linear")
        return (out/"frame.rgba").read_bytes()
    reference=draw("linear",0)
    assert len(reference)==192*96*16 and max(array("f",reference)[::4])>0
    for i in range(repeats):
        for method in ("trilinear","anisotropic4"):
            assert draw(method,i)==reference,(method,i)
    print(f"Smooth glass 192x96 Metal trilinear and anisotropic4 each matched the raw constant frame {repeats} times PASS")
    filter_preview(work,frame,makers["texture"],checker)


def filter_preview(work,frame,texture,checker):
    # Changing only material and texture settings must choose the new
    # pipeline, even when the session can reuse the acceleration structure.
    folder=work/"filter-preview"
    folder.mkdir()
    # The default preview depth of ten can revisit the chart after a
    # diffuse bounce, where the camera footprint has ended. Use a fresh
    # process at that same depth as the control for each pipeline switch.
    frame["lights"]=[frame.pop("light"),dict(center=[.55,.25,3.9],u=[.1,0,0],v=[0,-.1,0],emission=[6]*3)]
    controls={}
    glass=frame["materials"][1]
    matte=dict(kind="diffuse",color=[.6]*3)
    with subprocess.Popen([CLI,"--preview-session"],cwd=folder,text=True,
                          stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        try:
            for i,(uses_glass,method) in enumerate((
                    (False,"linear"),(True,"linear"),(True,"anisotropic4"),
                    (False,"anisotropic4"),(True,"trilinear"),(True,"nearest"),(True,"anisotropic4"))):
                frame["materials"][1]=glass if uses_glass else matte
                pixels=[[.5]*3]*4 if method=="linear" else checker
                frame["textures"]=[texture(2,2,pixels,filtering=method)]
                (folder/"scene.mote").write_text(json.dumps(frame))
                proc.stdin.write("8 42 none\n")
                proc.stdin.flush()
                for line in proc.stdout:
                    if line.startswith("complete "):
                        break
                dest=folder/f"draw-{i}"
                (folder/"out").rename(dest)
                gpu=json.loads((dest/"result.json").read_text())["performance"]["metal"]
                assert gpu["acceleration_reused"]==bool(i)
                assert gpu["shaders"]["libraries"]==int(i==0)
                assert gpu["shaders"]["pipelines"]==int(i in (0,2,3,4))
                assert gpu["mapped"]==dict(anisotropic=method=="anisotropic4",
                    glass_footprints=uses_glass and method in ("trilinear","anisotropic4"))
                raw=(dest/"frame.rgba").read_bytes()
                key=uses_glass,method
                if key not in controls:
                    fresh=folder/f"reference-{i}"
                    command("render",folder/"scene.mote","--backend","metal","--format","raw",
                            "--spp","8","--seed","42","--output",fresh)
                    controls[key]=(fresh/"frame.rgba").read_bytes()
                assert raw==controls[key] and max(array("f",raw)[::4])>0,key
            assert controls[True,"nearest"]!=controls[True,"trilinear"]
        finally:
            proc.stdin.close()
            assert proc.wait(timeout=10)==0
    print("Mapped Metal preview pipeline changes, geometry reuse and raw replay PASS")


def packed_test():
    import base64
    import zlib

    def encode(values,code):
        a = array(code,values)
        return dict(count=len(a)//3 if code=="f" else len(a),
                    zlib=base64.b64encode(zlib.compress(a.tobytes())).decode())

    doc = json.loads(STUDIO.read_bytes())
    for mesh in doc["meshes"]:
        mesh["vertices"] = encode([v for point in mesh["vertices"] for v in point],"f")
        mesh["indices"] = encode(mesh["indices"],"I")
    scene = work/"packed.mote"
    scene.write_text(json.dumps(doc))
    for backend in ("metal","cpu"):
        original = render("array-"+backend,backend,spp=3,aovs=True)
        assert original == render("packed-"+backend,backend,spp=3,scene=scene,aovs=True)
        assert (work/("array-"+backend)/"frame.geom").read_bytes() == (work/("packed-"+backend)/"frame.geom").read_bytes()
    mesh = doc["meshes"][0]
    ix = mesh["indices"]
    bad = dict(ix,zlib=base64.b64encode(base64.b64decode(ix["zlib"])+b"x").decode())
    for wrong in (None, {},dict(ix,count=0),dict(ix,count=True),dict(ix,count=ix["count"]+1),dict(ix,count=2**31),
                  dict(ix,extra=0),dict(ix,zlib="%%%"),bad,encode([0,1,2**32-1],"I")):
        mesh["indices"] = wrong
        scene.write_text(json.dumps(doc))
        command("validate",scene,fail=True)
    print("Packed and JSON mesh arrays, lengths, corrupt data, overrun, index and size limits PASS")


def outline_test():
    from presets import server
    name = "Cedar 12"
    group = "Forest/North"
    doc = json.loads(STUDIO.read_bytes())
    targets = ["/instances/0", "/materials/0", "/light"]
    for row in [doc["instances"][0], doc["materials"][0], doc["light"]]:
        row.update(label=name, group=group)
    tagged = work/"organised.mote"
    tagged.write_text(json.dumps(doc))
    film = render("organised", scene=tagged, spp=8, aovs=True)
    original = render("automatic", spp=8, aovs=True)
    geom = (work/"organised/frame.geom").read_bytes()
    assert film == original and geom == (work/"automatic/frame.geom").read_bytes()
    with server(work, "--scene", STUDIO) as c:
        fields = c.call("describe", section="snapshot")["snapshot"]["properties"]
        for kind in ["instances", "materials", "light", "lights"]:
            props = fields[kind].get("items",fields[kind])["properties"]
            assert props["label"]["maxLength"] == 128 and props["group"]["maxLength"] == 256
        changes = [dict(op="add", path=path+"/"+key, value=value)
                   for path in targets for key,value in [("label",name),("group",group)]]
        for key, value in [("label",True),("label",""),("label","a\nb"),("label","x"*129),
                           ("group","a/ b"),("group","a//b"),("group","x/"*8+"y"),("group","a"*65)]:
            c.call("edit", scene="studio", changes=[changes[0],dict(op="add",path="/light/"+key,value=value)], error=True)
        assert not c.call("info")["revisions"]
        rev = c.call("edit", scene="studio", changes=changes)["revision"]
        for change in changes:
            assert c.call("inspect",scene="studio",revision=rev,path=change["path"])["value"] == change["value"]
        def draw(revision):
            key = c.call("render",scene="studio",revision=revision,backend="metal",spp=8,aovs="geometry",format="raw")["job"]
            assert c.wait(key)["state"] == "complete"
            return c.read(key,"rgba"),c.read(key,"geom")
        assert draw(rev) == (film,geom)
        hide = c.call("edit",scene="studio",revision=rev,changes=[
            dict(op="add",path="/instances/0/mask",value=0),dict(op="add",path="/instances/1/mask",value=0)])["revision"]
        assert draw(hide)[0] != film and draw(rev) == draw(0)
    print("Outline metadata, strict groups, bulk visibility and exact ID and colour replay PASS")


def clip_mcp_test():
    # This independent session leaves the existing 32-job control suite intact.
    from presets import server
    with server(work) as c:
        def clip(op,**args):
            return dict(op=op,path="/camera/near_clip",**args)
        for invalid in (-1,True,1000001):
            c.call("edit",scene="studio",changes=[clip("add",value=invalid)],error=True)
        cut = c.call("edit",scene="studio",changes=[clip("add",value=50)])["revision"]
        assert c.call("inspect",scene="studio",revision=cut,path="/camera/near_clip")["value"]==50
        pose = c.call("navigate",scene="studio",revision=cut,yaw=10,dry_run=True)
        assert pose["camera"]["near_clip"]==50
        original = c.call("edit",scene="studio",revision=cut,changes=[clip("remove")])["revision"]
        for backend in ("cpu","metal"):
            for rev in (cut,original):
                job = c.call("render",scene="studio",backend=backend,revision=rev,spp=2,aovs="geometry")["job"]
                assert c.wait(job)["state"]=="complete"
                assert any(c.read(job,"geom")) == (rev==original)
                assert any(array("f",c.read(job,"rgba"))[::4]) == (rev==original)
        def far(op,**args):
            return dict(op=op,path="/camera/far_clip",**args)
        for invalid in (-1,True,1000001,49,50,50.0000001):
            c.call("edit",scene="studio",revision=cut,changes=[far("add",value=invalid)],error=True)
        for invalid in (1.e-65,1.e-40,1.e6+.001):
            c.call("edit",scene="studio",changes=[far("add",value=invalid)],error=True)
        short = c.call("edit",scene="studio",changes=[far("add",value=.25)])["revision"]
        assert c.call("inspect",scene="studio",revision=short,path="/camera/far_clip")["value"]==.25
        assert c.call("navigate",scene="studio",revision=short,yaw=12,dry_run=True)["camera"]["far_clip"]==.25
        reset = c.call("edit",scene="studio",revision=short,changes=[far("remove")])["revision"]
        for backend in ("cpu","metal"):
            def outputs(revision):
                job=c.call("render",scene="studio",backend=backend,revision=revision,spp=2,aovs="geometry")["job"]
                assert c.wait(job)["state"]=="complete"
                return c.read(job,"geom"),c.read(job,"rgba")
            geo,film=outputs(short)
            assert not any(geo) and not any(array("f",film)[::4])
            assert outputs(reset)==outputs(0)
        print("MCP near and far clip edits, invalid inputs, navigation, geometry and beauty reset PASS")


def geometry_test():
    # Shifted pinhole ray intercepts at z=0 are -1.5,-.5,.5,1.5,2.5.
    # The second object is hidden by a front-facing light. The last ray
    # sees the other rectangle from behind. No coverage ties at pixel centers.
    data = dict(version=1, width=5, height=1,
                camera=dict(eye=[0,0,2], forward=[0,0,-1], right=[1.25,0,0], up=[0,.25,0],
                            shift=[.2,0], radius=.2, focus=5),
                lights=[dict(center=[.25,0,1], u=[.1,0,0], v=[0,.1,0], emission=[1]*3),
                        dict(center=[1.25,0,1], u=[.1,0,0], v=[0,-.1,0], emission=[1]*3)],
                materials=[dict(kind="diffuse", color=[.5]*3),dict(kind="dielectric", color=[1]*3, ior=1.5)],
                meshes=[dict(vertices=[[-1,-1,0],[1,-1,0],[0,1,0],[5,0,0],[6,0,0],[5,1,0]],
                             indices=[3,4,5,0,1,2])],
                instances=[dict(mesh=0, material=m, transform=[x,[0,.25,0],z,[p,0,0]]) for m,x,z,p in (
                    (1,[-.25,0,0],[0,0,1],-.5), (0,[.25,0,0],[0,0,1],.5),
                    (0,[.15,0,.2],[-.8,0,.6],1.5))])
    scene = work / "geometry.mote"
    expected = [(0,0,0,0,0,0,0,0), (2,0,0,1,1,2,2,0), (1,0,0,1,0,0,0,1),
                (2,-.8,0,.6,3,1,2,0), (1,0,0,-1,0,0,0,2)]
    for backend in ("cpu","metal"):
        label = "geometry-"+backend
        scene.write_text(json.dumps(data))
        render(label, backend=backend, scene=scene, aovs=True)
        raw = (work / label / "frame.geom").read_bytes()
        assert len(raw) == 5*32
        for got, want in zip(struct.iter_unpack("<4f4I", raw), expected):
            assert got[4:] == want[4:] and all(abs(a-b)<1e-5 for a,b in zip(got[:4],want[:4])), (got,want)
        path = work / (label+"-repeat")
        pinhole = dict(data,camera=dict(data["camera"],radius=0))
        scene.write_text(json.dumps(pinhole))
        command("render", scene, "--aovs", "geometry", "--format", "raw", "--backend", backend,
                "--spp", "1", "--seed", "87", "--output", path)
        assert (path / "frame.geom").read_bytes() == raw and not (path / "frame.geometry.exr").exists()
        # Clip both foreground lights at z=1. The off-axis ray to the
        # back-facing light travels over 1.5 m, but axial depth is only 1.
        clipped = dict(data,camera=dict(data["camera"],near_clip=1.5))
        scene.write_text(json.dumps(clipped))
        render(label+"-cut",backend=backend,scene=scene,aovs=True)
        raw = (work/(label+"-cut")/"frame.geom").read_bytes()
        hits = list(struct.iter_unpack("<4f4I",raw))
        assert [h[4] for h in hits]==[0,1,2,3,0] and all(h[7]==0 for h in hits)
        assert all(abs(h[0]-2)<1e-5 for h in hits[1:4])
        # Both emitters are in front of the far plane, even the one
        # reached after travelling more than 1.5 m along the tilted ray.
        scene.write_text(json.dumps(dict(data,camera=dict(data["camera"],near_clip=.5,far_clip=1.5))))
        render(label+"-range",backend=backend,scene=scene,aovs=True)
        hits=list(struct.iter_unpack("<4f4I",(work/(label+"-range")/"frame.geom").read_bytes()))
        assert [h[7] for h in hits]==[0,0,1,0,2] and all(h[4]==0 for h in hits)
        assert [round(h[0],5) for h in hits]==[0,0,1,0,1]
    print("Geometry depth, axial clipping, normals, IDs, misses, two-sided lights, seed and lens invariance PASS")


def stage_units(usd):
    # At 160x120 the centre of row 77 has slope -0.175, exactly hitting
    # the back boundary (8 m from the camera, 1.4 m below). Also test a
    # film with no such ties and require every ID to match there.
    fixture = ROOT / "fixtures/lens-zup-cm.usda"
    for backend in ("cpu", "metal"):
        for w,h in ((160,120), (144,108)):
            films, passes = [], []
            for scene in (ROOT / "fixtures/lens.usda", fixture):
                out = work / f"{scene.stem}-{backend}-{w}"
                log = command("render", scene, "--format", "raw", "--output", out, "--backend", backend,
                              "--aovs", "geometry", "--width", str(w), "--height", str(h), program=usd)
                assert ("Mote Metal samples=[" in log) == (backend == "metal")
                films.append(array("f", (out / "frame.rgba").read_bytes()))
                passes.append((out / "frame.geom").read_bytes())
            assert all(len(data)==w*h*4 for data in films) and all(len(data)==w*h*32 for data in passes)
            a,b = ([v for i,v in enumerate(data) if i%4!=3] for data in films)
            err = math.sqrt(sum((x-y)**2 for x,y in zip(a,b))/sum(v*v for v in a))
            assert err < .01
            ties, maximum = 0, 0.
            for i,(left,right) in enumerate(zip(*(struct.iter_unpack("<4f4I", data) for data in passes))):
                if left[4:] != right[4:]:
                    assert w == 160 and i//w == 77 and {left[4],right[4]} == {0,1}
                    assert abs(max(left[0],right[0])-8) < 1e-5
                    ties += 1
                    continue
                maximum = max(maximum, *(abs(x-y) for x,y in zip(left[:4],right[:4])))
            assert maximum < 1e-5
            print(f"USD Z-up cm / Y-up m {backend} {w}x{h} linear L2 {err:.9g}, "
                  f"geometry max {maximum:.9g}, edge ties {ties}")
    authored = fixture.read_text()
    for stage in (fixture,ROOT/"fixtures/lens.usda"):
        optics=json.loads(command("snapshot",stage,program=usd))["camera"]
        assert optics["near_clip"]==.25 and optics["far_clip"]==12
    clipped=work/"clipped.usda"
    for bad in ("-1, 12","1, 1","5, 4"):
        clipped.write_text(authored.replace("25, 1200",bad))
        command("validate",clipped,program=usd,fail=True)
    clipped.write_text(authored.replace("25, 1200","25, 425"))
    doc=json.loads(command("snapshot",clipped,program=usd))
    assert doc["camera"]["near_clip"]==.25 and doc["camera"]["far_clip"]==4.25
    saved=work/"clipped.mote"
    saved.write_text(json.dumps(doc))
    for backend in ("cpu","metal"):
        a=render("clip-usd-"+backend,program=usd,backend=backend,scene=clipped,aovs=True)
        b=render("clip-json-"+backend,backend=backend,scene=saved,aovs=True)
        assert a==b and any(array("f",a)[::4])
        assert a!=(work/f"lens-zup-cm-{backend}-160/frame.rgba").read_bytes()
        assert (work/("clip-usd-"+backend)/"frame.geom").read_bytes()==(work/("clip-json-"+backend)/"frame.geom").read_bytes()
    print("USD metre and centimetre camera clipping, invalid ranges and snapshot replay PASS")
    for units in ("0", "-0.01"):
        invalid = work / "bad-scale.usda"
        invalid.write_text(authored.replace("metersPerUnit = 0.01", "metersPerUnit = "+units))
        command("validate", invalid, program=usd, fail=True)
    fallback = work / "default-units.usda"
    fallback.write_text(authored.replace("metersPerUnit = 0.01", ""))
    out = work / "fallback"
    command("render", fallback, "--format", "raw", "--output", out, program=usd)
    assert (out / "frame.rgba").read_bytes() == (work / "lens-zup-cm-metal-160/frame.rgba").read_bytes()


def bad_inputs():
    for doc in ("{", "[]", '{"version":true}', '{"version":1.5}'):
        bad.write_text(doc)
        command("validate", bad, fail=True)
    for key, value in (("typo", 0), ("width", -1), ("height", 100000), ("materials", [{}]),
                       ("instances", [{"mesh": 3, "material": 0}]), ("light", {"center": [1,2]})):
        bad.write_text(json.dumps(dict(json.loads(STUDIO.read_text()), **{key: value})))
        command("validate", bad, fail=True)
    for material in (dict(absorption=[0,0,0]), # diffuse
                     dict(kind="dielectric", ior=1.5, absorption=[-1,0,0]),
                     dict(kind="dielectric", ior=1.5, absorption=[1,0]),
                     dict(kind="dielectric", ior=1.5, absorption=[1,0,0])): # open floor
        doc = json.loads(STUDIO.read_text())
        doc["materials"][0].update(material)
        bad.write_text(json.dumps(doc))
        command("validate", bad, fail=True)
    for args in (["--depth", "0"], ["--depth", "65"], ["--roulette", "66"], ["--sampler", "bad"],
                 ["--spp", "0"], ["--spp", "-1"], ["--seed", "4294967296"],
                 ["--width", "256"], ["--backend", "cuda"], ["--format", "unknown"], ["--light-sampling", "unknown"], ["--aovs", "unknown"],
                 ["--spp", "1", "--spp", "2"], ["--typo", "a"]):
        command("render", STUDIO, "--output", work / "invalid", *args, fail=True)
    assert not (work / "invalid").exists()
    command("render", STUDIO, "--output", work / "metal", fail=True)
    # Cancel after actual Metal work. A target directory must never be visible.
    with subprocess.Popen([CLI, "render", STUDIO, "--output", work / "cancel", "--spp", "65536"],
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) as p:
        assert any(line.startswith("progress ") for line in p.stdout)
        p.terminate()
        assert p.wait(timeout=5) != 0
    assert not (work / "cancel").exists() and not list(work.glob(".mote-*"))


def png_inputs(folder):
    helpers = runpy.run_path(str(ROOT/"fixtures/print_tile.py"))
    stage = helpers["generate"](folder)
    image = json.loads(command("texture", folder/"color.png"))
    assert image["space"]=="srgb" and image["width"]==image["height"]==2
    for pixel, rgb in zip(image["tiles"][0]["pixels"], helpers["COLOR"]):
        assert all(abs(a-b/255)<1e-7 for a,b in zip(pixel,rgb))
    helpers["png"](folder/"alpha.png",[(10,30,60,125)]*4,True)
    command("texture",folder/"alpha.png",fail=True)
    command("texture",folder/"normal.png","--space","unrecognised",fail=True)
    return stage, helpers


def print_network(usd):
    folder = work/"images"
    folder.mkdir()
    stage, pixels = png_inputs(folder)
    # Bind the same colour/roughness network to one st sample per strand.
    reeds = folder/"paint.usda"
    (folder/"reeds.usda").write_bytes((ROOT/"fixtures/reeds.usda").read_bytes())
    paint = stage.read_text().replace("@primvars.usda@","@reeds.usda@").replace('"UVMap"','"st"')
    paint = paint.replace('over "Floor"','over "Stand" {\n    over "Reeds"')
    paint = paint.replace('def Material "Ink"','}\n    def Material "Ink"')
    reeds.write_text(paint)
    command("snapshot",reeds,program=usd,fail=True)  # No tangent frame for normal mapping.
    paint = "\n".join(line for line in paint.splitlines() if "inputs:normal.connect" not in line)
    reeds.write_text(paint)
    painted = json.loads(command("snapshot",reeds,program=usd))
    assert painted["meshes"][1]["strands"]["root_uvs"][2]==[.875,.5] and len(painted["textures"])==2
    control = folder/"paint.mote"
    control.write_text(json.dumps(painted))
    films = []
    for backend in ("cpu","metal"):
        label = "paint-"+backend
        raw = render(label,backend,8,program=usd,scene=reeds)
        assert raw==render(label+"-frozen",backend,8,scene=control)
        films.append(raw)
    compare(*films,"USD strand colour and roughness",studio=False)
    painted["meshes"][1]["strands"]["root_uvs"][2]=[.125,.5]
    control.write_text(json.dumps(painted))
    assert render("paint-edit",spp=8,scene=control)!=films[-1]
    if "openpbr=1" in command("info",program=usd):
        case=folder/"ink.usda"
        case.write_bytes((ROOT/"fixtures/ink.usda").read_bytes())
        for kind in ("png","exr"):
            if kind=="exr":
                frame=work/"mtlx-png-metal/frame.exr"
                if not frame.exists():
                    break
                (folder/"art.exr").write_bytes(frame.read_bytes())
                case.write_text(case.read_text().replace("color.png","art.exr").replace("srgb_tx","lin_rec709"))
            doc=json.loads(command("snapshot",case,program=usd))
            assert doc["materials"][0]["uv_set"]=="UVMap"
            assert doc["textures"][0]["space"]==("linear" if kind=="png" else "hdr")
            if kind=="exr":
                expected=json.loads(command("texture",folder/"art.exr","--space","hdr"))
                assert doc["textures"][0]["tiles"]==expected["tiles"]
            ink=folder/"ink.mote"
            ink.write_text(json.dumps(doc))
            for backend in ("cpu","metal"):
                label=f"mtlx-{kind}-{backend}"
                assert render(label,backend,program=usd,scene=case)==render(label+"-baked",backend,scene=ink)
            print(f"USD MaterialX {kind} and UVMap, raw freeze replay PASS")
        case.write_text(case.read_text().replace("lin_rec709","unknown").replace("srgb_tx","unknown"))
        command("validate",case,program=usd,fail=True)
    doc = json.loads(command("snapshot",stage,program=usd))
    maps = doc["materials"][0]["maps"]
    assert maps["uv_set"]=="UVMap"
    for key,grid in (("normal","NORMAL"),("roughness","ROUGH"),("color","COLOR")):
        texture = doc["textures"][maps[key]]
        assert texture["space"]==("linear" if key=="color" else "raw")
        for got,rgb in zip(texture["tiles"][0]["pixels"],pixels[grid]):
            reference = [x/255. for x in rgb]
            if key=="color":
                reference = [c/12.92 if c<=.04045 else ((c+.055)/1.055)**2.4 for c in reference]
            assert max(abs(a-b) for a,b in zip(got,reference)) < 2.e-7
    frozen=folder/"inline.mote"
    frozen.write_text(json.dumps(doc))
    films = {}
    for backend in ("cpu","metal"):
        films[backend]=render("file-"+backend,backend,program=usd,scene=stage)
        assert films[backend]==render("inline-"+backend,backend,scene=frozen)
    compare(films["cpu"],films["metal"],"Preview Surface network",studio=False)
    for before,after in (("color.png","absent.png"),('"raw"','"sRGB"'), ("UVMap","noSuchUV"),
                         ("(2,2,2,1)","(1,1,1,1)"),("outputs:r>","outputs:g>"),
                         ("outputs:r\n","outputs:g\n")):
        bad_stage=folder/"bad.usda"
        assert before in stage.read_text()
        bad_stage.write_text(stage.read_text().replace(before,after))
        command("validate",bad_stage,program=usd,fail=True)
    bad_stage.write_text(stage.read_text().replace("outputs:r>","outputs:a>").replace("float outputs:r","float outputs:a"))
    command("validate",bad_stage,program=usd,fail=True)
    # A legal green flip and a packed-map blue channel must survive translation.
    packed=folder/"packed.usda"
    pixels["png"](folder/"packed.png",[(0,127,r) for r in (65,88,143,207)])
    packed.write_text(stage.read_text().replace("outputs:r>","outputs:b>").replace("float outputs:r","float outputs:b")
                      .replace("(2,2,2,1)","(2,-2,2,1)").replace("(-1,-1,-1,0)","(-1,1,-1,0)")
                      .replace("rough.png","packed.png"))
    baked=json.loads(command("snapshot",packed,program=usd))
    selectors=baked["materials"][0]["maps"]
    assert selectors["normal_y"]=="negative" and selectors["roughness_channel"]=="blue"
    # Repack independently, before filtering, for a second description of the look.
    for rgb in baked["textures"][selectors["roughness"]]["tiles"][0]["pixels"]:
        rgb[0]=rgb[2]
    for rgb in baked["textures"][selectors["normal"]]["tiles"][0]["pixels"]:
        rgb[1]=1-rgb[1]
    del selectors["normal_y"],selectors["roughness_channel"]
    alternative=folder/"repacked.mote"
    alternative.write_text(json.dumps(baked))
    for backend in ("cpu","metal"):
        controlled=render("packed-"+backend,backend,program=usd,scene=packed)
        assert controlled!=films[backend]
        compare(controlled,render("repacked-"+backend,backend,scene=alternative),
                "Green flip and blue roughness "+backend,studio=False)
    with subprocess.Popen([sys.executable,ROOT/"tools/mote_mcp.py","--scene",stage,
                           "--texture","srgb",folder/"color.png","--texture","linear",folder/"rough.png"],
                          cwd=work,text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as p:
        try:
            c=Client(p)
            c.send("initialize",dict(protocolVersion="2025-11-25",capabilities={},clientInfo=dict(name="input-test",version="1")))
            c.send("notifications/initialized",notify=True)
            assert c.call("info")["textures"]==["color","rough"]
            for path in folder.glob("*.png"):
                path.unlink()
            def request(revision):
                job=c.call("render",scene="print",revision=revision,format="raw")["job"]
                assert c.wait(job)["state"]=="complete"
                return c.read(job,"rgba")
            assert request(0)==films["metal"]
            op=dict(op="replace",path=f"/textures/{maps['color']}",texture="rough")
            for bad_edit in (dict(op,texture="other.png"),dict(op,path="/camera"),dict(op,value=[])):
                c.call("edit",scene="print",changes=[bad_edit],error=True)
            changed=c.call("edit",scene="print",changes=[op])["revision"]
            assert request(changed)!=films["metal"]
            restore=c.call("edit",scene="print",revision=changed,changes=[dict(op,texture="color")])["revision"]
            assert request(restore)==films["metal"]
            print("PNG orientation, roles, USD texture freeze, MCP replacement and restore PASS")
        finally:
            p.stdin.close()
            assert p.wait(timeout=10)==0


def enamel_test(usd):
    stages=[ROOT / "fixtures/enamel.usda"]
    if "pbr/local" in os.environ.get("PXR_PLUGINPATH_NAME",""):
        stages.append(ROOT / "fixtures/porcelain.usda")
    stages.append(ROOT / "fixtures/relief.usda")
    reference=None
    for stage in stages:
        doc=json.loads(command("snapshot",stage,program=usd))
        m=doc["materials"][1]
        assert m["kind"]=="open_pbr_surface" and m["nodes"]["node0"]["op"]=="mix"
        assert m["inputs"]["coat_weight"]==.75
        label=stage.stem
        direct=render(label,scene=stage,program=usd)
        if reference is None:
            reference=direct
        if label=="relief":
            assert direct!=reference and doc["meshes"][1]["refinement"]["levels"]==3
            assert m["displacement"]==dict(value={"node":"node1"},scale=.75,type="float")
            assert m["nodes"]["node1"]["inputs"]=={"value":.125}
        else:
            assert direct==reference
        with subprocess.Popen([sys.executable, ROOT/"tools/mote_mcp.py","--scene",stage],
                              cwd=work,text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as p:
            try:
                c=Client(p)
                c.send("initialize",dict(protocolVersion="2025-11-25",capabilities={},
                       clientInfo=dict(name="enamel",version="1")))
                c.send("notifications/initialized",notify=True)
                assert c.call("inspect",scene=label,path="/materials/1")["value"]==m
                def frame(**kwargs):
                    job=c.call("render",scene=label,format="raw",**kwargs)["job"]
                    assert c.wait(job)["state"]=="complete"
                    return c.read(job,"rgba")
                assert frame()==direct
                if label=="relief":
                    for key,value in (("/materials/1/displacement/scale",-.25),("/meshes/1/refinement/levels",1)):
                        edit=dict(op="replace",path=key,value=value)
                        rev=c.call("edit",scene=label,changes=[edit])["revision"]
                        assert frame(revision=rev)!=direct
                op=dict(op="replace",path="/materials/1/nodes/node0/inputs/mix",value=.2)
                rev=c.call("edit",scene=label,changes=[op])["revision"]
                assert frame(revision=rev)!=direct
                restored=c.call("edit",scene=label,revision=rev,changes=[dict(op,value=.875)])["revision"]
                assert frame(revision=restored)==direct
                print(f"USD {label} OpenPBR network, MCP snapshot, edit and raw byte replay PASS")
            finally:
                p.stdin.close()
                assert p.wait(timeout=10)==0


    # A tangent-space vector on the floor moves it 0.25 m towards +Y.
    # The same USD asset is then used with an invalid UV table and a crease.
    vector=work/"vector.usda"
    layer='''#usda 1.0
(
    defaultPrim = "Studio"
    metersPerUnit = 1
    upAxis = "Y"
    subLayers = [@SOURCE@]
)
over "Studio" {
    over "Clay" {
        token outputs:mtlx:displacement.connect = </Studio/Clay/Raise.outputs:out>
        def Shader "Raise" {
            uniform token info:id = "ND_displacement_vector3"
            vector3f inputs:displacement = (0, 0, 0.5)
            float inputs:scale = 0.5
            token outputs:out
        }
    }
    over "Stand" {
        token visibility = "invisible"
    }
    over "Floor" (prepend apiSchemas = ["MaterialBindingAPI"]) {
        rel material:binding = </Studio/Clay>
        int primvars:mote:levels = 2 (interpolation = "constant")
        token primvars:mote:strategy = "adaptive" (interpolation = "constant")
        int primvars:mote:min_levels = 1 (interpolation = "constant")
        float primvars:mote:target_edge_pixels = 110 (interpolation = "constant")
        float primvars:mote:target_edge_length = 6 (interpolation = "constant")
        float primvars:mote:target_displacement_error = 0.125 (interpolation = "constant")
        float primvars:mote:max_displacement = 0.5 (interpolation = "constant")
        texCoord2f[] primvars:st = [(0,0),(1,0),(1,1),(0,1)] (interpolation = "vertex")
    }
}
'''.replace("SOURCE",str(ROOT/"fixtures/enamel.usda"))
    vector.write_text(layer)
    snapshot=json.loads(command("snapshot",vector,program=usd))
    assert snapshot["materials"][0]["displacement"]==dict(type="vector3",value=[0,0,.5],scale=.5)
    settings=snapshot["meshes"][0]["refinement"]
    assert settings==dict(scheme="linear",boundary="smooth",normals="auto",seams="reject",levels=2,
                          strategy="adaptive",min_levels=1,target_edge_pixels=110,target_edge_length=6,
                          target_displacement_error=.125,max_displacement=.5),settings
    for backend in ("metal","cpu"):
        out=work/("usd-vector-"+backend)
        command("render",vector,"--backend",backend,"--output",out,"--spp","1","--aovs","geometry","--format","raw",program=usd)
        stats=json.loads((out/"result.json").read_bytes())["refinement_stats"]
        assert stats["adaptive_meshes"]==1 and stats["probe_points"]>0 and 8<stats["triangles"]<=32,stats
        record=struct.unpack_from("<4f4I",(out/"frame.geom").read_bytes(),(105*160+78)*32)
        z=(1.4-.25)/(.42*(2*105.5/120-1))
        assert record[4:6]==(1,1) and abs(record[0]-z)<4e-6,record
    hidden=layer.replace('        token primvars:mote:strategy',
                         '        bool primvars:mote:visible_camera = false (interpolation = "constant")\n'
                         '        bool primvars:mote:visible_shadow = true (interpolation = "constant")\n'
                         '        bool primvars:mote:visible_secondary = false (interpolation = "constant")\n'
                         '        token primvars:mote:strategy')
    vector.write_text(hidden)
    frozen=json.loads(command("snapshot",vector,program=usd))
    assert frozen["instances"][0]["visibility"]==dict(camera=False,secondary=False,shadow=True)
    path=work/"hidden.mote"
    path.write_text(json.dumps(frozen))
    for backend in ("cpu","metal"):
        records=[]
        for ext,scene,program in (("usd",vector,usd),("native",path,CLI)):
            out=work/f"hidden-{backend}-{ext}"
            command("render",scene,"--backend",backend,"--output",out,"--spp","1","--aovs","geometry","--format","raw",program=program)
            records.append(((out/"frame.rgba").read_bytes(),(out/"frame.geom").read_bytes()))
        assert records[0]==records[1] and not any(array("I",records[0][1])[4::8])
    print("USD visibility frozen snapshot and exact CPU/Metal camera mask replay PASS")
    for invalid in (layer.replace("(1,0),(1,1)","(0,0),(0,0)"),
                    hidden.replace("bool primvars:mote:visible_shadow = true","int primvars:mote:visible_shadow = 1"),
                    layer.replace("levels = 2","levels = 8"),
                    layer.replace("min_levels = 1","min_levels = 3"),
                    layer.replace('strategy = "adaptive"','strategy = "unknown"'),
                    layer.replace('float primvars:mote:target_edge_pixels','int primvars:mote:target_edge_pixels'),
                    layer.replace('110 (interpolation = "constant")','110 (interpolation = "uniform")'),
                    layer.replace('max_displacement = 0.5','max_displacement = 0.125'),
                    layer.replace('strategy = "adaptive"','strategy = "uniform"')
                         .replace("min_levels = 1","min_levels = 0").replace("pixels = 110","pixels = 0")
                         .replace("error = 0.125","error = 0")
                         .replace("        int primvars:","        uniform token subdivisionScheme = \"loop\"\n"
                                  "        int[] creaseIndices = [0,1]\n        int primvars:",1)):
        vector.write_text(invalid)
        command("validate",vector,program=usd,fail=True)
    print("USD vector displacement, linear subdivision, depth, UV, level and crease validation PASS")


def usd_mcp(usd):
    # The service may resolve operator-selected stages once, before the client connects.
    stage = work / "centimetres.usda"
    stage.write_bytes((ROOT / "fixtures/lens-zup-cm.usda").read_bytes())
    source = json.loads(command("snapshot", stage, program=usd))
    assert source["camera"]["focus"] == 3 and abs(source["camera"]["radius"]-.05) < 1e-7
    metal = work / "alloy.usda"
    metal.write_text((work / "studio.usda").read_text().replace("metallic = 0","metallic = 1"))
    with subprocess.Popen([sys.executable, ROOT / "tools/mote_mcp.py", "--scene", stage, "--scene", metal,
                           "--scene", ROOT / "fixtures/swarm.usda", "--scene", work/"reeds.usda"],
                          cwd=work, text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as p:
        try:
            c = Client(p)
            c.send("initialize", dict(protocolVersion="2025-11-25", capabilities={},
                                      clientInfo=dict(name="mote-test", version="1")))
            c.send("notifications/initialized", notify=True)
            assert c.call("info")["origins"] == {
                "centimetres":"usd_snapshot", "alloy":"usd_snapshot", "swarm":"usd_snapshot", "reeds":"usd_snapshot"}
            (work/"reeds.usda").unlink()
            assert c.call("strand",scene="reeds",instance=2,primitive=4)==dict(mesh=1,strand=1,segment=1,id=19,root_uv=[.5,.5])
            job = c.call("render",scene="reeds",spp=8,aovs="geometry",format="raw")["job"]
            assert c.wait(job)["state"]=="complete"
            for fmt in ("rgba","geom"):
                assert c.read(job,fmt)==(work/"reeds-metal"/("frame."+fmt)).read_bytes()
            change = dict(op="add",path="/meshes/1/strands/width_scale",value=1.25)
            rev = c.call("edit",scene="reeds",changes=[change])["revision"]
            assert c.call("inspect",scene="reeds",revision=rev,path=change["path"])["value"]==1.25
            job = c.call("render",scene="reeds",revision=rev,spp=8,format="raw")["job"]
            assert c.wait(job)["state"]=="complete"
            assert c.read(job,"rgba")!=(work/"reeds-metal/frame.rgba").read_bytes()
            swarm = c.call("inspect", scene="swarm", path="/instances")["value"]
            assert [item["mask"] for item in swarm] == [255, 0, 255, 255]
            job = c.call("render", scene="swarm", backend="metal", spp=8, aovs="geometry", format="raw")["job"]
            assert c.wait(job)["state"] == "complete"
            for fmt in ("rgba", "geom"):
                assert c.read(job, fmt) == (work / "swarm-metal" / f"frame.{fmt}").read_bytes()
            stage.unlink()  # Only the temporary test copy. No later stage access should be needed.
            assert c.call("inspect", scene="centimetres")["value"] == source
            material = c.call("inspect", scene="alloy", path="/materials/1")["value"]
            assert material["kind"] == "conductor" and material["alpha"] == .25
            c.call("render", scene=str(metal), error=True)
            for backend in ("cpu", "metal"):
                job = c.call("render", scene="centimetres", backend=backend, aovs="geometry", format="raw")["job"]
                assert c.wait(job)["state"] == "complete"
                for fmt in ("rgba","geom"):
                    direct = work / f"lens-zup-cm-{backend}-160" / f"frame.{fmt}"
                    assert c.read(job, fmt) == direct.read_bytes()
            rev = c.call("edit", scene="centimetres", changes=[
                dict(op="replace",path="/lights/0/emission",value=[0,0,0])])["revision"]
            job = c.call("render", scene="centimetres", revision=rev, format="raw", spp=1)["job"]
            assert c.wait(job)["state"] == "complete"
            rgba = array("f", c.read(job,"rgba"))
            assert all(rgba[i] == (i%4==3) for i in range(len(rgba)))
            assert c.call("inspect", scene="centimetres")["value"] == source
            print("MCP frozen USD, geometry and beauty exact on both backends, edited light PASS")
        finally:
            p.stdin.close()
            assert p.wait(timeout=10) == 0


def controls_test(c, tools):
    # Native public render parameters must be discoverable through both tools.
    native = json.loads(command("schema"))
    schema = c.call("describe")
    assert native["version"] == schema["version"] == 1
    assert native["snapshot"] == schema["snapshot"]
    fields = schema["snapshot"]["properties"]
    assert schema["sequence"] == native["sequence"]
    exposed = tools["mote_sequence"]["inputSchema"]["properties"]
    assert {k:v for k,v in native["sequence"].items() if k!="time"} == {
        k:v for k,v in exposed.items() if k in native["sequence"]}
    clip=fields["animation"]["properties"]
    assert set(clip)==set("start end step fps frame tracks shutter points density density_pair waves".split())
    owners=clip["density_pair"]["properties"]
    assert set(owners)=={"first","second"} and clip["density_pair"]["minProperties"]==1
    for owner in owners.values():
        assert owner["properties"]==clip["density"]["properties"] and owner["required"]==["keys"]
    assert set(fields) == set("version width height camera light lights medium materials meshes instances textures environment animation".split())
    assert fields["lights"]["items"] == fields["light"]
    groups = dict(camera="eye forward right up shift radius focus near_clip far_clip", light="label group kind center u v emission intensity radius direction irradiance angle",
                  environment="width height pixels rotation intensity sampling",
                  medium="extinction albedo g center size rotation absorption scattering emission density temperature boundary second overlap", materials="label group kind color alpha ior glass_scattering absorption maps emission melanin redness cuticle_tilt longitudinal_roughness azimuthal_roughness",
                  textures="width height tiles space wrap filter bias missing",
                  meshes="vertices indices uv_sets normals refinement primitive strands vessel", instances="label group id mesh material transform mask visibility")
    if "openpbr" in native:
        assert native["openpbr"]==schema["openpbr"]==c.call("describe",section="openpbr")["openpbr"]
        groups["materials"]+=" inputs nodes uv_set displacement"
    for name, keys in groups.items():
        assert set(fields[name].get("items", fields[name])["properties"]) == set(keys.split()), name
    assert schema["limits"]["max_pixels"] == 1048576
    assert c.call("describe",section="comparison")["comparison"]==schema["comparison"]==native["comparison"]
    assert tools["mote_compare"]["inputSchema"]["properties"]["region"]==native["comparison"]["region"]
    assert c.call("describe",section="performance")["performance"]==schema["performance"]==native["performance"]
    assert set(schema["performance"]["metal"]["shaders"])=={"libraries","library_ms","pipelines","pipeline_ms"}
    assert "acceleration_wall_ms" in schema["performance"]["metal"]
    assert "acceleration_commands" in schema["performance"]["metal"]
    assert "meshes_reused" in schema["performance"]["metal"]
    assert c.call("describe", section="render")["render"] == schema["render"]
    assert "render" not in c.call("describe", section="snapshot")
    native["render"]["format"]["default"] = "all"  # preserve MCP's original output set
    assert native["render"] == schema["render"]
    for op in ("mote_render", "mote_validate"):
        exposed = tools[op]["inputSchema"]["properties"]
        assert exposed["time"]==schema["sequence"]["time"]
        assert exposed["shutter"]==fields["animation"]["properties"]["shutter"]
        assert {k:v for k,v in exposed.items() if k not in ("scene","revision","preset","scene_size","time","shutter")} == {
            **schema["render"], **schema["render_region"]}
    original = json.loads(STUDIO.read_text())
    assert "snapshot" in tools["mote_inspect"]["inputSchema"]["properties"]["view"]["enum"]
    assert c.snapshot("studio")==STUDIO.read_bytes()
    for invalid_page in (dict(limit=1),dict(path="/camera"),dict(offset=STUDIO.stat().st_size),dict(offset=-1)):
        c.call("inspect",scene="studio",view="snapshot",error=True,**invalid_page)
    c.call("inspect",scene="bad",view="snapshot",error=True)
    assert c.call("inspect", scene="studio")["value"] == original
    resolved = c.call("inspect", scene="studio", view="resolved")["value"]
    assert resolved["camera"] == dict(original["camera"], shift=[0,0], radius=0, focus=0, near_clip=0, far_clip=0)
    assert resolved["instances"][0]["mask"] == 255
    assert resolved["materials"] == [dict(m,emission=[0]*3) if m["kind"]=="diffuse" else m
                                     for m in original["materials"]]
    assert "mask" not in c.call("inspect", scene="studio", path="/instances/0")["value"]
    assert set(c.call("validate", scene="studio", depth=1)["inactive"]) == {"light_sampling", "roulette","min_spp","pilot_spp"}
    page = c.call("inspect", scene="studio", path="/meshes/1/vertices", limit=2)
    assert page["next"] == 2 and page["value"] == original["meshes"][1]["vertices"][:2]
    assert c.call("inspect", scene="studio", path="/meshes/1/vertices", offset=2)["next"] is None
    for path in ("/../x", "/camera/unknown", "/materials/-1", "/instances/01", "/light/emission/3"):
        c.call("inspect", scene="studio", path=path, error=True)
    for invalid in (dict(width=32), dict(width=2048,height=1024), dict(depth=65), dict(roulette=0), dict(min_spp=0), dict(pilot_spp=3),
                    dict(noise_permille=1001),dict(noise_permille=1,spp=8,min_spp=9),
                    dict(filter="unknown"),dict(filter_radius=4001),dict(seed_mode="random"),
                    dict(sampler="other"), dict(hit_order="other"), dict(format="unknown"), dict(light_sampling="other")):
        c.call("render", scene="studio", error=True, **invalid)
        c.call("validate", scene="studio", error=True, **invalid)

    def replace(path, value):
        return dict(op="replace", path=path, value=value)

    def add(path, value):
        return dict(op="add", path=path, value=value)

    def remove(path):
        return dict(op="remove", path=path)

    change = replace("/materials/1/color", [.08,.64,.25])
    for invalid in (replace("/version", 2), remove("/camera/eye"), add("/width", 20), replace("/materials/8", {}),
                    replace("/meshes/0/indices/0", 1000), replace("/light/u", [0,0,1]),
                    add("/instances/0/mask", 256), add("/camera/radius", .2),
                    add("/camera/unknown", 1), dict(op="replace", path="/width"),
                    dict(op="remove", path="/camera", value=1), dict(op="move", path="/camera")):
        c.call("edit", scene="studio", changes=[change, invalid], error=True)
    assert c.call("edit", scene="studio", dry_run=True, changes=[change])["revision"] is None
    assert c.call("info")["revisions"] == []
    changes = [change, add("/camera/radius",.05), add("/camera/focus",3), add("/camera/shift",[.2,-.1]),
               add("/lights",[original["light"]]), remove("/light"), add("/lights/-",json.loads(pair(STUDIO))["lights"][1]),
               replace("/lights/1/emission/0",.25), replace("/instances/1/transform/3/0",.1),
               replace("/meshes/1/vertices/4/1",1.75), add("/medium",dict(extinction=.11,albedo=.65,g=.2))]
    rev = c.call("edit", scene="studio", changes=changes)["revision"]
    assert rev == 1
    expected = json.loads(pair(STUDIO))
    expected["materials"][1]["color"] = [.08,.64,.25]
    expected["camera"].update(radius=.05, focus=3, shift=[.2,-.1])
    expected["lights"][1]["emission"][0] = .25
    expected["instances"][1]["transform"][3][0] = .1
    expected["meshes"][1]["vertices"][4][1] = 1.75
    expected["medium"] = dict(extinction=.11, albedo=.65, g=.2)
    assert c.call("inspect", scene="studio", revision=rev)["value"] == expected
    assert c.call("inspect", scene="studio")["value"] == original
    c.call("validate", scene="bad", revision=rev, error=True)
    source = work / "edited.mote"
    source.write_text(json.dumps(expected))
    start = time.monotonic()
    for backend in ("cpu", "metal"):
        request = dict(width=80, height=60, backend=backend, seed=97, spp=16, aovs="all",
                       filter="tent",filter_radius=900,seed_mode="per_frame",
                       noise_permille=150,min_spp=3,pilot_spp=8,
                       light_sampling="uniform", hit_order="stable", format="raw", depth=5, roulette=2, sampler="independent")
        # Adding a control requires an explicit non-default round trip.
        assert set(request) == set(schema["render"])
        checked = c.call("validate", scene="studio", revision=rev, **request)["settings"]
        submitted = c.call("render", scene="studio", revision=rev, **request)
        if backend == "cpu":
            rev2 = c.call("edit", scene="studio", revision=rev, changes=[add("/instances/1/mask",0)])["revision"]
        result = c.wait(submitted["job"])
        assert result["state"] == "complete" and result["outputs"] == ["geom","rgba","stats"]
        for key, value in request.items():
            assert result[key] == checked[key] == submitted[key] == value
        assert submitted["revision"] == result["revision"] == rev
        out = work / ("direct-"+backend)
        command("render", source, "--output", out, "--backend", backend, "--seed", "97", "--spp", "16",
                "--width", "80", "--height", "60", "--aovs", "all", "--format", "raw",
                "--noise-permille","150","--min-spp","3","--pilot-spp","8",
                "--filter","tent","--filter-radius","900","--seed-mode","per_frame",
                "--light-sampling", "uniform", "--hit-order", "stable", "--depth", "5", "--roulette", "2", "--sampler", "independent")
        direct=json.loads((out/"result.json").read_text())
        performance.verify(result)
        performance.verify(direct)
        if backend=="metal":
            for report in (direct,result):
                assert report["performance"]["metal"]["acceleration_commands"]==2
                assert not report["performance"]["metal"]["meshes_reused"]
                timings=report["performance"]["metal"]["shaders"]
                assert timings["libraries"]==1 and timings["pipelines"]==2
        assert result["sample_stats"] == direct["sample_stats"]
        for fmt in ("geom", "rgba","stats"):
            assert c.read(result["job"], fmt) == (out / ("frame."+fmt)).read_bytes()
        ids = [row[4] for row in struct.iter_unpack("<4f4I", c.read(result["job"], "geom"))]
        assert 2 in ids
        hidden = c.wait(c.call("render", scene="studio", revision=rev2, **request)["job"])
        assert all(row[4]!=2 for row in struct.iter_unpack("<4f4I", c.read(hidden["job"], "geom")))
    assert c.call("info")["revisions"][-1]["parent"] == rev
    assert c.call("inspect", scene="studio", revision=rev2, path="/instances/1/mask")["value"] == 0
    # Rough glass and fog cannot be active together. Atomic removal and rebinding works.
    glass = dict(kind="dielectric", color=[1,1,1], alpha=.06, ior=1.49, absorption=[1,2,3])
    c.call("edit", scene="studio", revision=rev, changes=[replace("/materials/1", glass)], error=True)
    rev3 = c.call("edit", scene="studio", revision=rev, changes=[remove("/medium"), replace("/materials/1",glass)])["revision"]
    assert c.call("inspect", scene="studio", revision=rev3, path="/materials/1")["value"] == glass
    c.call("edit",scene="studio",revision=rev3,error=True,
           changes=[add("/instances/1/visibility",dict(secondary=False))])
    clear = c.call("edit", scene="studio", revision=rev3,
                   changes=[remove("/materials/1/alpha"), remove("/materials/1/absorption"),
                            remove("/camera/radius")])["revision"]
    assert c.call("inspect", scene="studio", revision=clear, path="/materials/1", view="resolved")["value"] == (
        dict(glass, alpha=0, absorption=[0]*3, glass_scattering="single"))
    assert set(c.call("validate", scene="studio", revision=clear)["inactive"]) == {
        "/camera/focus", "/materials/*/color","min_spp","pilot_spp"}
    image = c.wait(c.call("render", scene="studio", revision=rev3, format="images", spp=2)["job"])
    assert "png" in image["outputs"] and "rgba" not in image["outputs"]
    # Readback alone cannot catch an accepted control that never reaches the integrator.
    def pixels(**overrides):
        params = dict(dict(width=80, height=60, spp=16, format="raw"), **overrides)
        job = c.call("render", scene="studio", revision=rev, **params)["job"]
        assert c.wait(job)["state"] == "complete"
        return c.read(job, "rgba")

    baseline = pixels()
    for override in (dict(depth=1), dict(roulette=1), dict(sampler="independent"),
                     dict(filter="tent"), dict(filter_radius=780),
                     dict(light_sampling="uniform"), dict(seed=4294967295), dict(spp=8)):
        assert pixels(**override) != baseline, override
    assert pixels() == baseline
    print("MCP eight individual Metal control changes and exact baseline replay PASS")

    # Cover every mutable v1 record field with an edit and independent readback.
    # The single and plural light forms, and the rough glass and fog examples, are exclusive.
    full = json.loads(STUDIO.read_text())
    full.update(width=64, height=48,
                camera=dict(eye=[1.4,1.2,4.8], forward=[-.28,0,-.96], right=[.48,0,-.14],
                            up=[0,.375,0], shift=[.02,.04], radius=.025, focus=5, near_clip=.125, far_clip=125),
                light=dict(center=[1,4,-.5], u=[.9,0,0], v=[0,0,1], emission=[20,16,12]))
    full["environment"] = dict(width=2,height=1,pixels=[[.1,.25,.4],[3,.2,.1]],
                               rotation=25,intensity=.3,sampling="uniform")
    full["materials"] = [dict(kind="conductor", color=[.9,.8,.6], alpha=.25), dict(glass,glass_scattering="multiple")]
    full["meshes"][0].update(vertices=[[-5,0,4],[5,0,4],[5,0,-3],[-5,0,-3]], indices=[0,1,3,1,2,3])
    full["instances"].reverse()
    full["instances"][0]["id"] = "moving"
    full["instances"][0]["mask"] = 7
    full["instances"][0]["visibility"] = dict(camera=True,shadow=False,secondary=True)
    changes = [replace("/width",64), replace("/height",48),add("/environment",full["environment"])]
    for key in ("camera", "light", "materials", "meshes", "instances"):
        rows = full[key]
        if isinstance(rows, list):
            for i, row in enumerate(rows):
                changes.append(replace(f"/{key}/{i}", row))
        else:
            for prop, value in rows.items():
                action = replace if prop in original[key] else add
                changes.append(action(f"/{key}/{prop}", value))
    weave = runpy.run_path(str(ROOT / "fixtures/weave.py"))["scene"](8)
    refined=dict(meshes=[dict(refinement=dict(levels=2,scheme="loop"))])
    layered={}
    if "openpbr" in native:
        layered.update(materials=[dict(kind="open_pbr_surface",uv_set="UVMap",displacement=dict(value=.01),nodes={
            "paint":dict(op="image",type="color3",inputs=dict(texture=0))},
            inputs=dict(base_color={"node":"paint"},coat_weight=.5))])
    # daylight exercises the other mutually exclusive emitter shapes and
    # the diffuse radiance map independently from the conductor swatch.
    from particles import PRIMITIVES
    from strands import GROUP
    from hair import edited_hair
    from daylight import edited_lights, glowing_material
    daylight = dict(light=edited_lights(),materials=[glowing_material()])
    fibres = dict(meshes=PRIMITIVES+[dict(strands=GROUP)],materials=[edited_hair()])
    # vessels.exercise edits every field, then checks the frozen revisions.
    sounding = runpy.run_path(str(ROOT / "fixtures/sounding.py"))["scene"]()
    # fog.exercise and thermal.test edit and replay local fields. Keep the
    # global-medium test above to exercise omitted bounds as well.
    local = dict(medium=json.loads((ROOT/"fixtures/solstice.mote").read_bytes())["medium"])
    from fog import COLOUR
    local["medium"].update(COLOUR,rotation=[12,-25,18],density={"profile":"wisps","scale":1.5,"storage":"sparse"},
                           temperature=dict(kelvin=3000,strength=.5,base_kelvin=1200,density_range=[0,3]))
    from convex_fog import TETRA
    boundary = dict(medium=dict(overlap="add",boundary=dict(TETRA,mirror="x"),second=dict(center=[0,0,4],size=[1]*3,extinction=.2,albedo=.1,g=.2)))
    labelled = {k:dict(label="Copper", group="Set/West") for k in ("light", "materials", "instances")}
    for key, names in groups.items():
        covered = set()
        for doc in (expected, full, weave, refined, layered, daylight, fibres, sounding, local, boundary, labelled):
            rows = doc.get(key, {})
            covered.update(set().union(*rows) if isinstance(rows, list) else set(rows))
        assert set(names.split()) == covered, (key, set(names.split()) ^ covered)
    for key, sub, row in (("medium","boundary",boundary["medium"]["boundary"]),
                          ("meshes","vessel",sounding["meshes"][0]["vessel"]),
                          ("instances","visibility",full["instances"][0]["visibility"]),
                          ("materials","maps",weave["materials"][0]["maps"] | glowing_material()["maps"]),
                          ("meshes","uv_sets",weave["meshes"][0]["uv_sets"][0]),
                          ("meshes","normals",weave["meshes"][0]["normals"]),
                          ("textures","tiles",weave["textures"][0]["tiles"][0])):
        spec = fields[key].get("items",fields[key])["properties"][sub]
        assert set(spec.get("items", spec)["properties"]) == set(row)
    complete = c.call("edit", scene="studio", changes=changes)["revision"]
    assert c.call("inspect", scene="studio", revision=complete)["value"] == full
    result = c.wait(c.call("render", scene="studio", revision=complete, format="raw")["job"])
    assert (result["width"],result["height"]) == (64,48)
    source.write_text(json.dumps(full))
    direct = work / "full"
    command("render", source, "--output", direct, "--format", "raw")
    data = c.read(result["job"], "rgba")
    assert data == (direct / "frame.rgba").read_bytes() and max(array("f", data)[::4]) > 0
    print("MCP v1 field inventory, edited camera, light, mesh, glass, conductor and bindings PASS")
    changes = [(replace if key in original else add)("/"+key, val) for key,val in weave.items() if key!="version"]
    fabric = c.call("edit", scene="studio", changes=changes)["revision"]
    assert c.call("inspect", scene="studio", revision=fabric)["value"] == weave
    assert "/materials/0/alpha" in c.call("validate", scene="studio", revision=fabric)["inactive"]
    source.write_text(json.dumps(weave))
    films = []
    for backend in ("cpu", "metal"):
        output = work / ("weave-"+backend)
        log = command("render", source, "--output", output, "--backend", backend, "--format", "raw")
        assert ("Metal mapped corners=6 images=3" in log) == (backend=="metal")
        job = c.call("render", scene="studio", revision=fabric, backend=backend, format="raw")["job"]
        status=c.wait(job)
        assert status["state"]=="complete"
        if backend=="metal":
            assert status["performance"]["metal"]["mapped"]==dict(anisotropic=False,glass_footprints=False)
        film = c.read(job,"rgba")
        assert film == (output / "frame.rgba").read_bytes()
        films.append([v for i,v in enumerate(array("f",film)) if i%4!=3])
    err = math.sqrt(sum((a-b)**2 for a,b in zip(*films))/sum(v*v for v in films[0]))
    assert err < .01
    print(f"Weave CPU / Metal relative L2 {err:.9g}, exact CLI vs MCP PASS")
    for path,value in (("/materials/0/maps/uv_set","absent"),("/materials/0/maps/roughness",0),
                       ("/materials/0/maps/normal_y","sideways"),("/materials/0/maps/roughness_channel","alpha"),
                       ("/materials/0/maps/color",3),("/meshes/0/uv_sets/0/indices/1",999),
                       ("/meshes/0/uv_sets/0/name","UVMap"),("/meshes/0/normals/values/1",[0]*3),
                       ("/textures/0/tiles/1/number",1001),("/textures/0/width",7),
                       ("/textures/1/space","srgb"),("/textures/2/tiles/0/pixels/0",[-1]*3)):
        c.call("edit", scene="studio", revision=fabric, changes=[replace(path,value)], error=True)
    for names in (("normal","strength"),("roughness",)):
        c.call("edit", scene="studio", revision=fabric,
               changes=[remove("/materials/0/maps/"+key) for key in names], error=True)
    refined_rev=c.call("edit",scene="studio",changes=[add("/meshes/1/refinement",
                      refined["meshes"][0]["refinement"])])["revision"]
    assert "triangles=98" in c.call("validate",scene="studio",revision=refined_rev)["report"]
    assert c.call("inspect",scene="studio",revision=refined_rev,path="/meshes/1/refinement/levels")["value"]==2
    if layered:
        glaze=c.call("edit",scene="studio",revision=fabric,changes=[replace("/materials",layered["materials"])])["revision"]
        assert c.call("inspect",scene="studio",revision=glaze,path="/materials")["value"]==layered["materials"]
    original_pixels = (work / "weave-metal/frame.rgba").read_bytes()
    for path,value,active in (("/materials/0/maps/uv_set","st",True),("/materials/0/maps/strength",0,True),
                              ("/materials/0/maps/normal_y","negative",True),
                              ("/materials/0/maps/roughness_channel","green",True),
                              ("/textures/0/space","linear",True),("/textures/0/filter","nearest",True),
                              ("/textures/0/bias",6,True),("/meshes/0/uv_sets/0/values/0",[1,1],False),
                              ("/meshes/0/normals/values/0",[.25,0,1],True)):
        edit = c.call("edit",scene="studio",revision=fabric,changes=[replace(path,value)])["revision"]
        job = c.call("render",scene="studio",revision=edit,format="raw")["job"]
        assert c.wait(job)["state"]=="complete"
        assert (c.read(job,"rgba") != original_pixels) == active, path
    reset = c.call("edit",scene="studio",revision=fabric,changes=[remove("/materials/0/maps/uv_set"),
                    remove("/materials/0/maps/roughness_channel"),remove("/materials/0/maps/normal_y"),
                    remove("/textures/0/filter"),remove("/materials/0/maps/strength")])["revision"]
    doc = c.call("inspect",scene="studio",revision=reset,view="resolved")["value"]
    assert doc["textures"][0]["filter"]=="trilinear" and doc["materials"][0]["maps"]["strength"]==1
    assert doc["materials"][0]["maps"]["uv_set"]=="st"
    assert doc["materials"][0]["maps"]["normal_y"]=="positive"
    assert doc["materials"][0]["maps"]["roughness_channel"]=="red"
    assert json.loads(STUDIO.read_text()) == original
    print(f"MCP {len(request)} controls, immutable revisions, masked IDs and edited CPU/Metal bytes PASS "
          f"({1000*(time.monotonic()-start):.1f} ms incl CLI controls)")
    return image["job"],submitted["job"]


def sampling_test():
    def measure(label,backend="metal",limit=32,noise=80,minimum=4,pilot=16):
        dest=work/label
        log=command("render",STUDIO,"--backend",backend,"--spp",str(limit),"--format","all",
                    "--aovs","sampling","--noise-permille",str(noise),"--min-spp",str(minimum),
                    "--pilot-spp",str(pilot),"--output",dest)
        meta=json.loads((dest/"result.json").read_text())["sample_stats"]
        assert not (dest/"frame.geom").exists()
        if (dest/"frame.exr").is_file():
            assert "3 FLOAT + 1 UINT channels PASS" in log and (dest/"frame.sampling.exr").is_file()
        rgba=(dest/"frame.rgba").read_bytes()
        data=(dest/"frame.stats").read_bytes()
        assert len(data)==len(rgba)==160*120*16
        ids=[]
        for (n,y,var,err),(r,g,b,a) in zip(struct.iter_unpack("<I3f",data),struct.iter_unpack("<4f",rgba)):
            assert abs(y-(.2126*r+.7152*g+.0722*b))<.00001 and a==1
            assert var>=0 and math.isclose(err,math.sqrt(var/n),rel_tol=.000001)
            assert (minimum if noise else limit)<=n<=limit
            ids.append(n)
        assert meta==dict(minimum=min(ids),maximum=max(ids),beauty_paths=sum(ids),
                          pilot_paths=len(ids)*pilot if noise and minimum<limit else 0,mean=sum(ids)/len(ids))
        return rgba,ids,data

    for backend in ("metal","cpu"):
        original=(work/backend/"frame.rgba").read_bytes()
        fixed,counts,stats=measure("stats-"+backend,backend,noise=0)
        assert fixed==original and set(counts)=={32}
        assert measure("locked-"+backend,backend,minimum=32)==(fixed,counts,stats)
        image,counts,data=measure("adaptive-"+backend,backend)
        assert set(counts)=={4,8,16,32}
        # Buckets must contain the original, unmodified beauty prefix,
        # even after a pilot selected an intermediate allocation.
        references={32:original}
        for n in (4,8,16):
            references[n]=render(backend+"-prefix-"+str(n),backend=backend,spp=n)
        assert all(image[16*i:16*i+16]==references[n][16*i:16*i+16] for i,n in enumerate(counts))
        if backend=="metal":
            first=image
            assert measure("adaptive-repeat")== (image,counts,data)
            assert all(a<=b for a,b in zip(counts,measure("tighter",noise=30)[1]))
            assert measure("other-pilot",pilot=9)[1]!=counts
            assert min(measure("other-min",minimum=7)[1])==7
        else:
            compare(image,first,"Adaptive CPU / Metal",studio=False)
    # The first two beauty samples give the sample variance (a-b)^2 / 2.
    one,_,_=measure("stats-one",limit=1,noise=0)
    two,_,stats=measure("stats-two",limit=2,noise=0)
    for a,b,(_,_,variance,_) in zip(struct.iter_unpack("<4f",one),struct.iter_unpack("<4f",two),
                                     struct.iter_unpack("<I3f",stats)):
        half=sum(w*(x-y) for w,x,y in zip((.2126,.7152,.0722),a,b))
        assert abs(variance-2*half**2)<1.e-6
    # Non-multiple of the SIMD width and at least two compacted dispatches.
    # Compare every selected pixel to its unmodified full-film prefix.
    width,height=513,513
    packed=work/"queue"
    common=("--width",str(width),"--height",str(height),"--format","raw")
    log=command("render",STUDIO,*common,"--spp","33","--noise-permille","100",
                "--min-spp","16","--pilot-spp","4","--aovs","sampling","--output",packed)
    assert "Metal adaptive work queue 263169 pixels" in log
    queue=(packed/"frame.rgba").read_bytes()
    records=list(struct.iter_unpack("<I3f",(packed/"frame.stats").read_bytes()))
    assert len(records)==width*height and {r[0] for r in records}=={16,32,33}
    refs={}
    for n in (16,32,33):
        target=work/("reference-"+str(n))
        command("render",STUDIO,*common,"--output",target,"--spp",str(n))
        refs[n]=(target/"frame.rgba").read_bytes()
    assert all(queue[i*16:i*16+16]==refs[r[0]][i*16:i*16+16] for i,r in enumerate(records))
    print("Sampling stats, compacted tail, exact prefixes, minimum, pilot, monotone limits, variance and replay PASS")


def dome_test(usd):
    from dome import compose
    doc=json.loads(STUDIO.read_text())
    del doc["light"]
    doc["environment"]=dict(width=1,height=1,pixels=[[.4,.55,.8]],intensity=1.5)
    source=work/"dome.mote"
    source.write_text(json.dumps(doc))
    compare(render("native-dome",scene=source),render("usd-dome",program=usd,scene=ROOT/"fixtures/dome.usda"),
            "Constant dome / OpenUSD",studio=False)
    image=work/"metal/frame.exr"
    if not image.is_file():
        return
    stage=compose(work,image)
    decoded=json.loads(command("environment",image))
    data=json.loads(command("snapshot",stage,program=usd))
    assert "lights" not in data
    actual=data["environment"]
    assert actual["intensity"]==1.5 and abs(abs(actual["rotation"])-180)<.0001
    assert actual["width"]==160 and actual["height"]==120
    for a,b in zip(actual["pixels"],decoded["pixels"]):
        for i,tint in enumerate((.4,.55,.8)):
            assert abs(a[i]-b[i]*tint)<1.e-6
    source.write_text(json.dumps(data))
    direct=render("usd-hdr",program=usd,scene=stage)
    assert direct==render("baked-hdr",scene=source)
    compare(render("usd-hdr-cpu",backend="cpu",program=usd,scene=stage),direct,"EXR dome CPU / Metal",studio=False)
    original=stage.read_text()
    for before,after in (("sky.exr","missing.exr"),('"latlong"','"angular"'),('upAxis = "Y"','upAxis = "Z"')):
        stage.write_text(original.replace(before,after))
        command("validate",stage,program=usd,fail=True)
    print("USD dome tint, orientation, exposure, snapshot, input refusal PASS")


def environment_test():
    doc=json.loads(STUDIO.read_text())
    del doc["light"]
    sky=dict(width=4,height=2,pixels=[[.25,.5,1],[6,3,1],[.25,.5,1],[.1,.5,.8]]+[[.1,.1,.1]]*4)
    doc["environment"]=sky
    path=work/"sky.mote"
    path.write_text(json.dumps(doc))
    metal=render("sky",scene=path,aovs=True)
    cpu=render("sky-cpu",backend="cpu",scene=path,aovs=True)
    compare(cpu,metal,"Sky CPU / Metal",studio=False)
    # Enabling auxiliary files must never change even one sample. Stress
    # separate processes with the same sky and alternating output selections.
    for i in range(8):
        dest=work/f"sky-check-{i}"
        log=command("render",path,"--output",dest,"--format","raw","--aovs",
                    ("none","geometry","sampling","all")[i%4])
        assert "Metal sampling statistics buffers=" in log
        assert (dest/"frame.rgba").read_bytes()==metal
    print("Eight exact sky repeats with optional outputs PASS")
    assert (work/"sky/frame.geom").read_bytes()==(work/"passes-metal/frame.geom").read_bytes()
    assert max(array("f",metal))>1
    for v in (dict(width=0),dict(width=5),dict(pixels=[[-1,0,0]]*8),dict(intensity=-.1),
              dict(height=1.5),dict(rotation=361),dict(sampling="broken"),dict(unknown=0)):
        path.write_text(json.dumps(dict(doc,environment=dict(sky,**v))))
        command("validate",path,fail=True)
    path.write_text(json.dumps(dict(doc,environment=dict(sky,intensity=0))))
    black=render("black-sky",spp=1,scene=path)
    assert all(v==0 for i,v in enumerate(array("f",black)) if i%4!=3)
    command("environment",work/"sky/frame.png",fail=True)
    args=[]
    exr=work/"sky/frame.exr"
    if exr.is_file():
        command("environment",work/"sky/frame.geometry.exr",fail=True)
        frozen=json.loads(command("environment",exr))
        assert (frozen["width"],frozen["height"])==(160,120)
        assert [v for rgb in frozen["pixels"] for v in rgb]==[
            struct.unpack("e",struct.pack("e",v))[0] for i,v in enumerate(array("f",metal)) if i%4!=3]
        args=["--environment",exr]
    with subprocess.Popen([sys.executable,ROOT/"tools/mote_mcp.py",*args],
                          cwd=work,text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        try:
            c=Client(proc)
            c.send("initialize",dict(protocolVersion="2025-11-25",capabilities={},clientInfo=dict(name="sky-test",version="1")))
            c.send("notifications/initialized",notify=True)

            def request(rev,backend="metal"):
                job=c.call("render",scene="studio",revision=rev,backend=backend,format="raw")["job"]
                assert c.wait(job)["state"]=="complete"
                return c.read(job,"rgba")

            rev=c.call("edit",scene="studio",changes=[dict(op="remove",path="/light"),
                       dict(op="add",path="/environment",value=sky)])["revision"]
            assert c.call("inspect",scene="studio",revision=rev,path="/environment",view="resolved")["value"]==dict(
                sky,sampling="luminance",rotation=0,intensity=1)
            assert request(rev)==metal and request(rev,"cpu")==cpu
            for prop,val in (("rotation",90),("intensity",.25),("sampling","bsdf"),("sampling","uniform")):
                change=dict(op="add",path="/environment/"+prop,value=val)
                modified=c.call("edit",scene="studio",revision=rev,changes=[change])["revision"]
                path.write_text(json.dumps(dict(doc,environment=dict(sky,**{prop:val}))))
                changed=request(modified)
                assert changed!=metal and changed==render("sky-"+prop+str(val),scene=path)
            if args:
                assert c.call("info")["environments"]==["frame"]
                exr.unlink()
                op=dict(op="replace",path="/environment",environment="frame")
                for bad in (dict(op,path="/camera"),dict(op,value={}),dict(op,environment="absent")):
                    c.call("edit",scene="studio",revision=rev,changes=[bad],error=True)
                changed=c.call("edit",scene="studio",revision=rev,changes=[op])["revision"]
                path.write_text(json.dumps(dict(doc,environment=frozen)))
                assert request(changed)==render("sky-frozen",scene=path)
                print("EXR RGB half readback, operator freeze and map replacement PASS")
            assert request(rev)==metal
            print("Environment MCP CPU, Metal, rotation, sampler, intensity and replay PASS")
        finally:
            proc.stdin.close()
            assert proc.wait(timeout=10)==0


def hit_order_test():
    # Exact triangle duplicates within and across instances give multiple
    # equal-distance candidates. The camera sees only their interiors.
    doc = json.loads(STUDIO.read_bytes())
    doc["meshes"] = [dict(vertices=[[-20,-12,0],[20,-12,0],[0,25,0]],indices=[0,1,2]*8)]
    doc["instances"] = [dict(mesh=0,material=i%2) for i in range(8)]
    doc["width"],doc["height"] = 32,24
    source = work/"ties.mote"
    source.write_text(json.dumps(doc))
    assert json.loads(command("schema"))["render"]["hit_order"]["default"] == "fast"
    command("validate",source,"--hit-order","invalid",fail=True)
    for backend in ("metal","cpu"):
        for n,mode in enumerate(("geometry","all","geometry")*(30 if "--stress" in sys.argv else 2)):
            dest = work/f"ties-{backend}-{n}"
            log = command("render",source,"--output",dest,"--format","raw","--aovs",mode,
                          "--backend",backend,"--spp","8","--hit-order","stable")
            assert ("Mote Metal stable hit order" in log) == (backend=="metal")
            ids = {v[4:] for v in struct.iter_unpack("<4f4I",(dest/"frame.geom").read_bytes())}
            assert ids == {(1,1,1,0)}, ids
            rgb = (dest/"frame.rgba").read_bytes()
            if not n:
                first = rgb
            elif mode=="geometry":
                assert rgb==first, (backend,mode,n)
    print("Metal and CPU stable order for 64 coincident triangles PASS")


def glass_controls():
    path = "/materials/1/glass_scattering"
    material = dict(kind="dielectric", color=[1]*3, ior=1.5, alpha=.7)
    source = work/"crystal.mote"
    scene = json.loads(STUDIO.read_bytes())
    scene["materials"][1] = material
    source.write_text(json.dumps(scene))
    with subprocess.Popen([sys.executable,ROOT/"tools/mote_mcp.py","--scene",source],
                          cwd=work,text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        try:
            c = Client(proc)
            c.send("initialize",dict(protocolVersion="2025-11-25",capabilities={},
                                     clientInfo=dict(name="glass",version="1")))
            c.send("notifications/initialized",notify=True)
            spec = c.call("describe",section="snapshot")["snapshot"]["properties"]["materials"]["items"]
            control = spec["properties"]["glass_scattering"]
            assert control["enum"] == ["single","multiple","nested"] and control["default"] == "single"
            def edit(key, value, fail=False, revision=0, op="add"):
                return c.call("edit",scene="crystal",revision=revision,error=fail,
                              changes=[dict(op=op,path=key,value=value)])
            for bad_mode in ("many",1,None):
                edit(path,bad_mode,True)
            edit("/materials/0/glass_scattering","multiple",True)
            assert c.call("inspect",scene="crystal",revision=0,path=path,view="resolved")["value"] == "single"
            assert edit(path,"multiple")["revision"] == 1
            assert c.call("inspect",scene="crystal",revision=1,path=path)["value"] == "multiple"
            assert edit(path,"single")["revision"] == 2
            for rev in (0,1):
                assert edit("/materials/1/alpha",0,revision=rev,op="replace")["revision"] == rev+3
            assert path in c.call("validate",scene="crystal",revision=4)["inactive"]
            source.unlink()
            for backend in ("cpu","metal"):
                def film(revision):
                    opts=dict(width=48,height=36,spp=32,hit_order="stable",format="raw",aovs="geometry")
                    job=c.call("render",scene="crystal",revision=revision,backend=backend,**opts)["job"]
                    assert c.wait(job,timeout=30)["state"]=="complete"
                    return c.read(job,"rgba"),c.read(job,"geom")
                first,second=film(0),film(1)
                assert first[0]!=second[0] and first[1]==second[1] and second==film(1)
                assert first==film(2) and film(3)==film(4)
        finally:
            proc.stdin.close()
            assert proc.wait(timeout=10)==0
    print("MCP glass scattering, invalid edits, polished limit and stable replay PASS")


def mcp():
    with subprocess.Popen([sys.executable, ROOT / "tools/mote_mcp.py", "--scene", STUDIO, "--scene", bad],
                          cwd=work, text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as p:
        try:
            c = Client(p)
            c.send("tools/list", error=-32600)
            hello = c.send("initialize", dict(protocolVersion="2025-11-25", capabilities={},
                                              clientInfo=dict(name="mote-test", version="1")))
            assert hello["protocolVersion"] == "2025-11-25" and "tools" in hello["capabilities"]
            c.send("notifications/initialized", notify=True)
            assert c.send("ping") == {}
            tools = {t["name"]:t for t in c.send("tools/list")["tools"]}
            available = (ROOT/"build/mote-render-usd").is_file() or (ROOT/"build/portable/Mote.app/Contents/MacOS/mote-render-usd").is_file()
            assert tools["mote_contact_sheet"]["inputSchema"]["properties"]["page"]==c.call("describe",section="contact_sheet")["contact_sheet"]["page"]
            movie = c.call("describe",section="export_movie")["export_movie"]
            assert tools["mote_export_movie"]["inputSchema"]["properties"] == {"job":tools["mote_export_sequence"]["inputSchema"]["properties"]["job"],**movie}
            assert len(tools) == 21+int("mote_materialx" in tools)
            assert {"mote_export_scene","mote_export_file"} <= tools.keys()
            export = c.call("describe",section="export_scene")["export_scene"]
            expected = json.loads(command("schema"))["export_scene"]
            assert expected["format"]["enum"] == ["glb","gltf","obj","ply","stl"] and expected["format"]["default"] == "glb"
            if available:
                expected.update(json.loads(command("schema"))["usd_export_options"])
                expected["format"].update(default="usda", enum=["usda","usdc","usdz","glb","gltf","obj","ply","stl"])
            assert export == expected
            assert ("mote_materialx" in tools) == ("openpbr=1" in command("info") and (ROOT/"build/pbr/env/bin/python").is_file())
            images_only,small=controls_test(c, tools)
            if "--controls" in sys.argv:
                print("CLI and MCP control coverage PASS")
                return
            assert "mote_finish" not in tools
            assert "finish" not in c.call("describe")
            assert "mote_import_scene" not in tools
            assert c.call("describe",section="import_scene")["import_scene"]==json.loads(command("schema"))["import_scene"]
            c.send("tools/call", {"name": "unknown"}, error=-32602)
            assert c.call("info")["scenes"] == ["studio", "bad"]
            assert c.call("validate", scene="studio")["valid"]
            c.call("validate", scene="bad", error=True)
            for invalid in (dict(scene="missing"), dict(scene="studio", spp=True), dict(scene="studio", aovs=True),
                            dict(scene="studio", output="out"), dict(scene="bad")):
                c.call("render", error=True, **invalid)
            comparison=[]
            for backend in ("metal", "cpu"):
                start = time.monotonic()
                job = c.call("render", scene="studio", backend=backend, aovs="geometry")["job"]
                result = c.wait(job)
                elapsed = 1000*(time.monotonic()-start)
                assert result["state"] == "complete" and result["completed"] == result["spp"] == 32
                assert result["backend"] == backend and result["seed"] == 42
                assert (result["width"], result["height"]) == (160, 120)
                assert {"png", "rgba", "geom"} <= set(result["outputs"]) and result["aovs"] == "geometry"
                assert ("exr" in result["outputs"]) == ("geometry.exr" in result["outputs"])
                for fmt in result["outputs"]:
                    assert c.read(job, fmt) == (work / ("passes-"+backend) / ("frame." + fmt)).read_bytes()
                print(f"MCP {backend} submit through completion {elapsed:.3f} ms, native {result['render_ms']} ms, "
                      f"exact {result['outputs']} PASS")
                assert c.call("cancel", job=job)["state"] == "complete"
                comparison.append(job)
            a,b=comparison
            assert c.call("compare",reference=a,candidate=a)["different_pixels"]==0
            for extra in ({},{"region":[30,20,80,50]}):
                flags=["--region",*map(str,extra["region"])] if extra else []
                report=c.call("compare",reference=a,candidate=b,**extra)
                assert report==json.loads(command("compare",work/"passes-metal",work/"passes-cpu",*flags))
                assert report["relative_l2"]<.01
            for invalid in (dict(region=[1,1,160,120]),dict(region=[-1,0,2,2]),dict(region=[1,2]),
                            dict(region=[0,1,0,2]),dict(path="frame.rgba")):
                c.call("compare",reference=a,candidate=b,error=True,**invalid)
            c.call("compare",reference=a,candidate=32,error=True)
            for target in (images_only,small):
                c.call("compare",reference=a,candidate=target,error=True)
            print("MCP comparison, matching CLI metrics, regional readback and invalid targets PASS")
            job = c.call("render", scene="studio", aovs="sampling", noise_permille=80)["job"]
            measured = c.wait(job)
            assert measured["state"]=="complete" and "stats" in measured["outputs"]
            assert ("sampling.exr" in measured["outputs"])==("exr" in measured["outputs"])
            for fmt in measured["outputs"]:
                assert c.read(job,fmt)==(work/"adaptive-metal"/("frame."+fmt)).read_bytes()
            print("MCP sampling outputs and metadata PASS")
            job = c.call("render", scene="studio", spp=65536)["job"]
            status = c.wait(job, progress=True)
            assert 0 < status["completed"] < 65536
            c.call("render", scene="studio", error=True)
            assert c.call("cancel", job=job)["state"] == "cancelled"
            assert c.call("status", job=job)["state"] == "cancelled"
            c.call("compare",reference=a,candidate=job,error=True)
            c.call("output", job=job, format="rgba", error=True)
            print(f"MCP observed {status['completed']} spp, cancellation and stale output rejection PASS")
            # EOF also closes an active render.
            c.call("render", scene="studio", spp=65536)
        finally:
            p.stdin.close()
            assert p.wait(timeout=10) == 0


with tempfile.TemporaryDirectory(dir=ROOT / "build") as folder:
    work = Path(folder)
    if "--controls" in sys.argv:
        bad = work / "bad.mote"
        bad.write_text("{}")
        mcp()
        sys.exit(0)
    if "--facets" in sys.argv or len(sys.argv)==1:
        glass_controls()
        if "--facets" in sys.argv:
            sys.exit(0)
    if "--movie" in sys.argv or len(sys.argv)==1:
        import movie
        movie.test(work,command)
        if "--movie" in sys.argv:
            sys.exit(0)
    if "--outline" in sys.argv or len(sys.argv)==1:
        outline_test()
        if "--outline" in sys.argv:
            sys.exit(0)
    if "--image-sequence" in sys.argv:
        import image_sequence
        image_sequence.test(work,command)
        sys.exit(0)
    if "--queue" in sys.argv:
        import animation
        animation.test(work,command)
        sys.exit(0)
    if "--usdz" in sys.argv or "--usd" in sys.argv:
        import usdz
        usdz.exercise(work/"packages")
        if "--usdz" in sys.argv:
            sys.exit(0)
    if "--large-obj" in sys.argv or len(sys.argv)==1:
        import wavefront
        wavefront.exercise(work/"wavefront",command)
        if "--large-obj" in sys.argv:
            sys.exit(0)
    if "--mesh-export" in sys.argv or len(sys.argv)==1:
        import mesh_export
        mesh_export.exercise(work/"mesh-export",command)
        if "--mesh-export" in sys.argv:
            sys.exit(0)
    if "--obj-export" in sys.argv or len(sys.argv)==1:
        import obj_export
        obj_export.exercise(work/"obj-export",command)
        if "--obj-export" in sys.argv:
            sys.exit(0)
    if "--gltf-export" in sys.argv or len(sys.argv)==1:
        import gltf_export
        gltf_export.exercise(work/"gltf-export",command)
        if "--gltf-export" in sys.argv:
            sys.exit(0)
    if "--polygons" in sys.argv or len(sys.argv)==1:
        import polygon_import
        polygon_import.exercise(work/"polygons",command)
        if "--polygons" in sys.argv:
            sys.exit(0)
    if "--vdb" in sys.argv:
        import vdb_import
        vdb_import.test(work,command)
        import vdb_motion
        vdb_motion.test(work,command)
        import vdb_faces
        vdb_faces.test(work,command)
        sys.exit(0)
    if "--alembic" in sys.argv:
        import alembic_import
        alembic_import.exercise(work,command)
        sys.exit(0)
    if "--hair" in sys.argv:
        import hair
        hair.test(work,command)
        sys.exit(0)
    if "--strands" in sys.argv:
        import strands
        strands.test(work,command)
        sys.exit(0)
    if "--usd" not in sys.argv:
        if "--region" in sys.argv or len(sys.argv) == 1:
            from regions import exercise
            exercise(work,command)
            if "--region" in sys.argv:
                sys.exit(0)
        if "--fbx" in sys.argv or len(sys.argv) == 1:
            from native_fbx import exercise
            exercise(work,command)
            if "--fbx" in sys.argv:
                sys.exit(0)
        if "--thermal" in sys.argv or len(sys.argv) == 1:
            import thermal
            thermal.test(work,command)
            if "--thermal" in sys.argv:
                sys.exit(0)
        if "--fog-velocity" in sys.argv or len(sys.argv) == 1:
            import fog_velocity
            fog_velocity.test(work,command)
            if "--fog-velocity" in sys.argv:
                sys.exit(0)
        if "--fog-motion" in sys.argv or len(sys.argv) == 1:
            import fog_motion
            fog_motion.test(work,command)
            if "--fog-motion" in sys.argv:
                sys.exit(0)
        if "--fog-pair" in sys.argv or len(sys.argv) == 1:
            import fog_pair
            fog_pair.test(work,command)
            if "--fog-pair" in sys.argv:
                sys.exit(0)
        if "--fog-boundary" in sys.argv or len(sys.argv) == 1:
            import convex_fog
            convex_fog.test(work,command)
            if "--fog-boundary" in sys.argv:
                sys.exit(0)
        if "--fog" in sys.argv or len(sys.argv) == 1:
            from fog import exercise
            exercise(work,command)
            if "--fog" in sys.argv:
                sys.exit(0)
        if "--waves" in sys.argv or len(sys.argv) == 1:
            from waves import exercise
            exercise(work,command)
            if "--waves" in sys.argv:
                sys.exit(0)
        if "--vessel" in sys.argv or len(sys.argv) == 1:
            from vessels import exercise
            exercise(work,command)
            if "--vessel" in sys.argv:
                sys.exit(0)
        if "--interiors" in sys.argv or len(sys.argv) == 1:
            from interiors import exercise
            exercise(work,command)
            if "--interiors" in sys.argv:
                sys.exit(0)
        if "--daylight" in sys.argv or len(sys.argv) == 1:
            from daylight import exercise
            exercise(work,command)
            if "--daylight" in sys.argv:
                sys.exit(0)
        if "--hits" in sys.argv or len(sys.argv) == 1:
            hit_order_test()
            if "--hits" in sys.argv:
                sys.exit(0)
        if "--packed" in sys.argv or len(sys.argv) == 1:
            packed_test()
            clip_mcp_test()
            if "--packed" in sys.argv:
                geometry_test()
                sys.exit(0)
        if "--finish" in sys.argv:
            from finishing import exercise
            exercise(work,command,ROOT,STUDIO)
            sys.exit(0)
        if "--exchange" in sys.argv:
            from scene_exchange import exercise
            exercise(work,command)
            sys.exit(0)
        if "--presets" in sys.argv or len(sys.argv) == 1:
            from presets import exercise as presets_test
            presets_test(work,command)
            if "--presets" in sys.argv:
                sys.exit(0)
        from studio_import import exercise as studio_tests
        studio_tests(work,command)
        if "--studio" in sys.argv:
            sys.exit(0)
        from model_import import exercise as model_tests
        model_tests(work,command)
        if "--models" in sys.argv:
            sys.exit(0)
        performance.exercise(work,command)
        if "--performance" in sys.argv:
            sys.exit(0)
    if "--minify" in sys.argv:
        minification_test()
        sys.exit(0)
    if "--usd" not in sys.argv:
        if "openpbr=1" in command("info"):
            from stock import exercise as stock_tests
            stock_tests(work,command)
            if "--stock" in sys.argv:
                sys.exit(0)
            from footprints import exercise as footprint_tests
            footprint_tests(work,command)
            if "--footprints" in sys.argv:
                sys.exit(0)
            from token_looks import exercise as token_tests
            token_tests(work,command)
            if "--tokens" in sys.argv:
                sys.exit(0)
        from visibility import exercise as visibility_tests
        visibility_tests(work,command,"openpbr=1" in command("info"))
        if "--visibility" in sys.argv:
            sys.exit(0)
        from refinement import editions, exercise as detail_tests
        if "openpbr=1" in command("info"):
            editions(work,command)
        detail_tests(work,command,"openpbr=1" in command("info"))
        if "--detail" in sys.argv:
            sys.exit(0)
    if "--pbr" in sys.argv or ("--usd" not in sys.argv and "openpbr=1" in command("info")):
        from pbr_cases import exercise
        exercise(work,Client,command)
        if "--pbr" in sys.argv:
            sys.exit(0)
    bad = work / "bad.mote"
    assert "metalRT=1" in command("info")
    assert "meshes=2 instances=2" in command("validate", STUDIO)
    gpu = render("metal")
    multi = work / "two.mote"
    multi.write_text(pair(STUDIO))
    two = render("two", scene=multi)
    assert sum(array("f", two)[2::4]) > 1.2*sum(array("f", gpu)[2::4])
    if "--usd" in sys.argv:
        import usd_export
        export_folder = work / "usd-export"
        export_folder.mkdir()
        usd_export.test(export_folder, usd_export.USD)
        usd_export.agent(export_folder, STUDIO)
        import usd_animation
        motion_folder = work/"usd-animation"
        motion_folder.mkdir()
        usd_animation.test(motion_folder,usd_export.USD)
        usd_animation.agent(motion_folder)
        stage = render("usd", program=ROOT / "build/mote-render-usd", scene=ROOT / "fixtures/studio.usda")
        compare(gpu, stage, "Snapshot / OpenUSD")
        pair_usd = render("usd-pair", program=ROOT / "build/mote-render-usd", scene=ROOT / "fixtures/two-lights.usda")
        compare(two, pair_usd, "Two lights / OpenUSD", studio=False)
        # A separate native description catches wrong USD tenth-unit conversions,
        # projection signs and accidental loss of depth of field.
        import point_usd
        usd = ROOT / "build/mote-render-usd"
        point_usd.test(work, ROOT / "fixtures/swarm.usda", usd, command, render, compare)
        lens = work / "camera.mote"
        shot = json.loads(STUDIO.read_text())
        shot["camera"].update(shift=[.25, -.125], radius=.05, focus=3)
        lens.write_text(json.dumps(shot))
        compare(render("lens-native", scene=lens),
                render("lens-usd", program=usd, scene=ROOT / "fixtures/lens.usda", aovs=True),
                "Thin lens / OpenUSD", studio=False)
        (work / "studio.usda").write_bytes((ROOT / "fixtures/studio.usda").read_bytes())
        stage = ROOT / "fixtures/primvars.usda"
        packed = json.loads(command("snapshot", stage, program=usd))
        floor = packed["meshes"][0]
        uv = {x["name"]:x for x in floor["uv_sets"]}
        assert uv["st"]["indices"] == [0,1,2,0,4,3]
        assert uv["UVMap"]["indices"] == floor["normals"]["indices"] == [0,1,2,0,2,3]
        baked = work / "primvars.mote"
        baked.write_text(json.dumps(packed))
        flat = render("primvars", program=usd, scene=stage)
        assert flat != gpu and flat == render("primvars-baked",scene=baked)
        dome_test(usd)
        stage_units(usd)
        usd_mcp(usd)
        if "openpbr=1" in command("info",program=usd):
            enamel_test(usd)
        print_network(usd)
        text = (ROOT / "fixtures/lens.usda").read_text()
        for before, after in [("focusDistance = 3", "focusDistance = 0"),
                              ("fStop = 1.5", "fStop = -1"),
                              ("horizontalAperture = 1.68", "horizontalAperture = -1")]:
            stage = work / "invalid.usda"
            stage.write_text(text.replace(before, after))
            command("validate", stage, program=usd, fail=True)
    else:
        cpu = render("cpu", backend="cpu")
        compare(cpu, gpu, "CLI CPU / Metal")
        compare(render("two-cpu", backend="cpu", scene=multi), two, "Two lights CPU / Metal", studio=False)
        glass = work / "glass.mote"
        shape = json.loads(STUDIO.read_text())
        shape["materials"][1] = dict(kind="dielectric", color=[1]*3, ior=1.5)
        glass.write_text(json.dumps(shape))
        clear = array("f", render("clear", scene=glass))
        shape["materials"][1]["absorption"] = [4, 2, 0]
        glass.write_text(json.dumps(shape))
        tinted = render("glass", scene=glass)
        compare(render("glass-cpu", backend="cpu", scene=glass), tinted, "Glass CPU / Metal", studio=False)
        rgb = array("f", tinted)
        assert sum(rgb[::4]) < sum(clear[::4]) and sum(rgb[1::4]) < sum(clear[1::4])
        assert rgb[2::4] == clear[2::4]  # blue traverses the material without absorption
        shape["meshes"][1]["indices"][0:2] = [1, 0]  # one flipped face
        glass.write_text(json.dumps(shape))
        command("validate", glass, fail=True)
        assert gpu == render("repeat")
        assert gpu == render("passes-metal", aovs=True)
        assert cpu == render("passes-cpu", backend="cpu", aovs=True)
        sampling_test()
        environment_test()
        geometry_test()
        minification_test()
        png_inputs(work)
        bad_inputs()
        import deformation
        deformation.test(work, command)
        import analytic_points
        analytic_points.test(work, command)
        import strands
        strands.test(work, command)
        import hair
        hair.test(work, command)
        import particles
        particles.test(work, command)
        import exposure
        exposure.test(work, command)
        import animation
        animation.test(work, command)
        mcp()
        print("CLI and MCP PASS")
