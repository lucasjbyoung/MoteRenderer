"""Time complete channel imports and compare repeated raw Cinder films."""
import argparse
from array import array
import json
import math
from pathlib import Path
import statistics
import subprocess
import tempfile
import time

root=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser()
parser.add_argument("--beacon",action="store_true",help="Time staggered velocities and independent flame")
parser.add_argument("--cli",type=Path,default=root/"build/mote-render")
parser.add_argument("--reader",type=Path,help="Also check extracted reader arrays against the snapshot")
args=parser.parse_args()
stem="Beacon" if args.beacon else "Cinder"
files=sorted((root/"build/guide-cache").glob(stem+"-0?.vdb"))
assert len(files)==5,"Generate the volumes with build/vdb-fixtures build/guide-cache"
heat=["--temperature-grid","temperature","--temperature-mode","normalized","--strength","2"]
wind=["--velocity-grid","vel"]
sequence=[part for f in files[1:] for part in ("--next",f)]+["--frame-step","4"]


def check_reader(doc,settings):
    data=json.loads(subprocess.check_output([args.reader,*[files[0],"density","1","y","fit",json.dumps(settings)],
                                             *(files[1:] if "animation" in doc and len(doc["animation"]["density"]["keys"])>1 else [])]))
    m=doc["medium"]
    assert data["values"]==m["density"]["values"] and data["temperatures"]==m["temperature"]["values"]
    if args.beacon and "flame_grid" in settings:
        assert data["radiance"]==m["temperature"]["radiance"]
    if "animation" in doc:
        track=doc["animation"]["density"]
        if args.beacon: assert data["velocity_layout"]=="staggered"
        assert data["vectors"]==track["velocity"]["vectors"]
        for extra,key in zip(data.get("additional",[]),track["keys"][1:],strict=True):
            if args.beacon: assert extra["radiance"]==key["radiance"]
            assert all(extra[k]==key[k] for k in ("values","temperatures","vectors"))


with tempfile.TemporaryDirectory(dir=root/"build") as folder:
    cases=[("heat",heat,None),("flow",heat+wind,4.5),("sequence",heat+wind+sequence,8.5)]
    if args.beacon:
        mask=["--flame-grid","flame"]
        cases=[("faces",heat+wind,4.5),("flame",mask,None),("masked",heat+mask+wind,4.5),
               ("sequence",heat+mask+wind+sequence,8.5)]
    results={}
    for label,opts,t in cases:
        timings=[]
        for i in range(3):
            start=time.perf_counter()
            data=subprocess.check_output([args.cli,"import-vdb",files[0],*opts,"--report"])
            timings.append((time.perf_counter()-start)*1000)
            if i==0:
                expected=data
            assert data==expected
        path=Path(folder)/(label+".mote")
        path.write_bytes(subprocess.check_output([args.cli,"import-vdb",files[0],*opts]))
        snapshot=json.loads(path.read_bytes())
        report=json.loads(data)
        assert snapshot==report["snapshot"]
        if args.reader:
            check_reader(snapshot,report["report"]["settings"])
        print(label,report["report"]["resolution"],path.stat().st_size,"bytes, median import %.2f ms"%statistics.median(timings))
        films=[]
        for backend in ("cpu","metal"):
            times=[]
            for i in range(2):
                target=Path(folder)/f"{label}-{backend}-{i}"
                subprocess.run([args.cli,"render",path,"--backend",backend,"--width","192","--height","120",
                                "--spp","64","--seed","42","--format","raw","--output",target,
                                *(["--time",str(t)] if t else [])],check=True,capture_output=True)
                raw=(target/"frame.rgba").read_bytes()
                times.append(json.loads((target/"result.json").read_bytes())["render_ms"])
                if i==0:
                    film=raw
                assert raw==film
            print(backend,"%.2f / %.2f ms"%tuple(times))
            films.append([v for i,v in enumerate(array("f",film)) if i%4!=3])
        a,b=films
        err=math.sqrt(sum((x-y)**2 for x,y in zip(a,b))/sum(x*x for x in a))
        assert max(a)>.1 and math.isfinite(err)
        results[label]=films[1]
        print("exact repeat, relative L2 %.7g"%err)
    if args.beacon:
        a,b=results["faces"],results["masked"]
        delta=math.sqrt(sum((x-y)**2 for x,y in zip(a,b))/sum(x*x for x in a))
        assert delta>0
        print("Flame mask change at 4.5, relative L2 %.7g"%delta)
        # Compare the largest cross-backend case to sampling noise on
        # the same scene, without changing the 42 replay requirement.
        target=Path(folder)/"seed-43"
        subprocess.run([args.cli,"render",Path(folder)/"sequence.mote","--backend","metal",
                        "--width","192","--height","120","--spp","64","--seed","43",
                        "--time","8.5","--output",target,"--format","raw"],check=True,capture_output=True)
        raw=(target/"frame.rgba").read_bytes()
        other=[v for i,v in enumerate(array("f",raw)) if i%4!=3]
        cpu,gpu=films
        power=sum(x*x for x in cpu)
        noise=math.sqrt(sum((x-y)**2 for x,y in zip(gpu,other,strict=True))/power)
        differences=sorted((x-y)**2 for x,y in zip(cpu,gpu,strict=True))
        assert math.isfinite(noise) and noise>0
        print("Sequence Metal seed change %.7g, CPU/Metal peak channel error %.7g, top 3 squared share %.4f"%
              (noise,math.sqrt(differences[-1]),sum(differences[-3:])/sum(differences) if err else 0))
