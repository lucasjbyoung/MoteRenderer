"""Independent GLB framing, PNG samples, native replay and MCP publication."""
import base64
import json
from pathlib import Path
import struct
import subprocess
import sys
import time
import zlib

from mcp_client import Client
from usd_export import CLI, ROOT, STUDIO, film


def read(path):
    if path.suffix == ".glb":
        source = path.read_bytes()
        tag, version, size, length, chunk = struct.unpack_from("<4s4I", source)
        assert (tag,version,size,chunk) == (b"glTF",2,len(source),0x4e4f534a)
        assert length % 4 == 0
        doc = json.loads(source[20:20+length])
        remaining, kind = struct.unpack_from("<I4s", source,20+length)
        data = source[28+length:]
        assert kind == b"BIN\0" and len(data) == remaining and remaining%4 == 0
        assert "uri" not in doc["buffers"][0]
    else:
        doc = json.loads(path.read_bytes())
        assert doc["buffers"][0]["uri"] == "Scene.bin"
        data = (path.parent/"Scene.bin").read_bytes()
    assert doc["asset"]["version"] == "2.0"
    assert 0 <= len(data)-doc["buffers"][0]["byteLength"] <= 3
    assert doc["scenes"][0]["nodes"] == list(range(len(doc["nodes"])))
    spans = []
    for item in doc["bufferViews"]:
        start = item["byteOffset"]
        end = start+item["byteLength"]
        assert start%4 == 0 and 0 <= start < end <= len(data)
        spans.append(data[start:end])
    arrays = []
    for a in doc["accessors"]:
        count = dict(SCALAR=1,VEC2=2,VEC3=3)[a["type"]]*a["count"]
        arrays.append(struct.unpack(f"<{count}"+{5125:"I",5126:"f"}[a["componentType"]],spans[a["bufferView"]]))
    images = []
    for i,item in enumerate(doc.get("images",[])):
        if path.suffix == ".glb":
            assert item["mimeType"] == "image/png"
            image = spans[item["bufferView"]]
        else:
            assert item["uri"] == f"Map_{i}.png"
            image = (path.parent/item["uri"]).read_bytes()
        assert image[:8] == b"\x89PNG\r\n\x1a\n" and image[37:41] == b"IDAT"
        images.append(zlib.decompress(image[41:41+int.from_bytes(image[33:37],"big")]))
    return doc,arrays,images


def chart():
    result = json.loads(STUDIO.read_bytes())
    result["camera"].update(near_clip=.125,far_clip=22)
    result["instances"].append(dict(mesh=1,material=1,
        transform=[[-.5,0,0],[0,.5,0],[0,0,.5],[1.125,.125,.25]]))
    result["meshes"][0].update(
        normals=dict(values=[[0,1,0],[0,2,0]],indices=[0,0,0,1,0,0]),
        uv_sets=[dict(name="paper",values=[[0,0],[1,0],[1,1],[0,1],[.5,.25]],indices=[0,1,2,0,4,3])])
    result["textures"] = [dict(width=2,height=2,space=space,wrap="clamp",filter="nearest",
        tiles=[dict(number=1001,pixels=pixels)]) for space,pixels in [
        ("srgb",[[1,0,0],[0,1,0],[0,0,1],[1,1,1]]),
        ("raw",[[1,.25,.75]]*4)]]
    result["materials"][0] = dict(kind="conductor",color=[.25,.5,1],alpha=.25,
        maps=dict(uv_set="paper",color=0,normal=1,normal_y="negative",strength=.75,
                  roughness=1,roughness_channel="blue"))
    return result


def transfer(folder,source,expected):
    large = folder/"many.mote"
    value = chart()
    value["instances"] *= 160
    large.write_text(json.dumps(value))
    with subprocess.Popen([sys.executable,ROOT/"tools/mote_mcp.py","--scene",source,
                           "--scene",ROOT/"fixtures/motion.mote","--scene",large],stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE,cwd=folder,text=True) as proc:
        try:
            c = Client(proc)
            c.send("initialize",dict(protocolVersion="2025-11-25",capabilities={},
                                     clientInfo=dict(name="gltf-export",version="1")))
            c.send("notifications/initialized",notify=True)
            formats = c.call("describe",section="export_scene")["export_scene"]["format"]
            assert {"glb","gltf"} <= set(formats["enum"])
            for wrong in [dict(format="fbx"),dict(format="glb",output="abc"),dict(format="gltf",time=1),
                          dict(format="glb",dry_run=False),dict(format="glb",allow_lossy=1)]:
                c.call("export_scene",scene="chart",error=True,**wrong)
            assert c.call("export_scene",scene="motion",format="glb",time=12.5)["time"] == 12.5
            for kind,reference in expected.items():
                args = dict(scene="chart",format=kind)
                plan = c.call("export_scene",**args)
                assert not plan["ready"] and plan["dry_run"] and "export" not in plan
                out = c.call("export_scene",**args,allow_lossy=True,dry_run=False)
                assert out["files"] == list(reference) and out["revision"] == 0
                assert out["bytes"] == sum(map(len,reference.values()))
                for i,name in enumerate(out["files"]):
                    result = bytearray()
                    while True:
                        page = c.call("export_file",export=out["export"],file=i,offset=len(result))
                        assert page["name"] == name and page["offset"] == len(result)
                        result.extend(base64.b64decode(page["base64"],validate=True))
                        if page["next"] is None:
                            break
                        assert page["next"] == len(result)
                    assert result == reference[name]
                c.call("export_file",export=out["export"],file=len(reference),error=True)
            big = c.call("export_scene",scene="many",format="glb",allow_lossy=True,dry_run=False)
            assert big["bytes"] > 48*1024
            payload = bytearray()
            while True:
                page = c.call("export_file",export=big["export"],file=0,offset=len(payload))
                payload.extend(base64.b64decode(page["base64"],validate=True))
                if page["next"] is None:
                    break
                assert len(payload) == page["next"]
            assert len(payload) == big["bytes"]
            saved = folder/"many.glb"
            saved.write_bytes(payload)
            doc,_,_ = read(saved)
            assert len(doc["nodes"]) == 481 and len(doc["meshes"]) == 2
            rev = c.call("edit",scene="chart",changes=[
                dict(op="replace",path="/materials/0/color",value=[.125,1,0])])["revision"]
            changed = c.call("export_scene",scene="chart",format="glb",allow_lossy=True,dry_run=False,revision=rev)
            assert changed["revision"] == rev
            page = c.call("export_file",export=changed["export"],file=0)
            saved = folder/"revision.glb"
            saved.write_bytes(base64.b64decode(page["base64"]))
            doc,_,_ = read(saved)
            assert doc["materials"][0]["pbrMetallicRoughness"]["baseColorFactor"] == [.125,1,0,1]
        finally:
            proc.stdin.close()
            assert proc.wait(timeout=10) == 0


