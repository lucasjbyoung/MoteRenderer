"""Fixed vs two-stage allocation, including pilot cost, dispersion and launch time."""
from array import array
import json
from pathlib import Path
from statistics import mean, median
import subprocess
import sys
import tempfile
import time

root=Path(__file__).resolve().parents[1]


def run(label,cap,noise,seed):
    target=folder / f"{label}-{seed}"
    start=time.monotonic()
    result=subprocess.run([root/"build/mote-render","render",source,"--output",target,"--format","raw",
                           "--spp",str(cap),"--noise-permille",str(noise),"--pilot-spp","16","--min-spp","16",
                           "--seed",str(seed),"--width",str(w),"--height",str(h)],capture_output=True,
                          text=True,check=True,timeout=120)
    wall=(time.monotonic()-start)*1000
    meta=json.loads((target/"result.json").read_text())
    gpu=sum(float(line.split("command=")[1].split()[0]) for line in result.stdout.splitlines()
            if line.startswith("Mote Metal samples="))
    stats=meta.get("sample_stats",{})
    assert gpu>0 and stats.get("pilot_paths",0)==(16*w*h if noise else 0)
    values=array("f",(target/"frame.rgba").read_bytes())
    assert len(values)==w*h*4 and all(v==1 for v in values[3::4])
    return [x for i,x in enumerate(values) if i%4!=3],stats.get("mean",cap),gpu,wall


for name,w,h in [("studio",320,240),("atelier",320,200)]:
    with tempfile.TemporaryDirectory(dir=root/"build") as work:
        folder=Path(work)
        source=root/"fixtures/studio.mote"
        if name=="atelier":
            source=folder/"atelier.mote"
            source.write_bytes(subprocess.check_output([sys.executable,root/"fixtures/atelier.py"]))
        reference,_,gpu,wall=run("reference",8192,0,2026)
        norm=sum(x*x for x in reference)
        print(f"{name} {w}x{h} 8192 spp reference mean {mean(reference):.7f} wall {wall:.3f} gpu {gpu:.3f} ms")
        modes=[("fixed64",64,0),("fixed256",256,0),("adaptive40",256,40),("adaptive100",256,100)]
        results={entry[0]:[] for entry in modes}
        for i,seed in enumerate((42,7919,15838)):
            for label,cap,noise in modes[i:]+modes[:i]:
                frame,beauty,gpu,wall=run(label,cap,noise,seed)
                error=sum((x-y)**2 for x,y in zip(reference,frame))/norm
                results[label].append((error,beauty,gpu,wall))
        for label,rows in results.items():
            err,samples,gpu,wall=zip(*rows)
            print(f"{label:>12} beauty spp {mean(samples):.3f} RMS L2 {mean(err)**.5:.7f} "
                  f"gpu {median(gpu):.3f} ({min(gpu):.3f}..{max(gpu):.3f}) wall {median(wall):.3f} ms")
