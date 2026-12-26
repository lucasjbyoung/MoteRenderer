"""Compare a native film window with an independent full-frame render. Run from root."""
import json
from pathlib import Path
import statistics
import subprocess
import tempfile
import sys


def render(folder, backend, scene, w, h, spp, box, scale, part):
    factor = 1 if part else scale
    args = ["build/mote-render","render",str(scene),"--width",str(w*factor),
            "--height",str(h*factor),"--backend",backend,"--seed","42","--spp",str(spp),
            "--format","raw","--aovs","geometry","--output",folder]
    if part:
        args.extend(["--region",*map(str,box),"--region-scale",str(scale)])
    # macOS time reports the peak resident set of this worker in bytes.
    usage = subprocess.run(["/usr/bin/time","-l",*args],check=True,stdout=subprocess.DEVNULL,
                           stderr=subprocess.PIPE,text=True).stderr
    peak = next(int(line.split()[0]) for line in usage.splitlines() if "maximum resident set size" in line)
    report = json.loads((folder/"result.json").read_bytes())
    times = [report["render_ms"]]
    if backend=="metal":
        times.append(report["performance"]["metal"]["beauty_ms"])
    times.append(peak/(1024*1024))
    return times


def compare(backend, scene, width, height, spp, box, scale):
    x,y,w,h = [v*scale for v in box]
    pitch = width*scale
    times = [[],[]]
    for i in range(6):
        with tempfile.TemporaryDirectory(dir="build") as tmp:
            folders = [Path(tmp)/name for name in ("full","part")]
            for part in ([0,1] if i%2==0 else [1,0]):
                run = render(folders[part],backend,scene,width,height,spp,box,scale,part)
                if i:
                    times[part].append(run)
                else:
                    print(Path(scene).stem,"first","region" if part else "full",
                          [round(value,3) for value in run],flush=True)
            for fmt,stride in (("rgba",16),("geom",32)):
                full,part = [(folder/("frame."+fmt)).read_bytes() for folder in folders]
                assert len(part)==w*h*stride
                assert part==b"".join(full[(r*pitch+x)*stride:(r*pitch+x+w)*stride] for r in range(y,y+h))
    a,b = [[round(statistics.median(col),3) for col in zip(*runs)] for runs in times]
    print(backend,Path(scene).stem,f"{pitch}x{height*scale} -> {w}x{h}, {spp} spp, {scale}x, exact",
          "full/region (render ms, optional Metal beauty ms, peak RSS MiB)",a,b,f"{a[0]/b[0]:.2f}x",flush=True)


if __name__=="__main__":
    for scale,spp in [(1,256),(2,512)]:
        compare("metal","fixtures/solstice.mote",480,300,spp,(184,64,160,160),scale)
    compare("cpu","fixtures/solstice.mote",120,75,32,(46,16,40,40),1)
    with tempfile.TemporaryDirectory(dir="build") as tmp:
        tresses = Path(tmp)/"tresses.mote"
        tresses.write_bytes(subprocess.check_output([sys.executable,"fixtures/tresses.py"]))
        compare("metal",tresses,240,150,64,(83,51,64,48),2)
