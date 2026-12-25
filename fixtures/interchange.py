"""Original models for OBJ, glTF and GLB interchange. No external assets."""
from base64 import b64encode
import json
from math import cos, sin, pi, tau
from pathlib import Path
from struct import pack
import sys

from fold import png


def glb(doc, binary):
    def chunk(tag, data, pad):
        data += pad * (-len(data) % 4)
        return pack("<I4s",len(data),tag)+data
    parts = chunk(b"JSON",json.dumps(doc).encode(),b" ") + chunk(b"BIN\0",binary,b"\0")
    return pack("<4sII",b"glTF",2,len(parts)+12)+parts


def uri(mime, data):
    return "data:"+mime+";base64,"+b64encode(data).decode()


def card(folder):
    """Pair of cards, interleaved float coordinates, normalized UVs and shared mesh."""
    (folder/"maps").mkdir(parents=True,exist_ok=True)
    color = png([[255,0,0, 0,255,0],[0,0,255, 255,255,255]])
    mr = png([[0,64,255]*2]*2)
    (folder/"maps/grid A.png").write_bytes(color)
    (folder/"maps/info.png").write_bytes(mr)
    (folder/"maps/card.mtl").write_text('newmtl Print\nKd 0.8 0.6 0.4\nmap_Kd -clamp on "grid A.png"\n')
    (folder/"Paper.obj").write_text("""mtllib maps/card.mtl
o Paper
v -1 -0.5 0
v 0 -0.5 0
v 0 0.5 0
v -1 0.5 0
vt 0 1
vt 1 1
vt 1 0
vt 0 0
vn 0 0 1
usemtl Print
s 1
f -4/4/1 -3/3/1 -2/2/1 -1/1/1
o PaperRight
v 0.25 -0.5 0
v 1.25 -0.5 0
v 1.25 0.5 0
v 0.25 0.5 0
f 5/4/1 6/3/1 7/2/1 8/1/1
""")
    data = b"".join(pack("<3f3fBBxx",x,y,0,0,0,1,x*255,(1-y)*255)
                    for x,y in [(0,0),(1,0),(1,1),(0,1)]) + pack("<6H",0,1,2,0,2,3)
    (folder/"cards.bin").write_bytes(data)
    doc = dict(asset={"version":"2.0"},scene=0,scenes=[dict(nodes=[0,3])],
        nodes=[dict(translation=[-1,-.5,0],children=[1,2]),dict(mesh=0,name="Left"),
               dict(mesh=0,name="Right",matrix=[1,0,0,0,0,1,0,0,0,0,1,0,1.25,0,0,1]),
               dict(camera=0,translation=[.125,0,3],rotation=[0,0,0,1])],
        cameras=[dict(name="Product",type="perspective",perspective=dict(yfov=.54,aspectRatio=1.5,znear=.01))],
        buffers=[dict(uri="cards.bin",byteLength=len(data))],
        bufferViews=[dict(buffer=0,byteLength=112,byteStride=28,target=34962),
                     dict(buffer=0,byteOffset=112,byteLength=12,target=34963)],
        accessors=[dict(bufferView=0,componentType=5126,count=4,type="VEC3",min=[0,0,0],max=[1,1,0]),
                   dict(bufferView=0,byteOffset=12,componentType=5126,count=4,type="VEC3"),
                   dict(bufferView=0,byteOffset=24,componentType=5121,normalized=True,count=4,type="VEC2"),
                   dict(bufferView=1,componentType=5123,count=6,type="SCALAR")],
        images=[dict(uri="maps/grid%20A.png"),dict(uri="maps/info.png")],
        samplers=[dict(wrapS=33071,wrapT=33071)],
        textures=[dict(sampler=0,source=i) for i in (0,1)],
        materials=[dict(name="Print",doubleSided=True,pbrMetallicRoughness=dict(
            baseColorFactor=[.8,.6,.4,1],baseColorTexture=dict(index=0),
            metallicFactor=.75,roughnessFactor=.8,metallicRoughnessTexture=dict(index=1)))],
        meshes=[dict(primitives=[dict(attributes=dict(POSITION=0,NORMAL=1,TEXCOORD_0=2),indices=3,material=0)])])
    # A skipped orthographic view, a shared lens at a second pose under
    # a scaled parent, and a finite perspective frustum around the cards.
    doc["cameras"].extend([dict(type="orthographic",orthographic=dict(xmag=1,ymag=1,znear=0,zfar=10)),
                           dict(type="perspective",perspective=dict(yfov=.6,znear=.5,zfar=2.25))])
    doc["scenes"][0]["nodes"].extend([4,5,7])
    doc["nodes"].extend([dict(camera=1),dict(translation=[.25,0,1],scale=[2,2,2],children=[6]),
                         dict(name="Right card",camera=0,translation=[.25,0,.5]),
                         dict(name="Window",camera=2,translation=[.125,0,2])])
    (folder/"Cards.gltf").write_text(json.dumps(doc))
    doc["buffers"][0]["uri"] = uri("application/octet-stream",data)
    for image,blob in zip(doc["images"],(color,mr)):
        image["uri"] = uri("image/png",blob)
    (folder/"Inline.gltf").write_text(json.dumps(doc))
    for image,blob in zip(doc["images"],(color,mr)):
        data += b"\0"*(-len(data)%4)
        image.clear()
        image.update(bufferView=len(doc["bufferViews"]),mimeType="image/png")
        doc["bufferViews"].append(dict(buffer=0,byteOffset=len(data),byteLength=len(blob)))
        data += blob
    doc["buffers"] = [dict(byteLength=len(data))]
    (folder/"Bound.glb").write_bytes(glb(doc,data))


