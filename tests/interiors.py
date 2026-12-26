"""Nested native glass through both public entry points. See boundaries.mm for the slab oracle."""
from array import array
import json
import math
from pathlib import Path
import subprocess
import sys

from mcp_client import Client

ROOT=Path(__file__).resolve().parents[1]


def exercise(work,command):
    path=ROOT/"fixtures/tidepool.mote"
    probe=work/"layers.mote"
    doc=json.loads(path.read_bytes())
    # Equal, tangent, partly overlapping and sub-offset gaps are ambiguous.
    for size,x in [(1,0),(.5,.5),(.5,.75),(.5,1.5),(.5,.4999999)]:
        candidate=json.loads(path.read_bytes())
        candidate["instances"]=candidate["instances"][:2]
        candidate["instances"][1]["transform"]=[[size,0,0],[0,size,0],[0,0,size],[x-.49,1,0]]
        probe.write_text(json.dumps(candidate))
        command("validate",probe,fail=True)
    probe.write_text(json.dumps(dict(doc,medium=dict(extinction=.1,albedo=.5,g=0))))
    command("validate",probe,fail=True)
    opts=dict(width=96,height=60,spp=32,seed=42,aovs="geometry",format="raw")
    def render(scene,label,backend):
        output=work/label
        args=[item for k,v in opts.items() for item in ("--"+k,str(v))]
        command("render",scene,"--output",output,"--backend",backend,*args)
        return [(output/("frame."+ext)).read_bytes() for ext in ("rgba","geom")]

    with subprocess.Popen([sys.executable,ROOT/"tools/mote_mcp.py","--scene",path],
                          cwd=work,text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        try:
            c=Client(proc)
            c.send("initialize",dict(protocolVersion="2025-11-25",capabilities={},
                                     clientInfo=dict(name="glass-test",version="1")))
            c.send("notifications/initialized",notify=True)
            schema=c.call("describe",section="snapshot")["snapshot"]
            assert schema==json.loads(command("schema"))["snapshot"]
            spec=schema["properties"]["materials"]["items"]["properties"]
            assert "enclosing glass" in spec["ior"]["description"]
            assert c.call("inspect",scene="tidepool",path="/materials")["value"]==doc["materials"]
            def replace(key,value):
                return dict(op="replace",path=key,value=value)
            for invalid in (replace("/materials/0/ior",1),replace("/materials/1/absorption",[-1,0,0]),
                            replace("/instances/1/transform",doc["instances"][0]["transform"])):
                c.call("edit",scene="tidepool",changes=[invalid],error=True)
            def replay(revision,source):
                frames=[]
                for backend in ("cpu","metal"):
                    raw,geom=render(source,f"glass-{revision}-{backend}",backend)
                    job=c.call("render",scene="tidepool",revision=revision,backend=backend,**opts)["job"]
                    assert c.wait(job)["state"]=="complete"
                    assert c.read(job,"rgba")==raw and c.read(job,"geom")==geom
                    frames.append(array("f",raw))
                a,b=frames
                rgb=[i for i in range(len(a)) if i%4!=3]
                err=math.sqrt(sum((a[i]-b[i])**2 for i in rgb)/sum(a[i]**2 for i in rgb))
                print(f"Tidepool revision {revision} CPU/Metal linear RGB L2 {err:.8g}")
                # Independent analytic thresholds live in boundaries.mm.
                # Keep the off-axis, finite-sample backend comparison separate.
                assert err<1.e-4
                return raw,geom
            original,geometry=replay(0,path)
            changes=[replace("/materials/1/ior",1.52),replace("/materials/0/absorption",[.05,.9,.15])]
            rev=c.call("edit",scene="tidepool",changes=changes)["revision"]
            for change in changes:
                assert c.call("inspect",scene="tidepool",revision=rev,path=change["path"])["value"]==change["value"]
            probe.write_bytes(c.snapshot("tidepool",rev))
            edited,unchanged=replay(rev,probe)
            assert edited!=original and unchanged==geometry
            assert render(path,"glass-repeat","metal")==[original,geometry]
        finally:
            proc.stdin.close()
            assert proc.wait(timeout=10)==0
    print("Nested sphere validation, absolute index, absorption, geometry and MCP replay PASS")
