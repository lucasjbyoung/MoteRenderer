"""Generate a decorated variant of the original Atelier fixture. No external artwork."""
import json
from math import atan2, cos, sin, tau, sqrt
from pathlib import Path
import subprocess
import sys


def stripe(u, v):
    # Two adjacent tiles in a repeating angular pattern. Thin rings and
    # interleaved scallops expose seams, filtering and minification.
    cream, navy = [.91,.83,.66], [.065,.16,.28]
    brass, cyan = [.88,.57,.21], [.11,.46,.49]
    if v<.066 or v>.94 or .67<v<.72:
        return brass if abs((v*85)%1-.5)<.12 else navy
    if .1<v<.14 or .59<v<.64 or .83<v<.88:
        return brass if cos(tau*u*36)+cos(tau*v*24)>.4 else navy
    if .15<v<.58:
        x,y=u*12,v*13
        t=y-.38*cos(tau*x)
        d=t%1
        if d<.085:
            return brass
        if d<.185 or d>.92:
            return navy
        return cyan if int(t)%2 else cream
    return cream if v<.75 else cyan


def decorate(doc):
    w,h=256,256
    tiles=[]
    for tile in range(2):
        pixels=[stripe(tile+(x+.5)/w,(y+.5)/h) for y in range(h) for x in range(w)]
        tiles.append(dict(number=1001+tile,pixels=pixels))
    doc["textures"]=[dict(width=w,height=h,tiles=tiles,space="srgb",wrap="udim")]
    doc["materials"][4].update(color=[1]*3,maps={"color":0})
    mesh=doc["meshes"][2]
    coords=[[(atan2(z,x)/tau)%1*2,y/2.34] for x,y,z in mesh["vertices"]]
    values,indices=[],[]
    ids=mesh["indices"]
    for i in range(0,len(ids),3):
        uv=[coords[j] for j in ids[i:i+3]]
        seam=max(a for a,_ in uv)-min(a for a,_ in uv)>1
        for a,b in uv:
            values.append([round(a+2 if seam and a<1 else a,7),round(b,7)])
            indices.append(len(indices))
    mesh["uv_sets"]=[dict(name="st",values=values,indices=indices)]
    globe=doc["meshes"][4]
    offset=sin(tau*37/160)
    globe["normals"]=dict(values=[[x,y-offset,z] for x,y,z in globe["vertices"]],indices=globe["indices"])
    return doc


if __name__=="__main__":
    base=subprocess.check_output([sys.executable,Path(__file__).with_name("atelier.py"),"--tinted"])
    print(json.dumps(decorate(json.loads(base)),separators=(",",":")))
