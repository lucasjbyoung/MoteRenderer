"""Measure one half-frame exposure against a dense time reference on Meridian."""
from array import array
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def run(source):
    folder = Path(tempfile.mkdtemp(dir=ROOT/"build",prefix="shutter-"))
    print("Shutter study",folder,flush=True)
    def render(key,slices):
        out = folder/key
        args = [ROOT/"build/mote-render","render",source,"--time","41","--backend","metal","--width","320",
                "--height","192","--spp","128","--aovs","geometry","--format","all","--output",out]
        if slices:
            args.extend(["--shutter",json.dumps(dict(open=-.25,close=.25,slices=slices,pattern="midpoint"))])
        with (folder/f"{key}.log").open("x") as log:
            subprocess.run(args,cwd=ROOT,stdout=log,check=True,timeout=300)
        report=json.loads((out/"result.json").read_bytes())
        gpu=report["performance"]["metal"]
        print(f'{key} {report["render_ms"]:.2f} ms, integration {report["performance"]["integration_ms"]:.2f} ms, '
              f'beauty GPU {gpu["beauty_ms"]:.2f} ms, AS {gpu["acceleration_wall_ms"]:.2f} ms, '
              f'{gpu["beauty_commands"]} beauty commands',flush=True)
        return (out/"frame.rgba").read_bytes(),(out/"frame.geom").read_bytes()
    sharp,geometry=render("sharp",0)
    blurred,matte=render("eight",8)
    assert sharp!=blurred and matte==geometry
    assert render("repeat",8)==(blurred,matte)
    dense,matte=render("dense",64)
    assert matte==geometry
    def rgb(data):
        return [v for i,v in enumerate(array("f",data)) if i%4!=3]
    a,b,c=map(rgb,(sharp,blurred,dense))
    def error(x,y):
        return math.sqrt(sum((p-q)**2 for p,q in zip(x,y))/sum(p*p for p in y))
    print(f"RGB relative L2 sharp vs dense {error(a,c):.7f}, eight vs dense {error(b,c):.7f}. "
          "Same total spp, includes spatial noise. Exact eight-slice repeat and identical centre geometry PASS")


if __name__=="__main__":
    run(Path(sys.argv[1]).resolve(strict=True))
