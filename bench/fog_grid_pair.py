"""Compare live grid/box traversal against clipped columns and equivalent single grids."""
import argparse
from array import array
import json
import math
from pathlib import Path
from statistics import median
import subprocess
from tempfile import TemporaryDirectory

from fog_pair import CLI, ROOT


# Metres along Z. The bank cuts the sixth cell in half. Its lower edge
# extends beyond the grid. Empty cells are still inside the first box.
LOW, HIGH = -3/16, 11/16
BANK = .75
RGB = [.5, .875, 1.25]


def column(cells, rule, spans):
    """Clip each physical chord independently, then subtract displaced mass."""
    total = 0.
    for lo, hi in spans:
        def length(a, b):
            return max(0., min(hi, b) - max(lo, a))
        total += BANK * length(LOW, HIGH)
        for i, rho in enumerate(cells):
            a, b = i/8, (i+1)/8
            total += rho * length(a, b)
            if rule != "add":
                displaced = BANK if rule == "first" else rho
                total -= displaced * length(max(a, LOW), min(b, HIGH))
    return total


def box(lo, hi, scale=1.):
    return dict(center=[0,0,(lo+hi)/2], size=[1,1,hi-lo], extinction=0,
                albedo=0, g=0, absorption=[scale*x for x in RGB])


