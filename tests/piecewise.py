"""Independent point and local-slope controls for piecewise MaterialX coordinates."""
import json
import math

CASES=("limits","ease","branches","mask","ramps","tiles","colour","vector","bounds","channels")


def coordinates(mode,node,u,v,uv):
    def binary(name,op,x,y,kind="float"):
        return node(name,op,kind,in1=x,in2=y)
    def scale(name,x,k):
        return binary(name,"multiply",x,k)
    def add(name,x,y):
        return binary(name,"add",x,y)
    def unary(name,op,x):
        return node(name,op,**{"in":x})
    def envelope(name,op,x,lo,hi,kind="float"):
        return node(name,op,kind,**{"in":x,"low":lo,"high":hi})
    def split(name,z):
        return [node(name+str(i),"extract",**{"in":z,"index":i}) for i in (0,1)]

    if mode=="limits":
        lo=scale("low",v,.5)
        hi=add("high",lo,.5)
        left=binary("clipmin","max",u,lo)
        p=binary("clipmax","min",left,hi)
        q=envelope("clipped","clamp",v,scale("loY",u,.3),add("hiY",scale("hiScale",u,.2),.7))
        return scale("warp",p,12),scale("skew",q,17)
    if mode=="ease":
        low=scale("edge",v,.25)
        p=envelope("eased","smoothstep",u,low,add("upper",low,.75))
        q=node("ranged","remap",**{"in":v,"inlow":scale("start",u,.125),
               "inhigh":unary("end","invert",scale("quarter",u,.25)),"outlow":u,"outhigh":v})
        return scale("warp",p,9),scale("skew",q,16)
    if mode=="branches":
        def select(name,op,a,b,x,y):
            return node(name,op,value1=a,value2=b,in1=x,in2=y)
        cut=binary("cut","min",v,.5)
        left=select("choice","ifgreater",u,v,scale("large",u,14),scale("small",v,5))
        p=select("test","ifequal",cut,.5,left,scale("other",u,7))
        q=select("branch","ifgreatereq",cut,.5,scale("above",v,18),scale("below",u,7))
        return p,q
    if mode=="mask":
        fg=node("keep","inside",**{"in":u,"mask":v})
        bg=node("drop","outside",**{"in":v,"mask":u})
        p=node("over","screen",fg=fg,bg=bg,mix=u)
        q=node("delta","difference",fg=u,bg=v,mix=u)
        return scale("warp",p,16),scale("skew",q,18)
    if mode=="ramps":
        xy=binary("wide","multiply",uv,[1.5,1.25],"vector2")
        offset=binary("moved","subtract",xy,[.25,.125],"vector2")
        left=node("horizontal","ramplr",valuel=v,valuer=1,texcoord=offset)
        right=node("vertical","ramptb",valuet=u,valueb=0)
        p=node("corners","ramp4",valuetl=left,valuetr=right,valuebl=0,valuebr=1)
        q=node("swapped","ramp4",valuetl=1,valuetr=u,valuebl=v,valuebr=0,texcoord=offset)
        return scale("warp",p,14),scale("skew",q,15)
    if mode=="tiles":
        period=add("period",scale("pad",v,.25),.2)
        phase=binary("wrapped","modulo",u,period)
        a=unary("a","floor",scale("four",u,4))
        b=unary("b","ceil",scale("three",v,3))
        c=unary("c","round",scale("two",v,2))
        d=unary("d","sign",binary("dist","subtract",u,v))
        e=node("e","step",**{"in":u,"threshold":.5})
        jitter=add("offset",add("ab",a,b),add("cde",c,add("de",d,e)))
        return add("warp",scale("rate",phase,8),scale("gap",jitter,.07)),0
    if mode=="colour":
        color=node("color","combine3","color3",in1=u,in2=v,in3=.25)
        weights=node("weights","combine3","color3",in1=v,in2=.4,in3=u)
        gray=node("luma","luminance","color3",**{"in":color,"lumacoeffs":weights})
        x=node("red","extract",**{"in":gray,"index":0})
        p=node("correct","gamma",**{"in":x,"gamma":add("exponent",v,.6)})
        return scale("warp",p,9),0
    if mode=="vector":
        limited=envelope("limited","clamp",uv,[.2,.1],.8,"vector2")
        xy=binary("vectorMin","min",limited,[.65,.77],"vector2")
        x,y=split("component",binary("vectorMax","max",xy,[.24,.3],"vector2"))
        return scale("warp",x,12),scale("skew",y,20)
    if mode=="bounds":
        lo=scale("low",v,.25)
        eased=envelope("ramp","smoothstep",uv,lo,[1,.9],"vector2")
        ranged=node("range","remap","vector2",**{"in":eased,"inlow":0,"inhigh":[.9,1],
                    "outlow":lo,"outhigh":1})
        xy=node("adjust","contrast","vector2",**{"in":ranged,"amount":[1.2,.9],"pivot":u})
        x,y=split("axis",xy)
        return scale("warp",x,7),scale("skew",y,14)
    if mode=="channels":
        edge=binary("edge","subtract",uv,[.3,.125],"vector2")
        exponent=node("exponent","combine2","vector2",in1=.5,in2=add("vary",u,.75))
        shaped=node("shaped","gamma","vector2",**{"in":edge,"gamma":exponent})
        mask=node("mask","step","vector2",**{"in":uv,"threshold":exponent})
        xy=binary("offset","add",shaped,binary("gap","multiply",mask,.07,"vector2"),"vector2")
        x,y=split("axis",xy)
        return scale("warp",x,12),scale("skew",y,16)
    raise ValueError(mode)


