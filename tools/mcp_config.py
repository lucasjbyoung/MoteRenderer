"""Print a local STDIO configuration without changing any client settings."""
import argparse
import json
from pathlib import Path
import shlex
import sys

ROOT = Path(__file__).resolve().parents[1]


def setup(client, scenes):
    args = [str(ROOT/"tools/mote_mcp.py")]
    for path in scenes or [ROOT/"fixtures/studio.mote",ROOT/"fixtures/tidepool.mote"]:
        path = path.expanduser().resolve(strict=True)
        if not path.is_file() or path.suffix.lower() not in (".mote",".fbx",".vdb",".abc",".glb",".gltf",".obj",".ply",".stl",".usd",".usda",".usdc",".usdz"):
            raise ValueError("Choose a trusted .mote, .fbx, .vdb, .abc, .glb, .gltf, .obj, .ply, .stl, .usd, .usda, .usdc or .usdz file")
        args.extend(["--scene",str(path)])
    command = sys.executable
    if client=="codex":
        return shlex.join(["codex","mcp","add","mote","--",command,*args])
    if client=="claude-code":
        return shlex.join(["claude","mcp","add","--transport","stdio","--scope","local","mote","--",command,*args])
    if client=="copilot":
        return shlex.join(["copilot","mcp","add","mote","--",command,*args])
    entry = dict(command=command,args=args)
    if client=="toml":
        return "[mcp_servers.mote]\n"+"\n".join(k+" = "+json.dumps(v,ensure_ascii=False) for k,v in entry.items())
    key = {"vscode-local":"servers","zed":"context_servers"}.get(client,"mcpServers")
    if client=="vscode-local":
        entry["type"]="stdio"
    return json.dumps({key:{"mote":entry}},indent=2,ensure_ascii=False)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("client",choices=["json","toml","codex","claude-code","copilot","vscode-local","zed"])
    parser.add_argument("--scene",action="append",type=Path)
    opts=parser.parse_args()
    print(setup(opts.client,opts.scene))
