"""Import Corona in both modes and compare deterministic, linear CPU and Metal films."""
import argparse
from array import array
import json
import math
from pathlib import Path
import re
import statistics
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]


def timed(command):
    start = time.perf_counter()
    result = subprocess.run(["/usr/bin/time", "-l", *command], capture_output=True, check=True, timeout=90)
    ms = 1000 * (time.perf_counter()-start)
    rss = int(re.search(rb"(\d+)\s+maximum resident set size", result.stderr)[1])
    return result.stdout, ms, rss/2**20


def compare(a, b):
    return math.sqrt(sum((x-y)**2 for x,y in zip(a,b,strict=True))/sum(x*x for x in a))


def measure(cli, reader, source, mode, folder):
    flags = ["--temperature-grid","temperature","--flame-grid","flame","--weighting",mode,
             "--view","front","--strength","4"]
    command = [cli,"import-vdb",source,*flags]
    wall, peaks = [], []
    for i in range(3):
        wire, ms, rss = timed([*command,"--report"])
        if i==0:
            expected = wire
        assert wire==expected
        wall.append(ms)
        peaks.append(rss)
    data = json.loads(wire)
    report, medium = data["report"], data["snapshot"]["medium"]
    assert report["settings"]["weighting"]==mode
    assert report.get("light_only_cells",0)==(25537 if mode=="independent" else 0)
    scene = folder/(mode+".mote")
    scene.write_bytes(subprocess.check_output(command))
    assert json.loads(scene.read_bytes())==data["snapshot"]
    print(mode, report["resolution"], scene.stat().st_size, "bytes, median import %.2f ms, peak %.2f MiB" %
          (statistics.median(wall),max(peaks)))
    raw, ms, rss = timed([reader,source,"density","1","y","fit",json.dumps(report["settings"])])
    field = json.loads(raw)
    assert field.get("light_only_cells")==report.get("light_only_cells")
    assert field["values"]==medium["density"]["values"]
    assert field["temperatures"]==medium["temperature"]["values"]
    assert field["radiance"]==medium["temperature"]["radiance"]
    print("reader %.2f ms, peak %.2f MiB, exact fields" % (ms,rss))
    films = []
    for backend in ("cpu","metal"):
        perf = []
        for i in range(2):
            dest = folder/f"{mode}-{backend}-{i}"
            subprocess.run([cli,"render",scene,"--width","192","--height","120","--spp","64","--seed","42",
                            "--backend",backend,"--output",dest,"--format","raw"],capture_output=True,check=True)
            raw = (dest/"frame.rgba").read_bytes()
            assert len(raw)==192*120*16
            if i==0:
                film = raw
            assert raw==film
            perf.append(json.loads((dest/"result.json").read_bytes())["render_ms"])
        print(backend,"%.2f / %.2f ms, exact repeat" % tuple(perf))
        films.append([v for i,v in enumerate(array("f",film)) if i%4!=3])
    error = compare(*films)
    assert math.isfinite(error)
    print("relative L2 %.7g" % error)
    return films[1]


def frozen(source,folder):
    # Compare the documented two-step workflow to the CLI films above.
    # Delete only our temporary copy, after the initial handshake.
    sys.path.insert(0,str(ROOT/"tests"))
    from mcp_client import Client
    cache=folder/source.name
    cache.write_bytes(source.read_bytes())
    launch=[sys.executable,ROOT/"tools/mote_mcp.py","--scene",cache]
    with subprocess.Popen(launch,cwd=folder,text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        try:
            client=Client(proc)
            client.send("initialize",dict(protocolVersion="2025-11-25",capabilities={},clientInfo=dict(name="corona",version="1")))
            client.send("notifications/initialized",notify=True)
            assert client.call("info")["origins"]=={"Corona":"vdb_snapshot"}
            cache.unlink()
            for revision,mode in enumerate(("density","independent"),1):
                options=dict(scene="Corona",view="front",temperature_grid="temperature",flame_grid="flame",
                             weighting=mode,strength=4)
                report=client.call("import_vdb",dry_run=True,**options)["report"]
                assert report["settings"]["weighting"]==mode
                assert client.call("import_vdb",**options)["revision"]==revision
                assert client.snapshot("Corona",revision)==(folder/(mode+".mote")).read_bytes()
            for revision,mode in ((2,"independent"),(1,"density")):
                for backend in ("cpu","metal"):
                    job=client.call("render",scene="Corona",revision=revision,width=192,height=120,spp=64,
                                    seed=42,backend=backend,format="raw")["job"]
                    assert client.wait(job)["state"]=="complete"
                    assert client.read(job,"rgba")== (folder/f"{mode}-{backend}-0/frame.rgba").read_bytes()
        finally:
            proc.stdin.close()
            proc.wait(timeout=10)
    print("Frozen MCP, two paged revisions, four exact films PASS")


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--cli",type=Path,default=ROOT/"build/mote-render")
    parser.add_argument("--reader",type=Path,help="Check extracted reader against the CLI snapshot")
    parser.add_argument("--mcp",action="store_true",help="Replay both revisions with this checkout’s server")
    args = parser.parse_args()
    source = ROOT/"build/guide-cache/Corona.vdb"
    assert source.is_file(), "Generate the cache with build/vdb-fixtures build/guide-cache"
    with tempfile.TemporaryDirectory(dir=ROOT/"build") as folder:
        smoke, light = [measure(args.cli,args.reader or args.cli.with_name("mote-vdb"),source,mode,Path(folder))
                        for mode in ("density","independent")]
        assert max(light)>max(smoke)
        print("weighting change, relative L2 %.7g" % compare(light,smoke))
        if args.mcp:
            frozen(source,Path(folder))
