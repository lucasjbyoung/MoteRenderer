"""Compare two SDK-free CLI targets on one Mac and one generated OBJ."""
import json
from pathlib import Path
from statistics import median
import subprocess
import sys
import tempfile
import time

root = Path(__file__).resolve().parents[1]
if len(sys.argv)!=3:
    sys.exit("usage: python3 bench/deployment.py FIRST/mote-render SECOND/mote-render")
clients = [Path(name).resolve(strict=True) for name in sys.argv[1:]]
with tempfile.TemporaryDirectory(dir=root/"build") as tmp:
    work = Path(tmp)
    subprocess.run([sys.executable,root/"fixtures/interchange.py",work],check=True)
    source = work/"Arcade.obj"
    times = [[],[]]
    expected = None
    for trial in range(11):
        for i in (range(2) if trial%2==0 else reversed(range(2))):
            start = time.monotonic()
            data = subprocess.check_output([clients[i],"import-obj",source,"--report"])
            elapsed = 1000*(time.monotonic()-start)
            if trial:
                times[i].append(elapsed)
            doc = json.loads(data)
            if expected is None:
                expected = doc
            assert doc == expected
    print("Matching snapshots and reports,",expected["report"]["triangles"],"triangles")
    for i,client in enumerate(clients):
        info = subprocess.check_output(["vtool","-arch","arm64","-show-build",client],text=True)
        print("Target",info.split("minos ")[1].split()[0],"median import %.2f ms"%median(times[i]))
    for backend in ("cpu","metal"):
        for i,client in enumerate(clients):
            out = work/(backend+str(i))
            run = subprocess.run([client,"render",source,"--backend",backend,"--width","320","--height","200",
                                  "--spp","32","--seed","42","--hit-order","stable","--aovs","geometry",
                                  "--format","raw","--output",out],check=True,capture_output=True,text=True)
            assert ("Mote Metal samples=" in run.stdout+run.stderr)==(backend=="metal")
        for name in ("frame.rgba","frame.geom"):
            left = (work/(backend+"0")/name).read_bytes()
            assert left and left==(work/(backend+"1")/name).read_bytes()
        print(backend,"beauty and geometry exact PASS")
