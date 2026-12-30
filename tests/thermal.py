"""Ordered Beer/source integrals and moving temperature through both renderers."""
from array import array
import json
import math
from pathlib import Path
import subprocess
import sys

from mcp_client import Client

ROOT = Path(__file__).resolve().parents[1]
# Regression anchors from the analytic observer. bench/thermal.py independently
# integrates a published 1 nm observer when supplied with the reference file.
RGB = {0:[0,0,0],1200:[1.825832624e-5,1.048776539e-6,0],
       1800:[.0107784085,.002239764202,0],2200:[.1100335419,.03348546475,.003070959821],
       3000:[1.769931078,.8447036743,.2706384659],4000:[11.829772,7.724354267,4.467036247]}
SKY = [.11,.16,.31]
ABSORB = [0,.4,1.2]
SOURCE = [.02,.04,.08]


def slab(layers,strength,colours=RGB):
    # Compose far to near, independent of the forward sum in the kernels.
    out = SKY.copy()
    for column,k in layers:
        for c,mu in enumerate(ABSORB):
            integral = -math.expm1(-mu*column)/mu if mu else column
            out[c] = out[c]*math.exp(-mu*column)+(SOURCE[c]+strength*colours[k][c])*integral
    return out


def test(work,command):
    path = work/"thermal.mote"
    doc = json.loads((ROOT/"fixtures/studio.mote").read_bytes())
    doc.pop("light")
    eye = [0,0,2]
    doc["camera"].update(eye=eye,right=[.0001,0,0],up=[0,.0001,0])
    medium = dict(center=[0,0,0],size=[2,2,1],extinction=0,albedo=0,g=0,emission=SOURCE,absorption=ABSORB)
    doc.update(width=16,height=16,instances=[dict(mesh=0,material=0,mask=0)],medium=medium,
               environment=dict(width=1,height=1,pixels=[SKY]))
    def save():
        path.write_text(json.dumps(doc))
        return path
    def film(backend,label,source=None,t=None,passes="none"):
        out = work/f"heat-{backend}-{label}"
        args = [] if t is None else ["--time",str(t)]
        log = command("render",source or save(),"--backend",backend,"--output",out,"--format","raw",
                      "--spp","8","--seed","42","--aovs",passes,*args)
        data = (out/"frame.rgba").read_bytes()
        stats = json.loads((out/"result.json").read_bytes())["medium_stats"]
        if source is not None:
            return data
        if backend=="metal" and stats.get("temperature",{}).get("extra_bytes",0):
            assert "Mote Metal temperature grid" in log
        return data,stats
    def compare(data,ref):
        error = max(abs(v-ref[i%4]) for i,v in enumerate(array("f",data)) if i%4!=3)
        assert error<3e-6,(error,ref,list(array("f",data)[:3]))
        return error

    grid = dict(profile="custom",resolution=[1,1,8],values=[1]*8)
    medium["density"]=grid
    for bad in [1,None,dict(kelvin=True),dict(kelvin=999),dict(kelvin=12001),dict(strength=-1),
                dict(strength=257),dict(base_kelvin=999),dict(base_kelvin=1200,density_range=[1,1]),
                dict(base_kelvin=1300,density_range=[2,1]),dict(density_range=[0,1]),
                dict(values=[1500]*7),dict(values=[1200]*7+[10],strength=0),dict(values=[False]*8),
                dict(values=[1500]*8,kelvin=2100),dict(values=[0]*8,base_kelvin=2000)]:
        medium["temperature"]=bad
        command("validate",save(),fail=True)
    del medium["density"]
    for bad in (dict(values=[1800]),dict(base_kelvin=1200)):
        medium["temperature"]=bad
        command("validate",save(),fail=True)
    doc["medium"]=dict(extinction=.02,albedo=.5,g=0,temperature={})
    command("validate",save(),fail=True)
    doc["medium"]=medium
    for backend in ("cpu","metal"):
        medium.clear()
        medium.update(center=[0,0,0],size=[2,2,1],extinction=0,albedo=0,g=0,emission=SOURCE,absorption=ABSORB)
        eye[1]=0
        doc.pop("animation",None)
        original,_=film(backend,"original")
        medium["temperature"]=dict(strength=0)
        assert original==film(backend,"off")[0]
        medium["temperature"]=dict(kelvin=3000,strength=1)
        bright,stats=film(backend,"uniform")
        errors=[compare(bright,slab([(1,3000)],1))]
        assert stats["temperature"]["extra_bytes"]==0 and stats["temperature"]["mode"]=="uniform"
        y=sum(w*v for w,v in zip([.21263901,.71516868,.07219232],stats["temperature"]["source_rgb"]))
        assert abs(y-1)<2e-7
        grid.update(resolution=[1,1,8],values=[1]*8,storage="dense")
        medium["density"]=grid
        k=[4000,2200,1800,0,1200,0,1800,3000]
        for n in range(2):
            medium["temperature"]=dict(values=k,strength=.25)
            grid["storage"]="dense"
            a,stats=film(backend,"order"+str(n),passes="all")
            assert stats["temperature"]["extra_bytes"]==96 and stats["density"]["render_bytes"]==128
            errors.append(compare(a,slab([(1/8,v) for v in k],.25)))
            grid["storage"]="sparse"
            assert a==film(backend,"packed"+str(n))[0]
            if n:
                assert a!=other
            other=a
            k.reverse()
        grid["values"]=[0]*8
        empty,stats=film(backend,"empty")
        errors.append(compare(empty,SKY))
        assert stats["temperature"]["max_kelvin"]==stats["temperature"]["extra_bytes"]==0
        # A 90 degree turn moves local X along world Y. At frame 2 the
        # camera sees no heat, but the two earlier shutter poses do.
        eye[1]=-.5
        grid.update(resolution=[4,1,1],values=[0,2,0,0])
        medium.update(size=[4,2,1],rotation=[0,0,90],temperature=dict(kelvin=3600,base_kelvin=1200,strength=1))
        clip=dict(start=0,end=4,tracks=[],fps=[2,1],density=dict(keys=[dict(time=0)],velocity=dict(vector=[1,0,0])))
        doc["animation"]=clip
        errors.append(compare(film(backend,"centre",t=2)[0],SKY))
        at,stats=film(backend,"fraction",t=1.25)
        errors.append(compare(at,slab([(.75,3000)],1)))
        baked=work/"thermal-bake.mote"
        baked.write_text(command("evaluate",save(),"--time","1.25"))
        assert at==film(backend,"bake",source=baked)
        samples=[slab([(rho,k)],1) for rho,k in [(.75,3000),(.25,1800),(0,0),(0,0)]]
        expected=[sum(channel)/4 for channel in zip(*samples)]
        clip["shutter"]=dict(open=-1,close=1,slices=4,pattern="midpoint")
        moving,_=film(backend,"shutter",t=2)
        errors.append(compare(moving,expected))
        clip["tracks"]=[dict(path="/camera/eye",keys=[dict(time=0,value=eye)])]
        assert moving==film(backend,"camera",t=2)[0]
        # Unlike the ramp, a fixed map stays at local cell 1 as the key travels.
        medium["temperature"]=dict(values=[0,2200,4000,0],strength=1)
        moving,stats=film(backend,"fixed-map",t=2)
        expected=[slab([(rho,2200)],1) for rho in (.75,.25,0,0)]
        errors.append(compare(moving,[sum(channel)/4 for channel in zip(*expected)]))
        assert stats["temperature"]["min_kelvin"]==stats["temperature"]["max_kelvin"]==4000
        # Two coloured samples meet in cell 1 at the midpoint. Half a second
        # at 2 m/s advances the first one cell and rewinds the second one.
        # The mass ratio is 1:3. Applying a colour lookup to the mean 3000 K
        # would lose the two distinct sources, even with a correct density.
        cold=[0,0,0]
        medium["density"]=dict(grid,values=[1,0,0,0],storage="dense")
        medium["temperature"]=dict(values=[1200,0,0,0],strength=.5,
                                   radiance=[[1,.25,0],cold,cold,cold])
        hot=dict(time=2,values=[0,0,3,0],temperatures=[0,0,3600,0],
                 radiance=[cold,cold,[0,.125,2],cold])
        doc["animation"]=dict(start=0,end=2,tracks=[],fps=[2,1],
                              density=dict(temperature_transport="follow",keys=[dict(time=0),hot],
                                           velocity=dict(vector=[2,0,0])))
        mixed=[.25,.15625,1.5]
        data,_=film(backend,"two-colours",t=1)
        error=compare(data,slab([(2,3000)],.5,{3000:mixed}))
        errors.append(error)
        baked.write_text(command("evaluate",save(),"--time","1"))
        field=json.loads(baked.read_bytes())["medium"]
        assert field["density"]["values"]==[0,2,0,0]
        assert field["temperature"]["values"]==[0,3000,0,0]
        assert field["temperature"]["radiance"]==[cold,mixed,cold,cold]
        assert data==film(backend,"two-colours-baked",source=baked)
        medium["density"]["storage"]="sparse"
        assert data==film(backend,"two-colours-packed",t=1)[0]
        medium["density"]=grid
        print("Two-source thermal mix",backend,"maximum absolute error",error)
        print("Thermal slab",backend,"maximum absolute error",max(errors))
    doc.pop("animation")
    medium["temperature"]={}
    del medium["absorption"],medium["emission"]
    agent(work,save(),command,film)
    print("Thermal temperature modes, ordered layers, rotation, shutter, bake, MCP and zero replay PASS")


