"""Build the local scene shelf using only Mote's original fixtures."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

out=Path(sys.argv[1]).resolve()
cli=Path("build/mote-render").resolve()
backend="metal" if "metalRT=1" in subprocess.check_output([cli,"info"],text=True) else "cpu"


def fixture(name,*args):
    return json.loads(subprocess.check_output([sys.executable,f"fixtures/{name}.py",*args]))


def generate(name,doc,width=240):
    src=out/(name+".mote")
    src.write_text(json.dumps(doc,separators=(",",":")))
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        dest=Path(tmp)/"images"
        subprocess.run([cli,"render",src,"--output",dest,"--spp","256","--backend",backend,
                        "--width",str(width),"--height",str(round(width*doc["height"]/doc["width"]))],
                       check=True,stdout=subprocess.DEVNULL)
        shutil.copyfile(dest/"frame.png",out/(name+".png"))


def crop(doc,eye,scale,focus):
    camera=doc["camera"]
    camera.update(eye=eye,focus=focus,radius=.015)
    for k in ("right","up"):
        camera[k]=[v*scale for v in camera[k]]
    return doc


for name in ("Sunbreak","Alpenglow","Drift"):
    generate(name,fixture("wild",name),512)

generate("Breeze",fixture("wild","Breeze"),384)
generate("Atelier",fixture("atelier"))
generate("Inlay",crop(fixture("inlay"),[-.8,2.55,6.8],.86,7))
jade=fixture("atelier","--tinted")
jade["materials"][0]["color"]=[.07,.16,.14]
generate("Jade",crop(jade,[.78,1.48,4.9],.69,4.3))
orbit=fixture("atelier")
orbit["materials"][0]["color"]=[.08,.05,.15]
orbit["materials"][2]["color"]=[.53,.49,.98]
orbit["materials"][5]["color"]=[.96,.28,.25]
orbit["instances"]=[orbit["instances"][i] for i in (0,7,8,9)]
for inst,(x,y,z,r) in zip(orbit["instances"][1:],[(.42,.85,-.4,.85),(-.89,.62,0,.62),(0,.35,1.25,.35)]):
    inst["transform"]=[[r,0,0],[0,r,0],[0,0,r],[x,y,z]]
generate("Orbit",crop(orbit,[-.1,1.74,5],.92,5))
generate("Studio",json.loads(Path("fixtures/studio.mote").read_text()))
generate("Motion",json.loads(Path("fixtures/motion.mote").read_text()))
particles=json.loads(Path("fixtures/particles.mote").read_text())
particles["meshes"][1]={"primitive":"sphere"}
particles["meshes"].append({"primitive":"disc"})
particles["animation"]["points"]["prototypes"][2]["mesh"]=2
generate("Particles",particles)
generate("Plume",fixture("plume"))
generate("Tresses",fixture("tresses"))
generate("Atmosphere",fixture("atmosphere"))
ember=fixture("ember")
ember.update(width=576,height=576)
generate("Ember",ember)
aurora=fixture("aurora")
aurora.update(width=800,height=450)
generate("Aurora",aurora,480)
generate("Sounding",fixture("sounding"),320)
for name in ("Tidepool","Stillwater","Solstice"):
    generate(name,json.loads(Path(f"fixtures/{name.lower()}.mote").read_text()))
