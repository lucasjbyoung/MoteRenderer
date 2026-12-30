"""Measure light-only occupancy, matched radiance and per-backend replay at 64 cubed."""
import argparse
from array import array
import json
from pathlib import Path
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory

from density_capacity import fixture
from strands import CLI, ROOT, draw


def measure(folder):
    # All cells have zero density. Increase source power as its geometric
    # support shrinks, so the exact line integral stays the same.
    expected = (2, 1.5, 1.25)
    for count in (4, 16, 64):
        source = fixture(folder, count)
        doc = json.loads(source.read_bytes())
        medium = doc["medium"]
        medium["density"]["values"] = [0]*64**3
        # The last slices include the maximum lane and directory index.
        medium["temperature"] = dict(weighting="independent", strength=64/count,
            values=[0]*(64**2*(64-count))+[3000]*(64**2*count),
            colour_ramp=[dict(kelvin=1200,rgb=[0,0,0]),dict(kelvin=3000,rgb=[1,.5,.25])])
        modes = ["dense","sparse","auto"]
        times = {mode:[] for mode in modes}
        refs = {}
        for trial in range(5):
            for mode in modes[trial%3:]+modes[:trial%3]:
                medium["density"]["storage"] = mode
                source.write_text(json.dumps(doc,separators=(",",":")))
                for backend in (("cpu","metal") if not trial else ("metal",)):
                    name=f"{backend}-{mode}-{count}-{trial}"
                    film,gpu=draw(folder,source,name,128,80,32,backend,quiet=True)
                    assert film==refs.setdefault(backend,film)
                    error=max(abs(x-expected[i%4]) for i,x in enumerate(array("f",film[0])) if i%4!=3)
                    assert error<2e-6,error
                    info=json.loads((folder/name/"result.json").read_bytes())["medium_stats"]
                    stats=info["density"]
                    sparse=mode=="sparse" or (mode=="auto" and count<=16)
                    assert stats["layout"]==("sparse" if sparse else "dense")
                    assert stats["active_cells"]==0 and stats["active_tiles"]==64*count
                    assert info["temperature"]["light_only_cells"]==count*64**2
                    assert stats["directory_bytes"]==(16384 if sparse else 0)
                    assert stats["payload_bytes"]==(count*64**2*16 if sparse else 4194304)
                    assert stats["render_bytes"]==stats["directory_bytes"]+stats["payload_bytes"]
                    if trial:
                        times[mode].append(gpu)
                    elif mode=="auto":
                        print(backend,count,"slices, auto KiB",stats["render_bytes"]//1024,"error",error)
        print(count,"slices, median GPU ms", {k:round(median(v),3) for k,v in times.items()})
    print("Vacuum source, tile occupancy, automatic storage and exact per-backend replay PASS")


def aurora(folder):
    """The oblique lake view includes lights seen through reflections."""
    doc=json.loads(subprocess.check_output([sys.executable,ROOT/"fixtures/aurora.py"]))
    source=folder/"Aurora.mote"
    refs={}
    times={"auto":[],"sparse":[],"dense":[]}
    modes=list(times)
    for trial in range(4):
        for mode in modes[trial:]+modes[:trial]:
            doc["medium"]["density"]["storage"]=mode
            source.write_text(json.dumps(doc,separators=(",",":")))
            for backend in (("cpu","metal") if not trial else ("metal",)):
                out=folder/f"{backend}-{mode}-{trial}"
                subprocess.run([CLI,"render",source,"--backend",backend,"--width","320","--height","180",
                                "--spp","16","--seed","42","--format","raw","--aovs","geometry",
                                "--hit-order","stable","--output",out],check=True,stdout=subprocess.DEVNULL)
                film=tuple((out/name).read_bytes() for name in ("frame.rgba","frame.geom"))
                assert film==refs.setdefault(backend,film)
                result=json.loads((out/"result.json").read_bytes())
                fog=result["medium_stats"]
                assert fog["density"]["active_cells"]==0 and fog["temperature"]["light_only_cells"]==53295
                assert fog["density"]["layout"]==("sparse" if mode=="sparse" else "dense")
                if trial:
                    times[mode].append(result["performance"]["metal"]["beauty_ms"])
                else:
                    print(mode,backend,"grid bytes",fog["density"]["render_bytes"])
    print("Aurora raw colour and geometry replay PASS, median GPU ms",
          {mode:round(median(t),3) for mode,t in times.items()})


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--aurora",action="store_true",help="Compare layouts in the full lake scene")
    args=parser.parse_args()
    with TemporaryDirectory() as tmp:
        (aurora if args.aurora else measure)(Path(tmp))
