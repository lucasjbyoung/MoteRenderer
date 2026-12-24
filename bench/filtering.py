"""Measure renderer cost and reconstruction error on an elongated primary footprint."""
from array import array
import json
from pathlib import Path
import runpy
from statistics import median
import subprocess
import tempfile

root=Path(__file__).resolve().parents[1]
bands=runpy.run_path(str(root/"fixtures/bands.py"))["bands"]
methods=["trilinear","anisotropic2","anisotropic4","anisotropic8","anisotropic16"]
results={method:[] for method in methods}
with tempfile.TemporaryDirectory(dir=root/"build") as folder:
    source=Path(folder)/"bands.mote"
    def measure(method,label,averaged=False):
        source.write_text(json.dumps(bands(512,256,method,averaged)))
        dest=source.parent/label
        log=subprocess.check_output([root/"build/mote-render","render",source,"--spp","16","--format","raw",
                                     "--output",dest],text=True)
        assert "Metal OpenPBR" in log and "Mote Metal samples=" in log
        gpu=sum(float(line.split("command=")[1].split()[0]) for line in log.splitlines()
                if line.startswith("Mote Metal samples="))
        return gpu,array("f",(dest/"frame.rgba").read_bytes())
    _,reference=measure("linear","reference",True)
    for i in range(3):
        for method in (methods if i%2==0 else reversed(methods)):
            gpu,film=measure(method,method+str(i))
            assert len(film)==len(reference)==512*256*4
            err=(sum((a-b)**2 for a,b in zip(film,reference))/(512*256*3))**.5
            results[method].append((gpu,err))
    for method,rows in results.items():
        times,errors=zip(*rows)
        assert max(errors)==min(errors)
        print(f"{method} RGB RMS {errors[0]:.8g} GPU median {median(times):.3f} ms")
