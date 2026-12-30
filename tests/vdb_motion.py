"""Known co-moving source terms, frame alignment and agent replay for OpenVDB."""
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys

from mcp_client import Client

ROOT = Path(__file__).resolve().parents[1]


def transfer(work,read):
    """Compare the private sparse response against an independent dense decode."""
    reader=ROOT/"build/mote-vdb"
    flags=("--temperature-grid","temperature","--velocity-grid","vel")
    inputs=[work/"Cold.vdb",work/"Ember.vdb",work/"Cold.vdb"]
    result=read("Cold",*flags,"--next",inputs[1],"--next",inputs[2])
    doc=result["snapshot"]
    opts=result["report"]["settings"]
    assert "sparse_transfer" not in opts and "occupied" not in result["report"]
    def invoke(settings):
        return json.loads(subprocess.check_output([reader,inputs[0],"density","1","y","fit",
                                                   json.dumps(settings),*inputs[1:]]))
    dense=invoke(opts)
    compact=invoke(dict(opts,sparse_transfer=True))
    assert compact["occupied"]==[] and compact["additional"][1]["occupied"]==[]
    assert compact["additional"][0]["occupied"]==[i for i,d in enumerate(dense["additional"][0]["values"]) if d]
    assert "occupied" not in dense
    keys=doc["animation"]["density"]["keys"]
    medium=doc["medium"]
    fields=dict(values=medium["density"]["values"],temperatures=medium["temperature"]["values"],
                radiance=medium["temperature"]["radiance"],vectors=doc["animation"]["density"]["velocity"]["vectors"])
    for expected,actual in zip([dense,*dense["additional"]],[fields,*keys[1:]],strict=True):
        assert all(expected[k]==actual[k] for k in fields)

    # Substitute an isolated sibling reader to test the boundary before allocation.
    folder=work/"bad-transfer"
    folder.mkdir()
    cli=folder/"mote-render"
    shutil.copy2(ROOT/"build/mote-render",cli)
    stub=folder/"mote-vdb"
    stub.write_text('#!/bin/sh\nexec /bin/cat "${0%/*}/reply.json"\n')
    stub.chmod(0o755)
    base=dict(resolution=[8,1,1],occupied=[1,4],values=[.5,1])
    for override,msg in [({"occupied":idx},"cell index") for idx in
                         ([1,1],[4,1],[-1,4],[1,8],[True,4],[1.5,4],["1",4])]+[
            (dict(values=[1]),"packed"),(dict(resolution=[64,1,65]),"resolution"),
            (dict(occupied=[0,1,2,3]),"occupancy")]:
        (folder/"reply.json").write_text(json.dumps(dict(base,**override)))
        p=subprocess.run([cli,"import-vdb",inputs[1]],capture_output=True,timeout=20)
        assert p.returncode==1 and not p.stdout and msg.encode() in p.stderr,p.stderr
    print("Sparse OpenVDB transfer, empty reduced keys, dense identity and invalid offsets PASS")


