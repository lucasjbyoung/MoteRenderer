"""Full frozen-resource route for MaterialX interface and geometry tokens."""
from array import array
import json
import math
from pathlib import Path
import subprocess
import sys
import time

from mcp_client import Client

ROOT=Path(__file__).resolve().parents[1]


def exercise(work,command):
    source=work/"tokens.mote"
    source.write_bytes(subprocess.check_output([sys.executable,ROOT/"fixtures/tokens.py"]))
    fixture=ROOT/"fixtures/tokens.mtlx"
    text=fixture.read_text()
    def cli(mode,*args):
        return json.loads(subprocess.check_output([ROOT/"build/pbr/env/bin/python",ROOT/"tools/materialx_io.py",
                          mode,fixture,"--scene",source,*args]))
    def bindings(first,second,offset):
        return [dict(node=f"bands__swatch@{finish}-{i+1}.exr",index=offset+i)
                for i,finish in enumerate((first,second))]

    with subprocess.Popen([sys.executable,ROOT/"tools/mote_mcp.py","--scene",source],cwd=work,
                          text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as p:
        try:
            c=Client(p)
            c.send("initialize",dict(protocolVersion="2025-11-25",capabilities={},clientInfo=dict(name="tokens",version="1")))
            c.send("notifications/initialized",notify=True)
            def mx(action,**args):
                return c.call("materialx",scene="tokens",action=action,**args)
            def image(rev,backend):
                job=c.call("render",scene="tokens",revision=rev,spp=16,format="raw",backend=backend)["job"]
                assert c.wait(job)["state"]=="complete"
                return c.read(job,"rgba")
            spec=c.call("describe",section="openpbr")["openpbr"]["looks"]["filename_tokens"]
            assert spec["binding"]=="node@resolved_label" and not spec["read_files"]
            info=mx("looks",xml=text)
            assert info==cli("looks")
            assert info["token_defaults"][0]["value"]=="1" and info["geometry_tokens"][0]["collection"]=="prop"
            assert info["interface_tokens"]["bands"][0]["value"]=="cream"
            assert info["variant_tokens"]["palette"]["cool"][0]["value"]=="jade"
            initial=bindings("cream","cream",0)
            changed=bindings("rust","jade",2)
            for look,expected in (("neutral",initial),("studio",changed)):
                report=mx("inspect",xml=text,look=look)
                assert report==cli("inspect","--look",look)
                assert [v["node"] for v in report["images"]]==[b["node"] for b in expected]
                assert [v["geometry_tokens"]["part"] for v in report["materials"].values()]==["1","2"]
            override=mx("inspect",xml=text,look="studio",variants=[{"set":"palette","variant":"cool"}])
            assert [v["file"] for v in override["images"]]==["jade-1.exr","jade-2.exr"]
            for a,b in [('value="2"','value="2.1"'),('value="rust"','value="[finish]"'),('name="part" type="integer" value="2"',
                         'name="part" type="string" value="2"'),('name="palette"','name="palette" node=""'),
                        ('[finish]','[missing]'),('&lt;part&gt;','&lt;unassigned&gt;'),
                        ('collection="prop"','collection="unknown"'),('value="jade"','value="'+"a"*129+'"')]:
                mx("inspect",xml=text.replace(a,b),look="studio",error=True)
            for bad in (initial,changed[:1],changed+[dict(node="unused",index=1)],changed*2,
                        [dict(b,index=5) for b in changed]):
                mx("apply",xml=text,look="studio",bindings=bad,error=True)
            assert not c.call("info")["revisions"]
            first=mx("apply",xml=text,look="neutral",bindings=initial)["revision"]
            start=time.monotonic()
            edited=mx("apply",xml=text,look="studio",bindings=changed)["revision"]
            elapsed=1000*(time.monotonic()-start)
            args=[v for b in changed for v in ("--bind",f"{b['node']}={b['index']}")]
            doc=cli("apply","--look","studio",*args)
            assert json.loads(c.snapshot("tokens",edited))==doc
            for i,index in enumerate((2,3)):
                assert doc["materials"][doc["instances"][i]["material"]]["nodes"]["bands__swatch"]["inputs"]["texture"]==index
            out=mx("export",look="resolved",revision=edited)
            replay=mx("apply",xml=out["xml"],look="resolved",bindings=out["bindings"])["revision"]
            frozen=work/"bound.mote"
            frozen.write_text(json.dumps(doc))
            results=[]
            for backend in ("cpu","metal"):
                pixels=image(edited,backend)
                folder=work/("bound-"+backend)
                command("render",frozen,"--spp","16","--backend",backend,"--format","raw","--output",folder)
                assert pixels==(folder/"frame.rgba").read_bytes()==image(replay,backend)
                assert pixels!=image(first,backend)
                results.append(array("f",pixels))
            a,b=results
            error=math.sqrt(math.fsum((x-y)**2 for i,(x,y) in enumerate(zip(a,b)) if i%4!=3)/
                            math.fsum(x*x for i,x in enumerate(a) if i%4!=3))
            assert error<.01
            print(f"MaterialX token graphs, binding isolation and XML replay CPU/Metal L2 {error:.8g}, apply {elapsed:.3f} ms PASS")
            assert spec["variant_scope"]==["node","nodedef"]
            fixture=ROOT/"fixtures/shader_tokens.mtlx"
            xml=fixture.read_text()
            scoped=mx("looks",xml=xml)
            assert scoped==cli("looks")
            assert scoped["variant_sets"]["profile"]["definitions"]==["ND_displacement_float"]
            assert scoped["variant_sets"]["pigment"]["nodes"]==["open_pbr_surface"]
            assert mx("inspect",look="studio",xml=xml)==cli("inspect","--look","studio")
            def labels(content):
                return [item["file"] for item in mx("inspect",look="studio",xml=content)["images"]]
            assert labels(xml)==["jade.exr","slate.exr"]
            assert labels(xml.replace('node="open_pbr_surface"','node="surface_unlit"'))==["cream.exr","slate.exr"]
            restricted=xml.replace('node="open_pbr_surface"','node="surface_unlit, open_pbr_surface" nodedef="ND_open_pbr_surface_surfaceshader"')
            assert labels(restricted)==labels(xml)
            assert labels(restricted.replace("ND_open_pbr_surface_surfaceshader","ND_displacement_float"))==["cream.exr","slate.exr"]
            unscoped=xml.replace(' node="open_pbr_surface"',"").replace(' nodedef="ND_displacement_float"',"")
            assert labels(unscoped)==["slate.exr"]
            mx("inspect",look="studio",xml=unscoped.replace('type="string" value="slate"',
                                                           'type="integer" value="3"'),error=True)
            def slot(name,index):
                return dict(node=f"bands__swatch@{name}.exr",index=index)
            jade,slate,cream=slot("jade",3),slot("slate",2),slot("cream",0)
            mx("apply",look="studio",xml=xml,bindings=[jade],error=True)
            initial=mx("apply",look="neutral",xml=xml,bindings=[cream])["revision"]
            start=time.monotonic()
            low=mx("apply",look="studio",xml=xml,bindings=[jade,slate])["revision"]
            elapsed=1000*(time.monotonic()-start)
            assert json.loads(c.snapshot("tokens",low))==cli("apply","--look","studio",
                "--bind",jade["node"]+"=3","--bind",slate["node"]+"=2")
            high=mx("apply",look="studio",xml=xml,bindings=[jade,cream],
                    variants=[dict(set="profile",variant="high")])["revision"]
            out=mx("export",look="split",revision=low)
            replay=mx("apply",look="split",xml=out["xml"],bindings=out["bindings"])["revision"]
            def render(rev,backend):
                job=c.call("render",scene="tokens",revision=rev,spp=16,format="raw",aovs="geometry",backend=backend)["job"]
                assert c.wait(job)["state"]=="complete"
                return c.read(job,"rgba"),c.read(job,"geom")
            for backend in ("cpu","metal"):
                base,original=render(initial,backend)
                tinted,tall=render(high,backend)
                coloured,short=render(low,backend)
                assert original==tall and base!=tinted
                assert short!=tall and tinted!=coloured
                assert (coloured,short)==render(replay,backend)
            print(f"Shader-specific token bindings, separate tint and relief, CLI/MCP exact replay apply {elapsed:.3f} ms PASS")
        finally:
            p.stdin.close()
            assert p.wait(timeout=10)==0
