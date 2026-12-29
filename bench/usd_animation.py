"""Check actual Mote exports with the separate Python OpenUSD SDK, then render the sampled poses."""
from array import array
import argparse
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from pxr import Usd, UsdGeom

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tests"))
from usd_animation import variant, MOTION, PENNANT, CLI, USD, invoke, film


def distance(a,b):
    return max(abs(float(x)-float(y)) for x,y in zip(a,b,strict=True))


def matrix_error(matrix,rows):
    return max(distance(matrix[i][:3],rows[i]) for i in range(4))


def read(stage,pose,t):
    """Inspect composed values at real time codes, without Mote's stage translator."""
    camera = UsdGeom.Camera.Get(stage,"/Mote/Camera")
    transform = camera.GetLocalTransformation(t)
    eye = pose["camera"]
    error = distance(transform[3][:3],eye["eye"])
    error = max(error,distance(transform[2][:3],[-v for v in eye["forward"]]))
    for row,gate in enumerate([camera.GetHorizontalApertureAttr(),camera.GetVerticalApertureAttr()]):
        error = max(error,distance([gate.Get(t)*v for v in transform[row][:3]],eye[("right","up")[row]]))
    if "focus" in eye:
        error = max(error,abs(camera.GetFocusDistanceAttr().Get(t)-eye["focus"]))
    light = stage.GetPrimAtPath("/Mote/Light_0")
    source = pose.get("light") or pose["lights"][0]
    error = max(error,distance(UsdGeom.Xformable(light).GetLocalTransformation(t)[3][:3],source["center"]),
                distance(light.GetAttribute("inputs:color").Get(t),source["emission"]))
    for i,instance in enumerate(pose["instances"]):
        prim = stage.GetPrimAtPath(f"/Mote/Object_{i:06}")
        obj = UsdGeom.Mesh(prim)
        if "transform" in instance:
            # Rotation and signed scale are doubles, independent of float points.
            diff = matrix_error(obj.GetLocalTransformation(t),instance["transform"])
            if obj.GetTimeSamples():
                assert diff<1e-12, (t,diff)
            error = max(error,diff)
        mesh = pose["meshes"][instance["mesh"]]
        if "vertices" in mesh:
            vertices = obj.GetPointsAttr().Get(t)
            error = max(error,max(distance(a,b) for a,b in zip(vertices,mesh["vertices"],strict=True)))
        if "normals" in mesh:
            normals = prim.GetAttribute("primvars:normals").Get(t)
            error = max(error,max(distance(a.GetNormalized(),b) for a,b in
                                  zip(normals,mesh["normals"]["values"],strict=True)))
        idx = instance["material"]
        shader = stage.GetPrimAtPath(f"/Mote/Material_{idx}/Surface")
        error = max(error,distance(shader.GetAttribute("inputs:diffuseColor").Get(t),pose["materials"][idx]["color"]))
    return error


def freeze(stage,t,path):
    # Author stronger defaults only in a disposable session layer. Flatten the
    # composed pose so the shipping single-frame importer can read it unchanged.
    stage.GetSessionLayer().Clear()
    values = [(a,a.Get(t)) for prim in stage.Traverse() for a in prim.GetAttributes() if a.GetNumTimeSamples()]
    assert values
    with Usd.EditContext(stage,stage.GetSessionLayer()):
        for a,v in values:
            assert a.Set(v)
    assert stage.Flatten().Export(str(path))


def compare(a,b):
    lhs,rhs = array("f",a[0]),array("f",b[0])
    assert len(lhs)==len(rhs) and lhs[3::4]==rhs[3::4]
    denom = sum(v*v for i,v in enumerate(lhs) if i%4!=3)
    err = math.sqrt(sum((x-y)**2 for x,y in zip(lhs,rhs))/denom)
    assert len(a[1])==len(b[1])==2*len(a[0])
    changed = 0
    for i in range(0,len(a[1]),32):
        # Equal-depth shared edges can change the triangle without changing
        # coverage. Always require object, material and light IDs to match.
        assert a[1][i+16:i+24]==b[1][i+16:i+24] and a[1][i+28:i+32]==b[1][i+28:i+32]
        changed += a[1][i+24:i+28]!=b[1][i+24:i+28]
    return err,changed


