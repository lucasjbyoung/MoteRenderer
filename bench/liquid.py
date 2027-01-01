"""Independent parallel-wall glass and liquid reference. No optional libraries."""
from array import array
from math import asin, cos, degrees, exp, fsum, isfinite, log, radians, sin, sqrt
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
import argparse
import json
import subprocess

from receiver_flux import ROOT, SEEDS, box

AIR, GLASS, WATER = range(3)
IOR = (1., 1.52, 1.33)
SIGMA = (0., 12., 3.)
SIZE, SPP = 24, 256


def beam(origin, medium, angle, steps):
    # At parallel planes, tangential optical momentum is invariant even
    # after reflection. Integrate in z without tracing triangles or normals.
    p = IOR[medium]*sin(radians(angle))
    z, x, current, probability = origin, 0., medium, 1.
    length = [0.]*3
    for i, (end, other) in enumerate(steps):
        n = IOR[current]
        normal = sqrt(n*n-p*p)
        dz = abs(end-z)
        length[current] += dz*n/normal
        x += dz*p/normal
        if i == len(steps)-1:
            break
        following = steps[i+1][0]
        reflected = (following-end)*(end-z) < 0
        m = IOR[other]
        if p >= m:
            if not reflected:
                return None
            R = 1.
        else:
            q = sqrt(m*m-p*p)
            rs = (normal-q)/(normal+q)
            rp = (m*m*normal-n*n*q)/(m*m*normal+n*n*q)
            R = (rs*rs+rp*rp)/2
        probability *= R if reflected else 1-R
        if not reflected:
            current = other
        z = end
    return x, length, probability, (IOR[medium]/IOR[current])**2


def cases():
    # Coordinates in metres. The two glass walls are 20 mm thick.
    full = [(.1, GLASS), (.08, WATER), (-.08, GLASS), (-.1, AIR), (-.12, None)]
    for angle in (0, 35, 65):
        yield f"outside-{angle}", .12, AIR, angle, full
    yield "inside-liquid", 0., WATER, 32, full[2:]
    # For each critical angle test both outgoing and returning beams.
    # The return through the far wall crosses the liquid/solid plane twice.
    for label, eye, n, target, path, transmitted, reflected in (
            ("inner", .09, GLASS, WATER, [(.08, WATER)], .078, [(.097, None)]),
            ("outer", -.09, GLASS, AIR, [(-.1, AIR)], -.102, [(-.083, None)]),
            ("liquid", 0., WATER, AIR, full[2:4], -.102, [(-.08, WATER), (-.075, None)])):
        critical = degrees(asin(IOR[target]/IOR[n]))
        for offset in (-.05, .05):
            angle = critical+offset
            yield f"{label}{offset:+}-through", eye, n, angle, path+[(transmitted, None)]
            yield f"{label}{offset:+}-return", eye, n, angle, path+reflected


def scene(eye, angle, path, expected, shift):
    elevation = .137
    c, s = cos(radians(angle)), sin(radians(angle))
    end = path[-1][0]
    facing = 1 if end < path[-2][0] else -1
    # A broad detector behind a totally reflecting interface catches leaks.
    x, half = (expected[0]+shift, .0005) if expected else (0., .85)
    return dict(version=1, width=SIZE, height=SIZE,
                camera=dict(eye=[0, elevation, eye], forward=[s, 0, -c],
                            right=[c*2e-6, 0, s*2e-6], up=[0, 2e-6, 0]),
                light=dict(center=[x, elevation, end], u=[half, 0, 0],
                           v=[0, .001*facing, 0], emission=[1]*3),
                materials=[dict(kind="dielectric", color=[1]*3, ior=IOR[i],
                                absorption=[SIGMA[j] if i == j else 0 for j in (GLASS, WATER, AIR)])
                           for i in (GLASS, WATER)],
                meshes=[box([-w, -w, -h], [w, w, h]) for w, h in ((1., .1), (.9, .08))],
                instances=[dict(mesh=i, material=i) for i in range(2)])


def render(folder, source, depth, backend, seed, label, medium, order="fast", outside=GLASS):
    out = folder/label
    subprocess.run([ROOT/"build/mote-render", "render", source, "--backend", backend,
                    "--spp", str(SPP), "--depth", str(depth), "--roulette", "65", "--seed", str(seed),
                    "--hit-order", order, "--aovs", "none", "--format", "raw", "--output", out],
                   check=True, stdout=subprocess.DEVNULL)
    result = json.loads((out/"result.json").read_text())
    stats = result["interior_stats"]
    assert stats["model"] == "containment" and stats["camera_instance"] == medium
    assert {r["instance"]: r["outside_instance"] for r in stats["boundaries"]} == {1: 0, 2: outside}
    film = array("f", (out/"frame.rgba").read_bytes())
    assert len(film) == SIZE*SIZE*4 and all(isfinite(x) and x >= 0 for x in film)
    return film, result["render_ms"]


