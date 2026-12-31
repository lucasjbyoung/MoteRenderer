"""One static grid and an independent uniform bank, in either authored order."""
from array import array
from copy import deepcopy
import math

from convex_fog import TETRA
from fog_overlap import reference


def scaled(m, rho):
    return dict(m, extinction=m["extinction"]*rho, **{
        name:[rho*x for x in m.get(name,[0]*3)] for name in ("absorption","scattering","emission")})


def test(scene, render, reverse, command, save):
    grid = {k:v for k,v in scene["medium"].items() if k!="second"}
    field = dict(profile="custom", resolution=[1,1,4], values=[0,1.5,.25,2])
    grid["density"] = field
    bank = dict(scene["medium"]["second"], center=grid["center"], size=[1,1,.75])
    def pair(a,b,rule="add"):
        return dict(scene, medium=dict(a,second=b,overlap=rule))
    doc=pair(grid,bank)
    for bad in (pair(dict(grid,boundary=TETRA),bank),pair(grid,dict(bank,temperature=dict(kelvin=1500))),
                pair(grid,dict(bank,density=field,boundary=TETRA)),pair(grid,bank,"separate"),
                dict(doc,animation=dict(start=1,end=3,tracks=[],density=dict(keys=[dict(time=1,values=[0])])))):
        command("validate",save(bad),fail=True)

    def verify(name,doc,layers,mask=0,phase=False):
        if callable(layers):
            # Sloping planes change the chord even in a narrow camera bundle.
            # Bound box-filtered samples with independent pixel-corner rays.
            bounds=[]
            for j in range(8):
                for i in range(8):
                    corners=[]
                    for x in (i,i+1):
                        for y in (j,j+1):
                            dx=(x/4-1)*1e-5
                            dy=(1-y/4)*1e-5
                            ds=math.sqrt(1+dx*dx+dy*dy)
                            corners.append(reference([(t*ds,*m) for t,*m in layers(dx,dy)]))
                    bounds.extend((min(c),max(c)) for c in zip(*corners))
        else:
            target=reference(layers,0 if phase else 1,phase)
            bounds=[(x,x) for x in target]*(1 if phase else 64)
        worst=0
        for backend in ("cpu","metal"):
            films=[]
            for storage in ("dense","sparse"):
                candidate=deepcopy(doc)
                candidate["medium"]["density"]["storage"]=storage
                count,depth=(256,1) if phase else (8,4)
                raw,stats=render(candidate,backend,count,depth)
                assert stats["eye_region"]==mask and stats["density"]["layout"]==storage
                swapped,report=render(reverse(candidate),backend,count,depth)
                assert raw==swapped and report["second"]["density"]==stats["density"]
                assert report["eye_region"]==((mask&1)*2+mask//2)
                assert report["overlap"]=={"first":"second","second":"first"}.get(stats["overlap"],stats["overlap"])
                films.append(raw)
            assert films[0]==films[1], (name,backend)
            values=array("f",films[0])
            assert all(map(math.isfinite,values))
            if phase:
                values=[sum(values[k::4])/(len(values)//4) for k in range(3)]
            rgb=[x for i,x in enumerate(values) if i%4!=3]
            error=max(max(lo-x,x-hi,0) for x,(lo,hi) in zip(rgb,bounds,strict=True))
            assert error < (.006 if phase else 2e-6), (name,backend,bounds[:3],values[:4],error)
            worst=max(worst,error)
        print("Grid bank",name,"worst absolute RGB error",format(worst,".5g"))

    # Along -Z, the box enters midway through cell 4 and exits midway
    # through cell 1. The uniform source also shines through the empty cell.
    def layers(a,b,rule):
        def mix(rho):
            if rule=="first": return (scaled(a,rho),)
            if rule=="second": return (b,)
            return (scaled(a,rho),b)
        return [(.125,scaled(a,2)),(.125,*mix(2)),(.25,*mix(.25)),
                (.25,*mix(1.5)),(.125,*mix(0)),(.125,scaled(a,0))]

    for mode in ("add","first","second"):
        rays=layers(grid,bank,mode)
        verify(mode,pair(grid,bank,mode),rays)
        # The eye is in a zero cell. A winning empty cell still excludes the bank.
        inside=dict(pair(grid,bank,mode),camera=dict(scene["camera"],eye=[.25,.125,.1875]))
        verify("empty eye "+mode,inside,[(.0625,*rays[-2][1:]),rays[-1]],0 if mode=="first" else 2)
        a=dict(grid,albedo=.55,g=.45,scattering=[.3,.12,0],emission=[0]*3)
        b=dict(bank,g=-.25,scattering=[0,.2,.4],emission=[0]*3)
        lit=dict(pair(a,b,mode),width=48,height=48,
                 light=dict(kind="sun",direction=[0,0,1],irradiance=[4*math.pi]*3))
        lit.pop("environment")
        verify("HG "+mode,lit,layers(a,b,mode),phase=True)

    empty=dict(grid,density=dict(field,values=[0]*4))
    verify("empty grid",pair(empty,bank),[(.75,bank)])
    gap=dict(bank,center=[.5,.5,-1])
    verify("gap",pair(grid,gap,"separate"),[(1,scaled(grid,.9375)),(.75,gap)])
    # The local Z chord runs through four equal layers at 45 degrees.
    oblique=dict(grid,center=[.25,.125,.5],rotation=[0,45,0],size=[2,1,1])
    broad=dict(bank,size=[2,2,2])
    def rotated(dx,dy):
        enter=(1.5-math.sqrt(.5))/(1-dx)
        length=math.sqrt(2)/(1-dx)
        return ([(enter-.5,broad)] + [(length/4,scaled(grid,rho),broad) for rho in [2,.25,1.5,0]]
                + [(2.5-enter-length,broad)])
    verify("oblique",pair(oblique,broad),rotated)
    wedge=dict(bank,boundary=TETRA,size=[1]*3)
    def sloped(dx,dy):
        enter=1.375/(1-dx-dy)
        return [(.25,scaled(grid,2)),(enter-1.25,scaled(grid,.25)),
                (1.5-enter,scaled(grid,.25),wedge),(.25,scaled(grid,1.5),wedge),(.25,wedge)]
    verify("convex",pair(grid,wedge),sloped)

    # A scattered field spans empty tiles, tied crossings and a partial
    # edge tile. Exercise both emission and scattering across multiple bounces.
    values=[(1.5 if (x+y+z)%4==0 and (z<4 or z>15) else 0)
            for z in range(19) for y in range(9) for x in range(6)]
    mixed=pair(dict(a,density=dict(field,resolution=[6,9,19],values=values),
                    emission=[.1,.2,.3],rotation=[15,-23,7]),dict(b,emission=[0,.1,.3]))
    mixed["camera"]=dict(scene["camera"],eye=[.5,.5,2],right=[.2,0,0],up=[0,.25,0])
    mixed.update(width=40,height=32)
    for backend in ("cpu","metal"):
        films=[]
        for storage in ("sparse","dense"):
            mixed["medium"]["density"]["storage"]=storage
            raw,stats=render(mixed,backend,32,4)
            assert stats["density"]["active_tiles"]<stats["density"]["tile_count"]
            assert raw==render(reverse(mixed),backend,32,4)[0]
            films.append(raw)
        assert films[0]==films[1],backend
    print("Grid bank oblique multi-bounce dense, sparse and swap replay PASS")