def flatten(cells, rule, storage):
    # A 1/16 m lattice represents every discontinuity exactly for this
    # fixture. This shortcut only works for proportional coefficients.
    values = []
    for j in range(-3, 18):
        a = cells[j//2] if j >= 0 else None
        b = BANK if j < 11 else None
        if rule == "first" and a is not None:
            b = None
        if rule == "second" and b is not None:
            a = None
        values.append((a or 0.) + (b or 0.))
    return dict(box(LOW, 9/8), density=dict(profile="custom", resolution=[1,1,len(values)],
                                           storage=storage, values=values))


def probe(case):
    eye = dict(inside=19/32, shadow=-.5).get(case, 2)
    doc = dict(version=1, width=8, height=8,
               camera=dict(eye=[0,0,eye], forward=[0,0,-1], right=[1e-5,0,0], up=[0,1e-5,0]),
               meshes=[dict(vertices=[[-5,-5,-1],[5,-5,-1],[0,5,-1]], indices=[0,1,2])],
               materials=[dict(kind="diffuse", color=[.5]*3)],
               instances=[dict(mesh=0, material=0, mask=0)])
    if case == "shadow":
        # Only the shadow ray crosses the medium. Unit unoccluded response.
        doc["instances"][0]["mask"] = 255
        doc["light"] = dict(kind="point", center=[0,0,.625], intensity=[2*math.pi*1.625**2]*3)
        return doc, [(-1,.625)]
    doc["environment"] = dict(width=1, height=1, pixels=[[1,1,1]])
    if case == "glass":
        doc.update(meshes=[dict(primitive="sphere")],
                   materials=[dict(kind="dielectric", color=[1]*3, ior=1.01)],
                   instances=[dict(mesh=0, material=0, transform=[
                       [.125,0,0],[0,.125,0],[0,0,.125],[0,0,.5]])])
        return doc, [(LOW,.375),(.625,eye)]
    return doc, [(LOW,eye)]


def run(folder):
    src = folder/"column.mote"
    for profile, cells in (("uniform", [1.]*9), ("varying", [0,0,0,0,2,.25,1,0,1.5])):
        for rule in ("add","first","second"):
            variants = {k:flatten(cells, rule, k) for k in ("dense","sparse")}
            for layout in ("dense","sparse"):
                field = dict(profile="custom",resolution=[1,1,len(cells)],values=cells,storage=layout)
                variants["live-"+layout] = dict(box(0,9/8),density=field,
                                                second=box(LOW,HIGH,BANK),overlap=rule)
            if profile == "uniform":
                variants["pair"] = dict(box(0,9/8), second=box(LOW,HIGH,BANK), overlap=rule)
            for case in ("through","inside","shadow","glass"):
                scene, spans = probe(case)
                depth = column(cells, rule, spans)
                target = [math.exp(-x*depth) for x in RGB]
                worst = 0.
                for backend in ("cpu","metal"):
                    for key, medium in variants.items():
                        out = folder/f"{profile}-{rule}-{case}-{backend}-{key}"
                        src.write_text(json.dumps(dict(scene, medium=medium)))
                        subprocess.run([CLI,"render",src,"--format","raw","--backend",backend,
                                        "--spp","8","--seed","42","--depth","4","--roulette","5",
                                        "--output",out], check=True, stdout=subprocess.DEVNULL)
                        film = (out/"frame.rgba").read_bytes()
                        if key.endswith("dense"):
                            dense = film
                        if key.endswith("sparse"):
                            assert film == dense, out.name
                        values = array("f", film)
                        assert len(values)==8*8*4 and all(map(math.isfinite, values))
                        err = max(abs(x-target[i%4]) for i,x in enumerate(values) if i%4 != 3)
                        assert err < (1e-5 if case=="glass" else 2e-6), (out.name, err, target)
                        worst = max(worst, err)
                print(f"{profile} {rule} {case} column {depth:.6f} worst {worst:.3g}")


def timing(folder, before):
    # A sparse 64-cubed slab intersected by a broad, uniform bank. One
    # renderer per invocation. Compare integration/shading after warmup.
    scene,_=probe("through")
    scene.update(width=160,height=90)
    for albedo in (0,.65):
        grid=dict(box(0,1),albedo=albedo,extinction=.4,absorption=[0]*3,
                  density=dict(profile="custom",resolution=[64]*3,
                               values=[4 if 24<=i<40 else 0 for i in range(64) for _ in range(4096)]))
        bank=dict(box(.125,.875),extinction=.3,albedo=albedo,g=.25,absorption=[0]*3)
        paths = {"grid":(CLI,grid)}
        if before:
            paths["before"]=(before,grid)
        for rule in ("add","first","second"):
            for layout in ("dense","sparse"):
                m=dict(grid,density=dict(grid["density"],storage=layout),second=bank,overlap=rule)
                paths[rule+"-"+layout]=(CLI,m)
        for name,(_,medium) in paths.items():
            (folder/(name+".mote")).write_text(json.dumps(dict(scene,medium=medium)))
        for backend in ("cpu","metal"):
            times={k:[] for k in paths}
            films={}
            for trial in range(4):
                for name in (list(paths) if trial%2 else reversed(paths)):
                    out=folder/f"{backend}-{albedo}-{name}-{trial}"
                    src=folder/(name+".mote")
                    subprocess.run([paths[name][0],"render",src,"--backend",backend,"--spp","32",
                                    "--depth","2","--seed","42","--format","raw","--output",out],
                                   check=True,stdout=subprocess.DEVNULL)
                    report=json.loads((out/"result.json").read_bytes())
                    perf=report["performance"]
                    film=(out/"frame.rgba").read_bytes()
                    assert film==films.setdefault(name,film)
                    if trial:
                        times[name].append(perf["metal"]["beauty_ms"] if backend=="metal" else perf["integration_ms"])
                    if name.endswith(("dense","sparse")):
                        layout=report["medium_stats"]["density"]
                        assert layout["render_bytes"]==(278528 if name.endswith("sparse") else 1048576)
            if before:
                assert films["before"]==films["grid"]
            for rule in ("add","first","second"):
                assert films[rule+"-dense"]==films[rule+"-sparse"],(backend,rule)
            print(backend,albedo," ".join(f"{k} {median(v):.3f}" for k,v in times.items()))


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--timing",action="store_true")
    parser.add_argument("--before",type=Path)
    args=parser.parse_args()
    with TemporaryDirectory(dir=ROOT/"build") as tmp:
        if args.timing:
            timing(Path(tmp),args.before)
        else:
            run(Path(tmp))
