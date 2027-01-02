"""Time-sampled interchange contract for both the CLI and isolated USD helpers."""
import argparse
import base64
import copy
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

from usd_export import ROOT, USD, STUDIO, CLI, invoke, film, Client, package_files

MOTION = ROOT/"fixtures/motion.mote"
PENNANT = ROOT/"fixtures/pennant.mote"


def variant():
    doc = json.loads(MOTION.read_bytes())
    clip = doc["animation"]
    clip.update(start=-2, end=50, step=3, frame=12.5, fps=[24000,1001],
                shutter=dict(open=-.25, close=.25))
    keys = clip["tracks"][0]["keys"]
    for key, height in zip(keys, (1.,2.,.5)):
        rows = key["value"]
        rows[1] = [v*height for v in rows[1]]
        rows[2] = [-v for v in rows[2]]
    doc["camera"].update(radius=.01, focus=5)
    def add(path, a, b):
        clip["tracks"].append(dict(path=path,keys=[dict(time=-2,value=a),dict(time=37.125,value=b)]))
    add("/camera/pose", [[.56,0,0],[0,.42,0],[0,0,1],[0,1.4,5]],
        [[.52,0,-.39],[0,.4875,0],[.6,0,.8],[3,1.5,4]])
    add("/camera/focus", 4, 6)
    add("/light/center", [-.6,3.5,1], [.7,3,1])
    add("/materials/1/color", [.7,.16,.04], [.05,.6,.3])
    return doc


def test(folder, reader):
    def export(source,*flags,fail=False):
        return invoke("export-scene",source,*flags,program=reader,fail=fail)
    doc = variant()
    source = folder/"mirror-shot.mote"
    source.write_text(json.dumps(doc))
    assert export(source)["time"]==12.5 and not export(source)["animated"]
    assert export(source,"--time","11.25")["animation"] is None
    for flags in (("--format","glb"),("--time","1"),("--animated",),("--units","m")):
        export(source,"--animated",*flags,fail=True)
    export(STUDIO,"--animated",fail=True)
    invoke("export-scene",MOTION,"--animated",program=CLI,fail=True)
    plan = export(source,"--animated")
    assert plan["ready"] and plan["animated"] and plan["time"] is None and plan["dry_run"]
    assert plan["animation"] == dict(start=-2,end=50,step=3,fps=[24000,1001],tracks=6,keys=14,vectors=0)
    bad = folder/"blocked.mote"
    out = folder/"forbidden"
    for field, a, b, reason in (("/instances/1/mask",255,0,"masks"),("/camera/radius",.02,.01,"pupil"),
                                ("/materials/0/emission",[0]*3,[1]*3,"Emissive"),
                                ("/materials/0/color",[0]*3,[1]*3,"Held")):
        wrong = copy.deepcopy(doc)
        wrong["animation"]["tracks"].append(dict(path=field,interpolation="hold" if reason in ("Held","masks") else "linear",
                                                keys=[dict(time=0,value=a),dict(time=1,value=b)]))
        bad.write_text(json.dumps(wrong))
        check = export(bad,"--animated","--allow-lossy")
        assert not check["ready"] and any(reason in s for s in check["blocked"]),check
        export(bad,"--animated","--allow-lossy","--output",out,fail=True)
        assert not out.exists()
    too_many = json.loads(MOTION.read_bytes())
    too_many["animation"]["tracks"][1]["keys"] = [dict(time=i,value=[1,1,1]) for i in range(65536)]
    bad.write_text(json.dumps(too_many))
    assert "65,536" in export(bad,"--animated")["blocked"][0]
    points = export(ROOT/"fixtures/particles.mote","--animated")
    assert any("Particle" in s for s in points["blocked"])
    from waves import sheet, vectors
    ripples = sheet()
    del ripples["lights"]
    ripples["light"] = json.loads(STUDIO.read_text())["light"]
    # A supported track must not conceal the absence of exported waves.
    ripples["animation"]["tracks"].append(dict(path="/camera/eye",keys=[dict(time=0,value=[0,2,0])]))
    bad.write_text(json.dumps(ripples))
    blocked = export(bad,"--animated","--allow-lossy")
    assert not blocked["ready"] and any("Procedural waves" in s for s in blocked["blocked"])
    export(bad,"--animated","--allow-lossy","--output",out,fail=True)
    assert not out.exists()
    still = folder/"wave-pose"
    report = export(bad,"--time","1.5","--format","usdc","--output",still)
    assert report["ready"] and report["time"]==1.5 and not report["animated"]
    baked = invoke("evaluate",bad,"--time","1.5",program=CLI)["meshes"][0]
    actual = invoke("snapshot",still/"Scene.usdc",program=reader)["meshes"][0]
    assert actual["indices"]==baked["indices"] and actual["normals"]["indices"]==baked["normals"]["indices"]
    assert actual["vertices"]==list(map(list,vectors(baked["vertices"])))
    assert actual["normals"]["values"]==list(map(list,vectors(baked["normals"]["values"])))
    print("Single wave pose USDC vertices and normals exact, animated export blocked")
    for model in (MOTION,PENNANT,source):
        for ext in ("usda","usdc","usdz"):
            tag = model.stem+"-"+ext
            dest = folder/tag
            start = time.monotonic()
            result = export(model,"--animated","--format",ext,"--output",dest)
            elapsed = 1000*(time.monotonic()-start)
            assert result["ready"] and not result["dry_run"]
            moved = dest.rename(folder/("Moved "+tag))
            path = moved/("Scene."+ext)
            before = path.read_bytes()
            export(model,"--animated","--format",ext,"--output",moved,fail=True)
            assert path.read_bytes()==before
            subprocess.run([ROOT/"build/sdk/local/bin/usdchecker",path],check=True,stdout=subprocess.PIPE)
            if ext=="usdz":
                assert package_files(path)["Scene.usdc"]==(folder/("Moved "+model.stem+"-usdc")/"Scene.usdc").read_bytes()
            if ext=="usda":
                text = before.decode()
                assert "timeSamples" in text and "startTimeCode" in text and "endTimeCode" in text
                if model==PENNANT:
                    assert "primvars:normals.timeSamples" in text and "points.timeSamples" in text
                    assert result["animation"]["vectors"]==15
                else:
                    assert "quatd xformOp:orient.timeSamples" in text and "matrix4d xformOp:transform.timeSamples" not in text
            if model!=source:
                pose = folder/(tag+".mote")
                pose.write_text(json.dumps(invoke("snapshot",path,program=reader)))
                start_pose = folder/"start.mote"
                start_pose.write_text(json.dumps(invoke("evaluate",model,"--time","1",program=CLI)))
                # The existing 50 mm USD gate converts tenths of a metre to metres
                # in float, including the 0.4 aperture on Pennant. Isolate that
                # conversion from animation by also exporting a static start pose.
                single = folder/("single-"+tag)
                export(model,"--time","1","--format",ext,"--output",single)
                frozen = invoke("snapshot",single/path.name,program=reader)
                assert frozen==json.loads(pose.read_bytes())
                if model==PENNANT:
                    value = json.loads(start_pose.read_bytes())
                    assert abs(frozen["camera"]["up"][1]-.4)<4e-8
                    value["camera"]["up"] = frozen["camera"]["up"]
                    start_pose.write_text(json.dumps(value))
                assert film(folder,tag+"-default",pose)==film(folder,tag+"-start",start_pose)
            print(f"{tag} {elapsed:.2f} ms, {len(before)} bytes, {result['animation']['keys']} keys")
    # A valid start and end with a collapsed midpoint must fail on staged
    # sample verification and leave no partially delivered folder.
    collapsed = json.loads(PENNANT.read_bytes())
    key = collapsed["animation"]["tracks"][0]["keys"][1]
    key["value"] = [[0,0,0]]*4
    bad.write_text(json.dumps(collapsed))
    for fmt in ("usda","usdz"):
        export(bad,"--animated","--format",fmt,"--output",out,fail=True)
        assert not out.exists() and not list(folder.glob(".mote-export-*"))
    print("Time codes, animation preflight, sparse keys, default pose, relocation and no clobber PASS")


