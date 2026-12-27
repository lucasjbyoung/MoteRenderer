"""Exercise the packaged reader after relocation, including crate composition and MCP."""
import base64
import json
import runpy
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

from mcp_client import Client

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from bundle_usd import LIBRARY, deps, rpaths, run

OVERRIDE = '''#usda 1.0
(
    defaultPrim = "Studio"
    metersPerUnit = 1
    upAxis = "Y"
    subLayers = [@./Clay.usdc@]
)
over "Studio" {
    over "Clay" {
        over "Surface" {
            color3f inputs:diffuseColor = (0.04, 0.32, 0.75)
        }
    }
}
'''


def verify_code(contents, reader):
    assert not any(p.is_symlink() for p in contents.rglob("*"))
    libraries = list((contents / "Frameworks").iterdir())
    assert libraries and all(LIBRARY.fullmatch(p.name) for p in libraries)
    for binary in [reader, *libraries]:
        assert run("lipo", "-archs", binary).strip() == "arm64"
        assert "minos 15.0\n" in run("otool", "-l", binary), binary
        assert not rpaths(binary), binary
        for path in deps(binary):
            prefix = "@loader_path/" + ("../Frameworks/" if binary == reader else "")
            assert path == prefix + Path(path).name and (binary.parent / path[len("@loader_path/"):]).resolve() in libraries
    run("codesign", "--verify", "--deep", "--strict", contents.parent)
    resources = contents / "Resources"
    for project in ("oneTBB", "OpenUSD", "OpenSubdiv"):
        for name in ("LICENSE.txt", "third-party-programs.txt" if project == "oneTBB" else "NOTICE.txt"):
            assert (resources / (project + "-" + name)).stat().st_size
    print(len(libraries), "reader dependencies checked, arm64 macOS 15, no external runpaths")


