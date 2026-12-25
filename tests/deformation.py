"""Pinhole projection of a shearing surface, subframe geometry and MCP replay."""
import copy
import json
import math
from pathlib import Path
import struct
import subprocess
import sys

from mcp_client import Client

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT/"fixtures/pennant.mote"


def test(work, command):
    source = json.loads(SOURCE.read_bytes())
    half = json.loads(command("evaluate",SOURCE,"--time","2.5"))["meshes"][0]
    assert math.dist(half["vertices"][2],[1.17,1,0]) < 1.e-10
    assert math.dist(half["normals"]["values"][0],[1/math.sqrt(10),0,3/math.sqrt(10)]) < 1.e-10
    edited = work/"edited-pennant.mote"
    for index, field, bad in ((0,"value",[[0,0,1]]), (1,"value",[[0,0,0]]), (1,"value",[[0,0,-1]]),
                              (0,"path","/meshes/0/indices"), (1,"path","/meshes/0/normals/indices")):
        doc = copy.deepcopy(source)
        track = doc["animation"]["tracks"][index]
        (track if field=="path" else track["keys"][-1])[field] = bad
        edited.write_text(json.dumps(doc))
        command("validate",edited,fail=True)
    held = copy.deepcopy(source)
    held["animation"]["tracks"][0]["interpolation"] = "hold"
    edited.write_text(json.dumps(held))
    assert json.loads(command("evaluate",edited,"--time","2.5"))["meshes"][0]["vertices"] == source["meshes"][0]["vertices"]
    def render(name, backend, path=SOURCE, shutter=None):
        folder = work / ("deform-"+name)
        opts = ["--shutter",json.dumps(shutter)] if shutter else []
        command("render",path,"--backend",backend,"--output",folder,"--spp","16","--format","raw","--aovs","motion",*opts)
        return tuple((folder/f"frame.{suffix}").read_bytes() for suffix in ("rgba","geom","motion"))
    shutter = dict(open=-.5, close=.5, slices=4, pattern="midpoint")
    for backend in ("cpu","metal"):
        original = render(backend,backend)
        geom = struct.iter_unpack("<4f4I",original[1])
        vectors = struct.iter_unpack("<4fI",original[2])
        worst = covered = 0
        for i, (hit, motion) in enumerate(zip(geom,vectors,strict=True)):
            if not hit[4]:
                assert not motion[-1]
                continue
            assert motion[-1] == 3
            y = (39.5-i//100)*.04
            expected = 25*(.22+.12*y)
            worst = max(worst,math.dist(motion[:4],[-expected,0,expected,0]))
            covered += 1
        assert covered==2500 and worst<2.e-5, (covered,worst)
        print("Shear reprojection",backend,"maximum vector error",worst)
        blur = render(backend+"-blur",backend,shutter=shutter)
        assert original[0]!=blur[0] and original[1:]==blur[1:]
    with subprocess.Popen([sys.executable,ROOT/"tools/mote_mcp.py","--scene",SOURCE], cwd=work,text=True,
                          stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        try:
            c = Client(proc)
            c.send("initialize",dict(protocolVersion="2025-11-25",capabilities={},clientInfo=dict(name="silk",version="1")))
            c.send("notifications/initialized",notify=True)
            schema = c.call("describe",section="snapshot")["snapshot"]["properties"]
            assert "normals/values" in schema["animation"]["properties"]["tracks"]["items"]["properties"]["path"]["description"]
            opts = dict(scene="pennant",format="raw",aovs="motion",spp=16,shutter=shutter)
            assert c.call("inspect",scene="pennant",time=2.5,path="/meshes/0")["value"]==half
            def frame(**extra):
                job = c.call("render",**opts,**extra)["job"]
                assert c.wait(job)["state"]=="complete"
                return tuple(c.read(job,k) for k in ("rgba","geom","motion"))
            assert frame()==blur
            edit = dict(op="replace",path="/animation/tracks/0/keys/2/value/2",value=[1.55,1,0])
            c.call("edit",scene="pennant",changes=[dict(edit,value=[1,2])],error=True)
            rev = c.call("edit",scene="pennant",changes=[edit])["revision"]
            assert c.call("inspect",scene="pennant",revision=rev,time=3,path="/meshes/0/vertices/2")["value"]==edit["value"]
            changed = frame(revision=rev)
            assert changed[0]!=blur[0] and changed[1]==blur[1] and changed[2]!=blur[2]
            assert changed==frame(revision=rev)
            edit = dict(op="replace",path="/animation/tracks/1/keys/1/value/0",value=[0,.6,.8])
            c.call("edit",scene="pennant",changes=[dict(edit,value=[0,0,0])],error=True)
            rev = c.call("edit",scene="pennant",changes=[edit])["revision"]
            assert c.call("inspect",scene="pennant",revision=rev,time=2,path="/meshes/0/normals/values/0")["value"]==edit["value"]
            shaded = frame(revision=rev)
            assert shaded[0]!=blur[0] and shaded[1:]==blur[1:]
            assert shaded==frame(revision=rev)
        finally:
            proc.stdin.close()
            assert proc.wait(timeout=10)==0
    print("Fixed-topology deformation, normalized normals, shutter and MCP replay PASS")
