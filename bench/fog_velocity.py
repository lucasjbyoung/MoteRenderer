"""Compare moving Solstice fog with aligned offsets, fades and the previous CLI."""
import argparse
import json
import subprocess
import sys
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory

from density_capacity import Client, fixture
from strands import ROOT, draw


def capacity(folder):
    # Unit cube, one second. Even X columns move half a cell into
    # stationary odd columns. No boundary loss, analytic density pairs.
    count = 64**3
    path = fixture(folder,64)
    scene = json.loads(path.read_bytes())
    scene["medium"]["density"]["values"] = [.5,1.5]*(count//2)
    path.write_text(json.dumps(scene))
    reference,_ = draw(folder,path,"striped",128,80,32,quiet=True)
    scene["medium"]["density"]["values"] = [1]*count
    velocity = dict(vectors=[[1/128,0,0],[0,0,0]]*(count//2))
    scene["animation"] = dict(start=1,end=25,frame=25,tracks=[],
                              density=dict(keys=[dict(time=1)],velocity=velocity))
    path.write_text(json.dumps(scene,separators=(",",":")))
    loads = []
    for i in range(4):
        tag = f"striped-{i}"
        actual,_ = draw(folder,path,tag,128,80,32,quiet=True)
        assert actual == reference
        report = json.loads((folder/tag/"result.json").read_bytes())
        wind = report["medium_stats"]["density"]["motion"]["velocity"]
        assert wind["vector_count"] == wind["source_sum"] == count and wind["escaped_sum"] == 0
        assert wind["vector_bytes"] == 32*count
        if i:
            loads.append(report["performance"]["load_ms"])
    print("64 cubed field, bytes on disk",path.stat().st_size,
          "median load ms",round(median(loads),3),"hand-authored half-cell film exact PASS")
    with subprocess.Popen([sys.executable,ROOT/"tools/mote_mcp.py","--scene",path],
                          cwd=folder,text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        try:
            c = Client(proc)
            c.send("initialize",dict(protocolVersion="2025-11-25",capabilities={},
                                     clientInfo=dict(name="flow-budget",version="1")))
            c.send("notifications/initialized",notify=True)
            def call(tool,**args):
                return c.call(tool,scene=path.stem,**args)
            key = "/animation/density/velocity/vectors"
            head = call("inspect",path=key,limit=2)
            assert head["count"] == count and head["value"] == velocity["vectors"][:2] and head["next"] == 2
            rev = call("edit",changes=[dict(op="replace",path=key+"/262143",value=[1,0,0])])["revision"]
            last = call("inspect",path=key,revision=rev,offset=count-1)
            assert last["next"] is None and last["value"] == [[1,0,0]]
            stats = call("validate",revision=rev)["medium_stats"]["density"]["motion"]
            assert stats["velocity"]["escaped_sum"] == 1
            job = call("render",revision=0,backend="metal",format="raw",spp=32,seed=42,aovs="geometry")["job"]
            assert c.wait(job)["state"] == "complete"
            assert (c.read(job,"rgba"),c.read(job,"geom")) == reference
            print("MCP vector paging, last-cell escape and original film replay PASS")
        finally:
            proc.stdin.close()
            assert proc.wait(timeout=10) == 0


def run(folder, before):
    scene = json.loads((ROOT/"fixtures/solstice.mote").read_bytes())
    field = dict(profile="wisps",scale=1.5)
    scene["medium"]["density"] = field
    clip = dict(start=1,end=49,tracks=[],fps=[24,1])
    scene["animation"] = clip
    keys = [dict(time=1),dict(time=49,offset=[0,8,0])]
    wind = dict(vector=[0,.18125,0])
    path = folder/"clip.mote"
    for backend,w,h,spp in (("cpu",80,50,16),("metal",480,300,64)):
        cases = {"fade":dict(keys=keys),"single":dict(keys=keys[:1],velocity=wind),
                 "paired":dict(keys=keys,velocity=wind),"sparse":dict(keys=keys[:1],velocity=wind)}
        timings = {name:[] for name in cases}
        films = {}
        for sweep in range(4 if backend=="metal" else 1):
            for t in (1,13,25,37,49):
                clip["frame"] = t
                prefix = f"{backend}-{sweep}-{t}-"
                if not sweep:
                    field["storage"] = "dense"
                    # The displacement is exactly two more cells each half second.
                    clip["density"] = dict(keys=[dict(time=t,offset=[0,(t-1)//6,0])])
                    path.write_text(json.dumps(scene))
                    films[t],_ = draw(folder,path,prefix+"offset",w,h,spp,backend=backend,quiet=True)
                    assert films[1][1] == films[t][1]
                for name in (reversed(cases) if sweep%2 else cases):
                    field["storage"] = "sparse" if name=="sparse" else "dense"
                    clip["density"] = cases[name]
                    path.write_text(json.dumps(scene))
                    label = prefix+name
                    film,gpu = draw(folder,path,label,w,h,spp,backend=backend,quiet=True)
                    assert film[1] == films[t][1]
                    if name=="fade":
                        assert (film == films[t]) == (t in (1,49))
                        if before and not sweep:
                            old,_ = draw(folder,path,label+"-old",w,h,spp,backend=backend,cli=before,quiet=True)
                            assert old == film
                    else:
                        assert film == films[t], (backend,t,name)
                    result = json.loads((folder/label/"result.json").read_bytes())
                    if sweep:
                        timings[name].append((gpu,result["performance"]["load_ms"],result["render_ms"]))
                    elif backend=="metal" and name=="single":
                        density = result["medium_stats"]["density"]
                        flow = density["motion"]["velocity"]
                        print("Frame",t,"active",density["active_cells"],"escaped",flow["escaped_sum"])
        assert len({f[0] for f in films.values()}) == len(films)
        print(backend,"five shifts, fixed geometry, paired keys and sparse exact PASS")
        if before:
            print(backend,"previous fade exact PASS")
        if backend=="metal":
            for name,records in timings.items():
                print(name,len(records),"medians ms (GPU, load, render)",
                      [round(median(column),3) for column in zip(*records)])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--before",type=Path)
    parser.add_argument("--capacity-only",action="store_true")
    args = parser.parse_args()
    with TemporaryDirectory(dir=ROOT/"build") as temp:
        capacity(Path(temp))
        if not args.capacity_only:
            run(Path(temp),args.before)
