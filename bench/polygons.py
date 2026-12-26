"""Time end-to-end native mesh import separately from rendering and app preview."""
from pathlib import Path
import json
import os
import statistics
import subprocess
import sys
import tempfile
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"fixtures"))
from spiral import generate


def run(work):
    program=ROOT/"build/mote-render"
    env=dict(os.environ,BLENDER="/unavailable")
    points,faces=generate(work)
    print(f"Spiral {points} points {faces} triangles")
    images={}
    for mode in ("flat","smooth"):
        baseline=None
        for ext in ("ply","stl"):
            path=work/("Spiral."+ext)
            times=[]
            for i in range(6):
                start=time.monotonic()
                scene=subprocess.check_output([program,"import-"+ext,path,"--normals",mode],
                                              cwd=work,env=env,timeout=30)
                times.append(1000*(time.monotonic()-start))
                if baseline is None:
                    baseline=scene
                assert scene==baseline
            mesh=json.loads(scene)["meshes"][0]
            assert len(mesh["vertices"])==points and len(mesh["indices"])==3*faces
            if mode=="smooth":
                assert len(mesh["normals"]["values"])==points
            else:
                assert "normals" not in mesh
            frozen=work/(mode+"-"+ext+".mote")
            frozen.write_bytes(scene)
            out=work/frozen.stem
            subprocess.run([program,"render",frozen,"--backend","metal","--width","320","--height","200",
                            "--seed","42","--spp","32","--aovs","geometry","--format","all","--output",out],
                           env=env,cwd=work,check=True,timeout=60,stdout=subprocess.DEVNULL)
            film=[(out/("frame."+name)).read_bytes() for name in ("rgba","geom")]
            assert images.setdefault(mode,film)==film
            render=json.loads((out/"result.json").read_bytes())["render_ms"]
            print(f"{ext} {mode}, file {path.stat().st_size} bytes, scene {len(scene)} bytes, "
                  f"first {times[0]:.2f} ms, median of five {statistics.median(times[1:]):.2f} ms, "
                  f"Metal render {render:.2f} ms")
    assert images["smooth"][0]!=images["flat"][0]
    print("Matching PLY/STL snapshots, linear films and geometry, distinct smoothing PASS")


if __name__=="__main__":
    with tempfile.TemporaryDirectory(dir=ROOT/"build",prefix="polygon-bench-") as name:
        run(Path(name))
