"""Launch a new factory Blender for each host test. Never use a running session."""
import os
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from two_lights import pair
from mapped_blender import reference

root = Path(__file__).resolve().parents[1]
folder = root / "build/blender"
folder.mkdir(exist_ok=True)
out = Path(tempfile.mkdtemp(dir=folder, prefix="run-"))
print("Blender test directory", out, flush=True)
env = dict(os.environ, MOTE_BLENDER_OUT=str(out), TMPDIR=str(out), BLENDER_USER_RESOURCES=str(folder / "env"),
           PYTHONDONTWRITEBYTECODE="1")
binary = os.environ.get("BLENDER", "/Applications/Blender.app/Contents/MacOS/Blender")
host = [binary, "--factory-startup", "--offline-mode", "--python-exit-code", "1"]
script = ["--python", "tests/blender.py"]


def run(name, args, checks):
    logfile = out / (name + ".log")
    with logfile.open("w") as f:
        try:
            result = subprocess.run(args, cwd=root, env=dict(env, MOTE_TEST=name),
                                    stdout=f, stderr=subprocess.STDOUT, timeout=65)
        finally:
            log = logfile.read_text()
            print(log, flush=True)
    result.check_returncode()
    if name == "gui":
        expected = 4 if "openpbr=1" in subprocess.check_output(["build/mote-render", "info"], text=True) else 3
        assert log.count("Mote Blender viewport (") == expected, "Expected initial frame and material and view edits"
        if expected==4:
            assert "Metal OpenPBR" in log
    for text in checks:
        assert text in log, (name, text)
    assert 'Traceback' not in log and "Python script error" not in log


proof = ["Metal RT device=", "Mote Metal samples=[", "Mote Blender published Combined"]
run("reference", ["build/mote-render", "render", "fixtures/studio.mote", "--output",
                  out / "reference", "--format", "all", "--aovs", "all"], proof[:2])
if "--gui" in sys.argv:
    run("gui", host + ["--no-window-focus", "--window-geometry", "20", "20", "1100", "780"] + script, proof + ["Mote viewport edit PASS", "Mote final EXR vs CLI", "Metal reused static geometry"])
