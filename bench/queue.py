"""Time a warm estimate, a verified repair and two contact pages on Drift."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]


def run(cli, scene):
    with tempfile.TemporaryDirectory(dir=ROOT/"build") as tmp:
        work = Path(tmp)
        out = work/"range"
        flags = ["--backend","metal","--spp","64","--width","320","--height","180",
                 "--hit-order","stable","--format","all","--seed","42"]
        args = [cli,"sequence",scene,*flags,"--step","3","--start","1","--end","37","--output",out]
        begin = time.monotonic()
        with subprocess.Popen(args,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True) as process:
            events=[]
            for line in process.stdout:
                if line.startswith("queue "):
                    data=json.loads(line[6:])
                    if data["event"]=="published":
                        events.append((time.monotonic(),data))
            assert process.wait()==0, line
        total = time.monotonic()-begin
        assert len(events)==13 and events[-1][1]["eta_ms"]==0
        assert events[0][1]["eta_ms"] is None
        for k in (2,6,10):
            t,event=events[k-1]
            print(f'After {k} frames, ETA {event["eta_ms"]:.2f} ms vs {(events[-1][0]-t)*1000:.2f} ms remaining')
        print(f'13 Drift frames {total*1000:.2f} ms including setup')
        missing=out/"frame-22"
        preserved=(out/"frame-37/frame.png").stat().st_mtime_ns
        missing.rename(work/"previous")
        def measure(*args):
            start=time.monotonic()
            text=subprocess.check_output(args,text=True)
            return (time.monotonic()-start)*1000,text
        ms,log=measure(*args,"--resume","--retries","1","--keep-going")
        result=json.loads(log.splitlines()[-1])
        assert result["completed"]==13 and result["reused"]==12 and result["attempts"]==1
        assert (out/"frame-37/frame.png").stat().st_mtime_ns==preserved
        measure(cli,"render",scene,*flags,"--output",work/"still","--time","22")
        for key in ("frame.rgba","frame.png"):
            assert (work/"previous"/key).read_bytes()==(missing/key).read_bytes()==(work/"still"/key).read_bytes()
        print(f'12 verified, frame 22 restored in {ms:.2f} ms, linear RGBA and PNG exact')
        for page in (1,2):
            dest=work/f"page{page}"
            ms,_=measure(cli,"contact-sheet",out,"--output",dest,"--page",str(page))
            print(f'Page {page} verified and encoded in {ms:.2f} ms, {(dest/"contact.png").stat().st_size} bytes')


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli",type=Path,default=ROOT/"build/mote-render")
    parser.add_argument("--scene",type=Path,default=ROOT/"build/app/examples/Drift.mote")
    args=parser.parse_args()
    run(args.cli,args.scene)
