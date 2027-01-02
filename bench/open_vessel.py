"""Open tank optical probes. Use --full for the four-seed image tests."""

from array import array
from math import acos, cos, exp, fsum, pi, radians, sin, sqrt
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
import json
import math
import subprocess
import sys

from liquid import AIR, GLASS, WATER, IOR, SPP, SIZE, beam, verify, scene, SEEDS

ROOT = Path(__file__).resolve().parents[1]
worker = ROOT / "build/mote-render"


def tank(doc, x=(1, 0, 0), y=(0, 1, 0), z=(0, 0, 1), origin=(0, 0, 0), height=0):
    # Analytic probes use z up and the floor at -0.08. Mote uses
    # local y up and the bottom centre at zero.
    v = dict(size=[2, 0.2, 2], wall=0.1, base=0.02, fill=(height + 0.08) / 0.18, liquid=1)
    t = [x, z, [-i for i in y], [a - 0.1 * b for a, b in zip(origin, z)]]
    doc["meshes"] = [dict(vessel=v)]
    doc["instances"] = [dict(mesh=0, material=0, transform=t)]


def cases():
    for a in (0, 35, 75):
        yield (
            "top" + str(a),
            "top",
            0,
            0.14,
            AIR,
            a,
            [(0, WATER), (-0.08, GLASS), (-0.1, AIR), (-0.12, None)],
        )
    yield "rim-top", "top", 0.95, 0.14, AIR, 0, [(0.1, GLASS), (-0.1, AIR), (-0.12, None)]
    yield "well", "top", 0, 0.044, AIR, 28, [(0, WATER), (-0.08, GLASS), (-0.1, AIR), (-0.12, None)]
    yield "base", "top", 0, -0.04, WATER, 24, [(-0.08, GLASS), (-0.1, AIR), (-0.12, None)]
    for z in (0.04, 0.00002, -0.00002, -0.04):
        other = AIR if z > 0 else WATER
        for angle in (0, 18):
            yield (
                f"side{z}-{angle}",
                "side",
                z,
                1.04,
                AIR,
                angle,
                [(1, GLASS), (0.9, other), (-0.9, GLASS), (-1, AIR), (-1.04, None)],
            )
    for angle in (0, 35, 50):
        yield f"wetted-{angle}", "side", -0.04, 0.91, GLASS, angle, [(0.9, WATER), (0.875, None)]
    for label, axis, h, eye, first, last, plane, target, back in (
        ("surface", "up", 0, 0.04, WATER, AIR, 0, -0.002, 0.02),
        ("rim", "side", 0.04, 0.95, GLASS, AIR, 0.9, 0.898, 0.97),
        ("wall", "side", -0.04, 0.95, GLASS, WATER, 0.9, 0.898, 0.97),
    ):
        critical = math.degrees(math.asin(IOR[last] / IOR[first]))
        for delta in (-0.05, 0.05):
            for mode, end in [("through", target), ("return", back)]:
                yield (
                    label + str(delta) + mode,
                    axis,
                    h,
                    eye,
                    first,
                    critical + delta,
                    [(plane, last), (end, None)],
                )


def build(axis, h, eye, angle, path, expect, shift=0):
    if axis != "side" and angle:
        h = 0.137
    doc = scene(eye, angle, path, expect, shift)
    tank(doc)
    doc["camera"]["eye"][1] = h
    doc["light"]["center"][1] = h

    def convert(p):
        x, y, z = p
        if axis == "side":
            return [z, x, y]
        if axis == "up":
            return [x, -y, -z]
        return p

    for group, keys in (("camera", ("eye", "forward", "right", "up")), ("light", ("center", "u", "v"))):
        for key in keys:
            doc[group][key] = convert(doc[group][key])
    return doc


def render(folder, worker, doc, backend, depth, seed):
    src = folder / "probe.mote"
    src.write_text(json.dumps(doc))
    with TemporaryDirectory(dir=folder) as name:
        out = Path(name) / "film"
        subprocess.run(
            [
                worker,
                "render",
                src,
                "--backend",
                backend,
                "--hit-order",
                "stable",
                "--spp",
                str(SPP),
                "--seed",
                str(seed),
                "--depth",
                str(depth),
                "--roulette",
                "65",
                "--aovs",
                "none",
                "--format",
                "raw",
                "--output",
                out,
            ],
            check=True,
            stdout=subprocess.DEVNULL,
        )
        result = json.loads((out / "result.json").read_bytes())
        return array("f", (out / "frame.rgba").read_bytes()), result


