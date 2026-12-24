"""Time look selection and replay over a real local stdio session."""
import json
from pathlib import Path
from statistics import median
import subprocess
import sys
import tempfile
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tests"))
from mcp_client import Client

source=ROOT/"fixtures/studio.mote"
xml=(ROOT/"fixtures/editions.mtlx").read_text()
cases=[dict(look="gallery"),dict(look="colours"),dict(look="colours",variants=[{"set":"colour","variant":"teal"}])]
folder=Path(tempfile.mkdtemp(dir=ROOT/"build",prefix="looks-"))
print(folder,flush=True)
with subprocess.Popen([sys.executable,ROOT/"tools/mote_mcp.py","--scene",source],
                      cwd=folder,text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as server:
    try:
        client=Client(server)
        client.send("initialize",dict(protocolVersion="2025-11-25",capabilities={},
                                     clientInfo=dict(name="look-benchmark",version="1")))
        client.send("notifications/initialized",notify=True)

        def materialx(action,**args):
            return client.call("materialx",scene="studio",action=action,**args)

        def timed(function,*args,**kwargs):
            start=time.monotonic()
            response=function(*args,**kwargs)
            return response,(time.monotonic()-start)*1000

        def render(rev):
            job=client.call("render",scene="studio",revision=rev,format="all",backend="metal",spp=32)["job"]
            result=client.wait(job)
            assert result["state"]=="complete",result
            return job

        samples=[[] for case in cases]
        images={}
        for trial in range(3):
            for i in range(len(cases)):
                index=(i+trial)%len(cases)
                opts=cases[index]
                report,inspect=timed(materialx,"inspect",xml=xml,**opts)
                applied,apply=timed(materialx,"apply",xml=xml,**opts)
                rev=applied["revision"]
                job,submit=timed(render,rev)
                raw=client.read(job,"rgba")
                assert images.setdefault(index,raw)==raw
                samples[index].append((inspect,apply,submit))
                if trial:
                    continue
                (folder/f"{index}.png").write_bytes(client.read(job,"png"))
                (folder/f"{index}.mote").write_bytes(client.snapshot("studio",rev))
                flat=materialx("export",revision=rev,look="flat")
                restore=materialx("apply",xml=flat["xml"],look="flat")["revision"]
                assert client.read(render(restore),"rgba")==raw
                assert len(report["materials"])==(1 if index==0 else 2)
        assert len(set(images.values()))==3
        print("Median inspect / apply / submit to complete (ms), three trials, Metal 160x120, 32 spp, seed 42")
        for case,rows in zip(cases,samples):
            print(json.dumps(case),*[f"{median(column):.3f}" for column in zip(*rows)])
        print("Distinct looks, exact repeats and resolved XML replay PASS")
    finally:
        server.stdin.close()
        assert server.wait(timeout=10)==0