def agent(folder,reader=USD):
    # Exercise the exact standalone helper under test, even when the development
    # checkout also contains a USD CLI. Keep the server's real tool discovery.
    server = ROOT/"tools/mote_mcp.py"
    if reader!=USD:
        home = folder/"isolated"
        (home/"tools").mkdir(parents=True)
        (home/"build/portable").mkdir(parents=True)
        for name in ("mote_mcp.py","scene_edits.py","render_presets.py"):
            shutil.copyfile(ROOT/"tools"/name,home/"tools"/name)
        server = home/"tools/mote_mcp.py"
        (home/"build/mote-render").symlink_to(CLI)
        (home/"build/portable/Mote.app").symlink_to(reader.parents[2])
    source = folder/"moving.mote"
    doc = json.loads(MOTION.read_bytes())
    doc["instances"] += [{**doc["instances"][1],"id":f"copy{i}"} for i in range(240)]
    source.write_text(json.dumps(doc))
    with subprocess.Popen([sys.executable,server,"--scene",source],
                          stdin=subprocess.PIPE,stdout=subprocess.PIPE,cwd=folder,text=True) as proc:
        try:
            c = Client(proc)
            c.send("initialize",dict(protocolVersion="2025-11-25",capabilities={},
                                     clientInfo=dict(name="usd-shot",version="1")))
            c.send("notifications/initialized",notify=True)
            tool = next(t for t in c.send("tools/list")["tools"] if t["name"]=="mote_export_scene")
            assert tool["inputSchema"]["properties"]["animated"]["default"] is False
            source.unlink()
            assert not c.call("export_scene",scene="moving")["animated"]
            for flags in [dict(animated=1),dict(animated=True,time=1),dict(animated=True,format="obj")]:
                c.call("export_scene",scene="moving",error=True,**flags)
            args = dict(scene="moving",animated=True)
            plan = c.call("export_scene",**args)
            assert plan["animation"]["keys"]==6 and plan["dry_run"]
            patch = dict(op="replace",path="/animation/tracks/0/keys/1/time",value=23.125)
            rev = c.call("edit",scene="moving",changes=[patch])["revision"]
            result = c.call("export_scene",**args,revision=rev,dry_run=False)
            assert result["animated"] and result["revision"]==rev and result["export_ms"]>0
            c.call("edit",scene="moving",changes=[dict(patch,value=22)])
            data = bytearray()
            pages = 0
            while True:
                page = c.call("export_file",export=result["export"],file=0,offset=len(data))
                data.extend(base64.b64decode(page["base64"],validate=True))
                pages += 1
                if page["next"] is None:
                    break
                assert page["next"]==len(data)
            assert len(data)==result["bytes"] and pages>1 and b"23.125:" in data
            doc["animation"]["tracks"][0]["keys"][1]["time"]=23.125
            source.write_text(json.dumps(doc))
            expected = folder/"direct"
            invoke("export-scene",source,"--animated","--output",expected,program=reader)
            assert data==(expected/"Scene.usda").read_bytes()
            packed = c.call("export_scene",**args,format="usdz",revision=rev,dry_run=False)
            assert packed["revision"]==rev and packed["files"]==["Scene.usdz"]
            content = bytearray()
            while True:
                page = c.call("export_file",export=packed["export"],file=0,offset=len(content))
                content.extend(base64.b64decode(page["base64"],validate=True))
                if page["next"] is None:
                    break
                assert page["next"]==len(content)
            assert len(content)==packed["bytes"]
            path = folder/"MCP shot.usdz"
            path.write_bytes(content)
            direct = folder/"binary"
            invoke("export-scene",source,"--animated","--format","usdc","--output",direct,program=reader)
            assert package_files(path)["Scene.usdc"]==(direct/"Scene.usdc").read_bytes()
            print("MCP animated discovery, immutable revision, paging and exact CLI replay PASS",pages,len(data))
        finally:
            proc.stdin.close()
            proc.wait(timeout=15)


