"""Original ASCII fixtures. No DCC, external models or asset downloads."""
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import zlib
from unittest.mock import patch

from mcp_client import Client

ROOT = Path(__file__).resolve().parents[1]


def panel():
    return """; FBX 7.4.0 project file
FBXHeaderExtension: {
    FBXHeaderVersion: 1003
    FBXVersion: 7400
}
GlobalSettings: {
    Properties70: {
        P: "UpAxis", "int", "Integer", "",1
        P: "UpAxisSign", "int", "Integer", "",1
        P: "FrontAxis", "int", "Integer", "",2
        P: "FrontAxisSign", "int", "Integer", "",1
        P: "CoordAxis", "int", "Integer", "",0
        P: "CoordAxisSign", "int", "Integer", "",1
        P: "UnitScaleFactor", "double", "Number", "",100
    }
}
Objects: {
    Geometry: 1, "Geometry::Panel", "Mesh" {
        Vertices: *12 { a: -0.8,-1,0, 0.8,-1,0, 0.8,1,0, -0.8,1,0 }
        PolygonVertexIndex: *4 { a: 0,1,2,-4 }
        LayerElementNormal: 0 {
            MappingInformationType: "ByPolygonVertex"
            ReferenceInformationType: "Direct"
            Normals: *12 { a: 0,0,1,0,0,1,0,0,1,0,0,1 }
        }
        LayerElementUV: 0 {
            Name: "st"
            MappingInformationType: "ByPolygonVertex"
            ReferenceInformationType: "IndexToDirect"
            UV: *8 { a: 0,0,1,0,1,1,0,1 }
            UVIndex: *4 { a: 0,1,2,3 }
        }
    }
    Model: 2, "Model::Left", "Mesh" {
        Properties70: {
            P: "Lcl Translation", "Lcl Translation", "", "A",-1,0,0
        }
    }
    Model: 3, "Model::Right", "Mesh" {
        Properties70: {
            P: "Lcl Translation", "Lcl Translation", "", "A",1,0,0
        }
    }
    Material: 4, "Material::Copper", "" {
        ShadingModel: "phong"
        Properties70: {
            P: "DiffuseColor", "Color", "", "A",0.8,0.3,0.1
        }
    }
    Texture: 5, "Texture::Paint", "" {
        Type: "TextureVideoClip"
        RelativeFilename: "paint.png"
    }
    Model: 6, "Model::View", "Camera" {
        Properties70: {
            P: "Lcl Translation", "Lcl Translation", "", "A",0,0,6
            P: "Lcl Rotation", "Lcl Rotation", "", "A",0,90,0
        }
    }
    NodeAttribute: 7, "NodeAttribute::View", "Camera" {
        TypeFlags: "Camera"
        Properties70: {
            P: "FieldOfView", "double", "Number", "",40
            P: "AspectWidth", "double", "Number", "",480
            P: "AspectHeight", "double", "Number", "",360
        }
    }
    Model: 8, "Model::Stage", "Mesh" { }
    Geometry: 9, "Geometry::Box", "Mesh" {
        Vertices: *24 { a: -10,-10,-10,10,-10,-10,10,10,-10,-10,10,-10,-10,-10,10,10,-10,10,10,10,10,-10,10,10 }
        PolygonVertexIndex: *24 { a: 3,2,1,-1,4,5,6,-8,0,1,5,-5,1,2,6,-6,2,3,7,-7,3,0,4,-8 }
    }
    Model: 10, "Model::Key", "Light" {
        Properties70: {
            P: "Lcl Translation", "Lcl Translation", "", "A",0,2,3
        }
    }
    NodeAttribute: 11, "NodeAttribute::Key", "Light" {
        TypeFlags: "Light"
        Properties70: {
            P: "Intensity", "double", "Number", "",1000
        }
    }
}
Connections: {
    C: "OO",1,2
    C: "OO",1,3
    C: "OO",2,0
    C: "OO",3,0
    C: "OO",4,2
    C: "OO",4,3
    C: "OP",5,4,"DiffuseColor"
    C: "OO",6,0
    C: "OO",7,6
    C: "OO",8,0
    C: "OO",9,8
    C: "OO",10,0
    C: "OO",11,10
}
"""


def write(path):
    def chunk(name, data):
        return struct.pack(">I",len(data))+name+data+struct.pack(">I",zlib.crc32(name+data))
    path.write_text(panel())
    image = b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">IIBBBBB",2,1,8,2,0,0,0))
    (path.parent/"paint.png").write_bytes(image+chunk(b"IDAT",zlib.compress(b"\0\xff\x40\x01\x10\xff\x80"))+chunk(b"IEND",b""))


def exercise(work,command):
    with patch.dict(os.environ,BLENDER=str(work/"no-host")):
        run(work,command)


