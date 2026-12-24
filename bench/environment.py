"""Analytic light transport comparison for a horizontal diffuse receiver."""
from array import array
import json
from math import pi, cos
from pathlib import Path
from statistics import mean, median
import subprocess
import tempfile
import time

root = Path(__file__).resolve().parents[1]
width, height = 64, 32
albedo = [.75,.5,.25]
pixels = [[120,80,50] if 16<=x<19 and 7<=y<9 else [.11,.18,.28]
          for y in range(height) for x in range(width)]
# Integrate cos(theta) d(omega) over each cell above the horizon.
target = [sum(rgb[c]*albedo[c]*(cos(pi*(i//width)/height)**2-cos(pi*(i//width+1)/height)**2)/width
              for i,rgb in enumerate(pixels[:width*height//2])) for c in range(3)]
doc = dict(version=1, width=128, height=96,
           camera=dict(eye=[0,1,0],forward=[0,-1,0],right=[.5,0,0],up=[0,0,-.375]),
           environment=dict(width=width,height=height,pixels=pixels,rotation=37),
           meshes=[dict(vertices=[[-2,0,2],[2,0,2],[2,0,-2],[-2,0,-2]],indices=[0,1,2,0,2,3])],
           instances=[dict(mesh=0,material=0)], materials=[dict(kind="diffuse",color=albedo)])


def sample(folder,mode,spp,seed,backend="metal"):
    output = folder / f"{mode}-{seed}-{spp}-{backend}"
    doc["environment"]["sampling"] = mode
    source = folder / "environment.mote"
    source.write_text(json.dumps(doc))
    start = time.monotonic()
    info = subprocess.run([root/"build/mote-render","render",source,"--spp",str(spp),"--seed",str(seed),
                           "--depth","1","--format","raw","--backend",backend,"--output",output],
                           capture_output=True,check=True,text=True,timeout=60)
    wall = 1000*(time.monotonic()-start)
    gpu = sum(float(line.split("command=")[1].split()[0]) for line in info.stdout.splitlines()
              if line.startswith("Mote Metal samples="))
    assert (gpu > 0) == (backend=="metal")
    film = array("f",(output/"frame.rgba").read_bytes())
    assert len(film)==4*doc["width"]*doc["height"]
    return [v for i,v in enumerate(film) if i%4!=3],wall,gpu


if __name__=="__main__":
    print("Exact RGB",target)
    with tempfile.TemporaryDirectory(dir=root/"build") as d:
        folder=Path(d)
        cpu=sample(folder,"luminance",32,42,"cpu")[0]
        metal=sample(folder,"luminance",32,42)[0]
        error=(sum((a-b)**2 for a,b in zip(cpu,metal))/sum(a*a for a in cpu))**.5
        print("CPU/Metal L2",error)
        assert error<.01
        modes=["bsdf","uniform","luminance"]
        for spp in (8,64):
            observations={mode:[] for mode in modes}
            for j,seed in enumerate((42,7919,15838)):
                for mode in modes[j:]+modes[:j]:
                    values,wall,gpu=sample(folder,mode,spp,seed)
                    mse=mean((v-target[i%3])**2 for i,v in enumerate(values))/mean(t*t for t in target)
                    observations[mode].append((mse,mean(values)/mean(target)-1,wall,gpu))
            for mode,results in observations.items():
                errors,bias,wall,gpu=zip(*results)
                print(f"{mode:>9} {spp:2} spp RMS L2 {mean(errors)**.5:.7f} "
                      f"mean departure {mean(bias):+.7f} wall {median(wall):.3f} gpu {median(gpu):.3f} ms")
