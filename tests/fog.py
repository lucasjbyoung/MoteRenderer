"""Homogeneous fog and glass. CLI / MCP equivalence and independent lighting integrals."""
from array import array
import json
import math
from pathlib import Path
import struct
import subprocess
import sys

from mcp_client import Client

ROOT = Path(__file__).resolve().parents[1]


COLOUR = dict(absorption=[.24,.08,.02],scattering=[.02,.05,.09],emission=[.11,.032,.008])


def sky_slab(work, command):
    # Isotropic 1-event slab against a constant sky. Integrate over optical
    # depth analytically for each exit cosine, then use midpoint quadrature.
    # At a half-width of 10000 m the side contribution is negligible.
    tau, albedo, count = .4, .75, 4096
    def contribution(u):
        near = -math.expm1(-tau*(1+1/u))/(1+1/u)
        far = math.exp(-tau)*(-math.expm1(-tau*(1/u-1)))/(1/u-1)
        return .5*(near+far)
    truth = math.exp(-tau)+albedo*sum(contribution((i+.5)/count) for i in range(count))/count
    doc = json.loads((ROOT/"fixtures/studio.mote").read_bytes())
    doc.pop("light")
    doc["camera"].update(eye=[0,0,2],right=[.0001,0,0],up=[0,.0001,0])
    doc.update(width=32,height=32,instances=[dict(mesh=0,material=0,mask=0)],
               medium=dict(center=[0,0,0],size=[20000,20000,1],extinction=tau,albedo=albedo,g=0),
               environment=dict(width=1,height=1,pixels=[[1,1,1]]))
    path = work/"sky-slab.mote"
    path.write_text(json.dumps(doc))
    for backend in ("metal","cpu"):
        folder = work/("sky-slab-"+backend)
        command("render",path,"--backend",backend,"--depth","1","--spp","256","--seed","42",
                "--format","raw","--output",folder)
        values = array("f",(folder/"frame.rgba").read_bytes())[::4]
        measured = sum(values)/len(values)
        print(f"Fog sky {backend} expected {truth:.8f} observed {measured:.8f}")
        # Isotropic phase and uniform sky use identical PDFs. Complementary
        # MIS weights are 1/2, so each sample lies in [0,1]. Five worst-case SE.
        assert abs(measured-truth) < .005


def rgb_furnace(work, command):
    # Uniform white illumination is stationary when j equals absorption.
    # Identical extinction keeps the flight mixture weights at one. The
    # maximum albedo of 1/2 bounds the missing tail at depth 20 by 2^-20.
    doc = json.loads((ROOT/"fixtures/studio.mote").read_bytes())
    doc.pop("light")
    doc["camera"].update(eye=[0,0,0])
    doc.update(width=32,height=32,instances=[dict(mesh=0,material=0,mask=0)],
               environment=dict(width=1,height=1,pixels=[[1,1,1]]),
               medium=dict(center=[0,0,0],size=[4,4,4],extinction=0,albedo=0,g=0,
                           absorption=[.8,.6,.4],scattering=[0,.2,.4],emission=[.8,.6,.4]))
    path = work/"rgb-furnace.mote"
    path.write_text(json.dumps(doc))
    for backend in ("metal","cpu"):
        target = work/("rgb-furnace-"+backend)
        command("render",path,"--backend",backend,"--depth","20","--roulette","21",
                "--spp","256","--seed","42","--format","raw","--output",target)
        film = array("f",(target/"frame.rgba").read_bytes())
        means = [sum(film[i::4])/1024 for i in range(3)]
        print("RGB fog white furnace",backend,means)
        # With isotropic scattering and a uniform sky each sample is in
        # [0,2]. Five worst-case standard errors for 262144 camera samples.
        assert all(abs(v-1)<.01 for v in means)