def agent(work,path,command,film):
    with subprocess.Popen([sys.executable,ROOT/"tools/mote_mcp.py","--scene",path],cwd=work,
                          text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        try:
            c=Client(proc)
            c.send("initialize",dict(protocolVersion="2025-11-25",capabilities={},
                                     clientInfo=dict(name="heat",version="1")))
            c.send("notifications/initialized",notify=True)
            def call(tool,**args):
                return c.call(tool,scene="thermal",**args)
            key="/medium/temperature"
            schema=c.call("describe",section="snapshot")["snapshot"]
            assert schema==json.loads(command("schema"))["snapshot"]
            fields=schema["properties"]["medium"]["properties"]["temperature"]["properties"]
            assert set(fields)=={"strength","kelvin","base_kelvin","density_range","values","radiance"}
            def inspect(r):
                return call("inspect",revision=r,path=key,view="resolved")["value"]
            assert inspect(0)==dict(kelvin=2200,strength=.25)
            def change(value):
                return [dict(op="replace",path=key,value=value)]
            for invalid in (dict(kelvin=900),dict(strength=True),dict(values=[0]),
                            dict(radiance=[[0,0,0]]*4),dict(values=[2000]*4,radiance=[[0,-1,0]]*4)):
                call("edit",changes=change(invalid),error=True)
            edits=[dict(kelvin=3000,strength=.5,base_kelvin=1200),
                   dict(kelvin=3000,strength=.5,base_kelvin=1200,density_range=[0,3]),
                   dict(values=[0,1800,0,0],strength=1)]
            for i,edit in enumerate(edits,1):
                assert call("edit",revision=i-1,changes=change(edit))["revision"]==i
                assert inspect(i)==(dict(edit,density_range=[0,1]) if i==1 else edit)
            assert call("edit",revision=3,changes=[dict(op="replace",path=key+"/values/1",value=4000)])["revision"]==4
            assert inspect(4)["values"][1]==4000
            assert "/medium" not in call("validate",revision=0)["inactive"]
            for heat in (dict(strength=0),dict(values=[0]*4)):
                muted=call("edit",revision=4,changes=change(heat))["revision"]
                notes=call("validate",revision=muted)["inactive"]
                assert key in notes and "/medium" in notes
            for backend in ("cpu","metal"):
                films=set()
                for revision in range(5):
                    opts=dict(revision=revision,backend=backend,spp=8,seed=42,format="raw",aovs="none")
                    report=call("validate",**opts)["medium_stats"]
                    assert report["temperature"]["mode"]==["uniform","density","density","grid","grid"][revision]
                    job=call("render",**opts)["job"]
                    assert c.wait(job)["medium_stats"]==report
                    snapshot=work/"heat-frozen.mote"
                    snapshot.write_bytes(c.snapshot("thermal",revision))
                    data=c.read(job,"rgba")
                    assert data==film(backend,f"agent-{revision}",source=snapshot)
                    films.add(data)
                assert len(films)==5
        finally:
            proc.stdin.close()
            assert proc.wait(timeout=10)==0
