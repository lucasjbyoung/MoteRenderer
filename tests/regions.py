"""Independent row-wise crops. Check the original full film before display conversion."""
from pathlib import Path
import json
import runpy
import subprocess
import sys

from mcp_client import Client

ROOT = Path(__file__).resolve().parents[1]
STUDIO = ROOT/"fixtures/studio.mote"
SOLSTICE = ROOT/"fixtures/solstice.mote"


def crop(data, stride, width, box):
    x,y,w,h = box
    return b"".join(data[(r*width+x)*stride:(r*width+x+w)*stride] for r in range(y,y+h))


def exercise(work,command):
    native = json.loads(command("schema"))["render_region"]
    assert native["region_scale"]["default"] == 1 and native["region_scale"]["enum"] == [1,2,4]
    assert "default" not in native["region"]
    lens = json.loads(STUDIO.read_bytes())
    lens["camera"].update(radius=.07,focus=3,shift=[.13,-.04])
    source = work/"shifted.mote"
    source.write_text(json.dumps(lens))
    mapped=runpy.run_path(str(ROOT/"fixtures/weave.py"))["scene"]()
    mapped["meshes"][0]["refinement"]=dict(strategy="adaptive",levels=5,target_edge_pixels=13)
    cloth=work/"region-weave.mote"
    cloth.write_text(json.dumps(mapped))

    def check(label,path,backend,width,height,box,scale,passes,spp,*extras):
        name = f"region-{label}-{backend}"
        full,part = work/(name+"-full"),work/(name+"-part")
        flags = ["--format","raw","--aovs",passes,"--backend",backend,"--seed","42","--spp",str(spp),*extras]
        def render(dest,w,h,*args):
            command("render",path,"--output",dest,"--width",str(w),"--height",str(h),*flags,*args)
            return json.loads((dest/"result.json").read_bytes())
        full_report = render(full,width*scale,height*scale)
        assert "region_stats" not in full_report
        region = ["--region",*map(str,box)]
        if scale!=1:
            region.extend(["--region-scale",str(scale)])
        result = render(part,width,height,*region)
        x,y,w,h = [a*scale for a in box]
        assert result["region"]==box and result["region_scale"]==scale
        assert result["region_stats"]==dict(base_width=width,base_height=height,
            film_width=width*scale,film_height=height*scale,origin_x=x,origin_y=y,width=w,height=h)
        assert (result["width"],result["height"])==(w,h)
        if path==cloth:
            a,b = full_report["refinement_stats"],result["refinement_stats"]
            assert b["triangles"]==a["triangles"]>2 and b["vertices"]==a["vertices"]
        for fmt,stride in dict(rgba=16,geom=32,motion=20,stats=16).items():
            f = full/("frame."+fmt)
            if not f.exists():
                assert fmt!="rgba"
                continue
            a = (part/f.name).read_bytes()
            assert len(a)==stride*w*h
            assert a==crop(f.read_bytes(),stride,width*scale,[x,y,w,h]),(name,fmt)
        print(name, passes, "exact crop PASS")
        return part

    for backend in ("metal","cpu"):
        for label,box in [("corner",[40,30,1,1]),("first",[0,0,15,9]),("whole",[0,0,41,31])]:
            check(label,source,backend,41,31,box,1,"geometry",9,"--filter","tent")
        check("adaptive",source,backend,53,41,[7,11,21,17],2,"all",37,
              "--noise-permille","115","--filter","gaussian","--min-spp","2")
        check("motion",ROOT/"fixtures/motion.mote",backend,60,42,[5,8,44,30],2,"motion",8,
              "--time","2.5","--seed-mode","per_frame","--shutter",
              '{"open":-0.2,"close":0.2,"slices":4,"pattern":"stratified"}')
        check("weave",cloth,backend,65,33,[22,11,16,14],2,"geometry",4)
        check("hair",ROOT/"fixtures/reeds.mote",backend,40,30,[10,3,22,21],4,"geometry",4)
    check("queue",STUDIO,"metal",521,509,[39,19,57,31],1,"all",35,
          "--noise-permille","170","--min-spp","1","--pilot-spp","4")
    # Keep both dispatches above the compaction threshold with different strides.
    check("compact",STUDIO,"metal",533,519,[9,3,516,511],1,"all",35,
          "--noise-permille","170","--min-spp","1","--pilot-spp","4")
    if "openpbr=1" in command("info"):
        lens["materials"][1]=dict(kind="open_pbr_surface",inputs=dict(base_color=[.5,.2,.1]))
        source.write_text(json.dumps(lens))
        check("layered",source,"metal",37,23,[1,1,31,19],2,"all",4)
    box = [17,9,35,27]
    part = check("mist",SOLSTICE,"metal",80,50,box,2,"geometry",16)
    from fog import COLOUR
    tinted=json.loads(SOLSTICE.read_bytes())
    tinted["medium"].update(COLOUR)
    window=work/"rgb.mote"
    window.write_text(json.dumps(tinted))
    for backend in ("metal","cpu"):
        check("rgb",window,backend,80,50,box,2,"all",32,"--noise-permille","50")
    tinted["medium"]["density"]=dict(profile="billows",scale=1.5)
    window.write_text(json.dumps(tinted))
    for backend in ("metal","cpu"):
        check("density",window,backend,80,50,box,2,"all",32,"--noise-permille","50")
    tinted["medium"]["density"]=dict(profile="wisps",scale=1.5,storage="sparse")
    window.write_text(json.dumps(tinted))
    for backend in ("metal","cpu"):
        check("sparse",window,backend,80,50,box,2,"all",32,"--noise-permille","50")
    tinted["medium"]["rotation"]=[12,-25,18]
    window.write_text(json.dumps(tinted))
    for backend in ("metal","cpu"):
        check("rotated",window,backend,80,50,box,2,"all",32,"--noise-permille","50")
    tinted["animation"] = dict(start=1,end=49,tracks=[],density=dict(keys=[
        dict(time=1),dict(time=25.5,offset=[0,8,0]),dict(time=49,weight=0)]))
    window.write_text(json.dumps(tinted))
    for backend in ("metal","cpu"):
        check("moving-fog",window,backend,80,50,box,2,"motion",8,"--time","25.5",
              "--shutter",'{"open":-1,"close":1,"slices":4,"pattern":"midpoint"}')
    tinted["animation"]["density"]["velocity"] = dict(vector=[-.1,.18125,.05],scale=-1)
    window.write_text(json.dumps(tinted))
    for backend in ("metal","cpu"):
        check("wind",window,backend,80,50,box,2,"motion",8,"--time","24.5",
              "--shutter",'{"open":-1,"close":1,"slices":4,"pattern":"stratified"}')
    tinted["medium"]["temperature"]=dict(kelvin=2500,base_kelvin=1200,density_range=[.2,1.2])
    window.write_text(json.dumps(tinted))
    for backend in ("metal","cpu"):
        check("thermal",window,backend,80,50,box,2,"motion",8,"--time","24.5",
              "--hit-order","stable","--shutter",'{"open":-1,"close":1,"slices":4,"pattern":"stratified"}')
    for args in [["--region","1","2","3"],["--region-scale","2"],["--region","0","0","0","1"],
                 ["--region","0","0","1","1","--region-scale","3"],["--region","-1","0","1","1"],
                 ["--region","1","0","4294967295","1"],["--region","159","119","1","2"],
                 ["--region","0","0","1","1","--region-scale","4","--width","4097","--height","5"]]:
        command("validate",STUDIO,*args,fail=True)
    with subprocess.Popen([sys.executable,ROOT/"tools/mote_mcp.py","--scene",SOLSTICE],
                          cwd=work,text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        try:
            c = Client(proc)
            c.send("initialize",dict(protocolVersion="2025-11-25",capabilities={},
                                     clientInfo=dict(name="region-test",version="1")))
            c.send("notifications/initialized",notify=True)
            assert c.call("describe",section="render_region")["render_region"]==native
            args=dict(scene="solstice",width=80,height=50,spp=16,seed=42,aovs="geometry",format="raw")
            assert "region_stats" not in c.call("validate",**args)
            for bad in [dict(region_scale=2),dict(region=[0,1,1,0]),dict(region=[0,0,1,1],region_scale=3),
                        dict(region=[0,2,1]),dict(region=[0,0,81,1]),dict(region=[False,1,2,3])]:
                c.call("render",**args,**bad,error=True)
            # Limit actual film storage even when the virtual projection is large.
            large = dict(args,width=2048,height=2048)
            c.call("validate",**large,error=True)
            c.call("validate",**large,region=[0,0,513,512],region_scale=2,error=True)
            edge=c.call("validate",**large,region=[2047,2047,1,1],region_scale=4)
            assert edge["region_stats"]["origin_x"]==8188 and edge["settings"]["width"]==4
            config=dict(args,region=box,region_scale=2)
            report=c.call("validate",**config)
            info=json.loads((part/"result.json").read_bytes())["region_stats"]
            assert report["region_stats"]==info
            for _ in range(2):
                job=c.call("render",**config)
                status=c.wait(job["job"])
                assert status["state"]=="complete"
                for row in [report["settings"],job,status]:
                    assert row["region_stats"]==info and row["region"]==box and row["region_scale"]==2
                    assert row["width"]==70 and row["height"]==54
                for fmt in ("rgba","geom"):
                    assert c.read(job["job"],fmt)==(part/("frame."+fmt)).read_bytes()
            c.call("preset",action="save",job=job["job"],name="Region quality")
            saved=c.call("preset",action="inspect",name="Region quality")["document"]
            assert saved["settings"]["width"]==80 and saved["settings"]["height"]==50
            assert "region" not in saved["settings"]
        finally:
            proc.stdin.close()
            assert proc.wait(timeout=10)==0
    print("Region defaults, validation, film metadata, presets and exact CLI/MCP replay PASS")
