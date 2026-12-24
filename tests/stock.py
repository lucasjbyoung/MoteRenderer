"""Probe selected stock graphs against independent math and native cell lookups."""
from colorsys import hsv_to_rgb
import json
import math
import struct

from footprints import ROOT, chart, server

AXES=(ROOT/"fixtures/axes.mtlx").read_text()
BANDS=[dict(node="bands",index=0)]


def seeded(op,kind,value,seed):
    color=op=="randomcolor"
    output="color3" if color else "float"
    ports=('<input name="saturationlow" type="float" value="0.25"/>'
           '<input name="brightnesslow" type="float" value="0.5"/>' if color else
           '<input name="min" type="float" value="0.25"/>'
           '<input name="max" type="float" value="0.75"/>')
    link='' if color else '<convert name="rgb" type="color3"><input name="in" type="float" nodename="value"/></convert>'
    return f"""<materialx version="1.39">
      <{op} name="value" type="{output}">
        <input name="in" type="{kind}" value="{value}"/>
        <input name="seed" type="integer" value="{seed}"/>{ports}
      </{op}>{link}
      <surface_unlit name="surface" type="surfaceshader">
        <input name="emission_color" type="color3" nodename="{'value' if color else 'rgb'}"/>
      </surface_unlit>
      <surfacematerial name="m" type="material">
        <input name="surfaceshader" type="surfaceshader" nodename="surface"/>
      </surfacematerial></materialx>"""


def cells(coords):
    # Use the native lattice as a control for the SDK's seed routing.
    nodes={}
    names={}
    for i,xy in enumerate(coords,1):
        key=f"cell{i}"
        port="texcoord" if len(xy)==2 else "position"
        nodes[key]=dict(op=f"cellnoise{len(xy)}d",type="float",inputs={port:xy})
        names[f"in{i}"]={"node":key}
    nodes["outRGB"]=dict(op="combine3",type="color3",inputs=names)
    return dict(kind="open_pbr_surface",nodes=nodes,inputs=dict(base_weight=0,specular_weight=0,
                emission_luminance=1,emission_color={"node":"outRGB"}))


def pixels(frame):
    return struct.iter_unpack("<4f",frame)


def axes_error(frame,reference,scale=1):
    errors=[]
    for (x,y,blue,_),(u,v,_,_) in zip(pixels(frame),pixels(reference),strict=True):
        # The pair has squared norm 2 r^4 and aspect ratio 1 - anisotropy.
        aspect=1-v
        width=u*u*math.sqrt(2/(1+aspect*aspect))
        # +90 degrees in USD exchanges the axes after scaling. Reducing
        # the 2 x 1 image to one texel gives a constant 0.5 next mip.
        position=.25-scale*10*v
        level=math.log2(20/13)
        sample=1-abs(2*((position-.25)%1)-1)
        errors.extend([abs(x-width),abs(y-aspect*width),abs(blue-((1-level)*sample+.5*level))])
    return errors


