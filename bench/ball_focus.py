"""Measure the axial caustic from a smooth ball lens and a square emitter."""
from array import array
import json
import math
from pathlib import Path
from statistics import fmean
import subprocess
from tempfile import TemporaryDirectory

from receiver_flux import ROOT, RHO, LE, SEEDS, fresnel, settings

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


def off_axis(ior,half,x,steps):
    # Aim a local polar frame from (x,0,0) at the centre of the sphere.
    # At fixed polar angle, intersect the emerging ray with z=3. With
    # u=cos(phi), the intercept is ((a*u+b), k*sin(phi)) / (c+d*u).
    distance=math.hypot(1,x)
    def ring(s2):
        s=math.sqrt(s2)
        incident=math.asin(distance*s/RADIUS)
        refracted=math.asin(distance*s/(RADIUS*ior))
        beta=math.asin(s)-2*(incident-refracted)
        v,c=math.sin(beta),math.cos(beta)
        d=x*v
        if c+abs(d)<=0:
            return 0.
        a,b=2*v+distance**2*s,-2*x*c
        k=distance*(2*v+s)
        # Clip against the x edges. The pair also enforces c+d*u >= 0.
        lo,hi=-1.,1.
        for slope,limit in ((a-half*d,half*c-b),(-a-half*d,half*c+b)):
            if slope>0:
                hi=min(hi,limit/slope)
            elif slope<0:
                lo=max(lo,limit/slope)
            elif limit<0:
                return 0.
        if lo>=hi:
            return 0.
        # Integrate cos(theta_world) / cos(theta_local) in azimuth.
        def weight(l,h):
            if l>=h:
                return 0.
            return (math.acos(l)-math.acos(h)+x*s/math.sqrt(1-s2)*
                    (math.sqrt(1-l*l)-math.sqrt(1-h*h)))/(math.pi*distance)
        # y edges exclude the interior of a quadratic's two roots.
        q=k*k+(half*d)**2
        disc=k*k*(q-(half*c)**2)
        fraction=weight(lo,hi)
        if disc>0:
            mid=-half**2*c*d/q
            delta=math.sqrt(disc)/q
            fraction-=weight(max(lo,mid-delta),min(hi,mid+delta))
        return fraction*(1-fresnel(math.cos(incident),ior))**2
    step=(RADIUS/distance)**2/steps
    return LE*RHO*step*math.fsum(ring(step*(i+.5)) for i in range(steps))


def chart(ior,half,x=0.):
    # Tiny footprint approximates the axial point. A small ground patch
    # avoids extra light from diffuse interreflection outside the probe.
    r=RADIUS
    return dict(version=1,width=SIZE,height=SIZE,
                camera=dict(eye=[x,0,.25],forward=[0,0,-1],right=[1e-5,0,0],up=[0,1e-5,0]),
                light=dict(center=[0,0,3],u=[half,0,0],v=[0,-half,0],emission=[LE]*3),
                materials=[dict(kind="diffuse",color=[RHO]*3),dict(kind="dielectric",ior=ior,color=[1]*3)],
                meshes=[dict(vertices=[[-.05,-.05,0],[.05,-.05,0],[.05,.05,0],[-.05,.05,0]],
                             indices=[0,1,2,0,2,3]),dict(primitive="sphere")],
                instances=[dict(mesh=0,material=0),dict(mesh=1,material=1,
                           transform=[[r,0,0],[0,r,0],[0,0,r],[0,0,1]])])


def run(folder,roulette):
    for ior,half,x in ((1.33,.1,0.),(1.5,.1,0.),(1.5,.025,0.),
                       (1.5,.025,.00625),(1.5,.025,.0125),(1.5,.025,.025),(1.5,.025,.04)):
        reference=off_axis(ior,half,x,262144)
        assert abs(off_axis(ior,half,x,65536)-reference)<2e-6
        if x==0:
            assert abs(reference-angular(ior,half,262144))<1e-10
            q=half/math.hypot(3,half)
            clear=RHO*LE*4*q*math.atan(q)/math.pi
            print("axial clear",clear,"gain",reference/clear)
        print(ior,half,"offset",x,"radiance",reference)
        source=folder/"ball.mote"
        source.write_text(json.dumps(chart(ior,half,x)))
        for backend in ("cpu","metal"):
            samples=[]
            for i,seed in enumerate((42,*SEEDS,42)):
                out=folder/f"{ior}-{half}-{x}-{backend}-{i}"
                subprocess.run([ROOT/"build/mote-render","render",source,"--depth","2" if not i else "3",
                                "--backend",backend,"--roulette",str(roulette),"--spp",str(SPP),"--seed",str(seed),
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
            # A surviving sample contributes LE*RHO/survival, otherwise zero.
            survival=RHO if roulette==3 else 1.
            predicted=math.sqrt((LE*RHO/survival/reference-1)/SPP)
            print("predicted RMS",predicted)
            assert abs(noise/predicted-1)<.12
            assert error<6*predicted/math.sqrt(SIZE*SIZE*len(samples))+2e-6/reference


if __name__=="__main__":
    with TemporaryDirectory(dir=ROOT/"build") as tmp:
        run(Path(tmp),settings().roulette)