def arch(radius, thickness, depth, height, shift, z):
    # Sweep a rectangular section around two posts and a semicircular lintel.
    path = [(-1,0,0)] + [(-cos(i*pi/48),sin(i*pi/48),height) for i in range(49)] + [(1,0,0)]
    points,indices=[],[]
    for i,(x,y,h) in enumerate(path):
        for dr,dz in ((0,0),(thickness,0),(thickness,depth),(0,depth)):
            points.append((shift+(radius+dr)*x,h+(radius+dr)*y,z+dz))
        if i:
            for j in range(4):
                a,b=4*(i-1)+j,4*(i-1)+(j+1)%4
                indices.extend([a,b,b+4,a,b+4,a+4])
    n=len(points)-4
    indices.extend([0,2,1,0,3,2,n,n+1,n+2,n,n+2,n+3])
    return points,indices


def orb(r,cx,cy,cz):
    points=[(cx,cy-r,cz),(cx,cy+r,cz)]
    indices=[]
    for i in range(1,24):
        a=i*pi/24
        for j in range(48):
            b=j*tau/48
            points.append((cx+r*sin(a)*cos(b),cy-r*cos(a),cz+r*sin(a)*sin(b)))
            p,q=2+(i-1)*48+j,2+(i-1)*48+(j+1)%48
            if i==1:
                indices.extend([0,p,q])
            else:
                indices.extend([p-48,p,q,p-48,q,q-48])
            if i==23:
                indices.extend([1,q,p])
    return points,indices,[((x-cx)/r,(y-cy)/r,(z-cz)/r) for x,y,z in points]


