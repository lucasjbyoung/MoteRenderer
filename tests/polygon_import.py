"""Native PLY/STL orientation, encoding, units, geometry and MCP controls."""
from array import array
import json
import math
import os
from pathlib import Path
import struct
import subprocess
import sys
import zipfile

from mcp_client import Client

ROOT=Path(__file__).resolve().parents[1]


def ply(encoding):
    # Reordered fields, a separate element, an unknown list, vertex UVs,
    # split RGB bytes and a triangle that faces the positive Y direction.
    header=("ply\nformat "+encoding+" 1.0\ncomment Mote test\n"
            "element edge 1\nproperty list uint8 int16 custom\n"
            "element vertex 3\nproperty double x\nproperty uchar red\n"
            "property float z\nproperty int16 y\nproperty float nx\nproperty float ny\n"
            "property float nz\nproperty float s\nproperty float t\n"
            "element face 1\nproperty list uchar int vertex_index\nend_header\n")
    rows=[("Bhh",(2,-5,17)),("dBfh5f",(0,128,0,0,0,1,0,0,0)),
          ("dBfh5f",(0,128,1,0,0,1,0,0,1)),("dBfh5f",(2,128,0,0,0,1,0,1,0)),
          ("B3i",(3,0,1,2))]
    if encoding=="ascii":
        return (header+"".join(" ".join(map(str,v))+"\n" for _,v in rows)).replace("\n","\r\n").encode()
    endian="<" if encoding=="binary_little_endian" else ">"
    return header.encode()+b"".join(struct.pack(endian+fmt,*v) for fmt,v in rows)


