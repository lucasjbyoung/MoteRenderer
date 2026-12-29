"""Build Meridian privately in Blender and verify native and MCP renders."""
import argparse
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(ROOT/"tests"))
from fixtures.meridian import dawn
from mcp_client import Client

CLI = ROOT/"build/mote-render"
HOST = Path(os.environ.get("BLENDER","/Applications/Blender.app/Contents/MacOS/Blender"))
ADAPTER = ROOT/"blender/mote_engine.py"
BUILDER = ROOT/"blender/atelier.py"
BASE = [str(HOST),"--factory-startup","--offline-mode","--python-exit-code","1"]
SIZE = (320,192)
SAMPLES = 16


def blender(out,step,*options,size=SIZE,samples=SAMPLES):
    args = BASE+["--background","--python",str(ADAPTER)]
    if step!="build":
        args.extend([str(out/"Meridian.blend"),"-E","MOTE"])
    args.extend(["--python",str(BUILDER),*options])
    env = dict(os.environ,MOTE_MERIDIAN=str(out),MOTE_STEP=step,BLENDER_USER_RESOURCES=str(out/"env"),
               TMPDIR=str(out),PYTHONDONTWRITEBYTECODE="1",MERIDIAN_W=str(size[0]),MERIDIAN_H=str(size[1]),
               MERIDIAN_SPP=str(samples))
    log = out/f"{step}.log"
    with log.open("x") as stream:
        result = subprocess.run(args,cwd=ROOT,stdout=stream,stderr=subprocess.STDOUT,env=env,
                                timeout=3600 if step in ("movie","playback") else 180)
    text = log.read_text()
    if result.returncode or "Traceback" in text:
        raise RuntimeError(f"Blender {step} failed. See {log}\n{text[-1100:]}")
    if step in ("movie","linear"):
        count = 96 if step=="movie" else 3
        assert text.count(f"Mote Blender published Combined {size[0]}x{size[1]} {samples} spp")==count
        assert text.count("Mote Metal samples=")>=count
        assert "Metal RT device=" in text
    if step=="compare":
        assert "Meridian Blender to CLI PASS" in text
        print("\n".join(s for s in text.splitlines() if s.startswith("Meridian ")))


def native(source,folder,size,samples):
    cmd = [CLI,"render",source,"--width",str(size[0]),"--height",str(size[1]),"--spp",str(samples),
           "--seed","42","--backend","metal","--aovs","geometry","--format","all","--output",folder]
    log = subprocess.check_output(cmd,cwd=ROOT,text=True,timeout=600)
    (folder/"render.log").write_text(log)
    assert "Mote Metal samples=" in log and "Mote Metal geometry" in log
    print(source.stem,log.splitlines()[0],log.splitlines()[-1],flush=True)


