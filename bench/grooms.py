"""Time frozen groom loading separately from texture shading. Start with make app."""
import argparse
from array import array
import json
import math
from pathlib import Path
import runpy
from statistics import median
import subprocess
import tempfile
import time

from strands import CLI, ROOT, draw, id_differences


def conversion(root, label, args):
    times = []
    for i in range(5):
        start = time.perf_counter()
        result = subprocess.run(args,capture_output=True,check=True,timeout=60)
        times.append(1000*(time.perf_counter()-start))
        doc = json.loads(result.stdout)
        if i:
            assert doc==reference
        else:
            reference = doc
    group = doc["meshes"][1]["strands"]
    assert group["counts"]==[3,4,2] and group["ids"]==[71,19,45]
    (root/f"{label}.mote").write_bytes(result.stdout)
    print(label,"Reeds conversion wall ms including launch, first and median of next four",
          round(times[0],2),round(median(times[1:]),2),flush=True)


def quality(root, path, spp):
    cpu, metal = [draw(root,path,f"quill-{spp}-{backend}",320,200,spp,backend)[0] for backend in ("cpu","metal")]
    a,b = [array("f",film[0]) for film in (cpu,metal)]
    norm = sum(x*x for i,x in enumerate(a) if i%4!=3)
    residuals = sorted((math.dist(a[i:i+3],b[i:i+3])**2 for i in range(0,len(a),4)),reverse=True)
    total = sum(residuals)
    error = math.sqrt(total/norm)
    assert math.isfinite(error)
    joints,other = id_differences(json.loads(path.read_bytes()),cpu,metal)
    assert other==0,other
    print("Quill",spp,"spp linear RGB relative L2",error,"ten largest squared residuals / total",
          sum(residuals[:10])/total if total else 0,"adjacent segment differences",joints,flush=True)


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--usd",action="store_true",help="Also measure the optional USD stage reader")
    parser.add_argument("--blend",type=Path,help="Reeds.blend from the isolated test-blender run")
    parser.add_argument("--quality",action="store_true",help="Also compare CPU and Metal at 32 and 128 spp")
    args = parser.parse_args()
    root = Path(tempfile.mkdtemp(dir=ROOT/"build",prefix="grooms-"))
    print("Output",root,flush=True)
    if args.usd:
        conversion(root,"USD",[ROOT/"build/mote-render-usd","snapshot",ROOT/"fixtures/reeds.usda"])
    if args.blend:
        conversion(root,"Blender",[CLI,"import-scene",args.blend.resolve(strict=True),"--lighting","source"])
    make = runpy.run_path(str(ROOT/"fixtures/plume.py"))["scene"]
    paths = [root/"Plume.mote",root/"Quill.mote"]
    for i,path in enumerate(paths):
        path.write_text(json.dumps(make(roots=bool(i)),separators=(",",":")))
    for spp in ((8,32,128) if args.quality else (8,)):
        quality(root,paths[1],spp)
    times = [[],[]]
    reference = [None,None]
    for trial in range(6):
        for i in ([1,0] if trial%2 else [0,1]):
            label = f"{paths[i].stem}-{trial}"
            film,gpu = draw(root,paths[i],label,640,400,32,quiet=trial!=0)
            if not trial:
                reference[i] = film
            else:
                assert reference[i]==film, label
                times[i].append(gpu)
    assert reference[0][1]==reference[1][1] and reference[0][0]!=reference[1][0]
    print("Plume and Quill median beauty GPU ms",*[round(median(t),3) for t in times],
          "identical geometry, distinct beauty, exact repeats")


if __name__=="__main__":
    run()