def playback(folder):
    """Compare host-evaluated world vertices in metres at frames and subframes."""
    host = os.environ.get("BLENDER","/Applications/Blender.app/Contents/MacOS/Blender")
    work = folder/"player"
    work.mkdir()
    for ext in ("usda","usdc","usdz"):
        for model in (MOTION,PENNANT):
            path = folder/("Moved "+model.stem+"-"+ext)/("Scene."+ext)
            shutil.copyfile(path,work/(model.stem+"."+ext))
    env = dict(os.environ,MOTE_BLENDER_OUT=str(work),TMPDIR=str(work),MOTE_TEST="usd-playback",
               BLENDER_USER_RESOURCES=str(work/"env"),PYTHONDONTWRITEBYTECODE="1")
    subprocess.run([host,"--background","--factory-startup","--offline-mode","--disable-autoexec",
                    "--python-exit-code","1","--python",ROOT/"tests/blender.py"],cwd=work,
                   env=env,check=True,timeout=60,stdout=subprocess.DEVNULL)
    data = json.loads((work/"playback.json").read_bytes())
    for model in (MOTION,PENNANT):
        result = data[model.stem+".usda"]
        assert result==data[model.stem+".usdc"]==data[model.stem+".usdz"]
        assert len(result["times"])==(7 if model==MOTION else 5)
        worst = 0
        for t,actual in zip(result["times"],result["poses"],strict=True):
            pose = invoke("evaluate",model,"--time",str(t),program=CLI)
            for obj,points in zip(pose["instances"],actual,strict=True):
                vertices = pose["meshes"][obj["mesh"]]["vertices"]
                for v,p in zip(vertices,points,strict=True):
                    if "transform" in obj:
                        basis = obj["transform"]
                        v = [basis[3][j]+sum(v[i]*basis[i][j] for i in range(3)) for j in range(3)]
                    worst = max(worst,max(abs(x-y) for x,y in zip(v,p,strict=True)))
        assert worst < 2e-6,worst
        print("Blender 5.3.1 playback",model.stem,"max world coordinate error",worst)


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("helper",nargs="?",type=Path,default=USD)
    parser.add_argument("--blender",action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(dir=ROOT/"build") as tmp:
        helper = args.helper.resolve()
        test(Path(tmp),helper)
        agent(Path(tmp),helper)
        if args.blender:
            playback(Path(tmp))
