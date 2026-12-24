"""MIS consistency for direct light sampled from either side of the connection."""
from array import array
import json
import math
from pathlib import Path
from statistics import mean
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"fixtures"))
from visibility import scene


def check(work,layered):
    cli=ROOT/"build/mote-render"
    k=math.sqrt(.5)
    for sky in (False,True):
        doc=scene(sky,layered)
        label=("sky" if sky else "square")+("-pbr" if layered else "")
        expected=.75 if sky else .75*4*k*math.atan(k)/math.pi
        source=work/(label+".mote")
        for shadow in (True,False):
            for secondary in (True,False):
                doc["instances"][1]["visibility"]=dict(shadow=shadow,secondary=secondary)
                source.write_text(json.dumps(doc))
                results=[]
                for backend in ("cpu","metal"):
                    dest=work/f"{label}-{shadow}-{secondary}-{backend}"
                    log=subprocess.check_output([cli,"render",source,"--backend",backend,"--output",dest,
                        "--depth","1","--spp","256","--seed","42","--format","raw"],text=True)
                    if backend=="metal":
                        assert "Mote Metal samples=" in log
                    rgb=array("f",(dest/"frame.rgba").read_bytes())
                    assert rgb[::4]==rgb[1::4]==rgb[2::4]
                    value=mean(rgb[::4])
                    results.append((value,json.loads((dest/"result.json").read_text())["render_ms"]))
                target=0 if shadow else expected
                print(f"{label} shadow={shadow} secondary={secondary} expected {target:.8f}",
                      *[f"{name} {v:.8f} {t:.3f} ms" for (v,t),name in zip(results,("cpu","metal"))],flush=True)
                # The sheet spans a disk of radius 64 at distance .5. The
                # visible projected sky fraction is at most .25/(4096+.25).
                for value,_ in results:
                    if shadow and not sky:
                        assert value==0
                    else:
                        assert abs(value-target)<.001
                assert abs(results[0][0]-results[1][0])<.0001


if __name__=="__main__":
    with tempfile.TemporaryDirectory(dir=ROOT/"build") as name:
        check(Path(name),False)
        if "openpbr=1" in subprocess.check_output([ROOT/"build/mote-render","info"],text=True):
            check(Path(name),True)