def verify(case, films, expected):
    rgb = [fsum(f[c] for f in films for c in range(i, len(f), 4))/(SIZE*SIZE*len(films))
           for i in range(3)]
    if expected is None:
        assert rgb == [0.]*3, (case, rgb)
        return (0., 0., 0., 0.)
    _, length, probability, scale = expected
    # Independent channels share the same Fresnel decision, so their
    # ratios to clear blue yield the conditional Beer distances directly.
    measured = rgb[2]/scale
    # Six Bernoulli standard errors and 0.0001 for the finite pinhole
    # spread, rounded interface indices and float film accumulation.
    limit = 6*sqrt(probability*(1-probability)/(SIZE*SIZE*SPP*len(films))) + .0001
    assert measured > 0 and abs(measured-probability) <= limit, (case, measured, probability, limit)
    distances = [-log(rgb[i-1]/rgb[2])/SIGMA[i] for i in (GLASS, WATER)]
    errors = [abs(distances[i-1]-length[i]) for i in (GLASS, WATER)]
    assert max(errors) < 2e-5, (case, errors, distances, length)
    return (abs(measured-probability), *errors, measured)


def diagonals(folder, seeds):
    # A ray through the centre crosses four shared diagonals. The
    # original detector was deliberately offset to isolate refraction.
    _,eye,medium,angle,path=next(cases())
    expected=beam(eye,medium,angle,path)
    doc=scene(eye,angle,path,expected,0)
    doc["camera"]["eye"][1]=doc["light"]["center"][1]=0
    source=folder/"diagonal.mote"
    for width in (2e-6,3e-4):
        doc["camera"].update(right=[width,0,0],up=[0,width,0])
        source.write_text(json.dumps(doc))
        signals=[]
        for backend,order in (("cpu","fast"),("metal","fast"),("metal","stable")):
            label=f"centre-{width}-{backend}-{order}"
            frames=[render(folder,source,4,backend,s,label+str(s),medium,order)[0] for s in seeds]
            signals.append(verify(label,frames,expected)[-1])
        assert max(signals)-min(signals)<.0003,signals
        print("Shared diagonals",width,"CPU, Metal Fast, Stable",signals,flush=True)

    # A blocker inside the liquid should only see secondary rays.
    # A candidate found by a neighbouring probe must not fill a real gap.
    doc["camera"].update(right=[2e-6,0,0],up=[0,2e-6,0])
    doc["materials"].append(dict(kind="diffuse",color=[0]*3))
    for mode in ("hidden","opaque","gap"):
        doc["meshes"]=doc["meshes"][:2]
        doc["instances"]=doc["instances"][:2]
        spans=[(-1,-1e-6),(1e-6,1)] if mode=="gap" else [(-1,1)]
        for left,right in spans:
            doc["instances"].append(dict(mesh=len(doc["meshes"]),material=2,
                                         visibility=dict(camera=mode=="hidden",secondary=mode!="hidden")))
            doc["meshes"].append(dict(vertices=[[left,-1,0],[right,-1,0],[right,1,0],[left,1,0]],
                                      indices=[0,1,2,0,2,3]))
        source.write_text(json.dumps(doc))
        for backend,order in (("cpu","fast"),("metal","fast"),("metal","stable")):
            label=f"diagonal-{mode}-{backend}-{order}"
            film=render(folder,source,4,backend,seeds[0],label,medium,order)[0]
            verify(label,[film],None if mode=="opaque" else expected)
    print("Secondary visibility and a two-micrometre slit inside the liquid PASS")


def run(folder, seeds):
    times = {"cpu": [], "metal": []}
    worst = [0., 0., 0.]
    for label, eye, medium, angle, path in cases():
        expected = beam(eye, medium, angle, path)
        assert (expected is None) == label.endswith("+0.05-through")
        source = folder/(label+".mote")
        source.write_text(json.dumps(scene(eye, angle, path, expected, 0)))
        row = []
        for backend in times:
            frames = []
            prefix = label+"-"+backend
            for i, seed in enumerate(seeds):
                film, elapsed = render(folder, source, len(path)-1, backend, seed, prefix+str(i), medium)
                frames.append(film)
                times[backend].append(elapsed)
            result = verify(prefix, frames, expected)
            worst = list(map(max, worst, result[:3]))
            row.append(result[-1])
            if label in ("outside-65", "liquid+0.05-return"):
                replay, _ = render(folder, source, len(path)-1, backend, seeds[0], prefix+"-repeat", medium)
                assert replay == frames[0]
        assert abs(row[0]-row[1]) < .0003, (label, row)
        print(label, "degrees %.7f target %.7f CPU %.7f Metal %.7f" %
              (angle, expected[2] if expected else 0., *row), flush=True)
        if label in ("outside-65", "liquid-0.05-through"):
            source.write_text(json.dumps(scene(eye, angle, path, expected, .003)))
            for backend in times:
                shifted, _ = render(folder, source, len(path)-1, backend, seeds[0], label+backend+"-miss", medium)
                verify(label, [shifted], None)
    print("Worst probability, glass and liquid distance errors (m)", worst)
    print("Median render ms", {k: median(v) for k, v in times.items()})
    diagonals(folder,seeds)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Run the regression with seed 42 alone")
    args = parser.parse_args()
    with TemporaryDirectory(dir=ROOT/"build") as tmp:
        run(Path(tmp), SEEDS[:1] if args.check else SEEDS)
