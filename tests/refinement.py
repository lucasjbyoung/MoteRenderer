"""Public CLI and stdio regression for true displacement and mesh refinement."""
from array import array
import json
import math
from pathlib import Path
import runpy
import struct
import subprocess
import sys

from mcp_client import Client

ROOT=Path(__file__).resolve().parents[1]
STUDIO=ROOT/"fixtures/studio.mote"


def exercise(work,command,pbr):
    source=work/"detail.mote"
    serial=0

    def frame(doc,backend="metal",spp=4):
        nonlocal serial
        serial+=1
        source.write_text(json.dumps(doc))
        out=work/f"detail-{serial}"
        log=command("render",source,"--backend",backend,"--spp",str(spp),"--format","raw","--aovs","geometry","--output",out)
        if backend=="metal" and "displacement" in doc["materials"][0]:
            assert "Metal displacement corners=" in log
        return (out/"frame.rgba").read_bytes(),(out/"frame.geom").read_bytes()

    # A closed shape exercises the interior Loop stencil, relighting and
    # changing highlights as well as coverage. No SDK is needed for this.
    studio=json.loads(STUDIO.read_text())
    studio.update(width=53,height=39)
    original=frame(studio)
    mesh=studio["meshes"][1]
    mesh["refinement"]=dict(levels=2,scheme="loop")
    smooth=frame(studio)
    assert smooth[0]!=original[0] and smooth[1]!=original[1]
    mesh["refinement"]["normals"]="flat"
    flat=frame(studio)
    assert flat[0]!=smooth[0] and flat[1]==smooth[1]
    mesh["refinement"]=dict(levels=7)
    studio["instances"]*=11
    if pbr:
        studio["materials"][1]=dict(kind="open_pbr_surface",displacement=dict(value=0))
    else:
        # Force a unique stored prototype beyond the budget even with no displacement.
        mesh["indices"]*=11
    source.write_text(json.dumps(studio))
    command("validate",source,fail=True)
    print("Subdivision affects silhouettes and highlights, flat and smooth agree on geometry, budget enforced PASS")

    if not pbr:
        return
    # Axial depth is independent of focal length or distance from the centre.
    # Under a reflection of X, tangent follows -X, bitangent still follows +Y.
    ix=[0,1,2,0,2,3]
    uv=dict(name="st",values=[[0,0],[1,0],[1,1],[0,1]],indices=ix)
    mesh=dict(vertices=[[-1,-1,0],[1,-1,0],[1,1,0],[-1,1,0]],indices=ix,uv_sets=[uv],refinement={})
    mat=dict(kind="open_pbr_surface",displacement=dict(value=.25))
    inst=dict(mesh=0,material=0,transform=[[-.6,0,0],[0,.5,0],[0,0,3],[0,0,0]])
    doc=dict(version=1,width=35,height=25,camera=dict(eye=[0,0,3],forward=[0,0,-1],right=[.7,0,0],up=[0,.5,0]),
             environment=dict(width=1,height=1,pixels=[[.7,.8,1]]),materials=[mat],meshes=[mesh],instances=[inst])

    def check_plane(data,centre,z):
        for i,record in enumerate(struct.iter_unpack("<4f4I",data)):
            x=(i%35-17)*.04*z
            y=(12-i//35)*.04*z
            covers=abs(x-centre[0])<.6 and abs(y-centre[1])<.5
            assert record[4]==int(covers) and abs(record[0]-(z if covers else 0))<2e-6,(record,i,x,y,z)

    for backend in ("cpu","metal"):
        check_plane(frame(doc,backend)[1],(0,0),2.75)
    source.write_text(json.dumps(doc))
    vector=dict(type="vector3",value=[.46,.31,-.25],scale=.5)
    mat["displacement"]=vector
    mesh["refinement"]=dict(levels=2,scheme="loop",boundary="pin",seams="average",normals="preserve",
                            max_displacement=.4)
    for backend in ("cpu","metal"):
        check_plane(frame(doc,backend)[1],(-.23,.155),3.125)
    # Single channel linear data, supplied through the texture atlas. The
    # same float node drives the scale and a surface socket.
    tex=dict(width=1,height=1,space="raw",tiles=[dict(number=1001,pixels=[[.5,.1,.9]])])
    doc["textures"]=[tex]
    mat.update(inputs=dict(base_weight={"node":"weight"}),nodes=dict(weight=dict(op="image",type="float",inputs=dict(texture=0))),
               displacement=dict(value=.5,scale={"node":"weight"}))
    for backend in ("cpu","metal"):
        check_plane(frame(doc,backend)[1],(0,0),2.75)
    mat.clear()
    mat.update(kind="open_pbr_surface",displacement=dict(value=.25))
    mesh["refinement"]={}
    # Pixel 437 otherwise hits the central vertex exactly. At a triangle
    # tie hardware may return any incident primitive and its geometric normal.
    doc["camera"]["shift"]=[.000723,.002261]
    print("Signed metres, mirrored TBN, anisotropic transform, linked raw texture and axial depths PASS")

    # All direct paths to the offset light pass through the sheet only
    # after it is lifted from z=.1 to z=.5. The camera still sees the floor.
    diag=math.sqrt(.5)
    sheet=dict(kind="open_pbr_surface",inputs=dict(base_weight=0,specular_weight=0),displacement=dict(value=0))
    shadow=dict(version=1,width=8,height=8,camera=dict(eye=[-.25,0,.25],forward=[diag,0,-diag],
                right=[1e-5,0,1e-5],up=[0,1e-5,0]),
                light=dict(center=[1,0,1],u=[.25,0,0],v=[0,-.25,0],emission=[5]*3),
                meshes=[dict(vertices=mesh["vertices"],indices=ix)],
                materials=[dict(kind="diffuse",color=[.75]*3),sheet],
                instances=[dict(mesh=0,material=0),dict(mesh=0,material=1,
                           transform=[[.2,0,0],[0,.2,0],[0,0,2],[.5,0,.1]])])
    for backend in ("cpu","metal"):
        sheet["displacement"]["value"]=0
        lit=frame(shadow,backend,32)
        sheet["displacement"]["value"]=.4
        blocked=frame(shadow,backend,32)
        assert lit[1]==blocked[1] and min(array("f",lit[0])[::4])>.05
        assert max(array("f",blocked[0])[::4])==0
    print("Displaced instance blocks all direct light without moving the shared receiver PASS")

    source.write_text(json.dumps(doc))
    with subprocess.Popen([sys.executable,ROOT/"tools/mote_mcp.py","--scene",source],cwd=work,
                          text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as p:
        try:
            c=Client(p)
            c.send("initialize",dict(protocolVersion="2025-11-25",capabilities={},clientInfo=dict(name="detail",version="1")))
            c.send("notifications/initialized",notify=True)

            def call(name,**args):
                return c.call(name,scene="detail",**args)

            def edit(path,value,rev=0,error=False,op="replace"):
                response=call("edit",revision=rev,changes=[dict(op=op,path=path,value=value)],error=error)
                if not error:
                    return response["revision"]

            def read(rev,path):
                return call("inspect",path=path,revision=rev,view="resolved")["value"]

            def render(rev,backend="metal",adaptive=None):
                job=call("render",revision=rev,format="raw",backend=backend,spp=4,aovs="geometry")["job"]
                result=c.wait(job)
                assert result["state"]=="complete" and result["refinement_stats"]["displaced_instances"]==1
                if backend=="metal":
                    profile=result["performance"]["metal"]
                    assert profile["displacement_commands"]==1 and profile["displacement_ms"]>0
                    assert profile["geometry_commands"]==1
                    assert profile["shaders"]["libraries"]==2
                    assert profile["shaders"]["pipelines"]==3
                stats=result["refinement_stats"]
                assert stats["triangles"]==stats["instanced_triangles"]
                assert stats["prepare_ms"]>=stats["displace_ms"]+stats["tessellate_ms"]>0
                if adaptive is None:
                    assert stats["adaptive_meshes"]==stats["probe_points"]==stats["transition_faces"]==stats["capped_edges"]==0
                    assert stats["triangles"]==2*4**stats["max_levels"]
                    assert stats["vertices"]==(1+2**stats["max_levels"])**2
                else:
                    assert stats["adaptive_meshes"]==1 and stats["triangles"]<=2*4**stats["max_levels"]
                    adaptive.update(stats)
                assert stats["prepare_ms"]>=0 and 0<=stats["peak_metres"]<=.4
                return c.read(job,"rgba"),c.read(job,"geom")

            d="/materials/0/displacement"
            r="/meshes/0/refinement"
            schema=c.call("describe")
            assert schema["limits"]["refinement"]["triangles"]==1048576
            default=dict(levels=0,scheme="linear",boundary="smooth",normals="auto",seams="reject",max_displacement=0,target_edge_length=0)
            default.update(strategy="uniform",min_levels=0,target_edge_pixels=0,target_displacement_error=0)
            assert schema["limits"]["refinement"]["probe_points"]==32000000
            fields=c.call("describe",section="snapshot")["snapshot"]["properties"]["meshes"]["items"]["properties"]["refinement"]["properties"]
            assert {key:field["default"] for key,field in fields.items()}==default
            assert read(0,r)==default and read(0,d)==dict(type="float",scale=1,value=.25)
            for key,bad in zip(default,[8,"catmull","keep","mixed","ignore",-1,-1,"other",-1,65537,-1]):
                edit(r+"/"+key,bad,error=True,op="add")
            for bad in (dict(value=1,type="vector3"),dict(value=[1,1,1]),dict(value=True),dict(value=.1,scale="x"),
                        dict(type="bad",value=.1),dict(value={"node":"missing"}),dict(value=.2,units="cm")):
                edit(d,bad,error=True)
            edit(r,dict(max_displacement=.1),error=True)
            for bad in (dict(levels=0,target_edge_length=1),dict(levels=1),dict(levels=3,scheme="loop",target_edge_pixels=1),
                        dict(levels=2,min_levels=3,target_displacement_error=.01)):
                edit(r,dict(strategy="adaptive",**bad),error=True)
            for name in ("min_levels","target_edge_pixels","target_displacement_error"):
                edit(r,dict(levels=2,**{name:1}),error=True)
            edit("/materials/0",dict(kind="open_pbr_surface",displacement=dict(type="vector3",value={"node":"v"}),
                                    nodes=dict(v=dict(op="viewdirection",type="vector3",inputs={}))),error=True)
            assert not c.call("info")["revisions"]
            options=dict(levels=2,scheme="loop",boundary="pin",seams="average",normals="preserve",
                         max_displacement=.4,target_edge_length=.5)
            options={**default,**options}
            rev=edit(r,options,edit(d,vector))
            assert read(rev,r)==options and read(rev,d)==vector
            assert "triangles=32" in call("validate",revision=rev)["report"]
            coarser=edit(r+"/target_edge_length",.8,rev)
            assert "triangles=8" in call("validate",revision=coarser)["report"]
            capped=edit(r+"/target_edge_length",.001,rev)
            assert "triangles=32" in call("validate",revision=capped)["report"]
            result=render(rev)
            check_plane(result[1],(-.23,.155),3.125)
            exported=call("materialx",action="export",revision=rev)["xml"]
            restored=call("materialx",action="apply",revision=rev,xml=exported)["revision"]
            assert render(restored)==result
            assert render(edit(r+"/boundary","smooth",rev))[1]!=result[1]
            edit("/meshes/0/uv_sets/0/values",[[0,0]]*4,rev,True)
            # Seam discrepancy at vertex 0. Averaging offsets leaves one
            # shared vertex per topological edge and permits rendering.
            arg=dict(op="extract",type="float",inputs={"in":{"node":"uv"},"index":0})
            seam=dict(kind="open_pbr_surface",displacement=dict(value={"node":"u"},scale=.1),
                      nodes=dict(uv=dict(op="texcoord",type="vector2",inputs={}),u=arg))
            base=edit("/materials/0",seam)
            key="/meshes/0/uv_sets/0/indices/3"
            edit(key,1,base,True)
            averaged=edit(key,1,edit(r,dict(seams="average"),base))
            assert render(averaged)[1]!=render(base)[1]
            # A 1.2 x 1 m rectangle at z=3 spans 10 x 8 1/3 px. Only
            # its diagonal exceeds 11. Neither side is split twice.
            mode=dict(strategy="adaptive",levels=4,min_levels=0,target_edge_pixels=11,
                      target_displacement_error=.001)
            screen=edit(r,mode)
            assert read(screen,r)=={**default,**mode}
            stats={}
            check_plane(render(screen,adaptive=stats)[1],(0,0),2.75)
            assert (stats["vertices"],stats["triangles"],stats["transition_faces"],stats["capped_edges"],
                    stats["max_levels"],stats["probe_points"])==(5,4,2,0,1,42),stats
            far=edit("/camera/eye",[0,0,6],screen)
            preflight=call("validate",revision=far)
            assert preflight["refinement_stats"]["triangles"]==2
            scaled=call("validate",revision=far,width=70,height=50)["refinement_stats"]
            for k in ("vertices","triangles","transition_faces","capped_edges","max_levels","probe_points"):
                assert scaled[k]==stats[k]
            assert "refinement_stats " not in preflight["report"]
            floor=edit(r+"/min_levels",2,far)
            assert "triangles=32 " in call("validate",revision=floor)["report"]
            assert "triangles=4 " in call("validate",revision=edit("/camera/eye",[0,0,3],far))["report"]
            # A non-displaced material cannot satisfy a displacement target.
            edit("/materials/0",dict(kind="diffuse",color=[1,1,1]),screen,True)
            adaptive=edit(r,dict(mode,seams="average",min_levels=1),base)
            shifted=edit(key,1,adaptive)
            assert render(shifted,adaptive={})[1]!=render(adaptive,adaptive={})[1]
            fixture=(ROOT/"fixtures/relief.mtlx").read_text()
            info=call("materialx",action="library",category="displacement")
            assert {nd["name"] for nd in info["definitions"]}=={"ND_displacement_float","ND_displacement_vector3"}
            stage=edit(r,dict(levels=4,max_displacement=.3))
            rev=call("materialx",action="apply",xml=fixture,revision=stage)["revision"]
            assert read(rev,d)==dict(type="float",value={"node":"wave"},scale=.08)
            frozen=json.loads(c.snapshot("detail",rev))
            results={}
            for backend in ("cpu","metal"):
                results[backend]=render(rev,backend)
                check=frame(frozen,backend)
                assert results[backend]==check,(backend,results[backend][0]==check[0],
                    [(i,a,b) for i,(a,b) in enumerate(zip(struct.iter_unpack("<4f4I",results[backend][1]),
                                                         struct.iter_unpack("<4f4I",check[1]))) if a!=b][:4])
            # Keep the exact shared vertex in a separate coverage test.
            # Incident triangle normals and face IDs differ at the tie.
            centred=edit("/camera/shift",[0,0],rev)
            for backend in ("cpu","metal","metal"):
                _,geom=render(centred,backend)
                hit=struct.unpack_from("<4f4I",geom,437*32)
                assert hit[4:6]==(1,1) and hit[6]>0 and abs(hit[0]-2.92)<2.e-6,hit
            a,b=[array("f",v[0]) for v in results.values()]
            error=math.sqrt(sum((x-y)**2 for i,(x,y) in enumerate(zip(a,b)) if i%4!=3)/
                            sum(x*x for i,x in enumerate(a) if i%4!=3))
            assert error<.01,error
            changed=edit(d+"/scale",0,rev)
            assert render(changed)[1]!=results["metal"][1]
            assert render(edit(d+"/scale",.08,changed))==results["metal"]
            xml=call("materialx",action="export",revision=rev)["xml"]
            assert render(call("materialx",action="apply",xml=xml,revision=stage)["revision"])==results["metal"]
            # Pilot decisions are backend independent. Check a continuous
            # MaterialX graph, exact CLI parity and replay after retuning.
            settings=dict(strategy="adaptive",levels=6,min_levels=3,target_displacement_error=.008)
            fine=edit(r,settings,rev)
            coarse=edit(r+"/target_displacement_error",.03,fine)
            assert read(fine,r)=={**default,**settings}
            a,b,other={},{},{}
            gpu=render(fine,adaptive=a)
            cpu=render(fine,"cpu",b)
            reduced=render(coarse,adaptive=other)
            for name in ("vertices","triangles","transition_faces","capped_edges","probe_points"):
                assert a[name]==b[name]>0,(name,a,b)
            assert other["triangles"]<a["triangles"]<8192 and reduced[1]!=gpu[1]
            snapshot=json.loads(c.snapshot("detail",fine))
            assert gpu==frame(snapshot) and cpu==frame(snapshot,"cpu")
            assert render(edit(r+"/target_displacement_error",.008,coarse),adaptive={})==gpu
            print("Adaptive MCP targets, moving camera, graph probes, transitions and exact replay PASS",a)
            # Shared axis and oblique edge rays previously exposed isolated
            # Metal coverage holes. Preserve the exact 97 x 97 centre grid.
            panel=runpy.run_path(str(ROOT/"fixtures/relief.py"))
            expected=list(panel["reference_depths"](97))
            for target in (.008,.002):
                sample=panel["depth_scene"](snapshot["materials"][0],97,7)
                sample["meshes"][0]["refinement"].update(strategy="adaptive",min_levels=4,
                                                          target_displacement_error=target)
                cpu,gpu=[array("f",frame(sample,backend,1)[1])[::8] for backend in ("cpu","metal")]
                assert len(cpu)==len(gpu)==len(expected)
                assert max(abs(x-y) for x,y in zip(cpu,gpu))<1e-5
                for depths in (cpu,gpu):
                    residuals=[abs(x-y) for x,y in zip(depths,expected)]
                    assert max(residuals)<2.1*target and math.sqrt(math.fsum(x*x for x in residuals)/len(expected))<target
            print("Adaptive continuous depth and exact 97 x 97 CPU/Metal coverage PASS")
            print(f"MaterialX displacement MCP schema, invalid edits, seams, effects and replay, linear L2 {error:.9g} PASS")
        finally:
            p.stdin.close()
            assert p.wait(timeout=10)==0


def editions(work,command):
    """Nested geometry collections, group defaults and variant precedence."""
    xml=ROOT/"fixtures/editions.mtlx"
    text=xml.read_text()
    def cli(*args):
        return json.loads(subprocess.check_output([ROOT/"build/pbr/env/bin/python",ROOT/"tools/materialx_io.py",
                                                   *args,xml,"--scene",STUDIO],cwd=work))
    with subprocess.Popen([sys.executable,ROOT/"tools/mote_mcp.py","--scene",STUDIO],cwd=work,text=True,
                          stdin=subprocess.PIPE,stdout=subprocess.PIPE) as p:
        try:
            c=Client(p)
            c.send("initialize",dict(protocolVersion="2025-11-25",capabilities={},clientInfo=dict(name="editions",version="1")))
            c.send("notifications/initialized",notify=True)
            def mx(mode,**args):
                return c.call("materialx",scene="studio",action=mode,**args)
            def image(rev,backend="metal"):
                job=c.call("render",scene="studio",revision=rev,format="raw",backend=backend,spp=8)["job"]
                assert c.wait(job)["state"]=="complete"
                return c.read(job,"rgba")

            desc=c.call("describe",section="openpbr")["openpbr"]["looks"]
            assert desc["assignment_order"]==["reject","materialx"]
            meta=mx("looks",xml=text)
            assert meta==cli("looks") and meta["look_groups"]["exhibition"]["default"]=="gallery"
            assert meta["shader_parents"]=={"enamel":"base"}
            assert meta["inherits"]=={"edition":"gallery"}
            assert set(meta["variant_sets"]["colour"]["variants"])=={"teal","ochre"}
            assert len(meta["variant_assignments"])==3
            opts=dict(xml=text,look="colours")
            report=mx("inspect",**opts)
            assert report==cli("inspect","--look","colours")
            assert [a["source"] for a in report["assignments"]]==["gallery","edition"]
            assert len(report["materials"])==2
            teal={"set":"colour","variant":"teal"}
            for bad in ([teal,teal],[dict(teal,variant="absent")],[dict(teal,set="absent")]):
                mx("apply",**opts,variants=bad,error=True)
            for bad in (text.replace('inherit="gallery"','inherit="edition"'),
                        text.replace('inherit="base"','inherit="enamel"'),
                        text.replace('inherit="base"','inherit="raise"'),
                        text.replace('inherit="base"','inherit="absent"'),
                        text.replace('includecollection="stage"','includecollection="deck"'),
                        text.replace('looks="colours"','looks="exhibition"'),
                        text.replace('default="gallery"','default="nowhere"'),
                        text.replace('value="0.085"','value="0.5, 1, 1"'),
                        text.replace('name="profile" nodedef','name="shape" nodedef'),
                        text.replace('value="0.02, 0.32, 0.35"','value="-1, 1, 1"')):
                mx("apply",xml=bad,look="colours",error=True)
            # Both assignments hit the prop. A leaf beats a later root,
            # while same-path ties resolve by document order on explicit opt-in.
            patch='<materialassign name="all" material="paint" geom="/"/>'
            overlap=text.replace('  </look>\n  <lookgroup',f'    {patch}\n  </look>\n  <lookgroup')
            mx("apply",xml=overlap,look="edition",error=True)
            permitted=dict(xml=overlap,look="edition",assignment_order="materialx")
            assert mx("inspect",**permitted)["materials"]==report["materials"]
            tie=overlap.replace('name="all" material="paint" geom="/"','name="all" material="paint" geom="/instances/i1"')
            assert len(mx("inspect",**dict(permitted,xml=tie))["materials"])==1
            assert mx("apply",**opts,dry_run=True)["revision"] is None
            assert not c.call("info")["revisions"]
            original=mx("apply",**opts)["revision"]
            doc=json.loads(c.snapshot("studio",original))
            assert doc==cli("apply","--look","colours")
            assert doc["materials"][2]["inputs"]==dict(base_color=[.82,.34,.04],specular_roughness=.45,coat_weight=.33)
            single=mx("inspect",xml=text)["material"]
            assert single["inputs"]==dict(base_color=[.21,.23,.25],specular_roughness=.45,coat_weight=.33)
            assert doc["materials"][3]["displacement"]["value"]==.085
            changed=mx("apply",**opts,variants=[teal])["revision"]
            replacement=json.loads(c.snapshot("studio",changed))
            assert replacement==cli("apply","--look","colours","--variant","colour=teal")
            assert replacement["materials"][2]["inputs"]["base_color"]==[.02,.32,.35]
            assert replacement["materials"][3]==doc["materials"][3]
            plain=mx("apply",xml=text,look="exhibition")["revision"]
            out=mx("export",look="flat",revision=original)
            replay=mx("apply",look="flat",xml=out["xml"])["revision"]
            frozen=work/"edition.mote"
            frozen.write_text(json.dumps(doc))
            for backend in ("metal","cpu"):
                dest=work/("editions-"+backend)
                command("render",frozen,"--spp","8","--backend",backend,"--format","raw","--output",dest)
                pixels=image(original,backend)
                assert pixels==(dest/"frame.rgba").read_bytes()==image(replay,backend)
                assert len({pixels,image(changed,backend),image(plain,backend)})==3
            print("Look groups, nested collections, inheritance, variant scope, assignment precedence and XML replay PASS")
        finally:
            p.stdin.close()
            assert p.wait(timeout=10)==0