def check(folder):
    worst = [0] * 4
    costs = {"cpu": [], "metal": []}
    for label, axis, h, eye, medium, angle, path in cases():
        expected = beam(eye, medium, angle, path)
        doc = build(axis, h, eye, angle, path, expected)
        assert (expected is None) == (label.endswith("0.05through") and "-0.05" not in label)
        readings = []
        for backend in costs:
            frames = []
            for seed in SEEDS if "--full" in sys.argv else SEEDS[:1]:
                film, res = render(folder, worker, doc, backend, len(path) - 1, seed)
                assert res["interior_stats"]["camera_material"] == medium
                costs[backend].append(res["render_ms"])
                frames.append(film)
            result = verify((label, backend), frames, expected)
            readings.append(result[-1])
            worst[:3] = map(max, worst[:3], result[:3])
            if label in ("top35", "side-0.04-18", "surface0.05return"):
                replay, _ = render(folder, worker, doc, backend, len(path) - 1, SEEDS[0])
                assert replay == frames[0]
                moved = build(axis, h, eye, angle, path, expected, 0.003)
                offset, _ = render(folder, worker, moved, backend, len(path) - 1, SEEDS[0])
                verify(label, [offset], None)
        worst[3] = max(worst[3], abs(readings[0] - readings[1]))
        print(label, expected[2] if expected else 0, *readings, flush=True)
    print("Worst probability, glass m, water m, CPU-Metal difference", worst, flush=True)
    print("Median ms", {b: median(v) for b, v in costs.items()})
    assert worst[3] < 0.0003


def diagonal(medium):
    P = [(1, GLASS), (0.9, medium), (-0.9, GLASS), (-1, AIR), (-1.04, None)]
    x, lengths, p, scale = beam(1.04, AIR, 0, P)
    return P, [p * scale * exp(-lengths[GLASS] * 12), p * scale * exp(-lengths[WATER] * 3), p * scale]


def waterline(t, off, mirror, rows):
    path, dry = diagonal(AIR)
    _, wet = diagonal(WATER)
    doc = build("side", 0, 1.04, 0, path, beam(1.04, AIR, 0, path))
    doc["height"] = rows
    doc["camera"]["up"] = [0, 0, 0.0002]
    doc["camera"]["right"] = [0, 0.0002, 0]
    doc["light"]["v"] = [0, 0, 0.003]
    doc["light"]["u"] = [0, 0.003, 0]
    # Move the actual waterline away from local zero. Change
    # handedness, rotate the tank, camera and lamp around two axes.
    k = -1 if mirror else 1
    level = 0.037
    a, b = map(math.radians, [31, -47])
    ca, sa, cb, sb = math.cos(a), math.sin(a), math.cos(b), math.sin(b)

    def rigid(v):
        x, y, z = v
        q = x * ca + z * sa
        return [q * cb - y * sb, q * sb + y * cb, z * ca - x * sa]

    x, y, z = list(map(rigid, [[1, 0, 0], [0, 1, 0], [0, 0, k]]))
    pos = [off, -off * 0.78, off * 0.3]
    tank(doc, x, y, z, pos, level)

    def point(v):
        return [i + j + level * l for i, j, l in zip(rigid(v), pos, z)]

    for group, keys in (("camera", ("eye", "forward", "right", "up")), ("light", ("center", "u", "v"))):
        for i, key in enumerate(keys):
            doc[group][key] = (rigid if i else point)(doc[group][key])
    cols = []
    for backend in ("cpu", "metal"):
        frames = [render(t, worker, doc, backend, 4, seed)[0] for seed in SEEDS]
        avgs = []
        for r in range(rows):
            avgs.append(
                [
                    fsum(f[(r * SIZE + i) * 4 + c] for f in frames for i in range(SIZE))
                    / (SIZE * len(frames))
                    for c in range(3)
                ]
            )
        cols.append(avgs)
    # Look along -x with up vector +z. The camera origin lies at
    # the fill height. All points on each ray stay on its chosen side.
    worst = middle = 0
    for r in range(rows):
        mid = r * 2 + 1 == rows
        goal = (
            [0.5 * (x + y) for x, y in zip(dry, wet)]
            if mid
            else (dry if ((r * 2 + 1 < rows) != mirror) else wet)
        )
        err = max(abs(a - b) for A in cols for a, b in zip(A[r], goal))
        if mid:
            middle = err
        else:
            worst = max(worst, err)
    delta = max(abs(x - y) for a, b in zip(*cols) for x, y in zip(a, b))
    return worst, middle, delta


def target(medium, wall):
    path = [(-0.9, GLASS), (-0.925, None)] if wall else [(-0.1, None)]
    x, lengths, p, scale = beam(0.2, medium, 0, path)
    return path, [p * scale * exp(-lengths[GLASS] * 12), p * scale * exp(-lengths[WATER] * 3), p * scale]


