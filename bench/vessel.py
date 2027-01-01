"""Measure a resolved air gap against the analytic target for one wetted wall.

Two separated boxes are supported by the current renderer. The direct glass
to liquid crossing is an independent target for a future shared surface.
Only the first transmitted path is measured. No coherent wave effects.
"""
import json
from math import asin, degrees
from pathlib import Path
from statistics import median
import subprocess
from tempfile import TemporaryDirectory

from liquid import AIR, GLASS, WATER, IOR, ROOT, SEEDS, beam, box, render, scene, verify


def trial(angle, gap):
    # The detector and lens stay fixed in depth. Move only the front of
    # the water. Re-centre the aperture for the predicted lateral shift.
    path=[(0.,AIR),(-gap,WATER),(-.025,None)]
    target=beam(.01,GLASS,angle,path)
    doc=scene(.01,angle,path,target,0)
    doc["meshes"]=[box([-1,-1,0],[1,1,.02]),box([-.9,-.9,-.05],[.9,.9,-gap])]
    return doc,target


def run(folder):
    start=degrees(asin(IOR[AIR]/IOR[GLASS]))
    stop=degrees(asin(IOR[WATER]/IOR[GLASS]))
    print(f"Critical angles from crystal into air {start:.7f}, liquid {stop:.7f} degrees")
    assert start<50<stop
    source=folder/"gap.mote"
    costs={"cpu":[],"metal":[]}
    for angle in (0,35,50):
        wet=beam(.01,GLASS,angle,[(0.,WATER),(-.025,None)])
        assert wet and wet[2]>.9
        for gap in (.001,.0001,.00001):
            doc,target=trial(angle,gap)
            assert (target is None)==(angle==50)
            if target:
                assert target[2]<wet[2]-.05
            source.write_text(json.dumps(doc))
            signals=[]
            for backend in costs:
                frames=[]
                for seed in SEEDS:
                    label=f"gap-{angle}-{gap}-{backend}-{seed}"
                    film,ms=render(folder,source,2,backend,seed,label,GLASS,order="stable",outside=AIR)
                    frames.append(film)
                    costs[backend].append(ms)
                signals.append(verify(label,frames,target)[-1])
            assert abs(signals[0]-signals[1])<.0003
            print("Degrees",angle,"gap mm",gap*1000,"wet target",wet[2],
                  "gap target",target[2] if target else 0,"CPU, Metal",*signals,flush=True)
    # Closing the gap by sharing two coincident faces creates a tie.
    # Refuse ambiguity before any closest-hit ordering can affect the result.
    doc,_=trial(0,0)
    source.write_text(json.dumps(doc))
    rejected=subprocess.run([ROOT/"build/mote-render","validate",source],capture_output=True,text=True)
    assert rejected.returncode and "touching" in rejected.stderr, rejected.stderr
    print("Median gap render ms",{k:median(v) for k,v in costs.items()})
    print("Air gap and coincident wall controls PASS")


if __name__=="__main__":
    with TemporaryDirectory(dir=ROOT/"build") as tmp:
        run(Path(tmp))
