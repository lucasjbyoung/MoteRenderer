"""Measure repeated cold Metal renders of one frozen scene, before display conversion."""
import argparse
import hashlib
import json
from pathlib import Path
from statistics import median
import subprocess
import tempfile


def digest(file):
    with file.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").digest()


def run(scene, count):
    root = Path(__file__).resolve().parents[1]
    samples = {"fast": [], "stable": []}
    for i in range(count):
        # Alternate which variant goes first. Each run builds a new AS.
        for order in list(samples)[::(-1 if i % 2 else 1)]:
            with tempfile.TemporaryDirectory(dir=root/"build") as tmp:
                out = Path(tmp)/"film"
                subprocess.run([root/"build/mote-render","render",scene,"--backend","metal",
                                "--hit-order",order,"--spp","32","--seed","42","--depth","10",
                                "--format","raw","--aovs","geometry","--output",out],
                               check=True,stdout=subprocess.DEVNULL)
                info = json.loads((out/"result.json").read_bytes())
                assert info["hit_order"] == order
                samples[order].append((info["render_ms"],info["performance"]["metal"]["beauty_ms"],
                                       digest(out/"frame.rgba"),digest(out/"frame.geom")))
    print(f'{info["width"]} x {info["height"]}, 32 spp, seed 42, {count} processes per mode')
    for order,rows in samples.items():
        render,gpu,rgba,geometry = zip(*rows)
        print(f"{order} median render {median(render):.2f} ms, GPU beauty {median(gpu):.2f} ms, "
              f"{len(set(rgba))} unique RGBA, {len(set(geometry))} unique geometry")
        if order == "stable" and (len(set(rgba)) != 1 or len(set(geometry)) != 1):
            raise SystemExit("Stable replay differed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scene",type=Path,help="Saved .mote file")
    parser.add_argument("--runs",type=int,default=4)
    args = parser.parse_args()
    if args.scene.suffix.lower() != ".mote" or args.runs < 2:
        parser.error("Use a .mote snapshot and at least two runs")
    run(args.scene,args.runs)