def pupil(folder, offset, wall):
    radius = 0.015
    eye = radius * offset
    wet = (acos(offset) - offset * sqrt(1 - offset**2)) / pi
    path, air = target(AIR, wall)
    _, water = target(WATER, wall)
    expected = [a * (1 - wet) + b * wet for a, b in zip(air, water)]
    doc = build(
        "side",
        eye,
        0.2,
        0,
        path if wall else [(0.2, AIR)] + path,
        None if not wall else beam(0.2, AIR, 0, path),
    )
    doc["camera"].update(radius=radius, focus=1e5)
    doc["light"].update(u=[0, 0.02, 0], v=[0, 0, 0.02])
    tank(doc, origin=[-0.34, 0.5, 8.0])
    for point in [doc["camera"]["eye"], doc["light"]["center"]]:
        point[0] -= 0.34
        point[1] += 0.5
        point[2] += 8
    means = []
    for backend in ("cpu", "metal"):
        frames = []
        for seed in SEEDS:
            f, stats = render(folder, worker, doc, backend, 1, seed)
            assert stats["interior_stats"]["sampled_origin"]
            frames.append(f)
        means.append(
            [fsum(v for f in frames for v in f[i::4]) / (SIZE * SIZE * len(frames)) for i in range(3)]
        )
    err = max(abs(a - b) for A in means for a, b in zip(A, expected))
    delta = max(abs(x - y) for x, y in zip(*means))
    print(
        wall,
        offset,
        "wet",
        wet,
        "green",
        expected[1],
        means[0][1],
        means[1][1],
        "max err",
        err,
        "paired",
        delta,
        flush=True,
    )
    assert err < 0.004 and delta < 0.00015
    return err, delta


def prepare(fill, angle, clipped, mirror):
    a = radians(28)
    c, s = cos(a), sin(a)
    k = -1 if mirror else 1

    def rotate(v):
        x, y, z = v
        return [k * x * c + z * s, y, z * c - k * x * s]

    def point(v):
        return [p + q for p, q in zip(rotate(v), [0.35, -0.28, 0.125])]

    # Vary the three physical dimensions independently and keep the
    # reference in world metres. Only z scale affects the plane spacings.
    scale = [0.71, 1.2, 1.45]
    z = scale[2]
    floor, base = -0.08 * z, -0.1 * z
    eye = 0.21
    level = fill * z
    path = [(floor, GLASS), (base, AIR), (base - 0.02, None)]
    start = 0.5 * (level + floor) if clipped else eye
    if not clipped:
        path.insert(0, (level, WATER))
    expect = beam(start, WATER if clipped else AIR, angle, path)
    doc = build("top", 0, eye, angle, path, expect)
    if clipped:
        near = eye - start
        doc["camera"]["eye"][0] = -near * math.tan(radians(angle))
        doc["camera"]["near_clip"] = near / cos(radians(angle))
    tank(doc, rotate([scale[0], 0, 0]), rotate([0, scale[1], 0]), rotate([0, 0, z]), point([0, 0, 0]), fill)
    for group, keys in (("camera", ("eye", "forward", "right", "up")), ("light", ("center", "u", "v"))):
        for i, key in enumerate(keys):
            doc[group][key] = (rotate if i else point)(doc[group][key])
    if mirror:
        doc["light"]["v"] = [-x for x in doc["light"]["v"]]
    return doc, expect, len(path) - 1


def fill_levels(tmp):
    worst = [0] * 4
    for height in [-0.065, -0.025, 0.023, 0.082]:
        for angle in (0, 29):
            for near in (False, True):
                for mirror in (False, True):
                    d, expected, depth = prepare(height, angle, near, mirror)
                    signals = []
                    for backend in ("cpu", "metal"):
                        film, res = render(tmp, worker, d, backend, depth, 42)
                        stats = res["interior_stats"]
                        assert stats["camera_instance"] == 0 and stats["sampled_origin"] == near
                        result = verify((height, angle, near, mirror, backend), [film], expected)
                        worst[:3] = map(max, worst[:3], result[:3])
                        signals.append(result[-1])
                    print(height, angle, near, mirror, signals, flush=True)
                    worst[3] = max(worst[3], abs(signals[0] - signals[1]))
    assert worst[3] < 0.0003
    print("Worst probability, crystal m, liquid m, CPU-Metal", worst)


if __name__ == "__main__":
    with TemporaryDirectory(dir=ROOT / "build") as folder:
        folder = Path(folder)
        check(folder)
        if "--full" in sys.argv:
            fill_levels(folder)
            rows = [waterline(folder, d, m, n) for d in (0, 8, 64) for m in (False, True) for n in (24, 25)]
            errors = list(map(max, zip(*rows)))
            # Each row averages 24 x 256 x 4 quasi-random samples.
            # At half coverage six Bernoulli standard errors are 0.01914.
            print("Worst dry/wet, centre and CPU-Metal row errors", errors, flush=True)
            assert max(errors[:2]) < 0.02 and errors[2] < 0.005
            lens = [
                pupil(folder, t, w) for w in (False, True) for t in (-1, -0.75, -0.25, 0, 0.25, 0.75, 1)
            ]
            print("Worst pupil error and paired difference", list(map(max, zip(*lens))))
    print("Open vessel optical controls PASS")
