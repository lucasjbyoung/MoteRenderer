"""Write the original static ASCII FBX used in the standalone import guide."""
import math
from pathlib import Path
import sys


def arcade():
    records, links = [], []

    def record(kind, name, value, details="", parent=0):
        number=len(records)+1
        records.append(f'    {kind}: {number}, "{kind}::{name}", "{value}" {{\n{details}\n    }}')
        links.append(f'    C: "OO",{number},{parent}')
        return number

    def properties(rows):
        return '        Properties70: {\n'+'\n'.join('            P: '+row for row in rows)+'\n        }'

    def mesh(name, color, points, faces):
        def array(field, seq):
            return f'        {field}: *{len(seq)} {{ a: '+','.join(f'{v:.7g}' for v in seq)+' }'
        model=record("Model",name,"Mesh")
        vertices=array("Vertices",[v for p in points for v in p])
        corners=array("PolygonVertexIndex",[v for face in faces for v in (*face[:-1],-1-face[-1])])
        record("Geometry",name,"Mesh",vertices+'\n'+corners,model)
        rgb=','.join(map(str,color))
        record("Material",name,"",properties([f'"DiffuseColor", "Color", "", "A",{rgb}']),model)

    def prism(name, color, path, z, depth):
        n=len(path)
        mesh(name,color,[(x,y,w) for w in (z,z-depth) for x,y in path],
             [list(range(n)),list(reversed(range(n,2*n)))]+
             [(i,i+n,(i+1)%n+n,(i+1)%n) for i in range(n)])

    def slab(name, color, x, y, w, h, z, d):
        prism(name,color,[(x,y),(x+w,y),(x+w,y+h),(x,y+h)],z,d)

    floor=(.67,.55,.40)
    slab("Courtyard",floor,-9,-1.6,18,.24,5,14)
    slab("Backdrop",(.12,.24,.31),-7,-2,14,6,-3,.25)
    for i,(x,y,r,z,color) in enumerate(((-1.48,.16,1.28,-.5,(.73,.28,.12)),
                                       (.24,.46,1.54,-.88,(.88,.61,.3)),
                                       (1.64,-.13,1.11,.24,(.04,.28,.31)))):
        def curve(radius):
            return [(x+radius*math.cos(math.pi*j/36),y+radius*math.sin(math.pi*j/36)) for j in range(37)]
        path=[(x+r,-1.36),*curve(r),(x-r,-1.36),(x-r+.34,-1.36),
              *reversed(curve(r-.34)),(x+r-.34,-1.36)]
        prism("Arch"+str(i),color,path,z,.48)
    for i in range(4):
        slab("Step"+str(i),floor,-1.36+i*.15,-1.36+i*.16,1.6-i*.18,.16,1.7-i*.21,2.3-i*.21)
    points=[(-.30,.01,1.0),(-.30,-.72,1.0)]
    def ring(i,j):
        return 2+(i-1)*48+j%48
    faces=[]
    for i in range(1,24):
        h=math.pi*i/24
        for j in range(48):
            a=math.pi*j/24
            points.append((-.30+.365*math.sin(h)*math.cos(a),-.355+.365*math.cos(h),1.0+.365*math.sin(h)*math.sin(a)))
            if i==1:
                faces.append((0,ring(i,j+1),ring(i,j)))
            else:
                faces.append((ring(i-1,j),ring(i-1,j+1),ring(i,j+1),ring(i,j)))
            if i==23:
                faces.append((1,ring(i,j),ring(i,j+1)))
    mesh("Ochre",(.96,.20,.045),points,faces)
    slab("Volume proxy",(.5,.5,.5),-12,-12,24,24,12,24)
    view=record("Model","Courtyard","Camera",properties([
        '"Lcl Translation", "Lcl Translation", "", "A",0,.15,6.35',
        '"Lcl Rotation", "Lcl Rotation", "", "A",0,90,0']))
    record("NodeAttribute","Lens","Camera",properties([
        '"FieldOfView", "double", "Number", "",36',
        '"AspectWidth", "double", "Number", "",640',
        '"AspectHeight", "double", "Number", "",400']),view)
    return '\n'.join(['; FBX 7.4.0 project file','FBXHeaderExtension: {','    FBXVersion: 7400','}',
                      'GlobalSettings: {',properties(['"UnitScaleFactor", "double", "Number", "",100']),
                      '}','Objects: {',*records,'}','Connections: {',*links,'}',''])


if __name__=="__main__":
    Path(sys.argv[1]).write_text(arcade())
