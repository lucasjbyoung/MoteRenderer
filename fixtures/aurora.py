"""An original night study of light without smoke over the Alpenglow lake."""
import json
from math import cos, exp, pi, sin
import random
from wild import lake, Mesh, mul, unit


def study():
    scene = lake()
    # A dark reflective surface over the existing ripple mesh. It is
    # open, so never treat it as a closed dielectric volume.
    surface=scene["instances"][0]
    assert surface["id"]=="Lake surface"
    surface.pop("visibility")
    scene["materials"][surface["material"]]=dict(kind="conductor",color=[.33,.39,.53],alpha=.021)
    pitch, width = .182, .684
    scene["camera"].update(forward=[0,sin(pitch),-cos(pitch)],right=[width,0,0],
                           up=mul([0,cos(pitch),sin(pitch)],width*9/16))
    scene["lights"] = [dict(kind="sun",direction=unit([-.78,.41,.33]),
                            irradiance=[.38,.53,.88],angle=.09)]
    sky=[]
    for i in range(1024):
        h=max(0,cos((i+.5)*pi/1024))
        sky.append([.002+.13*exp(-h*12),.006+.16*exp(-h*7),.024+.23*exp(-h*5)])
    scene["environment"]=dict(width=1,height=len(sky),pixels=sky)
    # Pinpoints behind the curtain, seen through the volume and in the lake.
    rng=random.Random(302)
    stars=Mesh()
    for _ in range(670):
        x=rng.uniform(-580,580)
        y=rng.uniform(13,498)
        r=.11+.495*rng.random()**6
        stars.tri([x-r,y-r,-660],[x+r,y-r,-660],[x,y+r,-660])
    scene["instances"].append(dict(mesh=len(scene["meshes"]),material=len(scene["materials"]),id="Stars"))
    scene["meshes"].append(stars.record())
    scene["materials"].append(dict(kind="diffuse",color=[0,0,0],emission=[1.6,2,2.5]))

    # Two folded sheets in depth. Kelvin is an artistic colour coordinate.
    # Use zero for the unlit cells. The atmosphere itself is transparent.
    heat=[]
    for z in range(64):
        for y in range(64):
            for x in range(64):
                a=(x-31.5)/32
                t=(y+.5)/64
                u=a-.12*t
                low=.279+.092*sin(7*u)+.048*cos(15*u)
                curtain=31+11*sin(5*u+1.5)+7*cos(12*u+1)+4*sin(29*u)+7*t
                pulse=.76+.24*cos(115*u+.9*sin(u*29))
                far=12+5*cos(9*u)+3*sin(22*u)
                fall=t-low
                sharp=exp(-max(0,fall)/.23+min(0,fall)*56)
                v=sharp*exp(-((z-curtain)/2.9)**2)*pulse
                v+=.5*exp(-abs(t-.435-.08*cos(8*u))/.15-((z-far)/2)**2)
                v*=min(1,(1-t)*5,(1-abs(a))*4)
                heat.append(round(1200+min(1.17*v,1)*2560) if v>.005 else 0)
    stops=[(1200,[0,0,0]),(1500,[.003,.0005,.009]),(1880,[.007,.004,.019]),
           (2360,[.001,.043,.046]),(2850,[.001,.094,.041]),(3760,[.057,.21,.092])]
    scene["medium"]=dict(center=[0,125,-330],rotation=[-12,44,-3],size=[368,250,321],extinction=.03,albedo=0,g=0,
                         density=dict(profile="custom",resolution=[64]*3,values=[0]*64**3),
                         temperature=dict(weighting="independent",values=heat,strength=.305,
                                          colour_ramp=[dict(kelvin=k,rgb=v) for k,v in stops]))
    return scene


if __name__=="__main__":
    print(json.dumps(study(),separators=(",",":")))
