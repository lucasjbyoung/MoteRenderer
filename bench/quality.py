"""Benchmark the layered studio through stdio without transferring trial frames."""
import argparse
import filecmp
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tests"))
from mcp_client import Client

parser=argparse.ArgumentParser()
parser.add_argument("--large",action="store_true",help="Save a 960 x 600 Metal preview, raw film and optional EXR, then compare a direct CLI replay")
opts=parser.parse_args()
folder=Path(tempfile.mkdtemp(dir=ROOT/"build",prefix="quality-"))
print(folder,flush=True)
source=folder/"glaze.mote"
source.write_bytes(subprocess.check_output([sys.executable,ROOT/"fixtures/glaze.py"]))
with subprocess.Popen([sys.executable,ROOT/"tools/mote_mcp.py","--scene",source],cwd=folder,text=True,
                      stdin=subprocess.PIPE,stdout=subprocess.PIPE) as server:
    try:
        c=Client(server)
        c.send("initialize",dict(protocolVersion="2025-11-25",capabilities={},clientInfo=dict(name="quality",version="1")))
        c.send("notifications/initialized",notify=True)
        catalog=c.call("describe",section="performance")
        assert "beauty_ms" in catalog["performance"]["metal"]

        def render(spp,seed=42,scale=1):
            start=time.monotonic()
            job=c.call("render",scene="glaze",backend="metal",width=320*scale,height=200*scale,spp=spp,seed=seed,
                       format="all" if scale>1 else "raw")["job"]
            while time.monotonic()-start<180:
                status=c.call("status",job=job)
                if status["state"]!="running":
                    break
                time.sleep(.05)
            assert status["state"]=="complete" and status["completed"]==spp,status
            gpu=status["performance"]["metal"]
            assert gpu["beauty_ms"]>0 and "layered" in gpu
            print(f"Job {job} at {status['width']} x {status['height']}, {spp} spp, seed {seed}, "
                  f"{gpu['beauty_commands']} beauty commands {gpu['beauty_ms']:.3f} ms, "
                  f"native {status['render_ms']:.3f} ms",flush=True)
            (folder/f"job-{job}.json").write_text(json.dumps(status,indent=2)+"\n")
            if scale>1:
                (folder/"result.json").write_text(json.dumps(status,indent=2)+"\n")
                for ext in status["outputs"]:
                    (folder/f"frame.{ext}").write_bytes(c.read(job,ext))
            return job

        ref=render(2048,seed=131)
        previous=float("inf")
        for spp in (32,128,512):
            candidate=render(spp)
            reports=[]
            for crop in ({},dict(region=[80,50,160,100])):
                before=time.monotonic()
                metrics=c.call("compare",reference=ref,candidate=candidate,**crop)
                duration=(time.monotonic()-before)*1000
                reports.append(metrics)
                print(f"{metrics['region']} L2 {metrics['relative_l2']:.8g} RMSE {metrics['rmse']:.8g} "
                      f"compare {duration:.3f} ms",flush=True)
            (folder/f"error-{spp}.json").write_text(json.dumps(reports,indent=2)+"\n")
            assert 0<reports[0]["relative_l2"]<previous
            previous=reports[0]["relative_l2"]
        repeat=render(512)
        assert not c.call("compare",reference=candidate,candidate=repeat)["different_pixels"]
        assert c.read(candidate,"rgba")==c.read(repeat,"rgba")
        print("MCP frame comparison and raw replay PASS",flush=True)
        if opts.large:
            render(1024,scale=3)
            assert (folder/"frame.rgba").stat().st_size==960*600*16
    finally:
        server.stdin.close()
        assert server.wait(timeout=10)==0

if opts.large:
    # Replay after the server closes. Only the frozen snapshot and the
    # exported result directory are needed by the standalone process.
    cli=ROOT/"build/mote-render"
    replay=folder/"standalone"
    with (folder/"standalone.log").open("w") as stream:
        subprocess.run([cli,"render",source,"--backend","metal","--width","960","--height","600",
                        "--spp","1024","--seed","42","--format","raw","--output",replay],
                       stdout=stream,check=True,timeout=180)
    report=json.loads(subprocess.check_output([cli,"compare",folder,replay]))
    assert report["different_pixels"]==0 and report["pixels"]==960*600
    assert filecmp.cmp(folder/"frame.rgba",replay/"frame.rgba",shallow=False)
    print("960 x 600 standalone vs MCP exact raw replay PASS")
