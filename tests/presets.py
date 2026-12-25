"""Render profile portability, session isolation and real frame replay."""
from contextlib import contextmanager
import json
from pathlib import Path
import subprocess
import sys

from mcp_client import Client

ROOT = Path(__file__).resolve().parents[1]
STUDIO = ROOT / "fixtures/studio.mote"


@contextmanager
def server(work, *options):
    with subprocess.Popen([sys.executable, ROOT/"tools/mote_mcp.py", *options],
                          cwd=work, text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as p:
        try:
            c = Client(p)
            c.send("initialize", dict(protocolVersion="2025-11-25", capabilities={},
                                      clientInfo=dict(name="preset-test", version="1")))
            c.send("notifications/initialized", notify=True)
            yield c
        finally:
            p.stdin.close()
            assert p.wait(timeout=10) == 0


def exercise(work, command):
    work = work/"preset-tests"
    work.mkdir()
    store = work/"store"
    store.mkdir()
    def build(name, *args):
        return json.loads(command("preset", name, *args))

    schema = json.loads(command("schema"))
    spec = schema["preset"]
    assert len(spec["builtins"]) == 4
    for doc in spec["builtins"]:
        name = doc["name"]
        assert build(name, "--preset", name) == doc
        assert "width" not in doc["settings"]
    defaults = build("Native")
    assert defaults["settings"] == {k:v["default"] for k,v in schema["render"].items() if "default" in v}
    configured = dict(width=96, height=72, backend="metal", filter="tent", filter_radius=1200, seed_mode="per_frame", sampler="independent", hit_order="stable", light_sampling="uniform",
                      depth=6, roulette=5, seed=4294967295, spp=16, min_spp=3, pilot_spp=7, noise_permille=70,
                      format="all", aovs="all")
    assert configured.keys() == schema["render"].keys()
    flags = [v for k,val in configured.items() for v in ("--"+k.replace("_","-"),str(val))]
    custom = build("Dailies", *flags)
    assert custom == dict(name="Dailies",version=1,settings=configured)
    src = work/"local.motepreset"
    legacy = dict(configured)
    for key in ("hit_order","filter","filter_radius","seed_mode"):
        del legacy[key]
    src.write_text(json.dumps(dict(custom,settings=legacy)))
    assert json.loads(command("preset-check",src))["settings"] == dict(legacy,hit_order="fast",filter="box",filter_radius=0,seed_mode="locked")
    src.write_text(json.dumps(custom))
    assert json.loads(command("preset-check",src)) == custom
    assert build("New","--seed","55","--preset",src)["settings"] == dict(configured, seed=55)
    inherited = build("Same size","--preset",src,"--scene-size")
    assert inherited["settings"] == {k:v for k,v in configured.items() if k not in ("width","height")}
    for controls in (("--width","1"), ("--width","10000","--height","10000"), ("--spp","1"),
                     ("--scene-size","--width","96","--height","72"), ("--preset","Draft")):
        command("validate",STUDIO,"--preset",src,*controls,fail=True)
    for name in ("", " whitespace", "row\nbreak", "x"*65):
        command("preset",name,fail=True)
    broken = work/"broken.motepreset"
    for doc in ([],None,{},dict(custom,version=True),dict(custom,version=2),dict(custom,output="bad"),
                dict(custom,settings={}),dict(custom,settings=dict(configured,spp=True)),
                dict(custom,settings=dict(configured,spp=3.5)),dict(custom,settings=dict(configured,backend="gpu")),
                dict(custom,settings=dict(configured,foo=1))):
        broken.write_text(json.dumps(doc))
        command("preset-check",broken,fail=True)
        command("render",STUDIO,"--preset",broken,"--output",work/"invalid",fail=True)
        assert not (work/"invalid").exists()
    broken.write_bytes(b" "*16385)
    command("preset-check",broken,fail=True)
    if not spec["auxiliary_images"]:
        command("preset","Bad","--preset",src,"--format","images",fail=True)

    def frame(label,*args):
        out = work/label
        command("render",STUDIO,*args,"--output",out)
        return {p.suffix[1:] if p.name.count(".")==1 else p.name[6:]: p.read_bytes()
                for p in out.glob("frame.*")}
    direct = {}
    for backend in ("metal","cpu"):
        args = ["--backend",backend]
        direct[backend] = frame("saved-"+backend,"--preset",src,*args)
        plain = flags.copy()
        plain[plain.index("metal")] = backend
        assert frame("direct-"+backend,*plain) == direct[backend]
        assert {"rgba","stats","geom","png"} <= direct[backend].keys()
    assert frame("changed","--preset",src,"--seed","33")["rgba"] != direct["metal"]["rgba"]
    assert json.loads((work/"saved-metal"/"result.json").read_text()).items() >= configured.items()
    with server(work, "--preset", src) as c:
        src.unlink()
        tools = {t["name"]:t for t in c.send("tools/list")["tools"]}
        assert "mote_preset" in tools
        assert c.call("describe",section="preset")["preset"] == spec
        assert c.call("preset",action="inspect",name="Dailies")["document"] == custom
        assert c.call("preset",action="list") == c.call("info")["presets"]
        assert not c.call("info")["presets"]["persistent"]
        assert c.call("preset",action="save",base="Dailies",name="Copy",dry_run=True)["saved"] == []
        assert c.call("preset",action="save",base="Dailies",name="Copy")["saved"] == ["Copy"]
        for args in (dict(name="Copy"),dict(name="Dailies",replace=True),dict(name="Draft"),
                     dict(name="X",settings={"spp":True}),dict(name="X",settings={"height":5}),
                     dict(name="X",settings={"backend":"test"}),dict(name="X",settings={"spp":1},base="Adaptive"),
                     dict(name="X",path="evil"),dict(document=dict(custom,version=False))):
            c.call("preset",action="save",error=True,**args)
        c.call("preset",action="remove",name="Dailies",error=True)
        c.call("validate",scene="studio",preset="Copy",height=32,error=True)
        c.call("render",scene="studio",preset="missing",error=True)
        c.call("validate",scene="studio",preset="Copy",width=2000,height=2000,error=True)
        size = c.call("validate",scene="studio",preset="Copy",scene_size=True)["settings"]
        scene = json.loads(STUDIO.read_bytes())
        assert all(size[k] == scene[k] for k in ("width","height"))
        for backend in direct:
            args = dict(scene="studio",preset="Copy",backend=backend)
            val = c.call("validate",**args)["settings"]
            assert dict(configured,backend=backend).items() <= val.items()
            job = c.call("render",**args)["job"]
            assert c.wait(job)["state"] == "complete"
            for ext, expected in direct[backend].items():
                assert c.read(job,ext) == expected, (backend,ext)
            captured = c.call("preset",action="save",name="Job "+backend,job=job)["document"]
            assert captured["settings"] == dict(configured,backend=backend)
            for args in (dict(base="Draft"),dict(settings={"width":42}),dict(document=custom)):
                c.call("preset",action="save",name="Bad job",job=job,error=True,**args)
    with server(work, "--preset-store", store) as c:
        c.call("preset",action="inspect",name="Copy",error=True)
        assert c.call("preset",action="save",document=custom)["persistent"]
        result = c.call("preset",action="save",name="Dailies",base="Dailies",replace=True,settings={"seed":99})
        assert result["document"]["settings"] == dict(configured,seed=99)
    with server(work, "--preset-store", store) as c:
        assert c.call("preset",action="inspect",name="Dailies")["document"] == result["document"]
        assert c.call("preset",action="remove",name="Dailies",dry_run=True)["saved"] == ["Dailies"]
        assert c.call("preset",action="remove",name="Dailies")["saved"] == []
        c.call("preset",action="save",name="Editable")
        path = next(store.iterdir())
        path.write_text("changed")
        c.call("preset",action="remove",name="Editable",error=True)
        assert path.read_text() == "changed"
    print("Preset defaults, all 15 controls, CPU/Metal files, frozen MCP replay and durable store PASS")
