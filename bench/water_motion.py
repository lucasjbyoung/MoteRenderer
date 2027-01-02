"""Moving water reference. A travelling sine wave, two split detectors and a box shutter."""

from array import array
import json
from math import asin, atan, cos, dist, fsum, isfinite, log, sin, sqrt, tan, tau
from pathlib import Path
import struct
import subprocess
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
IOR = 1.333
SIZE, SPP = 16, 1024
AMPLITUDE, PHASE, SPEED = 0.045, 1.47, 0.25
LEFT, RIGHT = 0.32, 0.028


def wave(x, t):
    phase = tau * (x - SPEED * (t - 1)) + PHASE
    return AMPLITUDE * sin(phase), AMPLITUDE * tau * cos(phase)


def response(t):
    # Vertical pencil ray, upward-facing interface, target planes 2 m above
    # and 1 m below mean height. The signs distinguish the two motions.
    h, slope = wave(0, t)
    angle = atan(slope)
    refracted = asin(sin(angle) / IOR)
    c, d = cos(angle), cos(refracted)
    rs = ((c - IOR * d) / (c + IOR * d)) ** 2
    rp = ((d - IOR * c) / (d + IOR * c)) ** 2
    r = (rs + rp) / 2
    xr = -(2 - h) * tan(2 * angle)
    xt = (1 + h) * tan(angle - refracted)
    return r * (xr > LEFT), 1 - r, (1 - r) * (xt > RIGHT)


def average(samples):
    return tuple(fsum(v) / len(v) for v in zip(*samples))


def integrate(n):
    return average(response(0.5 + (i + 0.5) / n) for i in range(n))


def scene(cells, steps, smooth):
    # Offset the grid. The beam is inside a facet, a quarter-cell from its left edge.
    coords = [(i - 0.25) / cells for i in range(-cells, cells + 1)]

    def vertex(t):
        return [[x, y, wave(x, t)[0]] for x in coords for y in (-1, 1)]

    def normal(t):
        result = []
        for x in coords:
            slope = wave(x, t)[1]
            c = 1 / sqrt(1 + slope * slope)
            result.extend([[-slope * c, 0, c]] * 2)
        return result

    triangles = [j + i for j in range(0, 4 * cells, 2) for i in [0, 2, 1, 1, 2, 3]]
    mesh = dict(vertices=vertex(1), indices=triangles)

    def track(name, sample):
        return dict(
            path="/meshes/0/" + name,
            keys=[dict(time=0.5 + i / steps, value=sample(0.5 + i / steps)) for i in range(steps + 1)],
        )

    tracks = [track("vertices", vertex)]
    if smooth:
        mesh["normals"] = dict(values=normal(1), indices=triangles.copy())
        tracks.append(track("normals/values", normal))

    def strip(a, b, z, color):
        return dict(
            center=[(a + b) / 2, 0, z],
            u=[(b - a) / 2, 0, 0],
            v=[0, -0.2 if z > 0 else 0.2, 0],
            emission=color,
        )

    # Remove the radiance scaling when the ray crosses into water.
    q = IOR**2
    return dict(
        version=1,
        width=SIZE,
        height=SIZE,
        camera=dict(eye=[0, 0, 1], forward=[0, 0, -1], right=[2e-6, 0, 0], up=[0, 2e-6, 0]),
        lights=[
            strip(LEFT, 2, 2, [1, 0, 0]),
            strip(-1, RIGHT, -1, [0, q, 0]),
            strip(RIGHT, 1, -1, [0, q, q]),
        ],
        meshes=[mesh],
        instances=[dict(mesh=0, material=0)],
        materials=[dict(kind="dielectric", color=[1] * 3, ior=IOR)],
        animation=dict(start=0, end=2, frame=1, tracks=tracks),
    )


def render(doc, backend, n):
    with TemporaryDirectory(dir=ROOT / "build") as temp:
        src = Path(temp) / "wave.mote"
        out = Path(temp) / "film"
        src.write_text(json.dumps(doc, separators=(",", ":")))
        window = dict(open=-0.5, close=0.5, pattern="midpoint", slices=n)
        flags = ["--shutter", json.dumps(window)] if n else []
        subprocess.run(
            [
                ROOT / "build/mote-render",
                "render",
                src,
                "--output",
                out,
                "--backend",
                backend,
                "--hit-order",
                "stable",
                "--spp",
                str(SPP),
                "--depth",
                "1",
                "--seed",
                "42",
                *flags,
                "--format",
                "raw",
                "--aovs",
                "geometry",
            ],
            check=True,
            stdout=subprocess.DEVNULL,
        )
        values = array("f", (out / "frame.rgba").read_bytes())
        raw = (out / "frame.geom").read_bytes()
        assert len(values) == SIZE * SIZE * 4 and all(isfinite(x) and x >= 0 for x in values)
        assert len(raw) == SIZE * SIZE * 32
        assert all(hit[4:6] == (1, 1) for hit in struct.iter_unpack("<4f4I", raw))
        # Geometry uses the centre pose and face normals. Recover the slope
        # from the first beam's geometric normal, independently of shading.
        depth, nx, _, nz = struct.unpack_from("<4f", raw)
        center = 1 - depth, -nx / nz
        result = json.loads((out / "result.json").read_bytes())
        rgb = tuple(fsum(values[i::4]) / (SIZE**2) for i in range(3))
        return rgb, center, result["render_ms"], raw


