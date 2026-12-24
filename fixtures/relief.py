"""Tabletop medallion study. Bind relief.mtlx to slot 1 for the wave surface."""
import json
import math


def scene(levels=7):
    ix=[0,1,2,0,2,3]
    # Turn the panel away from a frontal view to expose the displaced edge.
    c,s=math.cos(.54),math.sin(.54)
    rise=.54
    f=math.sqrt(1-rise**2)
    return dict(version=1,width=480,height=320,
        camera=dict(eye=[0,.18+5*rise,5*f],forward=[0,-rise,-f],right=[.525,0,0],up=[0,.35*f,-.35*rise]),
        lights=[
            dict(center=[-2.2,2.65,-1.5],u=[.68,0,0],v=[0,0,1.7],emission=[12,10,8]),
            dict(center=[3.18,1.5,-.6],u=[.14,0,0],v=[0,0,2.1],emission=[13,19,25]),
            dict(center=[-.3,3.8,2.9],u=[1.4,0,0],v=[0,0,.45],emission=[3,3.2,3.6])],
        environment=dict(width=1,height=1,pixels=[[.14,.18,.22]]),
        materials=[dict(kind="diffuse",color=[.058,.073,.094]),dict(kind="diffuse",color=[.75,.48,.2])],
        meshes=[dict(vertices=[[-36,0,36],[36,0,36],[36,0,-36],[-36,0,-36]],indices=ix),
                dict(vertices=[[-1.48,0,1.48],[1.48,0,1.48],[1.48,0,-1.48],[-1.48,0,-1.48]],indices=ix,
                     uv_sets=[dict(name="st",values=[[0,0],[1,0],[1,1],[0,1]],indices=ix)],
                     refinement=dict(levels=levels,max_displacement=.1))],
        instances=[dict(mesh=0,material=0),dict(mesh=1,material=1,
                       transform=[[c,0,-s],[0,1,0],[s,0,c],[.01,.081,-.56]])])


def reference_depths(n):
    # Independent pinhole intersections with the continuous cosine height
    # field. On this frustum the absolute height derivative along a ray is
    # bounded by .08*57*sqrt(2)*.26/2.96 < 1, so each root is unique.
    for y in range(n):
        for x in range(n):
            slope=.26*math.hypot((2*x+1)/n-1,(2*y+1)/n-1)
            lo,hi=4.92,5.08
            for _ in range(48):
                z=(lo+hi)/2
                if z+.08*math.cos(57*slope*z/2.96)<5:
                    lo=z
                else:
                    hi=z
            yield (lo+hi)/2


def grid(level):
    # Author more base faces above seven effective splits without increasing
    # the per-mesh safety limit. The UV domain and diagonal remain identical.
    split=1<<max(0,level-7)
    uv=[[x/split,y/split] for y in range(split+1) for x in range(split+1)]
    idx=[]
    for y in range(split):
        for x in range(split):
            a=x+y*(split+1)
            idx.extend([a,a+1,a+split+2,a,a+split+2,a+split+1])
    return uv,idx


def depth_scene(material,n,level):
    uv,idx=grid(level)
    mesh=dict(vertices=[[2.96*(u-.5),2.96*(v-.5),0] for u,v in uv],indices=idx,
              refinement=dict(levels=min(7,level),max_displacement=.1),
              uv_sets=[dict(name="st",indices=idx,values=uv)])
    doc=dict(version=1,width=n,height=n,camera=dict(eye=[0,0,5],forward=[0,0,-1],right=[.26,0,0],up=[0,.26,0]),
             materials=[material],meshes=[mesh],instances=[dict(mesh=0,material=0)],
             environment=dict(width=1,height=1,pixels=[[.1]*3]))
    return doc


if __name__=="__main__":
    print(json.dumps(scene(),separators=(",",":")))