def exercise(work,command):
    work.mkdir()
    schema=json.loads(command("schema"))
    sample=work/"Sample.ply"
    blade=work/"Blade.stl"
    blade.write_bytes(b"solid test\n facet normal 0 0 1\nouter loop\n vertex +0 0 0\n"
                      b" vertex 0 -1000 0\nvertex 2000 0 0\n endloop\nendfacet\nendsolid test\n")
    binary=struct.pack("<80sI12fH",b"solid binary header",1,0,0,-1,0,0,0,0,-1000,0,2000,0,0,3)
    # Case-insensitive volumes need distinct stems.
    other=work/"Binary.STL"
    other.write_bytes(binary)

    def convert(path,**settings):
        flags=[word for k,v in settings.items() for word in ("--"+k.replace("_","-"),str(v))]
        return json.loads(command("import-"+path.suffix[1:].lower(),path,"--report",*flags))

    def render(path,label,backend="metal"):
        out=work/label
        command("render",path,"--backend",backend,"--spp","8","--seed","42","--width","96",
                "--height","60","--format","all","--aovs","geometry","--output",out)
        return tuple((out/("frame."+ext)).read_bytes() for ext in ("rgba","geom"))

    for kind in ("ascii","binary_big_endian","binary_little_endian"):
        sample.write_bytes(ply(kind))
        doc=convert(sample)
        if kind=="ascii":
            initial=doc["snapshot"]
        assert doc["snapshot"]==initial and doc["report"]["encoding"]==kind
        assert doc["report"]["skipped"]["properties"]==2
        assert any("colours" in s for s in doc["report"]["warnings"])
    triangle=initial["meshes"][0]
    assert triangle["vertices"]==[[0,0,0],[0,0,1],[2,0,0]]
    assert triangle["uv_sets"]==[dict(name="st",values=[[0,0],[0,1],[1,0]],indices=[0,1,2])]
    assert triangle["normals"]["values"]==[[0,1,0]]*3
    ascii_stl=convert(blade)
    binary_stl=convert(other)
    assert binary_stl["report"]["opposed_normals"]==1 and binary_stl["report"]["skipped"]["facet_attributes"]==1
    assert ascii_stl["snapshot"]==binary_stl["snapshot"]
    assert ascii_stl["snapshot"]["meshes"]==[dict(vertices=triangle["vertices"],indices=[0,1,2])]
    assert ascii_stl["report"]["dimensions_m"]==doc["report"]["dimensions_m"]==dict(width=2,height=0,depth=1)
    assert ascii_stl["report"]["settings"]==dict(normals="flat",units="mm",up_axis="z",view="perspective")
    assert doc["report"]["settings"]==dict(normals="authored",units="m",up_axis="y",view="perspective")
    control=work/"Control.obj"
    control.write_text("v 0 0 0\nv 0 0 1\nv 2 0 0\nf 1 2 3\n")
    base=render(blade,"ascii")
    assert base==render(other,"binary")==render(sample,"ply")==render(control,"obj")
    cpu=render(blade,"cpu","cpu")
    assert cpu==render(sample,"cpu-ply","cpu")==render(control,"cpu-obj","cpu")
    a,b=(array("f",v[0]) for v in (cpu,base))
    energy=sum(v*v for i,v in enumerate(a) if i%4!=3)
    l2=math.sqrt(sum((x-y)**2 for i,(x,y) in enumerate(zip(a,b,strict=True)) if i%4!=3)/energy)
    assert l2<1e-5,l2
    print(f"PLY and STL vs OBJ RGBA and geometry exact, CPU vs Metal RGB L2 {l2:.3g}")

    notch=work/"notch.ply"
    notch.write_text("ply\nformat ascii 1.0\nelement face 1\nproperty list uchar int vertex_indices\n"
                     "element vertex 5\nproperty float x\nproperty float y\nproperty float z\nend_header\n"
                     "5 0 1 2 3 4\n0 0 0\n2 0 0\n2 2 0\n1 1 0\n0 2 0\n")
    mesh=convert(notch)["snapshot"]["meshes"][0]
    area=0
    for i in range(0,9,3):
        a,b,c=[mesh["vertices"][j] for j in mesh["indices"][i:i+3]]
        area+=((b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0]))*.5
    assert area==3
    text=ply("ascii")
    for ext,cases in (("ply",[text[:-4],text+b"123",text.replace(b"3 0 1 2",b"3 0 1 3"),
                    text.replace(b"3 0 1 2",b"3 0 0 1"),text.replace(b"vertex 3",b"vertex 300001"),
                    text.replace(b"uchar red",b"float x"),text.replace(b"128",b"-1"),
                    text.replace(b"128",b"256"),text.replace(b"face 1",b"face 0"),
                    sample.read_bytes()[:-1],sample.read_bytes()[:-13]+b"\xff"]),
                 ("stl",[binary[:-1],binary+b"\0",binary[:84]+struct.pack("<f",math.nan)+binary[88:],
                         blade.read_bytes().split(b"endsolid")[0],b"solid empty\nendsolid\n"])):
        bad=work/("bad."+ext)
        for data in cases:
            bad.write_bytes(data)
            command("import-"+ext,bad,fail=True)

    env=dict(os.environ,BLENDER="/unavailable")
    folder=work/"Launcher"
    with zipfile.ZipFile(ROOT/"mcp/Mote-Scene.mcpb") as bundle:
        bundle.extractall(folder)
    config=json.loads((folder/"manifest.json").read_bytes())["server"]["mcp_config"]
    for path,options in [(sample,dict(normals="flat",up_axis="z",units="ft",view="front")),
                         (blade,dict(normals="smooth",up_axis="y",units="cm",view="top"))]:
        tool="import_"+path.suffix[1:]
        assert json.loads(subprocess.check_output([sys.executable,ROOT/"tools/mcp_config.py",
                  "json","--scene",path]))["mcpServers"]["mote"]["args"][-1]==str(path)
        command(tool.replace("_","-"),path,"--units","km",fail=True)
        edited=convert(path,**options)
        assert edited["report"]["settings"]==options
        assert edited["report"]["dimensions_m"]["depth"]==0
        assert edited["report"]["dimensions_m"]["height"]==(.3048 if path==sample else 10)
        assert ("normals" in edited["snapshot"]["meshes"][0])==(path==blade)
        changed=work/(tool+".mote")
        changed.write_text(json.dumps(edited["snapshot"]))
        result=render(changed,tool)
        assert result[0]!=base[0]
        launch=[config["command"]]+[s.replace("${__dirname}",str(folder))
                .replace("${user_config.checkout}",str(ROOT)).replace("${user_config.scene}",str(path))
                for s in config["args"]]
        with subprocess.Popen(launch,cwd=work,env=env,text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
            try:
                c=Client(proc)
                c.send("initialize",dict(protocolVersion="2025-11-25",capabilities={},
                                         clientInfo=dict(name="polygon",version="1")))
                c.send("notifications/initialized",notify=True)
                fields={t["name"]:t for t in c.send("tools/list")["tools"]}["mote_"+tool]["inputSchema"]["properties"]
                assert fields==dict(schema[tool],scene=fields["scene"],dry_run=fields["dry_run"])
                assert c.call("describe",section=tool)[tool]==schema[tool]
                path.unlink()
                first=c.call(tool,scene=path.stem,dry_run=True)
                assert first["revision"] is None
                assert first["report"]["settings"]=={k:v["default"] for k,v in schema[tool].items()}
                for k in (*options,"textures","path"):
                    c.call(tool,error=True,scene=path.stem,**{k:"invalid"})
                edit=c.call(tool,scene=path.stem,**options)
                assert edit["revision"]==1 and edit["report"]==edited["report"]
                assert json.loads(c.snapshot(path.stem,1))==edited["snapshot"]
                for rev,expected in [(1,result),(0,base)]:
                    job=c.call("render",scene=path.stem,revision=rev,width=96,height=60,backend="metal",
                               spp=8,seed=42,format="all",aovs="geometry")["job"]
                    assert c.wait(job)["state"]=="complete"
                    assert (c.read(job,"rgba"),c.read(job,"geom"))==expected
            finally:
                proc.stdin.close()
                proc.wait(timeout=10)
    print("Native polygon imports, malformed files, agent discovery and frozen revision replay PASS")
