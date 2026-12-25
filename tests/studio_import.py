"""3DS conversion, view framing and session isolation through public interfaces."""
from array import array
import json
import math
from pathlib import Path
import runpy
import subprocess
import sys
import time

from mcp_client import Client

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = runpy.run_path(str(ROOT/"fixtures/fold.py"))


def unit(v):
    n = math.sqrt(sum(x*x for x in v))
    return [x/n for x in v]


def native():
    # The expected editor pose is constructed in metres, independent of the
    # chunk writer and reader. Reproduce the front camera and lighting by hand.
    r = math.sqrt(2+.4375**2)
    distance = 1.08*r*math.hypot(1,.34375)/.34375
    camera = dict(eye=[0,.4375,distance], forward=[0,0,-1], right=[.55,0,0], up=[0,.34375,0], focus=distance)
    def lamp(x,y,z,emission):
        nx, ny, nz = unit([-x,-y,-z])
        a, _, b = unit([nz,0,-nx])
        return dict(center=[x*r,.4375+y*r,z*r], u=[a*r,0,b*r],
                    v=[ny*b*r,(nz*a-nx*b)*r,-ny*a*r], emission=emission)
    lights = [lamp(-2.6,2,1.6,[22,20,17]), lamp(2.9,.65,1.4,[12,15,19])]
    edge = unit([1.125,-1.5,6])
    a, b, c, d = [-.375,.125,0], [.625,.125,0], [.625,.875,0], [-.375,.875,.375]
    def corners(rows):
        return dict(values=rows, indices=[0,1,2])
    meshes = [
        dict(vertices=[a,b,c], indices=[0,1,2], normals=corners([edge,[0,0,1],edge]),
             uv_sets=[dict(name="st", **corners([[0,0],[1,0],[1,1]]))]),
        dict(vertices=[a,c,d], indices=[0,1,2], normals=corners([edge,edge,unit([1.125,-1.5,3])])),
        dict(vertices=[[-1,0,1],[1,0,1],[1,0,-1],[-1,0,-1]], indices=[0,1,2,0,2,3])]
    materials = [dict(kind="diffuse", color=[1,1,1], maps=dict(color=0)),
                 dict(kind="diffuse", color=[215/255,65/255,23/255]),
                 dict(kind="diffuse", color=[31/255,48/255,70/255])]
    image = dict(width=2, height=2, space="srgb",
                 tiles=[dict(number=1001, pixels=[[0,0,1],[1,1,1],[1,0,0],[0,1,0]])])
    return dict(version=1, width=960, height=600, camera=camera, lights=lights,
                meshes=meshes, instances=[dict(mesh=i,material=i) for i in range(3)],
                materials=materials, textures=[image])


