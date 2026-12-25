"""One triangle centred on each pixel ray, with instances in reverse order."""
import json
import sys


def scene(width,height):
    meshes = []
    for row in range(height):
        for col in range(width):
            x,y = col + .5 - width/2, height/2 - row - .5
            vertices = [[x-.45,y-.4,0],[x+.45,y-.4,0],[x,y+.45,0]]
            meshes.append(dict(vertices=vertices,indices=[0,1,2]))
    return dict(version=1,width=width,height=height,
                camera=dict(eye=[0,0,1],forward=[0,0,-1],right=[width/2,0,0],up=[0,height/2,0]),
                light=dict(center=[0,0,3],u=[1,0,0],v=[0,-1,0],emission=[8]*3),
                materials=[dict(kind="diffuse",color=[.6,.4,.2])],
                meshes=meshes,instances=[dict(mesh=i,material=0) for i in reversed(range(len(meshes)))])


if __name__=="__main__":
    json.dump(scene(32,32),sys.stdout)
