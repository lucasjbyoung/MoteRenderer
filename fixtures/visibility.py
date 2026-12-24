"""Receiver beneath a removable black sheet, viewed through a narrow cone."""
import json


def scene(sky=False,layered=False):
    doc=dict(version=1,width=32,height=32,camera=dict(eye=[0,0,.25],forward=[0,0,-1],
             right=[.00001,0,0],up=[0,.00001,0]),
             meshes=[dict(vertices=[[-1,-1,0],[1,-1,0],[1,1,0],[-1,1,0]],indices=[0,1,2,0,2,3])],
             instances=[dict(mesh=0,material=0),dict(mesh=0,material=1,
                 transform=[[64,0,0],[0,64,0],[0,0,1],[0,0,.5]])],
             materials=[dict(kind="diffuse",color=[.75]*3),dict(kind="diffuse",color=[0]*3)])
    if layered:
        doc["materials"][1]=dict(kind="open_pbr_surface",inputs=dict(base_weight=0,specular_weight=0))
    if sky:
        doc["environment"]=dict(width=1,height=1,pixels=[[1]*3])
    else:
        doc["light"]=dict(center=[0,0,1],u=[1,0,0],v=[0,-1,0],emission=[1]*3)
    return doc


if __name__=="__main__":
    print(json.dumps(scene()))
