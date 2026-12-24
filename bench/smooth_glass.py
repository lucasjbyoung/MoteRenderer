"""Measure texture reconstruction in reflection and transmission on smooth glass."""
import json
import math
from pathlib import Path
import runpy
from statistics import median
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tests"))
from footprints import smooth_chart,smooth_errors


def render(folder,reflect,scale,label,repeat):
    doc=smooth_chart(reflect,scale,white=label=="white")
    if label=="linear":
        doc["textures"][0]["filter"]="linear"
    source=folder/"chart.mote"
    source.write_text(json.dumps(doc))
    dest=folder/f"{label}-{repeat}"
    log=subprocess.check_output([ROOT/"build/mote-render","render",source,"--backend","metal","--spp","1",
                                 "--depth","2","--seed","42","--format","raw","--output",dest],text=True)
    gpu=json.loads((dest/"result.json").read_text())["performance"]["metal"]
    assert "Metal OpenPBR" in log and "Mote Metal samples=" in log and gpu["beauty_ms"]>0
    assert gpu["layered"]["glass_footprints"]==(label!="linear")
    return gpu["beauty_ms"],(dest/"frame.rgba").read_bytes()


def compare(folder,reflect,scale):
    _,control=render(folder,reflect,scale,"white",0)
    groups={"linear":[],"trilinear":[]}
    frames={}
    for i in range(6):
        for label in (groups if i%2==0 else reversed(groups)):
            ms,frame=render(folder,reflect,scale,label,i)
            if i:
                assert frame==frames[label]
                groups[label].append(ms)
            frames[label]=frame
    for label,frame in frames.items():
        errors,blends=smooth_errors(reflect,frame,control,scale)
        rms=math.sqrt(sum(e*e for e in errors)/len(errors))
        print(f"{'reflection' if reflect else 'transmission'} {label} n={len(errors)} blends={blends} "
              f"B RMS {rms:.8g} max {max(errors):.8g} Metal median {median(groups[label]):.3f} ms")
        assert blends>=(5 if reflect else 200)*scale**2
        if label=="trilinear":
            assert rms<3.e-5 and max(errors)<2.e-4
        else:
            assert rms>.05


def reconstruction(folder):
    # Unlike the local lookup test, this integrates the entire pixel,
    # including Fresnel misses. A narrow feature in G crosses the wide
    # footprint of the repeating red columns. Compare raw linear radiance.
    bands=runpy.run_path(str(ROOT/"fixtures/bands.py"))["bands"]
    doc=smooth_chart(False)
    chart=bands(192,96)
    doc.update(width=192,height=96,textures=chart["textures"])
    doc["camera"]["up"]=[0,.5,0]
    doc["meshes"][0]["vertices"]=[[-1,-.5,0],[1,-.5,0],[1,.5,0],[-1,.5,0]]
    doc["meshes"][0]["uv_sets"]=chart["meshes"][0]["uv_sets"]
    doc["materials"][0]=chart["materials"][0]
    doc["materials"][0]["inputs"].update(base_weight=0,specular_weight=0)
    cli=ROOT/"build/mote-render"

    def measure(method,spp,seed):
        doc["textures"][0]["filter"]=method
        source=folder/"bands.mote"
        source.write_text(json.dumps(doc))
        dest=folder/f"{method}-{spp}-{seed}"
        log=subprocess.check_output([cli,"render",source,"--backend","metal","--format","raw","--spp",str(spp),
                                     "--depth","2","--seed",str(seed),"--output",dest],text=True)
        gpu=json.loads((dest/"result.json").read_text())["performance"]["metal"]
        assert gpu["layered"]["glass_footprints"]==(method!="linear") and "Mote Metal samples=" in log
        assert gpu["layered"]["anisotropic"]==(method=="anisotropic16")
        return dest,gpu["beauty_ms"]

    reference,ms=measure("linear",1024,2026)
    print(f"Bands through glass 192x96 reference 1024 spp {ms:.3f} ms")
    runs={"linear":[],"trilinear":[],"anisotropic16":[]}
    for n,seed in enumerate((42,7919,15838)):
        for method in (runs if n%2==0 else reversed(runs)):
            dest,ms=measure(method,8,seed)
            report=json.loads(subprocess.check_output([cli,"compare",reference,dest]))
            assert report["pixels"]==192*96
            runs[method].append((ms,report["rmse"],*report["rmse_rgb"]))
    errors={}
    for method,rows in runs.items():
        times,*channels=zip(*rows)
        errors[method]=[math.sqrt(sum(x*x for x in group)/len(group)) for group in channels]
        rgb,r,g,b=errors[method]
        print(f"{method} 8 spp RMS {rgb:.7f} R {r:.7f} G {g:.7f} B {b:.7f} Metal median {median(times):.3f} ms")
    assert errors["anisotropic16"][0]<min(errors["linear"][0],errors["trilinear"][0])
    assert errors["anisotropic16"][1]<errors["linear"][1]
    assert errors["anisotropic16"][2]<errors["trilinear"][2]


if __name__=="__main__":
    for reflect in (False,True):
        with tempfile.TemporaryDirectory(dir=ROOT/"build") as folder:
            compare(Path(folder),reflect,16)
    with tempfile.TemporaryDirectory(dir=ROOT/"build") as folder:
        reconstruction(Path(folder))
