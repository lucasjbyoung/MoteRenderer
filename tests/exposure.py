"""Moving half-plane and analytic reconstruction checks in linear light."""
from array import array
import json
import math
import struct


def edge():
    def pose(x):
        return [[1,0,0],[0,1,0],[0,0,1],[x,0,0]]
    # Projected x of the right edge is 32+64*x. Across a one-frame
    # shutter it sweeps pixels [16,48], with unit emission to the left.
    return dict(version=1,width=64,height=8,
                camera=dict(eye=[0,0,1],forward=[0,0,-1],right=[.5,0,0],up=[0,.0625,0]),
                materials=[dict(kind="diffuse",color=[0,0,0],emission=[1,1,1])],
                meshes=[dict(vertices=[[-2,-2,0],[0,-2,0],[0,2,0],[-2,2,0]],indices=[0,1,2,0,2,3])],
                instances=[dict(mesh=0,material=0)],
                animation=dict(start=0,end=2,frame=1,tracks=[dict(path="/instances/0/transform",
                    keys=[dict(time=0,value=pose(-.5)),dict(time=2,value=pose(.5))])]))


def test(work,command):
    src = work/"edge.mote"
    scene = edge()
    src.write_text(json.dumps(scene))
    exposure = dict(open=-.5,close=.5,slices=32,pattern="midpoint")
    def draw(tag,*args,backend="metal",spp=1024,aovs="geometry",fmt="raw"):
        out=work/tag
        command("render",src,"--output",out,"--format",fmt,"--aovs",aovs,"--backend",backend,
                "--spp",str(spp),*args)
        return (array("f",(out/"frame.rgba").read_bytes())[0::4],
                (out/"frame.geom").read_bytes(),json.loads((out/"result.json").read_bytes()))
    sharp,ids,_=draw("instant")
    assert set(sharp)=={0,1}
    assert draw("zero","--shutter",'{"open":0,"close":0}')[0]==sharp
    assert draw("offset","--shutter",'{"open":0.25,"close":0.25}')[0]==draw("instant2","--time","1.25")[0]
    for bad in (dict(open=0),dict(exposure,slices=257),dict(exposure,pattern="random"),
                dict(exposure,close=-.75),dict(exposure,open=False),dict(exposure,extra=1)):
        command("validate",src,"--shutter",json.dumps(bad),fail=True)
    flags = ["--shutter",json.dumps(exposure)]
    for bad in (["--aovs","sampling"],["--noise-permille","50"]):
        command("validate",src,*flags,*bad,fail=True)
    for backend in ("cpu","metal"):
        sharp,ids,_=draw("instant-"+backend,backend=backend)
        frame,matte,stats = draw("blur-"+backend,*flags,backend=backend)
        assert matte==ids and frame!=sharp and stats["shutter"]["effective_slices"]==32
        if backend=="metal":
            assert stats["performance"]["metal"]["beauty_commands"]==32
        err=max(abs(x-min(1,max(0,(48-i%64-.5)/32))) for i,x in enumerate(frame))
        assert err==0 and sum(frame)==256,err
        print(f'Shutter {backend} linear ramp max {err}, sum {sum(frame)}, {stats["render_ms"]:.2f} ms')
        # Half-plane edge at a pixel boundary. Integral over the tail
        # from .5 to 1 is 1/8 for unit tent support and 1/4 for a box.
        for kernel,target in (("tent",.125),("box",.25),("gaussian",None)):
            field,geometry,result=draw(kernel+backend,"--filter",kernel,"--filter-radius","1000",backend=backend,spp=4096)
            assert geometry==ids and field!=sharp
            coverage=sum(field[32::64])/8
            if target is not None:
                assert coverage==target,(kernel,coverage)
            else:
                # Integrate the truncated, circular Gaussian across x > .5.
                n=10000
                target=sum(2*(math.exp(-4.5*((i+.5)/n)**2))*((i+.5)/n)*math.acos(.5/((i+.5)/n))
                           for i in range(n//2,n))*4.5/(n*math.pi*(1-math.exp(-4.5)))
                assert abs(coverage-target)<.005,(kernel,coverage,target)
            assert abs(sum(field)-256)<.05
            print(f'{backend} {kernel} tail {coverage:.7f}, expected {target:.7f}, {result["render_ms"]:.2f} ms')
    jitter = ["--shutter",json.dumps(dict(exposure,pattern="stratified",slices=7))]
    left=draw("seven",*jitter,spp=67)[0]
    assert draw("seven-again",*jitter,spp=67)[0]==left
    assert draw("seven-cpu",*jitter,spp=67,backend="cpu")[0]==left
    assert left!=sharp
    def vectors(tag):
        return list(struct.iter_unpack("<4fI",(work/tag/"frame.motion").read_bytes()))
    # Projection uses FP32 axial depth. At Z=1, a 32-pixel
    # displacement magnifies one depth ulp by 32. Budget eight ulps
    # for traversal, axial conversion and final FP32 vector storage.
    def check_vector(px,expected):
        assert px[4]==expected[4] and max(abs(px[j]-expected[j]) for j in range(4))<=32*8*2**-23,(px,expected)
    for backend in ("cpu","metal"):
        tag="motion-"+backend
        color,geometry,result=draw(tag,*jitter,spp=67,aovs="motion",fmt="all",backend=backend)
        assert result["aovs"]=="motion" and color==left
        assert geometry==draw(tag+"-sharp",backend=backend,spp=1)[1]
        for i,px in enumerate(vectors(tag)):
            check_vector(px,(0,0,32,0,2) if i%64<32 else (0,0,0,0,0))
        draw(tag+"-end","--time","2",spp=1,aovs="motion",backend=backend)
        for i,px in enumerate(vectors(tag+"-end")):
            check_vector(px,(-32,0,0,0,1) if i%64>=32 else (0,0,0,0,0))
    scene["animation"]["tracks"].append(dict(path="/camera/eye",
        keys=[dict(time=0,value=[-.25,0,1]),dict(time=2,value=[.25,0,1])]))
    src.write_text(json.dumps(scene))
    draw("motion-camera",spp=2,aovs="motion")
    check_vector(vectors("motion-camera")[24],(-16,0,16,0,3))
    print("Motion rigid, camera, frustum flags, fixed centre matte and unchanged beauty PASS")
