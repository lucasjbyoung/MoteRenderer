"""Generate the original Knot sculpture as a static Z-up 3D Studio model."""
from math import sin, cos, hypot, tau
from pathlib import Path
from struct import pack
import sys

from fold import chunk, name


def unit(p):
    return tuple(x/hypot(*p) for x in p)


def cross(a, b):
    x,y,z = a
    u,v,w = b
    return y*w-z*v, z*u-x*w, x*v-y*u


def material(label, rgb):
    return chunk(0xafff, chunk(0xa000, name(label)), chunk(0xa020, chunk(0x11, bytes(rgb))))


def mesh(label, points, triangles, assignments, masks):
    groups = {}
    for i, mat in enumerate(assignments):
        groups.setdefault(mat, []).append(i)
    vertices = chunk(0x4110, pack("<H", len(points)), *(pack("<3f", *p) for p in points))
    faces = chunk(0x4120, pack("<H", len(triangles)), *(pack("<4H", *t, 7) for t in triangles),
                  *(chunk(0x4130, name(key), pack("<H"+"H"*len(ix), len(ix), *ix)) for key, ix in groups.items()),
                  chunk(0x4150, pack("<"+"I"*len(masks), *masks)))
    return chunk(0x4000, name(label), chunk(0x4100, vertices, faces))


def trefoil():
    # Parallel stripes follow the full length of a closed, indexed tube.
    points, faces, materials = [], [], []
    length, sides = 192, 32
    for i in range(length):
        a = tau*i/length
        centre = (sin(a)+2*sin(2*a), -.9*sin(3*a), cos(a)-2*cos(2*a))
        t = unit((cos(a)+4*cos(2*a), -2.7*cos(3*a), -sin(a)+4*sin(2*a)))
        u = unit(cross((0,1,0), t))
        v = cross(t, u)
        for j in range(sides):
            b = tau*j/sides
            x,y,z = (c+.48*(cos(b)*p+sin(b)*q) for c,p,q in zip(centre,u,v))
            points.append((.8*x-.6*y,.6*x+.8*y,z))
            k = (i+1)%length
            n = (j+1)%sides
            p,q,r,s = i*sides+j,i*sides+n,k*sides+n,k*sides+j
            faces.extend([(p,q,r),(p,r,s)])
            materials.extend(["Flax" if j%16 in (1,3,4) else "Vermilion"]*2)
    return mesh("Weave",points,faces,materials,[1]*len(faces)), min(p[2] for p in points)


def pedestal(top):
    points, faces, materials, masks = [(0,0,top-.5),(0,0,top)], [], [], []
    steps = 96
    for i in range(steps):
        angle = i*tau/steps
        for r,h in [(1.6,-.5),(1.7,-.4),(1.7,-.14),(1.7,-.09),(1.61,0)]:
            points.append((r*cos(angle),r*sin(angle),top+h))
        p,q = i*5+2, (i+1)%steps*5+2
        faces.extend([(0,q,p),(1,p+4,q+4)])
        materials.extend(["Ink"]*2)
        masks.extend([0,0])
        for j in range(4):
            faces.extend([(p+j,q+j,q+j+1),(p+j,q+j+1,p+j+1)])
            materials.extend(["Flax" if j == 2 else "Ink"]*2)
            masks.extend([1]*2)
    return mesh("Pedestal",points,faces,materials,masks)


def write(directory):
    directory = Path(directory)
    directory.mkdir(exist_ok=True,parents=True)
    knot,base = trefoil()
    editor = chunk(0x3d3d,chunk(0x0100,pack("<f",.1)),
                   material("Vermilion",(234,66,26)),material("Flax",(255,219,145)),material("Ink",(48,55,82)),
                   knot,pedestal(base))
    (directory/"Knot.3ds").write_bytes(chunk(0x4d4d,chunk(2,pack("<I",3)),editor))


if __name__ == "__main__":
    write(sys.argv[1])
