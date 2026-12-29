"""Verify stepped Drift delivery and interrupt a TIFF export during staging."""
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
        cache = work/"range"
        begin = time.monotonic()
        subprocess.run([cli,"sequence",scene,"--backend","metal","--spp","64","--width","320",
                        "--height","180","--hit-order","stable","--format","all","--seed","42",
                        "--start","1","--end","37","--step","3","--output",cache],
                       check=True,stdout=subprocess.DEVNULL)
        print(f"Render {(time.monotonic()-begin)*1000:.2f} ms")
        flags = [cli,"export-sequence",cache,"--template","Drift.{frame}","--first-number","1001"]
        begin = time.monotonic()
        plan = json.loads(subprocess.check_output(flags))
        assert plan["count"]==13 and plan["preview"][-1]==dict(frame=37,name="Drift.1013.png")
        print(f"Plan {(time.monotonic()-begin)*1000:.2f} ms")
        for fmt in plan["formats"]:
            out = work/fmt
            begin = time.monotonic()
            result = json.loads(subprocess.check_output([*flags,"--format",fmt,"--output",out]))
            wall = (time.monotonic()-begin)*1000
            assert len(result["files"])==len(list(out.iterdir()))==13
            for i, name in enumerate(result["files"]):
                assert name == f"Drift.{1001+i}.{fmt}"
                if fmt!="tiff":
                    assert (out/name).read_bytes()==(cache/f"frame-{1+3*i}"/f"frame.{fmt}").read_bytes()
            print(f'{fmt} {result["bytes"]} bytes, {result["export_ms"]:.2f} ms internal, {wall:.2f} ms wall')
        dest = work/"cancel"
        with subprocess.Popen([*flags,"--format","tiff","--output",dest],stderr=subprocess.PIPE,
                              stdout=subprocess.DEVNULL,text=True) as proc:
            start = time.monotonic()
            while not any(work.glob(".mote-*/*.tiff")):
                assert proc.poll() is None and time.monotonic()-start<10
                time.sleep(.0005)
            proc.terminate()
            error = proc.communicate(timeout=10)[1]
            assert proc.returncode==1 and "cancelled" in error, error
        assert not dest.exists() and not any(work.glob(".mote-*"))
        assert plan == json.loads(subprocess.check_output(flags))
        print("Interrupted after TIFF creation, clean retry PASS")


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--cli",type=Path,default=ROOT/"build/mote-render")
    parser.add_argument("--scene",type=Path,default=ROOT/"build/app/examples/Drift.mote")
    args = parser.parse_args()
    run(args.cli,args.scene)
