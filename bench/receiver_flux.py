"""Finite-source flux on a square diffuse receiver, with zero to two glass events."""
from array import array
import json
import math
from pathlib import Path
from statistics import fmean
import subprocess
from tempfile import TemporaryDirectory

ROOT=Path(__file__).resolve().parents[1]
HEIGHT,WIDTH,RHO,LE=2.,1.5,.75,4.
SEEDS=(42,314,2718,1729)
SIZE,SPP=32,1024


def fresnel(c,n):
    # Unpolarised power from air to a lossless medium of index n.
    k=math.sqrt(n*n-1+c*c)
    return .5*(((c-k)/(c+k))**2+((n*n*c-k)/(n*n*c+k))**2)


def response(x,y,mode):
    # Weight per unit source area at a particular source-receiver offset.
    h=HEIGHT
    if mode=="slab":
        # t is tan(theta) in air. In glass replace t by t/q using Snell.
        # Invert lateral displacement r(t) to convert cos(theta) dOmega
        # into a density with respect to r dr dphi on the emitter.
        n,d=1.5,.5
        r=math.hypot(x,y)
        t=r/h
        for _ in range(6):
            q=math.sqrt(n*n+(n*n-1)*t*t)
            slope=h-d+d*n*n/q**3
            t-=(t*(h-d+d/q)-r)/slope
        assert abs(t*(h-d+d/q)-r)<1e-12
        transmission=1-fresnel(1/math.sqrt(1+t*t),n)
        return transmission**2/((h-d+d/q)*slope*(1+t*t)**2)
    if mode=="reflection":
        # Reflect the emitter across x=1. The plane is vertical.
        x+=2
    length2=x*x+y*y+h*h
    weight=fresnel(x/math.sqrt(length2),3.) if mode=="reflection" else 1.
    return weight*h*h/length2**2


def quadrature(mode,n):
    # Convolving the unit receiver and 1.5 m emitter in each dimension
    # reduces four area integrals to two. Split at both trapezoid corners.
    nodes=[]
    reach=(WIDTH+1)/2
    for a,b in ((-reach,1-reach),(1-reach,reach-1),(reach-1,reach)):
        for i in range(2*n+1):
            x=a+(b-a)*i/(2*n)
            simpson=1 if i in (0,2*n) else 4 if i%2 else 2
            nodes.append((x,min(1,reach-abs(x))*simpson*(b-a)/(6*n)))
    return RHO*LE*math.fsum(wx*wy*response(x,y,mode) for x,wx in nodes for y,wy in nodes)


def box(lo,hi):
    v=[[p[i] for i,p in enumerate(axes)] for axes in
       ((lo,lo,lo),(hi,lo,lo),(hi,hi,lo),(lo,hi,lo),
        (lo,lo,hi),(hi,lo,hi),(hi,hi,hi),(lo,hi,hi))]
    faces=((3,2,1,0),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7))
    return dict(vertices=v,indices=[j for a,b,c,d in faces for j in (a,b,c,a,c,d)])


def scene(mode):
    # Pinhole at z=.5 maps the frame uniformly to the unit square.
    doc=dict(version=1,width=SIZE,height=SIZE,
             camera=dict(eye=[0,0,.5],forward=[0,0,-1],right=[1,0,0],up=[0,1,0]),
             light=dict(center=[0,0,HEIGHT],u=[WIDTH/2,0,0],v=[0,-WIDTH/2,0],emission=[LE]*3),
             materials=[dict(kind="diffuse",color=[RHO]*3)],instances=[dict(mesh=0,material=0)],
             meshes=[dict(vertices=[[-1,-1,0],[1,-1,0],[1,1,0],[-1,1,0]],indices=[0,1,2,0,2,3])])
    if mode!="direct":
        mirror=mode=="reflection"
        doc["materials"].append(dict(kind="dielectric",color=[1]*3,ior=3 if mirror else 1.5))
        doc["meshes"].append(box([1,-3,-1],[1.5,3,3]) if mirror else box([-4,-4,.75],[4,4,1.25]))
        doc["instances"].append(dict(mesh=1,material=1))
    return doc


def run(folder):
    direct=quadrature("direct",32)
    for depth,mode in enumerate(("direct","reflection","slab"),1):
        target=quadrature(mode,32)
        assert abs(target-quadrature(mode,16))<1e-7
        source=folder/(mode+".mote")
        source.write_text(json.dumps(scene(mode)))
        for backend in ("cpu","metal"):
            films=[]
            for i,seed in enumerate((*SEEDS,SEEDS[0])):
                out=folder/f"{mode}-{backend}-{i}"
                subprocess.run([ROOT/"build/mote-render","render",source,"--depth",str(depth),"--backend",backend,
                                "--seed",str(seed),"--spp",str(SPP),"--aovs","none","--format","raw","--output",out],
                               check=True,stdout=subprocess.DEVNULL)
                raw=array("f",(out/"frame.rgba").read_bytes())
                assert len(raw)==SIZE*SIZE*4 and all(map(math.isfinite,raw))
                assert raw[0::4]==raw[1::4]==raw[2::4]
                films.append(raw[0::4])
            assert films.pop()==films[0]
            # A Lambertian exitant flux is pi times radiance times area.
            total=math.pi*fmean(map(fmean,films))
            reference=target+(direct if mode=="reflection" else 0)
            error=abs(total-reference)/target
            noise=math.sqrt(fmean((a-b)**2/2 for a,b in zip(*films[:2])))/fmean(films[0])
            print(mode,backend,"expected contribution",target,"observed",total-(reference-target),
                  "relative error",error,"two-seed relative RMS",noise)
            assert error<(.03 if mode=="reflection" else .01)


if __name__=="__main__":
    with TemporaryDirectory(dir=ROOT/"build") as tmp:
        run(Path(tmp))
