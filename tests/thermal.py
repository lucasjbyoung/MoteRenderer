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
# Intentionally non-Planckian. Exact knots, interpolation, clamped
# endpoints and the unlit zero sentinel are tested independently.
RAMP = [dict(kelvin=1200,rgb=[1,.25,0]),dict(kelvin=2400,rgb=[0,1,0]),
        dict(kelvin=3600,rgb=[0,.125,2])]
COLOURS = {0:[0,0,0],1000:[1,.25,0],1200:[1,.25,0],1800:[.5,.625,0],
           2400:[0,1,0],3000:[0,.5625,1],3600:[0,.125,2],12000:[0,.125,2]}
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


def thin_source(backend,doc,film,compare):
    # Keep the light emitted per metre constant while the hot layer thins.
    # This gives a reference for an independent source in front of or behind
    # absorbing smoke. Exercise both the legacy limit and the actual independent source.
    power=[.5,1,.25]
    def reference(rho,front,lit=True):
        result=[]
        for sky,mu,j in zip(SKY,ABSORB,power):
            tau=mu*rho*.5
            through=math.exp(-.5*mu)
            source=j*.5*(-math.expm1(-tau)/tau if tau else 1) if lit else 0
            result.append(sky*through*math.exp(-tau)+source*(1 if front else through))
        return result

    original=doc["medium"]
    errors=[]
    for front in (False,True):
        vacuum=reference(0,front)
        offsets=[]
        for exponent in (0,8,16,None):
            gain=2**(16 if exponent is None else exponent)
            rho=0 if exponent is None else 1/gain
            def cells(hot,cold):
                return ([cold]*4+[hot]*4) if front else ([hot]*4+[cold]*4)
            ramp=[dict(kelvin=1200,rgb=[0]*3),dict(kelvin=3000,rgb=[gain*j for j in power])]
            grid=dict(profile="custom",resolution=[1,1,8],values=cells(rho,1),storage="dense")
            doc["medium"]=dict(original,density=grid,emission=[0]*3,
                               temperature=dict(values=cells(3000,0),colour_ramp=ramp,strength=1))
            name=f"thin-{front}-{exponent}"
            data,_=film(backend,name)
            errors.append(compare(data,reference(rho,front,lit=rho>0)))
            grid["storage"]="sparse"
            assert data==film(backend,name+"-packed")[0]
            if rho:
                offsets.append(max(abs(x-y) for x,y in zip(array("f",data)[:3],vacuum)))
            else:
                # A finite ramp cannot generate light in an empty tile.
                assert vacuum[0]-array("f",data)[0]>.24
            # Repeat with fixed power at every density, including exactly
            # zero. Both tiles must survive even when one only emits.
            ramp[-1]["rgb"]=power
            doc["medium"]["temperature"]["weighting"]="independent"
            independent,stats=film(backend,name+"-independent")
            errors.append(compare(independent,reference(rho,front)))
            assert stats["density"]["active_tiles"]==2
            assert stats["density"]["directory_bytes"]==8
            assert stats["density"]["payload_bytes"]==2048
            assert stats["temperature"]["light_only_cells"]==(0 if rho else 4)
            grid["storage"]="dense"
            assert independent==film(backend,name+"-dense")[0]
        assert offsets[0]>offsets[1]>offsets[2] and offsets[2]<3e-6,offsets
        print("Thin hot layer",backend,"front" if front else "back","vacuum offsets",offsets)
    doc["medium"]=original
    print("Thin source",backend,"maximum absolute error",max(errors))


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
    for bad in [None,{},RAMP[:1],RAMP[::-1],RAMP+RAMP[-1:],
                [dict(kelvin=1200+i,rgb=[1]*3) for i in range(17)],
                [RAMP[0],dict(kelvin=1200.000001,rgb=[1]*3)],
                [RAMP[0],dict(kelvin=1300,rgb=[1,2,3],invalid=1)],
                [RAMP[0],dict(kelvin=1300)]]:
        medium["temperature"]=dict(colour_ramp=bad,strength=0)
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
        assert stats["temperature"]["response"]=="blackbody" and stats["temperature"]["stops"]==0
        medium["temperature"].update(colour_ramp=RAMP,strength=.5)
        custom,stats=film(backend,"ramp-uniform")
        errors.append(compare(custom,slab([(1,3000)],.5,COLOURS)))
        assert stats["temperature"]["source_rgb"]==[0,.28125,.5]
        assert stats["temperature"]["response"]=="ramp" and stats["temperature"]["stops"]==3
        medium["temperature"]["strength"]=0
        assert film(backend,"ramp-off")[0]==original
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
        medium["temperature"]=dict(values=list(COLOURS),strength=.5,colour_ramp=RAMP)
        tint,_=film(backend,"ramp-cells")
        errors.append(compare(tint,slab([(1/8,k) for k in COLOURS],.5,COLOURS)))
        grid["storage"]="dense"
        assert tint==film(backend,"ramp-dense")[0]
        grid["storage"]="sparse"
        grid["values"]=[0]*8
        empty,stats=film(backend,"empty")
        errors.append(compare(empty,SKY))
        assert stats["temperature"]["max_kelvin"]==stats["temperature"]["extra_bytes"]==0
        thin_source(backend,doc,film,compare)
        # Constant heat emits through a fully empty grid. Manual emission
        # and absorption must still vanish. Preserve a four-cell gap.
        medium["temperature"]=dict(kelvin=3000,strength=.5,weighting="independent")
        independent,stats=film(backend,"vacuum")
        errors.append(compare(independent,[a+.5*b for a,b in zip(SKY,RGB[3000])]))
        assert stats["temperature"]["light_only_cells"]==8
        assert stats["density"]["active_cells"]==0
        assert stats["temperature"]["weighting"]=="independent"
        grid.update(resolution=[1,1,16],values=[0]*16)
        medium["temperature"]=dict(values=[1200]+[0]*14+[3600],strength=1,
                                   colour_ramp=RAMP,weighting="independent")
        gap,stats=film(backend,"vacuum-gap")
        errors.append(compare(gap,[a+b/16 for a,b in zip(SKY,[1,.375,2])]))
        assert stats["density"]["active_tiles"]==2 and stats["temperature"]["light_only_cells"]==2
        assert stats["density"]["render_bytes"]==2064
        grid["storage"]="dense"
        assert film(backend,"vacuum-gap-dense")[0]==gap
        grid["storage"]="sparse"
        medium["temperature"]["strength"]=0
        assert film(backend,"vacuum-muted")[0]==empty
        # Density can select temperature without also scaling the light.
        # The front half has density 1/2 (green), the back is clear (red).
        medium["temperature"]=dict(base_kelvin=1200,kelvin=3600,colour_ramp=RAMP,
                                   strength=.25,weighting="independent")
        grid.update(values=[0]*8+[1]*8,scale=.5)
        expected=[]
        for c,mu in enumerate(ABSORB):
            back=SKY[c]+.125*COLOURS[1200][c]
            front=.5*SOURCE[c]+.25*COLOURS[2400][c]
            length=-math.expm1(-mu*.25)/(.5*mu) if mu else .5
            expected.append(back*math.exp(-mu*.25)+front*length)
        mapped,stats=film(backend,"independent-remap")
        errors.append(compare(mapped,expected))
        assert stats["temperature"]["light_only_cells"]==8
        assert stats["temperature"]["max_kelvin"]==2400
        del grid["scale"]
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
        medium["temperature"]["colour_ramp"]=RAMP
        painted,_=film(backend,"ramp-shutter",t=2)
        sources=[slab([(rho,k)],1,COLOURS) for rho,k in [(.75,3000),(.25,1800),(0,0),(0,0)]]
        errors.append(compare(painted,[sum(channel)/4 for channel in zip(*sources)]))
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
        data,baked_stats=film(backend,"two-colours",t=1)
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
        # The two stops reproduce the prior explicit per-key radiance.
        # Reconstructing from the transported 3000 K would give a different colour.
        heat=medium["temperature"]
        assert baked_stats["temperature"]["response"]=="baked"
        # The upper endpoint survives mass normalisation at a fractional
        # frame even if the double ratio is 1000000.0000000001.
        heat["radiance"][0][0]=1e6
        hot["values"][2]=0
        limit=json.loads(command("evaluate",save(),"--time","0.06"))
        assert limit["medium"]["temperature"]["radiance"][0][0]==1e6
        hot["values"][2]=3
        heat["radiance"][0][0]=1
        heat["colour_ramp"]=RAMP
        command("validate",save(),fail=True)
        del heat["radiance"]
        command("validate",save(),fail=True)
        del heat["colour_ramp"]
        _,partial=film(backend,"key-radiance",t=0)
        assert partial["temperature"]["response"]=="baked"
        heat["colour_ramp"]=RAMP
        del hot["radiance"]
        mapped,stats=film(backend,"mapped-follow",t=1)
        assert mapped==data and stats["temperature"]["response"]=="ramp"
        assert stats["temperature"]["source_rgb"]==[v*.5 for v in mixed]
        baked.write_text(command("evaluate",save(),"--time","1"))
        assert "colour_ramp" not in json.loads(baked.read_bytes())["medium"]["temperature"]
        assert mapped==film(backend,"mapped-follow-baked",source=baked)
        # Follow is volume weighted, independent of the original mass ratio,
        # profile scale and density-only key weight. Check an exact collision,
        # a quarter-frame overlap and the four ordered shutter poses.
        heat["weighting"]="independent"
        medium["density"]["scale"]=0
        clip=doc["animation"]
        clip["density"]["keys"][0]["weight"]=0
        hot["values"]=[0]*4
        expected=[a+.25*b for a,b in zip(SKY,[1,.375,2])]
        independent,report=film(backend,"vacuum-follow",t=1)
        errors.append(compare(independent,expected))
        assert report["temperature"]["light_only_cells"]==1
        assert report["density"]["active_cells"]==0
        baked.write_text(command("evaluate",save(),"--time","1"))
        field=json.loads(baked.read_bytes())["medium"]
        assert field["temperature"]["weighting"]=="independent"
        assert field["temperature"]["radiance"][1]==[.5,.1875,1]
        assert independent==film(backend,"vacuum-bake",source=baked)
        clip["shutter"]=dict(open=-.5,close=.5,slices=4,pattern="midpoint")
        moving,_=film(backend,"vacuum-shutter",t=1)
        # Overlap with the centre cell averages 3/4 at the four midpoints.
        errors.append(compare(moving,[a+.75*(b-a) for a,b in zip(SKY,expected)]))
        # A true over-limit collision cannot be saved as baked RGB.
        del clip["shutter"]
        heat.pop("colour_ramp")
        heat.update(values=[1200,0,1200,0],radiance=[[1e6,0,0],cold,[1e6,0,0],cold])
        clip["density"].update(keys=[dict(time=0)],velocity=dict(vectors=[[2,0,0],cold,[-2,0,0],cold]))
        command("evaluate",save(),"--time","0")
        command("evaluate",save(),"--time","1",fail=True)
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
            assert set(fields)=={"strength","kelvin","base_kelvin","density_range","values","radiance","colour_ramp","weighting"}
            assert fields["weighting"]["enum"]==["density","independent"]
            assert fields["weighting"]["default"]=="density"
            ramp=fields["colour_ramp"]
            assert (ramp["minItems"],ramp["maxItems"])==(2,16)
            assert set(ramp["x-mote-presets"])=={"Copper","Lagoon","Iris"}
            def inspect(r):
                return call("inspect",revision=r,path=key,view="resolved")["value"]
            assert inspect(0)==dict(kelvin=2200,strength=.25,weighting="density")
            def change(value):
                return [dict(op="replace",path=key,value=value)]
            for invalid in (dict(weighting=True),dict(weighting="off"),dict(kelvin=900),dict(strength=True),dict(values=[0]),
                            dict(radiance=[[0,0,0]]*4),dict(values=[2000]*4,radiance=[[0,-1,0]]*4)):
                call("edit",changes=change(invalid),error=True)
            edits=[dict(kelvin=3000,strength=.5,base_kelvin=1200),
                   dict(kelvin=3000,strength=.5,base_kelvin=1200,density_range=[0,3]),
                   dict(values=[0,1800,0,0],strength=1)]
            for i,edit in enumerate(edits,1):
                assert call("edit",revision=i-1,changes=change(edit))["revision"]==i
                assert inspect(i)==dict(edit,weighting="density",**({"density_range":[0,1]} if i==1 else {}))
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
            for stop in (dict(kelvin=999,rgb=[0]*3),dict(kelvin=13000,rgb=[1]*3),
                         dict(kelvin=4000,rgb=[1]*4),dict(kelvin=True,rgb=[1]*3),
                         *(dict(kelvin=4000,rgb=[1,x,1]) for x in (-.1,1000001,True,"2"))):
                call("edit",revision=4,changes=change(dict(colour_ramp=[RAMP[0],stop])),error=True)
            added=call("edit",revision=3,changes=[dict(op="add",path=key+"/colour_ramp",value=RAMP)])["revision"]
            assert inspect(added)["colour_ramp"]==RAMP
            def point(value):
                return [dict(op="replace",path=key+"/colour_ramp/1/rgb/1",value=value)]
            call("edit",revision=added,changes=point(-1),error=True)
            changed=call("edit",revision=added,changes=point(3))["revision"]
            assert inspect(changed)["colour_ramp"][1]["rgb"]==[0,3,0]
            assert inspect(added)["colour_ramp"]==RAMP
            reset=call("edit",revision=changed,changes=[dict(op="remove",path=key+"/colour_ramp")])["revision"]
            dark=call("edit",revision=added,changes=change(dict(colour_ramp=[
                dict(stop,rgb=[0]*3) for stop in RAMP])))["revision"]
            assert key in call("validate",revision=dark)["inactive"]
            for backend in ("cpu","metal"):
                films=[]
                for revision in (3,added,changed,added,reset):
                    job=call("render",revision=revision,backend=backend,spp=8,seed=42,format="raw",aovs="none")["job"]
                    info=c.wait(job)["medium_stats"]["temperature"]
                    assert info["response"]==("ramp" if revision in (added,changed) else "blackbody")
                    snapshot.write_bytes(c.snapshot("thermal",revision))
                    data=c.read(job,"rgba")
                    assert data==film(backend,f"ramp-{len(films)}",source=snapshot)
                    films.append(data)
                assert len(set(films))==3 and films[1]==films[3] and films[0]==films[4]
            off=call("edit",revision=3,changes=[dict(op="add",path="/medium/density/scale",value=0)])["revision"]
            lit=call("edit",revision=off,changes=[dict(op="add",path=key+"/weighting",value="independent")])["revision"]
            assert inspect(off)["weighting"]=="density" and inspect(lit)["weighting"]=="independent"
            assert "/medium" in call("validate",revision=off)["inactive"]
            assert "/medium" not in call("validate",revision=lit)["inactive"]
            for backend in ("cpu","metal"):
                films=[]
                for rev in (off,lit,off):
                    job=call("render",revision=rev,backend=backend,spp=8,seed=42,format="raw",aovs="none")["job"]
                    info=c.wait(job)["medium_stats"]["temperature"]
                    assert info["light_only_cells"]==(1 if rev==lit else 0)
                    snapshot.write_bytes(c.snapshot("thermal",rev))
                    data=c.read(job,"rgba")
                    assert data==film(backend,f"weighting-{len(films)}",source=snapshot)
                    films.append(data)
                assert films[0]==films[2]!=films[1]
            print("Independent thermal weighting, validation, empty cells and frozen MCP replay PASS")
            print("Fire colour stops, nested edits, follow, shutter, CLI and MCP replay PASS")
        finally:
            proc.stdin.close()
            assert proc.wait(timeout=10)==0