def gallery(folder):
    colors=[("Ink",(.022,.055,.104),0),("Patina",(.026,.38,.33),0),
            ("Ochre",(.85,.26,.055),0),("Brass",(.95,.51,.17),1),("Chalk",(.93,.77,.58),0)]
    plinth=([(-1.84,-.21,-.92),(1.84,-.21,-.92),(1.84,-.21,.92),(-1.84,-.21,.92),
              (-1.84,0,-.92),(1.84,0,-.92),(1.84,0,.92),(-1.84,0,.92)],
             [0,1,2,0,2,3,4,6,5,4,7,6,0,4,5,0,5,1,1,5,6,1,6,2,2,6,7,2,7,3,3,7,4,3,4,0])
    parts=[("Stage",0,plinth),("Arc",1,arch(1.04,.28,.35,1.26,-.38,-.76)),
           ("Inlay",3,arch(.93,.055,.35,1.26,-.38,-.76)),
           ("Portal",2,arch(.53,.36,.4,1.03,.53,.04)),
           ("Moon",4,orb(.48,-.94,.48,.29)),("Sun",3,orb(.33,.53,.33,.43))]
    obj=["mtllib Arcade.mtl"]
    mtl=[f"newmtl {name}\nKd {r} {g} {b}" for name,(r,g,b),_ in colors]
    data=b""
    doc=dict(asset={"version":"2.0"},scene=0,scenes=[dict(nodes=list(range(len(parts)+1)))],
             materials=[dict(name=name,pbrMetallicRoughness=dict(baseColorFactor=[*rgb,1],
                             metallicFactor=metal,roughnessFactor=.24 if metal else .52)) for name,rgb,metal in colors],
             bufferViews=[],accessors=[],meshes=[],nodes=[])
    offset=1
    for i,(name,material,mesh) in enumerate(parts):
        positions,indices=mesh[:2]
        obj.extend(["o "+name,"usemtl "+colors[material][0],"s 1" if name in ("Moon","Sun") else "s off"])
        obj.extend("v %.9g %.9g %.9g"%p for p in positions)
        obj.extend("f %d %d %d"%tuple(offset+x for x in indices[k:k+3]) for k in range(0,len(indices),3))
        offset+=len(positions)
        pos=b"".join(pack("<3f",*p) for p in positions)
        ix=pack("<"+"H"*len(indices),*indices)
        doc["bufferViews"].extend([dict(buffer=0,byteOffset=len(data),byteLength=len(pos),target=34962),
            dict(buffer=0,byteOffset=len(data)+len(pos),byteLength=len(ix),target=34963)])
        data+=pos+ix
        data+=b"\0"*(-len(data)%4)
        doc["accessors"].extend([dict(bufferView=2*i,componentType=5126,count=len(positions),type="VEC3",
                                      min=list(map(min,zip(*positions))),max=list(map(max,zip(*positions)))),
                                dict(bufferView=2*i+1,componentType=5123,count=len(indices),type="SCALAR")])
        doc["meshes"].append(dict(primitives=[dict(attributes=dict(POSITION=2*i),indices=2*i+1,material=material)]))
        doc["nodes"].append(dict(name=name,mesh=i))
    # Smooth the two orbs with analytic normals. Leave the architecture faceted.
    for i,(_,_,mesh) in enumerate(parts):
        if len(mesh)==3:
            normals=mesh[2]
            blob=b"".join(pack("<3f",*n) for n in normals)
            doc["meshes"][i]["primitives"][0]["attributes"]["NORMAL"]=len(doc["accessors"])
            doc["accessors"].append(dict(bufferView=len(doc["bufferViews"]),componentType=5126,
                                         count=len(normals),type="VEC3"))
            doc["bufferViews"].append(dict(buffer=0,byteOffset=len(data),byteLength=len(blob),target=34962))
            data+=blob
    doc["nodes"].append(dict(camera=0,translation=[0,1.16,6.1]))
    doc["cameras"]=[dict(name="Elevation",type="perspective",perspective=dict(yfov=.53,aspectRatio=1.6,znear=.1))]
    doc["buffers"]=[dict(byteLength=len(data))]
    (folder/"Arcade.obj").write_text("\n".join(obj)+"\n")
    (folder/"Arcade.mtl").write_text("\n".join(mtl)+"\n")
    (folder/"Galleria.glb").write_bytes(glb(doc,data))
    doc["buffers"][0]["uri"]="gallery.bin"
    (folder/"gallery.bin").write_bytes(data)
    (folder/"Gallery.gltf").write_text(json.dumps(doc))


def field(folder):
    """One indexed surface reused at 512 poses. 1,130,496 visible triangles."""
    folder=Path(folder)
    folder.mkdir(parents=True,exist_ok=True)
    points,indices,normals=orb(.33,0,0,0)
    pos=b"".join(pack("<3f",*p) for p in points)
    axes=b"".join(pack("<3f",*p) for p in normals)
    faces=pack("<"+"H"*len(indices),*indices)
    data=pos+axes+faces
    nodes=[]
    for y in range(16):
        for x in range(32):
            h=cos(x*.47+y*.55)*sin(y*.7)
            nodes.append(dict(mesh=0,name=f"Orb {y+1:02d} · {x+1:02d}",
                              translation=[(x-15.5)*.85,(y-7.5)*.85,h*1.8],
                              scale=[1,.86,.9+h*.4]))
    doc=dict(asset={"version":"2.0"},scene=0,scenes=[dict(nodes=list(range(len(nodes))))],
             buffers=[dict(byteLength=len(data))],
             bufferViews=[dict(buffer=0,byteLength=len(pos)),dict(buffer=0,byteOffset=len(pos),byteLength=len(axes)),
                          dict(buffer=0,byteOffset=len(pos)+len(axes),byteLength=len(faces))],
             accessors=[dict(bufferView=0,componentType=5126,count=len(points),type="VEC3",min=[-.33]*3,max=[.33]*3),
                        dict(bufferView=1,componentType=5126,count=len(points),type="VEC3"),
                        dict(bufferView=2,componentType=5123,count=len(indices),type="SCALAR")],
             materials=[dict(name="Lagoon",pbrMetallicRoughness=dict(baseColorFactor=[.092,.54,.53,1],
                                                                   metallicFactor=.68,roughnessFactor=.24))],
             meshes=[dict(primitives=[dict(attributes=dict(POSITION=0,NORMAL=1),indices=2,material=0)])],nodes=nodes)
    (folder/"Field.glb").write_bytes(glb(doc,data))


def write(folder):
    folder=Path(folder)
    folder.mkdir(parents=True,exist_ok=True)
    card(folder)
    gallery(folder)


if __name__=="__main__":
    (field if '--field' in sys.argv else write)(sys.argv[1])
