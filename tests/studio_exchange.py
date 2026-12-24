"""Optional cross-reader check using a separately installed Assimp CLI."""
import json
import math
from pathlib import Path
import re
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parents[1]
program = root / "build/mote-render"


def run(work):
    def read(*args):
        return subprocess.check_output(args, cwd=work, text=True, timeout=30)

    def model(source, *options):
        return json.loads(read(program, "import-3ds", source, "--report", *options))

    def bounds(source, expected, material_count, face_count):
        info = read("assimp", "info", source)
        assert re.search(rf"Materials:\s+{material_count}\b", info)
        assert re.search(rf"Faces:\s+{face_count}\b", info)
        for label, point in zip(("Minimum", "Maximum"), expected):
            match = re.search(label+r" point\s+\(([^)]+)\)", info)
            actual = [float(v) for v in match.group(1).split()]
            # The CLI prints six decimals after single-precision scene transforms.
            assert math.dist(actual, point) < 1e-5, (actual, point)

    print(read("assimp", "version").strip())
    # Three different edge lengths distinguish axis order and sign.
    (work/"tetra.obj").write_text("""mtllib tetra.mtl
o Prismatic
v 0 0 0
v 1 0 0
v 0 2 0
v 0 0 3
usemtl Flax
f 1 3 2
f 1 2 4
usemtl Brick
f 2 3 4
f 1 4 3
""")
    (work/"tetra.mtl").write_text("newmtl Flax\nKd 0.8 0.5 0.4\nnewmtl Brick\nKd 0.5 0.3 0.2\n")
    read("assimp", "export", "tetra.obj", "model.3ds", "-f3ds")
    scene = model("model.3ds")
    report = scene["report"]
    assert report["triangles"] == 4 and report["bounds"] == [[0,0,-2],[1,3,0]]
    assert len({i["material"] for i in scene["snapshot"]["instances"]}) == 2
    bounds("model.3ds", report["bounds"], 2, 4)
    print("Assimp export, Mote default bounds, face count and two assigned materials PASS")
    frames=[]
    for filename,fmt in (("tetra.obj",None),("tetra.gltf","gltf2"),("tetra.glb","glb2")):
        if fmt:
            read("assimp","export","tetra.obj",filename,"-f"+fmt)
        options=["import-gltf",filename,"--shading","diffuse"] if fmt else ["import-obj",filename]
        converted=json.loads(read(program,*options,"--report"))
        info=converted["report"]
        assert info["triangles"]==4 and info["bounds"]==[[0,0,0],[1,2,3]]
        assert len({i["material"] for i in converted["snapshot"]["instances"]})==2
        bounds(filename,info["bounds"],2,4)
        (work/"converted.mote").write_text(json.dumps(converted["snapshot"]))
        read(program,"render","converted.mote","--width","128","--height","80",
             "--format","raw","--spp","32","--output",filename+"-frame")
        frames.append((work/(filename+"-frame")/"frame.rgba").read_bytes())
    assert len(frames[0])==128*80*16 and frames[1]==frames[2]
    print("OBJ and Assimp glTF and GLB bounds, assignments and glTF pair raw replay PASS")
    read(sys.executable, root/"fixtures/knot.py", work)
    knot = model("Knot.3ds", "--scale-mode", "divide")
    assert knot["report"]["triangles"] == 13248 and len(knot["snapshot"]["materials"]) == 3
    bounds("Knot.3ds", knot["report"]["bounds"], 3, 13248)
    print("Knot, 0.1 master scale, reciprocal convention agrees with Assimp bounds PASS")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(dir=root/"build") as folder:
        run(Path(folder))
