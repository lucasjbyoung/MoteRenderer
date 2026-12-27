"""Incremental OBJ, independent packed corner checks and a frozen MCP scene."""
import base64
import json
import math
import os
from pathlib import Path
import runpy
import struct
import subprocess
import sys
import zipfile
import zlib

from mcp_client import Client

ROOT = Path(__file__).resolve().parents[1]


def expand(field, width=1):
    data = zlib.decompress(base64.b64decode(field["zlib"], validate=True))
    assert len(data) == field["count"]*width*4
    if width > 1:
        return list(struct.iter_unpack("<"+"f"*width, data))
    assert field["delta"]
    previous = 0
    result = []
    for (delta,) in struct.iter_unpack("<I", data):
        previous = (previous+delta) & 0xffffffff
        result.append(previous)
    return result


def exercise(work, command):
    work.mkdir()
    case = work/"Corners.obj"
    # Cross a read boundary within an index, a continuation and a comment.
    head = b"\xef\xbb\xbfv 0 0 0\r\nv 1 0 0\nv 0 1 0\nv 0 0 1\nvn 1 0 0\nvt 0 0\nvt 1 0\nvt 0 1\ns 7\n"
    text = b"g A\nf -4/1/1 -3/2/1 \\\r\n -2/3/1 # corner\ng B\nf 1/3 4/2 2/1\ns 8\nf 1/2 3/3 4/1"
    case.write_bytes(head+text)
    plain = json.loads(command("import-obj", case))
    for offset in (10, 22, 23, 34):
        gap = 256*1024-len(head)-offset
        case.write_bytes(head+b"#\n"*(gap//2)+b"\n"*(gap % 2)+text)
        assert json.loads(command("import-obj", case)) == plain
    # Force packing by triangle count alone. Independently decode the original
    # two groups, covering explicit normals, smoothing across parts and a crease.
    case.write_bytes(head+text+b"\ng C\ns off\n"+b"f 1 2 3\n"*65534)
    packed = json.loads(command("import-obj", case, "--report"))
    assert packed["report"]["packed"] and packed["report"]["triangles"] == 65537
    for a,b in zip(plain["meshes"], packed["snapshot"]["meshes"][:2], strict=True):
        assert expand(b["indices"]) == a["indices"]
        assert expand(b["vertices"],3) == list(map(tuple,a["vertices"]))
        for p,q,width in [(a["normals"],b["normals"],3),(a["uv_sets"][0],b["uv_sets"][0],2)]:
            values = expand(q["values"],width)
            corners = [values[i] for i in expand(q["indices"])]
            assert len(corners) == len(p["indices"])
            assert all(math.dist(v,p["values"][i]) < 4e-8 for v,i in zip(corners,p["indices"]))
    n = packed["snapshot"]["meshes"][1]["normals"]
    normals = expand(n["values"],3)
    ix = expand(n["indices"])
    assert math.dist(normals[ix[0]], (0,2**-.5,2**-.5)) < 4e-8
    assert normals[ix[3]] == (1,0,0)
    case.write_bytes(b"v 0 0 0\nv 1 1 0\nv 0 1 0\nv 1 0 0\nv 1 0 0.1\n"
                     b"f 1 2 3 4\nf 1 2 3 5\nf 1 2 2\nf 1 2 3\n")
    report = json.loads(command("import-obj",case,"--report"))["report"]
    assert report["skipped_polygons"] == report["discarded_triangles"] == report["warped_quads"] == 1
    assert report["triangles"] == 3
    for suffix in (b"\0", b"#"*65537, b"f 1 2 \\", b"f 1 2 8", b"f 1 2 3/2", b"v 0 0 nan"):
        case.write_bytes(head+text+b"\n"+suffix)
        command("import-obj",case,fail=True)
    with case.open("wb") as out:
        out.truncate(1024**3+1)
    command("import-obj",case,fail=True)

    path = runpy.run_path(str(ROOT/"fixtures/ripple.py"))["write"](work)
    assert path.stat().st_size > 32*1024*1024
    base = json.loads(command("import-obj",path,"--report"))
    r = base["report"]
    assert r["reader"] == "OBJ" and r["source_bytes"] == path.stat().st_size
    assert r["packed"] and r["polygons"] == 327680 and r["triangles"] == 655360
    assert r["dimensions_m"]["height"] == 1.2 and r["materials"] == ["Ochre","Jade"]
    assert r["dependencies"] == ["Ripple.mtl"] and not (r["discarded_triangles"] or r["skipped_polygons"])
    options = dict(units="cm",up_axis="z",normals="flat",colour_space="srgb",textures="ignore",view="front")
    flags = [word for k,v in options.items() for word in ("--"+k.replace("_","-"),v)]
    change = json.loads(command("import-obj",path,"--report",*flags))
    assert change["report"]["settings"] == options
    assert change["report"]["dimensions_m"]["depth"] == .012
    assert all("normals" not in mesh for mesh in change["snapshot"]["meshes"])

    def film(source,label):
        target = work/label
        command("render",source,"--backend","metal","--spp","8","--seed","42","--width","96",
                "--height","60","--format","all","--aovs","geometry","--output",target)
        return tuple((target/("frame."+ext)).read_bytes() for ext in ("rgba","geom"))

    reference = film(path,"original")
    for label,doc in (("base",base),("change",change)):
        saved = work/(label+".mote")
        saved.write_text(json.dumps(doc["snapshot"]))
        result = film(saved,label)
        if label == "base":
            assert result == reference
        else:
            assert result[0] != reference[0]
    # OBJ leaves framing to the reader. Keep the original rig fixed when
    # testing the exported geometry, independent of the fitted camera.
    target = work/"exported"
    plan = json.loads(command("export-scene",work/"base.mote","--format","obj",
                              "--allow-lossy","--output",target))
    assert plan["triangles"]==r["triangles"] and plan["materials"]==2 and plan["instances"]==2
    back = json.loads(command("import-obj",target.rename(work/"moved")/"Scene.obj"))
    original = base["snapshot"]
    for old,new in zip(original["meshes"],back["meshes"],strict=True):
        assert expand(old["vertices"],3)==expand(new["vertices"],3)
        assert old["indices"]==new["indices"] and old["uv_sets"]==new["uv_sets"]
        assert old["normals"]["indices"]==new["normals"]["indices"]
        # Unit-vector renormalisation and rounding to binary32 may each
        # contribute half a float epsilon in Euclidean norm.
        before,after = [expand(m["normals"]["values"],3) for m in (old,new)]
        assert max(math.dist(a,b) for a,b in zip(before,after,strict=True)) <= 2**-23
    back.update(camera=original["camera"],lights=original["lights"])
    restored = work/"restored.mote"
    restored.write_text(json.dumps(back))
    replay = film(restored,"reimport")
    assert replay[1]==reference[1] and replay==film(restored,"repeated")
    assert json.loads(subprocess.check_output([sys.executable,ROOT/"tools/mcp_config.py",
                      "json","--scene",path]))["mcpServers"]["mote"]["args"][-1] == str(path)
    folder = work/"launcher"
    with zipfile.ZipFile(ROOT/"mcp/Mote-Scene.mcpb") as bundle:
        bundle.extractall(folder)
    config = json.loads((folder/"manifest.json").read_bytes())["server"]["mcp_config"]
    launch = [config["command"]]+[s.replace("${__dirname}",str(folder))
              .replace("${user_config.checkout}",str(ROOT)).replace("${user_config.scene}",str(path))
              for s in config["args"]]
    with subprocess.Popen(launch,cwd=work,env=dict(os.environ,BLENDER="/unavailable"),
                          text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        try:
            c = Client(proc)
            c.send("initialize",dict(protocolVersion="2025-11-25",capabilities={},
                                     clientInfo=dict(name="wavefront",version="1")))
            c.send("notifications/initialized",notify=True)
            assert c.call("info")["origins"] == dict(Ripple="obj_snapshot")
            path.unlink()
            path.with_suffix(".mtl").unlink()
            preview = c.call("import_obj",scene="Ripple",dry_run=True)
            assert preview["revision"] is None and preview["report"] == r
            c.call("import_obj",scene="Ripple",normals="invalid",error=True)
            edit = c.call("import_obj",scene="Ripple",**options)
            assert edit["revision"] == 1 and edit["report"] == change["report"]
            for rev,expected in [(0,reference),(1,result)]:
                job = c.call("render",scene="Ripple",revision=rev,width=96,height=60,backend="metal",
                             spp=8,seed=42,format="all",aovs="geometry")["job"]
                assert c.wait(job)["state"] == "complete"
                assert (c.read(job,"rgba"),c.read(job,"geom")) == expected
        finally:
            proc.stdin.close()
            proc.wait(timeout=10)
    print("Streaming OBJ, packed corners, Ripple, scene launcher and frozen MCP renders PASS")
