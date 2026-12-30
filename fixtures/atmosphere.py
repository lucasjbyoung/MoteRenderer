"""A pair of faceted glass bottles surrounded by mist. Metres, Y up."""
import json
from math import cos, sin, tau


def lathe(profile, count=64, phase=0, caps=True):
    """Increasing height, alternating bevels. Cap using existing vertices."""
    points = []
    triangles = []
    for ring, (y,r) in enumerate(profile):
        offset = len(points)
        for i in range(count):
            angle = tau*i/count + phase
            points.append([round(r*cos(angle),7),y,round(r*sin(angle),7)])
            if ring:
                a,b = offset+i,offset+(i+1)%count
                triangles += [a-count,a,b, a-count,b,b-count]
    if caps:
        for i in range(1,count-1):
            triangles += [0,i,i+1, offset,offset+i+1,offset+i]
    return dict(vertices=points,indices=triangles)


def scene():
    meshes, objects = [], []
    materials = [
        dict(kind="dielectric",color=[1]*3,ior=1.52,absorption=[.07,.025,.05]),
        dict(kind="dielectric",color=[1]*3,ior=1.36,absorption=[3.4,.74,.58]),
        dict(kind="dielectric",color=[1]*3,ior=1.41,absorption=[.21,1.9,4.1]),
        dict(kind="conductor",color=[.94,.58,.235],alpha=.17),
        dict(kind="conductor",color=[.064,.086,.099],alpha=.18),
        dict(kind="diffuse",color=[.025,.073,.082]),
        dict(kind="diffuse",color=[.88,.5,.12],emission=[3.6,1.46,.36]),
    ]

    def mesh(shape):
        meshes.append(shape)
        return len(meshes)-1

    def place(name,index,material,x,y,z,r=1,h=1,angle=0):
        a,b = r*cos(angle),r*sin(angle)
        objects.append(dict(id=name,mesh=index,material=material,
                            transform=[[a,0,b],[0,h,0],[-b,0,a],[x,y,z]]))

    facet = mesh(lathe([(-1,1),(1,1)],8,tau/16))
    disk = mesh(lathe([(-1,.975),(-.88,1),(.88,1),(1,.975)]))
    reed = mesh(lathe([(-1,1),(1,1)],12))
    cylinder = mesh(lathe([(-1,1),(1,1)]))
    # The two pairs account for 112 of the 128 permitted glass triangles.
    for label,x,z,y,r,h,angle,tint in [
        ("Lagoon",-.56,-.21,.225,.594,1.43,.23,1),
        ("Amber",.58,.31,.115,.444,.925,-.126,2)
    ]:
        def part(name,index,material,radius,base,height):
            place(label+" "+name,index,material,x,base+height/2,z,radius,height/2,angle)
        part("base",disk,4,r*1.34,0,y-.01)
        part("rim",cylinder,3,r*1.335,y-.041,.012)
        part("foot",disk,3,r*.94,y-.01,.01)
        part("crystal",facet,0,r,y,h)
        part("tint",facet,tint,r*.886,y+.079,h-.18)
        top = y+h
        part("seal",disk,3,r*.51,top,.06)
        part("collar",disk,4,r*.36,top+.06,.125)
        part("inlay",cylinder,3,r*.367,top+.091,.019)
        part("stopper",disk,3,r*.605,top+.185,.344)
        part("lacquer",disk,4,r*.53,top+.529,.018)
        part("stud",disk,3,r*.18,top+.547,.015)
        for i in range(64):
            t=tau*i/64
            place(f"{label} flute {i+1}",reed,3,x+r*.6*cos(t),top+.357,z+r*.6*sin(t),.012,.146)
        # A raised enamel seal aligned to the front facet.
        c,s = cos(angle),sin(angle)
        def seal(name,mat,offset,size,length):
            distance=r*cos(tau/16)+offset
            objects.append(dict(id=f"{label} {name}",mesh=disk,material=mat,
                transform=[[size*c,0,size*s],[-length*s,0,length*c],
                           [0,-size,0],
                           [x-s*distance,y+.52*h,z+c*distance]]))
        seal("border",3,.006,r*.327,.005)
        seal("enamel",4,.012,r*.302,.003)
        seal("moon",3,.016,r*.086,.002)
        for i in range(16):
            t=tau*i/16
            a,b=cos(t),sin(t)
            length=(.079 if i%2==0 else .043)*r
            objects.append(dict(id=f"{label} sunbeam {i+1}",mesh=reed,material=3,
                transform=[[-s*.005,0,c*.005],[length*c*a,length*b,length*s*a],
                           [-c*b*.005,a*.005,-s*b*.005],
                           [x+c*a*.191*r-s*(cos(tau/16)*r+.018),y+.52*h+b*.191*r,
                            z+s*a*.191*r+c*(cos(tau/16)*r+.018)]]))
    objects.append(dict(id="Cove",mesh=cylinder,material=4,
                        transform=[[4,0,0],[0,.135,0],[0,0,.073],[0,-.051,-1.69]]))
    place("Step",cylinder,4,0,-.093,0,1.72,.092)
    place("Floor",cylinder,4,0,-.236,0,15,.05)
    # Concentric brass hoops, turned into the image plane.
    for i,radius in enumerate((1.41,1.51,1.55,1.94,2.04,2.08,2.46)):
        thickness=.025 if i%3==0 else .009
        profile=[(round(thickness*sin(j*tau/8),7),radius+thickness*cos(j*tau/8)) for j in range(9)]
        ring=lathe(profile,128,caps=False)
        objects.append(dict(id=f"Arc {i+1}",mesh=mesh(ring),material=6 if i in (1,5) else 3,
                            transform=[[1,0,0],[0,0,-1],[0,1,0],[0,.7,-1.58]]))
    for i in range(81):
        x=(i-40)*.122
        place(f"Screen {i+1}",reed,5,x,2,-2.36,.081,2.05)
    return dict(version=1,width=640,height=400,
                camera=dict(eye=[0,1.81,6.76],forward=[0,-.10934048,-.99400436],
                            right=[.363,0,0],up=[0,.225515,-.024806]),
                medium=dict(extinction=.042,albedo=.42,g=.22),
                lights=[
                    dict(center=[-2.82,1.6,1.45],u=[0,0,-.34],v=[0,1.53,0],emission=[11,8.6,6]),
                    dict(center=[2.84,1.36,-.48],u=[0,0,.26],v=[0,1.33,0],emission=[18,9,4.7]),
                    dict(center=[-.33,3.29,.58],u=[1.46,0,0],v=[0,0,.51],emission=[8.8,9,10]),
                    dict(center=[-.7,-.12,-2.04],u=[1.55,0,0],v=[0,0,-.23],emission=[9,35,48]),
                    dict(center=[2.7,1.25,7.46],u=[.41,0,0],v=[0,-1.28,0],emission=[2.7,2.1,1.3]),
                ],materials=materials,meshes=meshes,instances=objects)


if __name__ == "__main__":
    print(json.dumps(scene(),separators=(",",":")))