def layered_slab(work, command):
    # Optional layered Metal library has its own specialisation cache. Look
    # through a metre of absorber at a unit-radiance emissive surface.
    surface = dict(kind="open_pbr_surface",inputs=dict(base_weight=0,specular_weight=0,
                   emission_color=[1,1,1],emission_luminance=1))
    doc = dict(version=1,width=16,height=16,materials=[surface],
               camera=dict(eye=[0,0,2],forward=[0,0,-1],right=[.0001,0,0],up=[0,.0001,0]),
               meshes=[dict(vertices=[[-2,-2,0],[2,-2,0],[0,2,0]],indices=[0,1,2])],
               instances=[dict(mesh=0,material=0)],
               medium=dict(center=[0,0,1],size=[2,2,1],extinction=.4,albedo=0,g=0))
    path = work/"layered-slab.mote"
    path.write_text(json.dumps(doc))
    for backend in ("metal","cpu"):
        target = work/("layered-slab-"+backend)
        command("render",path,"--backend",backend,"--spp","8","--depth","1",
                "--format","raw","--output",target)
        rgb = array("f",(target/"frame.rgba").read_bytes())
        # The near-axial slant changes the unit length by at most 1e-8.
        error = max(abs(x-math.exp(-.4)) for i,x in enumerate(rgb) if i%4!=3)
        print(f"Fog over emissive OpenPBR {backend} maximum error {error:.8g}")
        assert error < 1e-6
    # Resolve the same endpoint with RGB absorption and a constant
    # per-length source. The transmission through a one-metre slab is exp(-t).
    doc["medium"].update(absorption=[.2,.4,.6],emission=[.3,0,.8])
    path.write_text(json.dumps(doc))
    expected=[math.exp(-t)-e*math.expm1(-t)/t for t,e in zip([.6,.8,1],[.3,0,.8])]
    for backend in ("metal","cpu"):
        target=work/("layered-rgb-"+backend)
        command("render",path,"--backend",backend,"--spp","8","--depth","1",
                "--format","raw","--output",target)
        rgb=array("f",(target/"frame.rgba").read_bytes())
        error=max(abs(x-expected[i%4]) for i,x in enumerate(rgb) if i%4!=3)
        print("RGB fog over OpenPBR",backend,"maximum error",error)
        assert error<1e-6
    # Preserve the one-metre optical length with a void and a dense half.
    # For the second field, turn its one-metre X axis into world Z.
    # Ignoring rotation would follow a half-metre slab at constant density.
    for name,turn,shape,size in (("grid",0,[1,1,8],[2,2,1]),("turned",90,[8,1,1],[1,2,.5])):
        doc["medium"].update(size=size,rotation=[0,turn,0],density=dict(
            profile="custom",resolution=shape,values=[2]*4+[0]*4,storage="sparse"))
        path.write_text(json.dumps(doc))
        for backend in ("metal","cpu"):
            target=work/("layered-"+name+"-"+backend)
            command("render",path,"--backend",backend,"--spp","8","--depth","1",
                    "--format","raw","--output",target)
            rgb=array("f",(target/"frame.rgba").read_bytes())
            error=max(abs(x-expected[i%4]) for i,x in enumerate(rgb) if i%4!=3)
            print("Density over OpenPBR",name,backend,"maximum error",error)
            assert error<1e-6
    # The turned sparse slab now emits in its occupied half. Check the
    # layered specialization independently of the surface-only pipeline.
    doc["medium"]["temperature"]=dict(base_kelvin=1200,kelvin=3000,strength=.5)
    path.write_text(json.dumps(doc))
    for backend in ("metal","cpu"):
        target=work/("layered-heat-"+backend)
        command("render",path,"--backend",backend,"--spp","8","--depth","1",
                "--format","raw","--output",target)
        ref=[v-.5*h*math.expm1(-t)/t for v,h,t in zip(expected,
             [1.769931078,.8447036743,.2706384659],[.6,.8,1])]
        rgb=array("f",(target/"frame.rgba").read_bytes())
        error=max(abs(x-ref[i%4]) for i,x in enumerate(rgb) if i%4!=3)
        print("Thermal fog over OpenPBR",backend,"maximum error",error)
        assert error<1e-6
    # Turned local +X points away from the camera. The back half emits
    # through the entire foreground column despite having no smoke.
    doc["medium"]["temperature"]=dict(values=[0]*4+[3000]*4,strength=.5,weighting="independent")
    path.write_text(json.dumps(doc))
    ref=[v+.25*h*math.exp(-t) for v,h,t in zip(expected,
         [1.769931078,.8447036743,.2706384659],[.6,.8,1])]
    for backend in ("metal","cpu"):
        target=work/("layered-independent-"+backend)
        command("render",path,"--backend",backend,"--spp","8","--depth","1",
                "--format","raw","--output",target)
        rgb=array("f",(target/"frame.rgba").read_bytes())
        error=max(abs(x-ref[i%4]) for i,x in enumerate(rgb) if i%4!=3)
        print("Independent fog over OpenPBR",backend,"maximum error",error)
        assert error<1e-6
    del doc["medium"]["temperature"]
    del doc["medium"]["rotation"]
    doc["medium"]["size"]=[2,2,1]
    del doc["medium"]["density"]
    del doc["medium"]["absorption"],doc["medium"]["emission"]
    surface["inputs"] = dict(transmission_weight=1,transmission_depth=.62,transmission_color=[.4,.6,.83])
    # Use a validated closed shell. An open triangle would fail earlier
    # regardless of fog and would not test the incompatible interior.
    doc["meshes"] = [json.loads((ROOT/"fixtures/solstice.mote").read_bytes())["meshes"][1]]
    doc["medium"]["extinction"] = 0
    path.write_text(json.dumps(doc))
    command("validate",path)
    doc["medium"]["emission"]=[0,.1,0]
    path.write_text(json.dumps(doc))
    command("validate",path,fail=True)
    del doc["medium"]["emission"]
    doc["medium"]["extinction"] = .4
    path.write_text(json.dumps(doc))
    command("validate",path,fail=True)


