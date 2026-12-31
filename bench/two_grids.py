"""Two-grid transport reference. Compare two live fields and a single equivalent lattice."""
from array import array
from dataclasses import dataclass
from itertools import product
import json
import math
from pathlib import Path
from random import Random
import subprocess
from tempfile import TemporaryDirectory

from fog_grid_pair import CLI, ROOT, RGB, box, probe


@dataclass(frozen=True)
class Field:
    center: tuple
    size: tuple
    shape: tuple
    values: tuple
    yaw: float = 0.

    def ray(self, origin, direction):
        # Inverse world Y rotation, then map the box to cell coordinates.
        c, s = math.cos(self.yaw), math.sin(self.yaw)
        def local(p):
            x, y, z = p
            return tuple(q*n/w for q,n,w in zip((c*x-s*z,y,s*x+c*z),self.shape,self.size))
        eye = local(tuple(x-y for x,y in zip(origin,self.center)))
        return tuple(q+n/2 for q,n in zip(eye,self.shape)), local(direction)

    def at(self, index):
        x,y,z = index
        return self.values[x+self.shape[0]*(y+self.shape[1]*z)]


def planes(fields, ray, end):
    """Collect all plane crossings and classify the open intervals by midpoint."""
    cuts = {0.,end}
    local = [f.ray(*ray) for f in fields]
    for f,(eye,d) in zip(fields,local):
        for x,v,n in zip(eye,d,f.shape):
            if v:
                cuts.update(t for j in range(n+1) if 0 < (t := (j-x)/v) < end)
    edges = sorted(cuts)
    for lo,hi in zip(edges,edges[1:]):
        row = []
        for f,(eye,d) in zip(fields,local):
            cell = [math.floor(x+v*((lo+hi)/2)) for x,v in zip(eye,d)]
            row.append(f.at(cell) if all(0<=i<n for i,n in zip(cell,f.shape)) else None)
        yield hi-lo,row


def clipped(fields, ray, end):
    """Independent slow check. Clip the ray against each voxel, then sweep events."""
    events = {}
    for slot,f in enumerate(fields):
        eye,d = f.ray(*ray)
        for ijk in product(*(range(n) for n in f.shape)):
            lo,hi = 0.,end
            for x,v,i in zip(eye,d,ijk):
                if v:
                    a,b = sorted(((i-x)/v,(i+1-x)/v))
                    lo,hi = max(lo,a),min(hi,b)
                elif not i <= x < i+1:
                    hi = 0.
                if hi<=lo:
                    break
            if hi>lo:
                events.setdefault(lo,[]).append((1,slot,f.at(ijk)))
                events.setdefault(hi,[]).append((0,slot,None))
    active = [None,None]
    prev = 0.
    for t,updates in sorted(events.items()):
        yield t-prev,tuple(active)
        for _,slot,rho in sorted(updates):  # Leave before entering at a shared face.
            active[slot] = rho
        prev = t


def cells(field, ray, end):
    """Traverse one grid in ray order with three face indices."""
    eye,d = field.ray(*ray)
    lo,hi = 0.,end
    for x,v,n in zip(eye,d,field.shape):
        if v:
            a,b = sorted((-x/v,(n-x)/v))
            lo,hi = max(lo,a),min(hi,b)
        elif not 0<=x<n:
            return
    if hi<=lo:
        return
    step = [1 if v>0 else -1 for v in d]
    index = []
    for x,v,n in zip(eye,d,field.shape):
        start = x+v*lo
        i = math.floor(start) if v>=0 else math.ceil(start)-1
        index.append(max(0,min(n-1,i)))
    def crossing(k):
        if not d[k]:
            return math.inf
        face = index[k]+int(step[k]>0)
        return (face-eye[k])/d[k]
    faces = [crossing(k) for k in range(3)]
    for _ in range(sum(field.shape)):
        t = min(hi,*faces)
        if t>lo:
            yield lo,t,field.at(index)
        if t>=hi:
            return
        for k in range(3):
            if faces[k]==t:
                index[k] += step[k]
                faces[k] = crossing(k)
        lo = max(t,lo)
    raise AssertionError("Exceeded traversal budget")


