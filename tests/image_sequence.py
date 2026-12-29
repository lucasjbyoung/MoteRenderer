"""Independent frame naming, float TIFF strip decoder and paged MCP tests."""
from array import array
import base64
import json
from pathlib import Path
import struct
import subprocess
import sys

from mcp_client import Client

ROOT = Path(__file__).resolve().parents[1]


def check_tiff(data, rgba, w, h):
    # Read raw strips, bypassing both ImageIO and display colour management.
    order = {b"II":"<", b"MM":">"}[bytes(data[:2])]
    def read(at, fmt):
        return struct.unpack_from(order+fmt, data, at)
    magic, offset = read(2, "HI")
    assert magic == 42
    tags = {}
    for i in range(read(offset,"H")[0]):
        at = offset+2+i*12
        key, kind, n, value = read(at,"HHII")
        if kind in (3,4):
            fmt = "H" if kind==3 else "I"
            tags[key] = read(at+8 if n*struct.calcsize(fmt)<=4 else value, str(n)+fmt)
    assert tags[256]+tags[257] == (w,h) and tags[258] == (32,32,32)
    assert tags[259]+tags[262]+tags[277] == (1,2,3) and tags[339] == (3,3,3)
    assert tags.get(284,(1,)) == (1,) and tags.get(274,(1,)) == (1,)
    samples = array("f")
    for start, size in zip(tags[273],tags[279],strict=True):
        samples.frombytes(data[start:start+size])
    if order == ">":
        samples.byteswap()
    assert len(samples) == w*h*3 and max(samples)>1
    assert samples.tobytes() == b"".join(rgba[i:i+12] for i in range(0,len(rgba),16))


def test(work, command):
    work = work/"delivery"
    work.mkdir()
    schema = json.loads(command("schema"))["export_sequence"]
    assert schema["dry_run"]["default"] and schema["padding"]["default"] == 4
    scene = json.loads((ROOT/"fixtures/motion.mote").read_bytes())
    scene["animation"].update(start=-2,end=4,step=3,frame=1,fps=[24000,1001])
    source = work/"swing.mote"
    source.write_text(json.dumps(scene))
    cache = work/"cache"
    render = ("sequence",source,"--spp","4","--backend","cpu")
    for mode, choices in (("raw",["tiff","rgba"]),("images",["png"])):
        folder = work/mode
        command(*render,"--output",folder,"--format",mode)
        plan = json.loads(command("export-sequence",folder))
        if (folder/"frame-1/frame.exr").exists():
            choices.append("exr")
        assert plan["formats"] == choices and plan["available"] == (mode=="images")
        command("export-sequence",folder,"--output",work/"none","--format",
                "png" if mode=="raw" else "tiff",fail=True)
        assert not (work/"none").exists()
    task = (*render,"--output",cache,"--format","all")
    command(*task,"--limit","2")
    dest = work/"first"
    command("export-sequence",cache,"--output",dest,fail=True)
    assert not dest.exists()
    command(*task,"--resume")
    cache = cache.rename(work/"moved")
    source.unlink()
    def export(*args):
        return json.loads(command("export-sequence",cache,*args))
    defaults = export()
    frames = [-2,1,4]
    names = ["frame.-0002.png","frame.0001.png","frame.0004.png"]
    assert defaults == export("--plan","--output",dest) and not dest.exists()
    assert defaults["preview"] == [dict(frame=f,name=n) for f,n in zip(frames,names)]
    assert defaults["dry_run"] and defaults["numbering"] == "source" and defaults["fps"] == [24000,1001]
    for bad in ("{frame}/{frame}","../{frame}","file", "a{frame}{frame}","$F4{frame}",".{frame}",
                " {frame}","{frame}.","{frame}..", "x"*90+"{frame}","{frame}\n"):
        command("export-sequence",cache,"--template",bad,fail=True)
    for bad in (("--padding","9"),("--first-number","1000001"),("--format","jpg"),
                ("--output",cache/"in"),("--output",cache/"frame-1/in")):
        command("export-sequence",cache,*bad,fail=True)
    dest.symlink_to(work/"missing")
    command("export-sequence",cache,"--output",dest,fail=True)
    dest.unlink()
    before = set(work.iterdir())
    last = cache/"frame-4/frame.png"
    saved = last.read_bytes()
    last.write_bytes(saved+b"changed")
    command("export-sequence",cache,"--output",dest,fail=True)
    assert set(work.iterdir()) == before
    last.unlink()
    last.symlink_to(cache/"frame-1/frame.png")
    command("export-sequence",cache,fail=True)
    last.unlink()
    last.write_bytes(saved)
    for fmt in defaults["formats"]:
        out = work/("out-"+fmt)
        report = export("--output",out,"--format",fmt)
        assert report["export_ms"]>0 and not report["dry_run"]
        assert report["files"] == [n.replace(".png","."+fmt) for n in names]
        assert report["bytes"] == sum(p.stat().st_size for p in out.iterdir())
        command("export-sequence",cache,"--format",fmt,"--output",out,fail=True)
        for frame, name in zip(frames,report["files"]):
            data = (out/name).read_bytes()
            ref = cache/f"frame-{frame}"
            if fmt=="tiff":
                check_tiff(data,(ref/"frame.rgba").read_bytes(),160,120)
            else:
                assert data == (ref/("frame."+fmt)).read_bytes()
    test_mcp(work, scene, schema, cache)
    print("Verified frame copies, float TIFF strips, stepped numbering and paged MCP replay PASS")