def clipped_floor(work, command):
    # A near plane through Solstice reveals the floor below the glass.
    # Coincident undersides can flip the picked ID and reverse the normal.
    doc=json.loads((ROOT/"fixtures/solstice.mote").read_bytes())
    doc["camera"]["near_clip"]=5.8
    for key in ("center","size"):
        del doc["medium"][key]
    source=work/"cutaway.mote"
    source.write_text(json.dumps(doc))
    ids=[]
    for backend,order in (("cpu","fast"),("metal","fast"),("metal","stable")):
        target=work/f"cutaway-{backend}-{order}"
        command("render",source,"--output",target,"--backend",backend,"--hit-order",order,
                "--width","192","--height","120","--spp","1","--seed","42","--format","raw","--aovs","geometry")
        film=list(struct.iter_unpack("<4f4I",(target/"frame.geom").read_bytes()))
        assert len(film)==192*120
        for x,y in ((91,88),(89,91),(126,93),(129,95)):
            z,_,ny,_,obj,*_=film[192*y+x]
            assert z>5.8 and ny>.99999 and 0<obj<=len(doc["instances"]) and doc["instances"][obj-1]["id"]=="Floor"
        ids.append([row[4:] for row in film])
    assert ids[0]==ids[1]==ids[2]
    print("Solstice clipped floor normals and 23040 CPU, Metal Fast and Stable IDs PASS")


def exercise(work, command):
    clipped_floor(work,command)
    sky_slab(work,command)
    rgb_furnace(work,command)
    if "openpbr=1" in command("info"):
        layered_slab(work,command)
    # Keep each run below the real per-session job and revision caps.
    session(work,command,"local")
    global_work=work/"global"
    global_work.mkdir()
    session(global_work,command,"global")
    rotated=work/"turns"
    rotated.mkdir()
    session(rotated,command,"rotated")
    print("Local fog validation, field effects, geometry and exact CLI/MCP replay PASS")


