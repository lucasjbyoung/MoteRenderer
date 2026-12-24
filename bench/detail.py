"""Displacement setup, render cost and raw RGB change with refinement level."""
from array import array
import json
import math
from pathlib import Path
import re
import statistics
import subprocess
import sys
import tempfile
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tests"))
from mcp_client import Client
sys.path.insert(0,str(ROOT/"fixtures"))
from relief import depth_scene, grid, reference_depths

work=Path(tempfile.mkdtemp(prefix="detail-",dir=ROOT/"build"))
print(work,flush=True)
source=work/"panel.mote"
source.write_bytes(subprocess.check_output([sys.executable,ROOT/"fixtures/relief.py"]))
xml=(ROOT/"fixtures/relief.mtlx").read_text()
with subprocess.Popen([sys.executable,ROOT/"tools/mote_mcp.py","--scene",source],cwd=work,
                      text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as server:
    try:
        c=Client(server)
        c.send("initialize",dict(protocolVersion="2025-11-25",capabilities={},clientInfo=dict(name="detail",version="1")))
        c.send("notifications/initialized",notify=True)
        rev=c.call("materialx",scene="panel",action="apply",xml=xml,index=1)["revision"]
        frozen=work/"rings.mote"
        frozen.write_bytes(c.snapshot("panel",rev))
        start=time.monotonic()
        job=c.call("render",scene="panel",revision=rev,spp=512,format="all",backend="metal",aovs="geometry")["job"]
        while True:
            status=c.call("status",job=job)
            if status["state"]!="running":
                break
            assert time.monotonic()-start<120
            time.sleep(.02)
        print(f"MCP submit to complete {time.monotonic()-start:.3f} s",status.get("refinement_stats"),flush=True)
        assert status["state"]=="complete",status
        rgba=c.read(job,"rgba")
    finally:
        server.stdin.close()
        assert server.wait(timeout=10)==0

cli=ROOT/"build/mote-render"
with (work/"preview.log").open("w") as stream:
    subprocess.run([cli,"render",frozen,"--spp","512","--backend","metal","--format","all","--aovs","geometry",
                    "--output",work/"preview"],stdout=stream,check=True)
def check_framing(dest):
    # The panel should be visible against the receiver. A directly visible
    # back-facing rectangle would otherwise masquerade as a black triangle.
    data=array("I",(dest/"frame.geom").read_bytes())
    assert set(data[4::8])=={1,2} and not any(data[7::8]),"Unexpected background or emitter in frame"


check_framing(work/"preview")
assert rgba==(work/"preview/frame.rgba").read_bytes()
print("480x320 512 spp Metal MCP and CLI beauty byte-identical",flush=True)


def relative(data,reference):
    x,y=array("f",data),array("f",reference)
    return math.sqrt(math.fsum((a-b)**2 for i,(a,b) in enumerate(zip(x,y)) if i%4!=3)/
                     math.fsum(b*b for i,b in enumerate(y) if i%4!=3))


def render(level,backend,trial):
    doc=json.loads(frozen.read_bytes())
    doc["meshes"][1]["refinement"]["levels"]=level
    path=work/f"{backend}-{level}-{trial}"
    src=path.with_suffix(".mote")
    src.write_text(json.dumps(doc))
    log=subprocess.check_output([cli,"render",src,"--width","144","--height","96","--spp","32","--backend",backend,
                                 "--format","raw","--output",path],text=True)
    path.with_suffix(".log").write_text(log)
    result=json.loads((path/"result.json").read_text())
    stats=result["refinement_stats"]
    assert stats["triangles"]==2+2*4**level and stats["displaced_instances"]==1
    def commands(pattern):
        return sum(map(float,re.findall(pattern,log)))
    return (path/"frame.rgba").read_bytes(),(result["render_ms"],stats["prepare_ms"],commands(r"GPU=([.0-9]+) ms"),
           commands(r"build wall=([.0-9]+) ms"),commands(r"command=([.0-9]+) ms"))


print("144x96, 32 spp, seed 42, CPU and Metal. Median of three per level (ms).")
print("level triangles native prep offset_gpu as_wall path_gpu CPU_ms CPU/Metal_L2 change_vs_7")
reference=None
for level in (7,6,5,4):
    rows=[]
    frame=None
    for i in range(3):
        gpu,times=render(level,"metal",i)
        cpu,cost=render(level,"cpu",i)
        if frame:
            assert frame==gpu,"Metal repeat changed"
        frame=gpu
        if reference is None:
            reference=gpu
        error=relative(gpu,cpu)
        assert error<.01,error
        rows.append((*times,cost[0],error,relative(gpu,reference)))
    print(level,2+2*4**level,*[f"{statistics.median(col):.7g}" for col in zip(*rows)],flush=True)


def depth_error(material,n,level):
    doc=depth_scene(material,n,level)
    output=work/f"depth-{level}"
    path=output.with_suffix(".mote")
    path.write_text(json.dumps(doc))
    log=subprocess.check_output([cli,"render",path,"--format","raw","--aovs","geometry","--spp","1",
                                 "--backend","metal","--output",output],text=True)
    output.with_suffix(".log").write_text(log)
    stats=json.loads((output/"result.json").read_bytes())["refinement_stats"]
    assert stats["triangles"]==2*4**level
    measured=array("f",(output/"frame.geom").read_bytes())[::8]
    assert len(measured)==n*n and all(4.91999<=v<=5.08001 for v in measured)
    errors=[a-b for a,b in zip(measured,reference_depths(n))]
    rms=math.sqrt(math.fsum(e*e for e in errors)/len(errors))
    high=max(map(abs,errors))
    # Taylor remainder with Hessian norm <= .08*57^2 on each UV triangle
    # and squared diameter 2/4^level. Divide by the minimum axial slope.
    bound=.08*57**2/(4**level*(1-.08*57*math.sqrt(2)*.26/2.96))
    assert high<=bound+1.e-5
    print(f"{level} {stats['triangles']} RMS {1000*rms:.6f} max {1000*high:.6f} mm "
          f"prep {stats['prepare_ms']:.3f} ms",flush=True)
    return rms


print("97x97 Metal axial depth vs continuous height, millimetres")
previous=math.inf
for level in range(4,10):
    result=depth_error(json.loads(frozen.read_bytes())["materials"][1],97,level)
    assert result<previous
    previous=result


# The original artistic camera, same rays and materials. Compare against a
# denser finite surface, separately from the independent scalar depth oracle.
dense={}
for level in (8,9):
    uv,ix=grid(level)
    doc=json.loads(frozen.read_bytes())
    panel=doc["meshes"][1]
    panel.update(vertices=[[2.96*(u-.5),0,2.96*(.5-v)] for u,v in uv],indices=ix,
                 uv_sets=[dict(name="st",values=uv,indices=ix)])
    path=work/f"dense-{level}.mote"
    path.write_text(json.dumps(doc))
    dest=work/f"dense-{level}"
    with dest.with_suffix(".log").open("w") as stream:
        subprocess.run([cli,"render",path,"--width","144","--height","96","--spp","32","--backend","metal",
                        "--output",dest,"--format","raw"],stdout=stream,check=True)
    dense[level]=(dest/"frame.rgba").read_bytes()
    stats=json.loads((dest/"result.json").read_bytes())["refinement_stats"]
    assert stats["triangles"]==2+2*4**level
for level,pixels in ((7,reference),(8,dense[8])):
    print(f"Metal linear L2 at {level} vs effective level 9 = {relative(pixels,dense[9]):.7g}",flush=True)

if "--large" in sys.argv:
    for trial in range(2):
        dest=work/f"large-{trial}"
        with dest.with_suffix(".log").open("w") as stream:
            subprocess.run([cli,"render",work/"dense-9.mote","--width","960","--height","640","--spp","512",
                            "--backend","metal","--output",dest,"--format","raw" if trial else "all",
                            "--aovs","none" if trial else "geometry"],stdout=stream,check=True)
        print("960x640 512 spp",json.loads((dest/"result.json").read_bytes()),flush=True)
    check_framing(work/"large-0")
    assert (work/"large-0/frame.rgba").read_bytes()==(work/"large-1/frame.rgba").read_bytes()
    print("Large dense relief exact Metal replay, with and without geometry output PASS")
