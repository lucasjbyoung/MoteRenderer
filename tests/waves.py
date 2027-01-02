"""Independent height, slope, shutter, motion and immutable wave revision checks."""

from base64 import b64decode
from copy import deepcopy
import json
import math
from pathlib import Path
import struct
import subprocess
import sys
import zlib

from mcp_client import Client

ROOT = Path(__file__).resolve().parents[1]


def sheet():
    vertices = [[x / 4, 0.25, -z / 4] for z in range(-4, 5) for x in range(-4, 5)]
    indices = []
    for j in range(8):
        for i in range(8):
            a = j * 9 + i
            indices.extend([a, a + 1, a + 9, a + 9, a + 1, a + 10])
    return dict(
        version=1, width=32, height=24,
        meshes=[dict(vertices=vertices, indices=indices)],
        instances=[dict(mesh=0, material=0)],
        materials=[dict(kind="diffuse", color=[0.8, 0.5, 0.4])],
        camera=dict(eye=[0, 2, 0], forward=[0, -1, 0], right=[0.4, 0, 0], up=[0, 0, -0.3]),
        lights=[dict(kind="sun", direction=[0.8, 0.6, 0], irradiance=[4, 3, 1], angle=0.15)],
        animation=dict(start=-4, end=12, frame=-1.75, tracks=[], waves=dict(
            mesh=0, period=8, terms=[
                dict(kx=2.5, kz=1, amplitude=0.055, cycles=1),
                dict(kx=0.5, kz=-3.5, amplitude=0.025, cycles=-2, phase=0.3),
            ])),
    )


def vectors(record):
    data = zlib.decompress(b64decode(record["zlib"], validate=True))
    assert len(data) == record["count"] * 12
    return list(struct.iter_unpack("<3f", data))


def check_pose(doc, baked, frame):
    assert "animation" not in baked
    mesh = baked["meshes"][0]
    assert mesh["normals"]["indices"] == mesh["indices"] == doc["meshes"][0]["indices"]
    shape = doc["animation"]["waves"]
    t = (frame + 4) / shape["period"] * (-1 if shape.get("reverse") else 1)

    def height(x, z):
        return 0.25 + shape.get("scale", 1) * math.fsum(
            a["amplitude"] * math.sin(a["kx"] * x + a["kz"] * z + a.get("phase", 0)
                                      + math.tau * a["cycles"] * t)
            for a in shape["terms"])

    for base, pos, normal in zip(doc["meshes"][0]["vertices"], vectors(mesh["vertices"]),
                                 vectors(mesh["normals"]["values"]), strict=True):
        x, _, z = base
        assert pos[0] == x and pos[2] == z and abs(pos[1] - height(x, z)) < 1e-7
        h = 1e-5
        dx = (height(x + h, z) - height(x - h, z)) / (2 * h)
        dz = (height(x, z + h) - height(x, z - h)) / (2 * h)
        length = math.hypot(dx, 1, dz)
        assert math.dist(normal, [-dx / length, 1 / length, -dz / length]) < 3e-7


