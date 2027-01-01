"""Single rough dielectric, split finite detectors and oblique shared-edge tests."""
import argparse
from array import array
import json
from math import cos, fsum, isfinite, radians, sin, sqrt
from pathlib import Path
from statistics import median, stdev
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory

from receiver_flux import ROOT, SEEDS, box

SIZE, SPP = 24, 512
CLI = ROOT/"build/mote-render"
# Incidence in degrees, GGX alpha, camera inside the solid.
CASES = [(0, .36, False), (60, .2, False), (75, .7, False), (35, .02, False),
         (0, .36, True), (39, .25, True), (45, .2, True), (52, .2, True)]


def chart(angle, width, inside, index=1.5):
    c, s = cos(radians(angle)), sin(radians(angle))
    eta = 1/index if inside else index
    p = s/eta
    # Split transmitted power at the smooth Snell direction when it exists.
    split = p/sqrt(1-p*p) if p < 1 else 1.5
    low, high = (0, 1) if inside else (-1, 0)
    lights = []
    # The incident beam hits the shared face diagonal at the origin.
    # Compensate for the radiance factor only on the transmitted side.
    for channel, (a, b) in enumerate(((-4, .25*split), (.25*split, 4))):
        lights.append(dict(center=[.5*(a+b), 0, -.25], u=[.5*(b-a), 0, 0], v=[0, 4, 0],
                           emission=[eta**2 if i == channel else 0 for i in range(3)]))
    lights.append(dict(center=[0, 0, .25], u=[4, 0, 0], v=[0, -4, 0], emission=[0, 0, 1]))
    doc = dict(version=1, width=SIZE, height=SIZE, lights=lights,
               camera=dict(eye=[-.1*s/c, 0, .1], forward=[s, 0, -c],
                           right=[c*2e-6, 0, s*2e-6], up=[0, 2e-6, 0]),
               materials=[dict(kind="dielectric", color=[1]*3, alpha=width, ior=1.5)],
               meshes=[box([-5, -5, low], [5, 5, high])], instances=[dict(mesh=0, material=0)])
    return doc, (angle, width, eta, 16, split)


def reference(params):
    # Repeat the entire slope integral at twice the resolution in both axes.
    rows = [' '.join(map(str, (*params, n))) for n in (1024, 2048)]
    result = subprocess.check_output([ROOT/"build/rough-reference"], input='\n'.join(rows), text=True)
    coarse, fine = [list(map(float, line.split())) for line in result.splitlines()]
    assert len(coarse) == len(fine) == 5
    delta = max(abs(a-b) for a, b in zip(coarse, fine))
    assert delta < 2e-5 and abs(fine[4]-1) < 2e-6, (params, delta, fine)
    assert min(fine) > 0 and sum(fine[:3]) <= fine[3] <= 1.000002, (params, fine)
    return fine[:3], fine[3], delta


def render(folder, doc, backend, seed=42, spp=SPP, order="fast", worker=CLI, depth=1):
    src = folder/"beam.mote"
    src.write_text(json.dumps(doc))
    opts = dict(backend=backend, spp=spp, depth=depth, roulette=65, seed=seed,
                aovs="geometry", format="raw", hit_order=order)
    args = [item for key, value in opts.items() for item in ("--"+key.replace("_", "-"), str(value))]
    with TemporaryDirectory(dir=folder) as temp:
        out = Path(temp)/"out"
        subprocess.run([worker, "render", src, "--output", out, *args], check=True, stdout=subprocess.DEVNULL)
        result = json.loads((out/"result.json").read_bytes())
        film = array("f", (out/"frame.rgba").read_bytes())
        geom = (out/"frame.geom").read_bytes()
    assert len(film) == SIZE*SIZE*4 and all(isfinite(x) and x >= 0 for x in film)
    assert len(geom) == SIZE*SIZE*32 and all(result[k] == v for k, v in opts.items())
    if doc["materials"][0]["kind"] == "dielectric":
        nested=doc["materials"][0].get("glass_scattering")=="nested"
        assert result["interior_stats"]["model"] == ("containment" if nested else "isolated")
    return film, geom, result, opts


def check_geometry(geom, hole):
    for hit in struct.iter_unpack("<4f4I", geom):
        assert (hit[4], hit[7]) == ((0, 1) if hole else (1, 0)), hit


def slit():
    doc, _ = chart(0, .36, False)
    doc["materials"] = [dict(kind="diffuse", color=[0]*3)]
    doc["lights"] = [dict(center=[0, 0, -.25], u=[4, 0, 0], v=[0, 4, 0], emission=[1]*3)]
    # The entire film passes through a real opening. Two of the four
    # neighbouring traversal queries meet a different black panel each.
    meshes = []
    for a, b in ((-1, -2**-22), (2**-22, 1)):
        meshes.append(dict(vertices=[[a, -1, 0], [b, -1, 0], [b, 1, 0], [a, 1, 0]],
                           indices=[0, 1, 2, 0, 2, 3]))
    doc.update(meshes=meshes, instances=[dict(mesh=i, material=0) for i in (0, 1)])
    return doc


def blockers(folder, before):
    for params in (CASES[1], CASES[-1], None):
        if params:
            doc, _ = chart(*params)
            doc["materials"] = [dict(kind="diffuse", color=[0]*3)]
        else:
            doc = slit()
        for backend, order in (("cpu", "fast"), ("metal", "fast"), ("metal", "stable")):
            film, geom, _, _ = render(folder, doc, backend, spp=64, order=order)
            check_geometry(geom, params is None)
            assert all(x == int(params is None) for i, x in enumerate(film) if i%4 != 3), (params, backend, order)
            if before and backend == "metal":
                old, _, _, _ = render(folder, doc, backend, spp=64, order=order, worker=before)
                bad = sum(old[i:i+3] != film[i:i+3] for i in range(0, len(old), 4))
                print(params, order, "changed pixels vs previous", bad)
    print("Black oblique blockers, real slit, camera IDs and both Metal orders PASS", flush=True)


