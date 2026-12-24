# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Mote Renderer contributors
# Distributed without warranty. See LICENSES/GPL-3.0-or-later.txt.

"""Build a local Blender demonstration and compare the saved .blend with native Metal.

Run via python3 blender/atelier.py from the checkout after building mote-render.
Only the original Atelier fixture is supported here. This is not a general importer.
"""
import json
import math
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
ADAPTER = ROOT / "blender/mote_engine.py"
HOST = Path(os.environ.get("BLENDER", "/Applications/Blender.app/Contents/MacOS/Blender"))
SAMPLES = 512


def driver():
    out = Path(tempfile.mkdtemp(prefix="atelier-", dir=ROOT / "build"))
    print("Atelier directory", out, flush=True)
    source = out / "atelier.mote"
    with source.open("w") as stream:
        options = ["--tinted"] if "--tinted" in sys.argv else []
        subprocess.run([sys.executable, ROOT / "fixtures/atelier.py", *options], stdout=stream, check=True)
    subprocess.run([ROOT / "build/mote-render", "render", source, "--spp", str(SAMPLES),
                    "--format", "raw", "--output", out / "reference"], check=True)
    session = [str(HOST), "--factory-startup", "--offline-mode", "--python-exit-code", "1"]
    load = ["--python", str(ADAPTER)]
    blend = str(out / "Atelier.blend")
    for step, args in [("build", []), ("render", [blend, "-E", "MOTE", "-f", "1"])]:
        env = dict(os.environ, MOTE_ATELIER=str(out), MOTE_STEP=step, BLENDER_USER_RESOURCES=str(out / "env"),
                   PYTHONDONTWRITEBYTECODE="1", TMPDIR=str(out))
        with (out / f"{step}.log").open("w") as log:
            process = subprocess.run(session + ["--background"] + load + args + ["--python", __file__],
                                     cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT, timeout=120)
        text = (out / f"{step}.log").read_text()
        print(text, flush=True)
        process.check_returncode()
        assert "Traceback" not in text
        if step == "render":
            assert all(t in text for t in ["Metal RT device=", "Mote Metal samples=[", "lights=3",
                                          "Mote Blender published Combined", "Atelier comparison PASS"])
    demo = load + [blend, "--python", str(Path(__file__).resolve())]
    if "--test-ui" in sys.argv:
        flags = ["--no-window-focus", "--window-geometry", "20", "20", "1100", "780"]
        env.pop("MOTE_STEP")
        with (out / "viewport.log").open("w") as log:
            process = subprocess.run(session + flags + demo + ["--python", ROOT / "tests/atelier_view.py"],
                                     cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT, timeout=45)
        text = (out / "viewport.log").read_text()
        print(text, flush=True)
        process.check_returncode()
        assert "Traceback" not in text and "Atelier viewport PASS" in text and "Mote Metal samples=[" in text
    launcher = out / "Open Atelier.command"
    launcher.write_text("#!/bin/zsh\nexec " + shlex.join(session + demo) + "\n")
    launcher.chmod(0o700)
    print("Open with", launcher)


