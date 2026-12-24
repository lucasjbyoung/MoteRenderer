"""One emissive strip per expression, with independent expected channel values."""
import math


def chart():
    rows=[]
    def add(op,kind,inputs,expected,helpers=None):
        nodes={**(helpers or {}),"value":dict(op=op,type=kind,inputs=inputs)}
        inputs={"emission_luminance":{"node":"value"}} if kind=="float" else dict(
            emission_color={"node":"value"},emission_luminance=1)
        if kind=="vector3":
            nodes["color"]=dict(op="convert",type="color3",inputs={"in":{"node":"value"}})
            inputs["emission_color"]={"node":"color"}
        if kind=="vector2":
            nodes["length"]=dict(op="dotproduct",type="float",inputs=dict(in1={"node":"xyz"},in2=[1,0,0]))
            nodes["xyz"]=dict(op="convert",type="vector3",inputs={"in":{"node":"value"}})
            inputs={"emission_luminance":{"node":"length"}}
        material=dict(kind="open_pbr_surface",inputs=inputs,nodes=nodes)
        rows.append((material,expected if isinstance(expected,list) else [expected]*3))

    add("constant","float",dict(value=.175),.175)
    add("texcoord","vector2",{},.25)
    add("image","color3",dict(texture=0),[.25,.75,1])
    add("extract","float",{"in":[.2,.4,.6],"index":1},.4)
    add("combine3","color3",dict(in1=.12,in2=.61,in3=.89),[.12,.61,.89])
    add("normalmap","vector3",{"in":[.75,.5,1],"scale":1.5},[.6,0,.8])
    add("heighttonormal","vector3",{"in":{"node":"height"},"scale":1},[.5,.5,1],
        {"height":dict(op="image",type="float",inputs=dict(texture=1))})
    add("invert","float",{"in":.2},.8)
    for op,expected in [("add",.95),("subtract",.55),("multiply",.15),("divide",3.75),("min",.2),("max",.75),
                        ("modulo",.15),("power",.75**.2)]:
        add(op,"float",dict(in1=.75,in2=.2),expected)
    add("mix","float",dict(fg=.25,bg=.75,mix=.75),.375)
    add("clamp","float",{"in":.9,"low":.25,"high":.7},.7)
    add("absval","float",{"in":-.8},.8)
    add("dotproduct","float",dict(in1=[1,2,3],in2=[2,0,1]),5)
    add("normalize","vector3",{"in":[3,4,0]},[.6,.8,0])
    add("crossproduct","vector3",dict(in1=[1,0,0],in2=[0,1,0]),[0,0,1])
    add("magnitude","float",{"in":[4,3,0]},5)
    add("convert","color3",{"in":.4},.4)
    add("ramp4","float",dict(valuetl=1,valuetr=0,valuebl=0,valuebr=1),.625)
    add("remap","float",{"in":3,"inlow":2,"inhigh":4,"outlow":.4,"outhigh":1.4},.9)
    add("contrast","float",{"in":.7,"amount":1.5,"pivot":.3},.9)
    add("gamma","float",{"in":.25,"gamma":2},.5)
    for op,expected in [("sin",math.sin(1.25)),("cos",math.cos(1.25)),("floor",1),("fract",.25),("sqrt",math.sqrt(1.25))]:
        add(op,"float",{"in":1.25},expected)
    add("smoothstep","float",{"in":.25,"low":0,"high":1},.15625)
    add("step","float",{"in":.5,"threshold":.4},1.)
    add("rotate2d","vector2",{"in":[0,1],"amount":90},1.)
    add("combine2","vector2",dict(in1=.6,in2=.5),.6)
    for op,x,y in [("ceil",.2,1),("round",.75,1),("tan",.44,math.tan(.44)),
                   ("asin",.5,math.pi/6),("acos",.5,math.pi/3),("ln",2.,math.log(2)),
                   ("exp",.5,math.exp(.5)),("sign",.06,1)]:
        add(op,"float",{"in":x},y)
    add("atan2","float",dict(iny=1,inx=-1),math.pi*.75)
    for op,y in (("ifgreater",.25),("ifgreatereq",.8),("ifequal",.8)):
        add(op,"float",dict(value1=1,value2=1,in1=.8,in2=.25),y)
    add("ramplr","float",dict(valuel=1,valuer=0),.75)
    add("ramptb","float",dict(valuet=1,valueb=0),.75)
    add("luminance","color3",{"in":[1,0,0],"lumacoeffs":[.2126,.7152,.0722]},.2126)
    add("rgbtohsv","color3",{"in":[.25,.5,.75]},[7/12,2/3,.75])
    add("hsvtorgb","color3",{"in":[7/12,2/3,.75]},[.25,.5,.75])
    add("inside","float",{"in":.75,"mask":.25},.1875)
    add("outside","float",{"in":.75,"mask":.25},.5625)
    add("screen","float",dict(fg=.25,bg=.75,mix=.5),.78125)
    add("difference","float",dict(fg=.25,bg=.75,mix=.5),.625)
    add("normal","vector3",{},[0,0,1])
    add("tangent","vector3",{},[1,0,0])
    add("bitangent","vector3",{},[0,1,0])
    add("position","vector3",{},0.)
    # All hit points are on z=0. Subtract z from one to detect a missing output.
    pos=rows[-1][0]
    pos["nodes"]=dict(value=pos["nodes"]["value"],
                      z=dict(op="extract",type="float",inputs={"in":{"node":"value"},"index":2}),
                      inv=dict(op="invert",type="float",inputs={"in":{"node":"z"},"amount":1}))
    pos["inputs"]=dict(emission_luminance={"node":"inv"})
    rows[-1]=(pos,[1]*3)
    add("objectposition","vector3",{},0.)
    pos=rows[-1][0]
    pos["nodes"]=dict(value=pos["nodes"]["value"],
                      z=dict(op="extract",type="float",inputs={"in":{"node":"value"},"index":2}),
                      inv=dict(op="invert",type="float",inputs={"in":{"node":"z"},"amount":1}))
    pos["inputs"]=dict(emission_luminance={"node":"inv"})
    rows[-1]=(pos,[1]*3)
    add("rotate3d","vector3",{"in":[1,0,.25],"amount":90,"axis":[0,0,-2]},[0,1,.25])
    add("viewdirection","vector3",{},1.)
    view=rows[-1][0]
    view["nodes"]=dict(value=view["nodes"]["value"],size=dict(op="magnitude",type="float",inputs={"in":{"node":"value"}}))
    view["inputs"]=dict(emission_luminance={"node":"size"})
    # Pinned SDK reference values at a fixed non-lattice coordinate.
    for dims,values in [(2,(.00461098924,.86031276,-.326189011,.651570201)),
                        (3,(-.18722859,.430409402,-.371353596,.398631245))]:
        coord={} if dims==2 else {"position":[.25,.75,-.5]}
        suffix=str(dims)+"d"
        add("noise"+suffix,"float",dict(coord,amplitude=.75,pivot=.5),values[0]*.75+.5)
        add("cellnoise"+suffix,"float",coord,values[1])
        add("fractal"+suffix,"float",dict(coord,amplitude=-1,octaves=3,lacunarity=2,diminish=.5),-values[2])
        add("worleynoise"+suffix,"float",dict(coord,jitter=1,style=0),values[3])
    w=len(rows)
    indices=[0,1,2,0,2,3]
    # The selected UV point is constant except on the normal map, where a
    # full tangent frame is needed and the expression doesn't read texture UVs.
    meshes=[dict(vertices=[[-.5,-1,0],[.5,-1,0],[.5,1,0],[-.5,1,0]],indices=indices,
                 uv_sets=[dict(name="st",values=xy,indices=indices)])
            for xy in ([[.25,.75]]*4,[[0,0],[1,0],[1,1],[0,1]])]
    textures=[dict(width=1,height=1,space=role,tiles=[dict(number=1001,pixels=[[.25,.75,1]])]) for role in ("linear","raw")]
    s=dict(version=1,width=w,height=1,camera=dict(eye=[0,0,1],forward=[0,0,-1],right=[w/2,0,0],up=[0,.25,0]),
           meshes=meshes,materials=[m for m,_ in rows],textures=textures,instances=[
               dict(mesh=int(m["nodes"]["value"]["op"] in ("tangent","bitangent","normalmap")),material=i,
                    transform=[[1,0,0],[0,1,0],[0,0,1],[i+.5-w/2,0,0]]) for i,(m,_) in enumerate(rows)])
    return s,[v for _,expected in rows for v in expected]
