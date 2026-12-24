"""Self-contained, two-tile textile and normal-map fixture for Mote."""
import json
import math


def texture(width, height, *grids, space="linear", wrap="repeat", filtering="trilinear"):
    return dict(width=width, height=height, space=space, wrap=wrap, filter=filtering,
                tiles=[dict(number=1001+i, pixels=p) for i,p in enumerate(grids)])


def scene(n=16):
    uv = [[0,0],[2,0],[2,1],[0,1]]
    idx = [0,1,2,0,2,3]
    palette = [([.88,.73,.53],[.16,.29,.35]), ([.9,.68,.34],[.52,.17,.12])]
    colors = [[pair[((x//2)^(y//2))&1] for y in range(n) for x in range(n)] for pair in palette]
    normal = [[.5+.21*math.sin(math.tau*(x+.5)/4),.5+.1*math.cos(math.tau*(y+.5)/4),.94]
              for y in range(n) for x in range(n)]
    tex = [texture(n,n,*colors,space="srgb",wrap="udim"),texture(n,n,normal,space="raw"),
           texture(2,2,[[x,.25,.6] for x in [.3,.64,.27,.51]],space="raw")]
    tex[0].update(bias=.12,missing=[.87,0,.92])
    shape = dict(vertices=[[-2,-1,0],[2,-1,0],[2,1,0],[-2,1,0]],indices=idx,
                 uv_sets=[dict(name="st",values=[[u*.4,v*.5] for u,v in uv],indices=idx),
                          dict(name="UVMap",values=uv,indices=idx)],
                 normals=dict(values=[[-.14,0,1],[.14,0,1]],indices=[0,1,1,0,1,0]))
    return dict(version=1,width=128,height=64,
                camera=dict(eye=[0,0,4],forward=[0,0,-1],right=[.52,0,0],up=[0,.26,0]),
                light=dict(center=[-.85,1.7,2.6],u=[1,0,0],v=[0,-.8,0],emission=[8,8,8]),
                textures=tex,meshes=[shape],instances=[dict(mesh=0,material=0)],
                materials=[dict(kind="conductor",color=[.9,.9,.9],alpha=.15,
                                maps=dict(uv_set="UVMap",color=0,normal=1,strength=.8,normal_y="positive",
                                          roughness=2,roughness_channel="red"))])


if __name__ == "__main__":
    print(json.dumps(scene(),separators=(",",":")))
