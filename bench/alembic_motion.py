"""Time the original Sail cache. Compare animated, static and replayed linear films."""
from array import array
import argparse
import json
import math
import os
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
import tempfile
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
from mcp_client import Client

CLI = ROOT / "build/mote-render"
SETTINGS = dict(backend="metal", width=320, height=200, spp=16, seed=42,
                hit_order="stable", format="raw", aovs="geometry")


def render(work, scene, name, frame=None):
    flags = [s for k,v in SETTINGS.items() for s in ("--"+k.replace("_","-"),str(v))]
    if frame is not None:
        flags.extend(["--time",str(frame)])
    start = perf_counter()
    subprocess.run([CLI,"render",scene,*flags,"--output",work/name],check=True,stdout=subprocess.PIPE)
    elapsed = (perf_counter()-start)*1000
    return elapsed, tuple((work/name/("frame."+ext)).read_bytes() for ext in ("rgba","geom"))


def replay(work, cache, shot, expected):
    source = work / "Sail.abc"
    shutil.copyfile(cache,source)
    with subprocess.Popen([sys.executable,ROOT/"tools/mote_mcp.py","--scene",source,"--max-scene-mib","32"],
                          text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE,cwd=work) as proc:
        try:
            c = Client(proc)
            c.send("initialize",dict(protocolVersion="2025-11-25",capabilities={},
                                     clientInfo=dict(name="sail",version="1")))
            c.send("notifications/initialized",notify=True)
            source.unlink()
            start = perf_counter()
            revision = c.call("import_abc",scene="Sail",mode="animation",fps="24",seconds=.5)["revision"]
            converted = perf_counter()-start
            data = c.snapshot("Sail",revision)
            assert data==shot, "MCP must preserve original native decimal precision"
            for frame,control in expected.items():
                job = c.call("render",scene="Sail",revision=revision,time=frame,**SETTINGS)["job"]
                assert c.wait(job)["state"]=="complete"
                assert tuple(c.read(job,k) for k in ("rgba","geom"))==control
            print(f"Frozen MCP conversion {converted*1000:.1f} ms, {len(data)} bytes paged, "
                  f"{len(expected)} exact colour and geometry frames PASS")
        finally:
            proc.stdin.close()
            assert proc.wait(timeout=10)==0


def benchmark(work, cache):
    source = work/"gust.mote"
    times = []
    for i in range(4):
        start = perf_counter()
        raw = subprocess.check_output([CLI,"import-abc",cache,"--mode","animation","--seconds",".5"])
        times.append((perf_counter()-start)*1000)
        if not i:
            source.write_bytes(raw)
            shot = json.loads(raw)
        else:
            assert json.loads(raw)==shot
    print(f"Sail full shot {len(raw)} bytes, first {times[0]:.1f} ms, median next three "
          f"{statistics.median(times[1:]):.1f} ms, including CLI and helper")
    expected = {}
    for frame in (1,7.5,13,25):
        elapsed,film = render(work,source,"motion-"+str(frame),frame)
        expected[frame] = film
        # Hold the full clip's rig fixed. A pose bakes the mirrored transform
        # into the mesh, with nearest normals instead of interpolation.
        pose = json.loads(subprocess.check_output([CLI,"import-abc",cache,"--seconds",str((frame-1)/24)]))
        fixed = dict(shot,meshes=pose["meshes"],instances=pose["instances"])
        del fixed["animation"]
        still = work/"fixed.mote"
        still.write_text(json.dumps(fixed))
        _,control = render(work,still,"pose-"+str(frame))
        pairs = list(zip(array("f",film[0]),array("f",control[0]),strict=True))
        error = math.sqrt(sum((x-y)**2 for i,(x,y) in enumerate(pairs) if i%4!=3) /
                          sum(y*y for i,(_,y) in enumerate(pairs) if i%4!=3))
        ids = sum(film[1][i:i+8]!=control[1][i:i+8] for i in range(16,len(film[1]),32))
        assert math.isfinite(error)
        if frame==7.5:
            # Isolate the normal policy. Use the baked position and lighting
            # from the pose but interpolate adjacent world-space unit normals.
            adjacent=[]
            for k in (7,8):
                doc=json.loads(subprocess.check_output([CLI,"import-abc",cache,"--seconds",str((k-1)/24)]))
                adjacent.append(doc["meshes"][0]["normals"]["values"])
            normals=fixed["meshes"][0]["normals"]
            def halfway(a,b):
                s=[x+y for x,y in zip(a,b,strict=True)]
                return [x/math.hypot(*s) for x in s]
            normals["values"]=[halfway(a,b) for a,b in zip(*adjacent,strict=True)]
            still.write_text(json.dumps(fixed))
            _,corrected=render(work,still,"interpolated")
            aligned=list(zip(array("f",film[0]),array("f",corrected[0]),strict=True))
            aligned_error=math.sqrt(sum((x-y)**2 for i,(x,y) in enumerate(aligned) if i%4!=3) /
                                    sum(y*y for i,(_,y) in enumerate(aligned) if i%4!=3))
            print(f"Independent interpolated normals RGB relative L2 {aligned_error:.5g}")
        print(f"Frame {frame} CLI {elapsed:.1f} ms, pose RGB relative L2 {error:.5g}, object/material changes {ids}")
    assert len({film[0] for film in expected.values()})==4
    replay(work,cache,raw,expected)


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sail",type=Path,help="Sail.abc from tests/alembic_import.py --fixtures")
    os.environ["BLENDER"]="/unavailable"
    with tempfile.TemporaryDirectory(prefix="bench-sail-",dir=ROOT/"build") as tmp:
        benchmark(Path(tmp),parser.parse_args().sail.resolve(strict=True))
