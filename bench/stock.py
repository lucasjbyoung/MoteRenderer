"""Check expanded MaterialX graphs and measure Metal command time on raw charts."""
import argparse
import json
import math
from pathlib import Path
from statistics import median
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tests"))
from footprints import chart
from stock import AXES, axes_error, pixels

SCALE=16
CLI=ROOT/"build/mote-render"
SDK=ROOT/"build/pbr/env/bin/python"


def render(folder,src,backend,repeat):
    dest=folder/f"{src.stem}-{backend}-{repeat}"
    log=subprocess.check_output([CLI,"render",src,"--spp","1","--seed","42","--format","raw",
                                 "--backend",backend,"--output",dest],text=True)
    stats=json.loads((dest/"result.json").read_text())
    if backend=="metal":
        assert "Mote Metal samples=" in log and "Metal OpenPBR" in log
        gpu=stats["performance"]["metal"]["beauty_ms"]
        assert gpu>0
    else:
        gpu=None
    return (dest/"frame.rgba").read_bytes(),gpu


def run(folder):
    source=folder/"source.mote"
    source.write_text(json.dumps(chart("curve",SCALE)))
    axes=folder/"axes.mtlx"
    axes.write_text(AXES.replace('value="8, 10"',f'value="{8*SCALE}, {10*SCALE}"'))
    controls={backend:render(folder,source,backend,0)[0] for backend in ("cpu","metal")}
    for graph in (axes,ROOT/"fixtures/swatches.mtlx"):
        args=["--bind","bands=0"] if graph==axes else []
        src=folder/graph.with_suffix(".mote").name
        src.write_bytes(subprocess.check_output([SDK,ROOT/"tools/materialx_io.py","apply",graph,
                                                 "--scene",source,*args]))
        nodes=len(json.loads(src.read_bytes())["materials"][0]["nodes"])
        if graph!=axes:
            assert nodes<=18, "Redundant range nodes in the swatch graph"
        cpu,_=render(folder,src,"cpu",0)
        gpu,_=render(folder,src,"metal",0)
        times=[]
        for i in range(1,6):
            image,ms=render(folder,src,"metal",i)
            assert image==gpu
            times.append(ms)
        print(f"{graph.stem} {nodes} nodes {19*SCALE}x{13*SCALE} seed 42 1 spp Metal median {median(times):.3f} ms")
        palettes=[]
        for backend,raw in (("cpu",cpu),("metal",gpu)):
            assert len(raw)==19*13*SCALE*SCALE*16
            if graph==axes:
                errors=axes_error(raw,controls[backend],SCALE)
                rms=math.sqrt(sum(x*x for x in errors)/len(errors))
                print(f"{backend} RGB RMS {rms:.9g} max {max(errors):.9g}")
                assert rms<1.e-5 and max(errors)<1.e-4
            else:
                swatches={}
                for p,(u,v,_,_) in zip(pixels(raw),pixels(controls[backend]),strict=True):
                    key=(int(u*8),int(v*4))
                    assert swatches.setdefault(key,p)==p
                assert len(swatches)==len(set(swatches.values()))==32
                palettes.append(swatches)
                print(f"{backend} {len(swatches)} distinct constant swatches PASS")
        if palettes:
            a,b=palettes
            assert a.keys()==b.keys()
            peak=max(abs(a[key][i]-b[key][i]) for key in a for i in range(3))
            print(f"CPU/Metal swatch RGB max {peak:.9g}")
            assert peak<1.e-6


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--print-scene",action="store_true",help="Write the UV plane and raw bands to stdout")
    if parser.parse_args().print_scene:
        print(json.dumps(chart("curve",SCALE)))
    else:
        with tempfile.TemporaryDirectory(dir=ROOT/"build") as folder:
            run(Path(folder))
