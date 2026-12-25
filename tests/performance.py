"""Reconcile structured telemetry with CLI command logs and preview reuse."""
import json
import math
from pathlib import Path
import runpy
import struct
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
        assert gpu["meshes_reused"]
        assert gpu["scratch_peak_bytes"]==gpu["acceleration_ms"]==gpu["acceleration_wall_ms"]==0
        assert gpu["acceleration_commands"]==0
    else:
        if gpu["meshes_reused"]:
            assert gpu["acceleration_commands"]==1
        else:
            assert gpu["acceleration_commands"]>=2
        assert gpu["acceleration_ms"]>0 and gpu["scratch_peak_bytes"]>0
        assert 0<gpu["acceleration_wall_ms"]<=perf["setup_ms"]
    shaders=gpu["shaders"]
    assert shaders["library_ms"]+shaders["pipeline_ms"]+gpu["acceleration_wall_ms"]<=info["render_ms"]
    for key,count in (("library","libraries"),("pipeline","pipelines")):
        wall_ms=shaders[key+"_ms"]
        assert wall_ms>=0 and shaders[count]>=0 and (wall_ms>0)==bool(shaders[count])
        if log is not None:
            lines=[line for line in log.splitlines() if line.startswith("Mote Metal "+key+" ")]
            assert len(lines)==shaders[count]
            measured=sum(float(line.split("wall=")[1].split()[0]) for line in lines)
            assert abs(measured-wall_ms)<=len(lines)*.000501
    if log is not None:
        builds=[line for line in log.splitlines() if line.startswith("AS meshes=")]
        assert len(builds)==int(not gpu["acceleration_reused"])
        if builds:
            assert int(builds[0].split("submissions=")[1])==gpu["acceleration_commands"]
            assert abs(float(builds[0].split("wall=")[1].split()[0])-gpu["acceleration_wall_ms"])<=.000501
        for group,prefix in (("beauty","Mote Metal samples="),("geometry","Mote Metal geometry ")):
            times=[float(line.split("command=")[1].split()[0]) for line in log.splitlines() if line.startswith(prefix)]
            assert len(times)==gpu[group+"_commands"]
            # Native log rounds each duration independently to .001 ms.
            assert abs(sum(times)-gpu[group+"_ms"])<=len(times)*.000501


def exercise(work,command):
    check_comparison(work,command)
    mesh_grid=runpy.run_path(str(ROOT/"fixtures/mesh_grid.py"))["scene"]
    for width,height,commands in ((8,4,2),(11,3,3),(13,5,4)):
        source=work/f"grid-{width}.mote"
        source.write_text(json.dumps(mesh_grid(width,height)))
        for backend in ("cpu","metal"):
            target=work/f"grid-{width}-{backend}"
            log=command("render",source,"--backend",backend,"--spp","4","--aovs","geometry",
                        "--format","raw","--output",target)
            report=json.loads((target/"result.json").read_text())
            verify(report,log)
            if backend=="metal":
                assert report["performance"]["metal"]["acceleration_commands"]==commands
            records=list(struct.iter_unpack("<4f4I",(target/"frame.geom").read_bytes()))
            assert [r[4] for r in records]==list(range(width*height,0,-1))
            assert all(abs(r[0]-1)<1.e-5 and r[5:]==(1,1,0) for r in records)
    print("32, 33 and 65 meshes, reverse instance order, axial depths and full ID coverage PASS")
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
    assert not direct["performance"]["metal"]["meshes_reused"]
    with subprocess.Popen([ROOT/"build/mote-render","--preview-session"],cwd=folder,text=True,
                          stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        try:
            # Introduce geometry output separately from geometry and shader reuse.
            for i,expected_commands in enumerate((2,0,0,2,1,0,1,1,1,2)):
                aovs="geometry" if i else "none"
                if i==3:
                    doc["meshes"][0]["vertices"][0][0]-=.1
                elif i==4:
                    doc["instances"][1]["transform"][3][0]+=.5
                elif i==5:
                    doc["instances"][1]["material"]=0
                elif i==6:
                    doc["instances"][1]["visibility"]={"camera":False}
                elif i==7:
                    doc["instances"][1]["mesh"]=0
                elif i==8:
                    doc["instances"].pop()
                elif i==9:
                    doc["meshes"][0]["indices"]=[1,2,3,1,3,0]
                if i>=3:
                    source.write_text(json.dumps(doc))
                    out=folder/f"fresh-{i}"
                    command("render",source,"--backend","metal","--spp","65","--aovs","geometry",
                            "--format","raw","--output",out)
                proc.stdin.write(f"65 42 {aovs}\n")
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
                gpu=info["performance"]["metal"]
                assert gpu["acceleration_commands"]==expected_commands
                assert gpu["acceleration_reused"]==(expected_commands==0)
                assert gpu["meshes_reused"]==(expected_commands<2)
                assert gpu["shaders"]["libraries"]==int(i==0)
                assert gpu["shaders"]["pipelines"]==int(i<2)
                assert (dest/"frame.rgba").read_bytes()==(out/"frame.rgba").read_bytes()
                if i:
                    assert (dest/"frame.geom").read_bytes()==(out/"frame.geom").read_bytes()
                print(f"Profile draw {i} setup {info['performance']['setup_ms']:.3f} ms "
                      f"GPU beauty {info['performance']['metal']['beauty_ms']:.3f} ms")
        finally:
            proc.stdin.close()
            assert proc.wait(timeout=10)==0


def check_comparison(work,command):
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
