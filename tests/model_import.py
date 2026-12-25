"""Wavefront and glTF interchange through the native CLI and frozen MCP catalogue."""
from array import array
import base64
from copy import deepcopy
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
import time

from mcp_client import Client

ROOT=Path(__file__).resolve().parents[1]


def reference():
    # Independent front projection of two 1 m squares. No import paths or
    # accessor data are used in this construction.
    r=math.hypot(1.125,.5)
    d=1.08*r*math.hypot(1,.34375)/.34375

    def light(x,y,z,energy):
        a,b,c=[-v/math.hypot(x,y,z) for v in (x,y,z)]
        u,v=c/math.hypot(a,c),-a/math.hypot(a,c)
        return dict(center=[.125+x*r,y*r,z*r],u=[r*u,0,r*v],
                    v=[r*b*v,r*(c*u-a*v),-r*b*u],emission=energy)

    def square(x):
        order=[0,1,2,0,2,3]
        return dict(vertices=[[x,-.5,0],[x+1,-.5,0],[x+1,.5,0],[x,.5,0]],indices=order,
                    normals=dict(values=[[0,0,1]],indices=[0]*6),
                    uv_sets=[dict(name="st",values=[[0,0],[1,0],[1,1],[0,1]],indices=order)])

    return dict(version=1,width=960,height=600,camera=dict(eye=[.125,0,d],forward=[0,0,-1],
                right=[.55,0,0],up=[0,.34375,0],focus=d),
                lights=[light(-2.6,2,1.6,[22,20,17]),light(2.9,.65,1.4,[12,15,19])],
                materials=[dict(kind="diffuse",color=[.8,.6,.4],maps=dict(color=0))],
                textures=[dict(width=2,height=2,space="srgb",wrap="clamp",tiles=[dict(number=1001,
                    pixels=[[0,0,1],[1,1,1],[1,0,0],[0,1,0]])])],
                meshes=[square(-1),square(.25)],instances=[dict(mesh=i,material=0) for i in (0,1)])