def exercise(folder,command):
    folder.mkdir()
    source = folder/"chart.mote"
    shot = chart()
    source.write_text(json.dumps(shot))
    expected = {}
    def export(path,*args,**options):
        return json.loads(command("export-scene",path,*args,**options) or "{}")
    assert export(source)["format"] == "glb"
    for invalid in [("--format","bad"),("--format","glb","--format","gltf"),("--allow-lossy","--allow-lossy"),
                    ("--time","NaN"),("--time",1),("--output","")]:
        export(source,*map(str,invalid),fail=True)
    control = film(folder,"original",STUDIO)
    for kind in ("glb","gltf"):
        flag = ("--format",kind)
        target = folder/"New copy"
        plan = export(source,*flag)
        assert not plan["allow_lossy"] and not plan["ready"] and plan["dry_run"] and plan["losses"]
        assert plan["maps"]==3 and plan["vertices"]==11 and plan["instances"]==3 and plan["meshes"]==2
        assert any("8-bit" in item for item in plan["losses"])
        export(source,*flag,"--output",target,fail=True)
        assert not target.exists()
        save = (*flag,"--allow-lossy","--output",target)
        start = time.perf_counter()
        done = export(source,*save)
        elapsed = (time.perf_counter()-start)*1000
        assert done == dict(plan,allow_lossy=True,dry_run=False,ready=True)
        export(source,*save,fail=True)
        moved = target.rename(folder/("Moved "+kind))
        target.symlink_to(folder/"missing")
        export(source,*save,fail=True)
        assert target.is_symlink()
        target.unlink()
        files = {name:(moved/name).read_bytes() for name in done["files"]}
        expected[kind] = files
        assert set(files) == {p.name for p in moved.iterdir()}
        assert len(files) == (1 if kind=="glb" else 5)
        doc,arrays,images = read(moved/("Scene."+kind))
        assert images[0] == bytes([0,0,0,255,255,255,255,0,255,0,0,0,255,0])
        assert images[1] == bytes([0,255,191,191,255,191,191]*2)
        assert images[2] == bytes([0,255,191,255,255,191,255]*2)
        assert doc["nodes"][2]["matrix"][0] == -.5
        assert [n["mesh"] for n in doc["nodes"][:-1]] == [0,1,1]
        assert doc["cameras"][0]["perspective"]["zfar"] == 22
        first = doc["meshes"][0]["primitives"][0]
        assert arrays[first["indices"]] == (0,1,2,3,4,5)
        assert arrays[first["attributes"]["TEXCOORD_0"]] == (0,1,1,1,1,0,0,1,.5,.75,0,0)
        assert arrays[first["attributes"]["NORMAL"]] == (0,1,0)*6
        surface = doc["materials"][0]
        assert surface["normalTexture"] == dict(index=1,scale=.75)
        pbr = surface["pbrMetallicRoughness"]
        assert pbr["metallicFactor"]==pbr["roughnessFactor"]==1
        assert pbr["baseColorFactor"] == [.25,.5,1,1] and pbr["metallicRoughnessTexture"] == {"index":2}
        assert all(s["wrapS"]==s["wrapT"]==33071 and s["minFilter"]==9728 for s in doc["samplers"])
        export(source,*save)
        assert files == {name:(target/name).read_bytes() for name in files}
        target.rename(folder/("Replay "+kind))
        print(f"Mapped {kind} {elapsed:.2f} ms {sum(map(len,files.values()))} bytes")
        export(STUDIO,*save)
        stage = target.rename(folder/("Studio "+kind))/("Scene."+kind)
        copy = json.loads(command("import-gltf",stage,"--view","camera","--shading","native"))
        # Only restore the deliberately omitted rig and render resolution.
        copy.pop("lights")
        copy.update(light=json.loads(STUDIO.read_bytes())["light"],width=160,height=120)
        frozen = folder/(kind+".mote")
        frozen.write_text(json.dumps(copy))
        assert control == film(folder,"reopen-"+kind,frozen), kind
    transfer(folder,source,expected)
    bad = folder/"blocked.mote"
    shot["instances"][0]["transform"] = [[1,.5,0],[0,1,0],[0,0,1],[0,0,0]]
    bad.write_text(json.dumps(shot))
    assert any("shear" in loss for loss in export(bad)["blocked"])
    export(bad,"--allow-lossy","--output",folder/"bad",fail=True)
    assert not (folder/"bad").exists() and not list(folder.glob(".mote-export-*"))
    print("Static glTF and GLB, strict plans, PNG channels, exact Studio Metal and MCP files PASS")
