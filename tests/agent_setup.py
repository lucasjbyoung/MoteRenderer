"""Exercise exactly the installed MCPB command, outside the project directory."""
import json
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import zipfile

from mcp_client import Client

ROOT=Path(__file__).resolve().parents[1]


def session(argv,folder,scenes,version=None):
    with subprocess.Popen(argv,cwd=folder,text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        try:
            c=Client(proc)
            hello=c.send("initialize",dict(protocolVersion="2025-11-25",capabilities={},
                                           clientInfo=dict(name="mote-agent-setup",version="1")))
            if version:
                assert hello["serverInfo"]["version"]==version
            assert "prompts" in hello["capabilities"]
            c.send("notifications/initialized",notify=True)
            before=c.call("info")
            assert before["scenes"]==scenes
            prompts=c.send("prompts/list",{})["prompts"]
            assert {p["name"] for p in prompts}=={"first-light","compare-samples","glass-study","preset-review"}
            for prompt in prompts:
                reply=c.send("prompts/get",dict(name=prompt["name"],arguments=dict(scene=scenes[-1])))
                msg=reply["messages"][0]
                assert msg["role"]=="user" and json.dumps(scenes[-1]) in msg["content"]["text"]
            c.send("prompts/get",dict(name="missing",arguments={}),error=-32602)
            for args in [{},dict(scene="../private"),dict(scene=[]),dict(scene=scenes[0],extra="bad")]:
                c.send("prompts/get",dict(name="first-light",arguments=args),error=-32602)
            assert c.call("info")==before
            c.call("validate",scene=scenes[-1],preset="Balanced")
            job=c.call("render",scene=scenes[-1],width=64,height=40,spp=8,format="images")["job"]
            assert job==1 and c.wait(job)["state"]=="complete"
            assert c.read(job,"png").startswith(b"\x89PNG")
            print("MCP prompts, render and PNG PASS",scenes)
        finally:
            proc.stdin.close()
            assert proc.wait(timeout=10)==0


with tempfile.TemporaryDirectory(dir=ROOT/"build",prefix="Agents ") as tmp:
    folder=Path(tmp)
    chosen=folder/"my-test.mote"
    chosen.write_bytes((ROOT/"fixtures/tidepool.mote").read_bytes())
    def config(key,*args):
        return subprocess.check_output([sys.executable,ROOT/"tools/mcp_config.py",key,*args],cwd=folder,text=True)
    entry=json.loads(config("json"))["mcpServers"]["mote"]
    argv=[entry["command"],*entry["args"]]
    assert json.loads(config("zed"))["context_servers"]["mote"]==entry
    assert json.loads(config("vscode-local"))["servers"]["mote"]==dict(entry,type="stdio")
    for key in ("codex","claude-code","copilot"):
        parts=shlex.split(config(key))
        assert parts[parts.index("--")+1:]==argv
    assert json.loads(config("json","--scene",chosen))["mcpServers"]["mote"]["args"][-1]==str(chosen)
    from native_fbx import write
    source=folder/"gallery.fbx"
    write(source)
    assert json.loads(config("json","--scene",source))["mcpServers"]["mote"]["args"][-1]==str(source)
    session(argv,folder,["studio","tidepool"])
    for mode in ("Scene","Examples"):
        dst=folder/("Extension "+mode)
        with zipfile.ZipFile(ROOT/"mcp"/("Mote-"+mode+".mcpb")) as bundle:
            assert sorted(bundle.namelist())==["LICENSE","manifest.json","server/launch.py"]
            bundle.extractall(dst)
        manifest=json.loads((dst/"manifest.json").read_bytes())
        launch=manifest["server"]["mcp_config"]
        args=[s.replace("${__dirname}",str(dst)).replace("${user_config.checkout}",str(ROOT))
              .replace("${user_config.scene}",str(chosen)) for s in launch["args"]]
        command=[launch["command"],*args]
        session(command,folder,["my-test"] if mode=="Scene" else ["studio","tidepool"],manifest["version"])
        if mode=="Scene":
            command[-1]=str(source)
            session(command,folder,["gallery"],manifest["version"])
            for kind in ("glb","gltf","obj","ply","stl"):
                dest=folder/kind
                subprocess.run([ROOT/"build/mote-render","export-scene",ROOT/"fixtures/studio.mote",
                                "--format",kind,"--allow-lossy","--output",dest],check=True,capture_output=True)
                command[-1]=str(dest/("Scene."+kind))
                assert json.loads(config("json","--scene",command[-1]))["mcpServers"]["mote"]["args"][-1]==command[-1]
                session(command,folder,["Scene"],manifest["version"])
        command[-1]=str(dst/"manifest.json")
        bad=subprocess.run(command,input=b"",capture_output=True,cwd=folder,timeout=10)
        assert bad.returncode and not bad.stdout
