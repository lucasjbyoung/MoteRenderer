"""Inspect actual QuickTime sample tables without the Apple media frameworks."""
import base64
import json
from pathlib import Path
import struct
import subprocess
import sys
from fractions import Fraction

from mcp_client import Client

ROOT = Path(__file__).resolve().parents[1]


def atom(data, tag):
    while data:
        size, kind = struct.unpack_from(">I4s",data)
        header = 8
        if size == 1:
            size = struct.unpack_from(">Q",data,8)[0]
            header = 16
        assert header <= size <= len(data)
        if kind == tag:
            return data[header:size]
        data = data[size:]
    raise AssertionError(tag)


def check_movie(data, samples, rate, codec):
    media = atom(atom(atom(data,b"moov"),b"trak"),b"mdia")
    head = atom(media,b"mdhd")
    scale = struct.unpack_from(">I",head,20 if head[0] else 12)[0]
    table = atom(atom(media,b"minf"),b"stbl")
    assert atom(table,b"stsd")[12:16] == {"h264":b"avc1","prores422":b"apcn","prores4444":b"ap4h"}[codec]
    stts = atom(table,b"stts")
    durations = [Fraction(n,scale) for count,n in struct.iter_unpack(">II",stts[8:]) for _ in range(count)]
    assert durations == [s/rate for s in samples], (durations,samples,rate)
    assert struct.unpack_from(">I",atom(table,b"stsz"),8)[0] == len(samples)
    assert atom(data,b"mdat")


def test(work, command):
    base = work/"movies"
    base.mkdir()
    schema = json.loads(command("schema"))["export_movie"]
    assert schema["codec"]["default"]=="h264" and schema["timing"]["default"]=="timeline"
    assert schema["dry_run"]["default"]
    scene = json.loads((ROOT/"fixtures/motion.mote").read_bytes())
    scene["animation"].update(start=-2,end=5,step=3,frame=1,fps=[24000,1001])
    source = base/"roll.mote"
    source.write_text(json.dumps(scene))
    def render(name,last,mode="images",*extra):
        folder = base/name
        command("sequence",source,"--spp","4","--backend","cpu","--end",str(last),
                "--format",mode,"--output",folder,*extra)
        return folder
    cache = render("original",4)
    def export(folder,*args):
        return json.loads(command("export-movie",folder,*args))
    plan = export(cache)
    assert plan["duration"]==[7007,24000] and plan["last_ticks"]==1 and plan["dry_run"]
    assert plan["count"]==3 and plan["timing"]=="timeline" and plan["codec"]=="h264"
    for name,folder,ticks in (("std",cache,[3,3,1]),("one",render("raw",-2,"raw"),[1]),
                              ("tail",render("held",5),[3,3,2])):
        for codec,suffix in (("h264","mp4"),("prores422","mov"),("prores4444","mov")):
            for timing in ("timeline","consecutive"):
                dest = base/f"{name}.{codec}.{timing}.{suffix}"
                result = export(folder,"--timing",timing,"--codec",codec,"--output",dest)
                actual = ticks if timing=="timeline" else [1]*len(ticks)
                assert result["duration"]==[sum(actual)*1001,24000] and result["last_ticks"]==actual[-1]
                assert result["bytes"]==dest.stat().st_size and result["files"]==[dest.name]
                check_movie(dest.read_bytes(),actual,Fraction(24000,1001),codec)
    name = base/"new.mp4"
    args = ("--fps-num","25","--fps-den","1","--output",name)
    assert export(cache,*args,"--plan")["duration"]==[7,25] and not name.exists()
    export(cache,*args)
    check_movie(name.read_bytes(),[3,3,1],Fraction(25),"h264")
    for bad in (("--fps-num","24"),("--fps-den","1"),("--fps-num","121","--fps-den","1"),
                ("--codec","unknown"),("--timing","other"),("--output",name),("--output",cache/"nested.mp4"),
                ("--output",base/"bad.mov"),("--timing","timeline","--timing","timeline")):
        command("export-movie",cache,*bad,fail=True)
    command("export-movie",render("odd",1,"raw","--width","159","--height","120"),fail=True)
    missing = cache/"frame-1/frame.png"
    original = missing.read_bytes()
    missing.unlink()
    out = base/"fail.mp4"
    command("export-movie",cache,"--output",out,fail=True)
    missing.write_bytes(original+b"x")
    command("export-movie",cache,"--output",out,fail=True)
    assert not out.exists() and not any(base.glob(".mote-*"))
    missing.write_bytes(original)
    assert export(cache)==plan
    with subprocess.Popen([sys.executable,ROOT/"tools/mote_mcp.py","--scene",source],cwd=base,
                          text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        try:
            c = Client(proc)
            c.send("initialize",dict(protocolVersion="2025-11-25",capabilities={},clientInfo=dict(name="movie",version="1")))
            c.send("notifications/initialized",notify=True)
            assert c.call("describe",section="export_movie")["export_movie"] == schema
            job = c.call("sequence",scene="roll",backend="cpu",format="raw",width=480,height=360,spp=2,end=4,limit=1)["job"]
            c.wait(job)
            c.call("export_movie",job=job,error=True)
            c.call("resume",job=job)
            assert c.wait(job)["state"]=="complete"
            report = c.call("export_movie",job=job)
            assert report["dry_run"] and report["duration"]==[7007,24000] and "export" not in report
            for bad in (dict(output="private"),dict(codec="foo"),dict(fps_num=True),dict(fps_num=24),
                        dict(fps_num=24,fps_den=0),dict(timing="fast"),dict(dry_run=1)):
                c.call("export_movie",job=job,error=True,**bad)
            opts = dict(job=job,codec="prores422",timing="consecutive",fps_num=30000,fps_den=1001)
            assert c.call("export_movie",**opts)["duration"]==[3003,30000]
            for number,controls in enumerate([opts,opts,dict(job=job),dict(job=job,codec="prores4444")],1):
                result = c.call("export_movie",**controls,dry_run=False)
                codec = controls.get("codec","h264")
                assert all(result[k]==v for k,v in controls.items()) and result["revision"]==0 and result["export"]==number
                assert result["codec"]==codec
                data = bytearray()
                c.call("export_file",export=number,file=1,error=True)
                while True:
                    page = c.call("export_file",export=number,file=0,offset=len(data))
                    filename = "Movie.mp4" if codec=="h264" else "Movie.mov"
                    assert page["name"]==filename and page["offset"]==len(data)
                    data.extend(base64.b64decode(page["base64"],validate=True))
                    if page["next"] is None:
                        break
                assert len(data)==result["bytes"]
                if controls==opts:
                    assert len(data)>48*1024
                    check_movie(data,[1,1,1],Fraction(30000,1001),codec)
                else:
                    check_movie(data,[3,3,1],Fraction(24000,1001),codec)
        finally:
            proc.stdin.close()
            assert proc.wait(timeout=10)==0
    print("Movie rational timing, final holds, raw and PNG input, verification and paged MCP replay PASS")