def session(work,command,mode):
    path = ROOT/"fixtures/solstice.mote"
    doc = json.loads(path.read_bytes())
    probe = work/"haze.mote"
    fog = doc["medium"]
    options = dict(width=80,height=50,spp=32,seed=42,aovs="geometry",format="raw")
    with subprocess.Popen([sys.executable,ROOT/"tools/mote_mcp.py","--scene",path],
                          cwd=work,text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        try:
            c = Client(proc)
            c.send("initialize",dict(protocolVersion="2025-11-25",capabilities={},
                                     clientInfo=dict(name="fog-test",version="1")))
            c.send("notifications/initialized",notify=True)
            def call(tool,**args):
                return c.call(tool,scene="solstice",**args)
            def change(field,value):
                return dict(op="replace",path=field,value=value)
            spec = c.call("describe",section="snapshot")["snapshot"]["properties"]["medium"]
            assert spec == json.loads(command("schema"))["snapshot"]["properties"]["medium"]
            assert set(spec["properties"]) == set(fog) | set(COLOUR) | {
                "density","rotation","temperature","boundary","second","overlap"}
            resolved=call("inspect",path="/medium",view="resolved")["value"]
            assert "overlap" not in resolved
            call("edit",changes=[dict(op="add",path="/medium/overlap",value="add")],error=True)
            rotation=spec["properties"]["rotation"]
            assert resolved["rotation"]==rotation["default"]==[0,0,0]
            assert rotation["items"]=={"type":"number","minimum":-360,"maximum":360}
            def turn(angles):
                return dict(op="add",path="/medium/rotation",value=angles)
            for bad in ([0,0],[0,0,0,0],["0",0,0],[False,0,0],[0,360.001,0],[-361,1,0],None):
                call("edit",changes=[turn(bad)],error=True)
            call("edit",changes=[dict(op="remove",path="/medium/size"),dict(op="remove",path="/medium/center"),
                                change("/medium/extinction",0),turn([0,0,0])],error=True)
            for key in COLOUR:
                assert resolved[key]==spec["properties"][key]["default"]==[0,0,0]
                for bad in ([-1,0,0],[1,2],[0,False,1],[0,0,1e7]):
                    call("edit",changes=[dict(op="add",path="/medium/"+key,value=bad)],error=True)
                call("edit",changes=[dict(op="remove",path="/medium/size"),dict(op="remove",path="/medium/center"),
                                    dict(op="add",path="/medium/"+key,value=COLOUR[key])],error=True)
            assert "center" not in spec["required"] and "size" not in spec["required"]
            assert call("inspect",path="/medium")["value"] == fog
            for invalid in (dict(op="remove",path="/medium/center"),dict(op="remove",path="/medium/size"),
                            change("/medium/size",[1,0,1]),change("/medium/size",[-1,1,1]),
                            change("/medium/center",[1,2]),change("/medium/center",[1e15,0,0]),
                            change("/medium/g",-.951),change("/medium/albedo",1.01),
                            change("/medium/extinction",-1),dict(op="add",path="/materials/0/alpha",value=.1)):
                call("edit",changes=[invalid],error=True)
            assert call("validate")["medium_stats"]["eye_in_fog"] is False

            def render(rev,backend,label):
                probe.write_bytes(c.snapshot("solstice",rev))
                validation = call("validate",revision=rev)
                stats = validation.get("medium_stats")
                raw = command("validate",probe)
                assert stats == next((json.loads(s.split(" ",1)[1]) for s in raw.splitlines()
                                      if s.startswith("medium_stats ")),None)
                target = work/f"fog-{label}-{backend}"
                flags = [item for k,v in options.items() for item in ("--"+k,str(v))]
                command("render",probe,"--backend",backend,"--output",target,*flags)
                job = call("render",revision=rev,backend=backend,**options)["job"]
                status = c.wait(job)
                assert status["state"] == "complete" and status.get("medium_stats") == stats
                film = [(target/("frame."+k)).read_bytes() for k in ("rgba","geom")]
                assert film == [c.read(job,k) for k in ("rgba","geom")]
                return film

            original,geometry = render(0,"metal","initial")
            cpu,cpu_geometry = render(0,"cpu","initial")
            def density(value):
                return dict(op="add",path="/medium/density",value=value)
            cells=dict(profile="custom",resolution=[2,1,2],values=[0,3,0,1])
            if mode=="global":
                assert "global" in spec["properties"]["extinction"]["description"]
                changes=[dict(op="remove",path="/medium/"+k) for k in ("center","size")]
                atmosphere=call("edit",changes=changes)["revision"]
                assert call("inspect",revision=atmosphere,path="/medium")["value"] == {
                    k:fog[k] for k in ("extinction","albedo","g")}
                for bad in (dict(op="add",path="/materials/0/alpha",value=.1),
                            dict(op="add",path="/instances/0/visibility",value={"shadow":False}),
                            change("/instances/1/transform/3",[.65,.9241,-.1]),
                            density(cells),turn([0,0,0])):
                    call("edit",revision=atmosphere,changes=[bad],error=True)
                stats=call("validate",revision=atmosphere)
                assert stats["medium_stats"]["shape"]=="global" and stats["medium_stats"]["eye_in_fog"]
                assert stats["interior_stats"]["model"]=="containment"
                clipped=call("edit",revision=atmosphere,changes=[dict(op="add",path="/camera/near_clip",value=5.8)])["revision"]
                eye=call("edit",revision=atmosphere,changes=[
                    change("/camera/eye",doc["instances"][1]["transform"][3])])["revision"]
                stats=call("validate",revision=eye)
                assert not stats["medium_stats"]["eye_in_fog"] and stats["interior_stats"]["camera_instance"]==2
                for backend,prior,geom in (("metal",original,geometry),("cpu",cpu,cpu_geometry)):
                    global_film=render(atmosphere,backend,"global")
                    assert global_film[0]!=prior and global_film[1]==geom
                    assert render(clipped,backend,"through")[0]!=global_film[0]
                    assert render(eye,backend,"inside")[0]!=global_film[0]
                    assert render(atmosphere,backend,"again")==global_film
                print("Global glass, clipping, camera membership and CLI/MCP replay PASS")
                return
            if mode=="rotated":
                changes=[dict(op="add",path="/medium/"+k,value=v) for k,v in COLOUR.items()]
                for i,angles in enumerate(([0,0,0],[-360,360,0])):
                    revision=call("edit",changes=[turn(angles)])["revision"]
                    assert render(revision,"metal",f"identity-{i}")==[original,geometry]
                for eye,rho in (([0,3.45,-.5],1),([0,-.55,-.5],0),([2,3.45,-.5],0)):
                    rev=call("edit",changes=[turn([0,0,90]),density(cells),change("/camera/eye",eye)])["revision"]
                    stats=call("validate",revision=rev)["medium_stats"]
                    assert stats["rotation"]==[0,0,90]
                    assert stats["density"]["eye_density"]==rho and stats["eye_in_fog"]==bool(rho)
                    for got,want in zip(stats["lower"]+stats["upper"],[-1.45,-1.85,-1.9,1.45,4.75,.02]):
                        assert abs(got-want)<1e-6
                angles=[12,-25,18]
                base=call("edit",changes=changes+[density(dict(profile="wisps",scale=1.5,storage="sparse"))])["revision"]
                rev=call("edit",revision=base,changes=[turn(angles)])["revision"]
                assert call("inspect",path="/medium/rotation",revision=rev)["value"]==angles
                assert call("validate",revision=rev)["medium_stats"]["rotation"]==angles
                before=render(base,"metal","unturned")
                rotated=render(rev,"metal","rotated")
                assert rotated[1]==geometry and rotated[0]!=before[0]
                ref,ids=render(rev,"cpu","rotated")
                assert ids==cpu_geometry
                floats=array("f",ref)
                error=math.sqrt(sum((a-b)**2 for a,b in zip(floats,array("f",rotated[0])))/
                                sum(a*a for i,a in enumerate(floats) if i%4!=3))
                print("Rotated RGB Wisps CPU/Metal relative linear L2",error)
                assert error<1.e-4
                dense=call("edit",revision=rev,changes=[change("/medium/density/storage","dense")])["revision"]
                assert render(dense,"metal","turn-dense")==rotated
                assert render(dense,"cpu","turn-dense")==[ref,ids]
                assert render(rev,"metal","turn-repeat")==rotated
                assert render(0,"metal","repeat")==[original,geometry]
                return

            a,b = array("f",cpu),array("f",original)
            error = math.sqrt(sum((x-y)**2 for x,y in zip(a,b))/sum(x*x for i,x in enumerate(a) if i%4!=3))
            print(f"Solstice CPU/Metal linear RGB relative L2 {error:.8g}")
            assert error < 1e-4
            for key,value in dict(extinction=0,albedo=.31,g=-.4,center=[0,1.45,0],size=[2,2,1]).items():
                rev = call("edit",changes=[change("/medium/"+key,value)])["revision"]
                assert call("inspect",path="/medium/"+key,revision=rev)["value"] == value
                edited,ids = render(rev,"metal",key)
                assert edited != original and ids == geometry
                if key == "extinction":
                    edited_clear=edited
                    off = call("edit",changes=[dict(op="remove",path="/medium")])["revision"]
                    assert render(off,"metal","removed") == [edited,geometry]
            changes=[]
            for key,value in COLOUR.items():
                changes.append(dict(op="add",path="/medium/"+key,value=value))
                rev=call("edit",changes=changes[-1:])["revision"]
                assert call("inspect",path="/medium/"+key,revision=rev)["value"]==value
                stats=call("validate",revision=rev)["medium_stats"]
                assert all(abs(a-b)<1e-6 for a,b in zip(stats[key],value))
                edited,ids=render(rev,"metal",key)
                assert edited!=original and ids==geometry
            rev=call("edit",changes=changes)["revision"]
            a,ids=render(rev,"cpu","rgb")
            b,metal_ids=render(rev,"metal","rgb")
            # Geometry contains FP32 depth and normals as well as integer IDs.
            assert ids==cpu_geometry and metal_ids==geometry
            assert all(ids[i+16:i+32]==metal_ids[i+16:i+32] for i in range(0,len(ids),32))
            assert render(rev,"metal","rgb-repeat")==[b,metal_ids]
            x,y=array("f",a),array("f",b)
            err=math.sqrt(sum((u-v)**2 for u,v in zip(x,y))/sum(v*v for i,v in enumerate(x) if i%4!=3))
            print("RGB Solstice relative linear L2",err)
            assert err<1e-4
            density_spec=spec["properties"]["density"]["properties"]
            assert set(density_spec)=={"profile","resolution","values","scale","storage"}
            assert density_spec["profile"]["enum"]==["bank","billows","wisps","custom"]
            assert density_spec["storage"]["enum"]==["auto","dense","sparse"]
            assert density_spec["storage"]["default"]=="auto"
            assert call("validate")["medium_stats"]["density"]["profile"]=="uniform"
            for bad in (None,{},dict(profile="mist"),dict(profile="bank",values=[1]),
                        dict(profile="billows",scale=16.01),dict(profile="bank",scale=-1),
                        dict(profile="bank",scale=True),dict(profile="custom"),
                        dict(cells,resolution=[0,2,1]),dict(cells,resolution=[1,2.5,2]),
                        dict(cells,resolution=[65,1,1],values=[0]*65),dict(cells,values=[1]),
                        dict(cells,values=[1,0,0,-.1]),dict(cells,values=[1,False,0,1]),
                        dict(cells,values=[1,0,0,17]),dict(cells,unknown=2),
                        dict(cells,storage=None),dict(cells,storage="tiled"),dict(cells,storage=True)):
                call("edit",changes=[density(bad)],error=True)
            call("edit",changes=[dict(op="remove",path="/medium/center"),
                                 dict(op="remove",path="/medium/size"),density(cells)],error=True)
            profiles=[dict(profile="bank"),dict(profile="billows",scale=1.5),dict(profile="wisps"),cells]
            previous=original
            for field in profiles:
                name=field["profile"]
                rev=call("edit",changes=[density(field)])["revision"]
                raw=call("inspect",path="/medium/density",revision=rev)["value"]
                assert raw==field
                resolved=call("inspect",path="/medium/density",view="resolved",revision=rev)["value"]
                assert resolved==dict(field,scale=field.get("scale",density_spec["scale"]["default"]),storage="auto")
                info=call("validate",revision=rev)["medium_stats"]["density"]
                assert info["profile"]==name and info["scale"]==resolved["scale"]
                assert info["bytes"]==4*math.prod(info["resolution"]) and info["active_cells"]>0
                assert info["storage"]=="auto" and info["layout"]=="dense"
                if name=="custom":
                    assert info["resolution"]==cells["resolution"] and info["active_cells"]==2
                colour,ids=render(rev,"metal",name)
                assert colour!=original and colour!=previous and ids==geometry
                previous=colour
                if name=="wisps":
                    assert info["tile_count"]==4096 and 0<info["active_tiles"]<1024
                    packed=4*(4096+64*info["active_tiles"])
                    assert packed<info["render_bytes"]==info["bytes"]
                    key="/medium/density/storage"
                    dense=call("edit",revision=rev,changes=[dict(op="add",path=key,value="dense")])["revision"]
                    sparse=call("edit",revision=dense,changes=[change(key,"sparse")])["revision"]
                    for mode,revision in [("dense",dense),("sparse",sparse)]:
                        assert call("inspect",revision=revision,path=key)["value"]==mode
                        report=call("validate",revision=revision)["medium_stats"]["density"]
                        assert report["layout"]==report["storage"]==mode
                        assert report["render_bytes"]==(packed if mode=="sparse" else info["bytes"])
                        assert render(revision,"metal",mode)==[colour,geometry]
                    assert render(dense,"cpu","dense")==render(sparse,"cpu","sparse")
                    assert render(rev,"metal","auto-repeat")==[colour,geometry]
                if name=="billows":
                    ref,ids=render(rev,"cpu",name)
                    assert ids==cpu_geometry
                    xs,ys=array("f",ref),array("f",colour)
                    error=math.sqrt(sum((x-y)**2 for x,y in zip(xs,ys))/sum(x*x for i,x in enumerate(xs) if i%4!=3))
                    print("Billows CPU/Metal linear RGB relative L2",error)
                    assert error<1e-4
                    assert render(rev,"metal","billows-repeat")==[colour,geometry]
            # Edit a single cell in place, then test zero scale against a clear scene.
            cell_rev=call("edit",revision=rev,changes=[change("/medium/density/values/1",0)])["revision"]
            assert render(cell_rev,"metal","cell-edit")[0]!=colour
            dark=call("edit",changes=[density(dict(cells,scale=0))])["revision"]
            assert render(dark,"metal","empty")==[edited_clear,geometry]
            for x,rho in ((-1.,0),(1.,1)):
                rev=call("edit",changes=[density(cells),change("/camera/eye",[x,2,-.5])])["revision"]
                stats=call("validate",revision=rev)["medium_stats"]
                assert stats["density"]["eye_density"]==rho and stats["eye_in_fog"]==bool(rho)
            for eye,inside in [([0,2,-.5],True),([.27,.9241,-.1],False)]:
                rev = call("edit",changes=[change("/camera/eye",eye)])["revision"]
                report = call("validate",revision=rev)
                assert report["medium_stats"]["eye_in_fog"] is inside
            assert render(0,"metal","repeat") == [original,geometry]
        finally:
            proc.stdin.close()
            assert proc.wait(timeout=10)==0
