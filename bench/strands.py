"""Measure the original Plume scene and dense grids of tapered two-point strands."""
import argparse
from array import array
import json
import math
from pathlib import Path
import runpy
from statistics import median
import struct
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT/"build/mote-render"


def grid(count):
    scene = json.loads((ROOT/"fixtures/whiskers.mote").read_bytes())
    cols = math.ceil(math.sqrt(1.6*count))
    rows = math.ceil(count/cols)
    points = []
    for i in range(count):
        row,col = divmod(i,cols)
        jitter = (.5-(row*37%113)/113)*.6
        x = 3.6*((col+.5+jitter)/cols-.5)
        y = 2.25*((row+.5)/rows-.5)
        points.extend([[round(x+dx/cols,7),round(y+dy/rows,7),0] for dx,dy in [(-.44,-.8),(.44,.8)]])
    group = dict(counts=[2]*count,points=points,widths=[1.2/cols,.2/cols]*count)
    scene.update(meshes=[dict(strands=group)],instances=[dict(mesh=0,material=0)])
    return scene


def draw(root,scene,label,width,height,spp,backend="metal",cli=CLI,quiet=False,seed=42):
    out = root/label
    start = time.monotonic()
    p = subprocess.run(["/usr/bin/time","-l",cli,"render",scene,"--backend",backend,"--width",str(width),
                        "--height",str(height),"--spp",str(spp),"--seed",str(seed),"--format","raw",
                        "--aovs","geometry","--output",out],text=True,capture_output=True,timeout=300)
    (root/(label+".log")).write_text(p.stdout+p.stderr)
    p.check_returncode()
    elapsed = time.monotonic()-start
    report = json.loads((out/"result.json").read_bytes())
    perf = report["performance"]
    gpu = perf.get("metal",{})
    rss = next(int(x.split()[0]) for x in p.stderr.splitlines() if "maximum resident set size" in x)
    film = tuple((out/("frame."+key)).read_bytes() for key in ("rgba","geom"))
    if not quiet:
        stats = f'wall {elapsed:.3f} s, RSS {rss/2**20:.2f} MiB, load {perf["load_ms"]:.2f} ms, render {report["render_ms"]:.2f} ms'
        if backend=="metal":
            assert "Mote Metal tapered strands" in p.stdout and "Mote Metal geometry pixels" in p.stdout
            stats += (f', AS {gpu["acceleration_wall_ms"]:.2f} ms / {gpu["acceleration_bytes"]} B, '
                      f'GPU beauty {gpu["beauty_ms"]:.2f} ms')
        print(label,stats,flush=True)
    return film,gpu.get("beauty_ms")


def compare_existing(root,before):
    for name,width,height in [("Studio",160,120),("Particles",240,144)]:
        scene = ROOT/f"build/app/examples/{name}.mote"
        times = [[],[]]
        ref = None
        for k in range(10):
            for i in ([1,0] if k%2 else [0,1]):
                film,gpu = draw(root,scene,f"{name}-{k}-{i}",width,height,256,cli=(before,CLI)[i],quiet=True)
                if ref is None:
                    ref = film
                assert ref==film,(name,k,i)
                times[i].append(gpu)
        print(name,"identical colour and geometry, median GPU ms",*[round(median(t),3) for t in times])


def id_differences(plume,cpu,metal):
    groups = {i+1:[j for j,n in enumerate(m["strands"]["counts"]) for _ in range(n-1)]
              for i,m in enumerate(plume["meshes"]) if "strands" in m}
    joints = other = 0
    for x,y in zip(*(struct.iter_unpack("<4f4I",f[1]) for f in (cpu,metal)),strict=True):
        if x[4:]==y[4:]:
            continue
        if (x[4:6]==y[4:6] and x[7]==y[7] and x[4] in groups and abs(x[6]-y[6])==1
                and groups[x[4]][x[6]-1]==groups[y[4]][y[6]-1]):
            joints+=1
        else:
            other+=1
    return joints,other


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before",type=Path,help="Also compare Studio and Particles against a saved build with its src directory")
    args = parser.parse_args()
    root = Path(tempfile.mkdtemp(dir=ROOT/"build",prefix="strands-"))
    print("Output",root,flush=True)
    if args.before:
        compare_existing(root,args.before.resolve(strict=True))
    path = root/"Plume.mote"
    plume = runpy.run_path(str(ROOT/"fixtures/plume.py"))["scene"]()
    path.write_text(json.dumps(plume,separators=(",",":")))
    cpu,_ = draw(root,path,"plume-cpu",320,200,8,"cpu")
    metal,_ = draw(root,path,"plume-metal",320,200,8)
    a,b = (array("f",f[0]) for f in (cpu,metal))
    error = math.dist(a,b)/math.sqrt(sum(x*x for i,x in enumerate(a) if i%4!=3))
    joints,other = id_differences(plume,cpu,metal)
    print("Plume relative L2",error,"joint ID differences",joints,"other ID differences",other)
    assert math.isfinite(error)
    for count in (10000,100000):
        path = root/f"Grid-{count}.mote"
        path.write_text(json.dumps(grid(count),separators=(",",":")))
        film,_ = draw(root,path,f"grid-{count}",160,100,4)
        hits = [x[6] for x in struct.iter_unpack("<4f4I",film[1]) if x[4]]
        assert hits and min(hits)>0 and count*.95<max(hits)<=count
        assert film==draw(root,path,f"repeat-{count}",160,100,4)[0]
        print(count,len(hits),"centre hits, exact Metal colour and geometry replay")


if __name__=="__main__":
    run()
