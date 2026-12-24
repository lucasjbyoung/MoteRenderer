"""Read primary UV in RG and test a separate transformed trilinear lookup in B."""
from array import array
import json
import math
from pathlib import Path
import struct
import subprocess
import sys

from mcp_client import Client

ROOT=Path(__file__).resolve().parents[1]


def chart(mode,scale=1):
    ix=[0,1,2,0,2,3]
    nodes={}
    def node(name,op,kind="float",**inputs):
        nodes[name]=dict(op=op,type=kind,inputs=inputs)
        return {"node":name}
    def unary(name,op,x,kind="float"):
        return node(name,op,kind,**{"in":x})
    def times(name,x,y):
        return node(name,"multiply",in1=x,in2=y)
    uv=node("uv","texcoord","vector2")
    u,v=[node(name,"extract",**{"in":uv,"index":i}) for i,name in enumerate(("u","v"))]
    q=0
    if mode=="curve":
        a=times("warp",8,times("square",u,u))
        b=times("roll",4,unary("wave","cos",times("phase",v,3)))
        p=node("p","add",in1=a,in2=b)
        q=times("q",v,unary("slope","sin",times("freq",u,7)))
    elif mode=="polar":
        x=node("x","add",in1=u,in2=.125)
        y=node("y","add",in1=v,in2=.125)
        p=times("warp",12,node("angle","atan2",iny=y,inx=x))
        q=times("radius",6,unary("length","magnitude",uv))
    elif mode=="quotient":
        blend=node("blend","mix",bg=u,fg=v,mix=u)
        divisor=node("denom","add",in1=v,in2=.5)
        p=times("warp",11,node("ratio","divide",in1=blend,in2=divisor))
    elif mode=="power":
        p=times("warp",9,node("pow","power",in1=u,in2=3))
        q=times("height",8,unary("root","sqrt",v))
    elif mode=="rotate":
        shift=node("shift","rotate2d","vector2",**{"in":uv,"amount":times("angle",u,180)})
        p,q=[times("scale"+name,5,node(name,"extract",**{"in":shift,"index":i}))
             for i,name in enumerate(("x","y"))]
    elif mode=="inverse":
        t=times("phase",.9,v)
        a=unary("radians","asin",t)
        b=unary("opposite","acos",t)
        p=times("warp",3,node("diff","subtract",in1=a,in2=b))
        q=times("y",8,unary("slope","tan",t))
    elif mode=="ranges":
        den=node("den","add",in1=u,in2=.2)
        x=unary("x","ln",den)
        ranged=node("ranged","remap",**{"in":x,"inlow":-2,"inhigh":1,"outlow":-16,"outhigh":8})
        p=node("p","contrast",**{"in":ranged,"amount":v,"pivot":u})
    elif mode=="normal":
        xyz=node("xyz","combine3","vector3",in1=u,in2=v,in3=.25)
        n=unary("unit","normalize",xyz,"vector3")
        t=node("t","crossproduct","vector3",in1=n,in2=[0,0,1])
        p=times("warp",9,node("sum","dotproduct",in1=t,in2=[1,-1,0]))
    elif mode in ("slab","reflection"):
        p=times("warp",16 if mode=="slab" else 13,u)
    elif mode=="height":
        p=unary("ramp","fract",times("warp",8,times("square",u,u)))
    elif mode=="fallback":
        p=times("warp",12,unary("integer","floor",u))
    if scale!=1:
        p=times("scaleX",scale,p)
        q=times("scaleY",scale,q)
    coords=node("coords","combine2","vector2",in1=p,in2=q)
    result=node("grid","image",texture=0,texcoord=coords)
    if mode=="height":
        normal=node("normal","heighttonormal","vector3",**{"in":result,"scale":2})
        result=node("slope","extract",**{"in":normal,"index":0})
    colour=node("channels","combine3","color3",in1=u,in2=v,in3=result)
    material=dict(kind="open_pbr_surface",nodes=nodes,inputs=dict(base_weight=0,specular_weight=0,
                  emission_color=colour,emission_luminance=1))
    scene=dict(version=1,width=19*scale,height=13*scale,materials=[material],
                camera=dict(eye=[0,0,1],forward=[0,0,-1],right=[1,0,0],up=[0,1,0]),
                meshes=[dict(vertices=[[-1,-1,0],[1,-1,0],[1,1,0],[-1,1,0]],indices=ix,
                             uv_sets=[dict(name="st",values=[[0,0],[1,0],[1,1],[0,1]],indices=ix)])],
                instances=[dict(mesh=0,material=0)],
                textures=[dict(width=2,height=1,filter="trilinear",space="raw",
                               wrap="clamp" if mode=="height" else "repeat",
                               tiles=[dict(number=1001,pixels=[[0]*3,[1]*3])])])

    if mode in ("slab","reflection"):
        scene["materials"].append(dict(kind="dielectric",color=[1,1,1],ior=1.5,absorption=[0]*3))
        def sheet(z,reverse):
            scene["meshes"].append(dict(vertices=[[-1,-1,z],[1,-1,z],[1,1,z],[-1,1,z]],
                                        indices=ix[::-1] if reverse else ix))
            scene["instances"].append(dict(mesh=len(scene["meshes"])-1,material=1))
        if mode=="slab":
            sheet(.8,False)
            sheet(.2,True)
        else:
            sheet(.5,False)
            scene["instances"][0]["transform"]=[[2,0,0],[0,2,0],[0,0,-1],[0,0,2]]
    return scene


