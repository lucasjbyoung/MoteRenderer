"""Exercise graph interchange and OpenPBR directly, then via the public MCP client."""
from array import array
from contextlib import contextmanager
import json
import math
from pathlib import Path
import runpy
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
STUDIO=ROOT/"fixtures/studio.mote"
KIND="open_pbr_surface"


def plate():
    s=runpy.run_path(str(ROOT/"fixtures/weave.py"))["scene"](8)
    s.update(width=32,height=16)
    s["camera"].update(right=[.45,0,0],up=[0,.22,0])
    del s["meshes"][0]["normals"]
    return s


def rgb(raw):
    return [v for i,v in enumerate(array("f",raw)) if i%4!=3]


def compare(cpu,metal,label):
    x,y=rgb(cpu),rgb(metal)
    assert all(math.isfinite(i) and i>=0 for i in x+y)
    error=math.sqrt(sum((a-b)**2 for a,b in zip(x,y))/sum(v*v for v in x))
    print(f"{label} CPU/Metal linear L2 {error:.9g}",flush=True)
    assert error<.01


def cases():
    # Every exposed parameter is varied independently with the prerequisites
    # for its layer active. Fields absent in one variation use SDK defaults.
    base=dict(base_color=[.62,.25,.05],specular_roughness=.4,base_diffuse_roughness=.5,
              specular_roughness_anisotropy=.6,base_metalness=.35)
    yield base,dict(base_color=[.19,.69,.08],base_weight=.25,base_diffuse_roughness=.9,base_metalness=.82,
                    specular_weight=.25,specular_color=[.84,.4,.25],specular_roughness=.8,
                    specular_roughness_anisotropy=.05,specular_ior=2,geometry_normal=[0,1,1],
                    geometry_tangent=[0,1,0],geometry_opacity=.52)
    yield dict(base,coat_weight=.75,coat_roughness=.3,coat_roughness_anisotropy=.65),dict(
        coat_color=[.9,.45,.2],coat_weight=.2,coat_roughness=.55,coat_roughness_anisotropy=.15,
        coat_ior=1.35,coat_darkening=.15,geometry_coat_normal=[0,1,1],geometry_coat_tangent=[0,1,0])
    yield dict(base,fuzz_weight=.65,thin_film_weight=.95,emission_luminance=.25),dict(
        fuzz_weight=.2,fuzz_roughness=.3,fuzz_color=[.1,.45,.9],thin_film_weight=.2,
        thin_film_ior=1.9,thin_film_thickness=.268,emission_luminance=.5,emission_color=[.6,.15,.3])
    yield dict(transmission_weight=.92,transmission_color=[.4,.6,.83],transmission_depth=.62,
               transmission_dispersion_scale=.78,transmission_scatter=[.18,.3,.23],specular_roughness=.29),dict(
        transmission_weight=.5,transmission_color=[.2,.7,.3],transmission_depth=1.5,transmission_scatter=[.45,.4,.8],
        transmission_scatter_anisotropy=.61,transmission_dispersion_scale=.1,
        transmission_dispersion_abbe_number=35,geometry_thin_walled=True)
    yield dict(subsurface_weight=.87,subsurface_radius=.29,subsurface_color=[.8,.5,.3]),dict(
        subsurface_weight=.14,subsurface_radius=.52,subsurface_color=[.2,.3,.7],
        subsurface_radius_scale=[.5,.2,.9],subsurface_scatter_anisotropy=.55)


