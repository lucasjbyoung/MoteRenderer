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


def agent(folder,source):
    grid = folder / "grid.mote"
    value = json.loads(source.read_bytes())
    value["instances"] *= 100
    grid.write_text(json.dumps(value))
    with subprocess.Popen([sys.executable,ROOT/"tools/mote_mcp.py","--scene",source,"--scene",grid,
                           "--scene",folder/"mapped.mote"],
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
            expected["format"].update(default="usda", enum=["usda","usdc","glb","gltf","obj","ply","stl"])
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
    for kind in ("usda","usdc"):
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
    (dest/plan["files"][1]).unlink()
    invoke("snapshot",stage,program=reader,fail=True)
    assert not list(folder.glob(".mote-usd-*"))
    print("Pose, shared placements, loss consent, no clobber, moved PNGs and missing maps PASS")


def independent(folder):
    """Read the displaced copy via the isolated stock Blender exchange path."""
    expected = json.loads(STUDIO.read_bytes())
    copies = []
    for suffix in ("usda", "usdc"):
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
    assert copies[0] == copies[1]
    print("Blender", report["blender"], "placement count, camera eye, area light and both encodings PASS")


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
