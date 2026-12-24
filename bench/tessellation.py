"""Compare adaptive displacement against continuous depth and dense oblique RGB."""
from array import array
import copy
import json
import math
from pathlib import Path
import re
from statistics import median
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"fixtures"))
from relief import scene, depth_scene, reference_depths, grid

work=Path(tempfile.mkdtemp(prefix="tessellation-",dir=ROOT/"build"))
print(work,flush=True)
panel=work/"panel.mote"
panel.write_text(json.dumps(scene()))
model=json.loads(subprocess.check_output([ROOT/"build/pbr/env/bin/python",ROOT/"tools/materialx_io.py","apply",
                                          ROOT/"fixtures/relief.mtlx","--scene",panel,"--index","1"]))
material=model["materials"][1]


def relative(data,reference):
    a,b=array("f",data),array("f",reference)
    assert len(a)==len(b)
    return math.sqrt(math.fsum((x-y)**2 for i,(x,y) in enumerate(zip(a,b)) if i%4!=3)/
                     math.fsum(y*y for i,y in enumerate(b) if i%4!=3))


def render(name,doc,backend="metal",spp=1,preview=False):
    dest=work/name
    source=work/(name+".mote")
    source.write_text(json.dumps(doc,separators=(",",":")))
    log=subprocess.check_output([ROOT/"build/mote-render","render",source,"--backend",backend,"--spp",str(spp),
                                 "--seed","42","--format","all" if preview else "raw","--aovs","geometry",
                                 "--output",dest],text=True)
    (work/(name+".log")).write_text(log)
    info=json.loads((dest/"result.json").read_bytes())
    stats=info["refinement_stats"]
    assert stats["displaced_instances"]==1
    def command(prefix):
        return sum(map(float,re.findall(prefix+r"([.0-9]+) ms",log)))
    offset=command(r"Metal displacement corners=\d+ GPU=")
    build=command("build wall=")
    trace=command(r"Mote Metal samples=.*?command=")
    if backend=="metal":
        assert min(offset,build,trace)>0
    times=[stats["tessellate_ms"],stats["displace_ms"],stats["prepare_ms"],offset,build,trace,info["render_ms"]]
    return (dest/"frame.rgba").read_bytes(),(dest/"frame.geom").read_bytes(),stats,times


def adaptive(minimum,error=0,pixels=0):
    return dict(strategy="adaptive",levels=7,min_levels=minimum,target_displacement_error=error,
                target_edge_pixels=pixels,max_displacement=.1)


def count(stats):
    return tuple(stats[k] for k in ("triangles","transition_faces","capped_edges","probe_points"))


print("Axial 97 x 97, 1 spp. Median of three. Controls, triangles, transitions, capped, samples, "
      "RMS/max mm, tessellate, displace, prepare, offset GPU, AS wall, paths GPU, Metal render, CPU render ms")
truth=list(reference_depths(97))
for level,error in [(6,0),(7,0),(7,.008),(7,.002),(7,.001),(9,.003),(9,.002),(9,.001)]:
    doc=depth_scene(material,97,level)
    if error:
        doc["meshes"][0]["refinement"]=adaptive(4-max(0,level-7),error)
    rows=[]
    ties=0
    for trial in range(3):
        name=f"axial-{level}-{int(error*1000)}-{trial}"
        beauty,geom,stats,times=render(name,doc)
        _,geometry,other,cost=render(name+"-cpu",doc,"cpu")
        assert count(other)==count(stats)
        z=array("f",geom)[::8]
        ids=array("I",geom)
        if trial:
            # Symmetry puts many centre rays on exact shared edges. Require
            # equal coverage and depth, count changes of the incident face.
            assert last==beauty and max(abs(x-y) for x,y in zip(first_z,z))<1e-5
            assert all(first_ids[k::8]==ids[k::8] for k in (4,5,7))
            ties+=sum(x!=y for x,y in zip(first_ids[6::8],ids[6::8]))
        else:
            last,first_z,first_ids=beauty,z,ids
        assert len(z)==len(truth) and min(z)>4.91999 and max(z)<5.08001
        assert max(abs(x-y) for x,y in zip(z,array("f",geometry)[::8]))<1e-5
        residual=[abs(x-y)*1000 for x,y in zip(z,truth)]
        rms=math.sqrt(math.fsum(x*x for x in residual)/len(z))
        rows.append([rms,max(residual),*times,cost[-1]])
    print(level,error,*count(stats),*[f"{median(row):.5f}" for row in zip(*rows)],"face changes",ties,flush=True)


def oblique(scale,mode):
    doc=copy.deepcopy(model)
    doc.update(width=144,height=96)
    camera=doc["camera"]
    camera["eye"]=[(x-a)*scale+a for x,a in zip(camera["eye"],[0,.18,0])]
    panel=doc["meshes"][1]
    if mode=="dense":
        uv,ix=grid(9)
        panel.update(vertices=[[2.96*(u-.5),0,2.96*(.5-v)] for u,v in uv],indices=ix,
                     uv_sets=[dict(name="st",values=uv,indices=ix)])
    elif mode=="pixels":
        panel["refinement"]=adaptive(3,pixels=2)
    elif mode=="combined":
        panel["refinement"]=adaptive(4,.002,2)
    return doc


print("Oblique 144 x 96, 32 spp. Distance, mode, triangles, transitions, capped, samples, "
      "linear RGB L2 vs dense, vs CPU, tessellate, displace, prepare, offset GPU, AS wall, paths GPU, render ms")
saved={}
for step,scale in enumerate([1.,1.25,1.5,2.,1.]):
    for mode in ("dense","uniform","pixels","combined"):
        doc=oblique(scale,mode)
        name=f"move-{step}-{mode}"
        rgb,geom,stats,times=render(name,doc,spp=32)
        if not step:
            saved[mode]=(rgb,geom)
        if step==4:
            assert saved[mode]==(rgb,geom)
        if mode=="dense":
            reference=rgb
            assert stats["triangles"]==524290
            continue
        cpu,_,other,_=render(name+"-cpu",doc,"cpu",32)
        err=relative(rgb,cpu)
        assert count(other)==count(stats) and err<.01,err
        print(scale,mode,*count(stats),f"{relative(rgb,reference):.7g}",f"{err:.7g}",
              *[f"{x:.4f}" for x in times],flush=True)
print("Camera return exact across all four modes PASS",flush=True)

doc=oblique(1.,"combined")
doc.update(width=480,height=320)
first,geom,stats,times=render("preview",doc,spp=512,preview=True)
again,repeat,_,_=render("repeat",doc,spp=512)
assert (first,geom)==(again,repeat)
print("480 x 320, 512 spp exact replay",stats,times,flush=True)
