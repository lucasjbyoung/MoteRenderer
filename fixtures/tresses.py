"""Three interlaced locks under a strip light and a cool rim. Original geometry."""
import json
from math import cos, pi, sin
import random
import sys


def scene(count=90, steps=60):
    rng=random.Random(1417)
    locks=[("Amber",.7,.77,[1,.83,.62]),("Pearl",.065,.25,[.97,.98,1]),("Ink",.91,.02,[.11,.69,1])]
    meshes,materials,instances=[],[],[]
    for k,(name,pigment,red,dye) in enumerate(locks):
        group=dict(counts=[],points=[],widths=[],ids=[],root_uvs=[])
        meshes.append(dict(strands=group))
        materials.append(dict(kind="hair",melanin=pigment,redness=red,color=dye,
                              longitudinal_roughness=.235,azimuthal_roughness=.29,cuticle_tilt=2.8))
        instances.append(dict(mesh=k,material=k,id=name))
        for i in range(count):
            u=(i+rng.random())/count
            group["counts"].append(steps+1)
            group["ids"].append(count*k+i+1)
            group["root_uvs"].append([round(u,6),.5])
            angle,phase=rng.uniform(0,2*pi),rng.uniform(-.045,.045)
            fly=i%19==0
            thickness=rng.uniform(.006,.011)*(.5 if fly else 1)
            width,depth=.78*(u-.5),rng.uniform(-.08,.08)
            for j in range(steps+1):
                t=j/steps
                x=6*(t-.5)
                a=1.27*x+2*pi*k/3+.49+phase
                twist=.87*x+1.8*k+.35
                s=width+.014*sin(3*x+angle)
                if fly:
                    s+=.19*sin(2.2*x+angle)
                y=.64*sin(a)+.23*x+s*cos(twist)-depth*sin(twist)
                z=.63*cos(a)+s*sin(twist)+depth*cos(twist)+.035*sin(3*x+angle)
                group["points"].append([round(v,6) for v in (x,y,z)])
                group["widths"].append(round(thickness*(1-.87*t**8),7))
    meshes.append(dict(vertices=[[-9,-8,-3],[9,-8,-3],[9,8,-3],[-9,8,-3]],indices=[0,1,2,0,2,3]))
    materials.append(dict(kind="diffuse",color=[.002,.006,.016]))
    instances.append(dict(mesh=3,material=3,id="Backdrop"))
    return dict(version=1,width=640,height=400,
                camera=dict(eye=[0,0,5],forward=[0,0,-1],right=[.48,0,0],up=[0,.3,0],radius=.035,focus=4.58),
                lights=[
                    dict(center=[-.2,-2.82,-.92],u=[2.65,0,0],v=[0,.51,-.62],emission=[4,8,12]),
                    dict(center=[-.6,2.95,-1.75],u=[2.8,0,0],v=[0,.52,.58],emission=[7,10,15]),
                    dict(center=[-.8,2.7,2.9],u=[1.5,0,0],v=[0,-.56,.54],emission=[17,14,12]),
                    dict(center=[1.8,-2.5,1.3],u=[1.1,0,0],v=[0,-.36,-.63],emission=[15,9,4])],
                materials=materials,meshes=meshes,instances=instances)


if __name__=="__main__":
    print(json.dumps(scene(*map(int,sys.argv[1:])),separators=(",",":")))
