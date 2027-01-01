"""Independent multiple-reflection check for one absorbing, rough-sided solid."""
import argparse
from math import fsum, sqrt
from pathlib import Path
from statistics import median, stdev
import subprocess
from tempfile import TemporaryDirectory

from rough import ROOT, SEEDS, box, chart, render

DEPTHS = (2, 3, 8)
ABSORPTION = (2., 8., 25.)


def slab(angle, width, bsdf):
    doc, _ = chart(angle, width, False)
    doc.pop("lights")
    doc["environment"] = dict(width=1, height=1, pixels=[[1.]*3])
    if bsdf:
        doc["environment"]["sampling"] = "bsdf"
    doc["meshes"] = [box([-8, -8, -.1], [8, 8, 0])]
    doc["camera"]["eye"][1] = .367
    doc["materials"][0]["absorption"] = list(ABSORPTION)
    return doc


def references():
    rows = subprocess.check_output([ROOT/"build/rough-reference", "--slab"], text=True)
    tables = {}
    for line in rows.splitlines():
        n, width, angle, tau, *values = map(float, line.split())
        assert len(values) == 8 and 0 < values[0] < values[1] < values[2] <= values[-1] < 1
        tables[n, angle, width, tau] = values
    assert len(tables) == 24
    for angle in (0, 60):
        for width in (.2, .6):
            coarse, fine = [[tables[n, angle, width, a/10] for a in ABSORPTION] for n in (256, 512)]
            delta = max(abs(a-b) for row, other in zip(coarse, fine) for a, b in zip(row, other))
            assert delta < 4e-5, (angle, width, delta)
            yield angle, width, fine, delta


def measure(folder, seeds):
    times = {"cpu": [], "metal": [], "beauty": []}
    worst = [0., 0., 0.]
    for angle, width, reference, delta in references():
        worst[2] = max(worst[2], delta)
        print("degrees", angle, "alpha", width, "quadrature drift", delta, flush=True)
        for bsdf in (True, False):
            doc = slab(angle, width, bsdf)
            earlier = {}
            for depth in DEPTHS:
                expected = [channel[depth-1] for channel in reference]
                means = []
                for backend in ("cpu", "metal"):
                    samples = [[], [], []]
                    for seed in seeds:
                        film, _, result, _ = render(folder, doc, backend, seed, depth=depth)
                        times[backend].append(result["render_ms"])
                        if backend == "metal":
                            times["beauty"].append(result["performance"]["metal"]["beauty_ms"])
                        for i in range(3):
                            samples[i].extend(film[i::4])
                    rgb = []
                    for data, target in zip(samples, expected):
                        value = fsum(data)/len(data)
                        error = abs(value-target)
                        limit = 6*stdev(data)/sqrt(len(data)) + .00014
                        assert error < limit, (angle, width, bsdf, depth, backend, target, value, limit)
                        worst[0] = max(worst[0], error)
                        rgb.append(value)
                    assert rgb[0] > rgb[1] > rgb[2]
                    if backend in earlier:
                        # Common random numbers isolate the newly admitted
                        # internal reflections, even when front glare dominates.
                        old, target = earlier[backend]
                        gain = [a-b for a, b in zip(samples[0], old)]
                        assert min(gain) >= 0 and max(gain) > 0
                        residual = fsum(gain)/len(gain) - (expected[0]-target)
                        assert abs(residual) < 6*stdev(gain)/sqrt(len(gain)) + .00014, residual
                    earlier[backend] = samples[0], expected[0]
                    means.append(rgb)
                paired = max(abs(a-b) for a, b in zip(*means))
                assert paired < .0003, paired
                worst[1] = max(worst[1], paired)
                print("BSDF" if bsdf else "default", depth, "reference, CPU, Metal",
                      *[[round(x, 7) for x in row] for row in [expected, *means]], flush=True)
    print("Worst channel error, paired difference and quadrature change", worst)
    print("Median render and Metal beauty ms", {key: median(v) for key, v in times.items()})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="use the first seed only")
    options = parser.parse_args()
    with TemporaryDirectory(dir=ROOT/"build") as work:
        measure(Path(work), SEEDS[:1] if options.check else SEEDS)
