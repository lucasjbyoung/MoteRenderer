"""Compare convex fog to cell quadrature, analytic chords and an equivalent box."""
from array import array
import argparse
import json
import math
from pathlib import Path
from statistics import median
import subprocess
import tempfile

ROOT=Path(__file__).resolve().parents[1]
MU=1.7
X,Y=.217,.141
TETRA=dict(vertices=[[0,0,0],[1,0,0],[0,1,0],[0,0,1]],indices=[0,2,1,0,1,3,0,3,2,1,2,3])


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
    for n in (0,8,16,32,64,"mesh"):
        density=shape(n) if n and n!="mesh" else None
        for case in ("through","inside","clip","shadow"):
            doc,length,exact=probe(density,case)
            if n=="mesh":
                doc["medium"]["boundary"]=TETRA
                length=exact=min(length,1-X-Y)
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
            if n=="mesh":
                # A finite field of view moves x+y by up to 4e-5 m here.
                # Opposite pixel offsets cancel in the mean, not on each ray.
                for film in films:
                    bias=abs(math.fsum(film)/len(film)-expected)
                    print(f"  mean error {bias:.3g}")
                    assert bias<1e-6
                assert error<7e-5 and delta<1e-6
            else:
                assert error<3e-6


def grazing(cli,folder):
    # Cross x=0 at a shallow angle and exit at z=0. For transverse offset
    # t the unnormalised x and z speeds are slope+t and slope*t-1.
    # Midpoint quadrature accounts for the finite width of the camera.
    doc=probe(None,"through")[0]
    doc["medium"]["boundary"]=TETRA
    scene=folder/"grazing.mote"
    eps=1.25e-6
    for power in (10,14,17):
        slope=2.**-power
        n=math.hypot(1,slope)
        doc["camera"]=dict(eye=[-.25*slope,.125,.75],forward=[slope/n,0,-1/n],
                           right=[eps/n,0,eps*slope/n],up=[0,eps,0])
        scene.write_text(json.dumps(doc))
        films=[]
        for backend in ("cpu","metal"):
            out=folder/f"oblique-{power}-{backend}"
            subprocess.run([cli,"render",scene,"--spp","128","--depth","1","--seed","42",
                            "--format","raw","--backend",backend,"--output",out],check=True,capture_output=True)
            films.append(array("f",(out/"frame.rgba").read_bytes())[::4])

        def transmittance(t):
            # The vertical axis contributes at most eps squared to the squared norm.
            chord=(.75/(1-t*slope)-.25*slope/(slope+t))*n*math.hypot(1,t)
            return math.exp(-MU*chord)

        truth=math.fsum(transmittance((2*(i+.5)/65536-1)*eps) for i in range(65536))/65536
        error=max(abs(math.fsum(f)/len(f)-truth) for f in films)
        delta=max(abs(x-y) for x,y in zip(*films))
        print(f"Slope 2^-{power} target {truth:.9f} mean error {error:.3g} CPU/Metal {delta:.3g}")
        assert error<1e-6 and delta<1e-6


def matched(cli,folder,before):
    from strands import draw
    # Reuse the nested glass and mixed lighting in Solstice. Choose binary
    # extents so both descriptions have exactly the same six world planes.
    doc=json.loads((ROOT/"fixtures/solstice.mote").read_bytes())
    doc["medium"].update(center=[0,1.5,-1],size=[6,3,2])
    cube=dict(vertices=[[0,0,0],[1,0,0],[1,1,0],[0,1,0],[0,0,1],[1,0,1],[1,1,1],[0,1,1]],
              indices=[0,2,1,0,3,2,4,5,6,4,6,7, 0,1,5,0,5,4,3,7,6,3,6,2, 0,4,7,0,7,3,1,2,6,1,6,5])
    for backend in ("cpu","metal"):
        reference=None
        for name,worker in ([("prior",before)] if before else [])+[("box",cli),("hull",cli)]:
            scene=folder/(name+".mote")
            m=dict(doc["medium"])
            if name=="hull":
                m["boundary"]=cube
            scene.write_text(json.dumps(dict(doc,medium=m)))
            times,commands=[],[]
            for i in range(4):
                label=f"{name}-{backend}-{i}"
                film,ms=draw(folder,scene,label,192,120,64,backend=backend,cli=worker,quiet=True)
                if not i:
                    first=film
                assert film==first
                if i:
                    times.append(json.loads((folder/label/"result.json").read_bytes())["render_ms"])
                    if ms is not None:
                        commands.append(ms)
            if reference is None:
                reference=film
            assert film[1]==reference[1]
            if name=="box":
                assert film==reference
            a,b=array("f",film[0]),array("f",reference[0])
            error=math.sqrt(sum((x-y)**2 for i,(x,y) in enumerate(zip(a,b)) if i%4!=3)/
                            sum(y*y for i,y in enumerate(b) if i%4!=3))
            print(f"Solstice {backend} {name} render {median(times):.3f} ms",
                  f"GPU {median(commands):.3f} ms" if commands else "",
                  f"RGB L2 {error:.4g} exact {film==reference}",flush=True)
            assert error<1e-6


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--clip",action="store_true",help="Also run the isolated convex CPU and Metal interval probe")
    parser.add_argument("--cli",type=Path,default=ROOT/"build/mote-render")
    parser.add_argument("--matched",action="store_true",help="Time a twelve-triangle cube against a box")
    parser.add_argument("--before",type=Path,help="Also verify a previous worker on the box")
    args=parser.parse_args()
    with tempfile.TemporaryDirectory(dir=ROOT/"build") as folder:
        run(args.cli,Path(folder))
        if args.matched or args.before:
            matched(args.cli,Path(folder),args.before)
        if args.clip:
            grazing(args.cli,Path(folder))
            exe=Path(folder)/"intervals"
            subprocess.run(["clang++","-std=c++17","-O2","-ffp-contract=off","-Wall","-Wextra","-fobjc-arc",
                            ROOT/"bench/convex_span.mm","-framework","Metal","-framework","Foundation","-o",exe],check=True)
            subprocess.run([exe,ROOT/"bench/convex_span.h"],check=True)
