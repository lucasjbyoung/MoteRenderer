"""Self-contained package composition, rejection, linear replays and MCP."""
import json
import os
from pathlib import Path
import runpy
import shutil
import struct
import subprocess
import sys
import zipfile

from mcp_client import Client

ROOT = Path(__file__).resolve().parents[1]


def pack(path, entries, aligned=True, method=zipfile.ZIP_STORED):
    """Independent writer for small boundary cases. Main fixture uses usdzip."""
    with zipfile.ZipFile(path, "w") as out:
        for name, data in entries:
            info = zipfile.ZipInfo(name)
            if aligned:
                pad = -(out.fp.tell()+30+len(name.encode())+4) % 64
                info.extra = struct.pack("<HH",0x1986,pad)+bytes(pad)
            out.writestr(info,data,compress_type=method)


def exercise(work, checkout=ROOT, portable=False):
    work.mkdir()
    cli = checkout/"build/mote-render"
    reader = checkout/("build/portable/Mote.app/Contents/MacOS/mote-render-usd" if portable
                       else "build/mote-render-usd")
    env = dict(os.environ,BLENDER="/unavailable",TMPDIR=str(work))
    if portable:
        env = {**{k:env[k] for k in ("BLENDER","TMPDIR")},"HOME":str(work),"PATH":"/usr/bin:/bin"}
        env["PXR_PLUGINPATH_NAME"] = str(checkout/"trap/plugInfo.json")

    def snapshot(path, reject=None):
        result = subprocess.run([reader,"snapshot",path],cwd=work,env=env,capture_output=True,timeout=30)
        error = result.stderr.decode()
        if reject:
            assert result.returncode==1 and not result.stdout and reject in error, (reject,error[:512])
            return
        assert result.returncode==0 and "trap" not in error, error
        return json.loads(result.stdout)

    def film(source,name,program=cli):
        out = work/name
        subprocess.run([program,"render",source,"--width","160","--height","120","--spp","8","--seed","42",
                        "--aovs","geometry","--format","raw","--backend","metal","--output",out],
                       env=env,cwd=work,check=True,stdout=subprocess.DEVNULL,timeout=60)
        return tuple((out/("frame."+ext)).read_bytes() for ext in ("rgba","geom"))

    loose = work/"layers"
    origin = runpy.run_path(str(ROOT/"fixtures/mosaic.py"))["generate"](loose)
    package = work/"Mosaic.usdz"
    shutil.move(origin, package)
    expected = snapshot(loose/"Mosaic.usda")
    assert len(expected["textures"])==3 and len(expected["meshes"])==5
    assert (expected["width"],expected["height"]) == (800,600)
    assert (loose/"geometry.usdc").read_bytes().startswith(b"PXR-USDC")
    assert snapshot(package)==expected
    with zipfile.ZipFile(package) as archive:
        parts = [(name,archive.read(name)) for name in archive.namelist()]
    # The loose USD reader intentionally takes only PNG. Exercise the second
    # packaged format with a local JPEG encoding of the same original artwork.
    jpeg = work/"map.jpg"
    subprocess.run(["/usr/bin/sips","-s","format","jpeg",loose/"maps/color.png","--out",jpeg],
                   check=True,capture_output=True,timeout=20)
    variant = work/"packed-jpeg.usdz"
    pack(variant,[(name.replace("color.png","color.jpg"),
                   jpeg.read_bytes() if name=="maps/color.png" else
                   data.replace(b"maps/color.png",b"maps/color.jpg") if name=="Mosaic.usda" else data)
                  for name,data in parts])
    decoded = snapshot(variant)
    assert decoded["textures"][0]["width"]==32 and decoded["textures"][0]!=expected["textures"][0]
    assert decoded["textures"][1:]==expected["textures"][1:] and decoded["meshes"]==expected["meshes"]
    alpha = work/"transparent.png"
    runpy.run_path(str(ROOT/"fixtures/print_tile.py"))["png"](alpha,[(20,40,60,127)]*4,alpha=True)
    pack(variant,[(name,alpha.read_bytes() if name=="maps/color.png" else data) for name,data in parts])
    snapshot(variant,"Texture alpha unsupported")
    # Leave tempting loose siblings in place. Missing entries must still fail.
    bad = loose/"bad.usdz"
    for missing in ("maps/color.png","geometry.usdc","primvars.usda"):
        pack(bad,[(name,data) for name,data in parts if name!=missing])
        snapshot(bad,"Missing or escaping USDZ dependency")
    pack(bad,[(name,b"not a PNG" if name=="maps/normal.png" else data) for name,data in parts])
    snapshot(bad,"PNG")
    for target in ("../studio.usda",str(loose/"studio.usda"),"https://example.invalid/layer.usda","nested.usdz[root.usda]"):
        layer = parts[0][1].replace(b"@primvars.usda@",b"@"+target.encode()+b"@")
        pack(bad,[(parts[0][0],layer),*parts[1:]])
        snapshot(bad,"USDZ")
    # A root crate, a sublayer and a separate referenced layer.
    crate = parts[2][1]
    pack(bad,[("root.usdc",crate)])
    assert snapshot(bad)==snapshot(loose/"geometry.usdc")
    simple = (ROOT/"fixtures/studio.usda").read_bytes()
    for kind in ("references","payload"):
        layer = f'''#usda 1.0
(
    metersPerUnit = 1
)
def Xform "Set" (
    prepend {kind} = @nested/base.usda@</Studio>
) {{
}}
'''
        pack(bad,[("root.usda",layer),("nested/base.usda",simple)])
        assert snapshot(bad)==snapshot(ROOT/"fixtures/studio.usda")
        pack(bad,[("root.usda",layer.replace("nested/base.usda","studio.usda"))])
        snapshot(bad,"Missing or escaping")
    for name in ("../outside.png","/root.png","a/../b.png","sub//name.png","sub\\name.png",
                 "nested.usdz","mosaic.USDA","maps/Color.PNG","maps/color.png/mask.png"):
        pack(bad,[*parts,(name,b"test")])
        snapshot(bad,"USDZ")
    pack(bad,list(reversed(parts)))
    snapshot(bad,"root layer")
    pack(bad,parts,aligned=False)
    snapshot(bad,"alignment")
    pack(bad,parts,method=zipfile.ZIP_DEFLATED)
    snapshot(bad,"uncompressed")
    pack(bad,[("x.usda",simple)]+[(f"{i}.png",b"x") for i in range(512)])
    snapshot(bad,"512 entries")
    pack(bad,[(f"layer{i}.usda",simple) for i in range(65)])
    snapshot(bad,"Too many USDZ layers")
    raw = bytearray(package.read_bytes())
    central = raw.index(b"PK\x01\x02")
    raw[central+46] ^= 1
    bad.write_bytes(raw)
    snapshot(bad,"Invalid or duplicate USDZ member")
    raw = bytearray(package.read_bytes())
    raw[64] ^= 1
    bad.write_bytes(raw)
    snapshot(bad,"checksum")
    bad.write_bytes(raw[:-10])
    snapshot(bad,"end record")
    with bad.open("wb") as out:
        out.truncate(128*1024*1024+1)
    snapshot(bad,"128 MiB")
    assert not (work/"outside.png").exists()
    shutil.rmtree(loose)
    assert snapshot(package)==expected
    saved = work/"proof.mote"
    saved.write_text(json.dumps(expected))
    reference = film(saved,"frozen")
    if not portable:
        assert film(package,"direct",reader)==reference
        subprocess.run([reader,"validate",package],check=True,env=env,stdout=subprocess.DEVNULL)
    assert not list(work.glob("mote-usdz-*"))
    print("USDZ SDK and independent archives, mixed layers, contained maps and rejection PASS")

    folder = work/"launcher"
    with zipfile.ZipFile(ROOT/"mcp/Mote-Scene.mcpb") as archive:
        archive.extractall(folder)
    config = json.loads((folder/"manifest.json").read_bytes())["server"]["mcp_config"]
    launch = [config["command"]]+[s.replace("${__dirname}",str(folder))
              .replace("${user_config.checkout}",str(checkout)).replace("${user_config.scene}",str(package))
              for s in config["args"]]
    assert json.loads(subprocess.check_output([sys.executable,ROOT/"tools/mcp_config.py","json",
                      "--scene",package]))["mcpServers"]["mote"]["args"][-1]==str(package)
    with subprocess.Popen(launch,cwd=work,env=dict(os.environ,BLENDER="/unavailable"),text=True,
                          stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        try:
            c = Client(proc)
            c.send("initialize",dict(protocolVersion="2025-11-25",capabilities={},
                                     clientInfo=dict(name="usdz",version="1")))
            c.send("notifications/initialized",notify=True)
            assert c.call("info")["origins"]=={"Mosaic":"usdz_snapshot"}
            package.unlink()
            assert json.loads(c.snapshot("Mosaic",0))==expected
            change = dict(op="replace",path="/materials/1/color",value=[.9,.1,.3])
            rev = c.call("edit",scene="Mosaic",changes=[change])["revision"]
            assert c.call("inspect",scene="Mosaic",revision=rev,path=change["path"])["value"]==change["value"]
            for version in (0,rev):
                job = c.call("render",scene="Mosaic",revision=version,width=160,height=120,spp=8,seed=42,
                             backend="metal",aovs="geometry",format="raw")["job"]
                assert c.wait(job)["state"]=="complete"
                assert c.read(job,"geom")==reference[1]
                assert (c.read(job,"rgba")==reference[0]) == (version==0)
        finally:
            proc.stdin.close()
            proc.wait(timeout=10)
    print("USDZ launcher, frozen MCP replay after package removal and colour edit PASS")


def independent(folder, reader):
    """Use an isolated Blender only to author the inputs, then close it."""
    host = os.environ.get("BLENDER","/Applications/Blender.app/Contents/MacOS/Blender")
    env = dict(os.environ, MOTE_BLENDER_OUT=str(folder), MOTE_TEST="package-export",
               TMPDIR=str(folder), BLENDER_USER_RESOURCES=str(folder/"env"), PYTHONDONTWRITEBYTECODE="1")
    subprocess.run([host,"--background","--factory-startup","--offline-mode","--disable-autoexec",
                    "--python-exit-code","1","--python",ROOT/"tests/blender.py"],cwd=folder,
                   env=env,check=True,timeout=60,stdout=subprocess.DEVNULL)
    env = dict(os.environ,BLENDER="/unavailable")
    reference = None
    for ext in ("usda","usdz"):
        reject = subprocess.run([reader,"snapshot",folder/("normalized."+ext)],env=env,
                                capture_output=True,timeout=30)
        assert reject.returncode==1 and b"Normalized or temperature lights unsupported" in reject.stderr
        data = subprocess.check_output([reader,"snapshot",folder/("single."+ext)],env=env,timeout=30)
        scene = json.loads(data)
        assert len(scene["meshes"])==2 and scene["camera"]["eye"][2]==5
        assert scene["lights"][0]["emission"][0]==12
        frozen = folder/(ext+".mote")
        frozen.write_bytes(data)
        output = folder/ext
        subprocess.run([ROOT/"build/mote-render","render",frozen,"--width","160","--height","120",
                        "--spp","8","--seed","42","--backend","metal","--format","raw",
                        "--aovs","geometry","--output",output],cwd=folder,env=env,
                       check=True,timeout=60,stdout=subprocess.DEVNULL)
        result = (data,(output/"frame.rgba").read_bytes(),(output/"frame.geom").read_bytes())
        if reference is None:
            reference = result
        else:
            assert result==reference, "Blender USDZ disagrees with loose export"
    print("Blender single-camera USDA and USDZ snapshots, Metal RGBA, IDs and light rejection PASS")


if __name__ == "__main__":
    import argparse
    import tempfile
    parser = argparse.ArgumentParser(description="Independent USDZ authoring using the pinned Blender build")
    parser.add_argument("--blender",action="store_true",required=True,help="Run the isolated Blender fixture writer")
    parser.add_argument("--reader",type=Path,default=ROOT/"build/mote-render-usd")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(dir=ROOT/"build") as folder:
        independent(Path(folder),args.reader.resolve())
