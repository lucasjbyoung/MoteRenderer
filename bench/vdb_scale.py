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
parser.add_argument("--before-reader",type=Path,help="Compare peak RSS and decoded responses with a matching earlier reader")
parser.add_argument("--before",type=Path,help="Check the scene and first film against a previous CLI and its sibling reader")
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


def check_motion(folder,cmd):
    # Keep the longer motion comparison outside the first-frame timing.
    earlier=None
    for label,program in (("old",args.before),("new",args.cli)):
        request=[program,*cmd[1:],"--frame-step","4","--report"]
        wire=subprocess.check_output(request,timeout=60)
        if earlier is not None and wire!=earlier:
            # Pre-52 Cinder reports lack the typed menus and layout readback.
            # Predict the complete new report, keeping every prior field.
            old=json.loads(earlier)
            report=old["report"]
            assert "weighting" not in report["settings"],"Changed current-format report"
            report["settings"]["weighting"]="density"
            if "velocity_layout" not in report["settings"]:
                report["settings"].update(velocity_layout="auto",flame_kelvin=3000)
                report.update(scalar_grids=["density","temperature"],vector_grids=["vel"])
                for sample in [report,*report["frames"]]:
                    sample.update(velocity_tag="centered",velocity_layout="centered")
            assert json.loads(wire)==old,"Changed report or scene at four-frame spacing"
        earlier=wire
        path=folder/(label+".mote")
        path.write_bytes(subprocess.check_output(request[:-1],timeout=60))
        if label=="new":
            assert path.read_bytes()==(folder/"old.mote").read_bytes(),"Changed four-frame snapshot"
        for backend in ("metal","cpu"):
            films=[]
            for t in (1,8.5,49):
                output=folder/(label+backend+str(t))
                subprocess.run([program,"render",path,"--backend",backend,"--time",str(t),
                    "--width","128","--height","80","--spp","32","--seed","42","--output",output,
                    "--format","raw"],capture_output=True,check=True,timeout=60)
                film=(output/"frame.rgba").read_bytes()
                assert len(film)==128*80*16 and film not in films
                if label=="new":
                    assert film==(folder/("old"+backend+str(t))/"frame.rgba").read_bytes()
                films.append(film)
    print("13 samples, four-frame spacing, verified report, exact snapshot and CPU and Metal films at 1, 8.5 and 49")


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
        response=folder/"grid.json"
        reader_args=[files[0],"density","1","y","fit",json.dumps(dict(settings,sparse_transfer=True)),*later]
        measure("reader",response,reader,*reader_args)
        if args.before_reader:
            earlier=folder/"previous.json"
            measure("earlier reader",earlier,args.before_reader,*reader_args)
            assert json.loads(earlier.read_bytes())==json.loads(response.read_bytes()),"Changed grid transfer"
        path=folder/"scene.mote"
        measure("import",path,*cmd)
        output=folder/f"draw-{count}"
        measure("draw",folder/"render.log",args.cli,"render",path,"--time","1","--output",output,
                "--format","raw","--backend","metal","--width","192","--height","120","--spp","64","--seed","42")
        doc=json.loads(path.read_bytes())
        assert len(doc["animation"]["density"]["keys"])==count
        grid=json.loads(response.read_bytes())
        values=doc["medium"]["density"]["values"]
        if "occupied" in grid:
            assert grid["occupied"]==[i for i,d in enumerate(values) if d>0]
            assert [values[i] for i in grid["occupied"]]==grid["values"]
        else:
            assert values==grid["values"]
        print("transfer",response.stat().st_size,"scene",path.stat().st_size,"bytes")
        if args.before:
            ref=folder/"old.mote"
            measure("earlier import",ref,args.before,*cmd[1:])
            assert ref.read_bytes()==path.read_bytes(),"Changed snapshot"
            old=folder/f"old-{count}"
            measure("earlier draw",folder/"old.log",args.before,"render",ref,"--time","1","--output",old,
                    "--format","raw","--backend","metal","--width","192","--height","120","--spp","64","--seed","42")
            assert (old/"frame.rgba").read_bytes()==(output/"frame.rgba").read_bytes(),"Changed raw film"
            print("exact earlier snapshot and first film")
        if count==5:
            film=(output/"frame.rgba").read_bytes()
        elif count==13:
            assert film==(output/"frame.rgba").read_bytes(),"Changed first image with identical support"
            if args.before:
                check_motion(folder,cmd)
    print("5 and 13 sample first films identical")
