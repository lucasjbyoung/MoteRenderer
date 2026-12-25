"""Check unchanged rays and measure finite primary bounds on Studio."""
from collections import defaultdict
import json
from pathlib import Path
from statistics import median
import subprocess
import tempfile
import time

root = Path(__file__).resolve().parents[1]
cli = root/"build/mote-render"
doc = json.loads((root/"fixtures/studio.mote").read_text())
settings = {"unbounded":(0,0),"enclosed":(.25,12),"cropped":(.25,4.25)}
times = defaultdict(list)
with tempfile.TemporaryDirectory(dir=root/"build") as folder:
    work = Path(folder)
    for i,seed in enumerate((42,7919,15838,31676,63352,126704)):
        films = {}
        for name in list(settings)[::(-1 if i%2 else 1)]:
            near,far = settings[name]
            scene = work/(name+".mote")
            doc["camera"].update(near_clip=near,far_clip=far)
            scene.write_text(json.dumps(doc))
            out = work/f"{name}-{seed}"
            start = time.monotonic()
            run = subprocess.run([cli,"render",scene,"--backend","metal","--width","640","--height","480",
                                  "--spp","64","--seed",str(seed),"--aovs","geometry","--format","raw","--output",out],
                                 capture_output=True,text=True,check=True,timeout=60)
            wall = 1000*(time.monotonic()-start)
            def gpu(prefix):
                return sum(float(line.split("command=")[1].split()[0]) for line in run.stdout.splitlines()
                           if line.startswith(prefix))
            beauty = gpu("Mote Metal samples=")
            geometry = gpu("Mote Metal geometry ")
            assert beauty>0 and geometry>0
            times[name].append((wall,beauty,geometry))
            films[name] = [(out/("frame."+ext)).read_bytes() for ext in ("rgba","geom")]
        assert films["enclosed"] == films["unbounded"]
        assert all(a!=b for a,b in zip(films["cropped"],films["enclosed"]))
    for name,attempts in times.items():
        print("%s median wall %.3f ms, beauty %.3f ms, geometry %.3f ms"%(name,*map(median,zip(*attempts))))
    print("Enclosing planes preserve beauty and geometry, shorter range changes both PASS")
