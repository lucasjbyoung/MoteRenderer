"""Measure raw linear error vs time for the three-light Mote fixture."""
from array import array
import argparse
import json
from pathlib import Path
from statistics import mean, median
import subprocess
import sys
import tempfile
import time

root = Path(__file__).resolve().parents[1]
w, h = 320, 200


def render(spp, seed, sampler="stratified"):
    out = folder / f"run-{spp}-{seed}-{sampler}"
    start = time.monotonic()
    result = subprocess.run([root / "build/mote-render", "render", source, "--format", "raw",
                             "--width", str(w), "--height", str(h), "--spp", str(spp), "--seed", str(seed),
                             "--sampler", sampler, "--output", out], capture_output=True, text=True, check=True, timeout=120)
    elapsed = (time.monotonic()-start)*1000
    assert "Metal RT device=" in result.stdout and "Mote Metal samples=[" in result.stdout
    assert json.loads((out / "result.json").read_text())["sampler"] == sampler
    gpu = sum(float(line.split("command=")[1].split()[0]) for line in result.stdout.splitlines()
              if line.startswith("Mote Metal samples="))
    pixels = array("f", (out / "frame.rgba").read_bytes())
    assert len(pixels) == 4*w*h and all(v == 1 for v in pixels[3::4])
    return [x for i, x in enumerate(pixels) if i%4 != 3], elapsed, gpu


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--compare-samplers", action="store_true", help="Pair both modes with a common reference")
parser.add_argument("--glaze", action="store_true", help="Use the OpenPBR study and verify a larger frame repeats")
opts=parser.parse_args()
modes = ["stratified", "independent"] if opts.compare_samplers else ["stratified"]
with tempfile.TemporaryDirectory(dir=root / "build") as name:
    folder = Path(name)
    fixture="glaze" if opts.glaze else "atelier"
    source = folder / (fixture+".mote")
    with source.open("w") as stream:
        subprocess.run([sys.executable, root / f"fixtures/{fixture}.py"], check=True, stdout=stream)
    doc = json.loads(source.read_text())
    counts = [len(m["indices"])//3 for m in doc["meshes"]]
    print("Triangles", sum(counts), "instanced", sum(counts[i["mesh"]] for i in doc["instances"]))
    reference, wall, gpu = render(8192, 2026)
    norm = sum(x*x for x in reference)
    print(f"Reference {w}x{h} 8192 spp mean={mean(reference):.8f} wall={wall:.3f} ms gpu={gpu:.3f} ms")
    last = dict.fromkeys(modes, float("inf"))
    for n, samples in enumerate((32, 128, 512)):
        rows = {mode: [] for mode in modes}
        for i, seed in enumerate((42, 7919, 15838)):
            for mode in (modes if (i+n)%2 == 0 else reversed(modes)):
                film, wall, gpu = render(samples, seed, mode)
                rows[mode].append((wall, gpu, sum((p-r)**2 for p,r in zip(film, reference))/norm))
        for mode, runs in rows.items():
            cost, commands, errors = zip(*runs)
            rms = mean(errors)**.5
            print(f"{mode} {samples} spp median wall={median(cost):.3f} ms gpu={median(commands):.3f} ms "
                  f"gpu range={min(commands):.3f}..{max(commands):.3f} ms RMS relative L2={rms:.7f}")
            assert rms < last[mode]
            last[mode] = rms

    if opts.glaze:
        original=None
        for i in range(4):
            dest=folder/f"large-{i}"
            run=subprocess.run([root/"build/mote-render","render",source,"--format","raw",
                "--width","720","--height","450","--spp","64","--seed","42",
                "--aovs","sampling" if i==3 else "none","--output",dest],capture_output=True,text=True,check=True)
            assert "Metal OpenPBR" in run.stdout and "Mote Metal samples=[" in run.stdout
            raw=(dest/"frame.rgba").read_bytes()
            assert len(raw)==720*450*16 and (original is None or raw==original)
            original=raw
            print("720x450 replay",i,run.stdout.splitlines()[-1].split(" output=")[0])
