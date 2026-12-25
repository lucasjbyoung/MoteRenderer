"""Closed-form lighting controls and independent stdio replay."""
import base64
import json
import math
from pathlib import Path
import struct
import subprocess
import sys
import zlib

from mcp_client import Client

ROOT = Path(__file__).resolve().parents[1]


def edited_lights():
    return [dict(kind="point",center=[0,0,4],radius=.3,intensity=[2,3,4]),
            dict(kind="sun",direction=[.6,0,.8],angle=.1,irradiance=[1,.5,.25])]


def glowing_material():
    return dict(kind="diffuse",color=[.5,.25,.125],emission=[.25,2,1],maps=dict(emission=0))


def exercise(work, command):
    normal = [0,0,1]
    surface = dict(kind="diffuse",color=[.5,.25,.125])
    mesh = dict(vertices=[[-8,-4,0],[8,-4,0],[0,12,0]],indices=[0,1,2])
    cam = dict(eye=[0,0,1],forward=[0,0,-1],right=[1e-4,0,0],up=[0,1e-4,0])
    doc = dict(version=1,width=16,height=16,camera=cam,meshes=[mesh],
               materials=[surface],instances=[dict(mesh=0,material=0)])
    point = dict(kind="point",center=[0,0,3],intensity=[9*math.pi]*3)
    sun = dict(kind="sun",direction=normal,irradiance=[math.pi]*3)
    path = work/"daylight.mote"
    def save(scene):
        path.write_text(json.dumps(scene))

    def film(name,scene,backend,n=8,depth=1):
        save(scene)
        out = work/(name+"-"+backend)
        log = command("render",path,"--backend",backend,"--depth",str(depth),"--spp",str(n),
                      "--aovs","geometry","--format","raw","--output",out)
        assert ("Mote Metal samples=" in log)==(backend=="metal")
        rgba = (out/"frame.rgba").read_bytes()
        values = list(struct.iter_unpack("<4f",rgba))
        mean = [sum(col)/len(values) for col in list(zip(*values))[:3]]
        return mean,rgba,(out/"frame.geom").read_bytes()

    def check(label,scene,expected,n=8,tol=1e-5):
        for backend in ("cpu","metal"):
            mean,_,_ = film(label,scene,backend,n)
            assert max(abs(x-y) for x,y in zip(mean,expected)) < tol, (label,backend,mean,expected)
            print(label,backend,"mean RGB",mean,"PASS")

    # Unit-facing Lambert surface. Irradiance is I/r² for both a point and
    # a uniformly radiant sphere of equal power, or E for a sun disk. At
    # this field of view the finite sensor changes the analytic RGB by <1e-8.
    for label,lamp in (("point",point),("sun",sun),("distant",dict(point,center=[0,0,6])),
                       ("sphere",dict(point,radius=1.2)),("disk",dict(sun,angle=.85))):
        finite = label in ("sphere","disk")
        rgb = [c*(.25 if label=="distant" else 1) for c in surface["color"]]
        check(label,dict(doc,light=lamp),rgb,256 if finite else 8,.001 if finite else 1e-5)
    # Visibility for delta connections and their lack of camera geometry.
    blocker = dict(mesh=0,material=0,transform=[[1,0,0],[0,1,0],[0,0,1],[0,0,2]])
    scene = dict(doc,instances=doc["instances"]+[blocker],lights=[point,sun])
    check("blocked",scene,[0]*3)
    check("unblocked",dict(scene,instances=doc["instances"]+[dict(blocker,visibility=dict(shadow=False))]),
          [2*c for c in surface["color"]],256,.004)
    # One sided shadow override on both faces of a slab is an artistic
    # replacement of direct refractive caustics. Reaching a disk after
    # transmission must not add a second copy of its direct illumination.
    slab = [dict(blocker,mesh=1,material=1,visibility=dict(shadow=False)),
            dict(blocker,material=1,visibility=dict(shadow=False),
                 transform=[[1,0,0],[0,1,0],[0,0,1],[0,0,2.1]])]
    plane = dict(mesh=0,material=0,visibility=dict(secondary=False))
    window = dict(doc,light=dict(sun,angle=.85),instances=[plane]+slab,
                  materials=[surface,dict(kind="dielectric",color=[1]*3,ior=1.52)],
                  meshes=[mesh,dict(mesh,indices=[0,2,1])])
    for backend in ("cpu","metal"):
        a = film("pane",window,backend,256,3)
        b = film("open",dict(window,instances=[plane]),backend,256,3)
        assert a[1]==b[1],(backend,a[0],b[0])
        # Primary refraction still sees the sun.
        front = dict(window,camera=dict(cam,forward=normal))
        c = film("through",front,backend,256,3)
        # With at most three bounces only double transmission can reach
        # the disk. Bound binomial noise by six standard errors at normal incidence.
        p = (1-((1.52-1)/(1.52+1))**2)**2
        trans = c[0][0]*math.sin(.85/2)**2
        assert abs(trans-p)<6*math.sqrt(p*(1-p)/(16*16*256)),(trans,p)
        print("Transparent shadow direct replay and camera refraction",backend,"PASS")
    sky = dict(width=1,height=1,pixels=[[.5]*3])
    upwards = dict(doc,camera=dict(cam,forward=normal),environment=sky)
    check("zero-size",dict(upwards,lights=[sun,point]),[.5]*3)
    check("overlap",dict(upwards,lights=[dict(sun,angle=math.pi/3)]*2),[8.5]*3)
    for backend in ("metal","cpu"):
        rgb,_,geom = film("bulb",dict(upwards,light=dict(point,radius=.5)),backend)
        z,nx,ny,nz,obj,mat,tri,light = struct.unpack_from("<4f4I",geom)
        assert abs(z-1.5)<1e-5 and nz<-.999 and (obj,mat,tri,light)==(0,0,0,1)
        assert max(abs(c-36) for c in rgb)<1e-4

    def pack(code,values):
        return dict(count=len(values)//(3 if code in ("f","B","e") else 1),
                    zlib=base64.b64encode(zlib.compress(struct.pack("<"+code*len(values),*values))).decode())
    uv = dict(name="st",values=[[0,0],[1,0],[.5,1]],indices=[0,1,2])
    tex = dict(width=1,height=1,space="hdr",tiles=[dict(number=1001,pixels=pack("f",[8,.5,3]))])
    # A backward jump exercises unsigned wrap in the index decoder.
    ix = dict(pack("I",[2,2**32-2,1]),delta=True)
    luminous = dict(doc,materials=[glowing_material()],
                    meshes=[dict(mesh,indices=ix,uv_sets=[uv])], textures=[tex])
    check("mesh-radiance",luminous,[2,1,3])
    for encoding,data,expected in (("rgb8",pack("B",[255,127,0]),[.25,254/255,0]),
                                   ("rgb16f",pack("e",[8,.5,3]),[2,1,3])):
        tile = dict(number=1001,pixels=dict(data,encoding=encoding))
        check(encoding,dict(luminous,textures=[dict(tex,tiles=[tile])]),expected)
    for bad in (dict(count=2,zlib="00"),dict(count=1,zlib=""),dict(pack("f",[1,2,3]),delta=True),
                dict(pack("f",[1,2,3]),encoding="unknown"),
                dict(pack("e",[1,2,float("inf")]),encoding="rgb16f"),
                dict(pack("B",[1,2,3]),encoding="rgb8",delta=True),
                dict(pack("f",[1,2,3]),encoding="rgb8"),
                pack("f",[1,2,-.1]),pack("f",[1,float("inf"),1])):
        invalid = dict(tex,tiles=[dict(number=1001,pixels=bad)])
        save(dict(luminous,textures=[invalid]))
        command("validate",path,fail=True)
    for light in (dict(sun,direction=[0,0,2]),dict(sun,angle=-1),dict(sun,angle=3.2),
                  dict(point,radius=1e-8),dict(point,radius=-1),dict(point,intensity=[-1,0,0]),
                  dict(point,angle=0),dict(sun,center=normal),dict(point,kind="laser")):
        save(dict(doc,light=light))
        command("validate",path,fail=True)
    for candidate in (dict(ix,delta=1),dict(ix,delta="true"),dict(ix,delta=False)):
        save(dict(doc,meshes=[dict(mesh,indices=candidate)],light=sun))
        command("validate",path,fail=True)
    base = dict(doc,lights=[point,sun])
    expected = dict(doc,lights=edited_lights())
    save(base)
    with subprocess.Popen([sys.executable,ROOT/"tools/mote_mcp.py","--scene",path],cwd=work,
                          text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        try:
            client = Client(proc)
            client.send("initialize",dict(protocolVersion="2025-11-25",capabilities={},
                        clientInfo=dict(name="emitters",version="1")))
            client.send("notifications/initialized",notify=True)
            def call(tool,**kw):
                return client.call(tool,scene="daylight",**kw)
            spec = client.call("describe",section="snapshot")["snapshot"]["properties"]["light"]
            assert spec["properties"]["kind"]["enum"]==["rectangle","point","sun"]
            assert call("inspect",view="resolved",path="/lights")["value"]==[dict(point,radius=0),dict(sun,angle=0)]
            for path_,val in [("/lights/0/radius",-1),("/lights/1/direction",[0,0,0]),("/lights/1/angle",4),
                               ("/materials/0/emission",[-1,1,0])]:
                call("edit",changes=[dict(op="add",path=path_,value=val)],error=True)
            assert call("inspect",view="resolved",path="/materials/0/emission")["value"]==[0]*3
            expected["materials"]=[dict(surface,emission=[.1,.3,.5])]
            changes = [dict(op="add" if k not in base["lights"][i] else "replace",path=f"/lights/{i}/{k}",value=v)
                       for i,row in enumerate(expected["lights"]) for k,v in row.items() if k!="kind"]
            changes.append(dict(op="add",path="/materials/0/emission",value=[.1,.3,.5]))
            call("edit",changes=changes,dry_run=True)
            rev = call("edit",changes=changes)["revision"]
            assert json.loads(client.snapshot("daylight",rev))==expected
            assert json.loads(client.snapshot("daylight"))==base
            for backend in ("cpu","metal"):
                _,rgba,geom = film("replay",expected,backend,32)
                job = call("render",revision=rev,spp=32,depth=1,backend=backend,aovs="geometry")["job"]
                assert client.wait(job)["state"]=="complete"
                assert client.read(job,"rgba")==rgba and client.read(job,"geom")==geom
                assert film("defaults",base,backend,32)[1]!=rgba
            mapped = [dict(op="remove",path="/lights")]
            for key in ("textures","materials","meshes"):
                mapped.append(dict(op="replace" if key in base else "add",path="/"+key,value=luminous[key]))
            rev = call("edit",changes=mapped)["revision"]
            assert json.loads(client.snapshot("daylight",rev))==luminous
            call("edit",revision=rev,changes=[dict(op="replace",path="/materials/0/maps/emission",value=1)],error=True)
            for backend in ("metal","cpu"):
                job = call("render",revision=rev,spp=8,depth=1,backend=backend)["job"]
                assert client.wait(job)["state"]=="complete"
                assert client.read(job,"rgba")== (work/("mesh-radiance-"+backend)/"frame.rgba").read_bytes()
            print("Sun, point and emission defaults, invalid edits, frozen revisions, CPU and Metal MCP replay PASS")
        finally:
            proc.stdin.close()
            assert proc.wait(timeout=10)==0
