"""Reconcile structured telemetry with CLI command logs and preview reuse."""
import json
import math
from pathlib import Path
import subprocess

ROOT=Path(__file__).resolve().parents[1]


def verify(info,log=None):
    perf=info["performance"]
    wall=("load_ms","setup_ms","integration_ms","resolve_ms")
    assert all(perf[k]>=0 for k in (*wall,"write_ms"))
    assert math.isclose(sum(perf[k] for k in wall),info["render_ms"],abs_tol=1.e-8)
    if info["backend"]=="cpu":
        assert "metal" not in perf
        return
    gpu=perf["metal"]
    geometry=info["aovs"] in ("all","geometry")
    batch=max(1,min(32,4000000//(info["width"]*info["height"])))
    assert gpu["beauty_commands"]==math.ceil(info["spp"]/batch) and gpu["beauty_ms"]>0
    assert gpu["geometry_commands"]==int(geometry)
    assert (gpu["geometry_ms"]>0)==geometry
    assert gpu["acceleration_bytes"]>0
    if gpu["acceleration_reused"]:
        assert gpu["scratch_peak_bytes"]==gpu["acceleration_ms"]==0
    else:
        assert gpu["acceleration_ms"]>0 and gpu["scratch_peak_bytes"]>0
    if log is not None:
        for group,prefix in (("beauty","Mote Metal samples="),("geometry","Mote Metal geometry ")):
            times=[float(line.split("command=")[1].split()[0]) for line in log.splitlines() if line.startswith(prefix)]
            assert len(times)==gpu[group+"_commands"]
            # Native log rounds each duration independently to .001 ms.
            assert abs(sum(times)-gpu[group+"_ms"])<=len(times)*.000501


def exercise(work,command):
    check_comparison(work,command)
    folder=work/"timings"
    folder.mkdir()
    source=folder/"scene.mote"
    doc=json.loads((ROOT/"fixtures/studio.mote").read_text())
    doc.update(width=32,height=24)
    source.write_text(json.dumps(doc))
    out=folder/"direct"
    log=command("render",source,"--backend","metal","--spp","65","--aovs","geometry","--format","raw","--output",out)
    direct=json.loads((out/"result.json").read_text())
    verify(direct,log)
    assert not direct["performance"]["metal"]["acceleration_reused"]
    with subprocess.Popen([ROOT/"build/mote-render","--preview-session"],cwd=folder,text=True,
                          stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        try:
            # First draw builds, second reuses, a changed vertex invalidates.
            for i in range(3):
                if i==2:
                    doc["meshes"][0]["vertices"][0][0]-=.1
                    source.write_text(json.dumps(doc))
                proc.stdin.write("65 42 geometry\n")
                proc.stdin.flush()
                lines=[]
                for line in proc.stdout:
                    lines.append(line)
                    if line.startswith("complete "):
                        break
                dest=folder/f"draw-{i}"
                (folder/"out").rename(dest)
                info=json.loads((dest/"result.json").read_text())
                verify(info,"".join(lines))
                assert info["performance"]["metal"]["acceleration_reused"]==(i==1)
                if i<2:
                    assert (dest/"frame.rgba").read_bytes()==(out/"frame.rgba").read_bytes()
                print(f"Profile draw {i} setup {info['performance']['setup_ms']:.3f} ms "
                      f"GPU beauty {info['performance']['metal']['beauty_ms']:.3f} ms")
        finally:
            proc.stdin.close()
            assert proc.wait(timeout=10)==0


def check_comparison(work,command):
    import struct
    def make(name,w,h,rows):
        folder=work/name
        folder.mkdir()
        (folder/"result.json").write_text(json.dumps(dict(width=w,height=h)))
        (folder/"frame.rgba").write_bytes(b"".join(struct.pack("<4f",*r) for r in rows))
        return folder
    dark=[(0,0,0,1)]*6
    pixels=[(0,1,0,1)]*6
    changed=pixels.copy()
    changed[2]=(0,3,0,1)
    changed[4]=(3,0,4,1)
    a=make("a",3,2,pixels)
    b=make("b",3,2,changed)
    black=make("black",3,2,dark)
    def compare(x,y,*args):
        return json.loads(command("compare",x,y,*args))
    result=compare(a,b)
    assert result["region"]==[0,0,3,2] and result["pixels"]==6 and result["different_pixels"]==2
    assert result["peak"]==dict(x=1,y=1,channel="B") and result["max_absolute"]==4
    assert result["bias_rgb"]==[.5,1/6,4/6]
    assert result["rmse_rgb"]==[math.sqrt(x/6) for x in (9,5,16)]
    assert result["relative_l2"]==math.sqrt(5) and result["rmse"]==math.sqrt(30/18)
    crop=compare(b,a,"--region","1","1","2","1")
    assert crop["peak"]==result["peak"] and crop["different_pixels"]==1
    assert crop["bias_rgb"]==[-1.5,.5,-2] and crop["relative_l2"]==1
    assert compare(black,b)["relative_l2"] is None
    matched=compare(black,black)
    assert matched["relative_l2"]==0 and matched["peak"] is None and not matched["different_pixels"]
    for other in [make("reshaped",2,3,dark),make("short",3,2,dark[:-1]),make("long",3,2,dark*2),
                  make("nan",3,2,dark[:-1]+[(float("nan"),0,0,1)]),make("badalpha",3,2,[(0,0,0,0)]*6)]:
        command("compare",a,other,fail=True)
    for region in ((0,0,0,1),(1,0,3,1),(-1,0,2,1),(0,1,1,4294967295)):
        command("compare",a,b,"--region",*map(str,region),fail=True)
    print("Linear RGB, signed bias, peak location, crops, black reference and malformed buffers PASS")