def exercise(work,command):
    source=work/"stock.mote"
    source.write_text(json.dumps(chart("curve")))
    with server(work,source) as c:
        def mx(action,rev=0,**kw):
            return c.call("materialx",scene="stock",action=action,revision=rev,**kw)
        def apply(xml,bindings=()):
            return mx("apply",xml=xml,bindings=list(bindings))["revision"]
        def edit(material):
            return c.call("edit",scene="stock",changes=[dict(op="replace",path="/materials/0",value=material)])["revision"]
        def render(rev,backend):
            job=c.call("render",scene="stock",revision=rev,backend=backend,spp=1,format="raw")["job"]
            info=c.wait(job)
            assert info["state"]=="complete",info
            return c.read(job,"rgba")
        def replay(rev):
            xml=mx("export",rev)
            return apply(xml["xml"],xml["bindings"])

        desc=c.call("describe",section="openpbr")["openpbr"]
        assert desc["noise_coordinate_limits"]==dict(cell=2**24,other=10000)
        names=mx("library")["expanded"]
        for category,port,default in (("UsdTransform2d","scale",[1,1]),("open_pbr_anisotropy","roughness",0),
                                      ("randomfloat","seed",0),("randomcolor","brightnesslow",1)):
            assert category in names
            defs=mx("library",category=category)["definitions"]
            assert defs and all(d["inputs"][port]["default"]==default for d in defs)
        for bad in (AXES.replace('name="rotation" type="float"','name="rotation" type="integer"'),
                    seeded("randomfloat","float",4100,1),seeded("randomcolor","integer",32,2**24)):
            mx("apply",xml=bad,bindings=BANDS if "bands" in bad else [],error=True)

        axes=apply(AXES,BANDS)
        assert c.call("validate",scene="stock",revision=axes)["footprint_stats"]["affine"]==1
        restored=replay(axes)
        other=apply(AXES.replace('value="90"','value="-90"'),BANDS)
        snap=work/"stock-axes.mote"
        snap.write_bytes(c.snapshot("stock",axes))
        assert json.loads(snap.read_bytes())["materials"][0]["nodes"]["placement"]["inputs"]["in2"]==[.25,.125]
        for backend in ("cpu","metal"):
            control=render(0,backend)
            native=render(axes,backend)
            err=axes_error(native,control)
            assert len(err)==19*13*3 and max(err)<5.e-5,max(err)
            dest=work/f"axes-{backend}"
            log=command("render",snap,"--backend",backend,"--spp","1","--format","raw","--output",dest)
            if backend=="metal":
                assert "Metal OpenPBR" in log and "Mote Metal samples=" in log
            assert native==(dest/"frame.rgba").read_bytes()==render(restored,backend)
            assert native!=render(other,backend)
            print(f"OpenPBR widths and USD UV placement {backend} max {max(err):.8g} PASS")

        # Ensure large coordinates do not all collapse to the old ±10000 cap.
        for dim in (2,3):
            coords=[[x,7]+[1]*(dim-2) for x in (10000,65536,69632)]
            direct=edit(cells(coords))
            frame=render(direct,"cpu")
            assert len(set(next(pixels(frame))[:3]))==3 and frame==render(direct,"metal")

        for op,kind,value in (("randomfloat","float",4.5),("randomfloat","integer",-23007),
                              ("randomcolor","float",.125),("randomcolor","integer",17)):
            seed=11013
            text=seeded(op,kind,value,seed)
            rev=apply(text)
            if op=="randomcolor" and kind=="integer":
                link='<constant name="s" type="integer"><input name="value" type="integer" value="11013"/></constant>'
                linked=text.replace('<randomcolor',link+'<randomcolor').replace(
                    'name="seed" type="integer" value="11013"','name="seed" type="integer" nodename="s"')
                assert json.loads(c.snapshot("stock",apply(linked)))==json.loads(c.snapshot("stock",rev))
            restored=replay(rev)
            x=value if kind=="integer" and op=="randomfloat" else 4096*value
            offsets=[414,1523,1814] if op=="randomcolor" else [0,0,0]
            raw=render(edit(cells([[x,seed+i] for i in offsets])),"cpu")
            a,b,d,_=next(pixels(raw))
            expected=hsv_to_rgb(a,.25+.75*b,.5+.5*d) if op=="randomcolor" else [.25+.5*a]*3
            frame=render(rev,"cpu")
            gpu=render(rev,"metal")
            peak=max(abs(p[i]-expected[i]) for image in (frame,gpu) for p in pixels(image) for i in range(3))
            assert peak<1.e-6,(op,kind,peak)
            assert gpu==render(restored,"metal")
            assert gpu!=render(apply(seeded(op,kind,value,seed+1)),"metal")
            print(f"{op} {kind} CPU/Metal vs cells max {peak:.8g}, seed edit and XML replay PASS")
