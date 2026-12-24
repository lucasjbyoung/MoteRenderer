"""One closed glass slab. See tests/pbr_cases.py for the depth-limited analytic reference."""
import json
import math


def scene(thickness=.25):
    mesh=dict(vertices=[[x,y,z] for z in (-1,1) for x,y in ((-1,-1),(1,-1),(1,1),(-1,1))],
              indices=[0,2,1,0,3,2,4,5,6,4,6,7,0,4,7,0,7,3,1,2,6,1,6,5,3,7,6,3,6,2,0,1,5,0,5,4])
    material=dict(kind="open_pbr_surface",inputs=dict(transmission_weight=1,specular_roughness=0,
                  specular_ior=1.5,transmission_depth=.25,transmission_color=[math.exp(-1),math.exp(-.5),1]))
    return dict(version=1,width=32,height=32,
                camera=dict(eye=[0,0,1],forward=[0,0,-1],right=[.00001,0,0],up=[0,.00001,0]),
                light=dict(center=[0,0,-1],u=[1,0,0],v=[0,1,0],emission=[1,1,1]),
                materials=[material],meshes=[mesh],
                instances=[dict(mesh=0,material=0,transform=[[1,0,0],[0,1,0],[0,0,thickness/2],[0,0,0]])])


if __name__=="__main__":
    print(json.dumps(scene(),separators=(",",":")))
