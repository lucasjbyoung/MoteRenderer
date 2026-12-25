"""Alternate two builds on Studio, Atelier and a 1,024-mesh picking grid."""
import copy
import json
from pathlib import Path
import shutil
from statistics import median
import struct
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parents[1]
if len(sys.argv)!=3:
    sys.exit("usage: python3 bench/acceleration.py BEFORE/mote-render AFTER/mote-render")
clients = [Path(arg).resolve(strict=True) for arg in sys.argv[1:]]


def moves(client,folder,scene,spp,check_reuse):
    """Edit one instance repeatedly without relaunching or changing the meshes."""
    folder.mkdir()
    films,times = [],[]
    with subprocess.Popen([client,"--preview-session"],cwd=folder,text=True,
                          stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        try:
            for i in range(10):
                item = scene["instances"][-1]
                pose = item.setdefault("transform",[[1,0,0],[0,1,0],[0,0,1],[0,0,0]])
                if i:
                    pose[3][0] += .03
                (folder/"scene.mote").write_text(json.dumps(scene))
                proc.stdin.write(f"{spp} 42 geometry\n")
                proc.stdin.flush()
                for line in proc.stdout:
                    if line.startswith("complete "):
                        break
                out = folder/"out"
                info = json.loads((out/"result.json").read_text())
                gpu = info["performance"]["metal"]
                assert not gpu["acceleration_reused"]
                if check_reuse:
                    assert gpu["meshes_reused"]==bool(i)
                    if i:
                        assert gpu["acceleration_commands"]==1
                if i:
                    times.append(gpu["acceleration_wall_ms"])
                films.append(tuple((out/file).read_bytes() for file in ("frame.rgba","frame.geom")))
                shutil.rmtree(out)
        finally:
            proc.stdin.close()
            assert proc.wait(timeout=10)==0
    assert films[-1]!=films[0]
    return films,median(times)


with tempfile.TemporaryDirectory(dir=root/"build") as tmp:
    work = Path(tmp)
    for name,spp in (("studio",128),("atelier",2),("mesh_grid",4)):
        source = root/"fixtures"/"studio.mote"
        if name!="studio":
            source = work/(name+".mote")
            source.write_bytes(subprocess.check_output([sys.executable,root/"fixtures"/(name+".py")]))
        scene = json.loads(source.read_bytes())
        expected = None
        runs = [[],[]]
        meshes = len(scene["meshes"])
        for trial in range(10):
            for i in ([1,0] if trial%2 else [0,1]):
                out = work/f"{name}-{trial}-{i}"
                p = subprocess.run([clients[i],"render",source,"--backend","metal","--spp",str(spp),
                                    "--seed","42","--aovs","geometry","--format","raw","--output",out],
                                   capture_output=True,check=True,text=True,timeout=60)
                info = json.loads((out/"result.json").read_text())
                gpu = info["performance"]["metal"]
                assert "Mote Metal samples=" in p.stdout and not gpu["acceleration_reused"]
                assert gpu["acceleration_ms"]>0 and gpu["acceleration_wall_ms"]>0
                if i:
                    assert not gpu["meshes_reused"] and 2<=gpu["acceleration_commands"]<=meshes+1
                films = tuple((out/file).read_bytes() for file in ("frame.rgba","frame.geom"))
                if expected is None:
                    expected = films
                    if name=="mesh_grid":
                        ids = [hit[4] for hit in struct.iter_unpack("<4f4I",films[1])]
                        assert ids==list(range(meshes,0,-1))
                assert films==expected,(name,i,trial)
                shutil.rmtree(out)
                if trial:
                    # The serial reference at 0a375ef submitted once per mesh
                    # then once for the instances. It did not report this count.
                    runs[i].append((info["render_ms"],gpu["acceleration_wall_ms"],gpu["acceleration_ms"],
                                    gpu["scratch_peak_bytes"],gpu.get("acceleration_commands",meshes+1)))
        print(name,meshes,"meshes,",spp,"spp, 20 identical RGBA and geometry pairs")
        for i,items in enumerate(runs):
            print("  %s median render %.3f ms, build %.3f ms, GPU %.3f ms, scratch %d bytes, %d commands" %
                  (("before","after")[i],*map(median,zip(*items))))
        # Bound preview storage while retaining exact comparisons across all poses.
        if name=="atelier":
            scene.update(width=160,height=100)
        before,t0 = moves(clients[0],work/(name+"-old"),copy.deepcopy(scene),spp,False)
        after,t1 = moves(clients[1],work/(name+"-new"),scene,spp,True)
        assert before==after
        print("  nine instance edits, exact replay, median build %.3f -> %.3f ms"%(t0,t1))
