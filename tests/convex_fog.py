"""Analytic camera, glass and shadow paths through an invisible tetrahedron."""
from array import array
from copy import deepcopy
import json
import math
from pathlib import Path
from statistics import median
import subprocess
import sys

from mcp_client import Client

ROOT = Path(__file__).resolve().parents[1]
TETRA = dict(vertices=[[0,0,0],[1,0,0],[0,1,0],[0,0,1]],
             indices=[0,2,1, 0,1,3, 0,3,2, 1,2,3])


def test(work,command):
    # Dyadic coordinates preserve the reference chord after a large translation.
    scene = dict(version=1,width=8,height=8,
                 camera=dict(eye=[.25,.125,2],forward=[0,0,-1],right=[1e-5,0,0],up=[0,1e-5,0]),
                 meshes=[dict(vertices=[[-4,-4,-1],[4,-4,-1],[0,4,-1]],indices=[0,1,2])],
                 materials=[dict(kind="diffuse",color=[.5]*3)],
                 instances=[dict(mesh=0,material=0,mask=0)],
                 environment=dict(width=1,height=1,pixels=[[1,1,1]]),
                 medium=dict(center=[.5]*3,size=[1]*3,extinction=1.7,albedo=0,g=0,boundary=TETRA))
    path=work/"hull.mote"
    def save(doc):
        path.write_text(json.dumps(doc))
        return path
    def render(name,backend,doc):
        out=work/("hull-"+name+"-"+backend)
        log=command("render",save(doc),"--backend",backend,"--format","raw","--spp","8",
                    "--depth","4","--roulette","5","--seed","42","--output",out)
        if backend=="metal":
            assert f"Metal convex fog triangles={len(doc['medium']['boundary']['indices'])//3}" in log
        return (out/"frame.rgba").read_bytes(),json.loads((out/"result.json").read_bytes())["medium_stats"]
    def probe(name,doc,length,inside=False):
        medium=doc["medium"]
        def reference(a,j):
            t=medium["extinction"]+a
            return math.exp(-length*t)+j*(-math.expm1(-length*t)/t if t else length)
        rgb=[reference(a,j) for a,j in zip(medium.get("absorption",[0]*3),medium.get("emission",[0]*3))]
        films=[]
        for backend in ("cpu","metal"):
            raw,stats=render(name,backend,doc)
            assert stats["shape"]=="convex_mesh" and stats["eye_in_fog"]==inside
            assert stats["density"]["eye_density"]==int(inside)
            assert stats["boundary"]==dict(vertices=4,triangles=4,mirror=medium["boundary"].get("mirror","none"))
            film=array("f",raw)
            assert len(film)==8*8*4 and all(math.isfinite(x) for x in film)
            # Compare the centre of the narrow pixel bundle. At the oblique
            # face a 1e-5 radian half angle moves the chord by up to 4e-5 m.
            errors=[abs(x-rgb[i%4]) for i,x in enumerate(film) if i%4!=3]
            assert median(errors)<2e-5 and max(errors)<1e-4,(name,backend,median(errors),max(errors))
            films.append(film)
        delta=max(abs(x-y) for x,y in zip(*films))
        assert delta<2e-6,(name,delta)
        print(f"Convex fog {name} {length:g} m, median error {median(errors):.3g}, CPU/Metal {delta:.3g}")

    probe("through",scene,.625)
    for name,z,near,x,length,inside in (("inside",.375,0,.25,.375,True),("clip",2,1.75,.25,.25,False),
            ("outside",.5,0,.75,.125,False),("grazing",2,0,.875-2**-12,2**-12,False),
            ("miss",2,0,.875+2**-12,0,False)):
        d=deepcopy(scene)
        d["camera"]["eye"]=[x,.125,z]
        if near:
            d["camera"]["near_clip"]=near
        probe(name,d,length,inside)
    d=deepcopy(scene)
    d["medium"].update(size=[1,2,3],center=[16384,-4096,8192],rotation=[0,90,0],boundary=dict(TETRA,mirror="x"))
    d["camera"].update(eye=[16387,-4096.75,8191.75],forward=[-1,0,0],right=[0,0,-1e-5])
    probe("reflected",d,.625*3)
    d=deepcopy(scene)
    d["medium"].update(extinction=0,absorption=[0,.1,.6],emission=[.2,.1,.05])
    probe("rgb",d,.625)
    # A point INSIDE the hull. Extending the shadow beyond the light would
    # incorrectly integrate a further 0.25 m beyond this endpoint.
    d=deepcopy(scene)
    del d["environment"]
    d["instances"][0]["mask"]=255
    d["camera"]["eye"][2]=-.5
    d["light"]=dict(kind="point",center=[.25,.125,.375],intensity=[2*math.pi*1.375**2]*3)
    probe("short-shadow",d,.375)
    # Normal-incidence smooth glass. Opposite eta factors cancel on
    # transmission. The fixed sample set misses the tiny Fresnel branch.
    d=deepcopy(scene)
    d.update(meshes=[dict(primitive="sphere")],materials=[dict(kind="dielectric",color=[1]*3,ior=1.01)],
             instances=[dict(mesh=0,material=0,transform=[[.125,0,0],[0,.125,0],[0,0,.125],[.25,.125,.3125]])])
    probe("glass",d,.625-.25)

    if "openpbr=1" in command("info"):
        d=deepcopy(scene)
        d["instances"][0]["mask"]=255
        d["materials"]=[dict(kind="open_pbr_surface",inputs=dict(base_weight=0,specular_weight=0,
                        emission_color=[1,1,1],emission_luminance=1))]
        del d["environment"]
        probe("layered",d,.625)

    # A 32-sided bipyramid fills the last legal slot. Its equatorial ring
    # and both poles have distinct shared vertices. Exercise the final
    # plane in the live shader with a ray halfway to the last edge.
    ring=[[.5+.5*math.cos(i*math.pi/16),.5+.5*math.sin(i*math.pi/16),.5] for i in range(32)]
    faces=[]
    for i in range(32):
        j=(i+1)%32
        faces.extend([i,j,32,j,i,33])
    d=deepcopy(scene)
    d["medium"]["boundary"]=dict(vertices=ring+[[.5,.5,1],[.5,.5,0]],indices=faces)
    d["camera"]["eye"]=[.25+.25*(ring[-1][i]+ring[0][i]) for i in (0,1)]+[2]
    for backend in ("cpu","metal"):
        raw,stats=render("limit",backend,d)
        assert stats["boundary"]["triangles"]==64
        # The midpoint of the last edge scales the full height by half.
        assert all(abs(v-math.exp(-1.7*.5))<1e-4 for v in array("f",raw)[::4])

    def invalid(**fields):
        command("validate",save(dict(scene,medium=dict(scene["medium"],**fields))),fail=True)
    for b in (dict(TETRA,indices=TETRA["indices"][:-3]),dict(TETRA,indices=TETRA["indices"][::-1]),
              dict(TETRA,indices=[4]+TETRA["indices"][1:]),dict(TETRA,vertices=TETRA["vertices"]+[[0,0,0]]),
              dict(TETRA,vertices=TETRA["vertices"][:3]+[[.2,.2,0]]),dict(TETRA,mirror="XY"),
              dict(TETRA,indices=TETRA["indices"]*17),dict(TETRA,vertices=[[0,0,-.1]]*4),
              # Replace the sloping face with three triangles dented into the tetrahedron.
              dict(vertices=TETRA["vertices"]+[[.25]*3],indices=TETRA["indices"][:9]+[1,2,4,2,3,4,3,1,4])):
        invalid(boundary=b)
    invalid(density=dict(profile="wisps"))
    command("validate",save(dict(scene,medium=dict(extinction=1,albedo=0,g=0,boundary=TETRA))),fail=True)
    save(scene)
    with subprocess.Popen([sys.executable,ROOT/"tools/mote_mcp.py","--scene",path],
                          cwd=work,text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        try:
            c=Client(proc)
            c.send("initialize",dict(protocolVersion="2025-11-25",capabilities={},clientInfo=dict(name="fog",version="1")))
            c.send("notifications/initialized",notify=True)
            def call(tool,**args):
                return c.call(tool,scene="hull",**args)
            spec=c.call("describe",section="snapshot")["snapshot"]
            assert spec==json.loads(command("schema"))["snapshot"]
            fields=spec["properties"]["medium"]["properties"]["boundary"]["properties"]
            base="/medium/boundary"
            assert call("inspect",path=base,view="resolved")["value"]==dict(TETRA,mirror="none")
            assert fields["mirror"]["default"]=="none"
            path.unlink()
            for key,value in (("mirror","bad"),("indices",[0,1,2]),("vertices/1/0",2)):
                call("edit",changes=[dict(op="add" if key=="mirror" else "replace",
                                          path=base+"/"+key,value=value)],error=True)
            rev=call("edit",changes=[dict(op="add",path=base+"/mirror",value="x")])["revision"]
            assert rev==1 and call("inspect",path=base,revision=rev)["value"]==dict(TETRA,mirror="x")
            for backend in ("cpu","metal"):
                films=[]
                for r in (0,rev):
                    frozen=json.loads(c.snapshot("hull",r))
                    direct,stats=render(f"copy-{r}",backend,frozen)
                    assert call("validate",revision=r)["medium_stats"]==stats
                    job=call("render",revision=r,backend=backend,spp=8,seed=42,depth=4,roulette=5,format="raw")["job"]
                    assert c.wait(job)["medium_stats"]==stats
                    films.append(c.read(job,"rgba"))
                    assert films[-1]==direct
                assert films[0]!=films[1]
        finally:
            proc.stdin.close()
            assert proc.wait(timeout=10)==0
    print("Convex fog rejection, mirror, frozen CLI and MCP replay PASS")