def test(work, command):
    def volume(name):
        return work/(name+".vdb")

    def read(name,*args):
        return json.loads(command("import-vdb",volume(name),"--report",*args))

    transfer(work,read)

    heat=("--temperature-grid","temperature")
    vel=("--velocity-grid","vel")
    flags=(*heat,*vel,"--next",volume("Wake"),"--frame-step","48","--strength","2")
    a=read("Ash",*heat)["snapshot"]
    assert a["medium"]["temperature"]==dict(values=[0,3000],strength=.25) and "animation" not in a
    flow=read("Ash",*vel,"--velocity-units","index","--units","cm","--up-axis","z",
              "--velocity-scale","-1","--start-frame","-10","--fps","24000/1001","--duration","11")
    clip=flow["snapshot"]["animation"]
    assert (clip["start"],clip["end"],clip["fps"])==(-10,0,[24000,1001])
    assert clip["density"]["velocity"]==dict(scale=-1,vectors=[[0,0,0],[.04,0,0]])
    data=read("Ash",*flags)
    doc=data["snapshot"]
    assert "path" not in str(data) and str(work) not in str(data)
    assert [f["time"] for f in data["report"]["frames"]]==[1,49]
    assert doc["medium"]["density"]["values"]==[0,.5,1]
    assert doc["medium"]["temperature"]==dict(values=[0,0,3000],strength=2)
    assert doc["animation"]["density"]["keys"][1]==dict(time=49,values=[1,0,0],temperatures=[2000,0,0],
                                                        vectors=[[-2,0,0],[0,0,0],[0,0,0]])
    source=work/"mixed.mote"

    def bake(snapshot,time):
        source.write_text(json.dumps(snapshot))
        return json.loads(command("evaluate",source,"--time",str(time)))

    start,middle,end=(bake(doc,t) for t in [1,25,49])
    assert "animation" not in middle
    field=middle["medium"]
    assert field["density"]["values"]==[0,1.25,0]
    assert field["temperature"]["values"]==[0,2500,0]
    # 0.5 of each hot cell plus 0.25 cold smoke. Do not convert the mean K to light.
    lo,hi=[f["medium"]["temperature"]["radiance"][i] for f,i in [(start,2),(end,0)]]
    for value,x,y in zip(field["temperature"]["radiance"][1],lo,hi):
        assert math.isclose(value,(.5*x+.5*y)/1.25,rel_tol=1e-6)
    assert bake(doc,13)["medium"]["density"]["values"]==[0,.875,.5]
    offset=json.loads(json.dumps(doc))
    offset["animation"]["density"]["keys"][0]["offset"]=[-1,0,0]
    shifted=bake(offset,25)["medium"]
    # The offset puts the hot source at the stationary centre of the base field.
    assert shifted["density"]["values"]==[.25,1,0]
    assert shifted["temperature"]["values"]==[0,2500,0]
    pause=read("Ash",*heat,"--next",volume("Pause"),"--next",volume("Wake"),
               "--frame-step","4","--interpolation","hold")["snapshot"]
    assert bake(pause,4.9)["medium"]["density"]["values"]==[0,.5,1]
    assert bake(pause,5)["medium"]["density"]["values"]==[0,0,0]
    assert bake(pause,9)["medium"]["temperature"]["values"]==[2000,0,0]
    extra=[part for i in range(15) for part in ("--next",volume("Wake" if i%2==0 else "Ash"))]
    full=read("Ash",*heat,*vel,"--fps","30000/1001","--start-frame","-64","--frame-step","8",*extra)
    assert [f["time"] for f in full["report"]["frames"]]==list(range(-64,57,8))
    assert full["snapshot"]["animation"]["end"]==56 and full["snapshot"]["animation"]["fps"]==[30000,1001]
    ember=read("Ember",*heat,*vel)["snapshot"]
    assert ember["medium"]["temperature"]["values"][0]==3000
    assert ember["animation"]["density"]["velocity"]["vectors"][0]==[1,0,0]
    assert ember["medium"]["temperature"]["radiance"][0]==[x/2 for x in lo]
    cinder=read("Cinder-01",*heat,"--temperature-mode","normalized","--kelvin-min","1800","--kelvin-max","3400")
    temps=cinder["snapshot"]["medium"]["temperature"]["values"]
    assert min(temps)==0 and max(temps)==3400 and min(v for v in temps if v)>=1800
    # A bad auxiliary tree can follow a good converted sample. Abort
    # without leaking a partial snapshot. Ignore unselected payloads.
    for name,opts in (("BadHeat",heat),("BadFlow",vel)):
        later=("--next",volume("Wake"),"--next",volume(name))
        assert not command("import-vdb",volume("Ash"),*opts,*later,fail=True)
        assert len(read("Ash",*later)["report"]["frames"])==3
    for name,opts in [("Ash",["--temperature-mode","normalized"]),("Ash",["--strength","1"]),
                      ("Ash",["--velocity-scale","2"]),("Cinder-01",heat),("BadHeat",heat),("BadFlow",vel),
                      ("Mixed",vel),("Ash",["--duration","1"]),("Ash",["--velocity-grid","temperature"]),
                      ("Ash",["--next",volume("Plume")]),("Ash",["--next",volume("Wake"),"--start-frame","1000000"]),
                      ("Ash",[*heat,"--temperature-mode","normalized","--kelvin-min","5000"]),
                      ("Ash",["--next",source]),("Ash",["--next",volume("Wake")]*16)]:
        command("import-vdb",volume(name),*opts,fail=True)
    for key,val in (("vectors",[[1,0,0]]),("temperatures",[2000,400,2000]),("radiance",[[1,-1,0]]*3)):
        broken=json.loads(json.dumps(doc))
        broken["animation"]["density"]["keys"][1][key]=val
        source.write_text(json.dumps(broken))
        command("validate",source,fail=True)
    wire=command("import-vdb",volume("Ash"),*flags).encode()
    source.write_bytes(wire)
    baked=work/"mid.mote"
    baked.write_text(json.dumps(middle))
    def render(path,tag,backend="metal",time="25"):
        target=work/("fields-"+tag)
        command("render",path,"--width","80","--height","48","--spp","64","--seed","42",
                "--format","raw","--backend",backend,"--output",target,*(["--time",time] if time else []))
        return (target/"frame.rgba").read_bytes()

    for backend in ["cpu","metal"]:
        film=render(source,backend,backend)
        assert film==render(baked,backend+"-bake",backend,None)
        assert film!=render(source,backend+"-start",backend,"1")
    blurred=work/"blurred.mote"
    doc["animation"]["shutter"]=dict(open=-.5,close=.5,slices=4,pattern="midpoint")
    blurred.write_text(json.dumps(doc))
    assert film!=render(blurred,"shutter")==render(blurred,"repeat")
    with subprocess.Popen([sys.executable,ROOT/"tools/mote_mcp.py","--scene",volume("Ash"),"--vdb-next",volume("Wake")],
                          cwd=work,text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        try:
            c=Client(proc)
            c.send("initialize",dict(protocolVersion="2025-11-25",capabilities={},clientInfo=dict(name="vdb-motion",version="1")))
            c.send("notifications/initialized",notify=True)
            c.call("info")
            volume("Ash").unlink()
            volume("Wake").unlink()
            opt=dict(scene="Ash",frame_step=48,temperature_grid="temperature",velocity_grid="vel",strength=2)
            for bad in (dict(next="path"),dict(velocity_units="object"),dict(temperature_mode="normalized"),
                        dict(velocity_grid="temperature"),dict(start_frame=1.5),dict(duration=12)):
                c.call("import_vdb",error=True,**dict(opt,**bad))
            assert c.call("import_vdb",dry_run=True,**opt)["report"]==data["report"]
            rev=c.call("import_vdb",**opt)["revision"]
            assert rev==1 and c.snapshot("Ash",rev)==wire
            def setting(path):
                return c.call("inspect",scene="Ash",revision=rev,path=path,view="resolved")["value"]
            assert setting("/animation/density/temperature_transport")=="follow"
            assert setting("/animation/density/keys/1/temperatures")==[2000,0,0]
            assert setting("/animation/density/keys/1/vectors/0")==[-2,0,0]
            c.call("edit",scene="Ash",revision=rev,error=True,
                   changes=[dict(op="replace",path="/animation/density/temperature_transport",value="fixed")])
            job=c.call("render",scene="Ash",revision=rev,time=25,width=80,height=48,spp=64,seed=42,
                       backend="metal",format="raw")["job"]
            assert c.wait(job)["state"]=="complete" and c.read(job,"rgba")==film
            # Each hot source contributes 0.5 units of mass to 1.25 in all.
            # Sample the ramp before mixing in the cold smoke.
            stops=[dict(kelvin=2000,rgb=[1,0,0]),dict(kelvin=2500,rgb=[0,4,0]),
                   dict(kelvin=3000,rgb=[0,0,2])]
            edits=[dict(op="add",path="/medium/temperature/colour_ramp",value=stops)]
            new=c.call("edit",scene="Ash",revision=rev,changes=edits)["revision"]
            coloured=json.loads(c.snapshot("Ash",new))
            result=bake(coloured,25)["medium"]["temperature"]
            assert result["values"]==[0,2500,0]
            assert all(math.isclose(v,w,abs_tol=1e-6) for v,w in zip(result["radiance"][1],[.4,0,.8]))
            for backend in ("cpu","metal"):
                expected=render(source,backend+"-colour",backend)
                job=c.call("render",scene="Ash",revision=new,time=25,width=80,height=48,spp=64,
                           seed=42,backend=backend,format="raw")["job"]
                assert c.wait(job)["state"]=="complete" and c.read(job,"rgba")==expected
                if backend=="metal":
                    assert expected!=film
            assert c.snapshot("Ash",rev)==wire
        finally:
            proc.stdin.close()
            proc.wait(timeout=10)
    print("OpenVDB channel units, tiles, linear light, variable support, shutter and frozen MCP sequence PASS")
