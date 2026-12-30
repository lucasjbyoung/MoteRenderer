"""Dress the original Cinder VDB sequence with a dark rig and rising embers."""
import argparse
import json
from pathlib import Path
import random
import subprocess
import sys


def scene(cli, folder, beacon=False):
    name="Beacon" if beacon else "Cinder"
    mask=["--flame-grid","flame"] if beacon else []
    files=[folder/f"{name}-{i:02}.vdb" for i in range(1,6)]
    doc=json.loads(subprocess.check_output([cli,"import-vdb",files[0],"--temperature-grid","temperature",
        "--temperature-mode","normalized","--kelvin-min","1100","--kelvin-max","2520","--strength","192" if beacon else "106",*mask,
        "--velocity-grid","vel","--frame-step","4",*[v for f in files[1:] for v in ("--next",f)]]))
    doc.update(width=720,height=900)
    camera=doc["camera"]
    camera.update(right=[x*.41 for x in camera["right"]],up=[x*.82 for x in camera["up"]],radius=.076)
    doc["medium"].update(albedo=.36,g=.32,extinction=3.7)
    doc["lights"][0]["irradiance"]=[1.2,.27,.09]
    doc["lights"][1]["irradiance"]=[.25,.87,2.1]
    doc["environment"]["pixels"]=[[.001,.0018,.004]]
    clip=doc["animation"]
    clip.update(frame=9,shutter=dict(open=-.25,close=.25,slices=4,pattern="midpoint"))
    mesh=json.loads(Path(__file__).with_name("particles.mote").read_bytes())["meshes"][1]
    doc["meshes"].append(mesh)
    prototypes=[]
    for glow in ([14,2.2,.32],[7,.4,.025],[4,1.25,.17]):
        prototypes.append(dict(mesh=1,material=len(doc["materials"]),basis=[[.55,0,0],[0,1.2,0],[0,0,.55]]))
        doc["materials"].append(dict(kind="diffuse",color=[.22,.053,.007],emission=glow))
    rnd=random.Random(42)
    points=dict(origin=9,prototypes=prototypes,ids=[],indices=[],positions=[],radii=[],velocities=[])
    for i in range(240):
        y=rnd.uniform(-.45,3.3)
        drift=rnd.gauss(0,.35+.13*y)
        points["ids"].append(i)
        points["indices"].append(rnd.randrange(3))
        points["positions"].append([drift,y,rnd.gauss(0,.58)])
        points["radii"].append(.0015+.006*rnd.random()**3)
        points["velocities"].append([.3*drift,rnd.uniform(.63,1.74),rnd.uniform(-.25,.25)])
    clip["points"]=points
    return doc


if __name__=="__main__":
    root=Path(__file__).resolve().parents[1]
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli",type=Path,default=root/"build/mote-render")
    parser.add_argument("--folder",type=Path,default=root/"build/guide-cache")
    parser.add_argument("--beacon",action="store_true",help="Use staggered velocity and a flame mask")
    args=parser.parse_args()
    json.dump(scene(args.cli,args.folder,args.beacon),sys.stdout,separators=(",",":"),allow_nan=False)