def reference(mode,u,v,scale=1):
    # Analytic Jacobian in texel units per pixel. Full-frame chart,
    # two texels in X, one in Y. The first mip is a constant 0.5.
    if mode=="curve":
        x=8*u*u+4*math.cos(3*v)
        du,dv=16*u,-12*math.sin(3*v)
        eu,ev=7*v*math.cos(7*u),math.sin(7*u)
    elif mode=="polar":
        a,b=u+.125,v+.125
        x=12*math.atan2(b,a)
        du,dv=-12*b/(a*a+b*b),12*a/(a*a+b*b)
        eu,ev=6*u/math.hypot(u,v),6*v/math.hypot(u,v)
    elif mode=="quotient":
        num=u*(1-u+v)
        x=11*num/(v+.5)
        du,dv=11*(1-2*u+v)/(v+.5),11*(u*(v+.5)-num)/(v+.5)**2
        eu=ev=0
    elif mode=="rotate":
        c,s=math.cos(math.pi*u),math.sin(math.pi*u)
        x,y=5*(u*c+v*s),5*(v*c-u*s)
        du,dv,eu,ev=5*c+math.pi*y,5*s,-5*s-math.pi*x,5*c
    elif mode=="inverse":
        x=3*(math.asin(.9*v)-math.acos(.9*v))
        du,dv,eu,ev=0,5.4/math.sqrt(1-(.9*v)**2),0,7.2/math.cos(.9*v)**2
    elif mode=="ranges":
        z=8*math.log(u+.2)
        x=(z-u)*v+u
        du,dv,eu,ev=(8/(u+.2)-1)*v+1,z-u,0,0
    elif mode=="normal":
        length=math.sqrt(u*u+v*v+.25**2)
        x=9*(u+v)/length
        du,dv,eu,ev=9/length-x*u/length**2,9/length-x*v/length**2,0,0
    elif mode=="reflection":
        # Mirror at z=.5 reflects the eye at z=1 to z=0. Film at
        # z=2 is twice as wide as the chart in the direct test.
        x=13*u
        du,dv,eu,ev=13,0,0,0
    elif mode=="slab":
        # Project a ray with initial slopes (a,b) through .4 m air
        # and .6 m glass. Invert its radial displacement independently
        # of the renderer, then differentiate the analytic slab mapping.
        r=math.hypot(2*u-1,2*v-1)
        lo,hi=0.,2.
        for _ in range(36):
            t=(lo+hi)/2
            k=math.sqrt(2.25+1.25*t*t)
            factor=.4+.6/k
            if t*factor<r:
                lo=t
            else:
                hi=t
        a,b=(2*u-1)/factor,(2*v-1)/factor
        delta=.6*1.25/k**3
        x=16*u
        du,dv,eu,ev=16*(factor-delta*a*a),-16*delta*a*b,0,0
    elif mode=="height":
        x=(8*u*u)%1
        du,dv,eu,ev=16*u,0,0,0
    elif mode=="power":
        x=9*u**3
        du,dv,eu,ev=27*u*u,0,0,4/math.sqrt(v)
    rho=max(math.hypot(2*du,eu)/19,math.hypot(2*dv,ev)/13)
    lod=min(1,math.log2(max(1,rho)))
    if mode=="height":
        # Centre difference at x +- one base-level texel, clamp-to-edge.
        slope=(max(0,2*x-1.5)-min(1,2*x+.5))*(1-lod)
        return .5+.5*slope/math.hypot(slope,1),lod
    phase=(scale*x-.25)%1
    value=1-abs(2*phase-1)
    return value+lod*(.5-value),lod


