"""Measure image filtering using a tightly tiled coloured checker and one shared reference."""
from array import array
import json
from pathlib import Path
import runpy
from statistics import mean, median
import subprocess
import tempfile
import time

root = Path(__file__).resolve().parents[1]
makers = runpy.run_path(str(root/"fixtures/weave.py"))
doc = makers["scene"](8)
doc.update(width=192,height=96,materials=[dict(kind="diffuse",color=[.8]*3,maps=dict(color=0))])
mesh = doc["meshes"][0]
del mesh["normals"]
mesh["uv_sets"][0]["values"] = [[0,0],[13,0],[13,7],[0,7]]
size = 64
pattern = [[.96,.58,.08] if (x+y)%2 else [.04,.12,.76] for y in range(size) for x in range(size)]
doc["textures"] = [makers["texture"](size,size,pattern)]


def render(mode, spp, seed):
    output = folder / f"{mode}-{seed}-{spp}"
    doc["textures"][0]["filter"] = mode
    source.write_text(json.dumps(doc))
    start = time.monotonic()
    info = subprocess.run([root/"build/mote-render","render",source,"--spp",str(spp),"--seed",str(seed),
                           "--format","raw","--output",output],capture_output=True,check=True,text=True,timeout=90)
    wall = 1000*(time.monotonic()-start)
    gpu = sum(float(line.split("command=")[1].split()[0]) for line in info.stdout.splitlines()
              if line.startswith("Mote Metal samples="))
    assert gpu > 0 and "Metal mapped corners=6 images=1" in info.stdout
    film = array("f",(output/"frame.rgba").read_bytes())
    assert len(film)==4*192*96
    return [v for i,v in enumerate(film) if i%4!=3],wall,gpu


with tempfile.TemporaryDirectory(dir=root/"build") as d:
    folder = Path(d)
    source = folder / "checker.mote"
    reference,wall,gpu = render("nearest",2048,2026)
    norm = sum(x*x for x in reference)
    print(f"Nearest 2048 spp reference mean {mean(reference):.7f} wall {wall:.3f} ms gpu {gpu:.3f} ms")
    modes = ["nearest","linear","trilinear"]
    for spp in (8,64):
        observations = {mode:[] for mode in modes}
        for i,seed in enumerate((42,7919,15838)):
            for mode in modes[i:]+modes[:i]:
                image,wall,gpu = render(mode,spp,seed)
                observations[mode].append((sum((a-b)**2 for a,b in zip(image,reference))/norm,wall,gpu))
        for mode,results in observations.items():
            errors,wall,gpu = zip(*results)
            print(f"{mode:>9} {spp:2} spp RMS L2 {mean(errors)**.5:.7f} wall {median(wall):.3f} "
                  f"gpu {median(gpu):.3f} range {min(gpu):.3f}..{max(gpu):.3f} ms")
