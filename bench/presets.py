"""Measure the shipped presets on Atelier at the original film size."""
import argparse
import filecmp
import json
from pathlib import Path
import shutil
from statistics import median
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--cli",type=Path,default=root/"build/mote-render")
cli = parser.parse_args().cli.resolve(strict=True)
names = ["Draft","Balanced","Adaptive","Final"]


def render(target,preset,*overrides):
    log = subprocess.check_output([cli,"render",source,"--preset",preset,"--format","raw",
                                   "--output",target,*overrides],text=True,timeout=300)
    report = json.loads((target/"result.json").read_text())
    assert "Mote Metal samples=" in log and report["backend"]=="metal"
    assert (report["width"],report["height"])==(960,600)
    assert (target/"frame.rgba").stat().st_size==960*600*16
    assert (target/"frame.geom").stat().st_size==960*600*32
    return report


with tempfile.TemporaryDirectory(dir=root/"build") as folder:
    work = Path(folder)
    source = work/"Atelier.mote"
    source.write_bytes(subprocess.check_output([sys.executable,root/"fixtures/atelier.py"]))
    reference = work/"reference"
    ref = render(reference,"Final","--spp","8192","--seed","2026")
    assert ref["spp"]==8192 and ref["seed"]==2026
    print(f'Atelier 960 x 600 reference 8192 spp seed 2026, {ref["render_ms"]:.2f} ms',flush=True)

    # Each preset occupies each position once. Compare raw films separately
    # from the RGB error so a repeat cannot hide differences in alpha or IDs.
    rows = {name:[] for name in names}
    for rotation in range(len(names)):
        for name in names[rotation:]+names[:rotation]:
            first = work/name
            dest = work/"repeat" if rotation else first
            report = render(dest,name)
            assert report["seed"]==42
            assert filecmp.cmp(reference/"frame.geom",dest/"frame.geom",shallow=False)
            if rotation:
                assert filecmp.cmp(first/"frame.rgba",dest/"frame.rgba",shallow=False)
                shutil.rmtree(dest)
            gpu = report["performance"]["metal"]
            stats = report.get("sample_stats",{})
            mean = stats.get("mean",report["spp"])
            pilot = stats.get("pilot_paths",0)/(960*600)
            rows[name].append((mean,pilot,report["render_ms"],gpu["beauty_ms"]))
        print(f"Rotation {rotation+1} matched geometry and available replays",flush=True)

    for name in names:
        metrics = json.loads(subprocess.check_output([cli,"compare",reference,work/name]))
        spp,pilot,elapsed,gpu = map(median,zip(*rows[name]))
        print(f'{name} {spp:.2f} spp + {pilot:.0f} pilot, median render {elapsed:.2f} ms, '
              f'GPU beauty {gpu:.2f} ms, linear RGB relative L2 {metrics["relative_l2"]:.7f}')
