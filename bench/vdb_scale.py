"""Measure reader, import and first render costs on increasing Cinder sequences."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import tempfile
import time

root=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser()
parser.add_argument("--cli",type=Path,default=root/"build/mote-render")
parser.add_argument("--reader",type=Path)
args=parser.parse_args()
reader=args.reader or args.cli.with_name("mote-vdb")
files=[root/f"build/guide-cache/Cinder-{i:02}.vdb" for i in range(1,6)]
assert all(p.is_file() for p in files),"Generate the fixtures with build/vdb-fixtures build/guide-cache"
settings=dict(temperature_grid="temperature",temperature_mode="normalized",velocity_grid="vel",strength=2,
              kelvin_min=1200,kelvin_max=3200,velocity_units="world")
fields=[v for k,value in settings.items() for v in ("--"+k.replace("_","-"),str(value))]


def measure(label,path,*cmd):
    start=time.perf_counter()
    with path.open("wb") as out:
        p=subprocess.run(["/usr/bin/time","-l",*cmd],stdout=out,stderr=subprocess.PIPE,timeout=90)
    wall=(time.perf_counter()-start)*1000
    assert not p.returncode,p.stderr[-1024:]
    peak=int(re.search(rb"(\d+)\s+maximum resident set size",p.stderr)[1])
    print(f"{label} {wall:.2f} ms, {peak/2**20:.2f} MiB",end="   ")


with tempfile.TemporaryDirectory(dir=root/"build") as tmp:
    folder=Path(tmp)
    for count in (1,5,13,14):
        # Cycle through the same five files. Each imported sample is held independently.
        later=[files[i%5] for i in range(1,count)]
        cmd=[args.cli,"import-vdb",files[0],*fields,*[arg for p in later for arg in ("--next",p)]]
        if count==14:
            p=subprocess.run(cmd,capture_output=True,timeout=60)
            assert p.returncode==1 and b"524288" in p.stderr and not p.stdout,p.stderr
            print("14 samples refused at the aggregate limit, no scene emitted")
            continue
        print(count,"sample(s)",end="   ")
        measure("reader",folder/"grid.json",reader,files[0],"density","1","y","fit",json.dumps(settings),*later)
        path=folder/"scene.mote"
        measure("import",path,*cmd)
        output=folder/f"draw-{count}"
        measure("draw",folder/"render.log",args.cli,"render",path,"--time","1","--output",output,
                "--format","raw","--backend","metal","--width","192","--height","120","--spp","64","--seed","42")
        doc=json.loads(path.read_bytes())
        assert len(doc["animation"]["density"]["keys"])==count
        assert doc["medium"]["density"]["values"]==json.loads((folder/"grid.json").read_bytes())["values"]
        print(path.stat().st_size,"bytes")
        if count==5:
            film=(output/"frame.rgba").read_bytes()
        elif count==13:
            assert film==(output/"frame.rgba").read_bytes(),"Changed first image with identical support"
    print("5 and 13 sample first films identical")
