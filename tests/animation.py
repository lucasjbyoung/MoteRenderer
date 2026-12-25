"""Public sequence contract. Compare raw channels before any display processing."""
import copy
import json
import math
from pathlib import Path
import signal
import subprocess
import sys
from mcp_client import Client

ROOT = Path(__file__).resolve().parents[1]
MOTION = ROOT/"fixtures/motion.mote"


def test(work, command):
    def evaluate(source, t):
        return json.loads(command("evaluate",source,"--time",str(t)))

    schema = json.loads(command("schema"))["sequence"]
    seq = work/"range"
    plan = json.loads(command("sequence",MOTION,"--plan"))
    assert [plan[k] for k in ("start","end","step","count","fps")]==[1,49,1,49,[24,1]]
    assert plan["settings"]["width"]==160
    src = json.loads(MOTION.read_bytes())
    a = src["animation"]
    mid = evaluate(MOTION,13)
    pose = mid["instances"][1]["transform"]
    assert abs(pose[0][0]-math.sqrt(.5))<1e-12 and math.isclose(math.dist(pose[2],[0]*3),.8)
    assert pose[3][0]==0 and mid["light"]["emission"]==[10,11.7,14.4] and "animation" not in mid
    candidate = work/"track.mote"
    for change in ("unsorted","duplicate","unknown","shear","singular","bool","mirror","badid","fps","mode"):
        bad = copy.deepcopy(src)
        art = bad["animation"]
        track = art["tracks"][0]
        if change=="unsorted": track["keys"][1]["time"]=1
        if change=="duplicate": art["tracks"].append(dict(track,path="/instances/1/transform"))
        if change=="unknown": track["path"]="/instances/@missing/transform"
        if change=="shear": track["keys"][1]["value"][0][1]=.1
        if change=="singular": track["keys"][1]["value"][0]=[0,0,0]
        if change=="bool": art["frame"]=True
        if change=="mirror": track["keys"][1]["value"][0][2]=1
        if change=="badid": bad["instances"][0]["id"]="spire"
        if change=="fps": art["fps"]=[12,0]
        if change=="mode": track["interpolation"]="cubic"
        candidate.write_text(json.dumps(bad))
        command("validate",candidate,fail=True)
    a.update(start=-2,end=4,frame=1,step=3,fps=[24000,1001])
    src["instances"].reverse()
    a["tracks"] += [dict(path="/instances/@spire/mask",interpolation="hold",
                         keys=[dict(time=-2,value=0),dict(time=1,value=255)]),
                    dict(path="/camera/focus",keys=[dict(time=1,value=5.5)]),
                    dict(path="/camera/eye",keys=[dict(time=-2,value=[0,1,5]),dict(time=4,value=[0,2,5])]),
                    dict(path="/materials/1/color",keys=[dict(time=2,value=[.2,.3,.5])])]
    candidate.write_text(json.dumps(src))
    assert evaluate(candidate,.99)["instances"][0]["mask"]==0
    one = evaluate(candidate,1)
    assert one["camera"]["eye"]==[0,1.5,5] and one["camera"]["focus"]==5.5
    assert one["materials"][1]["color"]==[.2,.3,.5] and one["instances"][0]["mask"]==255
    assert evaluate(candidate,2.5)["instances"][0]["transform"]==evaluate(MOTION,2.5)["instances"][1]["transform"]
    for args in (("--start","-3"),("--end","5"),("--step","0"),("--end","1.5"),("--limit","0")):
        command("sequence",candidate,"--plan",*args,fail=True)
    for invalid in ("nan","-inf"," 1","+1","0x1p0","1,5","1.5s","1e9999"):
        command("validate",MOTION,"--time",invalid,fail=True)
    assert evaluate(MOTION,"1.25e1")==evaluate(MOTION,12.5)
    command("validate",MOTION,"--time","50",fail=True)
    flags = ["--spp","8","--aovs","all","--format","raw"]
    run = ["sequence",candidate,"--output",seq,*flags]
    def finish(*extra):
        return json.loads(command(*run,*extra).splitlines()[-1])
    assert finish("--limit","1")["state"]=="paused"
    command(*run,fail=True)
    first = seq/"frame--2/frame.rgba"
    before = first.stat().st_mtime_ns
    command(*run,"--resume","--seed","20",fail=True)
    a["frame"]=4
    candidate.write_text(json.dumps(src))
    result = finish("--resume")
    assert result["state"]=="complete" and result["reused"]==1 and result["fps"]==[24000,1001]
    assert finish("--resume")["reused"]==3 and first.stat().st_mtime_ns==before
    for t in (4,1,-2):
        folder = work/f"direct-{t}"
        command("render",candidate,"--time",str(t),"--output",folder,*flags)
        for ext in ("rgba","geom","stats"):
            assert (folder/f"frame.{ext}").read_bytes()==(seq/f"frame-{t}/frame.{ext}").read_bytes()
    assert first.read_bytes()!=(seq/"frame-1/frame.rgba").read_bytes()
    src["camera"]["up"][1]=.4
    candidate.write_text(json.dumps(src))
    command(*run,"--resume",fail=True)
    src["camera"]["up"][1]=.42
    candidate.write_text(json.dumps(src))
    first.write_bytes(b"damaged")
    command(*run,"--resume",fail=True)
    first.unlink()
    command(*run,"--resume",fail=True)
    # Simulate an uncatchable worker loss after one published frame.
    lost = work/"lost"
    task = ["sequence",MOTION,"--spp","128","--end","4","--format","raw","--output",lost]
    with subprocess.Popen([ROOT/"build/mote-render",*task],stdout=subprocess.PIPE,text=True) as child:
        for line in child.stdout:
            if line.startswith("begin-frame 2"):
                child.kill()
                break
        assert child.wait(timeout=10)==-signal.SIGKILL
    film = lost/"frame-1/frame.rgba"
    before = film.stat().st_mtime_ns
    status = json.loads(command(*task,"--resume").splitlines()[-1])
    assert status["completed"]==4 and status["reused"]>=1 and film.stat().st_mtime_ns==before
    with subprocess.Popen([sys.executable,ROOT/"tools/mote_mcp.py","--scene",MOTION],
                          cwd=work,text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        try:
            c = Client(proc)
            c.send("initialize",dict(protocolVersion="2025-11-25",capabilities={},
                                     clientInfo=dict(name="shot",version="1")))
            c.send("notifications/initialized",notify=True)
            assert c.call("describe",section="sequence")["sequence"]==schema
            opts = dict(scene="motion",spp=8,aovs="all",format="raw")
            assert c.call("sequence",plan=True,**opts)["count"]==49
            c.call("sequence",start=0,error=True,**opts)
            c.call("sequence",limit=True,error=True,**opts)
            c.call("validate",time=55,error=True,**opts)
            assert c.call("validate",time=3.25,**opts)["settings"]["time"]==3.25
            assert c.call("inspect",scene="motion",time=13,path="/instances/1/transform")["value"]==pose
            job = c.call("sequence",start=1,end=25,step=12,limit=1,**opts)["job"]
            assert c.wait(job)["state"]=="paused"
            c.call("output",job=job,format="rgba",error=True)
            c.call("output",job=job,format="rgba",frame=13,error=True)
            initial = c.read(job,"rgba",frame=1)
            change = dict(op="replace",path="/animation/tracks/1/keys/0/value",value=[0,0,0])
            c.call("edit",scene="motion",changes=[dict(change,value=[1,-1,0])],error=True)
            rev = c.call("edit",scene="motion",changes=[change])["revision"]
            c.call("resume",job=job)
            status = c.wait(job)
            assert status["state"]=="complete" and status["completed"]==3 and status["reused"]==1
            assert c.read(job,"rgba",frame=1)==initial
            c.call("resume",job=job,error=True)
            direct = c.call("render",time=13,**opts)["job"]
            assert c.wait(direct)["state"]=="complete"
            for ext in ("rgba","geom","stats"):
                assert c.read(direct,ext)==c.read(job,ext,frame=13)
            edited = c.call("render",time=1,revision=rev,**opts)["job"]
            assert c.wait(edited)["state"]=="complete" and c.read(edited,"rgba")!=initial
            window = dict(open=-.25,close=.25,slices=4,pattern="midpoint")
            moving = dict(scene="motion",spp=16,format="raw",aovs="motion",filter="gaussian",
                          filter_radius=1250,seed_mode="per_frame")
            c.call("render",shutter=dict(window,slices=0),error=True,**moving)
            c.call("validate",shutter=dict(window,open=1),error=True,**moving)
            assert c.call("validate",shutter=window,**moving)["settings"]["shutter"]==window
            shot = c.call("sequence",start=13,end=14,limit=1,shutter=window,**moving)["job"]
            assert c.wait(shot)["state"]=="paused"
            c.call("resume",job=shot)
            assert c.wait(shot)["reused"]==1
            blur = c.call("render",time=14,shutter=window,**moving)["job"]
            status = c.wait(blur)
            assert status["effective_seed"]!=status["seed"] and status["shutter"]["effective_slices"]==4
            authored = c.call("edit",scene="motion",changes=[dict(op="add",path="/animation/shutter",value=window)])["revision"]
            repeat = c.call("render",time=14,revision=authored,**moving)["job"]
            assert c.wait(repeat)["state"]=="complete"
            for ext in ("rgba","geom","motion"):
                assert c.read(blur,ext)==c.read(shot,ext,frame=14)==c.read(repeat,ext)
            for variant in (moving,dict(moving,seed_mode="locked",shutter=window),
                            dict(moving,filter="box",shutter=window)):
                changed = c.call("render",time=14,**variant)["job"]
                assert c.wait(changed)["state"]=="complete"
                assert c.read(changed,"rgba")!=c.read(blur,"rgba") and c.read(changed,"geom")==c.read(blur,"geom")
            large = c.call("sequence",scene="motion",spp=128,format="raw")["job"]
            assert c.wait(large,progress=True)["state"]=="running"
            c.call("pause",job=large)
            assert c.wait(large)["state"]=="paused"
            c.call("resume",job=large)
            c.call("cancel",job=large)
            assert c.read(large,"rgba",frame=1)
        finally:
            proc.stdin.close()
            assert proc.wait(timeout=10)==0
    print("Shot tracks, exact interrupted frames, revision pinning, pause, resume and integrity PASS")