def exercise(work, command):
    folder = work/"studio-import"
    FIXTURE["write"](folder)
    source = folder/"fold.3ds"
    raw = source.read_bytes()
    def convert(*args):
        return json.loads(command("import-3ds",source,"--report",*args))
    start = time.monotonic()
    data = convert()
    print("3DS conversion including process %.2f ms" % (1000*(time.monotonic()-start)))
    report, scene = data["report"], data["snapshot"]
    assert report["bounds"] == [[-1,0,-1],[1,.875,1]]
    assert report["settings"] == dict(units="m",scale_mode="multiply",up_axis="z",coordinates="world",textures="relative",view="perspective")
    assert report["maps"] == [dict(material=0,reference="maps/grid.png",index=0,status="resolved")]
    assert report["skipped"] == dict(lights=1,cameras=1,keyframe_blocks=1,chunks=["0x7777"])
    assert report["smooth_faces"] == 2 and report["triangles"] == 4 and report["matrices"] == 1
    assert len(scene["instances"]) == 3 and scene["instances"][1]["transform"][3] == [.125,.125,0]
    m0,m1,_ = scene["meshes"]
    assert m0["normals"]["values"][0] == m1["normals"]["values"][0]
    assert m0["uv_sets"][0]["values"][0] != m1["uv_sets"][0]["values"][0]
    assert "textures" not in convert("--textures","ignore")["snapshot"]
    assert convert("--up-axis","y")["report"]["bounds"] == [[-1,-1,0],[1,1,.875]]
    assert convert("--units","cm")["report"]["metres_per_unit"] == .005
    assert convert("--scale-mode","divide")["report"]["bounds"] == [[-4,0,-4],[4,3.5,4]]
    assert convert("--scale-mode","ignore")["report"]["metres_per_unit"] == 1
    assert convert("--view","top")["snapshot"]["camera"]["forward"] == [0,-1,0]
    assert convert("--coordinates","local")["snapshot"] != scene
    source.write_bytes(FIXTURE["assembly"](second_map="./maps/grid.png"))
    shared = convert()
    assert len(shared["snapshot"]["textures"]) == 1
    assert [entry["index"] for entry in shared["report"]["maps"]] == [0,0]
    assert shared["snapshot"]["materials"][1]["maps"] == dict(color=0)
    source.write_bytes(FIXTURE["assembly"](local=True))
    assert convert("--coordinates","local")["snapshot"] == scene
    source.write_bytes(FIXTURE["assembly"](smooth=2))
    assert convert()["snapshot"]["meshes"][0]["normals"]["values"][0] == [0,0,1]
    for blob in [raw[:5], raw[:-1], raw+b"x", b"MM\x05\0\0\0", FIXTURE["assembly"](invalid=True),
                 raw[:8]+bytes(4)+raw[12:]]:
        source.write_bytes(blob)
        command("import-3ds",source,fail=True)
    for path,status in [("lost.png","missing"),("../grid.png","outside"),("/tmp/grid.png","outside")]:
        source.write_bytes(FIXTURE["assembly"](texture=path))
        missing = convert()
        assert missing["report"]["maps"][0]["status"] == status and "textures" not in missing["snapshot"]
        assert convert("--relink","0",folder/"maps/grid.png")["snapshot"] == scene
    link=folder/"alias.png"
    link.symlink_to(folder/"maps/grid.png")
    source.write_bytes(FIXTURE["assembly"](texture="alias.png"))
    assert convert()["report"]["maps"][0]["status"] == "outside"
    source.write_bytes(raw)
    alternate = dict(units="in",scale_mode="divide",up_axis="y",coordinates="local",textures="ignore",view="top")
    other = convert(*(arg for k,v in alternate.items() for arg in ("--"+k.replace("_","-"),v)))
    assert other["report"]["settings"] == alternate
    for args in [("--units","km"),("--scale-mode","auto"),("--view","bad"),("--up-axis","x"),("--relink","1",source),
                 ("--relink","0",folder/"missing.png"),("--textures","ignore","--relink","0",source)]:
        command("import-3ds",source,*args,fail=True)
    reference = folder/"hand.mote"
    reference.write_text(json.dumps(native()))
    converted = folder/"native.mote"
    converted.write_text(command("import-3ds",source,"--view","front"))
    def film(path, tag, backend="metal"):
        out=folder/tag
        command("render",path,"--output",out,"--width","128","--height","80","--format","raw",
                "--spp","32","--backend",backend)
        return (out/"frame.rgba").read_bytes()
    for backend in ("cpu","metal"):
        compare = film(reference,"expected-"+backend,backend)
        actual = film(converted,"converted-"+backend,backend)
        x,y = array("f",compare),array("f",actual)
        assert len(x)==len(y)==128*80*4
        err=math.sqrt(sum((a-b)**2 for a,b in zip(x,y))/sum(v*v for i,v in enumerate(x) if i%4!=3))
        print(f"3DS {backend} vs hand-built frame linear RGB L2 {err:.9g}")
        assert err<1.e-5
    original = film(source,"direct")
    default = folder/"default.mote"
    default.write_text(json.dumps(scene))
    stationary = json.loads(command("navigate",default))
    assert original != actual and source.read_bytes() == raw
    options=dict(frame="selection",target=0,yaw=25,pitch=-12,pan_x=.03,pan_y=-.04,dolly=.92)
    flags=[arg for k,v in options.items() for arg in ("--"+k.replace("_","-"),str(v))]
    shot=json.loads(command("navigate",converted,*flags))
    assert shot["settings"]==options and shot["camera"]["eye"]!=native()["camera"]["eye"]
    assert json.loads(command("navigate",converted,"--yaw","-2.5e+1","--pan-x",".03"))["settings"]["yaw"]==-25
    for args in [("--frame","selection"),("--target","0"),("--frame","selection","--target","4"),
                 ("--pitch","nan"),("--yaw","400"),("--dolly","0"),
                 *(("--yaw",bad) for bad in (""," 1","+1","1 ","1,5","-0X1p1","0x1","1e309","1e-999","-.","inf","1.2x"))]:
        command("navigate",converted,*args,fail=True)
    fit = json.loads(command("navigate",converted,"--frame","scene"))["camera"]
    assert fit["shift"] == [0,0]
    assert math.dist(fit["eye"],native()["camera"]["eye"]) < 1e-6
    # The selected front-facing triangle has a 1 x 0.75 metre bounding box.
    selection = json.loads(command("navigate",converted,"--frame","selection","--target","0"))["camera"]
    assert math.dist(selection["eye"][:2],[.125,.5]) < 1e-6
    assert abs(selection["focus"]-1.08*.625*math.hypot(1,.34375)/.34375)<1e-6
    turn=json.loads(command("navigate",converted,"--yaw","90","--dolly",".5"))["camera"]
    assert math.dist(turn["forward"],[-1,0,0]) < 1e-6
    assert math.dist(turn["eye"],[fit["focus"]*.5,.4375,0]) < 1e-6
    hidden = dict(scene,instances=[dict(item,mask=0) for item in scene["instances"]])
    off=folder/"hidden.mote"
    off.write_text(json.dumps(hidden))
    command("navigate",off,"--frame","scene",fail=True)
    swatch=folder/"ivory.png"
    swatch.write_bytes(FIXTURE["png"]([[255]*6]*2))
    native_schema=json.loads(command("schema"))
    with subprocess.Popen([sys.executable,ROOT/"tools/mote_mcp.py","--scene",source,
                           "--texture","srgb",swatch],text=True,cwd=work,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        try:
            c=Client(proc)
            c.send("initialize",dict(protocolVersion="2025-11-25",capabilities={},clientInfo=dict(name="model-test",version="1")))
            c.send("notifications/initialized",notify=True)
            tools={t["name"]:t for t in c.send("tools/list")["tools"]}
            assert c.call("info")["origins"]==dict(fold="3ds_snapshot")
            for section in ("import_3ds","navigate"):
                fields=tools["mote_"+section]["inputSchema"]["properties"]
                assert c.call("describe",section=section)[section]==native_schema[section]
                assert all(fields[k]==v for k,v in native_schema[section].items())
            source.unlink()
            (folder/"maps/grid.png").unlink()
            swatch.unlink()
            def request(rev):
                job=c.call("render",scene="fold",revision=rev,width=128,height=80,spp=32,format="raw")["job"]
                assert c.wait(job)["state"]=="complete"
                return c.read(job,"rgba")
            assert json.loads(c.snapshot("fold"))==scene and request(0)==original
            preview=c.call("import_3ds",scene="fold",dry_run=True)
            assert preview["report"]==report and preview["revision"] is None
            assert c.call("import_3ds",scene="fold",dry_run=True,**alternate)["report"]==other["report"]
            nav=c.call("navigate",scene="fold",dry_run=True)
            assert nav["camera"]==stationary["camera"] and nav["settings"]==stationary["settings"]
            for bad in (dict(units="yd"),dict(scale_mode="inverse"),dict(relink=[dict(material=0,texture="file.png")]),dict(path="fold.3ds")):
                c.call("import_3ds",scene="fold",error=True,**bad)
            result=c.call("import_3ds",scene="fold",view="front")
            assert result["revision"]==1 and request(1)==actual
            assert c.call("navigate",scene="fold",revision=1,dry_run=True,**options)["camera"]==shot["camera"]
            for bad in (dict(target=0),dict(dolly=-1),dict(yaw=True),dict(frame="selection",target=8)):
                c.call("navigate",scene="fold",error=True,**bad)
            changed=c.call("navigate",scene="fold",revision=1,**options)
            assert changed["revision"]==2 and changed["settings"]==options
            moved=folder/"moved.mote"
            moved.write_text(json.dumps(dict(json.loads(converted.read_text()),camera=shot["camera"])))
            assert request(2)==film(moved,"moved")!=actual
            linked=c.call("import_3ds",scene="fold",relink=[dict(material=0,texture="ivory")])
            assert linked["report"]["maps"][0]["status"]=="relinked" and request(3)!=original
            assert request(0)==original
            print("3DS frozen catalog, relink, view controls and camera revision replay PASS")
        finally:
            proc.stdin.close()
            assert proc.wait(timeout=10)==0
