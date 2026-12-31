"""Compare two banks of uniform fog with one slab of equal optical depth."""
from array import array
import argparse
import json
import math
from pathlib import Path
from statistics import median
import subprocess
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT/"build/mote-render"


def benchmark(folder, before, overlap):
    # Near-normal view and wide slabs make the same column visible to all
    # camera rays. The finite sides matter only for grazing scattered paths.
    scene=dict(version=1,width=192,height=108,
               camera=dict(eye=[0,0,2],forward=[0,0,-1],right=[1e-5,0,0],up=[0,1e-5,0]),
               meshes=[dict(primitive="sphere")],materials=[dict(kind="diffuse",color=[.5]*3)],
               instances=[dict(mesh=0,material=0,mask=0)],
               environment=dict(width=1,height=1,pixels=[[1,1,1]]))
    for scatter in (False,True):
        def layer(z,depth):
            return dict(center=[0,0,z],size=[20000,20000,depth],extinction=.4,
                        albedo=.75 if scatter else 0,g=0)
        whole=layer(0,1)
        split=dict(layer(.5,.5),second=layer(-.5,.5))
        paths={"whole":(CLI,whole),"split":(CLI,split)}
        if overlap:
            # The same 0.4 optical depth through every column. Add traverses
            # three sections, priority displaces the far half of a nested bank.
            paths["add"]=(CLI,dict(layer(.125,.5),second=layer(-.125,.5),overlap="add"))
            paths["priority"]=(CLI,dict(layer(0,.5),second=whole,overlap="first"))
        if before:
            paths["previous"]=(before,whole)
            if overlap:
                paths["previous_split"]=(before,split)
        for backend in ("cpu","metal"):
            stats={name:[] for name in paths}
            films={}
            for run in range(4): # One unmeasured pipeline warmup, then three measurements.
                for name in (list(paths) if run%2 else reversed(paths)):
                    cli,medium=paths[name]
                    src=folder/"slabs.mote"
                    src.write_text(json.dumps(dict(scene,medium=medium)))
                    out=folder/f"{int(scatter)}-{backend}-{name}-{run}"
                    subprocess.run([cli,"render",src,"--spp","128","--seed","42","--depth","1",
                                    "--backend",backend,"--format","raw","--output",out],
                                   check=True,stdout=subprocess.DEVNULL)
                    perf=json.loads((out/"result.json").read_bytes())["performance"]
                    film=(out/"frame.rgba").read_bytes()
                    assert film==films.setdefault(name,film)
                    if run:
                        stats[name].append(perf["metal"]["beauty_ms"] if backend=="metal" else perf["integration_ms"])
            if before:
                assert films["previous"]==films["whole"]
                if overlap:
                    assert films["previous_split"]==films["split"],backend
            means={}
            for name,raw in films.items():
                rgb=[x for i,x in enumerate(array("f",raw)) if i%4!=3]
                means[name]=sum(rgb)/len(rgb)
                if not scatter:
                    assert max(abs(x-math.exp(-.4)) for x in rgb)<2e-6
            assert max(abs(means["whole"]-x) for x in means.values())<.002
            print("scatter" if scatter else "absorb",backend,
                  " ".join(f"{name} {median(stats[name]):.3f} ms mean {means[name]:.8f}" for name in paths),
                  f"ratio {median(stats['split'])/median(stats['whole']):.3f}")


def phase(folder):
    """Backscatter from a delta sun at the camera, including both shadow segments."""
    first=dict(center=[0,0,.5],size=[4,4,.5],extinction=.7,albedo=.6,g=.35)
    second=dict(center=[0,0,-.5],size=[4,4,.5],extinction=1.1,albedo=.85,g=-.24)
    for order,layers in enumerate(((first,second),(second,first))):
        # At cos(theta) = -1 the HG phase times 4 pi is (1-g)/(1+g)^2.
        # Each differential source sees its optical path twice.
        target=0.
        tr=1.
        for m in layers:
            g=m["g"]
            tau=m["size"][2]*m["extinction"]
            target+=tr*m["albedo"]*(1-g)/(1+g)**2*(-math.expm1(-2*tau))/2
            tr*=math.exp(-2*tau)
        z=1 if order==0 else -1
        scene=dict(version=1,width=64,height=64,medium=dict(first,second=second),
                   camera=dict(eye=[0,0,2*z],forward=[0,0,-z],right=[z*1e-5,0,0],up=[0,1e-5,0]),
                   meshes=[dict(primitive="sphere")],materials=[dict(kind="diffuse",color=[.5]*3)],
                   instances=[dict(mesh=0,material=0,mask=0)],
                   light=dict(kind="sun",direction=[0,0,z],irradiance=[4*math.pi]*3))
        src=folder/"phase.mote"
        src.write_text(json.dumps(scene))
        for backend in ("cpu","metal"):
            out=folder/f"phase-{order}-{backend}"
            subprocess.run([CLI,"render",src,"--spp","256","--seed","42","--depth","1",
                            "--backend",backend,"--format","raw","--output",out],
                           check=True,stdout=subprocess.DEVNULL)
            values=array("f",(out/"frame.rgba").read_bytes())[::4]
            mean=sum(values)/len(values)
            print(f"HG order {order} {backend} expected {target:.8f} measured {mean:.8f}")
            # One contribution in [0,1.83], five worst-case standard errors.
            assert abs(mean-target)<.0045


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before",type=Path)
    parser.add_argument("--overlap",action="store_true",help="Include additive and nested priority chords")
    parser.add_argument("--phase",action="store_true",help="Check two distinct scattering lobes against an analytic reference")
    args=parser.parse_args()
    with TemporaryDirectory(dir=ROOT/"build") as folder:
        if args.phase:
            phase(Path(folder))
        else:
            benchmark(Path(folder),args.before,args.overlap)
