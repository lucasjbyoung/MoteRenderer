"""Angular transport, joint continuity, backlighting and public hair controls."""
from array import array
import copy
import json
import math
from pathlib import Path
import struct
import subprocess
import sys

from mcp_client import Client

ROOT = Path(__file__).resolve().parents[1]


def rgb(frame):
    result=[x for i,x in enumerate(array("f",frame[0])) if i%4!=3]
    assert all(0<=v<math.inf for v in result)
    return result


def compare(cpu,metal):
    a,b=rgb(cpu),rgb(metal)
    error=math.dist(a,b)/math.sqrt(sum(x*x for x in a))
    assert error<.001,error
    assert all(x[4:]==y[4:] for x,y in zip(*(struct.iter_unpack("<4f4I",f[1]) for f in (cpu,metal)),strict=True))
    return error


def edited_hair():
    return dict(melanin=1.7,redness=.8,ior=1.34,cuticle_tilt=-6,
                longitudinal_roughness=.47,azimuthal_roughness=.66,
                color=[.9,.6,.3],absorption=[.25,.75,1.5],maps=dict(color=0))


def test(work,command):
    source=work/"hair.mote"
    material=dict(kind="hair",color=[1]*3)
    defaults=material|dict(ior=1.55,melanin=.5,redness=.1,cuticle_tilt=2,
                           longitudinal_roughness=.3,azimuthal_roughness=.3,absorption=[0]*3)
    group=dict(counts=[2],points=[[0,-2,0],[0,2,0]],widths=[.6],root_uvs=[[.25,.5]])
    doc=dict(version=1,width=51,height=35,
             camera=dict(eye=[0,0,4],right=[.06,0,0],up=[0,.04,0],forward=[0,0,-1]),
             lights=[dict(kind="sun",direction=[0,0,-1],irradiance=[1]*3)],
             textures=[dict(width=1,height=1,space="linear",filter="nearest",wrap="clamp",
                            tiles=[dict(number=1001,pixels=[[.4,.6,.9]])])],
             materials=[material],meshes=[dict(strands=group)],instances=[dict(mesh=0,material=0)])

    def draw(label,scene,backend="metal",spp=8,depth=1):
        source.write_text(json.dumps(scene))
        out=work/("hair-"+label+"-"+backend)
        command("render",source,"--backend",backend,"--depth",str(depth),"--spp",str(spp),
                "--aovs","geometry","--format","raw","--output",out)
        return tuple((out/("frame."+ext)).read_bytes() for ext in ("rgba","geom"))

    native=json.loads(command("schema"))
    joints=json.loads((ROOT/"fixtures/whiskers.mote").read_bytes())
    joints["materials"][0]=material
    lit={}
    for backend in ("cpu","metal"):
        lit[backend]=draw("back",doc,backend)
        assert min(rgb(lit[backend]))>0
        # Splitting a straight fibre cannot remove transmitted light. This
        # angled sun crosses the shared cap *after* the shading point.
        split=dict(points=[[0,-2,0],[0,0,0],[0,2,0]],counts=[3],widths=[.6])
        slant=doc|dict(lights=[dict(kind="sun",direction=[0,.28,-.96],irradiance=[1]*3)])
        whole=rgb(draw("whole",slant,backend))
        pieces=rgb(draw("split",slant|dict(meshes=[dict(strands=split)]),backend))
        error=math.dist(whole,pieces)/math.sqrt(sum(x*x for x in whole))
        print("Hair split straight chord",backend,"relative L2",error)
        assert error<1.e-5,error
        # If the same strand doubles back behind a gap, the second span
        # must still block. Skipping all adjacent spans would leak light.
        fold=dict(points=[[0,-2,0],[0,1,0],[0,-1,-2]],counts=[3],widths=[.6])
        assert not any(rgb(draw("fold",doc|dict(meshes=[dict(strands=fold)]),backend)))
        # The same primitive index of a different instance must still occlude.
        clone=dict(mesh=0,material=0,transform=[[1,0,0],[0,1,0],[0,0,1],[0,0,-1]])
        shared=doc|dict(instances=doc["instances"]+[clone])
        assert not any(rgb(draw("clone",shared,backend)))
        clone["visibility"]=dict(shadow=False)
        assert draw("unmasked",shared,backend)==lit[backend]
        # Consecutive primitives of different strands must block even
        # where their projected cross sections overlap.
        block=dict(points=group["points"]+[[0,-2,-.2],[0,2,-.2]],counts=[2,2],widths=[.6])
        assert not any(rgb(draw("block",doc|dict(meshes=[dict(strands=block)]),backend)))
        sky=doc|dict(materials=[material|dict(melanin=0)],
                     environment=dict(width=1,height=1,pixels=[[1]*3],sampling="bsdf"))
        sky.pop("lights")
        furnace=rgb(draw("white",sky,backend))
        assert max(abs(x-1) for x in furnace)<2e-6
        joined=sky|dict(meshes=[dict(strands=split)])
        assert max(abs(x-1) for x in rgb(draw("joined",joined,backend)))<2e-6
        sky["environment"].pop("sampling")
        mis=rgb(draw("mis",sky,backend,spp=64))
        print("Hair white furnace",backend,"MIS",sum(mis)/len(mis))
        assert abs(sum(mis)/len(mis)-1)<.003
        # Doubling all lengths and halving absorption must preserve the
        # directional backlight, with view and relative pigment fixed.
        tinted=material|dict(absorption=[.5,1,2])
        small=draw("small",doc|dict(materials=[tinted]),backend)
        scaled=doc|dict(camera=doc["camera"]|dict(eye=[0,0,8]),materials=[tinted],
                        instances=[dict(mesh=0,material=0,transform=[[2,0,0],[0,2,0],[0,0,2],[0,0,0]])])
        assert sum(rgb(draw("thick",scaled,backend)))<sum(rgb(small))
        tinted["absorption"]=[.25,.5,1]
        assert rgb(draw("compensated",scaled,backend))==rgb(small)
    for mesh in (dict(primitive="sphere"),dict(vertices=[[0,0,0],[1,0,0],[0,1,0]],indices=[0,1,2])):
        source.write_text(json.dumps(doc|dict(meshes=[mesh])))
        command("validate",source,fail=True)
    print("Hair backlighting RGB relative L2",compare(lit["cpu"],lit["metal"]))
    print("Hair joints RGB relative L2",compare(*(draw("joints",joints,k,32,10) for k in ("cpu","metal"))))
    if "openpbr" in native:
        mixed=copy.deepcopy(joints)
        mixed["materials"][1]=dict(kind="open_pbr_surface",inputs=dict(base_color=[.7,.4,.25]))
        print("Hair and OpenPBR RGB relative L2",compare(*(draw("mixed",mixed,k,32,3) for k in ("cpu","metal"))))

    source.write_text(json.dumps(doc))
    with subprocess.Popen([sys.executable,ROOT/"tools/mote_mcp.py","--scene",source],cwd=work,
                          text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        try:
            c=Client(proc)
            c.send("initialize",dict(protocolVersion="2025-11-25",capabilities={},clientInfo=dict(name="hair",version="1")))
            c.send("notifications/initialized",notify=True)
            scene=dict(scene="hair")
            path="/materials/0"
            spec=c.call("describe",section="snapshot")["snapshot"]
            assert spec==native["snapshot"]
            assert "hair" in spec["properties"]["materials"]["items"]["properties"]["kind"]["enum"]
            assert c.call("inspect",**scene,path=path,view="resolved")["value"]==defaults
            for field,value in edited_hair().items():
                change=dict(op="replace" if field in material else "add",path=path+"/"+field,value=value)
                args=scene|dict(revision=c.call("edit",**scene,changes=[change])["revision"])
                edited=material|{field:value}
                assert c.call("inspect",**args,path=path)["value"]==edited
                resolved=c.call("inspect",**args,path=path,view="resolved")["value"]
                assert resolved[field]==(dict(color=0,uv_set="st") if field=="maps" else value)
                expected=draw(field,doc|dict(materials=[edited]))
                assert expected[0]!=lit["metal"][0] and expected[1]==lit["metal"][1]
                compare(draw(field,doc|dict(materials=[edited]),"cpu"),expected)
                for _ in range(2):
                    job=c.call("render",**args,spp=8,depth=1,backend="metal",aovs="geometry",format="raw")["job"]
                    assert c.wait(job)["state"]=="complete"
                    assert tuple(c.read(job,k) for k in ("rgba","geom"))==expected
            change=dict(op="add",path=path+"/melanin",value=0)
            rev=c.call("edit",**scene,changes=[change])["revision"]
            assert path+"/redness" in c.call("validate",**scene,revision=rev)["inactive"]
            for invalid in [dict(melanin=-.1),dict(redness=1.1),dict(ior=1),dict(cuticle_tilt=11),
                            dict(azimuthal_roughness=.04),dict(longitudinal_roughness=.07),dict(alpha=.4),
                            dict(absorption=[1,-1,0]),dict(color=[1,1,2]),dict(emission=[1]*3),
                            dict(maps=dict(roughness=0)),dict(maps=dict(normal=0)),dict(kind="diffuse",melanin=1)]:
                c.call("edit",**scene,changes=[dict(op="replace",path=path,value=material|invalid)],error=True)
            assert c.call("inspect",**scene,path=path)["value"]==material
        finally:
            proc.stdin.close()
            assert proc.wait(timeout=10)==0
    print("Hair controls, per-strand shadowing, furnace and MCP replay PASS")
