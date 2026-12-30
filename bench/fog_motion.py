"""Time Solstice through a density fade and compare raw films with static replay."""
import argparse
import json
from pathlib import Path
from statistics import median
import subprocess
from tempfile import TemporaryDirectory

from strands import CLI, ROOT, draw


def run(folder,before):
    scene = json.loads((ROOT/"fixtures/solstice.mote").read_bytes())
    field = dict(profile="wisps",scale=1.5,storage="dense")
    scene["medium"]["density"] = field
    static = folder/"static.mote"
    static.write_text(json.dumps(scene))
    clip = dict(start=1,end=49,tracks=[],density=dict(keys=[dict(time=1),dict(time=49,offset=[0,8,0])]))
    scene["animation"] = clip
    for backend,w,h,spp in (("cpu",80,50,16),("metal",480,300,64)):
        ref,_ = draw(folder,static,backend+"-static",w,h,spp,backend=backend,quiet=True)
        if before:
            old,_ = draw(folder,static,backend+"-old",w,h,spp,backend=backend,cli=before,quiet=True)
            assert old == ref
        times = {"dense":[],"sparse":[]}
        films = {}
        # One complete Metal sweep per layout to prime the pipeline caches.
        for sweep in range(4 if backend=="metal" else 1):
            for t in (1,13,25,37,49):
                clip["frame"] = t
                path = folder/"input.mote"
                for storage in (list(times) if sweep%2 else list(reversed(times))):
                    field["storage"] = storage
                    path.write_text(json.dumps(scene))
                    tag = f"{backend}-{sweep}-{storage}-{t}"
                    film,gpu = draw(folder,path,tag,w,h,spp,backend=backend,quiet=True)
                    assert film == films.setdefault(t,film) and film[1] == ref[1]
                    if sweep:
                        result = json.loads((folder/tag/"result.json").read_bytes())
                        perf = result["performance"]
                        times[storage].append((gpu,perf["load_ms"],result["render_ms"]))
                    elif storage == "sparse":
                        output = subprocess.check_output([CLI,"evaluate",path,"--time",str(t)])
                        baked = folder/"baked.mote"
                        baked.write_bytes(output)
                        flat,_ = draw(folder,baked,tag+"-bake",w,h,spp,backend=backend,quiet=True)
                        assert flat == film
                        if backend == "metal":
                            result = json.loads((folder/tag/"result.json").read_bytes())
                            d = result["medium_stats"]["density"]
                            print("Frame",t,"cells",d["active_cells"],"tiles",d["active_tiles"],
                                  "packed bytes",d["render_bytes"],"key bytes",d["motion"]["key_bytes"])
        assert ref == films[1] and len({f[0] for f in films.values()}) == 5
        print(backend,"static, geometry, sparse, five frames and bake exact PASS")
        if backend == "metal":
            for storage,records in times.items():
                print(storage,len(records),"medians ms (GPU, load, render)",
                      [round(median(column),3) for column in zip(*records)])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--before",type=Path)
    args = parser.parse_args()
    with TemporaryDirectory(dir=ROOT/"build") as temp:
        run(Path(temp),args.before)
