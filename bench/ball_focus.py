"""Measure the axial caustic from a smooth ball lens and a square emitter."""
from array import array
import json
import math
from pathlib import Path
from statistics import fmean
import subprocess
from tempfile import TemporaryDirectory

from receiver_flux import ROOT, RHO, LE, SEEDS, fresnel

# Receiver at z=0, sphere at z=1, light at z=3. All four corners
# of the square are in the geometric shadow of the sphere.
RADIUS=.45
SIZE=32
SPP=1024


def angular(ior,half,steps):
    # Cosine-weighted solid angle is uniform in sin(theta)^2 and azimuth.
    # Integrate over the projected sphere including rays crossing the axis.
    def sample(s2):
        s=math.sqrt(s2)
        theta=math.asin(s)
        incident=math.asin(s/RADIUS)
        refracted=math.asin(s/(RADIUS*ior))
        outgoing=theta-2*(incident-refracted)
        pole=outgoing+incident
        if abs(outgoing)>=math.pi/2:
            return 0.
        radius=abs(RADIUS*math.sin(pole)+(2-RADIUS*math.cos(pole))*math.tan(outgoing))
        if radius>=math.sqrt(2)*half:
            return 0.
        azimuth=1 if radius<=half else 1-4/math.pi*math.acos(half/radius)
        return azimuth*(1-fresnel(math.cos(incident),ior))**2
    step=RADIUS**2/steps
    return LE*RHO*step*math.fsum(sample(step*(i+.5)) for i in range(steps))


def chart(ior,half):
    # Tiny footprint approximates the axial point. A small ground patch
    # avoids extra light from diffuse interreflection outside the probe.
    r=RADIUS
    return dict(version=1,width=SIZE,height=SIZE,
                camera=dict(eye=[0,0,.25],forward=[0,0,-1],right=[1e-5,0,0],up=[0,1e-5,0]),
                light=dict(center=[0,0,3],u=[half,0,0],v=[0,-half,0],emission=[LE]*3),
                materials=[dict(kind="diffuse",color=[RHO]*3),dict(kind="dielectric",ior=ior,color=[1]*3)],
                meshes=[dict(vertices=[[-.05,-.05,0],[.05,-.05,0],[.05,.05,0],[-.05,.05,0]],
                             indices=[0,1,2,0,2,3]),dict(primitive="sphere")],
                instances=[dict(mesh=0,material=0),dict(mesh=1,material=1,
                           transform=[[r,0,0],[0,r,0],[0,0,r],[0,0,1]])])


def run(folder):
    for ior,half in ((1.33,.1),(1.5,.1),(1.5,.025)):
        reference=angular(ior,half,262144)
        assert abs(angular(ior,half,65536)-reference)<1e-6
        # Projected solid angle of an unobstructed on-axis square.
        q=half/math.hypot(3,half)
        clear=RHO*LE*4*q*math.atan(q)/math.pi
        print(ior,half,"axial radiance",reference,"clear",clear,"gain",reference/clear)
        source=folder/"ball.mote"
        source.write_text(json.dumps(chart(ior,half)))
        for backend in ("cpu","metal"):
            samples=[]
            for i,seed in enumerate((42,*SEEDS,42)):
                out=folder/f"{ior}-{half}-{backend}-{i}"
                subprocess.run([ROOT/"build/mote-render","render",source,"--depth","2" if not i else "3",
                                "--backend",backend,"--spp",str(SPP),"--seed",str(seed),
                                "--aovs","none","--format","raw","--output",out],check=True,stdout=subprocess.DEVNULL)
                raw=array("f",(out/"frame.rgba").read_bytes())
                assert len(raw)==SIZE*SIZE*4 and all(map(math.isfinite,raw))
                assert raw[0::4]==raw[1::4]==raw[2::4]
                if not i:
                    assert not any(raw[0::4]),"Light leak before second transmission"
                else:
                    samples.append(raw[0::4])
            assert samples.pop()==samples[0]
            measured=fmean(map(fmean,samples))
            noise=math.sqrt(fmean((a-b)**2/2 for a,b in zip(*samples[:2])))/reference
            error=abs(measured/reference-1)
            print(backend,"mean",measured,"relative error",error,"two-seed RMS",noise)
            assert error<.03


if __name__=="__main__":
    with TemporaryDirectory(dir=ROOT/"build") as tmp:
        run(Path(tmp))