def exercise(work,Client,command):
    @contextmanager
    def client(scene,*flags):
        with subprocess.Popen([sys.executable,ROOT/"tools/mote_mcp.py","--scene",scene,*flags],
                              cwd=work,text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as p:
            try:
                c=Client(p)
                c.send("initialize",dict(protocolVersion="2025-11-25",capabilities={},clientInfo=dict(name="pbr",version="1")))
                c.send("notifications/initialized",notify=True)
                yield c
            finally:
                p.stdin.close()
                assert p.wait(timeout=10)==0

    serial=0
    def direct(doc,backend="cpu",spp=32,options=(),fmt="raw"):
        nonlocal serial
        serial+=1
        dest=work/f"pbr{serial}"
        scene=work/"pbr.mote"
        scene.write_text(json.dumps(doc))
        log=command("render",scene,"--backend",backend,"--output",dest,"--spp",str(spp),"--format",fmt,*options)
        if backend=="metal":
            assert "Metal OpenPBR instructions=" in log and "Mote Metal samples=[" in log
        return (dest/"frame.rgba").read_bytes()

    def request(c,rev,scene="studio",backend="cpu",**opts):
        job=c.call("render",scene=scene,revision=rev,format="raw",backend=backend,**opts)["job"]
        status=c.wait(job)
        assert status["state"]=="complete",status
        return c.read(job,"rgba")

    from pattern_chart import chart
    strip,expected=chart()
    subprocess.run([ROOT/"build/pbr/env/bin/python",ROOT/"tests/materialx_roundtrip.py"],cwd=work,check=True)
    recovered=json.loads((work/"chart.mote").read_bytes())
    with client(STUDIO) as c:
        ops={m["nodes"]["value"]["op"] for m in strip["materials"]}
        assert ops==c.call("describe",section="openpbr")["openpbr"]["patterns"].keys()
        changes=[dict(op="replace" if k!="textures" else "add",path="/"+k,value=v) for k,v in strip.items()]
        changes.append(dict(op="remove",path="/light"))
        rev=c.call("edit",scene="studio",changes=changes)["revision"]
        for backend in ("cpu","metal"):
            data=request(c,rev,backend=backend,spp=8)
            assert data==direct(strip,backend,8)==direct(recovered,backend,8)
            differences=[abs(a-b) for a,b in zip(rgb(data),expected)]
            for i,e in enumerate(differences):
                assert e<2e-5,(i//3,strip["materials"][i//3],rgb(data)[i],expected[i])
            print(f"{len(ops)} patterns {backend} max channel error {max(differences):.9g}")
    # A literal mesh emitter must arrive unweighted, including when it is the only light.
    s=plate()
    s.pop("light")
    s["materials"]=[dict(kind=KIND,inputs=dict(emission_color=[1,.5,.25],emission_luminance=4))]
    x=direct(s,spp=8)
    assert list(array("f",x))==[4,2,1,1]*(32*16)
    assert direct(s,"metal",8)==x
    s["materials"][0]["inputs"]["geometry_opacity"]=.25
    x=direct(s,"cpu",512)
    assert direct(s,"metal",512)==x
    mean=sum(array("f",x)[::4])/512
    # Four times Bernoulli(1/4), 262144 trials. Five sigma is about .017.
    assert abs(mean-1)<.018,mean
    print(f"OpenPBR emission, quarter coverage mean red {mean:.8f} PASS")
    s["materials"][0]["inputs"]["geometry_opacity"]=0
    assert not any(rgb(direct(s)))
    s["materials"]=[dict(kind=KIND,inputs=dict(base_color=[.75,.5,.25],specular_weight=0))]
    s["environment"]=dict(width=1,height=1,pixels=[[1,1,1]],sampling="bsdf")
    furnace=direct(s,"cpu",64)
    assert max(abs(a-b) for a,b in zip(rgb(furnace),[.75,.5,.25]*512))<1e-5
    compare(furnace,direct(s,"metal",64),"White furnace, pure base")
    used=set()
    for i,(base,edits) in enumerate(cases()):
        with client(STUDIO) as c:
            spec=c.call("describe",section="openpbr")["openpbr"]
            assert spec["definition"]=="1.1.2" and len(spec["sockets"])==41
            m=dict(kind=KIND,inputs=base)
            op=dict(op="replace",path="/materials/1",value=m)
            rev=c.call("edit",scene="studio",changes=[op])["revision"]
            res=c.call("inspect",scene="studio",revision=rev,path="/materials/1/inputs",view="resolved")["value"]
            for key,f in spec["sockets"].items():
                if "default" in f:
                    assert res[key]==base.get(key,f["default"]),key
            opts=dict(width=40,height=30,spp=64)
            doc=json.loads(STUDIO.read_text())
            doc.update(width=40,height=30,environment=dict(width=2,height=1,pixels=[[.1,.32,.93],[.61,.2,.1]]))
            doc["materials"][1]=m
            rev=c.call("edit",scene="studio",revision=rev,changes=[
                dict(op="add",path="/environment",value=doc["environment"])])["revision"]
            original=request(c,rev,**opts)
            assert original==direct(doc,spp=64)
            gpu=request(c,rev,backend="metal",**opts)
            assert gpu==direct(doc,"metal",64)
            compare(original,gpu,"OpenPBR family "+str(i))
            for name,v in edits.items():
                used.add(name)
                path="/materials/1/inputs/"+name
                op=dict(op="replace" if name in base else "add",path=path,value=v)
                c.call("edit",scene="studio",revision=rev,changes=[dict(op,value="invalid")],error=True)
                changed=c.call("edit",scene="studio",revision=rev,changes=[op])["revision"]
                assert c.call("inspect",scene="studio",revision=changed,path=path)["value"]==v
                diff=request(c,changed,**opts)
                assert diff!=original, name
                undo=dict(op="replace",path=path,value=base[name]) if name in base else dict(op="remove",path=path)
                restored=c.call("edit",scene="studio",revision=changed,changes=[undo])["revision"]
                assert request(c,restored,**opts)==original,name
    assert used==spec["sockets"].keys(),used^spec["sockets"].keys()
    print("All 41 socket edits, invalid edits, effects and individual reset/replay PASS")

    py=ROOT/"build/pbr/env/bin/python"
    script=ROOT/"tools/materialx_io.py"
    fixture=ROOT/"fixtures/porcelain.mtlx"
    target=work/"porcelain.mote"
    def xml_cli(*args):
        return subprocess.check_output([py,script,*args],cwd=work,text=True)
    target.write_text(xml_cli("apply",fixture,"--scene",STUDIO,"--index","1"))
    doc=json.loads(target.read_bytes())
    with client(STUDIO) as c:
        def mx(action,**args):
            return c.call("materialx",scene="studio",action=action,**args)
        lib=mx("library")
        assert lib==json.loads(xml_cli("library")) and "colorcorrect" in lib["expanded"]
        specs=mx("library",category=KIND)
        assert specs==json.loads(xml_cli("library","--category",KIND))
        assert set(specs["definitions"][0]["inputs"])==used
        mx("library",category="absent",error=True)
        xml=fixture.read_text()
        report=mx("inspect",xml=xml)
        assert report==json.loads(xml_cli("inspect",fixture))
        assert report["material"]==doc["materials"][1]
        assert mx("apply",index=1,xml=xml,dry_run=True)["revision"] is None
        assert not c.call("info")["revisions"]
        for broken in (xml.replace("0.875","inf"),xml.replace('name="coat_weight"','name="coat_roughness"'),
                       xml.replace('nodename="base"','nodename="enamel"'),xml.replace("glaze","missing",1),
                       xml.replace("<constant ","<bogus "),xml.replace("</constant>","</bogus>"),
                       xml.replace('<nodegraph','<include href="absent"/><nodegraph'),
                       xml.replace('type="float" value="0.75"','type="color3" value="0,0,0"')):
            mx("apply",index=1,xml=broken,error=True)
        assert not c.call("info")["revisions"]
        rev=mx("apply",index=1,xml=xml)["revision"]
        for backend in ("cpu","metal"):
            assert request(c,rev,backend=backend)==direct(doc,backend)
        exported=mx("export",index=1,revision=rev)
        assert exported["xml"]==xml_cli("export","--scene",target,"--index","1").strip()
        restored=mx("apply",index=1,xml=exported["xml"])["revision"]
        assert request(c,restored)==request(c,rev)
        edit=dict(op="replace",path="/materials/1/nodes/glaze__enamel/inputs/mix",value=.1)
        alt=c.call("edit",scene="studio",revision=rev,changes=[edit])["revision"]
        assert request(c,alt)!=request(c,rev)
        for value in ({"node":"glaze__enamel"},{"node":"missing"}):
            c.call("edit",scene="studio",revision=rev,changes=[dict(edit,value=value)],error=True)
        c.call("edit",scene="studio",revision=rev,changes=[
            dict(edit,path="/materials/1/inputs/coat_weight",value={"node":"glaze__base"})],error=True)
        print("MaterialX 1.39.6 nodegraph, interface, import, export, graph errors and MCP PASS")

    if "exr=1" in command("info"):
        source=plate()
        source.pop("light")
        source["materials"]=[dict(kind=KIND,inputs=dict(emission_luminance=4,emission_color=[1,.5,.25]))]
        direct(source,spp=1,fmt="all")
        image=work/f"pbr{serial}/frame.exr"
        tex=json.loads(command("texture",image,"--space","hdr"))
        assert tex["space"]=="hdr" and tex["tiles"][0]["pixels"]==[[4,2,1]]*512
        command("texture",image,"--space","srgb",fail=True)
        scene=work/"textured.mote"
        scene.write_text(json.dumps(source))
        xml="""<materialx version="1.39">
          <image name="ink" type="color3">
            <input name="file" type="filename" value="ink.&lt;UDIM&gt;.png" colorspace="srgb_tx"/>
          </image>
          <image name="glow" type="color3">
            <input name="file" type="filename" value="glow.exr" colorspace="lin_rec709"/>
          </image>
          <extract name="watts" type="float">
            <input name="in" type="color3" nodename="glow"/>
            <input name="index" type="integer" value="0"/>
          </extract>
          <open_pbr_surface name="p" type="surfaceshader">
            <input name="emission_color" type="color3" nodename="ink"/>
            <input name="emission_luminance" type="float" nodename="watts"/>
          </open_pbr_surface>
          <surfacematerial name="m" type="material">
            <input name="surfaceshader" type="surfaceshader" nodename="p"/>
          </surfacematerial>
        </materialx>"""
        with client(scene,"--texture","hdr",image) as c:
            base=c.call("edit",scene="textured",changes=[dict(op="add",path="/textures/-",texture="frame")])["revision"]
            params=dict(scene="textured",revision=base)
            desc=c.call("materialx",action="inspect",xml=xml,**params)
            assert desc["images"][0]["udim"] and desc["images"][1]["space"]=="linear"
            bindings=[dict(node="ink",index=0),dict(node="glow",index=3)]
            c.call("materialx",action="apply",xml=xml,bindings=bindings[:1],error=True,**params)
            c.call("materialx",action="apply",xml=xml,bindings=[bindings[0],dict(node="glow",index=1)],error=True,**params)
            rev=c.call("materialx",action="apply",xml=xml,bindings=bindings,**params)["revision"]
            source["textures"].append(tex)
            scene.write_text(json.dumps(source))
            path=work/"ink.mtlx"
            path.write_text(xml)
            translated=json.loads(xml_cli("apply",path,"--scene",scene,"--bind","ink=0","--bind","glow=3"))
            exported=c.call("materialx",scene="textured",revision=rev,action="export")
            copied=c.call("materialx",action="apply",xml=exported["xml"],bindings=exported["bindings"],**params)["revision"]
            for backend in ("cpu","metal"):
                raw=request(c,rev,"textured",backend,spp=8)
                assert raw==direct(translated,backend,8)==request(c,copied,"textured",backend,spp=8)
                assert max(rgb(raw))>2
            print("MaterialX UDIM + HDR surface texture roles, binding and XML replay PASS")

    # Mip selection follows the transformed UV, including rotation and scale.
    check=plate()
    check.pop("light")
    check["textures"]=[dict(width=2,height=2,space="linear",filter="trilinear",
                        tiles=[dict(number=1001,pixels=[[v]*3 for v in (0,1,1,0)])])]
    graph=dict(uv=dict(op="texcoord",type="vector2",inputs={}),
               turn=dict(op="rotate2d",type="vector2",inputs={"in":{"node":"uv"},"amount":45}),
               tile=dict(op="multiply",type="vector2",inputs=dict(in1={"node":"turn"},in2=256)),
               grid=dict(op="image",type="color3",inputs=dict(texture=0,texcoord={"node":"tile"})))
    check["materials"]=[dict(kind=KIND,nodes=graph,inputs=dict(emission_color={"node":"grid"},emission_luminance=1))]
    scene=work/"checker.mote"
    scene.write_text(json.dumps(check))
    with client(scene) as c:
        ptr="/materials/0/nodes/tile/inputs/in2"
        op=dict(op="replace",path=ptr,value=1)
        c.call("edit",scene="checker",changes=[dict(op,value=[1,2,3])],error=True)
        alt=c.call("edit",scene="checker",changes=[op])["revision"]
        reset=c.call("edit",scene="checker",revision=alt,changes=[dict(op,value=256)])["revision"]
        for backend in ("cpu","metal"):
            pixels=request(c,0,"checker",backend,spp=4)
            assert rgb(pixels)==[.5]*(32*16*3)
            assert pixels==direct(check,backend,4)==request(c,reset,"checker",backend,spp=4)
            assert pixels!=request(c,alt,"checker",backend,spp=4)
        print("Affine MaterialX UV minification, edit and raw replay PASS")

    bands=runpy.run_path(str(ROOT/"fixtures/bands.py"))["bands"]
    scene=work/"bands.mote"
    scene.write_text(json.dumps(bands()))
    with client(scene) as c:
        ptr="/textures/0/filter"
        change=dict(op="replace",path=ptr,value="anisotropic32")
        c.call("edit",scene="bands",changes=[change],error=True)
        methods=c.call("describe",section="snapshot")["snapshot"]["properties"]["textures"]["items"]["properties"]["filter"]
        assert methods["default"]=="trilinear"
        variants=[name for name in methods["enum"] if name.startswith("anisotropic")]
        assert variants==["anisotropic2","anisotropic4","anisotropic8","anisotropic16"]
        for backend in ("cpu","metal"):
            expected=rgb(direct(bands(method="linear",averaged=True),backend,8))
            base=request(c,0,"bands",backend,spp=8)
            errors=[]
            for name in ["trilinear",*variants]:
                rev=c.call("edit",scene="bands",changes=[dict(change,value=name)])["revision"]
                assert c.call("inspect",scene="bands",revision=rev,path=ptr)["value"]==name
                result=request(c,rev,"bands",backend,spp=8)
                assert result==direct(bands(method=name),backend,8)
                errors.append(math.sqrt(sum((x-y)**2 for x,y in zip(rgb(result),expected))/len(expected)))
            assert all(a>b for a,b in zip(errors,errors[1:])) and errors[-1]<1.e-5,errors
            reset=c.call("edit",scene="bands",revision=rev,changes=[dict(change,value="trilinear")])["revision"]
            assert request(c,reset,"bands",backend,spp=8)==base
            print("Anisotropic RGB RMS vs integrated bands",backend,errors)

    scene=work/"aged.mote"
    base=plate()
    base["textures"][0]["filter"]="anisotropic8"
    scene.write_text(json.dumps(base))
    patina=ROOT/"fixtures/patina.mtlx"
    painted=json.loads(xml_cli("apply",patina,"--scene",scene))
    with client(scene) as c:
        rev=c.call("materialx",scene="aged",action="apply",xml=patina.read_text())["revision"]
        cpu=request(c,rev,"aged","cpu",spp=32)
        gpu=request(c,rev,"aged","metal",spp=32)
        assert cpu==direct(painted) and gpu==direct(painted,"metal")
        compare(cpu,gpu,"Procedural patina")
        for node,key,value,bad in (("grain","amplitude",.85,False),("grain","octaves",6,9),
                                  ("grain","lacunarity",3.,-1),("grain","diminish",.7,1.1),
                                  ("cells","jitter",.14,1.01),("cells","style",1,2)):
            path=f"/materials/0/nodes/{node}/inputs/{key}"
            original=painted["materials"][0]["nodes"][node]["inputs"][key]
            assert c.call("inspect",scene="aged",revision=rev,path=path)["value"]==original
            op=dict(op="replace",path=path,value=value)
            c.call("edit",scene="aged",revision=rev,changes=[dict(op,value=bad)],error=True)
            change=c.call("edit",scene="aged",revision=rev,changes=[op])["revision"]
            assert c.call("inspect",scene="aged",revision=change,path=path)["value"]==value
            assert request(c,change,"aged","metal",spp=32)!=gpu
            reset=c.call("edit",scene="aged",revision=change,changes=[dict(op,value=original)])["revision"]
            assert request(c,reset,"aged","metal",spp=32)==gpu
        print("MaterialX procedural controls, invalid edits and exact replay PASS")

    satin=ROOT/"fixtures/satin.mtlx"
    converted=json.loads(xml_cli("apply",satin,"--scene",STUDIO,"--index","1","--standard-surface","convert"))
    with client(STUDIO) as c:
        xml=satin.read_text()
        config=dict(scene="studio",index=1,action="apply",xml=xml)
        c.call("materialx",**config,error=True)
        c.call("materialx",**config,standard_surface="ignore",error=True)
        config["standard_surface"]="convert"
        info=c.call("materialx",**dict(config,action="inspect"))
        assert info["conversions"][0]["source"]=="ND_standard_surface_surfaceshader"
        inputs=info["material"]["inputs"]
        assert inputs["base_weight"]==1 and inputs["fuzz_weight"]=={"node":"components__outr"}
        for broken in (xml.replace('output="outr"','output="absent"'),
                       xml.replace('name="sheen_roughness"','name="specular_rotation"')):
            c.call("materialx",**dict(config,xml=broken),error=True)
        rev=c.call("materialx",**config)["revision"]
        exported=c.call("materialx",scene="studio",revision=rev,action="export",index=1)
        restore=c.call("materialx",scene="studio",index=1,action="apply",xml=exported["xml"])["revision"]
        baseline={}
        for backend in ("cpu","metal"):
            f=request(c,rev,backend=backend)
            baseline[backend]=f
            assert f==direct(converted,backend)==request(c,restore,backend=backend)
        compare(baseline["cpu"],baseline["metal"],"Converted Standard Surface")
        change=dict(op="replace",path="/materials/1/nodes/components__outr/inputs/index",value=1)
        alt=c.call("edit",scene="studio",revision=rev,changes=[change])["revision"]
        assert request(c,alt)!=baseline["cpu"]
        reset=c.call("edit",scene="studio",revision=alt,changes=[dict(change,value=0)])["revision"]
        assert request(c,reset)==baseline["cpu"]
        print("Explicit Standard Surface conversion, multi-output selection and XML replay PASS")

    finishes=ROOT/"fixtures/finishes.mtlx"
    xml=finishes.read_text()
    with client(STUDIO) as c:
        def looks(action,**opts):
            return c.call("materialx",scene="studio",action=action,**opts)
        spec=c.call("describe",section="openpbr")["openpbr"]["looks"]
        assert spec["overlap"]=="reject" and spec["default_geometry"]=="/instances/i{index}"
        catalog=looks("looks",xml=xml)
        assert catalog==json.loads(xml_cli("looks",finishes))
        assert set(catalog["looks"])=={"gallery","night","detail"} and len(catalog["collections"])==1
        opts=dict(xml=xml,look="gallery")
        plan=looks("inspect",**opts)
        assert plan==json.loads(xml_cli("inspect",finishes,"--look","gallery","--scene",STUDIO))
        assert [(e["instance"],e["terminal"]) for e in plan["assignments"]]==[(0,"blue"),(1,"polished")]
        assert looks("apply",dry_run=True,**opts)["revision"] is None
        paths=[dict(instance=1,path="/World/Sculpture/Pyramid")]
        for invalid in (dict(index=0),dict(look="absent"),dict(look="detail"),dict(terminal="blue"),
                        dict(geometry=paths+paths),dict(geometry=[dict(instance=1,path="relative")]),
                        dict(xml=xml.replace(' excludegeom="/instances/i1"','')),
                        dict(xml=xml.replace('value="0.29"','value="2.25"')),
                        dict(xml=xml.replace('collection="stand"','collection="absent"')),
                        dict(xml=xml.replace('name="gallery"','name="gallery" inherit="gallery"'))):
            looks("apply",**dict(opts,**invalid),error=True)
        assert not c.call("info")["revisions"]
        rev=looks("apply",**opts)["revision"]
        scene=json.loads(xml_cli("apply",finishes,"--look","gallery","--scene",STUDIO))
        assert len(scene["materials"])==4
        assert c.call("inspect",scene="studio",revision=rev,path="/instances")["value"]==scene["instances"]
        assert json.loads(c.snapshot("studio",rev))==scene
        assert c.snapshot("studio")==STUDIO.read_bytes()
        old=request(c,0)
        exported=looks("export",look="replay",revision=rev)
        target=work/"gallery.mote"
        target.write_text(json.dumps(scene))
        assert exported["xml"]==xml_cli("export","--scene",target,"--look","replay").strip()
        assert not exported["bindings"]
        reset=looks("apply",look="replay",xml=exported["xml"])["revision"]
        baseline={}
        for backend in ("cpu","metal"):
            baseline[backend]=request(c,rev,backend=backend)
            assert baseline[backend]==direct(scene,backend)==request(c,reset,backend=backend)
        compare(baseline["cpu"],baseline["metal"],"MaterialX gallery look")
        mono=looks("apply",xml=xml,look="night")["revision"]
        assert [i["material"] for i in c.call("inspect",scene="studio",revision=mono,path="/instances")["value"]]==[2,2]
        detail=dict(xml=xml,look="detail",geometry=paths)
        assert looks("inspect",**detail)["unchanged"]==[0]
        partial=looks("apply",**detail)["revision"]
        mapped=json.loads(xml_cli("apply",finishes,"--look","detail","--scene",STUDIO,"--geom","1=/World/Sculpture/Pyramid"))
        assert mapped["instances"][0]["material"]==0
        assert request(c,partial)==direct(mapped)
        looks("export",look="mixed",revision=partial,error=True)
        assert len({old,baseline["cpu"],request(c,mono),request(c,partial)})==4
        assert request(c,0)==old and request(c,rev)==baseline["cpu"]
        print("Look assignment, collections, geometry overrides, atomic failure and export replay PASS")

    # Check the direction of the SDK matrix, nonlinear transfer and both sides
    # of the sRGB toe against primary coordinates, independent of the SDK.
    from colour import linear,REC709,DISPLAY_P3,REC2020
    chip=ROOT/"fixtures/displayp3.mtlx"
    patch=plate()
    patch.pop("light")
    patch["materials"]=[dict(kind=KIND,inputs=dict(emission_luminance=1))]
    scene=work/"chip.mote"
    scene.write_text(json.dumps(patch))
    xml=chip.read_text()
    with client(scene) as c:
        def transform(action,**args):
            return c.call("materialx",scene="chip",action=action,**args)
        assert len(transform("library")["colour_transforms"])==14
        assert len(transform("library",category="transformmatrix")["definitions"])==2
        transform("apply",xml=xml.replace("srgb_displayp3","bad_space"),error=True)
        for prefix,space,encoded in (("srgb_displayp3",DISPLAY_P3,True),("lin_displayp3",DISPLAY_P3,False),
                                      ("lin_rec2020_scene",REC2020,False),("srgb_texture",REC709,True)):
            desc=xml.replace("srgb_displayp3",prefix)
            rev=transform("apply",xml=desc)["revision"]
            exported=transform("export",revision=rev)
            again=transform("apply",xml=exported["xml"])["revision"]
            tone=[.58,.37,.74]
            expected=linear(tone,space,encoded)
            pointer="/materials/0/nodes/chip/inputs/value"
            change=dict(op="replace",path=pointer,value=[.04,.041,.06])
            altered=c.call("edit",scene="chip",revision=rev,changes=[change])["revision"]
            rejected=dict(change,value=[.1,.2])
            c.call("edit",scene="chip",revision=rev,changes=[rejected],error=True)
            assert c.call("inspect",scene="chip",revision=altered,path=pointer)["value"]==change["value"]
            low=linear(change["value"],space,encoded)
            errors=[]
            for backend in ("cpu","metal"):
                normal=request(c,rev,"chip",backend,spp=4)
                dark=request(c,altered,"chip",backend,spp=4)
                assert normal!=dark and normal==request(c,again,"chip",backend,spp=4)
                for raw,ref in ((normal,expected),(dark,low)):
                    errors.append(max(abs(a-b) for a,b in zip(rgb(raw),ref*512)))
                if prefix=="srgb_displayp3":
                    assert normal==direct(json.loads(xml_cli("apply",chip,"--scene",scene)),backend,4)
            print(f"MaterialX {prefix} maximum channel error {max(errors):.9g}",flush=True)
            assert max(errors)<2e-6,errors

    scene=work/"checker.mote"
    placement=ROOT/"fixtures/placement.mtlx"
    xml=placement.read_text()
    with client(scene) as c:
        def placed(action,**args):
            return c.call("materialx",scene="checker",action=action,**args)
        plan=placed("inspect",xml=xml,look="printed")
        assert [i["node"] for i in plan["images"]]==["ink"]
        bindings=[dict(node="ink",index=0)]
        opts=dict(look="printed",bindings=bindings,xml=xml)
        placed("apply",xml=xml,look="printed",error=True)
        placed("apply",**dict(opts,xml=xml.replace('0.125, 0.25, 1','1')),error=True)
        placed("apply",**dict(opts,bindings=bindings+[dict(node="unused",index=0)]),error=True)
        rev=placed("apply",**opts)["revision"]
        projected=json.loads(xml_cli("apply",placement,"--scene",scene,"--look","printed","--bind","ink=0"))
        exported=placed("export",revision=rev,look="reprint")
        assert len(exported["bindings"])==1
        restored=placed("apply",**exported)["revision"]
        small=xml.replace("32, 0, 0, 0, 32","1, 0, 0, 0, 1").replace("0.125, 0.125","1, 1")
        alt=placed("apply",**dict(opts,xml=small))["revision"]
        for backend in ("cpu","metal"):
            f=request(c,rev,"checker",backend,spp=4)
            assert rgb(f)==[.5]*1536
            assert f==direct(projected,backend,4)==request(c,restored,"checker",backend,spp=4)
            assert f!=request(c,alt,"checker",backend,spp=4)
        print("Textured look, matrix UV derivatives and rebound export PASS")

        tiled="""<materialx version="1.39">
          <tiledimage name="ink" type="color3">
            <input name="file" type="filename" value="check"/>
            <input name="uvtiling" type="vector2" value="2, 2"/>
            <input name="uvoffset" type="vector2" value=".1, .2"/>
            <input name="realworldimagesize" type="vector2" value="0.5, 0.5"/>
            <input name="realworldtilesize" type="vector2" value="64, 64"/>
          </tiledimage>
          <surface_unlit name="plate" type="surfaceshader">
            <input name="emission_color" type="color3" nodename="ink"/>
            <input name="emission" type="float" value="2"/>
          </surface_unlit>
          <surfacematerial name="m" type="material">
            <input name="surfaceshader" type="surfaceshader" nodename="plate"/>
          </surfacematerial>
        </materialx>"""
        assert placed("inspect",xml=tiled)["conversions"][0]["mode"]=="emission_only"
        for invalid in (tiled.replace("0.5, 0.5","0, 0"),tiled.replace('name="emission"','name="transmission"')):
            placed("apply",xml=invalid,bindings=bindings,error=True)
        rev=placed("apply",xml=tiled,bindings=bindings)["revision"]
        copy=placed("apply",**placed("export",revision=rev))["revision"]
        change=dict(op="replace",path="/materials/0/nodes/ink__realworldtilesize/inputs/in2",value=[.25,.25])
        alt=c.call("edit",scene="checker",revision=rev,changes=[change])["revision"]
        for backend in ("cpu","metal"):
            f=request(c,rev,"checker",backend,spp=4)
            assert rgb(f)==[1.]*1536
            assert f==request(c,copy,"checker",backend,spp=4)!=request(c,alt,"checker",backend,spp=4)
        print("Unlit tiled image, physical scale and XML replay PASS")

    with client(STUDIO) as c:
        # An unlit material with view-dependent emission and procedural object coordinates.
        xml="""<materialx version="1.39">
          <facingratio name="edge" type="float">
            <input name="faceforward" type="boolean" value="false"/>
          </facingratio>
          <unifiednoise3d name="texture" type="float">
            <input name="freq" type="vector3" value="2,4,8"/>
            <input name="type" type="integer" value="0"/>
          </unifiednoise3d>
          <multiply name="amount" type="float">
            <input name="in1" type="float" nodename="edge"/>
            <input name="in2" type="float" nodename="texture"/>
          </multiply>
          <surface_unlit name="display" type="surfaceshader">
            <input name="emission" type="float" nodename="amount"/>
          </surface_unlit>
          <surfacematerial name="m" type="material">
            <input name="surfaceshader" type="surfaceshader" nodename="display"/>
          </surfacematerial>
        </materialx>"""
        def apply(xml):
            return c.call("materialx",scene="studio",action="apply",index=1,xml=xml)["revision"]
        rev=apply(xml)
        alt=apply(xml.replace('unifiednoise3d','unifiednoise2d').replace('type="vector3" value="2,4,8"',
                        'type="vector2" value="2,4"').replace('<unifiednoise2d name="texture" type="float">',
                        '<unifiednoise2d name="texture" type="float"><input name="texcoord" type="vector2" value=".6,.1"/>'))
        exported=c.call("materialx",scene="studio",action="export",revision=rev,index=1)
        restored=apply(exported["xml"])
        for n in (rev,alt):
            first=request(c,n)
            gpu=request(c,n,backend="metal")
            compare(first,gpu,"View-dependent unlit pattern")
            if n==rev:
                assert first==request(c,restored) and gpu==request(c,restored,backend="metal")
        assert request(c,rev)!=request(c,alt)
        assert rgb(request(c,rev))[(60*160+80)*3]>0
        print("View direction, facing ratio and unified noise replay PASS")

    # Front and back interfaces, a finite path budget and channel-dependent
    # transmittance. At most four pairs of internal reflections can escape.
    from statistics import fmean,pstdev
    slab=runpy.run_path(str(ROOT/"fixtures/absorption.py"))["scene"]
    path=work/"slab.mote"
    path.write_text(json.dumps(slab()))
    with client(path) as c:
        width="/instances/0/transform/2/2"
        changed=c.call("edit",scene="slab",changes=[dict(op="replace",path=width,value=.25)])["revision"]
        for op in (dict(op="add",path="/materials/0/inputs/geometry_opacity",value=.75),
                   dict(op="remove",path="/meshes/0/indices/0"),
                   dict(op="add",path="/medium",value=dict(extinction=.25,albedo=.5,g=0))):
            c.call("edit",scene="slab",changes=[op],error=True)
        for thickness,revision in ((.25,0),(.5,changed)):
            films=[]
            for backend in ("cpu","metal"):
                f=request(c,revision,"slab",backend,spp=256,depth=10,roulette=65,seed=42)
                assert f==direct(slab(thickness),backend,256,("--depth","10","--roulette","65"))
                films.append(f)
                means=[]
                for i,rate in enumerate((4.,2.,0.)):
                    a=math.exp(-rate*thickness)
                    expected=.96**2*a*sum((.04*a)**(2*j) for j in range(5))
                    channel=array("f",f)[i::4]
                    observed=fmean(channel)
                    # Bound the standard error independently of the pass tolerance.
                    se=pstdev(channel)/math.sqrt(len(channel))
                    assert se<.00065 and abs(observed-expected)<5*se+2e-5,(expected,observed,se)
                    means.append(round(observed,8))
                print(f"OpenPBR slab {thickness} m {backend} {means}",flush=True)
            compare(*films,"OpenPBR slab")

    # All rays from the tiny receiver footprint to the offset area emitter
    # cross both sheets. No camera ray intersects a sheet. Test both the
    # explicit light and BSDF continuation strategies in a single-depth film.
    quad=dict(vertices=[[-1,-1,0],[1,-1,0],[1,1,0],[-1,1,0]],indices=[0,1,2,0,2,3])
    d=math.sqrt(.5)
    sheets=dict(version=1,width=32,height=32,camera=dict(eye=[-.25,0,.25],forward=[d,0,-d],
                right=[1e-5,0,1e-5],up=[0,1e-5,0]),
                light=dict(center=[1,0,1],u=[.25,0,0],v=[0,-.25,0],emission=[5]*3),
                meshes=[quad],materials=[dict(kind="diffuse",color=[.75]*3),
                    dict(kind=KIND,inputs=dict(geometry_thin_walled=True,geometry_opacity=.25,base_weight=0,specular_weight=0))],
                instances=[dict(mesh=0,material=0)]+[dict(mesh=0,material=1,
                    transform=[[.25,0,0],[0,.25,0],[0,0,1],[z,0,z]]) for z in (.35,.65)])
    def integral(n):
        delta=.5/n
        return .75*5/math.pi*delta**2*math.fsum((1+(.75+(i+.5)*delta)**2+(-.25+(j+.5)*delta)**2)**-2
                                                for i in range(n) for j in range(n))
    full=integral(512)
    assert abs(full-integral(256))<1e-7
    path=work/"sheets.mote"
    path.write_text(json.dumps(sheets))
    with client(path) as c:
        for opacity in (0.,.25,1.):
            rev=c.call("edit",scene="sheets",changes=[dict(op="replace",path="/materials/1/inputs/geometry_opacity",
                                                           value=opacity)])["revision"]
            for backend in ("cpu","metal"):
                f=request(c,rev,"sheets",backend,spp=256,depth=1,roulette=65,seed=42)
                if opacity==0:
                    clear=dict(sheets,instances=sheets["instances"][:1])
                    assert f==direct(clear,backend,256,("--depth","1","--roulette","65"))
                channel=array("f",f)[::4]
                expected=full*(1-opacity)**2
                se=pstdev(channel)/32
                actual=fmean(channel)
                print(f"OpenPBR sheets {opacity} {backend} expected={expected:.9g} mean={actual:.9g} SE={se:.9g}",flush=True)
                if opacity==1:
                    assert max(channel)==0
                else:
                    assert se<.00012 and abs(actual-expected)<5*se+2e-6
