"""A single authored tank, measured camera rays, frozen CLI and MCP revisions."""

import json
import math
from array import array
from copy import deepcopy
from pathlib import Path
from struct import unpack_from
import subprocess
import sys

from mcp_client import Client

ROOT = Path(__file__).resolve().parents[1]


def exercise(work, command):
    path = work / "sound.mote"
    original = json.loads(subprocess.check_output([sys.executable, ROOT / "fixtures/sounding.py"]))
    mine = original["meshes"][0]["vessel"]
    scratch = work / "test-vessel.mote"

    def save(d):
        scratch.write_text(json.dumps(d))
        return scratch

    def inspect(d):
        log = command("validate", save(d))
        return json.loads(
            next(s for s in log.splitlines() if s.startswith("interior_stats ")).split(" ", 1)[1]
        )

    for invalid in (
        dict(size=[1, 2, 0]),
        dict(wall=1),
        dict(wall=0),
        dict(base=1.74),
        dict(fill=1),
        dict(fill=0.009),
        dict(fill=True),
        dict(liquid=0),
        dict(liquid=2),
        dict(liquid=999),
        dict(unknown=True),
    ):
        doc = deepcopy(original)
        doc["meshes"][0]["vessel"].update(invalid)
        command("validate", save(doc), fail=True)
    for change in (
        "index",
        "visibility",
        "hidden",
        "transform",
        "thickness",
        "reuse",
        "missing",
        "fog",
        "mixed",
        "glass",
        "liquid",
        "animation",
        "field",
        "additional",
    ):
        doc = deepcopy(original)
        obj = doc["instances"][0]
        if change == "index":
            obj["material"] = 4
        if change == "visibility":
            obj["visibility"] = dict(shadow=False)
        if change == "hidden":
            obj["mask"] = 0
        if change == "transform":
            obj["transform"][0][1] = 0.1
        if change == "thickness":
            obj["transform"][3][0] = 1e6
        if change == "reuse":
            doc["instances"][1]["mesh"] = 0
        if change == "missing":
            doc["instances"].pop(0)
        if change == "fog":
            doc["medium"] = dict(extinction=0.1, albedo=0.5, g=0)
        if change == "mixed":
            doc["instances"][1]["material"] = 0
        if change == "glass":
            doc["materials"][0]["alpha"] = 0.2
        if change == "liquid":
            doc["materials"][1]["alpha"] = 0.2
        if change == "animation":
            doc["animation"] = dict(start=1, end=2, tracks=[])
        if change == "field":
            doc["meshes"][0]["primitive"] = "sphere"
        if change == "additional":
            doc["meshes"].append(doc["meshes"][0])
        command("validate", save(doc), fail=True)
    command("export-scene", save(original), "--format", "glb", "--output", work / "bad-vessel", fail=True)
    assert not (work / "bad-vessel").exists()

    # A world-space X axis now runs from the bottom to the opening.
    # Moving along it should cross the base and fill but no hidden lid.
    d = deepcopy(original)
    d["instances"] = d["instances"][:1]
    obj = d["instances"][0]
    eye = d["camera"]
    eye.update(forward=[-1, 0, 0], right=[0, 0.01, 0], up=[0, 0, 0.01])
    tank = d["meshes"][0]["vessel"]
    checks = 0
    for fill in (0.1, 0.4, 0.62, 0.95):
        tank["fill"] = fill
        level = mine["base"] + (mine["size"][1] - mine["base"]) * fill
        for sign in (-1, 1):
            obj["transform"] = [[0, 0, sign], [1.2, 0, 0], [0, 0.85, 0], [8, 0.3, 2]]
            for x, z, expected in (
                (1.89, 0, 0),
                (1.73, 0, 0),
                (0.04, 0, 1),
                (0.4, 1.17, 1),
                (level + 0.0001, 0, 0),
                (level - 0.0001, 0, 2),
            ):
                eye["eye"] = [8 + 1.2 * x, 0.3, 2 + z]
                info = inspect(d)
                assert info["model"] == "vessel" and info["camera_material"] == expected
                assert info["camera_instance"] == int(bool(expected))
                assert math.isclose(level, info["level"], abs_tol=2e-7)
                checks += 1
            if fill == 0.62:
                eye["eye"] = [11, 0.3, 2]
                for backend in ("cpu", "metal"):
                    dest = work / f"vessel-normals-{backend}-{sign}"
                    command(
                        "render",
                        save(d),
                        "--width",
                        "5",
                        "--height",
                        "5",
                        "--spp",
                        "4",
                        "--aovs",
                        "geometry",
                        "--format",
                        "raw",
                        "--backend",
                        backend,
                        "--output",
                        dest,
                    )
                    hit = unpack_from("=4f4I", (dest / "frame.geom").read_bytes(), 12 * 32)
                    assert abs(hit[0] - (3 - 1.2 * level)) < 1e-5 and hit[1:6] == (1, 0, 0, 1, 2), hit
                    assert hit[6] in (27, 28)
    print(checks, "translated, mirrored vessel origins, free-surface ID and world normals PASS")

    path.write_text(json.dumps(original))
    args = [sys.executable, ROOT / "tools/mote_mcp.py", "--scene", path]
    with subprocess.Popen(args, cwd=work, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as p:
        try:
            c = Client(p)
            c.send(
                "initialize",
                dict(
                    protocolVersion="2025-11-25", capabilities={}, clientInfo=dict(name="tank", version="1")
                ),
            )
            c.send("notifications/initialized", notify=True)
            spec = c.call("describe", section="snapshot")["snapshot"]
            shape = spec["properties"]["meshes"]["items"]["properties"]["vessel"]
            assert set(shape["required"]) == set(shape["properties"]) == set(mine)
            assert c.call("validate", scene="sound")["interior_stats"] == inspect(original)
            path.unlink()
            prefix = "/meshes/0/vessel/"

            def edit(k, value):
                return dict(op="replace", path=prefix + k, value=value)

            for name, value in (
                ("size", [1, -1, 1]),
                ("wall", 3),
                ("base", 0),
                ("fill", 1.1),
                ("liquid", 5),
            ):
                c.call("edit", scene="sound", changes=[edit(name, value)], error=True)
            edits = dict(size=[2.5, 1.7, 1.4], wall=0.08, base=0.149, fill=0.31, liquid=6)
            fluid = dict(original["materials"][1], ior=1.39, absorption=[0.1, 1.3, 2.0])
            changes = [dict(op="add", path="/materials/-", value=fluid)] + [
                edit(k, v) for k, v in edits.items()
            ]
            rev = c.call("edit", scene="sound", changes=changes)["revision"]
            assert rev == 1
            for k, v in edits.items():
                assert (
                    c.call("inspect", scene="sound", revision=rev, path=prefix + k, view="resolved")[
                        "value"
                    ]
                    == v
                )
            frames = []
            for revision in (0, 1):
                scratch.write_bytes(c.snapshot("sound", revision))
                stats = c.call("validate", scene="sound", revision=revision)["interior_stats"]
                assert stats == inspect(json.loads(scratch.read_bytes()))
                assert stats["boundaries"][2]["outside_material"] == (7 if revision else 2)
                assert stats["boundaries"][2]["outside_ior"] == stats["boundaries"][1]["inside_ior"]
                opts = dict(
                    width=88,
                    height=55,
                    backend="cpu",
                    spp=32,
                    seed=42,
                    hit_order="stable",
                    aovs="geometry",
                    format="raw",
                )
                pair = []
                for backend in ("cpu", "metal"):
                    opts["backend"] = backend
                    output = work / f"tank-{backend}-{revision}"
                    flags = [s for k, v in opts.items() for s in ("--" + k.replace("_", "-"), str(v))]
                    command("render", scratch, "--output", output, *flags)
                    job = c.call("render", scene="sound", revision=revision, **opts)["job"]
                    report = c.wait(job)
                    assert report["state"] == "complete" and report["interior_stats"] == stats
                    raw, geom = [(output / ("frame." + ext)).read_bytes() for ext in ("rgba", "geom")]
                    assert c.read(job, "rgba") == raw and c.read(job, "geom") == geom
                    pair.append(array("f", raw))
                a, b = pair
                rgb = range(0, len(a), 4)
                diff = sum((a[i + j] - b[i + j]) ** 2 for i in rgb for j in range(3))
                norm = sum(a[i + j] ** 2 for i in rgb for j in range(3))
                print("Sounding revision", revision, "linear RGB L2", math.sqrt(diff / norm), flush=True)
                assert norm > 0 and math.sqrt(diff / norm) < 1e-4
                frames.append((raw, geom))
            assert all(x != y for x, y in zip(*frames))
        finally:
            p.stdin.close()
            assert p.wait(timeout=10) == 0
    print("Vessel schema, invalid edits, medium pair and exact CLI / MCP replay PASS")
