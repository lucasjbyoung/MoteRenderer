# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Mote Renderer contributors
# Distributed without warranty. See LICENSES/GPL-3.0-or-later.txt.

"""Isolated Blender construction and film checks for two original demonstrations.

After building mote-render run python3 blender/atelier.py for Atelier or
python3 bench/meridian.py for Meridian. This is not a general importer.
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



class Stage:
    """Construct linked, editable Blender objects for the Meridian study."""
    def __init__(self, scene):
        self.scene = scene
        self.groups = {}
        self.materials = {}
        self.meshes = {}

    def material(self, name, rgb, metal=False, rough=.3, absorption=None):
        import bpy
        m = bpy.data.materials.new(name)
        self.materials[name] = m
        m.diffuse_color = (*rgb,1)
        nodes = m.node_tree.nodes
        shader = nodes["Principled BSDF"]
        if absorption is None:
            shader.inputs["Base Color"].default_value = m.diffuse_color
            shader.inputs["Metallic"].default_value = float(metal)
            shader.inputs["Roughness"].default_value = rough
            m.metallic, m.roughness = float(metal), rough
        else:
            nodes.remove(shader)
            glass = nodes.new("ShaderNodeBsdfGlass")
            glass.inputs["Roughness"].default_value = 0
            glass.inputs["IOR"].default_value = 1.49
            volume = nodes.new("ShaderNodeVolumeAbsorption")
            volume.location = (0,-240)
            volume.inputs["Density"].default_value = max(absorption)
            volume.inputs["Color"].default_value = [1-c/max(absorption) for c in absorption]+[1]
            output = nodes["Material Output"]
            m.node_tree.links.new(glass.outputs[0], output.inputs["Surface"])
            m.node_tree.links.new(volume.outputs[0], output.inputs["Volume"])

    def mesh(self, name, verts, faces, smooth=False):
        import bpy
        block = bpy.data.meshes.new(name)
        block.from_pydata(verts, [], faces)
        block.update()
        if smooth:
            for polygon in block.polygons:
                polygon.use_smooth = True
        block.materials.append(None)
        self.meshes[name] = block

    def add(self, group, name, mesh, surface, pos=(0,0,0), rot=(0,0,0), scale=1, parent=None):
        import bpy
        if group not in self.groups:
            self.groups[group] = bpy.data.collections.new(group)
            self.scene.collection.children.link(self.groups[group])
        obj = bpy.data.objects.new(name,self.meshes[mesh] if mesh else None)
        self.groups[group].objects.link(obj)
        if mesh:
            obj.material_slots[0].link = 'OBJECT'
            obj.material_slots[0].material = self.materials[surface]
        else:
            obj.empty_display_size = .16
        obj.parent = parent
        obj.location, obj.rotation_euler = pos, rot
        obj.scale = scale if isinstance(scale,tuple) else (scale,)*3
        return obj

    def spin(self, obj, values):
        obj.rotation_mode = 'QUATERNION'
        for frame, value in values:
            obj.rotation_quaternion = value
            obj.keyframe_insert(data_path="rotation_quaternion",frame=frame)
        # Explicit linear segments keep an orbit moving through the loop seam.
        action = obj.animation_data.action
        for layer in action.layers:
            for strip in layer.strips:
                for bag in strip.channelbags:
                    for curve in bag.fcurves:
                        for key in curve.keyframe_points:
                            key.interpolation = 'LINEAR'

    def light(self, name, pos, aim, size, rgb, energy):
        import bpy
        from mathutils import Vector
        lamp = bpy.data.lights.new(name,'AREA' if aim else 'POINT')
        lamp.energy, lamp.color, lamp.normalize = energy, rgb, True
        obj = bpy.data.objects.new(name,lamp)
        self.scene.collection.objects.link(obj)
        obj.location = pos
        if aim:
            lamp.shape = 'RECTANGLE'
            lamp.size, lamp.size_y = size
            obj.rotation_euler = (Vector(aim)-obj.location).to_track_quat('-Z','Y').to_euler()
        else:
            lamp.shadow_soft_size = size

    def camera(self, pos, aim, focal, stop, focus):
        import bpy
        from mathutils import Vector
        camera = bpy.data.cameras.new("Meridian")
        camera.lens, camera.sensor_fit = focal, 'HORIZONTAL'
        camera.clip_start = .02
        camera.passepartout_alpha = 1
        camera.dof.use_dof = True
        camera.dof.aperture_fstop = stop
        obj = bpy.data.objects.new("Meridian",camera)
        self.scene.collection.objects.link(obj)
        obj.location = pos
        obj.rotation_euler = (Vector(aim)-obj.location).to_track_quat('-Z','Y').to_euler()
        camera.dof.focus_distance = (Vector(focus)-obj.location).dot((Vector(aim)-obj.location).normalized())
        self.scene.camera = obj


def meridian(out, step):
    import bpy
    import runpy
    if not bpy.app.factory_startup or not bpy.app.background:
        raise RuntimeError("Use the isolated Meridian launcher")
    scene = bpy.context.scene
    render = scene.render
    if step == "build":
        if bpy.data.filepath:
            raise RuntimeError("A fresh scene is required")
        for obj in list(scene.objects):
            bpy.data.objects.remove(obj,do_unlink=True)
        scene.world = None
        scene.frame_start, scene.frame_end, render.fps = 1,96,24
        scene.unit_settings.scale_length = .1
        runpy.run_path(str(ROOT/"fixtures/meridian.py"))["create"](Stage(scene))
        render.engine = "MOTE"
        render.resolution_x, render.resolution_y, render.resolution_percentage = 1600,960,100
        render.use_compositing = False
        render.filepath = "//Meridian-####"
        render.image_settings.file_format = "PNG"
        render.image_settings.color_mode = "RGB"
        scene.view_settings.view_transform = 'AgX'
        scene.mote_samples, scene.mote_seed, scene.mote_preview_samples = 128,42,8
        scene.frame_set(1)
        for screen in bpy.data.screens:
            for area in screen.areas:
                if area.type == 'VIEW_3D':
                    area.spaces.active.region_3d.view_perspective = 'CAMERA'
                    area.spaces.active.region_3d.view_camera_zoom = 18
                    area.spaces.active.overlay.show_overlays = False
                    area.spaces.active.shading.color_type = 'MATERIAL'
        bpy.ops.wm.save_as_mainfile(filepath=str(out/"Meridian.blend"))
        return
    width, height, samples = (int(os.environ[key]) for key in ("MERIDIAN_W","MERIDIAN_H","MERIDIAN_SPP"))
    render.resolution_x, render.resolution_y = width, height
    scene.mote_samples = samples
    if step == "output":
        scene.frame_end, scene.frame_step = 37, 3
        scene.frame_set(13)
        render.filepath = "//Frames/Meridian-####"
        render.use_overwrite, render.use_placeholder = False, True
        scene.mote_preview_samples = 128
        bpy.ops.wm.save_as_mainfile(filepath=str(out/"Meridian Output.blend"))
    elif step == "playback":
        render.image_settings.media_type = 'VIDEO'
        render.ffmpeg.format, render.ffmpeg.codec = 'MPEG4', 'H264'
        render.ffmpeg.audio_codec = 'NONE'
        render.ffmpeg.constant_rate_factor = 'PERC_LOSSLESS'
        render.filepath = "//Playback/Meridian-"
    elif step == "export":
        api = runpy.run_path(str(ADAPTER))
        graph = bpy.context.evaluated_depsgraph_get()
        camera = graph.scene_eval.camera
        projection = camera.calc_matrix_camera(graph,x=width,y=height)
        data = api["snapshot"](graph)
        data.update(width=width,height=height,camera=api["camera_frame"](
            camera.matrix_world,projection,scene.unit_settings.scale_length,camera.data))
        (out/"Meridian.mote").write_text(json.dumps(data,allow_nan=False,separators=(",",":")))
    elif step == "animation":
        # Meridian has one material per mesh object and rigid animation.
        # Match every base binding before assigning names to animation tracks.
        world = runpy.run_path(str(ADAPTER))["world"]
        data = json.loads((out/"Meridian.mote").read_bytes())
        scale = scene.unit_settings.scale_length
        tracks = {}
        for frame in range(1,98):
            scene.frame_set(frame)
            graph = bpy.context.evaluated_depsgraph_get()
            poses = {}
            for item in graph.object_instances:
                if item.show_self and item.object.type=="MESH":
                    name, matrix = item.object.name, item.matrix_world
                    assert name not in poses
                    poses[name] = [world(v*scale) for v in matrix.to_3x3().col]+[world(matrix.translation*scale)]
            if frame==1:
                assert len(poses)==len(data["instances"])
                for row,(name,pose) in zip(data["instances"],poses.items()):
                    assert pose==row["transform"]
                    row["id"]=name
                    tracks[name]=[]
            assert tracks.keys()==poses.keys()
            for name,pose in poses.items():
                tracks[name].append(dict(time=frame,value=pose))
        rows = [dict(path=f"/instances/@{name}/transform",keys=keys)
                for name,keys in tracks.items() if any(k["value"]!=keys[0]["value"] for k in keys)]
        data["animation"] = dict(start=1,end=96,fps=[24,1],tracks=rows)
        print("Meridian transform tracks",len(rows))
        (out/"Meridian-animated.mote").write_text(json.dumps(data,allow_nan=False,separators=(",",":")))
    elif step == "finish-movie":
        import numpy as np
        finish = runpy.run_path(str(ADAPTER))["finish_frame"]
        display = out/"shutter-display"
        display.mkdir()
        settings = dict(view="agx",exposure=.25,mix=90,denoise="metal")
        for number in range(1,97):
            image = bpy.data.images.load(str(out/f"shutter-film/frame-{number}/frame.exr"))
            assert tuple(image.size)==(width,height) and image.colorspace_settings.name=="Linear Rec.709"
            pixels = np.empty(width*height*4,np.float32)
            image.pixels.foreach_get(pixels)
            bpy.data.images.remove(image)
            with tempfile.TemporaryDirectory(dir=out) as tmp:
                dest = Path(tmp)
                pixels.reshape(height,width,4)[::-1].tofile(dest/"source.rgba")
                spec = dict(width=width,height=height,settings=settings)
                (dest/"request.json").write_text(json.dumps(spec))
                finish(dest)
                for ext in ("png","json"):
                    src = dest/("frame.png" if ext=="png" else "result.json")
                    src.rename(display/f"Frame-{number:04d}.{ext}")
    elif step == "linear":
        render.image_settings.file_format = "OPEN_EXR"
        render.image_settings.color_mode, render.image_settings.color_depth = "RGBA","32"
    elif step == "compare":
        import numpy as np
        def frame(number):
            image = bpy.data.images.load(str(out/f"Linear-{number:04d}.exr"))
            assert tuple(image.size)==(width,height)
            pixels = np.empty(width*height*4,np.float32)
            image.pixels.foreach_get(pixels)
            assert np.isfinite(pixels).all()
            return pixels.reshape(height,width,4)[::-1]
        start, quarter, end = (frame(i) for i in (1,25,97))
        reference = np.fromfile(out/"Meridian-render/frame.rgba",np.float32).reshape(height,width,4)
        assert np.array_equal(start,reference), "Blender EXR differs from the native film"
        if (out/"sequence").exists():
            for i,film in ((1,start),(25,quarter)):
                native = np.fromfile(out/f"sequence/frame-{i}/frame.rgba",np.float32)
                assert np.array_equal(film,native.reshape(height,width,4)), i
            print("Meridian animated sequence matches Blender frames 1 and 25 PASS")
        delta = np.linalg.norm(quarter[:,:,:3]-start[:,:,:3])
        norm = np.linalg.norm(start[:,:,:3])
        seam = np.linalg.norm(end[:,:,:3]-start[:,:,:3])
        print(f"Meridian linear L2 at frames 25 and 97 against frame 1: {delta/norm:.9g}, {seam/norm:.9g}")
        assert norm>0 and delta>0
        assert np.array_equal(start,end), "Loop endpoint changed the linear film"
        print("Meridian Blender to CLI PASS")
    elif step != "movie":
        raise ValueError(step)


if __name__ == "__main__":
    if "bpy" not in sys.modules:
        driver()
    elif os.environ.get("MOTE_MERIDIAN"):
        meridian(Path(os.environ["MOTE_MERIDIAN"]),os.environ["MOTE_STEP"])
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
            elif area.type == 'PROPERTIES' and os.environ.get("MOTE_STEP") == "output-ui":
                area.spaces.active.context = 'OUTPUT'
