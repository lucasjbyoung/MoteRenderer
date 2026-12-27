"""Time binary PLY and STL publication with staged native readback and separate Assimp validation."""
import argparse
import json
from pathlib import Path
import runpy
import subprocess
import tempfile

from gltf_export import ROOT, exercise, grid


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli",type=Path,default=ROOT/"build/mote-render")
    parser.add_argument("--repeats",type=int,default=5)
    args = parser.parse_args()
    assert 1<=args.repeats<=20
    with tempfile.TemporaryDirectory(dir=ROOT/"build") as folder:
        work = Path(folder)
        runpy.run_path(str(ROOT/"fixtures/spiral.py"))["generate"](work)
        spiral = work/"Spiral.mote"
        spiral.write_bytes(subprocess.check_output([args.cli,"import-ply",work/"Spiral.ply"]))
        model = work/"Grid.mote"
        model.write_text(json.dumps(grid(112)))
        for source in (spiral,model):
            exercise(args.cli,source,work,args.repeats,("ply","stl"))
        model.write_text(json.dumps(grid(128)))
        for fmt in ("ply","stl"):
            plan = json.loads(subprocess.check_output([args.cli,"export-scene",model,"--format",fmt,"--allow-lossy"]))
            assert plan["triangles"]==262144 and plan["blocked"] and not plan["ready"]
