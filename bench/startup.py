"""Measure the first and repeated Studio draws with a fresh process per pair."""
from collections import defaultdict
import json
from pathlib import Path
import shutil
from statistics import median
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
cli = root/"build/mote-render"
metrics = [defaultdict(list),defaultdict(list)]
expected = None
with tempfile.TemporaryDirectory(dir=root/"build") as tmp:
    folder = Path(tmp)
    shutil.copyfile(root/"fixtures/studio.mote",folder/"scene.mote")
    for trial in range(9):
        with subprocess.Popen([cli,"--preview-session"],cwd=folder,text=True,
                              stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
            try:
                for draw,times in enumerate(metrics):
                    proc.stdin.write("128 42 geometry\n")
                    proc.stdin.flush()
                    log = []
                    for line in proc.stdout:
                        log.append(line)
                        if line.startswith("complete "):
                            break
                    assert log and log[-1].startswith("complete "),log
                    out = folder/"out"
                    info = json.loads((out/"result.json").read_text())
                    assert (info["width"],info["height"],info["spp"],info["seed"])==(160,120,128,42)
                    gpu = info["performance"]["metal"]
                    setup = gpu["shaders"]
                    assert gpu["beauty_commands"]==4 and gpu["geometry_commands"]==1
                    assert gpu["acceleration_reused"]==bool(draw)
                    assert (setup["libraries"],setup["pipelines"])==((0,0) if draw else (1,2))
                    pixels = tuple((out/name).read_bytes() for name in ("frame.rgba","frame.geom"))
                    assert tuple(map(len,pixels))==(160*120*16,160*120*32)
                    if expected is None:
                        expected = pixels
                    assert expected==pixels
                    times["render"].append(info["render_ms"])
                    times["library"].append(setup["library_ms"])
                    times["pipelines"].append(setup["pipeline_ms"])
                    times["AS wall"].append(gpu["acceleration_wall_ms"])
                    times["AS GPU"].append(gpu["acceleration_ms"])
                    times["beauty GPU"].append(gpu["beauty_ms"])
                    shutil.rmtree(out)
            finally:
                proc.stdin.close()
                assert proc.wait(timeout=10)==0
print("Studio 160x120, 128 spp, seed 42. All 18 linear and geometry films identical.")
print("Median ms over nine process pairs. System caches untouched. Process launch and file output excluded.")
for name in metrics[0]:
    first,repeat = (median(t[name]) for t in metrics)
    print(f"{name:12} first {first:8.3f}   repeat {repeat:8.3f}")
