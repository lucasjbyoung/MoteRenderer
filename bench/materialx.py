"""Offline SDK and native audit. Render only image-free materials on request."""
import argparse
from array import array
from collections import Counter
import json
import math
from pathlib import Path
import re
from statistics import median
import subprocess
import sys
import tempfile
import time

from openpbr import reviewed_files

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
from materialx_io import read_library,translate,CLI


def render_cases(cases,folder):
    # Independent import over stdio. No shared material snapshot with the CLI.
    sys.path.insert(0,str(ROOT/"tests"))
    from mcp_client import Client
    options=dict(width=40,height=30,spp=64,seed=42)
    base=json.loads((ROOT/"fixtures/studio.mote").read_text())
    base.update(environment=dict(width=2,height=1,pixels=[[.1,.32,.93],[.61,.2,.1]]))
    path=folder/"studio.mote"
    path.write_text(json.dumps(base))
    errors,commands,cpu_times=[],[],[]
    with subprocess.Popen([sys.executable,ROOT/"tools/mote_mcp.py","--scene",path],
                          cwd=folder,text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as server:
        try:
            c=Client(server)
            c.send("initialize",dict(protocolVersion="2025-11-25",capabilities={},
                                     clientInfo=dict(name="material-audit",version="1")))
            c.send("notifications/initialized",notify=True)
            for number,(name,xml,material) in enumerate(cases):
                base["materials"][1]=material
                current=folder/"cli.mote"
                current.write_text(json.dumps(base))
                films=[]
                for backend in ("cpu","metal"):
                    dest=folder/f"{number}-{backend}"
                    flags=[x for k,v in options.items() for x in ("--"+k,str(v))]
                    log=subprocess.check_output([CLI,"render",current,"--backend",backend,"--output",dest,
                                                 "--format","raw",*flags],text=True,timeout=30)
                    raw=(dest/"frame.rgba").read_bytes()
                    assert len(raw)==40*30*16,name
                    rgb=[v for i,v in enumerate(array("f",raw)) if i%4!=3]
                    assert all(math.isfinite(v) and v>=0 for v in rgb),name
                    films.append(rgb)
                    if backend=="cpu":
                        cpu_times.append(float(re.search(r"render=([0-9.]+) ms",log)[1]))
                    else:
                        assert "Mote Metal OpenPBR" in log and "Mote Metal samples=" in log,name
                        commands.append(sum(map(float,re.findall(r"samples=.*?command=([0-9.]+) ms",log))))
                a,b=films
                error=math.sqrt(sum((x-y)**2 for x,y in zip(a,b))/sum(x*x for x in a))
                assert error<.01,(name,error)
                errors.append(error)
                rev=c.call("materialx",scene="studio",action="apply",index=1,xml=xml)["revision"]
                job=c.call("render",scene="studio",revision=rev,format="raw",backend="metal",**options)["job"]
                assert c.wait(job)["state"]=="complete" and c.read(job,"rgba")==raw,name
        finally:
            server.stdin.close()
            assert server.wait(timeout=10)==0
    return dict(**options,mcp_exact=len(errors),max_relative_l2=max(errors),median_relative_l2=median(errors),
                median_cpu_render_ms=median(cpu_times),median_metal_commands_ms=median(commands))


def audit(root,policy,render=False):
    sources=reviewed_files(root)
    library=read_library()
    results,issues=Counter(),{}
    cases=[]
    scene=json.loads((ROOT/"fixtures/studio.mote").read_text())
    mesh=scene["meshes"][1]
    mesh["uv_sets"]=[dict(name="st",indices=mesh["indices"],values=[[0,0],[1,0],[1,1],[0,1],[.5,.5]])]
    with tempfile.TemporaryDirectory(dir=ROOT/"build") as folder:
        path=Path(folder)/"test.mote"
        for filename,source in sources.items():
            text=source.decode().replace("<UDIM>","&lt;UDIM&gt;")
            try:
                start=time.monotonic()
                report=translate(text,library,scalar_srgb=policy)
                results["translated"]+=1
                images=report["images"]
                results["images"]+=len(images)
                # One synthetic pixel per slot tests roles, references and graph types only.
                textures=[dict(width=1,height=1,space=i["space"],wrap="udim" if i["udim"] else "repeat",
                               tiles=[dict(number=1001,pixels=[[.5,.5,.5]])]) for i in images]
                if images:
                    scene["textures"]=textures
                else:
                    scene.pop("textures",None)
                binding={i["node"]:n for n,i in enumerate(images)}
                scene["materials"][1]=translate(text,library,bindings=binding,textures=textures,
                                                scalar_srgb=policy)["material"]
                results["translate_ms"]+=1000*(time.monotonic()-start)
                path.write_text(json.dumps(scene))
                check=subprocess.run([CLI,"validate",path],capture_output=True,text=True)
                if check.returncode:
                    raise ValueError(check.stderr.strip())
                results["native_valid"]+=1
                if not images:
                    results["texture_free"]+=1
                    cases.append((filename,text,scene["materials"][1]))
            except Exception as exc:
                issues[filename]=str(exc).strip()
        if render:
            assert len(cases)==15,issues
            results["render"]=render_cases(cases,Path(folder))
    return dict(policy=policy,documents=len(sources),counts=results,issues=issues)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    parser.add_argument("--render",action="store_true")
    args=parser.parse_args()
    for policy in ("reject","red","raw"):
        print(json.dumps(audit(args.root,policy,args.render and policy=="reject"),indent=2,sort_keys=True))