def check(tmp,reader,source,times,kind,refs):
    clip = json.loads(source.read_bytes())["animation"]
    name = source.stem+"-"+kind
    dest = tmp/name
    start = time.perf_counter()
    plan = invoke("export-scene",source,"--animated","--format",kind,"--output",dest,program=reader)
    elapsed = (time.perf_counter()-start)*1000
    path = dest/plan["files"][0]
    stage = Usd.Stage.Open(str(path))
    assert (stage.GetStartTimeCode(),stage.GetEndTimeCode())==(clip["start"],clip["end"])
    n,d = clip.get("fps",[24,1])
    assert math.isclose(stage.GetTimeCodesPerSecond(),n/d,rel_tol=1e-14)
    assert stage.GetFramesPerSecond()==stage.GetTimeCodesPerSecond()
    if source.stem in ("mirror","motion"):
        obj = UsdGeom.Mesh.Get(stage,"/Mote/Object_000001")
        assert obj.GetTimeSamples()==[1,25,49]
        assert [str(op.GetOpName()) for op in obj.GetOrderedXformOps()]==[
            "xformOp:translate","xformOp:orient","xformOp:scale"]
    if source.stem=="mirror":
        assert UsdGeom.Camera.Get(stage,"/Mote/Camera").GetTimeSamples()==[-2,37.125]
    meta = stage.GetRootLayer().customLayerData
    assert (meta["moteRateNumerator"],meta["moteRateDenominator"],meta["moteStep"])==(n,d,clip.get("step",1))
    if "shutter" in clip:
        cam = UsdGeom.Camera.Get(stage,"/Mote/Camera")
        assert cam.GetShutterOpenAttr().Get()==clip["shutter"]["open"]
        assert cam.GetShutterCloseAttr().Get()==clip["shutter"]["close"]
    worst = [0,0,0]
    for i,t in enumerate(times):
        stage.GetSessionLayer().Clear()
        pose,original = refs[i]
        e = read(stage,pose,t)
        frame = tmp/(name+str(i)+".usdc")
        freeze(stage,t,frame)
        shot = tmp/(name+str(i)+".mote")
        shot.write_text(json.dumps(invoke("snapshot",frame,program=reader)))
        result = film(tmp,name+"-copy-"+str(i),shot)
        err,ids = compare(original,result)
        print(" ",t,f"attributes {e:.3g} linear RGB {err:.5g} primitive changes {ids}")
        assert e<1e-6 and err<1e-6
        assert ids==0 or source==PENNANT
        worst = list(map(max,worst,(e,err,ids)))
    print(name,f"{elapsed:.2f} ms",path.stat().st_size,"bytes",len(times),"poses, worst",worst)
    return worst


def limit_case(tmp,reader):
    # Exactly 65,536 placement keys. Only two meshes are stored in the layer.
    doc = json.loads(MOTION.read_bytes())
    doc["animation"] = dict(start=1,end=256,tracks=[])
    spire = doc["instances"].pop()
    for i in range(256):
        name = f"turn{i}"
        doc["instances"].append(dict(spire,id=name))
        keys = []
        for t in range(1,257):
            a = math.tau*(t-1+i)/255
            x,z = math.cos(a),math.sin(a)
            keys.append(dict(time=t,value=[[x,0,-z],[0,1.2,0],[.8*z,0,.8*x],
                                          [3*(i%16)-22.5,.01,3*(i//16)-22.5]]))
        doc["animation"]["tracks"].append(dict(path=f"/instances/@{name}/transform",keys=keys))
    source = tmp/"limit.mote"
    source.write_text(json.dumps(doc,separators=(",",":")))
    del doc
    times = (1,50.125,128.5,255.75,256)
    refs = [invoke("evaluate",source,"--time",str(t),program=CLI) for t in times]
    for kind in ("usda","usdc","usdz"):
        dest = tmp/("limit-"+kind)
        started = time.perf_counter()
        report = invoke("export-scene",source,"--animated","--format",kind,"--output",dest,program=reader)
        duration = time.perf_counter()-started
        assert report["animation"]["keys"]==65536 and report["meshes"]==2 and report["instances"]==257
        path = dest/report["files"][0]
        stage = Usd.Stage.Open(str(path))
        errors = []
        for i in range(1,257):
            obj = UsdGeom.Mesh.Get(stage,f"/Mote/Object_{i:06}")
            assert obj.GetTimeSamples()==list(range(1,257))
            for t,pose in zip(times,refs,strict=True):
                errors.append(matrix_error(obj.GetLocalTransformation(t),pose["instances"][i]["transform"]))
        print("limit",kind,f"{duration:.3f} s",path.stat().st_size,"bytes, worst matrix error",max(errors))
        assert max(errors)<1e-12


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--reader",type=Path,default=USD)
    parser.add_argument("--silk",type=Path)
    parser.add_argument("--limit",action="store_true",help="Exercise the full key budget only")
    args = parser.parse_args()
    print("OpenUSD",Usd.GetVersion())
    # Do not inject the viewer libraries into standalone reader subprocesses.
    for key in ("PYTHONPATH","DYLD_LIBRARY_PATH","PXR_PLUGINPATH_NAME"):
        os.environ.pop(key,None)
    with tempfile.TemporaryDirectory(dir=ROOT/"build") as folder:
        tmp = Path(folder)
        if args.limit:
            limit_case(tmp,args.reader)
            sys.exit(0)
        mirror = tmp/"mirror.mote"
        mirror.write_text(json.dumps(variant()))
        eye = tmp/"track.mote"
        base = json.loads(MOTION.read_bytes())
        base["animation"]["tracks"] = [dict(path="/camera/eye",keys=[
            dict(time=-3,value=[-1,1.4,5]),dict(time=53,value=[1,1.4,5])])]
        eye.write_text(json.dumps(base))
        cases = [(eye,[1,13.5,49]),(MOTION,[1,6.25,13,25,37,48.5,49]),(PENNANT,[1,1.5,2,2.75,3]),
                 (mirror,[-2,12.5,25,37.125,50])]
        if args.silk:
            cases.append((args.silk,[16,17,17.5,18]))
        for source,times in cases:
            refs = []
            for i,t in enumerate(times):
                pose = invoke("evaluate",source,"--time",str(t),program=CLI)
                snap = tmp/"reference.mote"
                snap.write_text(json.dumps(pose))
                refs.append((pose,film(tmp,source.stem+"-ref-"+str(i),snap)))
            results = [check(tmp,args.reader,source,times,kind,refs) for kind in ("usda","usdc","usdz")]
            assert results[0]==results[1]==results[2]
