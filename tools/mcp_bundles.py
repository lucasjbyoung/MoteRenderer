"""Build deterministic, source-only desktop extensions. No third-party packages."""
from io import BytesIO
from pathlib import Path
import argparse
import json
import zipfile

ROOT=Path(__file__).resolve().parents[1]
FOLDER=ROOT/"mcp"
VERSION="0.31.0"


def manifest(scene):
    mode="Scene" if scene else "Examples"
    fields={"checkout":dict(type="directory",title="Trusted Mote source folder",required=True,
                            description="Choose the checkout containing tools/mote_mcp.py and build/mote-render. Its local code will run.")}
    args=["-I","-B","${__dirname}/server/launch.py","${user_config.checkout}"]
    config=dict(command="/usr/bin/python3",args=args)
    if scene:
        fields["scene"]=dict(type="file",title="Mote scene or 3D model",required=True,
                             description="Select one trusted .mote, .fbx, .glb, .gltf, .obj, .ply, .stl, OpenVDB .vdb, Ogawa .abc or USD stage including .usdz. Build the matching reader first. The snapshot limit is 8 MiB.")
        args.append("${user_config.scene}")
        config["env"]={}
        for field,label in (("temperature","temperature grid in kelvin"),("flame","flame mask grid")):
            key="vdb_"+field
            fields[key]=dict(type="string",title="VDB "+label,required=False,default="",
                             description="Optional. Enter the exact name to start with independent light, including empty smoke. Leave both blank for density only.")
            config["env"]["MOTE_"+key.upper()]="${user_config."+key+"}"
    return dict(manifest_version="0.3",name="mote-"+mode.lower(),display_name="Mote "+mode,
                version=VERSION,author=dict(name="Mote Renderer"),license="Apache-2.0",
                description="Run a trusted local Mote build on Apple silicon with "+
                            ("one selected .mote, .fbx, .vdb, .abc, .glb, .gltf, .obj, .ply, .stl, .usd, .usda, .usdc or .usdz file." if scene else "the Studio and Tidepool examples."),
                homepage="https://moterenderer.com/",documentation="https://moterenderer.com/guide/#mcp-bundles",
                compatibility=dict(platforms=["darwin"],runtimes=dict(python=">=3.9")),
                server=dict(type="python",entry_point="server/launch.py",
                            mcp_config=config),
                user_config=fields,tools_generated=True,prompts_generated=True)


def bundles():
    for scene in (False,True):
        data=manifest(scene)
        target=FOLDER/("Mote-"+("Scene" if scene else "Examples")+".mcpb")
        files={"manifest.json":(json.dumps(data,indent=2)+"\n").encode(),
               "server/launch.py":(FOLDER/"launch.py").read_bytes(),"LICENSE":(ROOT/"LICENSE").read_bytes()}
        buf=BytesIO()
        with zipfile.ZipFile(buf,"w") as archive:
            for name,content in files.items():
                record=zipfile.ZipInfo(name)
                record.create_system=3
                record.external_attr=0o100644<<16
                archive.writestr(record,content)
        yield target,buf.getvalue()


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check",action="store_true")
    for path,content in bundles():
        if parser.parse_args().check:
            if path.read_bytes()!=content:
                raise SystemExit("Stale bundle. Run python3 tools/mcp_bundles.py")
        else:
            path.write_bytes(content)
        print(path.name,len(content))
