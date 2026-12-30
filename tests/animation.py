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
    queue = work/"animation-queue"
    queue.mkdir()
    queue_test(queue, command, schema)
    import image_sequence
    image_sequence.test(work,command)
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


def queue_test(work, command, schema):
    assert schema["retries"]["default"] == 0 and schema["keep_going"]["default"] is False
    assert schema["retries"]["maximum"] == 3
    assert json.loads(command("schema"))["contact_sheet"]["page"]["default"] == 1
    for bad in ("4", "-1", "1.5", "1e9"):
        command("sequence", MOTION, "--plan", "--retries", bad, fail=True)
    # Keep the workflow contract testable without a desktop or App Intents.
    sample = ROOT/"fixtures/Drift-Review.json"
    plan_flags = ["sequence", MOTION, "--plan", "--workflow"]
    sample_plan = json.loads(command(*plan_flags, sample))
    assert sample_plan == json.loads(command("sequence", MOTION, "--plan", "--preset", "Draft",
                                            "--start", "1", "--end", "48", "--step", "1", "--retries", "1"))
    custom = work/"custom.motepreset"
    custom.write_text(command("preset", "Daily", "--preset", "Draft", "--spp", "13"))
    settings = dict(json.loads(sample.read_bytes()), preset="Daily", step=3, keep_going=True)
    path = work/"workflow.json"
    path.write_text(json.dumps(settings))
    command(*plan_flags, path, fail=True)
    command(*plan_flags, path, "--preset", "Draft", fail=True)
    custom_plan = json.loads(command(*plan_flags, path, "--preset", custom))
    assert custom_plan["count"] == 16 and custom_plan["settings"]["spp"] == 13 and custom_plan["keep_going"]
    for invalid in [dict(settings, destination="."), dict(settings, retries=True),
                    dict(settings, keep_going=1), {k:v for k,v in settings.items() if k != "end"}]:
        path.write_text(json.dumps(invalid))
        command(*plan_flags, path, "--preset", custom, fail=True)
    src = json.loads(MOTION.read_bytes())
    src["camera"].update(radius=.1, focus=5)
    src["animation"]["tracks"].append(dict(path="/camera/focus",
        keys=[dict(time=k,value=x) for k,x in [(1,5),(2,0),(3,5)]]))
    bad = work/"broken.mote"
    bad.write_text(json.dumps(src))
    root = work/"queue"
    opts = ["--output",root,"--format","raw","--spp","4","--end","3"]

    def failed(*flags):
        p = subprocess.run([ROOT/"build/mote-render","sequence",bad,*opts,*flags],
                           capture_output=True,text=True,timeout=20)
        assert p.returncode == 2, p.stderr
        lines = p.stdout.splitlines()
        report = json.loads(lines[-1])
        updates = [json.loads(line[6:]) for line in lines if line.startswith("queue ")]
        assert report["state"] == "failed" and report["failed"] == 1
        assert report["failures"][0]["frame"] == 2 and "lens" in report["error"].lower()
        assert not (root/"frame-2").exists()
        assert updates[0]["event"] == "verified" and updates[0]["eta_ms"] is None
        return report, updates

    # A persistent invalid lens must stop at the first error by default.
    # The opt-in path still caps the size of the failure report.
    invalid = copy.deepcopy(src)
    invalid["animation"]["tracks"][-1]["keys"].pop()
    cap = work/"capped.mote"
    cap.write_text(json.dumps(invalid))
    for stop,extra in [(1,[]),(32,["--keep-going"])]:
        dest = work/f"stop-{stop}"
        p = subprocess.run([ROOT/"build/mote-render","sequence",cap,"--output",dest,
                            "--backend","cpu","--width","8","--height","8","--spp","1",*extra],
                           capture_output=True,text=True,timeout=20)
        assert p.returncode == 2, p.stderr
        report = json.loads(p.stdout.splitlines()[-1])
        assert report["failed"] == stop and report["attempts"] == stop+1
        assert report["completed"] == 1 and report["remaining"] == report["count"]-stop-1
        assert [item["frame"] for item in report["failures"]] == list(range(2,stop+2))
        assert list(dest.glob("frame-*")) == [dest/"frame-1"]
    result,events = failed("--retries","2","--keep-going")
    assert result["rendered"] == 2 and result["attempts"] == 5 and result["remaining"] == 0
    assert [e["attempt"] for e in events if e["event"]=="retrying"] == [2,3]
    assert next(e["eta_ms"] for e in events if e["event"]=="published") is None
    assert events[-1]["eta_ms"] == 0
    files = [root/f"frame-{k}/frame.rgba" for k in (1,3)]
    before = [f.stat().st_mtime_ns for f in files]
    result,events = failed("--resume")
    assert result["attempts"] == 1 and result["reused"] == 2 and result["rendered"] == 0
    assert [f.stat().st_mtime_ns for f in files] == before
    assert [e["frame"] for e in events if e["event"]=="rendering"] == [2]
    command("sequence",bad,*opts,"--resume","--keep-going","--retries","1","--seed","23",fail=True)

    def review(folder, name, page=1):
        target = work/name
        command("contact-sheet",folder,"--output",target,"--page",str(page))
        data = (target/"contact.png").read_bytes()
        assert data[:8] == b"\x89PNG\r\n\x1a\n"
        return data
    # Raw-only folders must use exactly the renderer's colour transfer and scaling.
    sheets = []
    for fmt in ("raw","images"):
        target = work/f"film-{fmt}"
        command("sequence",MOTION,"--output",target,"--spp","4","--format",fmt,
                "--start","1","--end","3","--backend","cpu")
        sheets.append(review(target,f"review-{fmt}"))
    assert sheets[0] == sheets[1]
    missing = review(root,"missing")
    command("contact-sheet",root,"--output",work/"missing",fail=True)
    for page in (0,2):
        command("contact-sheet",root,"--output",work/"unused","--page",str(page),fail=True)
    short = work/"short"
    flags = ["sequence",MOTION,"--output",short,"--spp","4","--end","13","--format","all"]
    partial = json.loads(command(*flags,"--limit","1").splitlines()[-1])
    assert partial["state"]=="paused" and partial["eta_ms"] is None and partial["pages"]==2
    pending = review(short,"pending",2)
    stream = command(*flags,"--resume")
    times = []
    for line in stream.splitlines():
        if not line.startswith("queue "):
            continue
        event=json.loads(line[6:])
        if event["event"]=="published":
            times.append(event["frame_ms"])
            recent=times[1:][-5:]
            if recent:
                assert math.isclose(event["eta_ms"],sum(recent)/len(recent)*event["remaining"],rel_tol=1e-10)
            else:
                assert event["eta_ms"] is None
    assert len(times)==12
    complete = review(short,"last",2)
    assert pending!=complete
    # Recreate a hole ahead of verified later frames. Check against the original full page.
    original = review(short,"original")
    (short/"frame-5").rename(work/"kept")
    assert review(short,"hole")!=original
    link=short/"frame-5"
    link.symlink_to(work/"kept",target_is_directory=True)
    command("contact-sheet",short,"--output",work/"link",fail=True)
    command(*flags,"--resume","--retries","1","--keep-going",fail=True)
    assert link.is_symlink() and not (work/"link").exists()
    link.unlink()
    result = json.loads(command(*flags,"--resume","--limit","1").splitlines()[-1])
    assert result["completed"] == 13 and result["reused"]==12 and result["attempts"]==1
    assert review(short,"restored")==original
    assert (short/"frame-5/frame.rgba").read_bytes()==(work/"kept/frame.rgba").read_bytes()
    files[0].write_bytes(b"bad")
    command("contact-sheet",root,"--output",work/"unused",fail=True)
    assert not (work/"unused").exists()
    assert review(short,"unchanged",2)==complete
    with subprocess.Popen([sys.executable,ROOT/"tools/mote_mcp.py","--scene",bad,"--scene",MOTION,"--preset",custom],
                          cwd=work,text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        try:
            c = Client(proc)
            c.send("initialize",dict(protocolVersion="2025-11-25",capabilities={},clientInfo=dict(name="queue",version="1")))
            c.send("notifications/initialized",notify=True)
            assert c.call("describe",section="contact_sheet")["contact_sheet"]["page"]["minimum"]==1
            assert c.call("sequence",scene="motion",plan=True,**settings) == custom_plan
            for wrong in [dict(keep_going=1),dict(retries=True),dict(retries=4)]:
                c.call("sequence",scene="broken",plan=True,error=True,**wrong)
            options = dict(scene="broken",spp=4,format="raw",end=3,keep_going=True,retries=2)
            plan = c.call("sequence",plan=True,**options)
            assert plan["keep_going"] and plan["retries"]==2
            job = c.call("sequence",**options)["job"]
            report = c.wait(job)
            assert report["state"]=="failed" and report["attempts"]==5 and report["completed"]==2
            assert report["failures"][0]["frame"]==2 and report["eta_ms"]==0
            assert c.call("contact_sheet",job=job)==missing
            c.call("contact_sheet",job=job,page=2,error=True)
            c.call("contact_sheet",job=job,page=0,error=True)
            c.call("resume",job=job,retries=-1,error=True)
            c.call("resume",job=job,retries=0,keep_going=False)
            status=c.wait(job)
            assert status["reused"]==2 and status["attempts"]==1 and status["state"]=="failed"
            assert c.read(job,"rgba",frame=3)==files[1].read_bytes()
            job = c.call("sequence",scene="motion",spp=4,end=13,limit=2,format="all")["job"]
            assert c.wait(job)["eta_ms"]>0 and c.call("contact_sheet",job=job,page=2)==pending
            c.call("resume",job=job)
            assert c.wait(job)["eta_ms"]==0 and c.call("contact_sheet",job=job,page=2)==complete
        finally:
            proc.stdin.close()
            assert proc.wait(timeout=10)==0
    print("Frame retries, estimates, verified holes, raw and PNG contact sheets and MCP replay PASS")
