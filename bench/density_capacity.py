"""Measure a fixed optical depth at several occupancies, including MCP paging."""
from array import array
import json
import math
from pathlib import Path
from statistics import median
import subprocess
import sys
import tempfile

from strands import ROOT, draw

sys.path.insert(0, str(ROOT / "tests"))
from mcp_client import Client


def fixture(folder, layers):
    scene = json.loads((ROOT/"fixtures/studio.mote").read_bytes())
    scene.pop("light")
    scene["camera"].update(eye=[0,0,2],right=[.0001,0,0],up=[0,.0001,0])
    scene.update(width=128, height=80, instances=[dict(mesh=0,material=0,mask=0)],
                 environment=dict(width=1,height=1,pixels=[[1,1,1]]))
    # Densities are constant on XY slices. Each occupied column integrates
    # to one in the axial limit regardless of the number of occupied layers.
    n = 64**2 * layers
    cells = [64//layers]*n + [0]*(64**3-n)
    scene["medium"] = dict(center=[0,0,0],size=[1,1,1],extinction=.8,albedo=0,g=0,
                           density=dict(profile="custom",resolution=[64]*3,values=cells))
    path = folder/f"slab{layers}.mote"
    path.write_text(json.dumps(scene))
    return path


def replay(path, reference):
    # Use the first and last pages and an actual edit of the final cell.
    proc = subprocess.Popen([sys.executable,ROOT/"tools/mote_mcp.py","--scene",path],
                            cwd=path.parent,text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE)
    try:
        c = Client(proc)
        c.send("initialize",dict(protocolVersion="2025-11-25",capabilities={},
                                 clientInfo=dict(name="density",version="1")))
        c.send("notifications/initialized",notify=True)
        def call(tool, **args):
            return c.call(tool,scene=path.stem,**args)
        key = "/medium/density/values"
        first = call("inspect",path=key,limit=8)
        assert first["count"]==64**3 and first["value"]==[16]*8 and first["next"]==8
        rev = call("edit",changes=[dict(op="replace",path=key+"/262143",value=2)])["revision"]
        last = call("inspect",path=key,revision=rev,offset=64**3-2)
        assert last["next"] is None and last["value"]==[0,2]
        assert call("validate",revision=rev)["medium_stats"]["density"]["active_cells"]==4*64**2+1
        assert json.loads(c.snapshot(path.stem))==json.loads(path.read_bytes())
        job = call("render",backend="metal",format="raw",spp=32,seed=42,aovs="geometry")["job"]
        assert c.wait(job)["state"]=="complete"
        assert (c.read(job,"rgba"),c.read(job,"geom"))==reference
        print("MCP first and last pages, cell edit, original snapshot and raw replay PASS")
    finally:
        proc.stdin.close()
        assert proc.wait(timeout=10)==0


def capacity(folder):
    layers = (4,16,64)
    paths = {k:fixture(folder,k) for k in layers}
    times = {k:[] for k in layers}
    films, sizes = {}, {}
    for i in range(6):
        for k in layers[i%3:]+layers[:i%3]:
            label = f"field-{k}-{i}"
            film, gpu = draw(folder,paths[k],label,128,80,32,quiet=True)
            report = json.loads((folder/label/"result.json").read_bytes())
            stats = report["medium_stats"]["density"]
            assert stats["bytes"]==4*64**3 and stats["active_cells"]==k*64**2
            assert stats["active_tiles"]==64*k and stats["tile_count"]==4096
            assert stats["storage"]=="auto" and stats["layout"]==("sparse" if k<=16 else "dense")
            assert stats["render_bytes"]==(4*(4096+64*k*64) if k<=16 else stats["bytes"])
            sizes[k]=stats["render_bytes"]//1024
            if i:
                assert film==films[k]
                times[k].append(gpu)
            else:
                films[k]=film
    for k in layers:
        error = max(abs(x-math.exp(-.8)) for i,x in enumerate(array("f",films[k][0])) if i%4!=3)
        # Near-axial path deviation below 1e-8. Allow for FP32 summation.
        assert error<2e-6
        print(f"{100*k/64:g}% occupied, {sizes[k]} KiB render grid, median GPU {median(times[k]):.3f} ms, max error {error:.3g}")
    replay(paths[4],films[4])


def thermal_capacity(folder):
    # Aim the whole film down the last XY column. Only the very last cell
    # emits, testing both the maximum sparse word offset and lane 63.
    path = fixture(folder,64)
    scene = json.loads(path.read_bytes())
    scene["camera"]["eye"] = [.5-1/128,.5-1/128,2]
    scene.update(width=16,height=16)
    fog = scene["medium"]
    fog.update(extinction=0,temperature=dict(values=[0]*(64**3-1)+[3000],strength=1))
    expected = [1+c/64 for c in (1.769931078,.8447036743,.2706384659)]
    refs = {}
    for storage in ("dense","sparse"):
        fog["density"]["storage"] = storage
        path.write_text(json.dumps(scene))
        for backend in ("cpu","metal"):
            label = f"capacity-{storage}-{backend}"
            film,_ = draw(folder,path,label,16,16,8,backend=backend,quiet=True)
            report = json.loads((folder/label/"result.json").read_bytes())["medium_stats"]
            assert report["temperature"]["extra_bytes"]==12*64**3
            assert report["density"]["render_bytes"]==16*64**3+(16384 if storage=="sparse" else 0)
            assert refs.setdefault(backend,film)==film
            error = max(abs(v-expected[i%4]) for i,v in enumerate(array("f",film[0])) if i%4!=3)
            assert error<2e-6,error
            print(label,"last cell, max error",error)
    with subprocess.Popen([sys.executable,ROOT/"tools/mote_mcp.py","--scene",path],
                          cwd=folder,text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        c = Client(proc)
        c.send("initialize",dict(protocolVersion="2025-11-25",capabilities={},
                                 clientInfo=dict(name="thermal-capacity",version="1")))
        c.send("notifications/initialized",notify=True)
        key = "/medium/temperature/values"
        last = c.call("inspect",scene=path.stem,path=key,offset=64**3-2)
        assert last["next"] is None and last["value"]==[0,3000]
        rev = c.call("edit",scene=path.stem,changes=[dict(op="replace",path=key+"/262143",value=0)])["revision"]
        for version in (rev,0):
            job = c.call("render",scene=path.stem,revision=version,backend="metal",format="raw",
                         spp=8,seed=42,aovs="geometry")["job"]
            assert c.wait(job)["state"]=="complete"
            assert c.read(job,"geom")==refs["metal"][1]
            data = c.read(job,"rgba")
            if version==0:
                assert data==refs["metal"][0]
            else:
                assert all(v==1 for v in array("f",data))
        print("Final temperature page, dark edit and exact original MCP replay PASS")


if __name__=="__main__":
    with tempfile.TemporaryDirectory(dir=ROOT/"build") as tmp:
        capacity(Path(tmp))
        thermal_capacity(Path(tmp))
