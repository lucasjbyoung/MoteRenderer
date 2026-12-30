"""Measure standalone OpenVDB conversion and native film replay on macOS."""
import argparse
from array import array
import json
import math
from pathlib import Path
import re
import statistics
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument("source",type=Path,nargs="?",default=ROOT/"build/guide-cache/Nimbus.vdb")
parser.add_argument("--cli",type=Path,default=ROOT/"build/mote-render")
parser.add_argument("--reader",type=Path,help="Verify the packaged helper's density values separately")
args=parser.parse_args()
source=args.source.resolve(strict=True)
cli=args.cli.resolve(strict=True)


def timed(*cmd):
    start=time.monotonic()
    p=subprocess.run(["/usr/bin/time","-l",*cmd],capture_output=True,check=True)
    elapsed=(time.monotonic()-start)*1000
    peak=int(re.search(rb"(\d+)\s+maximum resident set size",p.stderr)[1])
    return p.stdout,elapsed,peak/2**20


with tempfile.TemporaryDirectory(dir=ROOT/"build") as tmp:
    root=Path(tmp)
    converted=[timed(cli,"import-vdb",source,"--report") for _ in range(5)]
    assert all(result[0]==converted[0][0] for result in converted)
    data=json.loads(converted[0][0])
    report=data["report"]
    doc=data["snapshot"]
    path=root/"cloud.mote"
    path.write_bytes(subprocess.check_output([cli,"import-vdb",source]))
    assert json.loads(path.read_bytes())==doc
    print(source.name,source.stat().st_size,"bytes to",path.stat().st_size,"bytes",
          report["source_resolution"],"to",report["resolution"],report["active_voxels"],"active")
    print("Import wall ms",*[round(result[1],2) for result in converted],
          "median %.2f, peak %.1f MiB"%(statistics.median(result[1] for result in converted),
                                         max(result[2] for result in converted)))
    helper,ms,peak=timed(args.reader or cli.with_name("mote-vdb"),source,"density","1","y","fit")
    raw=json.loads(helper)
    assert raw.pop("values")==doc["medium"]["density"]["values"]
    assert all(report[k]==v for k,v in raw.items())
    print("Standalone helper %.2f ms, %.1f MiB, values and report match"%(ms,peak))
    films={}
    for backend in ("cpu","metal"):
        for label,input_path in [("direct",source),("snapshot",path),("repeat",path)]:
            out=root/(backend+label)
            _,wall,rss=timed(cli,"render",input_path,"--width","192","--height","120","--spp","64",
                             "--seed","42","--format","raw","--backend",backend,"--output",out)
            result=json.loads((out/"result.json").read_bytes())
            film=(out/"frame.rgba").read_bytes()
            assert films.setdefault(backend,film)==film
            print(backend,label,"%.2f ms render, %.2f ms wall, %.1f MiB"%(result["render_ms"],wall,rss))
    a,b=([v for i,v in enumerate(array("f",film)) if i%4!=3] for film in films.values())
    diff=math.sqrt(sum((x-y)**2 for x,y in zip(a,b))/sum(x*x for x in a))
    assert math.isfinite(diff) and max(a)>.1
    print("Direct, frozen and repeat byte-identical per backend. CPU/Metal linear RGB relative L2",diff)
