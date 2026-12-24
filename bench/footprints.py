"""Measure nonlinear UV filtering against analytic trilinear lookup, before display."""
import json
import math
from pathlib import Path
from statistics import median
import struct
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tests"))
from footprints import chart,reference

def render(folder,label,repeat,mode,scale):
    doc=chart(mode,scale)
    if label=="linear":
        doc["textures"][0]["filter"]="linear"
    if label=="mesh":
        # Object-space Z is exactly zero on this plane. This path has
        # the same phase but selects the original mesh footprint.
        nodes=doc["materials"][0]["nodes"]
        nodes["object"]=dict(op="objectposition",type="vector3",inputs={})
        nodes["zero"]=dict(op="extract",type="float",inputs={"in":{"node":"object"},"index":2})
        nodes["same"]=dict(op="add",type="float",inputs=dict(in1={"node":"scaleX"},in2={"node":"zero"}))
        nodes["coords"]["inputs"]["in1"]={"node":"same"}
    source=folder/"chart.mote"
    source.write_text(json.dumps(doc))
    dest=folder/f"{label}-{repeat}"
    log=subprocess.check_output([ROOT/"build/mote-render","render",source,"--backend","metal","--spp","1",
                                 "--depth","2","--format","raw","--output",dest],text=True)
    info=json.loads((dest/"result.json").read_text())
    assert f"glass_footprints={int(label=='glass')}" in log
    if label=="linear":
        assert "footprint_stats" not in info
    else:
        field={"mesh":"fallback","local":"nonlinear","glass":"affine"}[label]
        assert info["footprint_stats"][field]==1
    profile=info["performance"]["metal"]
    gpu=profile["beauty_ms"]
    assert profile["layered"]["glass_footprints"]==(label=="glass")
    assert gpu>0 and "Metal OpenPBR" in log and "Mote Metal samples=" in log
    return gpu,(dest/"frame.rgba").read_bytes()


def compare(folder,mode,scale,methods):
    print(f"{mode} {19*scale}x{13*scale}, 1 spp, seed 42")
    groups={label:[] for label in methods}
    frames={}
    for i in range(6):
        for label in (groups if i%2==0 else reversed(groups)):
            ms,frame=render(Path(folder),label,i,mode,scale)
            if i:
                assert frame==frames[label]
                groups[label].append(ms)
            frames[label]=frame
    for label,frame in frames.items():
        assert len(frame)==19*13*scale*scale*16
        errors=[]
        for u,v,b,_ in struct.iter_unpack("<4f",frame):
            if mode=="slab" and u==0 and v==0:
                assert b==0
                continue
            expected,_=reference(mode,u,v,scale)
            errors.append(abs(expected-b))
        rms=math.sqrt(sum(e*e for e in errors)/len(errors))
        print(f"{label} n={len(errors)} B RMS {rms:.8g} max {max(errors):.8g} Metal median {median(groups[label]):.3f} ms")
        if label=="local":
            assert rms<1.e-5 and max(errors)<1.e-4
        elif label=="glass":
            assert len(errors)>.8*19*13*scale*scale and rms<3.e-5 and max(errors)<2.e-4
        else:
            assert rms>.05


with tempfile.TemporaryDirectory(dir=ROOT/"build") as folder:
    compare(folder,"curve",32,("mesh","local"))
    compare(folder,"slab",16,("linear","glass"))
    for mode in ("ease","ramps","branches"):
        with tempfile.TemporaryDirectory(dir=ROOT/"build") as study:
            compare(study,mode,16,("mesh","local"))
