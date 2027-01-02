"""Original procedural landscapes. Emit a self-contained Mote snapshot, no asset downloads."""

from array import array
from base64 import b64encode
import json
from math import cos, exp, floor, pi, sin, tau
import random
import sys
import zlib


def mul(a, s):
    return [v * s for v in a]


def add(a, b):
    return [x + y for x, y in zip(a, b)]


def unit(v):
    return mul(v, sum(x * x for x in v) ** -0.5)


def cross(a, b):
    x, y, z = a
    i, j, k = b
    return [y * k - z * j, z * i - x * k, x * j - y * i]


def basis(x, y, z, angle, p):
    c, s = cos(angle), sin(angle)
    return [[x * c, 0, x * s], [0, y, 0], [-z * s, 0, z * c], p]


def pack(rows, width=3, indices=False):
    data = array("I" if indices else "f")
    if indices:
        last = 0
        for i in rows:
            data.append((i - last) & 0xFFFFFFFF)
            last = i
    else:
        for row in rows:
            data.extend(row)
    assert data.itemsize == 4 and len(data) % width == 0
    if sys.byteorder != "little":
        data.byteswap()
    result = dict(count=len(data) // width, zlib=b64encode(zlib.compress(data, 3)).decode())
    if indices:
        result["delta"] = True
    return result


class Mesh:
    def __init__(self):
        self.v, self.i, self.n, self.uv = [], [], [], []

    def tri(self, a, b, c):
        k = len(self.v)
        self.v.extend((a, b, c))
        self.i.extend((k, k + 1, k + 2))

    def rod(self, a, b, r, tip, sides=5):
        axis = unit(add(b, mul(a, -1)))
        u = unit(cross(axis, [1, 0, 0] if abs(axis[0]) < 0.8 else [0, 0, 1]))
        v = cross(axis, u)
        k = len(self.v)
        for j in range(sides):
            t = j * tau / sides
            d = add(mul(u, cos(t)), mul(v, sin(t)))
            self.v.extend([add(a, mul(d, r)), add(b, mul(d, tip))])
            p, q = k + 2 * j, k + 2 * ((j + 1) % sides)
            self.i.extend([p, q, p + 1, p + 1, q, q + 1])

    def grid(self, nx, ny):
        for j in range(ny):
            for i in range(nx):
                a = j * (nx + 1) + i
                b = a + nx + 1
                self.i.extend([a, a + 1, b, b, a + 1, b + 1])

    def record(self):
        indices = pack(self.i, 1, True)
        obj = dict(vertices=pack(self.v), indices=indices)
        if self.n:
            obj["normals"] = dict(values=pack(self.n), indices=indices)
        if self.uv:
            obj["uv_sets"] = [dict(name="st", values=pack(self.uv, 2), indices=indices)]
        return obj


class Scene:
    def __init__(self, eye, pitch, width, seed, size=1024):
        self.rng = random.Random(seed)
        self.u = self.rng.uniform
        self.doc = dict(
            version=1,
            width=size,
            height=size * 9 // 16,
            camera=dict(
                eye=eye,
                forward=[0, sin(pitch), -cos(pitch)],
                right=[width, 0, 0],
                up=mul([0, cos(pitch), sin(pitch)], width * 9 / 16),
            ),
            instances=[],
            meshes=[],
            materials=[],
            lights=[],
        )

    def sun(self, direction, energy, angle):
        self.doc["lights"].append(
            dict(kind="sun", direction=unit(direction), irradiance=energy, angle=angle)
        )

    def sky(self, colour):
        self.doc["environment"] = dict(width=1, height=1, pixels=[colour])

    def mesh(self, shape):
        meshes = self.doc["meshes"]
        meshes.append(shape.record() if isinstance(shape, Mesh) else shape)
        return len(meshes) - 1

    def place(self, name, shape, colour, tr=None):
        doc = self.doc
        mat = colour if isinstance(colour, dict) else dict(kind="diffuse", color=colour)
        if mat not in doc["materials"]:
            doc["materials"].append(mat)
        if not isinstance(shape, int):
            shape = self.mesh(shape)
        obj = dict(mesh=shape, material=doc["materials"].index(mat), id=name)
        if tr:
            obj["transform"] = tr
        doc["instances"].append(obj)


def noise(x, y, n=4096, height=None):
    def h(i, j):
        a = (i % n) * 1619 + (j % (height or n)) * 31337
        a = (a << 13) ^ a
        return 1 - ((a * (a * a * 15731 + 789221) + 1376312589) & 2147483647) / 1073741824

    i, j = floor(x), floor(y)
    u, v = x - i, y - j
    u, v = u * u * (3 - 2 * u), v * v * (3 - 2 * v)
    return (h(i, j) * (1 - u) + h(i + 1, j) * u) * (1 - v) + (
        h(i, j + 1) * (1 - u) + h(i + 1, j + 1) * u
    ) * v


def trail(d):
    return 0.24 + 0.92 * sin(d * 0.51 - 1.65) + 0.52 * sin(d * 0.91 - 0.2)


def ground(x, d):
    offset = x - trail(d)
    return (
        0.08 * sin(x * 1.2 + d * 0.8)
        + 0.035 * noise(x * 2, d * 2)
        + 0.014 * noise(7 * x, 7 * d)
        + 0.19 * noise(x * 0.37, d * 0.41)
        + (0.58 + 0.26 * sin(d * 0.48)) * (1 - exp(-0.37 * offset**2))
        + 0.024 * max(0, d - 6)
        + 0.051 * abs(x)
    )


def trunk(u):
    m = Mesh()
    n = 42
    rings = [0, 0.3, 0.55, 0.9, 1.4, 2, 3, 4, 6, 8, 11, 14, 17, 21, 26, 31]
    for y in rings:
        for i in range(n + 1):
            t = i * tau / n
            r = (
                1
                - y * 0.028
                + 0.044 * sin(8 * t + 0.2 * y)
                + 0.07 * sin(17 * t - 0.24 * y)
                + 0.04 * sin(3 * t)
                + exp(-y * 1.6) * (0.6 + 0.33 * sin(7 * t) + 0.2 * sin(5 * t))
            ) * u(0.97, 1.03)
            m.v.append((r * cos(t) + 0.17 * sin(0.71 * y), y, -r * sin(t) + 0.2 * sin(0.48 * y)))
            m.uv.append((2.5 * i / n, y * 0.52))
    m.grid(n, len(rings) - 1)
    return m


def bark(s):
    n = 512
    pixels = bytearray()
    detail = random.Random(918)
    for j in range(n):
        for i in range(n):
            warp = noise(i / n * 12, j / n * 6, 12, 6)
            x = i / n + 0.014 * warp + 0.002 * noise(i / n * 41, j / n * 41, 41)
            a = noise(x * 64, j / n * 9, 64, 9)
            b = noise(x * 173, j / n * 29, 173, 29)
            c = noise(x * 26, j / n * 4, 26, 4)
            f = (0.51 + 0.28 * c + 0.41 * a + 0.39 * b) * detail.uniform(0.52, 1.36)
            if abs(a) < 0.14:
                f *= 0.34
            for v in (86, 57, 36):
                pixels.append(max(2, int(f * v)))
    s.doc["textures"] = [
        dict(
            width=n,
            height=n,
            space="linear",
            wrap="repeat",
            filter="trilinear",
            tiles=[
                dict(
                    number=1001,
                    pixels=dict(
                        count=n * n, encoding="rgb8", zlib=b64encode(zlib.compress(pixels)).decode()
                    ),
                )
            ],
        )
    ]
    return dict(kind="diffuse", color=[1, 1, 1], maps=dict(uv_set="st", color=0))


def spray():
    # A drooping bough. Side shoots and fine, irregular sprays break up its silhouette.
    wood = Mesh()

    def stem(t):
        return [t, 0.17 * t * t - 0.19 * t, 0.018 * sin(t * 9)]

    for i in range(7):
        wood.rod(stem(i / 7), stem((i + 1) / 7), 0.016 - 0.002 * i, 0.014 - 0.002 * i, 4)
    # Fine needles are shared by the nearest boughs. The far silhouettes use fewer triangles.
    fine = Mesh()
    coarse = Mesh()
    rng = random.Random(6764)
    rand = rng.uniform
    for j in range(78):
        t = rand(0.104, 0.996)
        a = stem(t)
        l = rand(0.058, 0.31) * (1.2 - 0.92 * t)
        side = (-1) ** j
        b = add(a, [l * rand(0.35, 1.1), l * rand(-0.91, 0.52), l * side])
        wood.rod(a, b, 0.0028, 0.0005, 3)
        for k in range(11):
            f = rand(0.06, 0.98)
            base = add(mul(a, 1 - f), mul(b, f))
            axis = [rand(-0.017, 0.038), rand(-0.048, 0.025), side * rand(0.008, 0.04)]
            tip = add(base, axis)
            coarse.tri(base, add(base, [0.01, 0.004, 0.007 * side]), tip)
            for w in range(9):
                p = add(base, mul(axis, w / 10))
                q = add(
                    add(p, mul(axis, 0.3)),
                    [rand(-0.011, 0.014), rand(-0.018, 0.011), side * rand(-0.012, 0.011)],
                )
                fine.tri(p, add(p, [0.0017, 0.0016, 0.0015 * side]), q)
    return wood, coarse, fine


def fern(u):
    m = Mesh()
    for j in range(10):
        a = tau * j / 10 + u(-0.25, 0.25)
        radius = u(0.32, 0.92)
        height = u(0.62, 1.04)

        def stem(t):
            r = radius * t**1.3
            return [r * cos(a), height * t * (1.52 - radius * 1.37 * t), r * sin(a)]

        for i in range(8):
            m.rod(stem(i / 8), stem((i + 1) / 8), 0.005 - 0.0005 * i, 0.0045 - 0.0005 * i, 3)
        for i in range(21):
            t = 0.14 + i * 0.04
            for side in (-1, 1):
                start = stem(t + side * 0.008)
                length = 0.125 * (sin(pi * t) ** 0.6) * (1.3 - t * 0.57) * u(0.87, 1.1)
                tip = add(
                    stem(t + length * 0.53), [-side * length * sin(a), -0.035 * t, side * length * cos(a)]
                )
                mid = add(mul(add(start, tip), 0.5), [0, 0.017, 0])
                k = len(m.v)
                m.v.extend(
                    [
                        start,
                        add(mid, mul([cos(a), 0.28, sin(a)], 0.016)),
                        tip,
                        add(mid, mul([cos(a), 0.28, sin(a)], -0.016)),
                    ]
                )
                m.i.extend([k, k + 1, k + 2, k, k + 2, k + 3])
    return m


def stone(u):
    m = Mesh()
    n = 16
    for j in range(10):
        phi = (j / 9 - 0.5) * 3.07
        for i in range(n + 1):
            t = tau * i / n
            r = 0.96 + 0.08 * sin(4 * t + phi) + 0.06 * cos(7 * t - phi * 3) + u(-0.042, 0.042)
            m.v.append([cos(t) * cos(phi) * r, sin(phi) * r, -sin(t) * cos(phi) * r])
        m.v[-1] = m.v[-n - 1]
    m.grid(n, 9)
    return m


def brush(u):
    m = Mesh()
    for i in range(160):
        x, z = u(-0.23, 0.23), u(-0.23, 0.23)
        a, b = u(0, tau), u(0, tau)
        l = u(0.06, 0.28)
        w = u(0.002, 0.012)
        dx, dz = cos(a) * l, sin(a) * l
        p = len(m.v)
        for j in range(3):
            t = j / 3
            v = [x + 0.55 * dx * t * t, t * l - 0.04, z + 0.55 * dz * t * t]
            m.v.extend([v, add(v, [w * cos(b), 0.001, w * sin(b)])])
        m.v.append([x + dx * 0.65, 0.80 * l - 0.04, z + dz * 0.65])
        m.i.extend(p + j for j in (0, 1, 2, 2, 1, 3, 2, 3, 4, 4, 3, 5, 4, 5, 6))
    return m


def floor_detail(s, earth):
    u = random.Random(91).uniform
    patches = [s.mesh(brush(u)) for _ in range(2)]
    greens = [
        [0.35, 0.48, 0.063],
        [0.28, 0.36, 0.024],
        [0.1, 0.235, 0.049],
        [0.077, 0.146, 0.023],
        [0.46, 0.29, 0.067],
    ]
    for i in range(1850):
        d = u(1.55, 13)
        x = u(-0.79, 0.79) * d
        width = abs(x - trail(d))
        if width + noise(x, d) * 0.33 < 0.73:
            continue
        r = u(0.5, 1.8)
        s.place(
            f"Woodrush {i + 1}",
            patches[i % 2],
            greens[int(u(0, 5))],
            basis(r, r * u(0.48, 1.48) * 0.62, r, u(0, tau), [x, ground(x, d), -d]),
        )
    # Tiny curled shards of leaf litter, brightest at the trail edges.
    litter = [Mesh() for _ in range(4)]
    for i in range(17000):
        d = u(1.8, 11.5)
        x = trail(d) + u(-1.65, 1.65)
        y = ground(x, d) + 0.001
        a, r = u(0, tau), u(0.01, 0.078)
        if abs(x - trail(d)) < 0.52:
            r *= 0.6
        dx, dz = cos(a) * r, sin(a) * r
        m = litter[i % 4]
        v = len(m.v)
        m.v.extend(
            [
                [x - dx, y, -d - dz],
                [x + dz * 0.31, y + 0.012, -d - dx * 0.31],
                [x + dx, y + 0.007, -d + dz],
                [x - dz * 0.21, y + 0.02, -d + dx * 0.21],
            ]
        )
        m.i.extend([v, v + 1, v + 2, v, v + 2, v + 3])
    for i, c in enumerate(
        [[0.09, 0.05, 0.017], [0.36, 0.19, 0.04], [0.43, 0.26, 0.094], [0.18, 0.11, 0.035]]
    ):
        s.place(f"Leaf litter {i + 1}", litter[i], c)
    # Map a continuous forest floor with a meandering break in the moss.
    n = 384
    pixels = bytearray()
    for j in range(n):
        for i in range(n):
            x, d = 16 * i / n - 8, 16 * j / n
            a = noise(4 * x, d * 4)
            b = noise(22 * x, d * 18)
            edge = abs(x - trail(d)) + 0.29 * a + 0.124 * b
            f = min(1, max(0, (edge - 0.47) * 3))
            light = (0.8 + 0.27 * noise(x, d) + 0.27 * a + 0.32 * b) * u(0.61, 1.23)
            for c, v in zip([48, 32, 18], [31, 39, 8]):
                pixels.append(int(max(1, (c + (v - c) * f) * light)))
    s.doc["textures"].append(
        dict(
            width=n,
            height=n,
            space="linear",
            wrap="repeat",
            filter="trilinear",
            tiles=[
                dict(
                    number=1001,
                    pixels=dict(
                        count=n * n, encoding="rgb8", zlib=b64encode(zlib.compress(pixels)).decode()
                    ),
                )
            ],
        )
    )
    earth.uv = [[0.5 + x / 16, -z / 16] for x, y, z in earth.v]
    s.place("Needle path", earth, dict(kind="diffuse", color=[1, 1, 1], maps=dict(uv_set="st", color=1)))


def forest():
    s = Scene([-0.24, 1.56, 0.2], -0.035, 0.74, 579)
    s.doc["camera"].update(focus=6.1, radius=0.014)
    u = s.u
    s.sun([0.405, 0.19, -1], [60, 26, 6], 0.035)
    s.sky([0.215, 0.46, 0.71])
    s.doc["medium"] = dict(center=[0, 6, -21], size=[78, 15, 34], extinction=0.033, albedo=0.82, g=0.25)
    earth = Mesh()
    for j in range(262):
        d = -1 + j * 0.093 + max(0, j - 166) ** 2 * 0.0027
        for i in range(211):
            x = (i - 105) * 0.084 * (1 + max(0, d - 12) * 0.064)
            earth.v.append([x, ground(x, d), -d])
    earth.grid(210, 261)
    tree = s.mesh(trunk(u))
    wood = bark(s)
    log, sprig, needles = map(s.mesh, spray())
    # The original composition spent these draws on bark and boughs. Those
    # now have independent seeds. Keep the chosen gap in front of the sun.
    for _ in range(384**2 + 52 * (4 + 24 * 4)):
        s.rng.random()
    bracken = s.mesh(fern(u))
    rocks = [s.mesh(stone(u)) for i in range(4)]
    foliage = [[0.038, 0.103, 0.046], [0.082, 0.167, 0.054], [0.145, 0.226, 0.044]]
    bark_colour = [0.11, 0.063, 0.034]
    bases = [
        (-2.34, 3.8, 0.57),
        (2.99, 4.3, 0.5),
        (-3.38, 6.3, 0.43),
        (-1.33, 7, 0.34),
        (2.08, 7.6, 0.52),
        (4.75, 8.4, 0.27),
        (-3, 10, 0.34),
        (-0.54, 11, 0.32),
        (3, 11.1, 0.33),
    ]
    for i in range(680):
        x, d = u(-27, 34), u(3, 54)
        if d < 12 and abs(x) < 5 or abs(x - trail(d)) < 1.18 or abs(x) > 0.91 * d + 7:
            continue
        if all((x - a) ** 2 + (d - b) ** 2 > 2.7 for a, b, r in bases):
            bases.append((x, d, u(0.12, 0.49)))
    branches = Mesh()
    for i, (x, d, r) in enumerate(bases):
        y = ground(x, d) - 0.34
        tr = basis(r, u(0.74, 1.2), r, u(0, tau), [x, y, -d])
        tr[1][0] = u(-0.067, 0.067)
        tr[1][2] = u(-0.05, 0.05)
        if d > 6:
            tr[0] = mul(tr[0], 0.74)
            tr[2] = mul(tr[2], 0.74)
        s.place(f"Cedar {i + 1}", tree, wood, tr)
        for j in range(9 if d < 17 else 3):
            h = u(1.7, 11)
            a = u(0, tau)
            v = u(0.23, 1.7)
            p = [x + h * tr[1][0], y + h, -d + h * tr[1][2]]
            branches.rod(p, add(p, [v * cos(a), v * u(-0.41, 0.52), v * sin(a)]), 0.025, 0.002)
        if d > 33:
            continue
        for j in range(8):
            h = u(3.5, 12) if j < 6 else u(1.4, 7)
            a = u(0, tau)
            l = u(1.6, 3.8)
            mat = s.rng.choice(foliage)
            trb = basis(l, l, l, a, [x + h * tr[1][0], y + h, -d + h * tr[1][2]])
            if j > 1 and not (i < 9 and j in (4, 6, 7)):
                continue
            s.place(f"Limb {i + 1}.{j + 1}", log, bark_colour, trb)
            s.place(f"Spray {i + 1}.{j + 1}", needles if i < 9 else sprig, mat, trb)
    s.place("Deadfall", branches, bark_colour)
    for i in range(410):
        d = u(1.2, 16)
        side = s.rng.choice((-1, 1))
        x = trail(d) + side * u(0.8, 5.2)
        r = u(0.14, 0.88)
        if abs(x) < d * 0.92:
            s.place(
                f"Fern {i + 1}",
                bracken,
                s.rng.choice([[0.18, 0.36, 0.046], [0.34, 0.49, 0.067], [0.087, 0.22, 0.025]]),
                basis(r, r, r, u(0, tau), [x, ground(x, d) - 0.058, -d]),
            )
    for i in range(830):
        x, d = u(-7, 7), u(1.6, 19)
        r = u(0.056, 0.34) if abs(x - trail(d)) > 0.91 else u(0.018, 0.091)
        s.place(
            f"Stone {i + 1}",
            s.rng.choice(rocks),
            s.rng.choice([[0.10, 0.097, 0.069], [0.119, 0.143, 0.048], [0.077, 0.093, 0.067]]),
            basis(r, r * u(0.4, 0.97), r * u(0.65, 1.3), u(0, tau), [x, ground(x, d) - 0.07 * r, -d]),
        )

    def opening(obj):
        if obj["id"].startswith(("Cedar", "Limb", "Spray")):
            x, _, z = obj["transform"][-1]
            return (-z > 13 and abs(x + 0.42 * (z + 6)) < 3.4 and x > 0) or (
                -z > 11 and abs(x + 0.405 * (z + 3) + 1.65) < 0.58
            )
        return False

    s.doc["instances"] = [o for o in s.doc["instances"] if not opening(o)]
    floor_detail(s, earth)
    # Young saplings near the opening catch the low sun.
    for i, (x, d, h) in enumerate(
        [
            (-2.6, 8, 3.9),
            (4.73, 9, 3.67),
            (-3.2, 9.6, 3),
            (1.84, 12.5, 2.5),
            (-1.73, 13, 4.7),
            (4.05, 11, 2.3),
            (-3.31, 5.25, 3.28),
        ]
    ):
        y = ground(x, d)
        s.place(f"Sapling {i + 1}", tree, wood, basis(0.056, h / 30, 0.056, 0, [x, y - 0.13, -d]))
        for j in range(47):
            l = u(0.54, 1.35) * (1 - j / 54)
            t = basis(l, l, l, j * 2.4, [x, y + h * (0.12 + j / 53), -d])
            t[0][1] = u(-0.27, 0.05) * l
            s.place(f"Twig {i + 1}.{j + 1}", log, bark_colour, t)
            s.place(f"Needles {i + 1}.{j + 1}", sprig, s.rng.choice(foliage), t)
    return s.doc


WAVES = [
    (1.6, 11, 0.0016, 7),
    (-3.8, 8.9, 0.0016, 6),
    (4.35, 14, 0.0011, 8),
    (6.8, 16, 0.00087, 8),
    (0.93, 5, 0.0027, 4),
    (-5, 5.4, 0.0013, 5),
    (-0.41, 2.1, 0.004, 3),
    (1.1, -2, 0.0021, -3),
]


def waves():
    m = Mesh()
    # Perspective spacing keeps the small ripples near the camera resolved.
    for j in range(292):
        d = 1.5 * exp(j * 0.015)
        for i in range(253):
            x = (i - 126) * d * 0.0059
            y = dx = dz = 0
            for a, b, k, _ in WAVES:
                angle = a * x + b * d
                y += k * sin(angle)
                dx += k * a * cos(angle)
                dz -= k * b * cos(angle)
            m.v.append([x, y, -d])
            m.n.append(unit([-dx, 1, -dz]))
    m.grid(252, 291)
    return m


def fir(u):
    m = Mesh()
    m.rod([0, 0, 0], [0, 1, 0], 0.014, 0.001, 5)
    for i in range(185):
        h = u(0.14, 0.99)
        a = i * 2.4
        r = u(0.08, 0.24) * (1 - h) ** 0.72
        for k in range(4):
            x, z = r * cos(a), r * sin(a)
            p = [x * 0.86, h - 0.25 * r, z * 0.86]
            t = add(p, [u(-0.036, 0.036), u(-0.015, 0.036), u(-0.036, 0.036)])
            m.tri([0, h + 0.016, 0], [x, h - r * 0.35, z], t)
    return m


def ridge(x, d):
    radius = max(
        38 - abs(x + 12) * 0.88 - abs(d - 116) * 0.87,
        34 - abs(x + 7) * 1.3 - abs(d - 114) * 1.2,
        30 - abs(x + 22) * 0.8 - abs(d - 111) * 0.6,
        31 - abs(x + 34) * 0.78 - abs(d - 110) * 0.92,
        28 - abs(x - 16) * 0.94 - abs(d - 114) * 0.56,
        30 - abs(x - 48) * 0.77 - abs(d - 99) * 0.86,
        25 - abs(x + 62) * 0.99 - abs(d - 93) * 0.41,
    )
    offset = 2.5 * noise(x * 0.24, d * 0.11) + 1.5 * noise(x * 0.067, d * 0.08)
    for scale, amp in ((0.065, 8), (0.133, 4), (0.32, 1.75), (0.73, 0.83), (1.64, 0.47), (3.4, 0.23)):
        offset += amp * (0.42 - abs(noise(x * scale, d * scale * 0.72)))
    return radius + offset


def cutter(s):
    # Windswept gaff sail and jib. Coordinates are local to the waterline.
    mast, hull, sheets = Mesh(), Mesh(), Mesh()
    mast.rod([0, 0, 0], [0, 2.87, 0], 0.024, 0.009)
    mast.rod([-0.03, 0.39, 0], [1.34, 0.43, 0], 0.021, 0.011)
    mast.rod([-1.47, 0.26, 0], [-0.8, 0.18, 0], 0.013, 0.018)
    for p, q in [
        ([-1.46, 0.26, 0], [0, 2.76, 0]),
        ([0, 2.69, 0], [1.19, 0.25, 0]),
        ([-0.12, 0.47, 0], [1.23, 0.24, 0]),
        ([0, 1.18, 0], [0.82, 1.96, 0.16]),
    ]:
        sheets.rod(p, q, 0.003, 0.003, 3)
    for y, w, l in [(-0.17, 0.18, 0.84), (0.045, 0.29, 1.04), (0.19, 0.32, 1.24), (0.214, 0.33, 1.26)]:
        for i in range(41):
            a = i * tau / 40
            hull.v.append([l * cos(a), y + 0.05 * cos(2 * a), -w * sin(a)])
    hull.grid(40, 3)
    sail = Mesh()
    for j in range(24):
        t = j / 23
        for i in range(21):
            a = i / 20
            x = a * (1.26 - 0.65 * t)
            sail.v.append(
                [
                    0.035 + x,
                    0.44 + t * (2.27 - 0.72 * a),
                    x * 0.34 + 0.22 * sin(a * pi) * sin(0.44 + 2.59 * t),
                ]
            )
    sail.grid(20, 23)
    jib = Mesh()
    for j in range(20):
        t = j / 19
        for i in range(17):
            a = i / 16
            x = -1.35 + 1.275 * t + a * (1.21 - 1.2 * t)
            jib.v.append(
                [x, 0.34 + 2.24 * t + 0.17 * a * (1 - t), (0.19 * sin(a * pi) - 0.25 * a) * (1 - t)]
            )
    jib.grid(16, 19)
    for i in range(20):
        mast.rod(hull.v[3 * 41 + 20 + i], hull.v[3 * 41 + 21 + i], 0.012, 0.012, 4)
    for i in (4, 9, 14, 18, 21):
        for j in range(20):
            a = 21 * i + j
            sheets.rod(add(sail.v[a], [0, 0, 0.002]), add(sail.v[a + 1], [0, 0, 0.002]), 0.002, 0.002, 3)
    t = basis(0.864, 0.864, 0.864, -0.21, [3.2, 0, -16.5])
    for part, m, c in [
        ("Hull", hull, [0.064, 0.021, 0.013]),
        ("Standing rigging", sheets, [0.041, 0.026, 0.016]),
        ("Mast", mast, [0.39, 0.23, 0.073]),
        ("Mainsail", sail, [0.85, 0.054, 0.009]),
        ("Jib", jib, [0.98, 0.155, 0.023]),
    ]:
        s.place(part, m, c, t)


def lake(water=None):
    s = Scene([0, 1.15, 0], 0.053, 0.672, 491)
    u = s.u
    s.sun([-0.94, 0.17, 0.31], [16, 4.1, 1.0], 0.15)
    sky = []
    for i in range(1800):
        h = max(0, cos((i + 0.5) * pi / 1800))
        sky.append(
            [0.025 + 4.6 * exp(-h * 10.3), 0.16 + 1.43 * exp(-h * 9.8), 0.42 + 0.75 * exp(-h * 6.8)]
        )
    s.doc["environment"] = dict(width=1, height=len(sky), pixels=sky)
    s.place("Lake surface", water if water is not None else waves(), dict(kind="dielectric", color=[1, 1, 1], ior=1.333))
    s.doc["instances"][-1]["visibility"] = dict(shadow=False)
    s.place(
        "Deep water",
        dict(
            vertices=[[-100, -0.8, 2], [100, -0.8, 2], [100, -0.8, -125], [-100, -0.8, -125]],
            indices=[0, 1, 2, 0, 2, 3],
        ),
        [0.003, 0.041, 0.05],
    )
    # Choose the snow line per face from height, slope and small drifts.
    rock, snow = Mesh(), Mesh()
    old = []
    for j in range(180):
        d = 64 + j * 0.34
        row = []
        for i in range(509):
            x = (i - 254) * 0.31
            p = [x + u(-0.11, 0.11), ridge(x, d), -d + u(-0.11, 0.11)]
            if i and j:
                for a, b, c in [(old[i - 1], old[i], p), (old[i - 1], p, row[-1])]:
                    if max(a[1], b[1], c[1]) < -0.5:
                        continue
                    n = unit(cross(add(b, mul(a, -1)), add(c, mul(a, -1))))
                    cover = n[1] * 13 + p[1] + noise(x * 0.46, d * 0.72) * 6 + u(-1, 1)
                    (snow if cover > 32 else rock).tri(a, b, c)
            row.append(p)
        old = row
    s.place("Granite", rock, [0.19, 0.214, 0.26])
    s.place("Alpenglow", snow, [0.94, 0.95, 0.99])
    cutter(s)
    trees = [s.mesh(fir(u)) for i in range(3)]
    for k, (a, b, d) in enumerate(
        [(-43, 42, 61), (-34, 7, 47), (1, 29, 39), (-28, -5.5, 32), (9.5, 25, 26)]
    ):
        land = Mesh()
        col = [
            [0.092, 0.156, 0.216],
            [0.05, 0.09, 0.127],
            [0.031, 0.062, 0.079],
            [0.017, 0.042, 0.046],
            [0.015, 0.038, 0.043],
        ][k]

        def terrain(x):
            return (
                0.17
                + (0.61 + 0.39 * noise(x * 0.23, k) + 0.093 * noise(x * 1.83, k))
                * (abs(x) / (d * 0.74)) ** 2
                * 6.7
            )

        for j in range(18):
            for i in range(211):
                x = a + (b - a) * i / 210
                h = terrain(x)
                land.v.append(
                    [
                        x,
                        (h + 0.9) * sin(pi * j / 17) - 0.85 + 0.26 * noise(x * 2, j),
                        -d - j * 0.48 + 0.54 * sin(x * 0.54),
                    ]
                )
        land.grid(210, 17)
        s.place(f"Headland {k + 1}", land, col)
        for i in range(825):
            x = u(a, b)
            h = u(0.34, 2.62) * (0.65 + 0.38 * noise(0.37 * x, k) + 0.18 * noise(2 * x, k))
            depth = u(0.4, 4.1)
            s.place(
                f"Silver fir {k + 1}.{i + 1}",
                trees[i % 3],
                mul(col, 0.68),
                basis(
                    h,
                    h,
                    h,
                    u(0, tau),
                    [
                        x,
                        (terrain(x) + 0.9) * sin(pi * depth / 8.16) - 1.16,
                        -d - depth + 0.54 * sin(x * 0.54),
                    ],
                ),
            )
    shingle = [s.mesh(stone(u)) for _ in range(3)]
    for i in range(390):
        a = -1 if i % 2 else 1
        x = u(9, 24) * a
        d = (32 if a < 0 else 26) + u(-1, 2)
        r = u(0.05, 0.67)
        s.place(
            f"Shingle {i + 1}",
            shingle[i % 3],
            [0.044, 0.048, 0.066],
            basis(r, r * 0.59, r * 0.88, u(0, tau), [x, -0.09, -d]),
        )
    return s.doc


def drift():
    s = Scene([0, 0, 5], 0, 0.58, 618)
    s.doc["camera"].update(radius=0.056, focus=5.32)
    s.sky([0.001, 0.002, 0.009])
    s.doc["lights"] = [
        dict(kind="point", center=[-2, 1.7, 2], intensity=[6, 20, 45]),
        dict(kind="point", center=[2, 0.6, 1.2], intensity=[24, 7, 2]),
    ]
    s.place(
        "Indigo",
        dict(
            vertices=[[-10, -8, -4], [10, -8, -4], [10, 8, -4], [-10, 8, -4]], indices=[0, 1, 2, 0, 2, 3]
        ),
        [0.002, 0.004, 0.013],
    )
    shape = s.mesh(dict(primitive="sphere"))
    p = dict(prototypes=[], positions=[], indices=[], radii=[], ids=[], origin=24, velocities=[])
    for colour in [
        [0.008, 1.76, 4.3],
        [0.12, 9.6, 16],
        [0.04, 0.14, 0.6],
        [8.1, 1.46, 0.14],
        [20, 9.6, 2.4],
        [0.95, 0.094, 0.027],
    ]:
        p["prototypes"].append(dict(mesh=shape, material=len(s.doc["materials"])))
        s.doc["materials"].append(dict(kind="diffuse", color=[0.1, 0.1, 0.1], emission=colour))
    u = s.u
    for i in range(40000):
        group = i % 2
        t = u(-1, 1)
        strand = (i % 42) // 2
        f = strand / 21
        a = t * 4.4 + group * pi + f * 0.88
        r = 0.81 + 0.19 * cos(t * 6 + f * 1.9)
        spread = 0.005 + u(0, 1) ** 6 * 0.28
        if i % 11 == 0:
            spread = 0.74
        g = s.rng.gauss
        x = t * 3.65 + g(0, spread)
        y = r * sin(a) + 0.32 * t + 0.512 * cos(6 * t + f * 3.7) + g(0, spread)
        z = r * cos(a) + g(0, spread)
        p["ids"].append(i + 1)
        p["indices"].append(3 * group + s.rng.choice([0, 0, 0, 1, 2, 2, 2]))
        p["positions"].append([round(v, 5) for v in [x, y, z]])
        p["radii"].append(round(0.0017 + 0.008 * u(0, 1) ** 4, 5))
        p["velocities"].append([0.51, round(0.62 * cos(a), 4), round(-0.62 * sin(a), 4)])
    s.doc["animation"] = dict(start=1, end=48, frame=24, tracks=[], fps=[24, 1], points=p)
    return s.doc


def breeze():
    # Allocate more rows along the viewing axis than across the lake.
    # Invert a blend of 15% logarithmic and 85% uniform depth spacing.
    from math import log

    m = Mesh()
    rows = 1024
    far = 1.5 * exp(291 * 0.015)
    for j in range(rows + 1):
        lo, hi = 1.5, far
        for _ in range(40):
            d = (lo + hi) * 0.5
            t = 0.15 * log(d / 1.5) / (291 * 0.015) + 0.85 * (d - 1.5) / (far - 1.5)
            if t < j / rows:
                lo = d
            else:
                hi = d
        m.v.extend(((i - 126) * d * 0.0059, 0, -d) for i in range(253))
    m.grid(252, rows)
    scene = lake(m)
    scene.update(width=768, height=432)
    terms = [dict(kx=a, kz=-b, amplitude=h, cycles=n, phase=0) for a, b, h, n in WAVES]
    scene["animation"] = dict(
        start=1, end=96, frame=1, fps=[24, 1], tracks=[],
        waves=dict(mesh=0, period=96, reverse=False, scale=1, terms=terms),
    )
    return scene


SCENES = {"Sunbreak": forest, "Alpenglow": lake, "Drift": drift, "Breeze": breeze}


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scene", choices=SCENES)
    args = parser.parse_args()
    print(json.dumps(SCENES[args.scene](), separators=(",", ":"), allow_nan=False))