def build(out):
    import bpy
    from mathutils import Matrix, Vector
    if bpy.data.filepath or not bpy.app.factory_startup or not bpy.app.background:
        raise RuntimeError("Atelier builder requires a fresh factory background process")
    scene = bpy.context.scene
    for obj in list(scene.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    scene.world = None
    data = json.loads((out / "atelier.mote").read_text())

    def position(v):
        return Vector((v[0], -v[2], v[1]))

    def place(name, block, p, columns):
        obj = bpy.data.objects.new(name, block)
        scene.collection.objects.link(obj)
        basis = Matrix(columns).transposed().to_4x4()
        basis.translation = position(p)
        obj.matrix_world = basis
        return obj

    surfaces = []
    for name, spec in zip(("Midnight", "Slate", "Brass", "Clear glass", "Terracotta", "Linen"), data["materials"]):
        mat = bpy.data.materials.new("Jade glass" if "absorption" in spec else name)
        mat.diffuse_color = [*spec["color"], 1]
        nodes = mat.node_tree.nodes
        shader = nodes["Principled BSDF"]
        if spec["kind"] == "dielectric":
            nodes.remove(shader)
            shader = nodes.new("ShaderNodeBsdfGlass")
            shader.inputs["IOR"].default_value = spec["ior"]
            shader.inputs["Roughness"].default_value = 0
            mat.node_tree.links.new(shader.outputs[0], nodes["Material Output"].inputs["Surface"])
            if "absorption" in spec:
                node = nodes.new("ShaderNodeVolumeAbsorption")
                node.location = (shader.location.x, shader.location.y - 300)
                density = max(spec["absorption"])
                node.inputs["Density"].default_value = density
                node.inputs["Color"].default_value = [1-v/density for v in spec["absorption"]] + [1]
                mat.node_tree.links.new(node.outputs[0], nodes["Material Output"].inputs["Volume"])
        else:
            shader.inputs["Base Color"].default_value = mat.diffuse_color
            if spec["kind"] == "conductor":
                shader.inputs["Metallic"].default_value = 1
                shader.inputs["Roughness"].default_value = math.sqrt(spec["alpha"])
        surfaces.append(mat)
    meshes = []
    for name, geo in zip(("Cyclorama", "Plinth", "Fluted vase", "Cut glass", "Orb"), data["meshes"]):
        mesh = bpy.data.meshes.new(name)
        ix = geo["indices"]
        mesh.from_pydata(geo["vertices"], [], [ix[i:i+3] for i in range(0, len(ix), 3)])
        mesh.update()
        mesh.materials.append(None)
        meshes.append(mesh)
    for item in data["instances"]:
        mesh = meshes[item["mesh"]]
        x, y, z, p = item["transform"]
        obj = place(mesh.name, mesh, p, (position(x), position(y), position(z)))
        obj.material_slots[0].link = 'OBJECT'
        obj.material_slots[0].material = surfaces[item["material"]]
    for name, spec in zip(("Key", "Rim", "Top"), data["lights"]):
        lamp = bpy.data.lights.new(name, 'AREA')
        u, v = position(spec["u"]), -position(spec["v"])
        lamp.shape, lamp.size, lamp.size_y = 'RECTANGLE', 2*u.length, 2*v.length
        power = max(spec["emission"])
        lamp.color = [channel/power for channel in spec["emission"]]
        lamp.normalize, lamp.energy = True, power*math.pi*lamp.size*lamp.size_y
        place(name, lamp, spec["center"], (u.normalized(), v.normalized(), u.cross(v).normalized()))
    frame = data["camera"]
    camera = bpy.data.cameras.new("Atelier")
    camera.sensor_fit, camera.lens = 'HORIZONTAL', 50
    camera.sensor_width = 2*camera.lens*position(frame["right"]).length
    camera.passepartout_alpha = 1
    camera.dof.use_dof = True
    camera.dof.focus_distance = frame["focus"]
    camera.dof.aperture_fstop = .001*camera.lens/(2*frame["radius"])
    scene.camera = place("Atelier", camera, frame["eye"], (position(frame["right"]).normalized(),
                         position(frame["up"]).normalized(), -position(frame["forward"])))
    settings = scene.render
    settings.engine = 'MOTE'
    scene.mote_samples, scene.mote_seed, scene.mote_preview_samples = SAMPLES, 42, 96
    settings.resolution_x, settings.resolution_y, settings.resolution_percentage = data["width"], data["height"], 100
    settings.image_settings.file_format = 'OPEN_EXR'
    settings.image_settings.color_mode, settings.image_settings.color_depth = 'RGBA', '32'
    settings.use_compositing = False
    settings.filepath = "//atelier-####"
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == 'VIEW_3D':
                area.spaces.active.region_3d.view_perspective = 'CAMERA'
                area.spaces.active.region_3d.view_camera_zoom = 22
                area.spaces.active.overlay.show_overlays = False
                area.spaces.active.shading.color_type = 'MATERIAL'
    bpy.context.view_layer.update()
    bpy.ops.wm.save_as_mainfile(filepath=str(out / "Atelier.blend"))


def compare(out):
    import bpy
    import numpy as np
    image = bpy.data.images.load(str(out / "atelier-0001.exr"))
    w, h = image.size
    rgba = np.empty(w*h*4, np.float32)
    image.pixels.foreach_get(rgba)
    rgb = rgba.reshape(h,w,4)[::-1,:,:3]
    target = np.fromfile(out / "reference/frame.rgba", np.float32).reshape(h,w,4)[:,:,:3]
    err = np.linalg.norm(rgb-target) / np.linalg.norm(target)
    print(f"Atelier {w}x{h} Blender mean {rgb.mean():.8f} native {target.mean():.8f} linear L2 {err:.8f}", flush=True)
    assert (w,h) == (960,600) and np.isfinite(rgb).all() and err < .01
    print("Atelier comparison PASS", flush=True)


if __name__ == "__main__":
    if "bpy" not in sys.modules:
        driver()
    elif os.environ.get("MOTE_STEP") == "build":
        build(Path(os.environ["MOTE_ATELIER"]))
    elif os.environ.get("MOTE_STEP") == "render":
        compare(Path(os.environ["MOTE_ATELIER"]))
    else:
        import bpy
        bpy.context.preferences.view.show_splash = False
        for area in bpy.context.screen.areas:
            if area.type == 'VIEW_3D':
                area.spaces.active.shading.type = 'RENDERED'