def exercise(work,command):
    work=work/"model-tests"
    work.mkdir()
    folder=work/"interchange"
    subprocess.run([sys.executable,ROOT/"fixtures/interchange.py",folder],check=True)
    paper,cards,bound,inline=[folder/n for n in ("Paper.obj","Cards.gltf","Bound.glb","Inline.gltf")]
    schema=json.loads(command("schema"))
    layered="openpbr" in schema
    def convert(path,*args):
        action="import-obj" if path.suffix==".obj" else "import-gltf"
        return json.loads(command(action,path,*args,"--report"))
    def film(path,tag,backend="metal"):
        if isinstance(path,dict):
            file=work/(tag+".mote")
            file.write_text(json.dumps(path))
            path=file
        target=work/tag
        command("render",path,"--width","160","--height","100","--backend",backend,
                "--format","raw","--spp","32","--seed","42","--output",target)
        return (target/"frame.rgba").read_bytes()

    def match(actual,expected,tag):
        if actual==expected:
            print(tag,"exact linear RGBA32F PASS")
            return
        a,b=array("f",actual),array("f",expected)
        assert len(a)==len(b)==160*100*4
        delta=math.sqrt(sum((x-y)**2 for x,y in zip(a,b))/sum(x*x for i,x in enumerate(b) if i%4!=3))
        print(tag,"linear RGB L2",delta)
        assert tag.startswith('Packed channels') and delta<1e-6

    originals={}
    for path in (paper,cards,bound,inline,folder/"Arcade.obj",folder/"Gallery.gltf",folder/"Galleria.glb"):
        start=time.monotonic()
        output=convert(path)
        report=output["report"]
        print(f'{path.name} {report["triangles"]} triangles conversion including process {(time.monotonic()-start)*1000:.2f} ms')
        originals[path]=output
    assert originals[bound]["snapshot"]==originals[cards]["snapshot"]==originals[inline]["snapshot"]
    assert originals[folder/"Gallery.gltf"]["snapshot"]==originals[folder/"Galleria.glb"]["snapshot"]
    assert originals[paper]["report"]["dependencies"]==["maps/card.mtl","maps/grid A.png"]
    assert originals[cards]["report"]["instances"]==2 and originals[cards]["report"]["meshes"]==1
    assert originals[paper]["report"]["bounds"]==originals[cards]["report"]["bounds"]==[[-1,-.5,0],[1.25,.5,0]]
    assert convert(paper,"--units","cm")["report"]["metres_per_unit"]==.01
    assert convert(paper,"--up-axis","z")["report"]["bounds"]==[[-1,0,-.5],[1.25,0,.5]]
    srgb=convert(paper,"--colour-space","srgb")["snapshot"]["materials"][0]["color"]
    assert math.dist(srgb,[((x+.055)/1.055)**2.4 for x in (.8,.6,.4)])<1e-6
    front=convert(paper,"--view","front")["snapshot"]
    projected=convert(cards,"--view","front","--shading","diffuse")["snapshot"]
    for backend in ("cpu","metal"):
        oracle=film(reference(),"reference-"+backend,backend)
        assert max(array("f",oracle)[0::4])>0
        match(film(front,"obj-"+backend,backend),oracle,"OBJ vs hand-built "+backend)
        match(film(projected,"gltf-"+backend,backend),oracle,"glTF vs hand-built "+backend)
        actual=film(cards,"cards-"+backend,backend)
        assert actual==film(bound,"bound-"+backend,backend)==film(inline,"inline-"+backend,backend)
        if layered:
            # Expected G=64/255 and B=1 everywhere. Eliminate the graph reads
            # for both factors and compare against constant material controls.
            baked=deepcopy(originals[cards]["snapshot"])
            paint=baked["materials"][0]
            paint["inputs"].update(base_metalness=.75,specular_roughness=.8*64/255)
            paint["nodes"]={k:v for k,v in paint["nodes"].items() if k in ("tint","albedo")}
            match(actual,film(baked,"baked-"+backend,backend),"Packed channels "+backend)
    original={path.stem:film(path,"direct-"+path.stem) for path in (paper,cards,bound)}
    native=convert(cards,"--shading","native")["snapshot"]["materials"][0]
    assert native["kind"]=="conductor" and math.isclose(native["alpha"],.64)
    camera=convert(bound,"--view","camera")["snapshot"]
    assert (camera["width"],camera["height"])==(900,600)
    assert camera["camera"]["eye"]==[.125,0,3] and math.isclose(camera["camera"]["up"][1],math.tan(.27))
    assert camera["camera"]["near_clip"]==.01 and "far_clip" not in camera["camera"]
    assert film(camera,"from-camera")!=original["Bound"]
    views=[dict(index=1,name="Product",node=3,lens=0),dict(index=2,name="Right card",node=6,lens=0),
           dict(index=3,name="Window",node=7,lens=2)]
    assert schema["import_gltf"]["camera"]["default"]==0
    poses={}
    for path in (cards,bound):
        summary=originals[path]["report"]
        assert summary["cameras"]==views and summary["selected"]==0 and summary["skipped"]["cameras"]==4
        for i in (1,2,3):
            item=convert(path,"--view","camera","--camera",str(i))
            report=item["report"]
            assert report["selected"]==report["settings"]["camera"]==i
            assert report["camera"]==views[i-1]["name"] and report["skipped"]["cameras"]==3
            assert item["snapshot"]==poses.setdefault(i,item["snapshot"])
        command("import-gltf",path,"--camera","1",fail=True)
        command("import-gltf",path,"--view","camera","--camera","4",fail=True)
    assert poses[1]==camera
    assert poses[2]["camera"]==dict(camera["camera"],eye=[.75,0,2],focus=2)
    assert poses[3]["width"]==960 and poses[3]["camera"]["far_clip"]==2.25
    cm=convert(bound,"--view","camera","--camera","3","--units","cm")["snapshot"]["camera"]
    assert cm["eye"]==[.00125,0,.02] and cm["near_clip"]==.005 and cm["far_clip"]==.0225
    camera_frame=film(poses[2],"right-card")
    assert camera_frame!=original["Bound"]
    # Geometry lies at axial depth 2. Replacing the finite plane by an
    # unbounded one must leave even the oblique pixels unchanged.
    for backend in ("cpu","metal"):
        unlimited=deepcopy(poses[3])
        unlimited["camera"].pop("far_clip")
        lit=film(poses[3],"window-"+backend,backend)
        assert lit==film(unlimited,"unclipped-"+backend,backend) and any(array("f",lit)[::4])
    assert convert(bound,"--textures","ignore")["report"]["maps"][0]["status"]=="ignored"

    # A cut-out corner, both windings. Fan triangulation would cover the notch.
    polygon=work/"notch.obj"
    points="v 0 0 0\nv 2 0 0\nv 2 2 0\nv 1 .5 0\nv 0 2 0\n"
    for face in ("1 2 3 4 5","5 4 3 2 1"):
        polygon.write_text(points+"f "+face)
        mesh=convert(polygon)["snapshot"]["meshes"][0]
        v,ix=mesh["vertices"],mesh["indices"]
        assert len(ix)==9
        area=0
        for start in range(0,len(ix),3):
            a,b,c=(v[i] for i in ix[start:start+3])
            area+=abs((b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0]))*.5
        assert area==2.5
    polygon.write_text("v 0 0 0\nv 1 0 0\nv 0 1 0\nv 0 0 1\nvn 1 0 0\ns 7\nf 1//1 2//1 3//1\nf 1 4 2\n")
    authored=convert(polygon)["snapshot"]["meshes"][0]
    smooth=convert(polygon,"--normals","smooth")["snapshot"]["meshes"][0]
    assert authored["normals"]["values"][0]==[1,0,0]
    assert math.dist(smooth["normals"]["values"][0],[0,2**-.5,2**-.5])<1e-8
    assert "normals" not in convert(polygon,"--normals","flat")["snapshot"]["meshes"][0]
    for bad in ("1 2 0","3 2 -6","1 3 2 5","1 1 1","1/1 2 3","1 nan 3","-1 -2"):
        polygon.write_text(points+"f "+bad)
        command("import-obj",polygon,fail=True)
    broken=folder/"bad.glb"
    data=bound.read_bytes()
    for blob in (data[:-1],b"junk"+data[4:],data[:12]+b"\xff"*4+data[16:],data[:6]):
        broken.write_bytes(blob)
        command("import-gltf",broken,fail=True)
    test=folder/"bad.gltf"
    source=json.loads(cards.read_text())
    # Rotate a non-square cutout by a quarter turn about the upper left.
    # A manual bottom-origin oracle avoids using the importer for its transform.
    placed=folder/"Placed.gltf"
    positioned=deepcopy(source)
    extension="KHR_texture_transform"
    positioned.update(extensionsUsed=[extension],extensionsRequired=[extension])
    attrs=positioned["meshes"][0]["primitives"][0]["attributes"]
    attrs["TEXCOORD_1"]=attrs.pop("TEXCOORD_0")
    paint=positioned["materials"][0]["pbrMetallicRoughness"]
    move=dict(texCoord=1,offset=[.875,.25],scale=[.5,.75],rotation=math.pi/2)
    paint["baseColorTexture"]["extensions"]={extension:move}
    paint["metallicRoughnessTexture"]["texCoord"]=1
    placed.write_text(json.dumps(positioned))
    def oracle_uv(scene):
        mesh=scene["meshes"][0]["uv_sets"][0]
        mesh["values"]=[[.125+.75*v,.75-.5*u] for u,v in mesh["values"]]
        return scene
    plain=convert(placed,"--uv-transform","identity")["snapshot"]
    actual=convert(placed)
    assert plain==originals[cards]["snapshot"]
    assert actual["report"]["maps"][0]["placement"]==dict(move,applied=True)
    assert actual["report"]["settings"]["uv_transform"]=="source"
    diffuse=convert(placed,"--shading","diffuse")["snapshot"]
    assert diffuse==oracle_uv(convert(cards,"--shading","diffuse")["snapshot"])
    def oracle_graph(scene,key):
        # Changing mesh UVs can rotate the tangent basis. Hold those UVs
        # fixed and evaluate the quarter-turn as explicit scalar equations.
        if not layered:
            return oracle_uv(scene)
        nodes=scene["materials"][0]["nodes"]
        def node(name,op,kind="float",**pins):
            nodes[name]=dict(op=op,type=kind,inputs=pins)
            return dict(node=name)
        uv=node("uv","texcoord","vector2")
        u,v=(node(name,"extract",**{"in":uv,"index":i}) for i,name in enumerate(("u","v")))
        x=node("x","add",in1=.125,in2=node("sx","multiply",in1=v,in2=.75))
        y=node("y","subtract",in1=.75,in2=node("sy","multiply",in1=u,in2=.5))
        nodes[key]["inputs"]["texcoord"]=node("xy","combine2","vector2",in1=x,in2=y)
        return scene
    def compare_uv(value,oracle,tag):
        x,y=array("f",value),array("f",oracle)
        delta=math.sqrt(sum((a-b)**2 for a,b in zip(x,y))/sum(a*a for i,a in enumerate(y) if i%4!=3))
        assert delta<1e-5,(tag,delta)
        print(tag,"vs analytic placement linear RGB L2",delta)
    for backend in ("cpu","metal"):
        result=film(placed,"placed-"+backend,backend)
        assert result!=film(plain,"unplaced-"+backend,backend)
        compare_uv(result,film(oracle_graph(deepcopy(plain),"albedo"),"oracle-"+backend,backend),"Placement "+backend)
        if backend=="metal":
            placed_frame=result
    if layered:
        # Use a spatially varying packed image and a constant base.
        packed=deepcopy(positioned)
        pbr=packed["materials"][0]["pbrMetallicRoughness"]
        del pbr["baseColorTexture"]
        pbr["metallicRoughnessTexture"]=dict(index=0,extensions={extension:move})
        test.write_text(json.dumps(packed))
        unplaced=convert(test,"--uv-transform","identity")["snapshot"]
        expected=oracle_graph(deepcopy(unplaced),"packed")
        compare_uv(film(test,"placed-packed"),film(expected,"expected-packed"),"Packed placement")
        assert film(unplaced,"original-packed")!=film(expected,"changed-packed")
        pbr["baseColorTexture"]=dict(index=1)
        test.write_text(json.dumps(packed))
        command("import-gltf",test,fail=True)
    for bad in (dict(rotation=True),dict(offset=[1]),dict(scale=[0,"s"]),dict(texCoord=4),dict(texCoord=-1)):
        broken=deepcopy(positioned)
        broken["materials"][0]["pbrMetallicRoughness"]["baseColorTexture"]["extensions"][extension].update(bad)
        test.write_text(json.dumps(broken))
        command("import-gltf",test,fail=True)
    command("import-gltf",placed,"--uv-transform","broken",fail=True)
    for bad in (0,.5,.2):
        clipped=deepcopy(source)
        clipped["cameras"][2]["perspective"]["zfar"]=bad
        test.write_text(json.dumps(clipped))
        command("import-gltf",test,"--view","camera","--camera","3",fail=True)
    # Parent scales by 2 and 3, then rotates 90 degrees about Z and translates.
    doc=deepcopy(source)
    doc["nodes"][0].update(rotation=[0,0,2**-.5,2**-.5],scale=[2,3,1])
    test.write_text(json.dumps(doc))
    lo,hi=convert(test)["report"]["bounds"]
    assert math.dist(lo,[-4,-.5,0])<1e-10 and math.dist(hi,[-1,4,0])<1e-10
    primitive=doc["meshes"][0]["primitives"][0]
    del primitive["indices"]
    for mode,expected in [(5,[0,1,2,2,1,3]),(6,[0,1,2,0,2,3])]:
        primitive["mode"]=mode
        test.write_text(json.dumps(doc))
        assert convert(test)["snapshot"]["meshes"][0]["indices"]==expected
    for fn in (lambda d:d.update(extensionsRequired=["KHR_draco_mesh_compression"]),
               lambda d:d["accessors"][0].update(byteOffset=4**14),
               lambda d:d["accessors"][0].update(count=2**32-1),
               lambda d:d["bufferViews"][0].update(byteStride=5),
               lambda d:d["nodes"][2].update(children=[0]),
               lambda d:d["nodes"][1].update(mesh=123),
               lambda d:d["nodes"][0].update(rotation=[0,0,0,0]),
               lambda d:d["nodes"][0].update(translation=[1,"two",3]),
               lambda d:d["nodes"][1].update(skin=0),
               lambda d:d["buffers"][0].update(uri="https://example.invalid/missing.bin"),
               lambda d:d["buffers"][0].update(uri="%2e%2e/cards.bin"),
               lambda d:d["meshes"][0]["primitives"][0].update(mode=1)):
        doc=deepcopy(source)
        fn(doc)
        test.write_text(json.dumps(doc))
        command("import-gltf",test,fail=True)
    # Signed integers, fractions and exponents must agree across deployment targets.
    decimal=work/"decimal.obj"
    def text(value):
        decimal.write_text(f"v {value} 0 0\nv 1 0 0\nv 0 +.5e+1 0\nf +1 +2 +3\n")
    text("+.125")
    assert convert(decimal)["report"]["bounds"]==[[0,0,0],[1,5,0]]
    for bad in ("+-1","0x1p-1","1e+","1e-900","0,1","1.25f","NaN","-Infinity"):
        text(bad)
        command("import-obj",decimal,fail=True)
    command("import-obj",paper,"--normals","wrong",fail=True)
    command("import-gltf",cards,"--shading","wrong",fail=True)
    command("import-gltf",cards,"--relink","1",folder/"maps/info.png",fail=True)
    grid=folder/"maps/grid A.png"
    # Let the system JPEG encoder supply test bytes. Compare the same bytes
    # through both glTF storage paths without assuming a lossless codec.
    jpeg=folder/"maps/card.jpg"
    subprocess.run(["sips","-s","format","jpeg",grid,"--out",jpeg],check=True,stdout=subprocess.DEVNULL)
    doc=deepcopy(source)
    doc["images"][0]["uri"]="maps/card.jpg"
    test.write_text(json.dumps(doc))
    external=convert(test)
    assert external["report"]["maps"][0]["status"]=="resolved"
    doc["images"][0]["uri"]="data:image/jpeg;base64,"+base64.b64encode(jpeg.read_bytes()).decode()
    test.write_text(json.dumps(doc))
    embedded=convert(test)
    assert embedded["report"]["maps"][0]["status"]=="embedded"
    assert external["snapshot"]==embedded["snapshot"]
    assert film(external["snapshot"],"jpeg")!=original["Cards"]
    backup=grid.read_bytes()
    grid.unlink()
    for path in (paper,cards):
        assert convert(path)["report"]["maps"][0]["status"]=="missing"
        assert convert(path,"--relink","0",folder/"maps/info.png")["report"]["maps"][0]["status"]=="relinked"
    grid.symlink_to(folder/"maps/info.png")
    assert convert(paper)["report"]["maps"][0]["status"]=="outside"
    grid.unlink()
    grid.write_bytes(backup)
    other={"obj":dict(normals="flat",units="ft",up_axis="z",colour_space="srgb",view="top",textures="ignore"),
           "gltf":dict(shading="diffuse",uv_transform="identity",units="cm",up_axis="z",view="top",textures="ignore",camera=0)}
    replay={}
    for kind,path in (("obj",paper),("gltf",cards)):
        flags=[a for key,value in other[kind].items() for a in ("--"+key.replace("_","-"),str(value))]
        result=convert(path,*flags)
        replay[kind]=film(result["snapshot"],"replay-"+kind)
        assert replay[kind]!=original[path.stem]
    launch=[sys.executable,ROOT/"tools/mote_mcp.py","--scene",paper,"--scene",cards,"--scene",bound,"--scene",placed,
            "--texture","srgb",folder/"maps/info.png","--texture","raw",grid]
    with subprocess.Popen(launch,cwd=work,text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        try:
            client=Client(proc)
            client.send("initialize",dict(protocolVersion="2025-11-25",capabilities={},clientInfo=dict(name="exchange",version="1")))
            client.send("notifications/initialized",notify=True)
            tools={t["name"]:t for t in client.send("tools/list")["tools"]}
            assert "mote_import_3ds" not in tools
            assert client.call("info")["origins"]==dict(Paper="obj_snapshot",Cards="gltf_snapshot",Bound="gltf_snapshot",Placed="gltf_snapshot")
            shutil.rmtree(folder)
            def render(label,revision):
                job=client.call("render",scene=label,revision=revision,width=160,height=100,spp=32,format="raw")["job"]
                assert client.wait(job)["state"]=="complete"
                return client.read(job,"rgba")
            for kind,path in (("obj",paper),("gltf",cards),("gltf",bound)):
                tool="import_"+kind
                label=path.stem
                fields=tools["mote_"+tool]["inputSchema"]["properties"]
                assert client.call("describe",section=tool)[tool]==schema[tool]
                assert all(fields[k]==v for k,v in schema[tool].items())
                preview=client.call(tool,scene=label,dry_run=True)
                assert preview["report"]==originals[path]["report"] and preview["revision"] is None
                assert json.loads(client.snapshot(label))==originals[path]["snapshot"]
                for bad in (dict(units="yd"),dict(path="file"),dict(view="x"),dict(relink=[dict(material=0,texture="unknown")])):
                    client.call(tool,scene=label,error=True,**bad)
                edited=client.call(tool,scene=label,**other[kind])
                assert edited["report"]["settings"]==other[kind]
                assert render(label,edited["revision"])==replay[kind]
                linked=client.call(tool,scene=label,relink=[dict(material=0,texture="info")])
                assert linked["report"]["maps"][0]["status"]=="relinked"
                assert render(label,linked["revision"])!=original[label]
                if layered and kind=="gltf":
                    result=client.call(tool,scene=label,relink_packed=[dict(material=0,texture="grid A")])
                    assert result["report"]["maps"][1]["status"]=="relinked"
                    assert render(label,result["revision"])!=original[label]
                assert render(label,0)==original[label]
            for label in ("Cards","Bound"):
                for value in (True,-1,.5,4,4097):
                    client.call("import_gltf",scene=label,view="camera",camera=value,error=True)
                client.call("import_gltf",scene=label,view="top",camera=2,error=True)
                before=client.call("import_gltf",scene=label,view="camera",camera=2,dry_run=True)
                assert before["revision"] is None and before["report"]["cameras"]==views
                right=client.call("import_gltf",scene=label,view="camera",camera=2)
                assert right["report"]["settings"]["camera"]==right["report"]["selected"]==2
                assert render(label,right["revision"])==camera_frame
                assert render(label,0)==original[label]
            assert render("Placed",0)==placed_frame
            client.call("import_gltf",scene="Placed",uv_transform="bogus",error=True)
            reset=client.call("import_gltf",scene="Placed",uv_transform="identity")
            assert reset["report"]["settings"]["uv_transform"]=="identity"
            assert not reset["report"]["maps"][0]["placement"]["applied"]
            assert render("Placed",reset["revision"])==original["Cards"]
            assert render("Placed",0)==placed_frame
            client.call("import_gltf",scene="Paper",error=True)
            print("OBJ, glTF, GLB frozen assets, validation, readback and exact MCP replay PASS")
        finally:
            proc.stdin.close()
            assert proc.wait(timeout=10)==0