def exercise(work,command):
    source=work/"curve.mote"
    for mode in ("curve","polar","quotient","power","rotate","inverse","ranges","normal","height","fallback"):
        doc=chart(mode)
        source.write_text(json.dumps(doc))
        for backend in ("cpu","metal"):
            dest=work/f"uv-{mode}-{backend}"
            command("render",source,"--backend",backend,"--spp","1","--format","raw","--output",dest)
            info=json.loads((dest/"result.json").read_text())
            stats=info["footprint_stats"]
            if mode=="fallback":
                assert stats["fallback"]==1 and stats["instructions"]==0
                continue
            assert stats["nonlinear"]==(2 if mode=="height" else 1) and not stats["fallback"] and stats["instructions"]>0
            err=[]
            levels=set()
            for u,v,b,_ in struct.iter_unpack("<4f",(dest/"frame.rgba").read_bytes()):
                expected,lod=reference(mode,u,v)
                levels.add("base" if not lod else "coarse" if lod==1 else "blend")
                err.append(abs(expected-b))
            assert len(err)==19*13 and max(err)<5.e-5 and "blend" in levels and len(levels)>1,(mode,backend,max(err),levels)
            print(f"Nonlinear {mode} {backend} max {max(err):.8g} {stats['instructions']} instructions "
                  f"render {info['render_ms']:.3f} ms PASS")
    for mode in ("slab","reflection"):
        source.write_text(json.dumps(chart(mode)))
        for backend in ("cpu","metal"):
            dest=work/f"uv-{mode}-{backend}"
            log=command("render",source,"--backend",backend,"--depth","2","--spp","1","--format","raw","--output",dest)
            if backend=="metal":
                assert "glass_footprints=1" in log
                gpu=json.loads((dest/"result.json").read_text())["performance"]["metal"]
                assert gpu["layered"]["glass_footprints"] and gpu["texel_bytes"]==48
            err=[]
            for u,v,b,_ in struct.iter_unpack("<4f",(dest/"frame.rgba").read_bytes()):
                if u==0 and v==0:
                    assert b==0
                    continue
                expected,lod=reference(mode,u,v)
                if lod>0:
                    err.append(abs(expected-b))
            print(f"Glass {mode} {backend} max {max(err,default=-1):.9g} over {len(err)} filtered samples")
            assert len(err)>=(120 if mode=="slab" else 6) and max(err)<5.e-5
    source.write_text(json.dumps(chart("curve")))
    glass=work/"glass.mote"
    glass.write_text(json.dumps(chart("slab")))
    with subprocess.Popen([sys.executable,ROOT/"tools/mote_mcp.py","--scene",source,"--scene",glass],cwd=work,text=True,
                          stdin=subprocess.PIPE,stdout=subprocess.PIPE) as p:
        try:
            c=Client(p)
            c.send("initialize",dict(protocolVersion="2025-11-25",capabilities={},clientInfo=dict(name="footprints",version="1")))
            c.send("notifications/initialized",notify=True)
            def call(name,rev=0,**args):
                return c.call(name,scene="curve",revision=rev,**args)
            def frame(rev,backend):
                job=call("render",rev,backend=backend,format="raw",spp=1)["job"]
                status=c.wait(job)
                assert status["state"]=="complete"
                if backend=="metal":
                    assert not status["performance"]["metal"]["layered"]["glass_footprints"]
                assert status.get("footprint_stats")==call("validate",rev).get("footprint_stats")
                return c.read(job,"rgba")

            desc=c.call("describe",section="openpbr")["openpbr"]["texture_derivatives"]
            assert "dielectric" in desc["secondary"]
            def slab(rev):
                job=c.call("render",scene="glass",revision=rev,spp=1,depth=2,backend="metal",format="raw")["job"]
                assert c.wait(job)["state"]=="complete"
                return c.read(job,"rgba")
            original=slab(0)
            assert original==(work/"uv-slab-metal"/"frame.rgba").read_bytes()
            path="/textures/0/filter"
            def change(rev,value):
                return c.call("edit",scene="glass",revision=rev,
                              changes=[dict(op="replace",path=path,value=value)])["revision"]
            linear=change(0,"linear")
            assert original!=slab(linear) and original==slab(change(linear,"trilinear"))
            assert desc["depth"]=="primary" and "multiply" in desc["nonlinear"]
            assert call("validate")["footprint_stats"]["nonlinear"]==1
            both=call("edit",changes=[dict(op="add",path="/meshes/0/refinement",value={"levels":1})])["revision"]
            check=call("validate",both)
            assert check["footprint_stats"]["nonlinear"]==1 and check["refinement_stats"]["triangles"]==8
            op=dict(op="replace",path="/textures/0/filter",value="linear")
            call("edit",changes=[dict(op,value="invalid")],error=True)
            alt=call("edit",changes=[op])["revision"]
            assert "footprint_stats" not in call("validate",alt)
            back=call("edit",alt,changes=[dict(op,value="trilinear")])["revision"]
            xml=call("materialx",action="export")
            replay=call("materialx",action="apply",xml=xml["xml"],bindings=xml["bindings"])["revision"]
            for backend in ("cpu","metal"):
                first=frame(0,backend)
                assert first==(work/f"uv-curve-{backend}"/"frame.rgba").read_bytes()==frame(back,backend)==frame(replay,backend)
                delta=max(abs(a-b) for a,b in zip(array("f",first)[2::4],array("f",frame(alt,backend))[2::4]))
                assert delta>.1
            print("Nonlinear footprint MCP diagnostics, filter changes and MaterialX replay PASS")
        finally:
            p.stdin.close()
            assert p.wait(timeout=10)==0