def mapping(mode,u,v):
    def clamp(t,low=0,high=1):
        return min(high,max(low,t))
    if mode=="limits":
        return 12*clamp(u,.5*v,.5+.5*v),17*clamp(v,.3*u,.7+.2*u)
    if mode=="ease":
        t=clamp((u-.25*v)/.75)
        return 9*t*t*(3-2*t),16*(u+(v-.125*u)/(1-.375*u)*(v-u))
    if mode=="branches":
        return ((14*u if u>v else 5*v) if v>=.5 else 7*u),18*v if v>=.5 else 7*u
    if mode=="mask":
        fg,bg=u*v,v*(1-u)
        return 16*(bg+u*fg*(1-bg)),18*((1-u)*v+u*abs(u-v))
    if mode=="ramps":
        a,b=clamp(1.5*u-.25),clamp(1.25*v-.125)
        left=v+(1-v)*a
        return 14*(v*((1-u)*left+u*u*v)+(1-v)*u),15*(b*(1-a+a*u)+(1-b)*(1-a)*v)
    if mode=="tiles":
        jitter=math.floor(4*u)+math.ceil(3*v)+round(2*v)+(u>v)-(u<v)+(u>=.5)
        return 8*(u%(.2+.25*v))+.07*jitter,0
    if mode=="colour":
        return 9*(u*v+.4*v+.25*u)**(1/(v+.6)),0
    if mode=="vector":
        return 12*clamp(u,.24,.65),20*clamp(v,.3,.77)
    if mode=="bounds":
        lo=.25*v
        def adjust(a,hi,mult,boost):
            t=clamp((a-lo)/(hi-lo))
            r=lo+(1-lo)*t*t*(3-2*t)/mult
            return u+boost*(r-u)
        return 7*adjust(u,1,.9,1.2),14*adjust(v,.9,1,.9)
    if mode=="channels":
        return 12*(max(0,u-.3)**2+.07*(u>=.5)),16*(max(0,v-.125)**(1/(u+.75))+.07*(v>=u+.75))
    raise ValueError(mode)


def slopes(mode,u,v):
    # Vary one mesh coordinate at a time. Keep the finite difference
    # entirely on the sampled branch, away from discontinuities.
    h=1.e-6
    def partial(x,y):
        plus=mapping(mode,u+x,v+y)
        minus=mapping(mode,u-x,v-y)
        return [(a-b)/(2*h) for a,b in zip(plus,minus)]
    du,eu=partial(h,0)
    dv,ev=partial(0,h)
    return mapping(mode,u,v)[0],du,dv,eu,ev


def exercise(c,work,chart,backend):
    desc=c.call("describe",section="openpbr")["openpbr"]["texture_derivatives"]
    required="min max clamp smoothstep modulo ifgreater ifgreatereq ifequal floor ceil round sign step " \
             "ramplr ramptb ramp4 inside outside screen difference luminance gamma remap power"
    assert set(required.split())<=set(desc["nonlinear"])

    def call(name,rev,**args):
        return c.call(name,scene="curve",revision=rev,**args)

    def edit(rev,path,value,error=False):
        change=dict(op="replace",path=path,value=value)
        result=call("edit",rev,changes=[change],error=error)
        if not error:
            return result["revision"]

    def render(rev):
        stats=call("validate",rev)["footprint_stats"]
        assert stats["nonlinear"]==1 and not stats["fallback"]
        job=call("render",rev,backend=backend,format="raw",spp=1)["job"]
        status=c.wait(job)
        assert status["state"]=="complete" and status["footprint_stats"]==stats
        return job

    for mode in CASES:
        source=chart(mode)["materials"][0]
        rev=edit(0,"/materials/0",source)
        assert json.loads(c.snapshot("curve",rev))["materials"][0]==source
        # Guard reuse across axes on the authored graph. XML may expand it.
        if mode in ("ease","ramps"):
            budget={"ease":38,"ramps":60}[mode]
            assert call("validate",rev)["footprint_stats"]["instructions"]<=budget
        native=render(rev)
        expected=(work/f"uv-{mode}-{backend}"/"frame.rgba").read_bytes()
        assert c.read(native,"rgba")==expected
        xml=call("materialx",rev,action="export")
        replay=call("materialx",rev,action="apply",xml=xml["xml"],bindings=xml["bindings"])["revision"]
        assert c.read(render(replay),"rgba")==expected,(mode,backend)
        if mode=="ease":
            path="/materials/0/nodes/upper/inputs/in2"
            edit(rev,path,{"node":"eased"},error=True)
            changed=edit(rev,path,.55)
            assert call("inspect",changed,path=path)["value"]==.55
            assert c.call("compare",reference=native,candidate=render(changed))["different_pixels"]>60
            assert c.read(render(edit(changed,path,.75)),"rgba")==expected
        print(f"Piecewise {mode} {backend} MCP and XML replay PASS")
