"""Public API tests for independent visibility, MaterialX look binding and replay."""
from array import array
import json
from pathlib import Path
import subprocess
import sys

from mcp_client import Client

ROOT=Path(__file__).resolve().parents[1]
STUDIO=ROOT/"fixtures/studio.mote"


def exercise(work,command,pbr):
    with subprocess.Popen([sys.executable,ROOT/"tools/mote_mcp.py","--scene",STUDIO],cwd=work,text=True,
                          stdin=subprocess.PIPE,stdout=subprocess.PIPE) as p:
        try:
            c=Client(p)
            c.send("initialize",dict(protocolVersion="2025-11-25",capabilities={},clientInfo=dict(name="rays",version="1")))
            c.send("notifications/initialized",notify=True)
            def call(name,rev=0,**args):
                return c.call(name,scene="studio",revision=rev,**args)
            def frame(rev,backend="metal"):
                job=call("render",rev,backend=backend,format="raw",aovs="geometry",spp=16)["job"]
                assert c.wait(job)["state"]=="complete"
                return c.read(job,"rgba"),c.read(job,"geom")

            path="/instances/1/visibility"
            def edit(value,rev=0,op="add",key=path,error=False):
                result=call("edit",rev,changes=[dict(op=op,path=key,value=value)],error=error)
                if not error:
                    return result["revision"]
            def read(rev):
                return call("inspect",rev,path=path,view="resolved")["value"]

            schema=c.call("describe")
            default=dict(camera=True,shadow=True,secondary=True)
            fields=schema["snapshot"]["properties"]["instances"]["items"]["properties"]["visibility"]["properties"]
            assert {k:v["default"] for k,v in fields.items()}==read(0)==default
            for invalid in (False,None,dict(viewer=False),dict(shadow="false"),dict(secondary=0),dict(camera=1)):
                edit(invalid,error=True)
            assert not c.call("info")["revisions"]
            plain=frame(0)
            assert frame(edit(1,key="/instances/1/mask"))==plain
            disabled=edit(0,key="/instances/1/mask")
            assert path in call("validate",disabled)["inactive"]
            removed=frame(disabled)
            assert frame(edit(default,disabled))==removed
            assert 2 in array("I",plain[1])[4::8] and 2 not in array("I",removed[1])[4::8]
            for key in default:
                rev=edit({key:False})
                assert read(rev)==dict(default,**{key:False})
                changed=frame(rev)
                assert changed[0]!=plain[0] and (changed[1]!=plain[1])==(key=="camera")
                assert frame(edit(True,rev,"replace",path+"/"+key))==plain
                scene=work/f"visibility-{key}.mote"
                scene.write_bytes(c.snapshot("studio",rev))
                for backend in ("cpu","metal"):
                    dest=work/(scene.stem+"-"+backend)
                    command("render",scene,"--spp","16","--backend",backend,"--format","raw","--output",dest,"--aovs","geometry")
                    assert ((dest/"frame.rgba").read_bytes(),(dest/"frame.geom").read_bytes())==(
                        changed if backend=="metal" else frame(rev,backend))
            print("Visibility defaults, invalid edits, mask gating, camera AOVs, direct and bounce changes, exact replay PASS")
            if not pbr:
                return
            def mx(action,rev=0,**args):
                return call("materialx",rev,action=action,**args)
            text=(ROOT/"fixtures/visibility.mtlx").read_text()
            assert set(schema["openpbr"]["looks"]["visibility"])==set(default)
            assert len(mx("looks",xml=text)["visibility"]["shadow_only"])==2
            for old,new in [('vistype="camera"','vistype="illumination"'),('visible="false"','visible="0"'),
                            ('vistype="camera"','viewergeom="/viewer"'),('collection="prop"','geom="/absent"'),
                            ('collection="prop"','collection="missing"'),('collection="prop"','collection="prop" geom="/"')]:
                mx("apply",xml=text.replace(old,new),look="shadow_only",error=True)
            assert mx("apply",xml=text,look="floating",dry_run=True)["revision"] is None
            for name,values in (("shadow_only",dict(camera=False,secondary=False)),("absent",dict.fromkeys(default,False)),
                                ("floating",dict(camera=True,secondary=False,shadow=False)),("hidden",dict.fromkeys(default,False))):
                report=mx("inspect",xml=text,look=name)
                assert report["visibility"]==[dict(instance=1,path="/instances/i1",values=values)] and report["unchanged"]==[0]
                rev=mx("apply",xml=text,look=name)["revision"]
                assert read(rev)=={**default,**values}
                out=frame(rev)
                if name=="shadow_only":
                    assert out[1]==removed[1] and out[0]!=removed[0]
                if name in ("absent","hidden"):
                    assert out==removed
                if name=="floating":
                    assert out[1]==plain[1] and out[0]!=plain[0]
                cli=subprocess.check_output([ROOT/"build/pbr/env/bin/python",ROOT/"tools/materialx_io.py","apply",
                        ROOT/"fixtures/visibility.mtlx","--scene",STUDIO,"--look",name])
                assert json.loads(cli)==json.loads(c.snapshot("studio",rev))
            assert schema["openpbr"]["looks"]["visibility_only_export"]
            mx("export",visibility_only=True,error=True)
            mx("apply",xml=text,look="shadow_only",visibility_only=True,error=True)
            shadow=mx("apply",xml=text,look="shadow_only")["revision"]
            standalone=mx("export",shadow,visibility_only=True,look="flags")["xml"]
            assert standalone.count("<visibility ")==6 and "materialassign" not in standalone
            frozen=work/"flags.mote"
            frozen.write_bytes(c.snapshot("studio",shadow))
            xml=subprocess.check_output([ROOT/"build/pbr/env/bin/python",ROOT/"tools/materialx_io.py","export",
                                         "--scene",frozen,"--look","flags","--visibility-only"],text=True)
            assert xml.strip()==standalone.strip()
            archive=mx("apply",look="flags",xml=standalone)["revision"]
            assert read(archive)==read(shadow) and frame(archive)==frame(shadow)
            # Export a combined material and visibility look over shared graphs.
            paint=(ROOT/"fixtures/editions.mtlx").read_text()
            parent=mx("apply",xml=paint,look="gallery")["revision"]
            rev=mx("apply",parent,xml=text,look="shadow_only")["revision"]
            xml=mx("export",rev,look="out")["xml"]
            assert 'vistype="camera"' in xml and 'vistype="secondary"' in xml
            replay=mx("apply",xml=xml,look="out")["revision"]
            assert read(replay)==read(rev)
            for backend in ("cpu","metal"):
                assert frame(replay,backend)==frame(rev,backend)
            print("MaterialX visibility-only looks, inheritance, precedence, CLI, combined XML and MCP replay PASS")
        finally:
            p.stdin.close()
            assert p.wait(timeout=10)==0
