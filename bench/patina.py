"""Render a connected MaterialX study via MCP, compare RGBA32F with the independent CLI."""
from pathlib import Path
import json
import subprocess
import sys
import tempfile
import time

root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/"tests"))
from mcp_client import Client

folder=Path(tempfile.mkdtemp(dir=root/"build",prefix="patina-"))
print(folder,flush=True)
xml=root/"fixtures/patina.mtlx"
original=folder/"glaze.mote"
with original.open("w") as stream:
    subprocess.run([sys.executable,root/"fixtures/glaze.py"],check=True,stdout=stream)
with subprocess.Popen([sys.executable,root/"tools/mote_mcp.py","--scene",original],
                      cwd=folder,text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as server:
    try:
        c=Client(server)
        c.send("initialize",dict(protocolVersion="2025-11-25",capabilities={},
               clientInfo=dict(name="patina",version="1")))
        c.send("notifications/initialized",notify=True)
        revision=c.call("materialx",scene="glaze",action="apply",index=4,xml=xml.read_text())["revision"]
        # Retain the decorated glaze pattern, modulated by the new patina.
        change=dict(op="add",path="/textures/0/filter",value="anisotropic8")
        image=dict(op="image",type="color3",inputs=dict(texture=0))
        mix=dict(op="mix",type="color3",inputs=dict(bg={"node":"paint"},fg={"node":"patina"},mix=.7))
        revision=c.call("edit",scene="glaze",revision=revision,changes=[
            change,dict(op="add",path="/materials/4/nodes/paint",value=image),
            dict(op="add",path="/materials/4/nodes/inlay",value=mix),
            dict(op="replace",path="/materials/4/inputs/base_color",value={"node":"inlay"})])["revision"]
        start=time.monotonic()
        snapshot=c.snapshot("glaze",revision)
        assert len(snapshot)>48*1024
        (folder/"frozen.mote").write_bytes(snapshot)
        print(f"Snapshot {len(snapshot)} bytes in {time.monotonic()-start:.3f} seconds",flush=True)
        start=time.monotonic()
        job=c.call("render",scene="glaze",revision=revision,width=960,height=600,spp=512,seed=42,
                   format="all",backend="metal")["job"]
        while True:
            state=c.call("status",job=job)
            if state["state"]!="running":
                break
            assert time.monotonic()-start<180,"Material benchmark timeout"
            time.sleep(.1)
        assert state["state"]=="complete",state
        print(f"MCP render wall {time.monotonic()-start:.3f} seconds",flush=True)
        (folder/"preview.png").write_bytes(c.read(job,"png"))
        rgba=c.read(job,"rgba")
    finally:
        server.stdin.close()
        assert server.wait(timeout=10)==0

doc=json.loads(subprocess.check_output([root/"build/pbr/env/bin/python",root/"tools/materialx_io.py",
                                        "apply",xml,"--scene",original,"--index","4"]))
doc["textures"][0]["filter"]="anisotropic8"
material=doc["materials"][4]
material["nodes"].update(paint=image,inlay=mix)
material["inputs"]["base_color"]={"node":"inlay"}
scene=folder/"patina.mote"
assert json.loads(snapshot)==doc
scene.write_text(json.dumps(doc,separators=(",",":")))
result=subprocess.run([root/"build/mote-render","render",scene,"--width","960","--height","600",
                       "--spp","512","--seed","42","--output",folder/"direct","--format","all"],
                      check=True,capture_output=True,text=True,timeout=180)
(folder/"metal.log").write_text(result.stdout)
assert "specialization procedural=1 anisotropic=1" in result.stdout and "Mote Metal samples=[" in result.stdout
assert len(rgba)==960*600*16 and rgba==(folder/"direct/frame.rgba").read_bytes()
print(result.stdout.splitlines()[-1])
print("Patina MCP versus CLI RGBA32F exact PASS")
