"""Independent shutter, motion and heat checks across a stationary bank."""
from array import array
from copy import deepcopy
import json
import math
from statistics import mean

a=dict(center=[0,0,0],size=[4,2,1],rotation=[0,0,90],extinction=.8,albedo=0,g=0,
       absorption=[.1,0,.4],emission=[0,.08,.12],
       density=dict(profile="custom",resolution=[4,1,1],values=[0,2,0,0],storage="sparse"))
b=dict(center=[0,0,0],size=[2,4,.5],extinction=.4,albedo=0,g=0,
       absorption=[0,.3,.1],emission=[.12,.03,0])
scene=dict(version=1,width=16,height=16,camera=dict(eye=[0,-.5,2],forward=[0,0,-1],right=[1e-5,0,0],up=[0,1e-5,0]),
           meshes=[dict(primitive="sphere")],materials=[dict(kind="diffuse",color=[.5]*3)],instances=[dict(mesh=0,material=0,mask=0)],
           environment=dict(width=1,height=1,pixels=[[1,1,1]]),medium=a)
times=[1.25,1.75,2.25,2.75]
profiles=[('linear',dict(keys=[dict(time=1),dict(time=3,weight=0)]),[1.75,1.25,.75,.25]),
          ('hold',dict(keys=[dict(time=1),dict(time=2,weight=0)],interpolation='hold'),[2,2,0,0]),
          ('exit',dict(keys=[dict(time=0)],velocity=dict(vector=[1,0,0])),[.75,.25,0,0]),
          ('enter',dict(keys=[dict(time=4)],velocity=dict(vector=[1,0,0],scale=-1)),[0,0,.25,.75])]
def reference(rho,mode,k,a=a):
    # Physical order from the eye is a quarter of grid, half of a shared
    # interval and a final quarter of grid. Reverse order for composition.
    rad=1.
    for length,alpha,beta in [(.25,rho,0),(.5,0 if mode=='second' else rho,0 if mode=='first' else 1),(.25,rho,0)]:
        t=alpha*(a['extinction']+a['absorption'][k])+beta*(b['extinction']+b['absorption'][k])
        j=alpha*a['emission'][k]+beta*b['emission'][k]
        rad=rad*math.exp(-length*t)+j*(-math.expm1(-length*t)/t if t else length)
    return rad