def exercise(work, command):
    path = work / "ripples.mote"
    scratch = work / "sample.mote"
    doc = sheet()
    path.write_text(json.dumps(doc))

    def save(d):
        scratch.write_text(json.dumps(d))
        return scratch

    def evaluate(src, frame):
        return json.loads(command("evaluate", src, "--time", str(frame)))

    def render(src, name, backend="cpu", **opts):
        out = work / ("waves-" + name)
        settings = dict(backend=backend, spp=16, seed=42, format="raw", hit_order="stable", aovs="geometry")
        settings.update(opts)
        flags = [v for k, x in settings.items() for v in ("--" + k.replace("_", "-"), str(x))]
        command("render", src, "--output", out, *flags)
        return tuple((out / ("frame." + ext)).read_bytes() for ext in ("rgba", "geom"))

    original = evaluate(path, -1.75)
    check_pose(doc, original, -1.75)
    assert original == evaluate(path, 6.25)
    assert evaluate(path, -4) == evaluate(path, 4) == evaluate(path, 12)
    reverse = deepcopy(doc)
    reverse["animation"]["waves"]["reverse"] = True
    assert original == evaluate(save(reverse), 1.75)
    flat = deepcopy(doc)
    flat["animation"]["waves"]["scale"] = 0
    assert evaluate(save(flat), -4) == evaluate(scratch, 0.25)
    for change in (dict(mesh=4), dict(period=0), dict(period=1.2), dict(reverse=1), dict(scale=True),
                   dict(scale=-1), dict(extra=1), dict(terms=[]), dict(terms=[{}] * 9)):
        bad = deepcopy(doc)
        bad["animation"]["waves"].update(change)
        command("validate", save(bad), fail=True)
    for change in (dict(kx=0, kz=0), dict(amplitude=-1), dict(cycles=0.5), dict(phase=2000), dict(x=1)):
        bad = deepcopy(doc)
        bad["animation"]["waves"]["terms"][0].update(change)
        command("validate", save(bad), fail=True)
    for test in ("tilt", "winding", "index", "normal", "conflict", "budget"):
        bad = deepcopy(doc)
        m = bad["meshes"][0]
        if test == "tilt":
            m["vertices"][0][1] = 0
        elif test == "winding":
            m["indices"][:3] = m["indices"][:3][::-1]
        elif test == "index":
            m["indices"][0] = 81
        elif test == "normal":
            m["normals"] = dict(values=[[0, 1, 0]], indices=[0] * len(m["indices"]))
        elif test == "budget":
            m["vertices"] = dict(count=262145, zlib="")
        else:
            bad["animation"]["tracks"] = [dict(path="/meshes/0/vertices", keys=[dict(time=0, value=m["vertices"])])]
        command("validate", save(bad), fail=True)

    window = json.dumps(dict(open=-0.5, close=0.5, slices=4, pattern="midpoint"))
    other = deepcopy(doc)
    other["animation"]["tracks"] = [dict(path="/camera/eye", keys=[dict(time=0, value=[0, 2, 0])])]
    # Rebuild the four exposure midpoints and the geometry pose as ordinary
    # mesh keys. Verify every key against the independent phase and slope.
    keyed = deepcopy(doc)
    del keyed["animation"]["waves"]
    positions, normals = [], []
    for offset in (-0.375, -0.125, 0, 0.125, 0.375):
        t = -1.75 + offset
        pose = evaluate(path, t)
        check_pose(doc, pose, t)
        mesh = pose["meshes"][0]
        positions.append(dict(time=t, value=vectors(mesh["vertices"])))
        normals.append(dict(time=t, value=vectors(mesh["normals"]["values"])))
    keyed["meshes"][0]["normals"] = dict(values=normals[2]["value"], indices=mesh["indices"])
    keyed["animation"]["tracks"] = [dict(path="/meshes/0/vertices", keys=positions),
                                    dict(path="/meshes/0/normals/values", keys=normals)]
    for backend in ("cpu", "metal"):
        film = render(path, backend, backend, aovs="motion")
        assert film == render(save(original), backend + "-frozen", backend)
        vectors_out = (work / ("waves-" + backend) / "frame.motion").read_bytes()
        motion = list(struct.iter_unpack("<4fI", vectors_out))
        # Reconstruct the ray's XZ point from axial depth. On our regular
        # grid the triangle and its weights follow without a primitive ID.
        assert len(motion) == 768
        for i, pixel in enumerate(motion):
            depth = struct.unpack_from("<f", film[1], i * 32)[0]
            x, y = i % 32 + 0.5, i // 32 + 0.5
            u, v = (x - 16) * depth / 10 + 4, (12 - y) * depth / 10 + 4
            a, b = math.floor(u), math.floor(v)
            assert 0 <= a < 8 and 0 <= b < 8
            r, s = u - a, v - b
            w = [1-r-s, r, s, 0] if r+s <= 1 else [0, 1-s, 1-r, r+s-1]
            for side, t in enumerate((-2.75, -0.75)):
                def sample(j, k):
                    return 0.25 + sum(term["amplitude"] * math.sin(
                        term["kx"] * (j-4)/4 + term["kz"] * (4-k)/4 + term.get("phase", 0)
                        + math.tau * term["cycles"] * (t+4)/8)
                        for term in doc["animation"]["waves"]["terms"])

                height = sum(w[k] * sample(a + k % 2, b + k // 2) for k in range(4))
                scale = depth / (2 - height)
                px, py = 16 + (x-16) * scale, 12 + (y-12) * scale
                visible = 0 <= px < 32 and 0 <= py < 24
                assert bool(pixel[4] & (1 << side)) == visible, (i, side, pixel, px, py)
                if visible:
                    assert math.dist((px-x, py-y), pixel[2*side:2*side+2]) < 1e-4
        assert max(abs(x) for row in motion for x in row[:4]) > 0.1
        blur = render(path, backend + "-blur", backend, shutter=window)
        assert blur == render(save(other), backend + "-track", backend, shutter=window)
        assert blur == render(save(keyed), backend + "-keys", backend, shutter=window)
        assert blur[0] != film[0] and blur[1] == film[1]
    # Compare a resumed range against a stand-alone pose from the same frame.
    dest = work / "waves-range"
    args = ("sequence", path, "--output", dest, "--start", "-3", "--end", "-1",
            "--backend", "cpu", "--spp", "16", "--seed", "42", "--hit-order", "stable",
            "--aovs", "geometry", "--format", "raw")
    command(*args, "--limit", "1")
    command(*args, "--resume")
    for t in (-3, -2, -1):
        frame = dest / f"frame-{t}"
        assert render(path, "single" + str(t), time=t) == tuple(
            (frame / ("frame." + ext)).read_bytes() for ext in ("rgba", "geom"))

    start = [sys.executable, ROOT / "tools/mote_mcp.py", "--scene", path]
    with subprocess.Popen(start, cwd=work, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as p:
        try:
            c = Client(p)
            c.send("initialize", dict(protocolVersion="2025-11-25", capabilities={},
                                      clientInfo=dict(name="waves", version="1")))
            c.send("notifications/initialized", notify=True)
            spec = c.call("describe", section="snapshot")["snapshot"]["properties"]
            fields = spec["animation"]["properties"]["waves"]["properties"]
            assert set(fields) == {"mesh", "period", "terms", "scale", "reverse"}
            assert set(fields["terms"]["items"]["properties"]) == {"kx", "kz", "amplitude", "cycles", "phase"}
            prefix = "/animation/waves"
            stats = c.call("validate", scene="ripples")["wave_stats"]
            assert stats["fraction"] == 2.25 / 8 and stats["vertices"] == 81 and stats["triangles"] == 128
            assert stats["scale"] == 1 and stats["reverse"] is False and stats["terms"][0]["phase"] == 0
            path.unlink()
            for field, value in [("period", 0), ("scale", -1), ("terms/1/cycles", 3.5)]:
                change = dict(op="add" if field == "scale" else "replace", path=prefix + "/" + field, value=value)
                c.call("edit", scene="ripples", revision=0, changes=[change], error=True)
            for key, default in [("scale", 1), ("reverse", False), ("terms/0/phase", 0)]:
                assert c.call("inspect", scene="ripples", view="resolved", path=prefix + "/" + key)["value"] == default
            updated = dict(period=4, scale=1.25, reverse=True,
                           terms=[dict(kx=-2, kz=1.2, amplitude=0.07, cycles=-1, phase=0.8)])
            changes = [dict(op="replace" if key in ("period", "terms") else "add", path=prefix + "/" + key, value=v) for key, v in updated.items()]
            assert c.call("edit", scene="ripples", revision=0, changes=changes)["revision"] == 1
            result = []
            for revision in (0, 1):
                frozen = json.loads(c.snapshot("ripples", revision))
                if revision:
                    assert frozen["animation"]["waves"] == dict(mesh=0, **updated)
                check_pose(frozen, evaluate(save(frozen), -1.75), -1.75)
                state = c.call("validate", scene="ripples", revision=revision)["wave_stats"]
                if revision:
                    assert all(state[k] == v for k, v in updated.items())
                for backend in ("cpu", "metal"):
                    reference = render(scratch, f"revision-{revision}-{backend}", backend)
                    job = c.call("render", scene="ripples", revision=revision, backend=backend,
                                 spp=16, seed=42, format="raw", hit_order="stable", aovs="geometry")["job"]
                    report = c.wait(job)
                    assert report["state"] == "complete" and report["wave_stats"] == state
                    assert (c.read(job, "rgba"), c.read(job, "geom")) == reference
                result.append(reference)
            assert result[0][0] != result[1][0] and result[0][1] != result[1][1]
        finally:
            p.stdin.close()
            assert p.wait(timeout=10) == 0
    print("Waves, signed phases, derivative normals, retime, motion, resume and MCP replay PASS")
