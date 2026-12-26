"""Generate the same fluted vessel as Y-up PLY in metres and Z-up STL in mm."""
import math
from pathlib import Path
import struct
import sys


def generate(folder):
    folder.mkdir(parents=True,exist_ok=True)
    points,faces=[],[]
    sides=96
    def add(x,y,z):
        # Quantise once in STL's source frame. Both encodings then describe
        # identical vertices after conversion, including at the pole seams.
        points.append(struct.unpack("<3f",struct.pack("<3f",x,y,z)))
    def ring(height,radius,rib):
        first=len(points)
        for j in range(sides):
            a=math.tau*j/sides
            r=radius+rib*math.cos(12*a-14*height/120)
            add(r*math.cos(a),r*math.sin(a),height)
        if first:
            for j in range(sides):
                a,b=first+j,first+(j+1)%sides
                faces.extend([(a-sides,b-sides,b),(a-sides,b,a)])
    ring(0,23,0)
    ring(0,25,0)
    ring(1,26,.2)
    for i in range(1,49):
        t=i/48
        radius=26+12*math.sin(math.pi*t)**1.1+7*math.sin(math.tau*t)-4*t
        ring(1+116*t,radius,2.8*math.sin(math.pi*t)**.75)
    ring(119,22,0)
    ring(120,21,0)
    ring(120,19,0)
    ring(119,18,0)
    for i in range(24,-1,-1):
        t=i/24
        ring(5+112*t,21+12*math.sin(math.pi*t)**1.1+7*math.sin(math.tau*t)-3*t,0)
    last=len(points)-sides
    add(0,0,0)
    add(0,0,5)
    for i in range(sides):
        j=(i+1)%sides
        faces.extend([(len(points)-2,j,i),(len(points)-1,last+i,last+j)])
    with (folder/"Spiral.ply").open("wb") as out:
        out.write(("ply\nformat binary_little_endian 1.0\ncomment Mote Spiral, metres, Y up\n"
                   f"element vertex {len(points)}\nproperty double x\nproperty double y\nproperty double z\n"
                   f"element face {len(faces)}\nproperty list uchar int vertex_indices\nend_header\n").encode())
        for x,y,z in points:
            out.write(struct.pack("<3d",x*.001,z*.001,-y*.001))
        for face in faces:
            out.write(struct.pack("<B3i",3,*face))
    with (folder/"Spiral.stl").open("wb") as out:
        out.write(struct.pack("<80sI",b"Mote Spiral, millimetres, Z up",len(faces)))
        for i,j,k in faces:
            a,b,c=points[i],points[j],points[k]
            x,y,z=(b[n]-a[n] for n in range(3))
            u,v,w=(c[n]-a[n] for n in range(3))
            normal=(y*w-z*v,z*u-x*w,x*v-y*u)
            length=math.hypot(*normal)
            out.write(struct.pack("<12fH",*(n/length for n in normal),*a,*b,*c,0))
    return len(points),len(faces)


if __name__=="__main__":
    print("Spiral points and triangles",*generate(Path(sys.argv[1])))
