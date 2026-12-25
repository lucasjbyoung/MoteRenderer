"""Stress shared point prototypes and convert the original Meridian stardust."""
import argparse
import json
import math
from pathlib import Path
import subprocess
import tempfile
import time

ROOT=Path(__file__).resolve().parents[1]
CLI=ROOT/"build/mote-render"


def save(path,scene):
    path.write_text(json.dumps(scene,allow_nan=False,separators=(",",":")))


def grid(path,count,stagger=True):
    scene=json.loads((ROOT/"fixtures/particles.mote").read_bytes())
    side=math.ceil(math.sqrt(count))
    # The regular million-point case puts every pinhole centre in a gap.
    # Stagger each row while keeping centres inside the initial footprint.
    def row_shift(row):
        return ((row*37)%101-50)*.005 if stagger else 0
    xy=[[round(-2.5+5*(k%side+.5+row_shift(k//side))/side,7),
         round(.05+2.5*(k//side+.5)/side,7),0] for k in range(count)]
    scene["animation"]["points"]=dict(prototypes=[dict(mesh=1,material=2)],positions=xy,
        ids=list(range(count)),indices=[0]*count,radii=[1/side]*count)
    save(path,scene)


def measure(path,folder):
    with path.with_suffix(".log").open("x") as log:
        start=time.monotonic()
        subprocess.run(["/usr/bin/time","-l",CLI,"render",path,"--width","160","--height","96",
                        "--spp","4","--format","raw","--aovs","geometry","--output",folder],
                       stdout=log,stderr=subprocess.STDOUT,check=True,timeout=300)
    elapsed=time.monotonic()-start
    report=json.loads((folder/"result.json").read_bytes())
    p=report["performance"]
    m=p["metal"]
    rss=next(int(x.split()[0]) for x in path.with_suffix(".log").read_text().splitlines() if "maximum resident set size" in x)
    print(f'{path.stem}: wall {elapsed:.3f} s, RSS {rss/2**20:.2f} MiB, load {p["load_ms"]:.2f} ms, '
          f'AS {m["acceleration_wall_ms"]:.2f} ms, AS {m["acceleration_bytes"]/2**20:.2f} MiB, '
          f'GPU beauty {m["beauty_ms"]:.2f} ms, point records {report.get("point_stats",{}).get("point_bytes",0)} B',
          flush=True)
    return report


def dust(path,source):
    scene=json.loads(source.read_bytes())
    instances=scene["instances"]
    grains=instances[-280:]
    assert all(i["id"].startswith("Stardust") for i in grains)
    assert not any("Stardust" in t["path"] for t in scene["animation"]["tracks"])
    points=dict(ids=[],indices=[],positions=[],radii=[],prototypes=[])
    for i,g in enumerate(grains):
        x,y,z,position=g["transform"]
        size=x[0]
        assert x==[size,0,0] and y==[0,0,-size] and z==[0,size,0]
        p=dict(mesh=g["mesh"],material=g["material"],basis=[[v/size for v in a] for a in (x,y,z)])
        if p not in points["prototypes"]:
            points["prototypes"].append(p)
        points["ids"].append(i)
        points["indices"].append(points["prototypes"].index(p))
        points["radii"].append(size)
        points["positions"].append(position)
    scene["instances"]=instances[:-280]
    scene["animation"]["points"]=points
    save(path,scene)


def run():
    args=argparse.ArgumentParser(description=__doc__)
    args.add_argument("--meridian",type=Path,help="Path to Meridian-animated.mote")
    args.add_argument("--million",action="store_true",help="Include one million instanced octahedra")
    opts=args.parse_args()
    root=Path(tempfile.mkdtemp(dir=ROOT/"build",prefix="particles-"))
    print("Output",root,flush=True)
    if opts.meridian:
        baseline=root/"Explicit.mote"
        baseline.write_bytes(opts.meridian.read_bytes())
        compact=root/"Dust.mote"
        dust(compact,baseline)
        measure(baseline,root/"explicit")
        assert measure(compact,root/"compact")["point_stats"]["active"]==280
        for ext in ("rgba","geom"):
            assert (root/"explicit"/f"frame.{ext}").read_bytes()==(root/"compact"/f"frame.{ext}").read_bytes()
        print("Meridian 280 explicit dust instances vs points PASS",flush=True)
    for count in ([10000,100000,1000000] if opts.million else [10000,100000]):
        path=root/f"Grid-{count}.mote"
        grid(path,count)
        film=root/f"film-{count}"
        assert measure(path,film)["point_stats"]["active"]==count
        import struct
        picks=struct.iter_unpack("<4f4I",(film/"frame.geom").read_bytes())
        hits=sum(1<p[4]<=count+1 for p in picks)
        assert hits>0
        print(f"Grid {count} has {hits} centre hits")
    if opts.million:
        path=root/"Regular.mote"
        grid(path,1000000,False)
        film=root/"gaps"
        measure(path,film)
        geom=struct.iter_unpack("<4f4I",(film/"frame.geom").read_bytes())
        colors=struct.iter_unpack("<4f",(film/"frame.rgba").read_bytes())
        covered=0
        for hit,rgba in zip(geom,colors):
            assert hit[4]<=1
            covered+=not hit[4] and not hit[7] and rgba[1]>0
        assert covered>0
        print(f"Regular million grid has zero centre hits, {covered} lit subpixel samples in background pixels")


if __name__=="__main__":
    run()
