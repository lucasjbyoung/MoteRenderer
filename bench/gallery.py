"""Render the bundled gallery three times, then probe fog, refraction and motion in linear RGB."""
from array import array
import json
import math
from pathlib import Path
from statistics import median
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "build/mote-render"


def count(mesh):
    indices = mesh.get("indices", [])
    return (indices["count"] if isinstance(indices, dict) else len(indices)) // 3


def render(scene, dest, *args):
    cmd = [CLI, "render", scene, "--width", "320", "--height", "180", "--spp", "32",
           "--backend", "metal", "--seed", "42", "--hit-order", "stable", "--aovs", "geometry",
           "--output", dest, "--format", "raw", *args]
    subprocess.run(cmd, stdout=subprocess.DEVNULL, check=True)
    timing = json.loads((dest / "result.json").read_bytes())["render_ms"]
    return (dest / "frame.rgba").read_bytes(), (dest / "frame.geom").read_bytes(), timing


def measure(name, folder):
    source = folder / (name + ".mote")
    create = [sys.executable, ROOT / "fixtures/wild.py", name]
    snapshot = subprocess.check_output(create)
    assert snapshot == subprocess.check_output(create)
    doc = json.loads(snapshot)
    source.write_bytes(snapshot)
    assert len(snapshot) <= 8 * 1024**2
    meshes = list(map(count, doc["meshes"]))
    faces = sum(meshes[obj["mesh"]] for obj in doc["instances"])
    print(name, "bytes", len(snapshot), "stored triangles", sum(meshes), "placed triangles", faces)
    colour, geom, elapsed = render(source, folder / "reference")
    assert len(colour) == 320 * 180 * 16 and len(geom) == 320 * 180 * 32
    times = [elapsed]
    for i in range(2):
        repeat, geometry, elapsed = render(source, folder / f"repeat-{i}")
        assert colour == repeat and geom == geometry
        times.append(elapsed)
    print("Stable median ms", round(median(times), 2), "colour and geometry replay PASS")
    animated = name == "Drift"
    if name == "Sunbreak":
        doc["medium"]["extinction"] = 0
    elif name == "Alpenglow":
        doc["materials"][0]["ior"] = 1.01
    else:
        assert len(doc["animation"]["points"]["ids"]) == 40000
    edited = folder / "variant.mote"
    edited.write_text(json.dumps(doc))
    a = array("f", colour)
    energy = math.fsum(x*x for i,x in enumerate(a) if i % 4 != 3)
    assert 0 < energy < math.inf
    for frame in ([1, 48] if animated else [None]):
        args = ["--time", str(frame)] if animated else []
        result, geometry, _ = render(edited, folder / f"edit-{frame}", *args)
        assert (geometry != geom) == animated and len(result) == len(colour)
        b = array("f", result)
        error = math.fsum((x-y)**2 for i,(x,y) in enumerate(zip(a,b)) if i % 4 != 3)
        assert 0 < error < math.inf
        print("Frame" if animated else "Look", frame if animated else "edit",
              "linear RGB relative L2", math.sqrt(error / energy))


if __name__ == "__main__":
    for scene in ("Sunbreak", "Alpenglow", "Drift"):
        with tempfile.TemporaryDirectory(dir=ROOT / "build") as work:
            measure(scene, Path(work))