def run(work,command):
    folder = work/"native-fbx"
    folder.mkdir()
    source = folder/"gallery.fbx"
    write(source)
    def convert(*options):
        return json.loads(command("import-scene",source,"--report",*options))
    original = convert()
    report = original["report"]
    print("Native FBX",report["reader"],report["triangles"],report["packed_maps"],report["bounds"])
    assert report["reader"].startswith("ufbx ") and "blender" not in report
    assert (report["stored_triangles"],report["triangles"],report["normal_parts"]) == (14,16,1)
    assert report["packed_maps"]==1 and report["missing_maps"]==0
    assert report["bounds"]==[[-10]*3,[10]*3]
    assert report["enclosing_objects"]==["Stage"] and report["selected"]==1
    assert report["source_lights"][0]["kind"]=="point"
    assert report["settings"]=={k:v["default"] for k,v in json.loads(command("schema"))["import_scene"].items()}
    assert original==convert()
    flags = ["--enclosure","hide","--lighting","daylight"]
    outdoor = convert(*flags)
    assert outdoor["report"]["visible_triangles"]==4
    scene = outdoor["snapshot"]
    assert len(scene["instances"])==2 and scene["lights"][0]["kind"]=="sun" and scene["environment"]["pixels"]
    archive = folder/"view.moteimport"
    archive.write_text(json.dumps(outdoor))
    assert json.loads(command("import-scene",archive))==original["snapshot"]
    assert convert("--view","fit")["report"]["selected"]==0
    assert "normals" not in convert("--normals","flat")["snapshot"]["meshes"][0]
    command("import-scene",source,"--enclosure","hide","--view","fit",fail=True)
    command("import-scene",source,"--enclosure","auto",fail=True)
    command("import-scene",source,"--lighting","dusk",fail=True)
    command("validate",source)
    if "openpbr" in json.loads(command("schema"))["import_scene"]["shading"]["enum"]:
        assert convert(*flags,"--shading","openpbr")["snapshot"]["materials"][0]["kind"]=="open_pbr_surface"
    def draw(name,doc,backend="metal"):
        out = folder/name
        file = folder/(name+".mote")
        file.write_text(json.dumps(doc))
        command("render",file,"--output",out,"--width","64","--height","48","--spp","8","--seed","42",
                "--format","raw","--aovs","geometry","--backend",backend)
        return [(out/("frame."+suffix)).read_bytes() for suffix in ("rgba","geom")]
    rgb,geo=draw("outdoor",scene)
    assert max(x[0] for x in struct.iter_unpack("<4f",rgb))>.1
    assert {1,2}.issubset({x[0] for x in struct.iter_unpack("<16xI12x",geo)})
    assert [rgb,geo]==draw("repeat",convert(*flags)["snapshot"])
    cpu,ids=draw("cpu",scene,"cpu")
    def channels(data):
        return [c for pixel in struct.iter_unpack("<4f",data) for c in pixel[:3]]
    ref=channels(cpu)
    l2=(sum((a-b)**2 for a,b in zip(channels(rgb),ref))/sum(c*c for c in ref))**.5
    assert l2<1e-5 and list(struct.iter_unpack("<16x4I",geo))==list(struct.iter_unpack("<16x4I",ids)),l2
    print("Panel CPU/Metal raw relative L2",l2,"exact IDs")
    assert rgb!=draw("solid",convert(*flags,"--shading","solid")["snapshot"])[0]
    assert rgb!=draw("source",convert("--enclosure","hide","--lighting","source")["snapshot"])[0]
    assert geo!=draw("closed",original["snapshot"])[1]
    image = folder/"paint.png"
    copy = work/"unrelated.png"
    image.rename(copy)
    assert convert()["report"]["missing_maps"]==1
    image.symlink_to(copy)
    assert convert()["report"]["missing_maps"]==1
    image.unlink()
    source.write_text(panel().replace("paint.png","../unrelated.png"))
    assert convert()["report"]["missing_maps"]==1
    # Some exporters repeat the entire geometry record instead of connecting
    # two models to it. A UV seam or a mirrored transform prevents unsafe reuse.
    source.write_text("invalid data")
    command("import-scene",source,fail=True)
    text=panel()
    shape=text[text.index("    Geometry: 1,"):text.index("    Model: 2,")]
    duplicate=shape.replace("Geometry: 1,","Geometry: 12,")
    twin=text.replace(shape,shape+duplicate).replace('C: "OO",1,3','C: "OO",12,3')
    source.write_text(twin)
    assert convert()["report"]["stored_triangles"]==14
    source.write_text(twin.replace(duplicate,duplicate.replace("UVIndex: *4 { a: 0,1,2,3","UVIndex: *4 { a: 1,0,2,3")))
    assert convert()["report"]["stored_triangles"]==16
    move='P: "Lcl Translation", "Lcl Translation", "", "A",1,0,0'
    source.write_text(twin.replace(move,move+'\n            P: "Lcl Scaling", "Lcl Scaling", "", "A",-1,1,1'))
    mirrored=convert(*flags)
    assert mirrored["report"]["stored_triangles"]==16
    assert rgb!=draw("reflected",mirrored["snapshot"])[0]
    write(source)
    args = [sys.executable,ROOT/"tools/mote_mcp.py","--scene",source]
    with subprocess.Popen(args,cwd=work,text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        try:
            c=Client(proc)
            c.send("initialize",dict(protocolVersion="2025-11-25",capabilities={},clientInfo=dict(name="fbx",version="1")))
            c.send("notifications/initialized",notify=True)
            assert c.call("info")["origins"]["gallery"]=="fbx_snapshot"
            source.unlink()
            image.unlink()
            schema=c.call("describe",section="import_scene")["import_scene"]
            assert schema["lighting"]["enum"]==["preview","source","daylight"]
            assert schema["enclosure"]["default"]=="keep"
            c.call("import_scene",scene="gallery",lighting="night",error=True)
            c.call("import_scene",scene="gallery",enclosure="hide",view="fit",error=True)
            for dry in (True,False):
                reply=c.call("import_scene",scene="gallery",lighting="daylight",enclosure="hide",dry_run=dry)
                assert reply["report"]["settings"]==outdoor["report"]["settings"]
                assert reply["report"]["visible_triangles"]==4
            assert json.loads(c.snapshot("gallery",reply["revision"]))==scene
            assert json.loads(c.snapshot("gallery",0))==original["snapshot"]
        finally:
            proc.stdin.close()
            assert proc.wait(timeout=10)==0
    print("FBX native ASCII, UV, containment, boxes, lighting, Metal replay and frozen MCP PASS")