def test_mcp(work, scene, schema, cache):
    source = work/"swing.mote"
    source.write_text(json.dumps(scene))
    long_source = work/"long.mote"
    scene["animation"].update(start=1,end=101,step=1)
    long_source.write_text(json.dumps(scene))
    with subprocess.Popen([sys.executable,ROOT/"tools/mote_mcp.py","--scene",source,"--scene",long_source],
                          cwd=work,text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        try:
            c = Client(proc)
            c.send("initialize",dict(protocolVersion="2025-11-25",capabilities={},clientInfo=dict(name="film",version="1")))
            c.send("notifications/initialized",notify=True)
            assert c.call("describe",section="export_sequence")["export_sequence"] == schema
            job = c.call("sequence",scene="swing",backend="cpu",format="all",spp=4,limit=1)["job"]
            c.wait(job)
            c.call("export_sequence",job=job,error=True)
            c.call("resume",job=job)
            assert c.wait(job)["state"]=="complete"
            plan = c.call("export_sequence",job=job)
            assert plan["dry_run"] and "export" not in plan and plan["preview"][0]["name"]=="frame.-0002.png"
            for bad in (dict(padding=0),dict(first_number=True),dict(template="/{frame}"),
                        dict(output="folder"),dict(format="foo"),dict(first_number=-1000001)):
                c.call("export_sequence",job=job,error=True,**bad)
            opts = dict(job=job,format="tiff",template="Shot 1_{frame}",padding=2,first_number=-1)
            plan = c.call("export_sequence",**opts)
            assert all(plan[k]==v for k,v in opts.items()) and plan["numbering"]=="consecutive"
            result = c.call("export_sequence",dry_run=False,**opts)
            assert result["revision"]==0 and result["preview"]==plan["preview"] and result["export"]==1
            assert result["files"]==["Shot 1_-01.tiff","Shot 1_00.tiff","Shot 1_01.tiff"]
            c.call("export_file",export=1,file=3,error=True)
            film = bytearray()
            while True:
                page = c.call("export_file",export=1,file=2,offset=len(film))
                assert page["name"]==result["files"][2] and page["offset"]==len(film)
                film.extend(base64.b64decode(page["base64"],validate=True))
                if page["next"] is None:
                    break
                assert page["next"]==len(film)
            assert len(film)==page["size"]>49152
            c.call("export_file",export=1,file=2,offset=len(film),error=True)
            check_tiff(film,(cache/"frame-4/frame.rgba").read_bytes(),160,120)
            # Long jobs stay small on the wire. The last file is still addressable.
            long_job = c.call("sequence",scene="long",width=8,height=8,backend="cpu",spp=1,format="raw")["job"]
            assert c.wait(long_job)["state"]=="complete"
            assert not c.call("export_sequence",job=long_job)["available"]
            c.call("export_sequence",job=long_job,dry_run=False,error=True)
            long = c.call("export_sequence",job=long_job,format="rgba",first_number=0,dry_run=False)
            assert "files" not in long and long["count"]==101 and long["export"]==2
            last = c.call("export_file",export=2,file=100)
            assert last["name"]=="frame.0100.rgba" and last["next"] is None
            assert base64.b64decode(last["base64"]) == c.read(long_job,"rgba",frame=101)
        finally:
            proc.stdin.close()
            assert proc.wait(timeout=10)==0