def verify(out,sources):
    args = [sys.executable,ROOT/"tools/mote_mcp.py","--max-scene-mib","64"]
    for source in sources:
        args.extend(["--scene",source])
    with subprocess.Popen(args,cwd=out,text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        try:
            c = Client(proc)
            c.send("initialize",dict(protocolVersion="2025-11-25",capabilities={},
                                     clientInfo=dict(name="meridian",version="1")))
            c.send("notifications/initialized",notify=True)
            for source in sources:
                if source.stem=="Meridian-animated":
                    job = c.call("render",scene=source.stem,time=41,spp=SAMPLES,width=SIZE[0],height=SIZE[1],
                                 aovs="geometry",format="raw")["job"]
                    assert c.wait(job)["state"]=="complete"
                    for ext in ("rgba","geom"):
                        assert c.read(job,ext)==(out/f"sequence/frame-41/frame.{ext}").read_bytes()
                    print("Meridian frame 41 resumed sequence and MCP RGBA and geometry PASS")
                    continue
                job = c.call("render",scene=source.stem,backend="metal",spp=SAMPLES,seed=42,
                             width=SIZE[0],height=SIZE[1],aovs="geometry",format="raw")["job"]
                assert c.wait(job)["state"]=="complete"
                for ext in ("rgba","geom"):
                    assert c.read(job,ext)==(out/(source.stem+"-render")/("frame."+ext)).read_bytes()
                print(source.name,"Metal CLI and MCP RGBA and geometry PASS",flush=True)
                if source.stem=="Dawn":
                    change = dict(op="replace",path="/medium/extinction",value=.04)
                    c.call("edit",scene="Dawn",changes=[dict(change,value=-1)],error=True)
                    revision = c.call("edit",scene="Dawn",revision=0,changes=[change])["revision"]
                    altered = c.call("render",scene="Dawn",revision=revision,backend="metal",spp=SAMPLES,
                                     seed=42,width=SIZE[0],height=SIZE[1],aovs="geometry",format="raw")["job"]
                    assert c.wait(altered)["state"]=="complete"
                    delta = c.call("compare",reference=job,candidate=altered)
                    assert delta["relative_l2"]>0 and c.read(job,"geom")==c.read(altered,"geom")
                    print(f'Dawn fog edit RGB relative L2 {delta["relative_l2"]:.8f}, same picking PASS')
        finally:
            proc.stdin.close()
            assert proc.wait(timeout=15)==0


def sequence(out):
    import statistics
    blender(out,"animation")
    shot = out/"Meridian-animated.mote"
    dest = out/"sequence"
    args = [CLI,"sequence",shot,"--output",dest,"--width",str(SIZE[0]),"--height",str(SIZE[1]),
            "--spp",str(SAMPLES),"--aovs","geometry","--format","raw"]
    start = time.monotonic()
    for phase,flags in (("pause",["--limit","27"]),("resume",["--resume"])):
        with (out/f"{phase}.log").open("x") as log:
            subprocess.run(["/usr/bin/time","-l",*args,*flags],stdout=log,stderr=subprocess.STDOUT,
                           cwd=ROOT,check=True,timeout=600)
        # Queue fields can precede "completed". Ignore /usr/bin/time diagnostics.
        records = (json.loads(line) for line in (out/f"{phase}.log").read_text().splitlines()
                   if line.startswith("{"))
        result, = (r for r in records if "completed" in r and "state" in r)
        expected = ("paused",27,0) if phase=="pause" else ("complete",96,27)
        assert (result["state"],result["completed"],result["reused"]) == expected, result
    records = [json.loads((dest/f"frame-{i}/result.json").read_bytes()) for i in range(1,97)]
    assert [r["time"] for r in records]==list(range(1,97))
    times = [r["render_ms"] for r in records]
    hits = sum(r["performance"]["metal"]["meshes_reused"] for r in records)
    print(f"Meridian sequence {time.monotonic()-start:.2f} s, first {times[0]:.2f}, "
          f"median {statistics.median(times):.2f}, p95 {sorted(times)[91]:.2f} ms, mesh reuse {hits}/96",flush=True)
    return shot


def native_movie(out,source):
    # Key 0 is the preceding loop pose so the opening shutter has a handle.
    doc = json.loads(source.read_bytes())
    for track in doc["animation"]["tracks"]:
        assert track["keys"][-2]["time"]==96
        track["keys"].insert(0,dict(time=0,value=track["keys"][-2]["value"]))
    doc["animation"]["shutter"]=dict(open=-.25,close=.25,slices=8,pattern="midpoint")
    path = out/"Meridian-shutter.mote"
    path.write_text(json.dumps(doc,allow_nan=False,separators=(",",":")))
    film = out/"shutter-film"
    start = time.monotonic()
    with (out/"shutter-film.log").open("x") as log:
        subprocess.run([CLI,"sequence",path,"--width","960","--height","576","--spp","256",
                        "--filter","gaussian","--output",film],stdout=log,stderr=subprocess.STDOUT,
                       cwd=ROOT,check=True,timeout=3600)
    for i in range(1,97):
        record = json.loads((film/f"frame-{i}/result.json").read_bytes())
        assert record["time"]==i and record["shutter"]["effective_slices"]==8
    print(f"96 native frames in {time.monotonic()-start:.2f} s",flush=True)
    subprocess.run(["ffmpeg","-nostdin","-loglevel","error","-framerate","24","-start_number","1",
                    "-i",film/"frame-%d/frame.png","-frames:v","96","-c:v","libx264","-crf","15",
                    "-pix_fmt","yuv420p","-movflags","+faststart","-an",out/"Meridian-shutter.mp4"],
                   check=True,timeout=180)


def finish_movie(out):
    start = time.monotonic()
    blender(out,"finish-movie",size=(960,576))
    display = out/"shutter-display"
    for i in range(1,97):
        data = json.loads((display/f"Frame-{i:04d}.json").read_bytes())
        assert data["device"]=="metal" and data["transform"]=="AgX" and data["denoise_ms"]>0
    subprocess.run(["ffmpeg","-nostdin","-loglevel","error","-framerate","24","-start_number","1",
                    "-i",display/"Frame-%04d.png","-frames:v","96","-c:v","libx264","-crf","15",
                    "-pix_fmt","yuv420p","-movflags","+faststart","-an",out/"Meridian-AgX.mp4"],
                   check=True,timeout=180)
    print(f"Meridian Metal OIDN and AgX playback copy in {time.monotonic()-start:.2f} s")


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stills",action="store_true",help="Render both studies at 1920 × 1152 and finish with AgX and Metal OIDN")
    parser.add_argument("--movie",action="store_true",help="Render 96 PNGs in Blender and encode a silent MP4 with local FFmpeg")
    parser.add_argument("--animation",action="store_true",help="Bake transform keys and interrupt and resume all 96 native frames")
    parser.add_argument("--native-movie",action="store_true",help="Add the native 180 degree shutter study and a silent MP4")
    parser.add_argument("--finish-movie",action="store_true",help="Include the native film and finish each linear EXR with Metal OIDN and AgX")
    opts = parser.parse_args()
    opts.native_movie = opts.native_movie or opts.finish_movie
    out = Path(tempfile.mkdtemp(dir=ROOT/"build",prefix="meridian-"))
    print("Meridian directory",out,flush=True)
    blender(out,"build")
    blender(out,"export",size=(960,576))
    original = out/"Meridian.mote"
    macro = out/"Dawn.mote"
    data = json.loads(original.read_bytes())
    assert len(data["instances"])>1000 and any(m["kind"]=="dielectric" for m in data["materials"])
    dawn(data)
    macro.write_text(json.dumps(data,separators=(",",":"),allow_nan=False))
    sources = [original,macro]
    for source in sources:
        native(source,out/(source.stem+"-render"),SIZE,SAMPLES)
    blender(out,"linear","-o",str(out/"Linear-####"),"-f","1,25,97")
    if opts.animation or opts.native_movie:
        sources.append(sequence(out))
    blender(out,"compare")
    verify(out,sources)
    launcher = out/"Open Meridian.command"
    command = BASE+["--python",str(ADAPTER),str(out/"Meridian.blend")]
    launcher.write_text("#!/bin/zsh\nexec "+shlex.join(command)+"\n")
    launcher.chmod(0o700)
    print("Open with",launcher,flush=True)
    if opts.stills:
        for source,mix in zip(sources,("85","90")):
            dst = out/(source.stem+"-full")
            native(source,dst,(1920,1152),1024)
            subprocess.run([CLI,"finish",dst,"--view","agx","--denoise","metal","--mix",mix,
                            "--output",out/(source.stem+"-display")],cwd=ROOT,check=True,timeout=180)
    if opts.native_movie:
        native_movie(out,out/"Meridian-animated.mote")
    if opts.finish_movie:
        finish_movie(out)
    if opts.movie:
        film = out/"film"
        film.mkdir()
        start = time.monotonic()
        blender(out,"movie","-o",str(film/"Frame-####"),"-a",size=(960,576),samples=128)
        frames = sorted(film.glob("Frame-*.png"))
        assert [p.name for p in frames]==[f"Frame-{i:04d}.png" for i in range(1,97)]
        assert frames[0].read_bytes()!=frames[24].read_bytes()
        print(f"96 Blender frames in {time.monotonic()-start:.2f} s")
        subprocess.run(["ffmpeg","-nostdin","-loglevel","error","-framerate","24","-start_number","1",
                        "-i",film/"Frame-%04d.png","-c:v","libx264","-crf","15","-pix_fmt","yuv420p",
                        "-movflags","+faststart","-an",out/"Meridian.mp4"],check=True,timeout=180)


if __name__=="__main__":
    run()
