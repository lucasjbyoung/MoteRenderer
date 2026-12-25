"""Benchmark Tresses, then isolate pigment under the two rear lights."""
import argparse
from array import array
import copy
import json
import math
from pathlib import Path
import runpy
import subprocess
import tempfile

from strands import CLI, ROOT, draw, id_differences


def rgb(image):
    values=[x for i,x in enumerate(array("f",image[0])) if i%4!=3]
    assert all(math.isfinite(x) and x>=0 for x in values)
    return values


def convergence(root,path):
    # Separate disagreement with the CPU from ordinary sampling noise.
    def render(depth,spp,backend,seed):
        out=root/f"d{depth}-s{spp}-{backend}-{seed}"
        subprocess.run([CLI,"render",path,"--width","96","--height","60","--backend",backend,
                        "--depth",str(depth),"--spp",str(spp),"--seed",str(seed),
                        "--format","raw","--output",out],check=True,stdout=subprocess.DEVNULL)
        return rgb(((out/"frame.rgba").read_bytes(),))

    for depth,spp in [(1,16),(2,16),(4,16),(10,16),(10,64),(10,256)]:
        a=render(depth,spp,"cpu",42)
        b=render(depth,spp,"metal",42)
        c=render(depth,spp,"metal",7919)
        norm=math.sqrt(sum(x*x for x in a))
        print(f"depth {depth} spp {spp} RGB mean CPU {sum(a)/len(a):.7f} Metal {sum(b)/len(b):.7f} "
              f"L2 CPU/Metal {math.dist(a,b)/norm:.7f} Metal/other seed {math.dist(b,c)/norm:.7f}",flush=True)


def run():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--convergence",action="store_true",help="Run the depth and sample-count comparison only")
    args=parser.parse_args()
    root=Path(tempfile.mkdtemp(dir=ROOT/"build",prefix="tresses-"))
    print("Output",root,flush=True)
    scene=runpy.run_path(str(ROOT/"fixtures/tresses.py"))["scene"]()
    path=root/"Tresses.mote"
    path.write_text(json.dumps(scene,separators=(",",":")))
    if args.convergence:
        return convergence(root,path)
    cpu,_=draw(root,path,"cpu",160,100,16,"cpu")
    metal,_=draw(root,path,"metal",160,100,16)
    a,b=rgb(cpu),rgb(metal)
    joints,other=id_differences(scene,cpu,metal)
    print("CPU/Metal RGB relative L2",math.dist(a,b)/math.sqrt(sum(x*x for x in a)),
          "joint differences",joints,"other ID differences",other)
    beauty,_=draw(root,path,"beauty",640,400,32)
    assert draw(root,path,"repeat",640,400,32)[0]==beauty
    print("Tresses exact Metal replay PASS")
    rims=copy.deepcopy(scene)
    rims["lights"]=rims["lights"][:2]
    samples=[]
    for name,pigment in (("pale",.05),("dark",3.)):
        for m in rims["materials"][:-1]:
            m.update(melanin=pigment,color=[1]*3,redness=.1)
        src=root/(name+".mote")
        src.write_text(json.dumps(rims,separators=(",",":")))
        frame,_=draw(root,src,name,320,200,64)
        samples.append(frame)
        values=rgb(frame)
        print(name,"linear RGB mean",sum(values)/len(values))
    assert samples[0][1]==samples[1][1] and sum(rgb(samples[0]))>sum(rgb(samples[1]))
    print("Pigment change with fixed geometry PASS")


if __name__=="__main__":
    run()
