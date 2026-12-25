"""Compare two Mote renders against an independent top-down linear RGBA32F film.

Use the new render's pinhole IDs for both masks. An opaque baseline cannot
reliably identify glazing. Camera, framing and reference primaries must match.
"""
import argparse
from contextlib import ExitStack
import json
import math
from pathlib import Path
import struct


def compare(scene, reference, before, after, time_budget_ms=None):
    doc = json.loads(scene.read_bytes())
    glazing = {i for i,instance in enumerate(doc["instances"],1)
               if instance.get("visibility",{}).get("shadow") is False and
               doc["materials"][instance["material"]]["kind"]=="dielectric"}
    if not glazing:
        raise ValueError("Expected a scene with shadow-transparent glass")
    meta,other = [json.loads((folder/"result.json").read_bytes()) for folder in (after,before)]
    for field in ("width","height","seed","sampler","depth","roulette","noise_permille","light_sampling"):
        if meta[field]!=other[field]:
            raise ValueError(f"Mismatched {field}")
    if time_budget_ms is None:
        if meta["spp"]!=other["spp"]:
            raise ValueError("Different sample counts require an explicit render time budget")
    else:
        for field in ("backend","hit_order","aovs","format"):
            if meta[field]!=other[field]:
                raise ValueError(f"Mismatched {field}")
        for run in (meta,other):
            if not 0 < run["render_ms"] <= time_budget_ms or not math.isfinite(time_budget_ms):
                raise ValueError("Invalid timing or exceeded render time budget")
    width,height = meta["width"],meta["height"]
    # Pixel count, reference energy, then absolute and squared errors for each film.
    totals = {label:[0,0.,0.,0.,0.,0.] for label in ("frame","glass","other")}
    with ExitStack() as files:
        def checked(path,stride):
            if path.stat().st_size!=width*height*stride:
                raise ValueError(f"Unexpected size of {path.name}")
            return files.enter_context(path.open("rb"))
        ids = checked(after/"frame.geom",32)
        films = [checked(path,16) for path in (reference,before/"frame.rgba",after/"frame.rgba")]
        for _ in range(height):
            row = struct.iter_unpack("<16xI12x",ids.read(32*width))
            pixels = [struct.iter_unpack("<3f4x",f.read(16*width)) for f in films]
            for (key,),target,a,b in zip(row,*pixels,strict=True):
                part = totals["glass" if key in glazing else "other"]
                part[0]+=1
                for r,x,y in zip(target,a,b):
                    if not (math.isfinite(r) and math.isfinite(x) and math.isfinite(y)):
                        raise ValueError("Non-finite linear RGB")
                    part[1]+=r*r
                    part[2]+=abs(x-r)
                    part[3]+=(x-r)**2
                    part[4]+=abs(y-r)
                    part[5]+=(y-r)**2
    totals["frame"]=[x+y for x,y in zip(totals["glass"],totals["other"])]
    result = {}
    for label,(n,energy,*errors) in totals.items():
        if not n:
            raise ValueError(f"No pixels in {label} region")
        result[label] = dict(pixels=n)
        for k,i in (("before",0),("after",2)):
            result[label][k] = dict(mae=errors[i]/(3*n),
                                    relative_l2=math.sqrt(errors[i+1]/energy) if energy else None)
    return result


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scene",type=Path,help="Current .mote snapshot")
    parser.add_argument("reference",type=Path,help="Matching independent .rgba file")
    parser.add_argument("before",type=Path,help="Baseline output folder with raw film")
    parser.add_argument("after",type=Path,help="Current output folder with raw film and geometry")
    parser.add_argument("--time-budget-ms",type=float,
                        help="Allow different sample counts if both render times fit this budget")
    args = parser.parse_args()
    print(json.dumps(compare(**vars(args)),allow_nan=False,indent=2))