def merged(fields, ray, end):
    """Only one interval per field is live. A gap is distinct from a zero cell."""
    streams = [cells(field,ray,end) for field in fields]
    active = [next(stream,None) for stream in streams]
    t = 0.
    while any(active):
        stop = min(span[0] if span[0]>t else span[1] for span in active if span)
        row = [span[2] if span and span[0]<=t else None for span in active]
        if row != [None,None]:
            yield stop-t,row
        for i,span in enumerate(active):
            if span and span[1]==stop:
                active[i] = next(streams[i],None)
        t = stop


def select(row,rule):
    a,b = row
    if a is not None and b is not None:
        if rule=="first":
            b = None
        elif rule=="second":
            a = None
    return a or 0.,b or 0.


def integrate(spans, rule):
    # Different spectra and source rates prevent a column-only solution.
    tau = glow = 0.
    for length,row in spans:
        a,b = select(row,rule)
        rate = .5*a + 1.25*b
        if rate:
            glow += math.exp(-tau)*(.4*a+.1*b)*(-math.expm1(-rate*length))/rate
            tau += rate*length
    return glow + math.exp(-tau)


def check_rays():
    rng = Random(610)
    worst = count = 0
    for yaw,shift in [(0.,0.), (0.,2**-20), (.52,.13), (-.89,-.27)]:
        fields = [Field((x,0,0),(2.,2.,2.),(4,3,5),
                        tuple(rng.choice([0.,0.,.5,1.,2.]) for _ in range(60)),angle)
                  for x,angle in [(0.,0.),(shift,yaw)]]
        rays = [((0,0,2),(0,0,-1),4.), ((-2,0,0),(1,0,0),4.), ((0,0,0),(0,1,0),.75)]
        for _ in range(125):
            v = [rng.uniform(-1,1) for _ in range(3)]
            rays.append((tuple(rng.uniform(-1.4,1.4) for _ in v),
                         tuple(x/math.hypot(*v) for x in v),rng.uniform(.2,4)))
        for origin,direction,end in rays:
            fast,slow,stream = (list(method(fields,(origin,direction),end))
                                for method in (planes,clipped,merged))
            for rule in ("add","first","second"):
                expected = integrate(slow,rule)
                error = max(abs(integrate(rows,rule)-expected) for rows in (fast,stream))
                assert error<1e-12,(origin,direction,rule,error)
                count += 1
                worst = max(worst,error)
    print(count,"ordered integrals, largest difference",worst)


def capacity():
    # Both fields cross every internal plane. Stagger origins by fractions
    # of a cell so all 378 crossings and all four endpoints are distinct.
    values = (1.,)*(64**3)
    a = Field((0.,0.,0.),(64.,)*3,(64,)*3,values)
    b = Field((.1875,.3125,.4375),a.size,a.shape,values)
    v = (1/math.sqrt(3),)*3
    ray = ((-40.,-40.0625,-40.125),v)
    for fields,r,n in [((a,a),((-40.,)*3,v),64),((a,b),ray,381),
                       ((b,a),((40.,39.9375,39.875),tuple(-q for q in v)),381)]:
        spans = list(merged(fields,r,160.))
        assert len(spans)==n and all(dt>0 for dt,_ in spans)
        ref = list(planes(fields,r,160.))
        for mode in ("add","first","second"):
            assert abs(integrate(spans,mode)-integrate(ref,mode))<1e-12
        print(n,"positive spans")


