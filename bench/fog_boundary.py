"""Measure the existing cell approximation against a homogeneous unit tetrahedron."""
from array import array
import argparse
import json
import math
from pathlib import Path
import subprocess
import tempfile

ROOT=Path(__file__).resolve().parents[1]
MU=1.7
X,Y=.217,.141


def shape(n):
    # Positive octant cut by x+y+z <= 1. At integer cell offsets the two
    # partial-volume cases are a corner simplex and its complement.
    def fraction(k):
        return 1 if k>=3 else 5/6 if k==2 else 1/6 if k==1 else 0
    values=[fraction(n-x-y-z) for z in range(n) for y in range(n) for x in range(n)]
    assert abs(math.fsum(values)/n**3-1/6)<1e-12
    return dict(profile="custom",resolution=[n]*3,values=values)


def probe(density,case):
    # A narrow field of view makes each pixel sample the same column. The point
    # connection crosses the fog only on the shadow leg, from z=-1 to 2.
    shadow=case=="shadow"
    eye=-.5 if shadow else .425 if case=="inside" else 2
    camera=dict(eye=[X,Y,eye],forward=[0,0,-1],right=[1e-5,0,0],up=[0,1e-5,0])
    if case=="clip":
        camera["near_clip"]=1.622
    medium=dict(center=[.5]*3,size=[1]*3,extinction=MU,albedo=0,g=0)
    if density:
        medium["density"]=density
    mesh=dict(vertices=[[-8,-4,-1],[8,-4,-1],[0,12,-1]],indices=[0,1,2])
    doc=dict(version=1,width=16,height=16,camera=camera,medium=medium,meshes=[mesh],
             materials=[dict(kind="diffuse",color=[.5]*3)],
             instances=[dict(mesh=0,material=0,mask=255 if shadow else 0)])
    if shadow:
        doc["lights"]=[dict(kind="point",center=[X,Y,2],intensity=[18*math.pi]*3)]
    else:
        doc["environment"]=dict(width=1,height=1,pixels=[[1,1,1]])
    zmax=1 if shadow else min(1,eye-camera.get("near_clip",0))
    length=zmax
    if density:
        n=density["resolution"][0]
        offset=int(X*n)+int(Y*n)*n
        column=density["values"][offset::n*n]
        length=sum(value*max(0,min(zmax,(k+1)/n)-k/n) for k,value in enumerate(column))
    exact=min(zmax,1-X-Y) if density else zmax
    return doc,length,exact


def run(cli,folder):
    for n in (0,8,16,32,64):
        density=shape(n) if n else None
        for case in ("through","inside","clip","shadow"):
            doc,length,exact=probe(density,case)
            scene=folder/"probe.mote"
            scene.write_text(json.dumps(doc,separators=(",",":")))
            films=[]
            for backend in ("cpu","metal"):
                out=folder/f"{n}-{case}-{backend}"
                subprocess.run([cli,"render",scene,"--depth","1","--spp","8","--seed","42",
                                "--format","raw","--backend",backend,"--output",out],check=True,capture_output=True)
                values=array("f",(out/"frame.rgba").read_bytes())
                rgb=[v for i,v in enumerate(values) if i%4!=3]
                assert len(rgb)==16*16*3 and all(math.isfinite(v) for v in rgb)
                films.append(rgb)
            expected=math.exp(-MU*length)
            error=max(abs(v-expected) for film in films for v in film)
            delta=max(abs(v-w) for v,w in zip(*films))
            print(f"{n or 'box'} {case} column {length:.7f} target {exact:.7f} "
                  f"film error {error:.3g} CPU/Metal {delta:.3g} "
                  f"shape bias {expected/math.exp(-MU*exact)-1:+.5%}")
            # Per-film agreement with the column integral. Shape bias is
            # separately reported and never used to relax this check.
            assert error<3e-6


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--clip",action="store_true",help="Also run the isolated convex CPU and Metal interval probe")
    parser.add_argument("--cli",type=Path,default=ROOT/"build/mote-render")
    args=parser.parse_args()
    with tempfile.TemporaryDirectory(dir=ROOT/"build") as folder:
        run(args.cli,Path(folder))
        if args.clip:
            exe=Path(folder)/"intervals"
            subprocess.run(["clang++","-std=c++17","-O2","-ffp-contract=off","-Wall","-Wextra","-fobjc-arc",
                            ROOT/"bench/convex_span.mm","-framework","Metal","-framework","Foundation","-o",exe],check=True)
            subprocess.run([exe,ROOT/"bench/convex_span.h"],check=True)