def compare_cost(folder, before):
    # Alternate worker order. Exclude one warm pair, then keep identical
    # seeds, materials and films for the control scenes and worst cases.
    direct = slit()
    direct["camera"]["eye"][0] = 2
    cases = [(name, json.loads((ROOT/f"fixtures/{name}.mote").read_bytes()))
             for name in ("studio", "stillwater", "solstice")]
    for name, doc in [*cases, ("slit", slit()), ("light", direct)]:
        src = folder/"cost.mote"
        src.write_text(json.dumps(dict(doc, width=192, height=120)))
        times = [[], []]
        for n in range(7):
            films = []
            for index in (n%2, 1-n%2):
                worker = (before, CLI)[index]
                with TemporaryDirectory(dir=folder) as temp:
                    out = Path(temp)/"out"
                    subprocess.run([worker, "render", src, "--backend", "metal", "--spp", "128",
                                    "--seed", str(42+n), "--depth", "8", "--roulette", "3",
                                    "--aovs", "none", "--format", "raw", "--output", out],
                                   check=True, stdout=subprocess.DEVNULL)
                    films.append((out/"frame.rgba").read_bytes())
                    result = json.loads((out/"result.json").read_bytes())
                    if n:
                        times[index].append(result["performance"]["metal"]["beauty_ms"])
            assert films[0] == films[1], (name, n)
        print(name, "matched Metal beauty ms before and after", *map(median, times), flush=True)


def replay(folder):
    sys.path.insert(0, str(ROOT/"tests"))
    from mcp_client import Client
    doc, _ = chart(*CASES[1])
    src = folder/"rough.mote"
    src.write_text(json.dumps(doc))
    with subprocess.Popen([sys.executable, ROOT/"tools/mote_mcp.py", "--scene", src],
                          cwd=folder, text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
        try:
            c = Client(proc)
            c.send("initialize", dict(protocolVersion="2025-11-25", capabilities={},
                                      clientInfo=dict(name="rough-test", version="1")))
            c.send("notifications/initialized", notify=True)
            path = "/materials/0/alpha"
            def edit(width, fail=False):
                return c.call("edit", scene="rough", error=fail,
                              changes=[dict(op="replace", path=path, value=width)])
            edit(.019, True)
            assert edit(.65)["revision"] == 1
            src.unlink()
            previous = {}
            for revision, width in ((1, .65), (0, .2)):
                args = dict(scene="rough", revision=revision)
                assert c.call("inspect", **args, path=path)["value"] == width
                doc["materials"][0]["alpha"] = width
                for backend in ("cpu", "metal"):
                    raw, geom, result, opts = render(folder, doc, backend, spp=64)
                    job = c.call("render", **args, **opts)["job"]
                    status = c.wait(job, timeout=30)
                    assert status["state"] == "complete" and status["interior_stats"] == result["interior_stats"]
                    assert c.read(job, "rgba") == raw.tobytes() and c.read(job, "geom") == geom
                    if backend in previous:
                        assert raw != previous[backend][0] and geom == previous[backend][1]
                    previous[backend] = raw, geom
        finally:
            proc.stdin.close()
            assert proc.wait(timeout=10) == 0
    print("MCP frozen original, rejected alpha and edited revision match CLI bytes PASS")


def measure(folder, seeds):
    timings = dict(cpu=[], metal=[], beauty=[])
    worst = [0., 0., 0.]
    for case in CASES:
        doc, params = chart(*case)
        expected, energy, delta = reference(params)
        means = []
        for backend in ("cpu", "metal"):
            films = []
            for seed in seeds:
                film, geom, result, _ = render(folder, doc, backend, seed)
                check_geometry(geom, False)
                films.append(film)
                timings[backend].append(result["render_ms"])
                if backend == "metal":
                    timings["beauty"].append(result["performance"]["metal"]["beauty_ms"])
            rgb = []
            for channel, target in enumerate(expected):
                samples = [value for frame in films for value in frame[channel::4]]
                mean = fsum(samples)/len(samples)
                # Use the variance of whole pixel estimates, including MIS
                # weights. Allow 2e-5 for quadrature plus the finite beam.
                error = abs(mean-target)
                limit = 6*stdev(samples)/sqrt(len(samples)) + 2e-5 + 1e-4
                assert error < limit, (case, backend, channel, mean, target, limit)
                worst[0] = max(worst[0], error)
                rgb.append(mean)
            means.append(rgb)
        paired = max(abs(a-b) for a, b in zip(*means))
        assert paired < 3e-4, (case, paired)
        worst[1] = max(worst[1], paired)
        worst[2] = max(worst[2], delta)
        print(case, "integral, CPU, Metal", *[[round(x, 7) for x in row] for row in [expected, *means]],
              "hemisphere", round(energy, 7), flush=True)
    print("Worst channel error, paired difference and quadrature change", worst)
    print("Median render and Metal beauty ms", {key: median(v) for key, v in timings.items()})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="run only the first seed for the angular sweep")
    parser.add_argument("--before", type=Path, help="previous worker with matching shaders for the visibility controls")
    options = parser.parse_args()
    with TemporaryDirectory(dir=ROOT/"build") as work:
        folder = Path(work)
        blockers(folder, options.before)
        replay(folder)
        measure(folder, SEEDS[:1] if options.check else SEEDS)
        if options.before:
            compare_cost(folder, options.before)
