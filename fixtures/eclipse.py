"""Eclipse. A stylised lake study using the imported Corona cache."""
import argparse
import json
from math import cos, exp, pi, sin
from pathlib import Path
import subprocess

from aurora import study
from wild import unit

ROOT = Path(__file__).resolve().parents[1]


def eclipse(cli, cache):
    # Reuse the night lake, star field and reflective ripple surface.
    scene = study()
    data = subprocess.check_output([cli,"import-vdb",cache,"--sampling","exact",
                                    "--temperature-grid","temperature","--flame-grid","flame",
                                    "--weighting","independent","--report"])
    result = json.loads(data)
    assert result["report"]["light_only_cells"] == 25537
    medium = result["snapshot"]["medium"]
    # Stage the original cell samples at a larger scale. This is art
    # direction for the lake, not a solar atmosphere simulation.
    medium.update(center=[40,111,-330],size=[s*21 for s in medium["size"]],
                  rotation=[-11,12,67],extinction=.08,albedo=.35)
    medium["temperature"]["strength"] = .56
    scene["medium"] = medium
    pitch = .087
    scene["camera"].update(radius=.045,focus=16.5,forward=[0,sin(pitch),-cos(pitch)],
                           up=[0,.38475*cos(pitch),.38475*sin(pitch)])
    r = 12.1
    scene["instances"].append(dict(mesh=len(scene["meshes"]),material=len(scene["materials"]),
                                   id="Occulter",transform=[[r,0,0],[0,r,0],[0,0,r],[24.24,67.75,-200]]))
    scene["meshes"].append(dict(primitive="sphere"))
    scene["materials"].append(dict(kind="diffuse",color=[.001,.001,.002]))
    scene["lights"][0].update(irradiance=[2.8,1.08,.45],direction=unit([-.9,.18,.17]),angle=.1)
    sky = scene["environment"]["pixels"]
    for i in range(len(sky)):
        h = max(0,cos((i+.5)*pi/len(sky)))
        sky[i] = [.002+.52*exp(-h*10),.009+.145*exp(-h*7),.051+.202*exp(-h*4)]
    return scene


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli",type=Path,default=ROOT/"build/mote-render")
    parser.add_argument("--cache",type=Path,default=ROOT/"build/guide-cache/Corona.vdb")
    args = parser.parse_args()
    print(json.dumps(eclipse(args.cli,args.cache),separators=(",",":")))
