"""Optional integration with an installed, separately launched Blender."""
from array import array
import json
import math
import struct
import subprocess
import sys
import time
import zlib

from mcp_client import Client


def png_rows(png,w,h):
    assert png[:8]==b"\x89PNG\r\n\x1a\n"
    i = 8
    chunks = {}
    while i<len(png):
        n,kind = struct.unpack_from(">I4s",png,i)
        data = png[i+8:i+8+n]
        assert zlib.crc32(kind+data)==struct.unpack_from(">I",png,i+8+n)[0]
        chunks[kind] = data
        i += 12+n
    assert i==len(png) and chunks[b"sRGB"]==b"\0" and chunks[b"IEND"]==b""
    assert struct.unpack(">IIBBBBB",chunks[b"IHDR"])==(w,h,8,2,0,0,0)
    raw = zlib.decompress(chunks[b"IDAT"])
    assert len(raw)==h*(w*3+1)
    return raw


def exercise(work,command,root,studio):
    def frame(name,spp):
        out = work/name
        command("render",studio,"--width","160","--height","120","--spp",str(spp),
                "--format","raw","--output",out)
        return out
    source = frame("source",8)
    ref = frame("reference",512)
    raw = (source/"frame.rgba").read_bytes()
    original = array("f",raw)
    truth = array("f",(ref/"frame.rgba").read_bytes())
    def mae(data):
        assert len(data)==len(truth) and data[3::4]==original[3::4]
        return sum(abs(v-r) for i,(v,r) in enumerate(zip(data,truth)) if i%4!=3)/(160*120*3)
    def finish(name,*params,src=source):
        dest = work/name
        start = time.perf_counter()
        report = json.loads(command("finish",src,"--output",dest,*params))
        assert report==json.loads((dest/"result.json").read_text())
        png = (dest/"frame.png").read_bytes()
        rows = png_rows(png,report["width"],report["height"])
        linear = (dest/"frame.rgba").read_bytes()
        print(name,report["transform"],"%.2f ms wall"%((time.perf_counter()-start)*1000),
              "%.2f ms filter"%report.get("denoise_ms",0),"%.2f ms view"%report["display_ms"])
        return linear,png,rows,report
    linear,agx,_,defaults = finish("default")
    assert linear==raw and defaults["settings"]==dict(view="agx",denoise="off",mix=100,exposure=0)
    patch = work/"patch"
    patch.mkdir()
    (patch/"result.json").write_text('{"width":2,"height":1}')
    (patch/"frame.rgba").write_bytes(struct.pack("<8f",0,.001,.09,1,.5,1,8,1))
    _,_,rows,_ = finish("patch-view","--view","standard","--exposure","1",src=patch)
    def srgb(x):
        return round(255*min(1,12.92*x if x<=.0031308 else 1.055*x**(1/2.4)-.055))
    assert max(abs(x-srgb(y)) for x,y in zip(rows[1:],[0,.002,.18,1,2,16]))<=1
    print("Standard sRGB ramp +1 EV PASS")
    for args in (("--view","other"),("--exposure","nan"),("--exposure","11"),("--mix","101"),
                 ("--denoise","auto"),("--view","agx","--view","agx")):
        command("finish",source,"--output",work/"invalid",*args,fail=True)
        assert not (work/"invalid").exists()
    command("finish",source,"--output",source,fail=True)
    (patch/"frame.rgba").write_bytes(b"x")
    command("finish",patch,"--output",work/"invalid",fail=True)
    assert not (work/"invalid").exists()
    cpu,neutral,_,report = finish("cpu","--denoise","cpu","--view","neutral")
    assert report["device"]=="cpu" and report["oidn"]//10000==2
    metal,_,_,report = finish("metal","--denoise","metal")
    assert report["device"]=="metal"
    filtered = array("f",cpu)
    errors = [mae(x) for x in (original,filtered,array("f",metal))]
    assert all(math.isfinite(e) and 0<e<errors[0] for e in errors[1:]),errors
    print("Linear RGB MAE raw, CPU and Metal",errors)
    mix,preview,_,_ = finish("blend","--view","neutral","--exposure","-0.75","--denoise","cpu","--mix","25")
    assert agx!=preview!=neutral
    assert max(abs(z-(.75*x+.25*y)) for x,y,z in zip(original,filtered,array("f",mix)))<1e-5
    assert raw==(source/"frame.rgba").read_bytes()
    with subprocess.Popen([sys.executable,root/"tools/mote_mcp.py","--enable-finishing","--scene",studio],
                          cwd=work,text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as p:
        try:
            c = Client(p)
            c.send("initialize",dict(protocolVersion="2025-11-25",capabilities={},clientInfo=dict(name="finish",version="1")))
            c.send("notifications/initialized",notify=True)
            registry = json.loads(command("schema"))["finish"]
            assert registry==c.call("describe",section="finish")["finish"]
            tools = {t["name"]:t["inputSchema"] for t in c.send("tools/list")["tools"]}
            assert all(tools["mote_finish"]["properties"][k]==v for k,v in registry.items())
            c.call("finish",job=1,error=True)
            job = c.call("render",scene=studio.stem,width=160,height=120,spp=8,format="raw")["job"]
            assert c.wait(job)["state"]=="complete"
            assert c.read(job,"rgba")==raw
            for bad in (dict(exposure=-11),dict(mix=False),dict(view="raw"),dict(denoise="on"),dict(path="/")):
                c.call("finish",job=job,error=True,**bad)
            first = c.call("finish",job=job)
            assert first["settings"]==defaults["settings"]
            assert c.wait(first["job"])["state"]=="complete"
            assert c.read(first["job"],"png")==agx and c.read(first["job"],"rgba")==raw
            c.call("finish",job=first["job"],error=True)
            settings = dict(denoise="cpu",view="neutral",exposure=-.75,mix=25)
            other = c.call("finish",job=job,**settings)["job"]
            result = c.wait(other)
            assert result["settings"]==settings and result["source_job"]==job
            assert c.read(other,"png")==preview and c.read(other,"rgba")==mix
            c.call("compare",reference=job,candidate=other)
            assert c.read(job,"rgba")==raw
            cancelled = c.call("finish",job=job)["job"]
            assert c.call("cancel",job=cancelled)["state"]=="cancelled"
            c.call("output",job=cancelled,format="png",error=True)
            print("Finish MCP schema, defaults, edits, invalid settings, cancellation and byte replay PASS")
        finally:
            p.stdin.close()
            p.wait(timeout=10)