def test(work,command,save,render,reverse):
    errors=[]
    for name,track,rhos in profiles:
        shot=dict(scene,animation=dict(start=0,end=4,frame=2,tracks=[],fps=[2,1],density=track,
                                       shutter=dict(open=-1,close=1,slices=4,pattern="midpoint")))
        for mode in ("add","first","second"):
            doc=dict(shot,medium=dict(a,second=b,overlap=mode))
            expected=[mean(reference(r,mode,k) for r in rhos) for k in range(3)]
            if mode=="add":
                for t,rho in zip(times,rhos):
                    for candidate,nested in ((doc,False),(reverse(doc),True)):
                        fixed=json.loads(command("evaluate",save(candidate),"--time",str(t)))
                        grid=fixed["medium"]
                        assert "animation" not in fixed and "second" in grid
                        owner=grid["second"] if nested else grid
                        assert owner["density"]["values"][1]==rho
            for backend in ("cpu","metal"):
                film,stats=render(doc,backend)
                swapped,other=render(reverse(doc),backend)
                assert film==swapped and stats["density"]==other["second"]["density"]
                assert stats["density"]["motion"]["frame"]==2
                if mode=="add":
                    full=deepcopy(doc)
                    full["animation"]["tracks"]=[dict(path="/camera/eye",keys=[dict(time=0,value=scene["camera"]["eye"])])]
                    assert render(full,backend)[0]==film
                error=max(abs(x-expected[i%4]) for i,x in enumerate(array("f",film)) if i%4!=3)
                assert error<2e-6,(name,mode,backend,error)
                errors.append(error)
    print("Layered shutter, both pose paths, velocity entry, exit and bake PASS",max(errors))

    # An emitting layer extends through the overlap and into the outer
    # quarters of the grid. The manual source still scales with density.
    for weight in ("density","independent"):
        for mode in ("add","first","second"):
            hot=[.5,.25,1]
            heat=dict(values=[0,2400,0,0],radiance=[[0]*3,hot,[0]*3,[0]*3],strength=.5,weighting=weight)
            rho=0 if weight=="independent" else 2
            grid=dict(a,temperature=heat,density=dict(a["density"],scale=0 if not rho else 1))
            doc=dict(scene,medium=dict(grid,second=b,overlap=mode))
            # Use a unit-density reference with the complete rates at the sampled cell.
            source=[rho*x+.5*y*(rho if weight=="density" else 1) for x,y in zip(a["emission"],hot)]
            expected=[reference(1,mode,k,dict(a,emission=source,extinction=rho*a["extinction"],
                                             absorption=[rho*x for x in a["absorption"]])) for k in range(3)]
            for backend in ("cpu","metal"):
                film,stats=render(doc,backend)
                assert stats["temperature"]["light_only_cells"]==int(not rho)
                assert film==render(reverse(doc),backend)[0]
                dense=deepcopy(doc)
                dense["medium"]["density"]["storage"]="dense"
                assert film==render(dense,backend)[0]
                error=max(abs(x-expected[i%4]) for i,x in enumerate(array("f",film)) if i%4!=3)
                assert error<2e-6,(weight,mode,error)
                errors.append(error)
    print("Thermal emission with and without smoke, overlap cuts and priority PASS",max(errors))

    # A moving vacuum source, with the grid authored second. No smoke
    # can carry light under density weighting. Independent light moves.
    flow=dict(keys=[dict(time=0)],velocity=dict(vector=[1,0,0]),temperature_transport="follow")
    moving=reverse(dict(scene,medium=dict(grid,second=b,overlap="add"),
                        animation=dict(start=0,end=2,frame=1,fps=[2,1],tracks=[],density=flow)))
    fixed=json.loads(command("evaluate",save(moving),"--time","1"))
    assert fixed["medium"]["second"]["temperature"]["radiance"][1]==[.25,.125,.5]
    for backend in ("cpu","metal"):
        raw,stats=render(moving,backend)
        assert stats["second"]["temperature"]["light_only_cells"]==2
        assert raw==render(fixed,backend)[0]==render(reverse(moving),backend)[0]
    folder=work/"paired-range"
    args=["sequence",save(moving),"--backend","metal","--output",folder,"--format","raw","--seed","42",
          "--spp","8","--depth","4","--roulette","5","--aovs","none"]
    command(*args,"--limit","1")
    changed=deepcopy(moving)
    changed["medium"]["extinction"]=.25
    save(changed)
    command(*args,"--resume",fail=True)
    save(moving)
    command(*args,"--resume")
    for t in range(3):
        pose=json.loads(command("evaluate",save(moving),"--time",str(t)))
        assert render(pose,"metal")[0]==(folder/f"frame-{t}/frame.rgba").read_bytes()
    print("Moving independent heat, nested bake, range resume and changed bank rejection PASS")


def distant_probe(render,reverse):
    # Expose exactly 2^-14 m of the upper half cell beyond a clear cutout.
    # At 2048 m the two near faces round to the same world-ray distance.
    delta=2**-14
    clear=dict(center=[0,0,-delta/2],size=[1,1,1-delta],extinction=0,albedo=0,g=0)
    grid=dict(center=[0]*3,size=[1]*3,extinction=8192,albedo=0,g=0,
              density=dict(profile="custom",resolution=[1,1,2],values=[0,1]),overlap="second",second=clear)
    worst=0.
    for distance in (2.,2048.,4096.):
        for shadow in (False,True):
            z=-distance if shadow else -1.
            camera=dict(eye=[0,0,z+.5 if shadow else distance],forward=[0,0,-1],
                        right=[1e-5,0,0],up=[0,1e-5,0])
            doc=dict(version=1,width=8,height=8,camera=camera,medium=grid,
                     meshes=[dict(vertices=[[-5,-5,z],[5,-5,z],[0,5,z]],indices=[0,1,2])],
                     materials=[dict(kind="diffuse",color=[.5]*3)],
                     instances=[dict(mesh=0,material=0,mask=255 if shadow else 0)])
            if shadow:
                doc["light"]=dict(kind="point",center=[0,0,.625],intensity=[2*math.pi*(.625-z)**2]*3)
            else:
                doc["environment"]=dict(width=1,height=1,pixels=[[1]*3])
            for backend in ("cpu","metal"):
                film,_=render(doc,backend)
                assert film==render(reverse(doc),backend)[0]
                error=max(abs(x-math.exp(-.5)) for i,x in enumerate(array("f",film)) if i%4!=3)
                assert error<2e-6,(distance,shadow,backend,error)
                worst=max(worst,error)
    print("Distant priority, finite shadow and both orders PASS",worst)