def serve(lab, layer, expected):
    # Deliberately omit the developer CLI so the portable fallback is exercised.
    shutil.copytree(ROOT / "tools", lab / "tools", ignore=shutil.ignore_patterns("__pycache__"))
    with subprocess.Popen([sys.executable, lab/"tools/mote_mcp.py", "--scene", layer],
                          cwd=lab, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as proc:
        try:
            c = Client(proc)
            c.send("initialize", dict(protocolVersion="2025-11-25", capabilities={},
                                      clientInfo=dict(name="portable-test", version="1")))
            c.send("notifications/initialized", notify=True)
            assert c.call("info")["origins"] == {"Cobalt": "usd_snapshot"}
            layer.unlink()
            (lab / "Clay.usdc").unlink()
            job = c.call("render", scene="Cobalt", backend="metal", spp=8, seed=42,
                         aovs="geometry", format="raw")["job"]
            assert c.wait(job)["state"] == "complete"
            for fmt in ("rgba", "geom"):
                assert c.read(job, fmt) == (expected / ("frame." + fmt)).read_bytes()
            change = dict(op="replace", path="/materials/1/color", value=[1., 0., 0.])
            rev = c.call("edit", scene="Cobalt", changes=[change])["revision"]
            assert c.call("inspect", scene="Cobalt", revision=rev, path=change["path"])["value"] == change["value"]
            job = c.call("render", scene="Cobalt", revision=rev, backend="metal", spp=8, seed=42,
                         aovs="geometry", format="raw")["job"]
            assert c.wait(job)["state"] == "complete"
            assert c.read(job,"rgba") != (expected / "frame.rgba").read_bytes()
            assert c.read(job,"geom") == (expected / "frame.geom").read_bytes()
            plan = c.call("export_scene", scene="Cobalt", revision=rev, format="usdc", dry_run=False)
            page = c.call("export_file", export=plan["export"], file=0)
            assert page["next"] is None and page["name"] == "Scene.usdc"
            stage = lab / "portable.usdc"
            stage.write_bytes(base64.b64decode(page["base64"], validate=True))
            reader = lab / "build/portable/Mote.app/Contents/MacOS/mote-render-usd"
            assert json.loads(run(reader, "snapshot", stage))["materials"][1]["color"] == change["value"]
            print("Portable MCP export and reimport of edited revision PASS")
        finally:
            proc.stdin.close()
            proc.wait(timeout=15)
    print("MCP frozen stage after source removal equals CLI RGBA and geometry, colour edit PASS")


def test(lab, app):
    contents = lab / "build/portable/Mote.app/Contents"
    shutil.copytree(app, contents.parent, symlinks=True)
    reader = contents / "MacOS/mote-render-usd"
    verify_code(contents, reader)
    cli = lab / "build/mote-render"
    shutil.copy2(ROOT / "build/mote-render", cli)
    # The independent reference CLI resolves Metal sources beside its checkout.
    shutil.copytree(ROOT / "src", lab / "src")
    original = lab / "Clay.usda"
    original.write_bytes((ROOT / "fixtures/studio.usda").read_bytes())
    crate, layer = lab / "Clay.usdc", lab / "Cobalt.usd"
    # Only the fixture writer needs the upstream command line tools.
    run(ROOT / "build/sdk/local/bin/usdcat", original, "-o", crate)
    assert crate.read_bytes().startswith(b"PXR-USDC")
    layer.write_text(OVERRIDE)
    env = {"PATH": "/usr/bin:/bin", "HOME": str(lab), "TMPDIR": str(lab),
           "BLENDER": "/nonexistent", "PXR_PLUGINPATH_NAME": str(lab / "trap/plugInfo.json")}
    (lab / "trap").mkdir()
    (lab / "trap/plugInfo.json").write_text("INVALID TRAP")

    def read(file, fail=None):
        start = time.monotonic()
        p = subprocess.run([reader, "snapshot", file], cwd=lab, env=env, capture_output=True, timeout=30)
        ms = (time.monotonic() - start) * 1000
        err = p.stderr.decode()
        assert "trap" not in err, err
        if fail:
            assert p.returncode > 0 and not p.stdout and fail in err, err
            return
        assert p.returncode == 0 and "Error" not in err, err
        print(f"{file.name} to JSON {ms:.2f} ms, {len(p.stdout)} bytes")
        return json.loads(p.stdout)

    def render(file, scene):
        frozen, dest = lab / (file + ".mote"), lab / file
        frozen.write_text(json.dumps(scene))
        run(cli, "render", frozen, "--backend", "metal", "--spp", "8", "--seed", "42",
            "--aovs", "geometry", "--format", "all", "--output", dest)
        return dest

    clay = read(original)
    assert read(crate) == clay
    blue = read(layer)
    assert blue == read(layer)
    assert blue["materials"][1]["color"][2] > .74
    assert {**blue, "materials":clay["materials"]} == clay
    a, b = render("base", clay), render("override", blue)
    assert (a/"frame.geom").read_bytes() == (b/"frame.geom").read_bytes()
    assert (a/"frame.rgba").read_bytes() != (b/"frame.rgba").read_bytes()
    assert read(ROOT/"fixtures/lens-zup-cm.usda")["camera"]["focus"] == 3
    assert read(ROOT/"fixtures/reeds.usda")["meshes"][1]["strands"]
    stage = runpy.run_path(str(ROOT/"fixtures/print_tile.py"))["generate"](lab)
    printed = read(stage)
    assert len(printed["textures"]) == 3
    (lab/"color.png").unlink()
    read(stage, "resolved local asset")
    bad = lab / "bad.usda"
    bad.write_text(OVERRIDE.replace("Clay.usdc", "missing.usdc"))
    read(bad, "composition failed")
    bad.write_text("invalid")
    read(bad, "Cannot open USD")
    with bad.open("wb") as file:
        file.truncate(128*1024*1024 + 1)
    read(bad, "128 MiB")
    serve(lab, layer, b)
    import usdz
    usdz.exercise(lab/"packages",checkout=lab,portable=True)


if __name__ == "__main__":
    app = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "build/portable/Mote.app"
    with tempfile.TemporaryDirectory(dir=ROOT/"build", prefix="USD move ") as folder:
        test(Path(folder), app)
    print("Portable OpenUSD PASS")
