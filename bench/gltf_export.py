"""Time complete static publications and read them with a separate Assimp CLI."""
import argparse
import json
from pathlib import Path
import re
from statistics import median
import subprocess
import tempfile
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]


def grid(n=128):
    scene = json.loads((ROOT/"fixtures/studio.mote").read_bytes())
    vertices = [[x/n, 0, y/n] for y in range(n+1) for x in range(n+1)]
    indices = []
    for y in range(n):
        for x in range(n):
            i = y*(n+1)+x
            indices.extend([i,i+n+1,i+1,i+1,i+n+1,i+n+2])
    scene["meshes"] = [dict(vertices=vertices,indices=indices)]
    scene["instances"] = [dict(mesh=0,material=0,transform=[
        [-1 if i%2 else 1,0,0],[0,1,0],[0,0,1],[i*2,0,0]]) for i in range(8)]
    return scene


def exercise(cli,src,work,repeats,formats):
    for fmt in formats:
        flags = [cli,"export-scene",src,"--format",fmt]
        plan = json.loads(subprocess.check_output(flags))
        assert not plan["blocked"] and plan["dry_run"] and plan["losses"], plan
        times = []
        for i in range(repeats):
            target = work/f"{src.stem}-{fmt}-{i}"
            start = perf_counter()
            report = json.loads(subprocess.check_output([*flags,"--allow-lossy","--output",target]))
            times.append(1000*(perf_counter()-start))
            data = {k:(target/k).read_bytes() for k in report["files"]}
            if i:
                assert data == first
            else:
                first = data
        info = subprocess.check_output(["assimp","info",target/report["files"][0],"-r"],text=True)
        for label,expected in [("Meshes",report["meshes"]),("Faces",report["triangles"]),
                                ("Cameras",1 if fmt in ("glb","gltf") else 0),("Lights",0),("Textures (embed.)",report["maps"] if fmt=="glb" else 0)]:
            match = re.search(r"^"+re.escape(label)+r":\s+(\d+)",info,re.M)
            assert match and int(match[1]) == expected, (label,info)
        print(f"{src.stem} {fmt} {report['instances']} placements, {report['triangles']} triangles, "
              f"{sum(map(len,first.values()))} bytes, median {median(times):.2f} ms, "
              f"range {min(times):.2f}–{max(times):.2f} ms, Assimp PASS")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli",type=Path,default=ROOT/"build/mote-render")
    parser.add_argument("--repeats",type=int,default=5)
    parser.add_argument("--mapped",type=Path,help="Additional original .mote fixture")
    parser.add_argument("--format",choices=("glb","gltf","obj"),help="Limit the run to one format")
    args = parser.parse_args()
    assert 1 <= args.repeats <= 20
    with tempfile.TemporaryDirectory(dir=ROOT/"build") as folder:
        work = Path(folder)
        model = work/"Grid.mote"
        model.write_text(json.dumps(grid()))
        for source in (ROOT/"fixtures/studio.mote",model,args.mapped):
            if source:
                exercise(args.cli,source,work,args.repeats,[args.format] if args.format else ("glb","gltf","obj"))
