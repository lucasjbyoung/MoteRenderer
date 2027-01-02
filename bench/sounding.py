"""Time two fills of Sounding with identical samples and raw replay."""

from array import array
import json
from math import isfinite, sqrt
from pathlib import Path
from statistics import median
from struct import iter_unpack
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]


def shot(root, source, fill, backend):
    with TemporaryDirectory(dir=root) as temp:
        scene = Path(temp) / "Sounding.mote"
        out = Path(temp) / "film"
        source["meshes"][0]["vessel"]["fill"] = fill
        scene.write_text(json.dumps(source))
        subprocess.run(
            [
                ROOT / "build/mote-render",
                "render",
                scene,
                "--backend",
                backend,
                "--width",
                "352",
                "--height",
                "220",
                "--spp",
                "128",
                "--seed",
                "42",
                "--hit-order",
                "stable",
                "--depth",
                "10",
                "--roulette",
                "3",
                "--aovs",
                "geometry",
                "--format",
                "raw",
                "--output",
                out,
            ],
            stdout=subprocess.DEVNULL,
            check=True,
        )
        report = json.loads((out / "result.json").read_bytes())
        assert report["interior_stats"]["model"] == "vessel"
        film = (out / "frame.rgba").read_bytes()
        geom = (out / "frame.geom").read_bytes()
        assert len(film) == 352 * 220 * 16 and len(geom) == 352 * 220 * 32
        return film, geom, report


def compare(a, b):
    first, second = (array("f", data) for data in (a, b))
    error = total = 0
    for i, (x, y) in enumerate(zip(first, second)):
        assert isfinite(x) and isfinite(y)
        if i % 4 < 3:
            error += (x - y) ** 2
            total += x * x
    return sqrt(error / total)


def differences(first, second):
    # Distinguish centre-ray ownership from sampling differences in beauty.
    ids = [0] * 4
    for a, b in zip(*(iter_unpack("<16x4I", data[1]) for data in (first, second)), strict=True):
        for i in range(4):
            ids[i] += a[i] != b[i]
    errors = []
    for a, b in zip(*(iter_unpack("<3f4x", data[0]) for data in (first, second)), strict=True):
        errors.append(sum((x - y) ** 2 for x, y in zip(a, b)))
    worst = errors.index(max(errors))
    errors.sort()
    print(
        "Object, material, primitive, light mismatches",
        ids,
        "99th percentile RGB distance",
        sqrt(errors[int(0.99 * len(errors))]),
        "peak",
        sqrt(errors[-1]),
        "pixel",
        (worst % 352, worst // 352),
        "fraction of squared error in ten pixels",
        sum(errors[-10:]) / sum(errors) if any(errors) else 0,
    )


def measure(root):
    source = json.loads(subprocess.check_output([sys.executable, ROOT / "fixtures/sounding.py"]))
    levels = [0.62, 0.44]
    reference, times = {}, {fill: [] for fill in levels}
    for run in range(7):
        for fill in levels if run % 2 == 0 else reversed(levels):
            film, geom, stats = shot(root, source, fill, "metal")
            if run == 0:
                reference[fill] = film, geom
            else:
                assert reference[fill] == (film, geom)
                times[fill].append(stats["performance"]["metal"]["beauty_ms"])
    for fill in levels:
        film, geom, report = shot(root, source, fill, "cpu")
        rgb = compare(film, reference[fill][0])
        differences((film, geom), reference[fill])
        print(
            "Fill",
            fill,
            "CPU render ms",
            report["render_ms"],
            "Metal beauty ms",
            times[fill],
            "median",
            median(times[fill]),
            "CPU/Metal relative RGB L2",
            rgb,
            flush=True,
        )
    assert reference[0.62][1] != reference[0.44][1]
    change = compare(reference[0.62][0], reference[0.44][0])
    assert change > 0
    print("Metal fill relative RGB L2", change, "exact repeats PASS")


if __name__ == "__main__":
    with TemporaryDirectory(dir=ROOT / "build") as folder:
        measure(folder)