def full_fields(folder):
    """Exercise all 381 intervals in the shipping walkers, including packed thermal data."""
    fields=[Field(c,(64.,)*3,(64,)*3,(1.,)*(64**3)) for c in [(0.,)*3,(.1875,.3125,.4375)]]
    def box64(f,rate,source,thermal):
        data=dict(center=f.center,size=f.size,extinction=rate,albedo=0,g=0,
                  density=dict(profile="custom",resolution=f.shape,values=f.values,storage="dense"))
        if thermal:
            data["temperature"]=dict(kelvin=2000,strength=1,weighting="independent",
                                      colour_ramp=[dict(kelvin=k,rgb=[source]*3) for k in (1000,3000)])
        else:
            data["emission"]=[source]*3
        return data
    for sign in [1,-1]:
        z=-40*sign
        eye=(z,z-.0625,z-.125)
        v=(sign/math.sqrt(3),)*3
        chords=list(merged(fields,(eye,v),160.))
        assert len(chords)==381
        # Rate and source are each 1/128 of the reference coefficients.
        truth=integrate([(ds/128,row) for ds,row in chords],"add")
        scene,_=probe("through")
        scene["camera"]=dict(eye=eye,forward=v,right=[sign*1.e-6,-sign*1.e-6,0],
                            up=[-5.e-7,-5.e-7,1.e-6])
        for thermal in (False,True):
            a=box64(fields[0],.5/128,.4/128,thermal)
            b=box64(fields[1],1.25/128,.1/128,thermal)
            size=2*64**3*4*(4 if thermal else 1)
            for backend in ("cpu","metal"):
                original=None
                for order,(first,last) in enumerate(((a,b),(b,a))):
                    src=folder/"max.mote"
                    src.write_text(json.dumps(dict(scene,medium=dict(first,second=last,overlap="add"))))
                    out=folder/f"max-{sign}-{thermal}-{backend}-{order}"
                    subprocess.run([CLI,"render",src,"--format","raw","--backend",backend,"--spp","8",
                                    "--seed","42","--depth","4","--aovs","none","--output",out],
                                   check=True,stdout=subprocess.DEVNULL)
                    stats=json.loads((out/"result.json").read_bytes())["medium_stats"]
                    assert sum(m["density"]["render_bytes"] for m in (stats,stats["second"]))==size
                    raw=(out/"frame.rgba").read_bytes()
                    if original is not None:
                        assert raw==original
                    original=raw
                    values=array("f",raw)
                    assert all(map(math.isfinite,values))
                    error=max(abs(x-truth) for i,x in enumerate(values) if i%4!=3)
                    assert error<1e-5,(backend,sign,error,truth,values[:4])
                print("381 spans",sign,backend,size,"bytes error",error)


def check_films(folder):
    # Both fields have proportional extinction and no scattering. Their
    # independent Z faces fall on a common 1/16 m lattice in this case only.
    fields = [Field((0,0,.5),(1,1,1),(1,1,8),(0,1,0,0,.5,2,0,1)),
              Field((0,0,.3125),(1,1,.75),(1,1,4),(1,0,.25,2))]
    for rule in ("add","first","second"):
        values = []
        for j in range(-1,16):
            a = fields[0].values[j//2] if j>=0 else None
            b = fields[1].values[(j+1)//3] if j<11 else None
            values.append(sum(select((a,b),rule)))
        for case in ("through","inside","shadow","glass"):
            scene,spans = probe(case)
            depth = math.fsum(length*sum(select(row,rule)) for lo,hi in spans
                              for length,row in clipped(fields,((0,0,hi),(0,0,-1)),hi-lo))
            target = [math.exp(-rate*depth) for rate in RGB]
            for backend in ("cpu","metal"):
                films = []
                def record(f,storage):
                    return dict(box(f.center[2]-f.size[2]/2,f.center[2]+f.size[2]/2),
                                density=dict(profile="custom",resolution=f.shape,values=f.values,storage=storage))
                worst=0
                for storage in ("dense","sparse"):
                    flat=dict(box(-1/16,1),density=dict(profile="custom",
                              resolution=[1,1,17],values=values,storage=storage))
                    a,b=[record(f,storage) for f in fields]
                    for layout,medium in (("flat",flat),("live",dict(a,second=b,overlap=rule))):
                        src = folder/"equivalent.mote"
                        src.write_text(json.dumps(dict(scene,medium=medium)))
                        out = folder/f"{rule}-{case}-{backend}-{storage}-{layout}"
                        log=subprocess.check_output([CLI,"render",src,"--format","raw","--backend",backend,
                                        "--spp","8","--seed","42","--depth","4","--roulette","5",
                                        "--output",out])
                        if backend=="metal" and layout=="live":
                            assert b"Metal two grids words=" in log
                        films.append((out/"frame.rgba").read_bytes())
                        raw = array("f",films[-1])
                        assert len(raw)==8*8*4 and all(map(math.isfinite,raw))
                        err = max(abs(x-target[i%4]) for i,x in enumerate(raw) if i%4!=3)
                        assert err < (1e-5 if case=="glass" else 2e-6),(out.name,err)
                        worst=max(worst,err)
                assert films[:2]==films[2:]
                print(rule,case,backend,worst)


if __name__=="__main__":
    check_rays()
    capacity()
    with TemporaryDirectory(dir=ROOT/"build") as tmp:
        check_films(Path(tmp))
        full_fields(Path(tmp))