else:
    background = host + ["--background"]
    studio=json.loads((root/"fixtures/studio.mote").read_text())
    run("reeds-ref",["build/mote-render","render",root/"fixtures/reeds.mote","--output",out/"reeds-reference",
                     "--format","raw"],proof[:2]+["Mote Metal tapered strands"])
    dyed=json.loads((root/"fixtures/reeds.mote").read_bytes())
    group=dyed["meshes"].pop()["strands"]
    instance=dyed["instances"].pop()
    dyed["materials"].pop()
    for i,(a,b,rgb) in enumerate([(0,3,[1,0,0]),(3,7,[0,1,0]),(7,9,[0,0,1])],1):
        dyed["materials"].append(dict(kind="diffuse",color=rgb))
        dyed["meshes"].append(dict(strands=dict(counts=[b-a],points=group["points"][a:b],widths=group["widths"][a:b])))
        dyed["instances"].append(dict(instance,material=i,mesh=i))
    (out/"dyed.mote").write_text(json.dumps(dyed))
    run("dyed-ref",["build/mote-render","render",out/"dyed.mote","--output",out/"dyed-reference",
                    "--format","raw"],proof[:2])
    run("reeds",background+script,proof+["Mote reeds EXR vs CLI","Mote dyed EXR vs CLI","Blender evaluated Poly hair"])
    run("cloth",background+script,proof+["Evaluated cloth cache PASS"])
    run("silk",["build/mote-render","sequence",out/"Silk.mote","--format","raw","--aovs","motion",
                "--output",out/"silk"],proof[:2])
    from array import array
    import math
    for frame in (16,17,18):
        host=array("f",(out/f"silk-{frame}.rgba").read_bytes())
        native=array("f",(out/"silk"/f"frame-{frame}"/"frame.rgba").read_bytes())
        assert len(native)==len(host)==160*120*4
        err=sum((x-y)**2 for i,(x,y) in enumerate(zip(host,native)) if i%4!=3)
        norm=sum(x*x for i,x in enumerate(host) if i%4!=3)
        print(f"Cloth frame {frame} EXR vs native linear RGB relative L2 {math.sqrt(err/norm):.9g}")
        assert err < norm*.0001
    # Check the Blender point cloud against independent world-space placements.
    beads=json.loads((root/"fixtures/studio.mote").read_text())
    beads["meshes"].append(dict(primitive="sphere"))
    beads["materials"].append(dict(kind="diffuse",color=[.12,.55,.85]))
    for x,y,r in ((.25,2.25,.25),(-1.25,.5,.5),(1.25,.375,.375)):
        beads["instances"].append(dict(mesh=2,material=2,transform=[[r,0,0],[0,0,-r],[0,r,0],[x,y,-.25]]))
    (out/"beads.mote").write_text(json.dumps(beads))
    run("beads-ref",["build/mote-render","render",out/"beads.mote","--output",out/"beads-reference",
                     "--format","raw"],proof[:2]+["Mote Metal analytic shapes"])
    run("beads",background+script,proof+["Mote beads EXR vs CLI","Evaluated Blender point cloud PASS"])
    if "openpbr=1" in subprocess.check_output(["build/mote-render", "info"], text=True):
        material = dict(kind="open_pbr_surface",inputs=dict(base_color={"node":"ink"},coat_weight=.75,
                        coat_roughness=.2,specular_roughness=.4),
                        nodes={"ink":dict(op="mix",type="color3",inputs=dict(
                            fg=[.04,.25,.55],bg=[1,.65,.35],mix=.875))})
        for name,coat in (("porcelain",.75),("uncoated",0.)):
            material["inputs"]["coat_weight"] = coat
            source=out/(name+".mote")
            source.write_text(json.dumps(dict(studio,materials=[studio["materials"][0],material])))
            run(name+"-ref",["build/mote-render","render",source,"--output",out/(name+"-reference"),
                             "--format","raw"],proof[:2]+["Metal OpenPBR"])
        material["displacement"]=dict(value=.125,scale=.75)
        detailed=json.loads(json.dumps(studio))
        detailed["materials"][1]=material
        detailed["meshes"][1]["refinement"]=dict(levels=3,scheme="loop")
        source=out/"relief.mote"
        source.write_text(json.dumps(detailed))
        run("relief-ref",["build/mote-render","render",source,"--output",out/"relief-reference",
                          "--format","raw"],proof[:2]+["Metal displacement corners=1152"])
        detailed["meshes"][1]["refinement"]=dict(levels=3,scheme="linear",strategy="adaptive",
                                                  min_levels=1,target_edge_pixels=22,target_displacement_error=.01)
        source=out/"tessellated.mote"
        source.write_text(json.dumps(detailed))
        run("tessellated-ref",["build/mote-render","render",source,"--output",out/"tessellated-reference",
                               "--format","raw"],proof[:2]+["adaptive=1","Metal displacement corners="])
        run("porcelain",background+script,proof+["Metal OpenPBR","Mote porcelain EXR vs CLI","Mote uncoated EXR vs CLI",
                                                "Metal displacement corners=1152","Mote relief EXR vs CLI",
                                                "adaptive=1","Mote tessellated EXR vs CLI"])
    del studio["light"]
    for name,sky in (("world",dict(width=1,height=1,pixels=[[.4,.55,.8]],intensity=1.5)),
                     ("dome",dict(width=4,height=2,intensity=1.5,rotation=90,
                             pixels=[[.125,.25,.5],[6,3,1],[.5,.25,.125],[.5,.25,.75],
                                     [1,.1,0],[.25,.125,.375],[1,.8,.5],[.25,.5,.125]]))):
        source=out / (name+".mote")
        source.write_text(json.dumps(dict(studio,environment=sky)))
        run(name+"-ref",["build/mote-render","render",source,"--output",out/(name+"-reference"),
                         "--format","raw"],proof[:2]+["lights=0"])
    run("world",background+script,proof+["Mote world EXR vs CLI","Mote dome EXR vs CLI","World direction probes PASS"])
    (out / "fabric.mote").write_text(reference(root / "fixtures/studio.mote"))
    run("fabric-ref", ["build/mote-render","render",out/"fabric.mote","--output",out/"fabric-reference",
                       "--format","raw"], proof[:2]+["Metal mapped corners="])
    run("fabric",background + script, proof+["Mote fabric EXR vs CLI", "Metal mapped corners=6 images=3"])
    (out / "pair.mote").write_text(pair(root / "fixtures/studio.mote"))
    run("pair", ["build/mote-render", "render", out / "pair.mote", "--output",
                 out / "pair-reference", "--format", "raw"], proof[:2] + ["lights=2"])
    run("adaptive-ref",["build/mote-render","render","fixtures/studio.mote","--format","raw","--output",
                        out/"adaptive-reference","--noise-permille","55","--pilot-spp","12","--min-spp","7"],
                        proof[:2]+["Sampling beauty="])
    trimmed=json.loads((root/"fixtures/studio.mote").read_text())
    trimmed["camera"].update(near_clip=.1,far_clip=4.25)
    source=out/"clipped.mote"
    source.write_text(json.dumps(trimmed))
    run("clip-ref",["build/mote-render","render",source,"--output",out/"clipped-reference","--format","raw"],proof[:2])
    assert (out/"clipped-reference/frame.rgba").read_bytes() != (out/"reference/frame.rgba").read_bytes()
    masked=json.loads((root/"fixtures/studio.mote").read_text())
    masked["instances"][1]["visibility"]=dict(camera=False,secondary=False)
    source=out/"shadow_only.mote"
    source.write_text(json.dumps(masked))
    run("shadow-ref",["build/mote-render","render",source,"--output",out/"shadow_only-reference","--format","raw"],proof[:2])
    run("final", background + script, proof + ["Mote clipped EXR vs CLI","Mote shadow_only EXR vs CLI","Mote Blender sampling passes", "Mote adaptive EXR vs CLI",
                                               "Mote final EXR vs CLI", "Mote pair EXR vs CLI",
                                               "Mote discarded superseded", "Worker cancellation PASS", "Mote Blender geometry passes"])
    if os.environ.get("MOTE_VERIFY_EXR") == "yes":
        run("passes", [root / "build/pass-test", out], ["Blender Combined identical"])
    run("batch", background + ["--python", "blender/mote_engine.py", out / "studio.blend",
                                "-E", "MOTE", "-o", out / "batch####", "-f", "1"], proof)
    run("verify", background + script, ["batch and final exact PASS"])
