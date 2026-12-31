"""Start a user-selected local Mote checkout without a shell or a network listener."""
from pathlib import Path
import os
import sys


def main():
    if len(sys.argv) not in (2,3):
        raise SystemExit("Select a built Mote project folder and optionally one .mote, .fbx, .vdb, .abc, .glb, .gltf, .obj, .ply, .stl, .usd, .usda, .usdc or .usdz file.")
    root = Path(sys.argv[1]).resolve(strict=True)
    script = root/"tools/mote_mcp.py"
    if not (script.is_file() and os.access(root/"build/mote-render",os.X_OK)):
        raise SystemExit("Select the Mote source folder after running make build/mote-render.")
    scenes = [root/"fixtures/studio.mote",root/"fixtures/tidepool.mote"]
    if len(sys.argv)==3:
        scene = Path(sys.argv[2]).resolve(strict=True)
        if not scene.is_file() or scene.suffix.lower() not in (".mote",".fbx",".vdb",".abc",".glb",".gltf",".obj",".ply",".stl",".usd",".usda",".usdc",".usdz"):
            raise SystemExit("Choose one trusted .mote, .fbx, .vdb, .abc, .glb, .gltf, .obj, .ply, .stl, .usd, .usda, .usdc or .usdz file.")
        if scene.suffix.lower()==".vdb" and not os.access(root/"build/mote-vdb",os.X_OK):
            raise SystemExit("Run make openvdb in the selected checkout to read .vdb files.")
        if scene.suffix.lower()==".abc" and not os.access(root/"build/mote-abc",os.X_OK):
            raise SystemExit("Run make alembic in the selected checkout to read Ogawa .abc files.")
        if scene.suffix.lower() in (".usd",".usda",".usdc",".usdz") and not any(
                os.access(root/path,os.X_OK) for path in
                ("build/mote-render-usd","build/portable/Mote.app/Contents/MacOS/mote-render-usd")):
            raise SystemExit("Run make build/mote-render-usd or make app-portable-usd for USD or USDZ.")
        scenes = [scene]
    args = [item for scene in scenes for item in ("--scene",str(scene))]
    if len(scenes)==1 and scenes[0].suffix.lower()==".vdb":
        fields = []
        for key in ("temperature","flame"):
            value = os.environ.pop("MOTE_VDB_"+key.upper(),"")
            if value and value!="${user_config.vdb_"+key+"}":
                fields.append("--vdb-"+key+"-grid="+value)
        if fields:
            args.extend(["--vdb-weighting","independent",*fields])
    os.execv(sys.executable,[sys.executable,"-E","-s","-B",str(script),*args])


if __name__=="__main__":
    main()