def absorbing_slab():
    # Extend the animated interface to a closed volume. Both strips
    # underneath now emit equal green and blue. Absorb only blue.
    doc = scene(64, 16, True)
    mesh = doc["meshes"][0]
    positions, normals = doc["animation"]["tracks"]
    n = len(mesh["vertices"])
    for row in [mesh["vertices"]] + [k["value"] for k in positions["keys"]]:
        row.extend([[x, y, -1.5] for x, y, _ in row])
    extra = [[0, 0, -1], [0, -1, 0], [1, 0, 0], [0, 1, 0], [-1, 0, 0]]
    for row in [mesh["normals"]["values"]] + [k["value"] for k in normals["keys"]]:
        row.extend(extra)
    idx, ns = mesh["indices"], mesh["normals"]["indices"]
    ns.extend([n] * len(idx))
    idx.extend([i + n for i in reversed(idx)])

    def wall(a, b, side):
        idx.extend([a, n + a, b, b, n + a, n + b])
        ns.extend([n + side] * 6)

    for i in range(0, n - 2, 2):
        wall(i, i + 2, 1)
        wall(i + 3, i + 1, 3)
    wall(n - 2, n - 1, 2)
    wall(1, 0, 4)
    doc["materials"][0]["absorption"] = [0, 0, 1.25]
    doc["lights"][1]["emission"][2] = IOR**2
    return doc


def distances():
    doc = absorbing_slab()
    worst = paired = 0
    for t in (0.5, 0.75, 1, 1.25, 1.5):
        doc["animation"]["frame"] = t
        h, slope = wave(0, t)
        angle = atan(slope)
        expected = (1 + h) / cos(angle - asin(sin(angle) / IOR))
        readings = []
        for backend in ("cpu", "metal"):
            (_, green, blue), _, _, _ = render(doc, backend, 0)
            readings.append(-log(blue / green) / 1.25)
        worst = max(worst, *(abs(m - expected) for m in readings))
        paired = max(paired, abs(readings[0] - readings[1]))
        print("Frame", t, "expected and observed metres", expected, *readings)
    # At 64 cells the height interpolation bound is 54.3 micrometres.
    # Allow another 25.7 for refraction, camera spread and accumulation.
    assert worst < 0.00008 and paired < 0.000002
    print("Worst absolute path error and paired difference", worst, paired, "PASS")


def study():
    target = integrate(65536)
    assert dist(target, integrate(131072)) < 0.00002
    print("Continuous shutter", target, "instant", response(1), "height and slope", wave(0, 1))
    assert response(1)[2] == 0 and target[2] > 0.3
    worst = 0
    for cells, smooth in [(8, False), (8, True), (64, True)]:
        doc = scene(cells, 16, smooth)
        matte = {}
        for n in (4, 16, 64):
            reference = integrate(n)
            signals = []
            for backend in ("cpu", "metal"):
                rgb, g, ms, geom = render(doc, backend, n)
                signals.append(rgb)
                assert matte.setdefault(backend, geom) == geom
                print(
                    cells,
                    "smooth" if smooth else "flat",
                    backend,
                    n,
                    "RGB",
                    rgb,
                    "height and slope",
                    g,
                    "ms",
                    ms,
                    flush=True,
                )
                if cells == 64:
                    h, s = wave(0, 1)
                    # The centre beam falls one quarter of the way across
                    # a linear segment. Bound linear interpolation and the
                    # difference between a secant and the local derivative.
                    curvature = AMPLITUDE * tau * tau
                    assert abs(g[0] - h) < curvature / (8 * cells * cells) + 1e-6
                    assert abs(g[1] - s) < curvature / (2 * cells) + 1e-5
                    # Keep temporal quadrature separate from detector
                    # error. Allow sampling and interpolated normal error.
                    assert max(abs(a - b) for a, b in zip(rgb, reference)) < 0.002
            worst = max(worst, dist(*signals))
            print("Midpoint", reference, "absolute blue error vs integral", abs(signals[1][2] - target[2]))
    assert worst < 0.0001
    print("Maximum CPU and Metal RGB distance", worst, "PASS")


if __name__ == "__main__":
    study()
    distances()
