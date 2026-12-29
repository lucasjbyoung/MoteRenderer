"""Static USD interchange from immutable, evaluated Mote scenes."""
import argparse
import base64
import json
import math
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import time
import struct
from zipfile import ZIP_STORED, ZipFile

from mcp_client import Client

ROOT = Path(__file__).resolve().parents[1]
USD = ROOT / "build/mote-render-usd"
CLI = ROOT / "build/mote-render"
STUDIO = ROOT / "fixtures/studio.mote"


def invoke(*args, program=USD, fail=False):
    result = subprocess.run([program, *args], capture_output=True, timeout=60)
    if fail:
        assert result.returncode == 1 and not result.stdout, result.stderr
        return
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def film(folder, name, source):
    dest = folder / name
    subprocess.run([CLI, "render", source, "--backend", "metal", "--spp", "8", "--seed", "42",
                    "--aovs", "geometry", "--format", "all", "--output", dest],
                   check=True, timeout=60, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    return tuple((dest / ("frame." + ext)).read_bytes() for ext in ("rgba","geom"))


def package_files(path, maps=0):
    # Independent ZIP reader, local offsets and CRCs. Do not unpack any paths.
    with ZipFile(path) as archive, path.open("rb") as raw:
        names = archive.namelist()
        assert names[0]=="Scene.usdc" and len(names)==1+maps==len(set(names))
        assert all(name.startswith("texture_") and name.endswith(".png") for name in names[1:])
        assert archive.testzip() is None and path.stat().st_size<=128*1024**2
        for entry in archive.infolist():
            assert entry.compress_type==ZIP_STORED and not (entry.flag_bits & 1)
            raw.seek(entry.header_offset+26)
            name,extra = struct.unpack("<HH",raw.read(4))
            start = entry.header_offset+30+name+extra
            assert start%64==0
            raw.seek(start)
            assert raw.read(entry.file_size)==archive.read(entry)
        assert archive.read(names[0]).startswith(b"PXR-USDC")
        return {name:archive.read(name) for name in names}


def roundtrip(folder, reader, model, kind):
    name = model.stem + "-" + kind
    target = folder / ("Export " + name)
    start = time.monotonic()
    plan = invoke("export-scene", model, "--format", kind, "--output", target, program=reader)
    elapsed = (time.monotonic()-start)*1000
    assert plan["ready"] and not plan["dry_run"] and not plan["losses"]
    moved = folder / ("Moved " + name)
    target.rename(moved)
    stage = moved / plan["files"][0]
    assert stage.suffix == "."+kind
    if kind=="usdz":
        assert [stage]==list(moved.iterdir()) and plan["maps"]==0
        assert package_files(stage)["Scene.usdc"]==(folder/("Moved "+model.stem+"-usdc")/"Scene.usdc").read_bytes()
    else:
        assert stage.read_bytes().startswith(b"PXR-USDC" if kind=="usdc" else b"#usda")
    subprocess.run([ROOT/"build/sdk/local/bin/usdchecker", stage], check=True, stdout=subprocess.PIPE)
    saved = invoke("snapshot", stage, program=reader)
    doc = json.loads(model.read_bytes())
    assert (doc["width"],doc["height"]) == (saved["width"],saved["height"])
    assert len(saved["instances"]) == len(doc["instances"])
    assert saved["meshes"][1]["indices"] == doc["meshes"][1]["indices"]
    if model.stem=="clay":
        assert saved["camera"] == doc["camera"]
    if model.stem=="mirror":
        assert plan["meshes"] == 2 and plan["instances"] == 3
        assert saved["instances"][2]["transform"][0][0] == -.5
        assert saved["instances"][2]["visibility"]["shadow"] is False
        assert saved["camera"]["shift"] == [.125,-.25]
    frozen = folder / (name + ".mote")
    frozen.write_text(json.dumps(saved))
    a, g = film(folder,name+"-source",model)
    b, h = film(folder,name+"-reopen",frozen)
    assert a == b, name
    if model.stem!="mirror":
        assert g == h, name
    else:
        # The reader expands internal references into independent mesh/material slots.
        # Depth and normals must still agree across every pixel.
        assert len(g)==len(h) and all(g[i:i+16]==h[i:i+16] for i in range(0,len(g),32))
    print(f"{name} {elapsed:.2f} ms, {stage.stat().st_size} bytes, linear RGBA exact")


def package_limits(folder,reader,base):
    # One binary root leaves 511 map slots. Each index is distinct even
    # when the RGB samples match. Exercise the last allowed member on disk.
    for count in (511,512):
        scene = dict(base)
        scene["textures"] = [base["textures"][0]]*count
        scene["materials"] = [dict(base["materials"][0],maps=dict(color=i,uv_set="UVMap")) for i in range(count)]
        scene["instances"] = [dict(base["instances"][0],material=i) for i in range(count)]
        source = folder/f"maps{count}.mote"
        source.write_text(json.dumps(scene))
        args = ("export-scene",source,"--format","usdz","--allow-lossy")
        report = invoke(*args,program=reader)
        assert report["maps"]==count and report["ready"]==(count==511)
        output = folder/f"maps{count}"
        invoke(*args,"--output",output,program=reader,fail=count>511)
        if count==511:
            single, = output.iterdir()
            assert len(package_files(single,511))==512
        else:
            assert any("511" in reason for reason in report["blocked"]) and not output.exists()
    print("USDZ member limit, alignment and rejected overflow PASS")


def agent(folder,source):
    grid = folder / "grid.mote"
    value = json.loads(source.read_bytes())
    value["instances"] *= 100
    grid.write_text(json.dumps(value))
    with subprocess.Popen([sys.executable,ROOT/"tools/mote_mcp.py","--scene",source,"--scene",grid,
                           "--scene",folder/"mapped.mote","--scene",folder/"maps511.mote"],
                          stdin=subprocess.PIPE,stdout=subprocess.PIPE,cwd=folder,text=True) as proc:
        try:
            c = Client(proc)
            c.send("initialize",dict(protocolVersion="2025-11-25",capabilities={},
                                     clientInfo=dict(name="usd-export",version="1")))
            c.send("notifications/initialized",notify=True)
            tools = {tool["name"] for tool in c.send("tools/list")["tools"]}
            assert {"mote_export_scene","mote_export_file"} <= tools
            schema = c.call("describe",section="export_scene")["export_scene"]
            expected = invoke("schema",program=CLI)["export_scene"]
            expected.update(invoke("schema",program=CLI)["usd_export_options"])
            expected["format"].update(default="usda", enum=["usda","usdc","usdz","glb","gltf","obj","ply","stl"])
            assert schema == expected
            plan = c.call("export_scene",scene=source.stem)
            assert plan["dry_run"] and plan["ready"] and not plan["allow_lossy"]
            assert plan["format"]=="usda" and "export" not in plan
            c.call("export_file",export=1,file=0,error=True)
            for wrong in (dict(revision=32),dict(time=.5),dict(format="fbx"),dict(output="forbidden"),dict(allow_lossy=1)):
                c.call("export_scene",scene=source.stem,error=True,**wrong)
            change = dict(op="replace", path="/materials/1/color",value=[.01,.6,.75])
            rev = c.call("edit",scene=source.stem,changes=[change])["revision"]
            result = c.call("export_scene",scene=source.stem,revision=rev,format="usdc",dry_run=False)
            assert result["export"] == 1 and result["revision"]==rev and not result["dry_run"]
            c.call("export_file",export=1,file=1,error=True)
            c.call("export_file",export=1,file=0,offset=result["bytes"],error=True)
            data = bytearray()
            while True:
                page = c.call("export_file",export=1,file=0,offset=len(data))
                assert page["name"]=="Scene.usdc" and page["size"]==result["bytes"]
                data.extend(base64.b64decode(page["base64"],validate=True))
                if page["next"] is None:
                    break
                assert page["next"]==len(data)
            out = folder/"Agent.usdc"
            out.write_bytes(data)
            assert invoke("snapshot",out)["materials"][1]["color"][2] == .75
            assert c.call("inspect",scene=source.stem,path=change["path"])["value"] != change["value"]
            large = c.call("export_scene", scene="grid", dry_run=False)
            page = c.call("export_file", export=large["export"], file=0)
            data = bytearray(base64.b64decode(page["base64"], validate=True))
            assert page["next"] is not None
            while page["next"] is not None:
                assert page["next"] == len(data)
                page = c.call("export_file", export=large["export"], file=0, offset=page["next"])
                data.extend(base64.b64decode(page["base64"], validate=True))
            assert len(data) == large["bytes"]
            out = folder/"Grid.usda"
            out.write_bytes(data)
            assert len(invoke("snapshot",out)["instances"]) == len(value["instances"])
            plan = c.call("export_scene", scene="mapped")
            assert not plan["ready"] and plan["losses"] and len(plan["files"]) == 4
            c.call("export_scene", scene="mapped", dry_run=False, error=True)
            maps = c.call("export_scene", scene="mapped", dry_run=False, allow_lossy=True)
            assert maps["files"] == plan["files"] and maps["export"] == 3
            dest = folder / "Agent maps"
            dest.mkdir()
            for index, name in enumerate(maps["files"]):
                page = c.call("export_file", export=maps["export"], file=index)
                assert page["next"] is None and page["name"] == name
                (dest/name).write_bytes(base64.b64decode(page["base64"], validate=True))
            assert len(invoke("snapshot", dest/maps["files"][0])["textures"]) == 3
            pkg = dict(scene="mapped",format="usdz")
            assert not c.call("export_scene",**pkg)["ready"]
            c.call("export_scene",**pkg,dry_run=False,error=True)
            result = c.call("export_scene",**pkg,dry_run=False,allow_lossy=True)
            assert result["files"]==["Scene.usdz"] and result["maps"]==3
            c.call("export_file",export=result["export"],file=1,error=True)
            page = c.call("export_file",export=result["export"],file=0)
            assert page["next"] is None and page["size"]==result["bytes"]
            path = folder/"agent.usdz"
            path.write_bytes(base64.b64decode(page["base64"],validate=True))
            assert package_files(path,3)==package_files(folder/"Relocated print.usdz",3)
            large = c.call("export_scene",scene="maps511",format="usdz",allow_lossy=True,dry_run=False)
            data = bytearray()
            while True:
                part = c.call("export_file",export=large["export"],file=0,offset=len(data))
                assert part["name"]=="Scene.usdz" and part["offset"]==len(data)
                data.extend(base64.b64decode(part["base64"],validate=True))
                if part["next"] is None:
                    break
                assert part["next"]==len(data)
            assert len(data)==large["bytes"] and part["offset"]>0
            path.write_bytes(data)
            assert package_files(path,511)==package_files(folder/"maps511/Scene.usdz",511)
            print("MCP export discovery, defaults, revision, paged layer and mapped retrieval PASS")
        finally:
            proc.stdin.close()
            proc.wait(timeout=15)


def test(folder, reader):
    value = json.loads(STUDIO.read_bytes())
    value.update(width=192,height=144)
    value["camera"].update(shift=[.125,-.25],near_clip=.125,far_clip=22)
    value["instances"].append(dict(mesh=1,material=1,visibility=dict(shadow=False),
        transform=[[-.5,0,0],[0,.5,0],[0,0,.5],[1.125,.125,.25]]))
    mirror = folder/"mirror.mote"
    mirror.write_text(json.dumps(value))
    # The USD camera uses 42/100, a different Float32 value from a .42 literal.
    # Preserve both through the equivalent 50 mm camera and compare depth exactly.
    clay = folder/"clay.mote"
    clay.write_text(json.dumps(invoke("snapshot",ROOT/"fixtures/studio.usda",program=reader)))
    for kind in ("usda","usdc","usdz"):
        for model in (STUDIO,clay,mirror):
            roundtrip(folder,reader,model,kind)
    for flags in (["--format","usd"], ["--format","usdc","--format","usda"],
                  ["--time","0"], ["--output",folder]):
        invoke("export-scene",STUDIO,*flags,program=reader,fail=True)
    source = ROOT/"fixtures/motion.mote"
    target = folder/"pose"
    plan = invoke("export-scene",source,"--time","2.5","--output",target,program=reader)
    assert plan["time"]==2.5
    pose = invoke("snapshot",target/"Scene.usda",program=reader)
    frame = invoke("evaluate",source,"--time","2.5",program=CLI)
    assert all(math.isclose(a,b,abs_tol=1e-6) for a,b in zip(
        sum(pose["instances"][1]["transform"],[]),sum(frame["instances"][1]["transform"],[])))
    before = (target/"Scene.usda").read_bytes()
    invoke("export-scene",STUDIO,"--output",target,program=reader,fail=True)
    assert before == (target/"Scene.usda").read_bytes()
    value["instances"][2]["mask"]=0
    mirror.write_text(json.dumps(value))
    plan = invoke("export-scene",mirror,program=reader)
    assert plan["losses"] and not plan["ready"] and not plan["blocked"]
    target = folder/"approved"
    invoke("export-scene",mirror,"--output",target,program=reader,fail=True)
    assert not target.exists()
    plan = invoke("export-scene",mirror,"--output",target,"--allow-lossy",program=reader)
    assert plan["allow_lossy"] and plan["ready"] and plan["instances"]==2
    reeds = ROOT/"fixtures/reeds.mote"
    assert invoke("export-scene",reeds,"--allow-lossy",program=reader)["blocked"]
    invoke("export-scene",reeds,"--allow-lossy","--output",folder/"bad",program=reader,fail=True)
    assert not (folder/"bad").exists()
    original = runpy.run_path(str(ROOT/"fixtures/print_tile.py"))["generate"](folder)
    before = invoke("snapshot",original,program=reader)
    source = folder/"mapped.mote"
    source.write_text(json.dumps(before))
    plan = invoke("export-scene",source,"--output",folder/"print","--allow-lossy",program=reader)
    assert plan["losses"] and len(plan["files"])==4
    dest = folder/"Map copy"
    (folder/"print").rename(dest)
    stage = dest/"Scene.usda"
    after = invoke("snapshot",stage,program=reader)
    assert before["meshes"] == after["meshes"] and before["materials"] == after["materials"]
    assert len(after["textures"]) == 3
    for x,y in zip(before["textures"],after["textures"]):
        delta = max(abs(a-b) for a,b in zip(sum(x["tiles"][0]["pixels"],[]),sum(y["tiles"][0]["pixels"],[])))
        assert delta <= .5/255+1e-7, delta
    args = ("export-scene",source,"--format","usdz")
    preflight = invoke(*args,program=reader)
    assert not preflight["ready"] and preflight["maps"]==3 and preflight["files"]==["Scene.usdz"]
    packed = folder/"packed"
    invoke(*args,"--output",packed,program=reader,fail=True)
    assert not packed.exists()
    result = invoke(*args,"--output",packed,"--allow-lossy",program=reader)
    assert result["ready"] and result["files"]==preflight["files"] and result["losses"]==plan["losses"]
    package, = packed.iterdir()
    moved = package.rename(folder/"Relocated print.usdz")
    members = package_files(moved,3)
    for image in plan["files"][1:]:
        assert members[image]==(dest/image).read_bytes()
    subprocess.run([ROOT/"build/sdk/local/bin/usdchecker",moved],check=True,stdout=subprocess.PIPE)
    (dest/plan["files"][1]).unlink()
    invoke("snapshot",stage,program=reader,fail=True)
    assert invoke("snapshot",moved,program=reader)==after
    # A single package must also preserve animation and maps together.
    # Key the untextured accent and compare to the independent loose files.
    moving = folder/"colours.mote"
    accent = before["materials"][1]["color"]
    keys = [dict(time=1,value=accent),dict(time=25,value=[.9,.2,.5])]
    clip = dict(start=1,end=25,tracks=[dict(path="/materials/1/color",keys=keys)])
    moving.write_text(json.dumps(dict(before,animation=clip)))
    for fmt in ("usdc","usdz"):
        result = invoke("export-scene",moving,"--animated","--allow-lossy","--format",fmt,
                        "--output",folder/("colours-"+fmt),program=reader)
        assert result["animation"]["keys"]==2 and result["maps"]==3 and result["losses"]
    moving.unlink()
    path = folder/"colours-usdz/Scene.usdz"
    assert package_files(path,3)=={file.name:file.read_bytes() for file in (folder/"colours-usdc").iterdir()}
    assert invoke("snapshot",path,program=reader)==after
    package_limits(folder,reader,before)
    assert not list(folder.glob(".mote-export-*"))
    print("Pose, shared placements, loss consent, no clobber, moved PNGs and missing maps PASS")


def independent(folder):
    """Read the displaced copy via the isolated stock Blender exchange path."""
    expected = json.loads(STUDIO.read_bytes())
    copies = []
    for suffix in ("usda", "usdc", "usdz"):
        stage = folder / ("Moved mirror-" + suffix) / ("Scene." + suffix)
        imported = invoke("import-scene", stage, "--report", program=CLI)
        report = imported["report"]
        assert report["meshes"] == 3 and report["triangles"] == 14
        assert report["discarded"] == 0 and len(report["materials"]) == 2
        camera, = (v["camera"] for v in report["views"] if v["name"] == "Camera")
        light, = report["source_lights"]
        # Different up axes pass through Blender's single-precision rotation.
        for a, b in [(camera["eye"], expected["camera"]["eye"])] + [
                (light[key], value) for key, value in expected["light"].items()]:
            assert len(a) == len(b) and max(abs(x-y) for x,y in zip(a,b)) < 2e-6
        copies.append(imported["snapshot"])
    assert copies[0] == copies[1] == copies[2]
    print("Blender", report["blender"], "placement count, camera eye, area light and all three encodings PASS")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("helper", nargs="?", type=Path, default=USD)
    parser.add_argument("--blender", action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(dir=ROOT/"build",prefix="USD export ") as name:
        folder = Path(name)
        test(folder, args.helper.resolve())
        if args.blender:
            independent(folder)
        agent(folder,STUDIO)
