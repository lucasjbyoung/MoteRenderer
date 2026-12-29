# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Mote Renderer contributors
# Distributed without warranty. See LICENSES/GPL-3.0-or-later.txt.

"""Run only via the isolated factory-startup targets in the Makefile."""
from pathlib import Path
import json
import math
import os
import sys
import time

import bpy
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT = Path(os.environ["MOTE_BLENDER_OUT"])
MODE = os.environ["MOTE_TEST"]
sys.path.insert(0, str(ROOT / "blender"))
import mote_engine

assert bpy.app.version == (5, 3, 1) and bpy.app.build_hash == b'6dba84d904e6'
assert bpy.app.factory_startup
scene = bpy.context.scene
settings = scene.render


def add(name, data, location):
    obj = bpy.data.objects.new(name, data)
    scene.collection.objects.link(obj)
    obj.location = location
    return obj


def make_scene():
    for obj in list(scene.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    scene.world = None
    data = json.loads((ROOT / "fixtures/studio.mote").read_text())
    for i, (name, pos, scale) in enumerate([("Floor", (0, 0, 0), (1, 1, 1)),
                                           ("Clay", (-.3, .3, .01), (1, .8, 1.2))]):
        geo, color = data['meshes'][i], data['materials'][i]['color']
        mesh = bpy.data.meshes.new(name)
        ix = geo['indices']
        mesh.from_pydata([(x, -z, y) for x, y, z in geo['vertices']], [],
                         [ix[k:k+3] for k in range(0, len(ix), 3)])
        mesh.update()
        obj = add(name, mesh, pos)
        obj.scale = scale
        mat = bpy.data.materials.new(name)
        mat.node_tree.nodes["Principled BSDF"].inputs['Base Color'].default_value = [*color, 1]
        mesh.materials.append(mat)
    light = bpy.data.lights.new("Key", 'AREA')
    light.shape, light.size, light.size_y = 'RECTANGLE', 2, 1.5
    light.color, light.energy, light.normalize = (1, .95, .9), 36 * math.pi, True
    add("Key", light, (-.6, -1, 3.5))
    camera = bpy.data.cameras.new("Camera")
    camera.sensor_fit, camera.sensor_width, camera.lens = 'HORIZONTAL', 56, 50
    scene.camera = add("Camera", camera, (0, -5, 1.4))
    scene.camera.rotation_euler = (math.pi / 2, 0, 0)
    settings.engine = 'MOTE'
    settings.resolution_x, settings.resolution_y, settings.resolution_percentage = 160, 120, 100
    settings.image_settings.file_format = 'OPEN_EXR'
    settings.image_settings.color_mode, settings.image_settings.color_depth = 'RGBA', '32'
    settings.use_compositing = False
    bpy.context.view_layer.update()


def compare(name):
    img = bpy.data.images.load(str(OUT / (name + ".exr")), check_existing=False)
    assert tuple(img.size) == (160, 120)
    pixels = np.array(img.pixels[:], dtype=np.float32).reshape(120, 160, 4)[::-1]
    target = name+"-reference" if name in ("dyed","reeds","beads","porcelain","uncoated","relief","tessellated","shadow_only","clipped","pair","fabric","dome","world","adaptive") else "reference"
    raw = np.fromfile(OUT / target / "frame.rgba", np.float32).reshape(pixels.shape)
    err = np.linalg.norm(pixels[:, :, :3]-raw[:, :, :3]) / np.linalg.norm(raw[:, :, :3])
    print(f"Mote {name} EXR vs CLI linear RGB relative L2 {err:.9g}", flush=True)
    assert (pixels[:, :, 3] == 1).all() and err < .01
    if name == "batch0001":
        final = bpy.data.images.load(str(OUT / "final.exr"), check_existing=False)
        assert np.array_equal(img.pixels[:], final.pixels[:])
        print("Mote batch and final exact PASS", flush=True)
    bpy.data.images.remove(img)


def render_final(name="final"):
    settings.filepath = str(OUT / (name + ".exr"))
    start = time.monotonic()
    assert bpy.ops.render.render(write_still=True) == {'FINISHED'}
    print(f"Mote {name} wall {(time.monotonic()-start)*1000:.3f} ms", flush=True)
    compare(name)


def gui():
    import gpu
    from mathutils import Vector
    import traceback

    area = next(a for a in bpy.context.screen.areas if a.type == 'VIEW_3D')
    space = area.spaces.active
    space.overlay.show_overlays = False
    space.show_gizmo = False
    view = space.region_3d
    view.view_perspective = 'PERSP'
    view.view_rotation = scene.camera.matrix_world.to_quaternion()
    view.view_distance = 5
    view.view_location = Vector((0, 0, 1.4))
    space.lens = 32
    space.shading.type = 'RENDERED'
    start = time.monotonic()
    phase = 0
    last = 3 if mote_engine.PBR_FIELDS else 2
    awaiting = None

    def tick():
        nonlocal phase, awaiting
        try:
            assert time.monotonic() - start < 30, ("viewport timeout", phase, frames[-4:])
            if not frames:
                return .08
            r, g, b = frames[-1][:3]
            if (phase == 0 and r > g > b and r > .05 or
                phase == 1 and g > r and g > b and g > .05 or
                phase == 2 and last == 3 and b > g and b > r and b > .05 or
                phase == last and max(r, g, b) < .005):
                if awaiting is None:
                    awaiting = time.monotonic()
                    return .25
                print(f"Mote viewport edit {phase} center {frames[-1]} at {time.monotonic()-start:.3f} s", flush=True)
                with bpy.context.temp_override(area=area):
                    bpy.ops.screen.screenshot_area(filepath=str(OUT / f"viewport{phase}.png"))
                grab = bpy.data.images.load(str(OUT / f"viewport{phase}.png"), check_existing=False)
                w, h = grab.size
                k = (w*(h//2)+w//2)*4
                center = tuple(grab.pixels[k:k+3])
                print("Viewport screenshot RGB", center, flush=True)
                # The OS display profile and area header affect the screenshot.
                # Check the visible edit separately from the linear EXR comparison.
                bpy.data.images.remove(grab)
                visible = (np.argmax(center) == phase and max(center) > .5) if phase < last else max(center) < .005
                if not visible:
                    assert time.monotonic() - awaiting < 2.5, ("Window did not present", phase, center)
                    return .12
                awaiting = None
                frames.clear()
                if phase == 0:
                    mat = bpy.data.materials["Clay"]
                    mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (.03, .65, .1, 1)
                elif phase == 1 and last == 3:
                    surface = bpy.data.materials["Clay"].mote_openpbr
                    surface.base_color = (.03,.09,.84)
                    surface.specular_roughness = .55
                    surface.coat_weight = .3
                    surface.enabled = True
                elif phase == last-1:
                    view.view_location = Vector((20, 0, 1.4))
                    area.tag_redraw()
                else:
                    print("Mote viewport edit PASS", flush=True)
                    bpy.ops.wm.quit_blender()
                    return None
                phase += 1
            return .08
        except Exception:
            traceback.print_exc()
            bpy.ops.wm.quit_blender()
            return None

    bpy.app.timers.register(tick, first_interval=.2)


if MODE == "gui":
    bpy.context.preferences.view.show_splash = False
    import gpu
    frames = []
    draw = mote_engine.MoteEngine.view_draw

    def inspect_draw(self, context, depsgraph):
        draw(self, context, depsgraph)
        if self.texture:
            x, y, w, h = gpu.state.viewport_get()
            fb = gpu.state.active_framebuffer_get()
            pixel = fb.read_color(x + w//2, y + h//2, 1, 1, 4, 0, 'FLOAT')
            frames.append(tuple(pixel[0][0]))

    mote_engine.MoteEngine.view_draw = inspect_draw

def reeds():
    # Author Blender Z-up centres and radii independently of the Mote file.
    clay = bpy.data.objects["Clay"]
    material = clay.data.materials[0]
    bpy.data.objects.remove(clay,do_unlink=True)
    hair = bpy.data.hair_curves.new("Reeds")
    hair.add_curves([3,4,2])
    hair.set_types(type="POLY")
    hair.attributes["position"].data.foreach_set("vector",[
        -1,0,.25, -.875,0,1, -1.25,-.125,2,
        0,0,.25, .25,0,1, 0,0,1.5, .25,.125,2.5,
        1,0,.25, 1.25,-.25,1.875])
    hair.attributes.new("radius","FLOAT","POINT").data.foreach_set("value",
        [.1875,.125,.03125,.25,.1875,.125,.0625,.1875,.0625])
    hair.attributes.new("id","INT","CURVE").data.foreach_set("value",[71,19,45])
    hair.attributes.new("surface_uv_coordinate","FLOAT2","CURVE").data.foreach_set("vector",
        [.125,.5,.5,.5,.875,.5])
    hair.materials.append(material)
    obj = add("Reeds",hair,(-.3,.3,.01))
    obj.scale = (-1,.8,1.2)
    bpy.context.view_layer.update()
    return obj


def animation_fixture():
    # Keep Blender's buffers at 160 x 120 but force percentage scaling.
    panels = [getattr(bpy.types, "RENDER_PT_"+key) for key in mote_engine._OUTPUT_PANELS]
    initial = [p.COMPAT_ENGINES.copy() for p in panels]
    mote_engine.register()
    assert all("MOTE" in panel.COMPAT_ENGINES for panel in panels)
    mote_engine.unregister()
    assert [p.COMPAT_ENGINES for p in panels] == initial
    assert all(callback not in handlers for handlers, callback in mote_engine._callbacks)
    mote_engine.register()
    make_scene()
    settings.resolution_x, settings.resolution_y, settings.resolution_percentage = 320, 240, 50
    settings.fps, settings.fps_base = 24, 1.001
    settings.dither_intensity = 0
    settings.filepath = "//Linear plates/Move_#####_main"
    settings.use_overwrite = False
    settings.use_placeholder = True
    settings.image_settings.exr_codec = 'ZIP'
    scene.frame_start, scene.frame_end, scene.frame_step = 3, 13, 3
    scene.view_settings.view_transform = 'AgX'
    clay = bpy.data.objects["Clay"]
    for frame, x in ((3, -.75), (6, -.25), (9, .25), (12, .75)):
        clay.location.x = x
        clay.keyframe_insert(data_path="location", index=0, frame=frame)
    scene.frame_set(6)
    plan = mote_engine.animation_output(scene)
    assert plan["last"] == 12 and plan["count"] == 4
    assert plan["format"] == "OPEN_EXR" and plan["color_space"] == "Scene Linear"
    (OUT/"plan.json").write_text(json.dumps(plan))
    # Capture one base pose. The driver builds its own animated transform track.
    graph = bpy.context.evaluated_depsgraph_get()
    shot = mote_engine.snapshot(graph)
    cam = graph.scene_eval.camera
    shot.update(width=160, height=120, camera=mote_engine.camera_frame(
        cam.matrix_world, cam.calc_matrix_camera(graph, x=160, y=120), 1, cam.data))
    (OUT/"pose.json").write_text(json.dumps(shot))
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT/"Study.blend"))
    print("Animation output panels and fixture PASS")


def animation_formats():
    # The launcher registers the adapter before loading the saved file.
    assert scene.frame_current == 6 and settings.engine == "MOTE"
    image = settings.image_settings
    def write(folder):
        settings.filepath = "//" + folder + "/Shot_##"
        assert bpy.ops.render.render(animation=True) == {'FINISHED'}
        assert scene.frame_current == 6 and settings.filepath == "//" + folder + "/Shot_##"
    if MODE == "output-cancel":
        def heavier(s, *_):
            if s.frame_current == 6:
                s.mote_samples = 65536
        bpy.app.handlers.render_pre.append(heavier)
        settings.filepath = "//Interrupted/Shot_##"
        return  # The launcher interrupts the subsequent -a.
    image.file_format = 'PNG'
    image.color_depth, image.color_mode = '8', 'RGB'
    write("AgX")
    image.color_management = 'OVERRIDE'
    image.view_settings.view_transform = 'Standard'
    image.view_settings.exposure = 1
    write("Standard")
    assert scene.view_settings.view_transform == 'AgX' and scene.view_settings.exposure == 0
    settings.use_file_extension = False
    write("NoExtension")
    settings.use_file_extension = True
    image.color_management = 'FOLLOW_SCENE'
    image.media_type, image.color_depth = 'MULTI_LAYER_IMAGE', '32'
    image.exr_codec = 'ZIP'
    scene.mote_geometry_passes = scene.mote_sampling_passes = True
    write("Layers")
    scene.mote_geometry_passes = scene.mote_sampling_passes = False
    image.media_type = 'VIDEO'
    settings.ffmpeg.format, settings.ffmpeg.codec = 'MPEG4', 'H264'
    settings.ffmpeg.audio_codec = 'NONE'
    settings.filepath = "//Playback/Move"
    movie = Path(settings.frame_path(frame=3))
    assert bpy.ops.render.render(animation=True) == {'FINISHED'}
    assert movie.is_file() and movie.suffix == ".mp4", movie
    print("Blender animation formats PASS", movie.name)


def verify_animation():
    for frame in (3, 6, 9, 12):
        def load(filename, encoded=False):
            image = bpy.data.images.load(str(OUT/filename), check_existing=False)
            if encoded:
                image.colorspace_settings.name = "Non-Color"
            assert tuple(image.size) == (160, 120)
            buf = np.asarray(image.pixels[:], dtype=np.float32).reshape(120, 160, 4)[::-1].copy()
            bpy.data.images.remove(image)
            return buf
        film = load(f"Linear plates/Move_{frame:05}_main.exr")
        ref = np.fromfile(OUT/f"native/frame-{frame}/frame.rgba", dtype="<f4").reshape(film.shape)
        assert np.array_equal(film, ref), (frame, np.max(np.abs(film-ref)))
        assert np.array_equal(load(f"Interrupted/Shot_{frame:02}.exr"), ref)
        if frame in (6, 12):
            assert np.array_equal(load(f"Override/Alt-{frame:03}.exr"), ref)
        rgb = ref[:, :, :3]*2
        expected = np.clip(np.where(rgb <= .0031308, 12.92*rgb, 1.055*rgb**(1/2.4)-.055), 0, 1)
        standard = load(f"Standard/Shot_{frame:02}.png", True)[:, :, :3]
        agx = load(f"AgX/Shot_{frame:02}.png", True)[:, :, :3]
        error = np.max(np.abs(np.rint(expected*255) - np.rint(standard*255)))
        assert error <= 1 and np.max(np.abs(standard-agx)) > .1, (frame, error)
        assert np.array_equal(standard, load(f"NoExtension/Shot_{frame:02}", True)[:, :, :3])
        print("Animation EXR exact", frame, "Standard max byte error", error, flush=True)


def output_window():
    import traceback
    assert not bpy.app.background and scene.render.engine == 'MOTE'
    panel = next(a for a in bpy.context.screen.areas if a.type == 'PROPERTIES')
    area = next(a for a in bpy.context.screen.areas if a.type == 'VIEW_3D')
    assert area.spaces.active.shading.type == 'RENDERED'
    path = OUT/"BlenderOutput.png"
    started = time.monotonic()

    def capture():
        try:
            assert panel.spaces.active.context == 'OUTPUT' and bpy.types.RENDER_PT_frame_range.poll(bpy.context)
            assert Path(settings.frame_path(frame=37)) == OUT/"Frames/Meridian-0037.png"
            assert bpy.ops.screen.screenshot(filepath=str(path)) == {'FINISHED'}
            image = bpy.data.images.load(str(path), check_existing=False)
            w, h = image.size
            data = np.empty(w*h*4, dtype=np.float32)
            image.pixels.foreach_get(data)
            bpy.data.images.remove(image)
            center = data.reshape(h,w,4)[h//3:2*h//3,w//4:w//2,:3]
            if center.std() < .1 or time.monotonic()-started < 3:
                assert time.monotonic()-started < 25, "Missing rendered viewport"
                return .3
            print("Blender animation panel PASS", w, h, flush=True)
        except Exception:
            traceback.print_exc()
        bpy.ops.wm.quit_blender()

    bpy.app.timers.register(capture, first_interval=1.5)


if MODE == "output-ui":
    output_window()
elif MODE == "output-fixture":
    animation_fixture()
elif MODE in {"output-formats", "output-cancel"}:
    animation_formats()
elif MODE == "output-verify":
    verify_animation()
elif MODE == "reeds":
    mote_engine.register()
    make_scene()
    obj = reeds()
    hair = obj.data
    def evaluated():
        hair.update_tag()
        bpy.context.view_layer.update()
        return mote_engine.snapshot(bpy.context.evaluated_depsgraph_get())
    group = next(m["strands"] for m in evaluated()["meshes"] if "strands" in m)
    assert group["ids"]==[71,19,45] and group["root_uvs"][1]==[.5,.5]
    assert group["counts"]==[3,4,2] and group["widths"][:3]==[.375,.25,.0625]
    render_final("reeds")
    settings.engine = "CYCLES"
    assert 'FINISHED' in bpy.ops.wm.save_as_mainfile(filepath=str(OUT/"Reeds.blend"))
    settings.engine = "MOTE"
    # A renderer-side UV lookup should match three independent solid materials.
    tree = hair.materials[0].node_tree
    tex = tree.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.new("Root dye",width=3,height=1,alpha=True,float_buffer=True)
    tex.image.pixels.foreach_set([1,0,0,1, 0,1,0,1, 0,0,1,1])
    tex.image.update()
    tex.interpolation = 'Closest'
    tree.links.new(tex.outputs["Color"],tree.nodes["Principled BSDF"].inputs["Base Color"])
    bpy.context.view_layer.update()
    render_final("dyed")
    tree.nodes.remove(tex)
    obj.mote_visibility.secondary = False
    hair.materials.append(bpy.data.objects["Floor"].data.materials[0])
    hair.attributes.new("material_index","INT","CURVE").data.foreach_set("value",[0,1,0])
    scene.unit_settings.scale_length = .01
    split = evaluated()
    parts = [i for i in split["instances"] if "strands" in split["meshes"][i["mesh"]]]
    assert len(parts)==2 and parts[0]["material"]!=parts[1]["material"]
    assert all(not i["visibility"]["secondary"] and abs(i["transform"][0][0]+.01)<1e-8 for i in parts)
    groups = [split["meshes"][i["mesh"]]["strands"] for i in parts]
    assert groups[0]["ids"]==[71,45] and groups[1]["ids"]==[19]
    assert groups[0]["widths"]==group["widths"][:3]+group["widths"][-2:]
    assert groups[1]["root_uvs"]==[[.5,.5]]
    def rejected(message):
        try:
            evaluated()
        except ValueError as error:
            assert message in str(error),error
        else:
            raise AssertionError("Unexpected hair conversion")
    hair.attributes["id"].data[0].value = 45
    rejected("Duplicate strand")
    hair.attributes["id"].data[0].value = 71
    hair.attributes["radius"].data[0].value = 0
    rejected("positive hair radii")
    hair.attributes["radius"].data[0].value = .1875
    hair.attributes.new("cyclic","BOOLEAN","CURVE").data[0].value = True
    rejected("Cyclic")
    hair.attributes["cyclic"].data[0].value = False
    hair.set_types(type="CATMULL_ROM")
    rejected("Poly hair")
    print("Blender evaluated Poly hair, root UVs, IDs, materials and invalid inputs PASS")
elif MODE == "groom-exchange":
    mote_engine.register()
    make_scene()
    settings.engine = 'CYCLES'
    mote_engine.unregister()
    reeds()
    assert 'FINISHED' in bpy.ops.wm.save_as_mainfile(filepath=str(OUT/"Reeds.blend"))
    bpy.data.objects.remove(bpy.data.objects["Floor"],do_unlink=True)
    assert 'FINISHED' in bpy.ops.wm.save_as_mainfile(filepath=str(OUT/"Single.blend"))
elif MODE == "alembic-cache":
    # Author object motion and deformation separately for the standalone SDK check.
    for obj in list(scene.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    scene.render.fps, scene.render.fps_base = 24, 1
    mesh = bpy.data.meshes.new("FlagMesh")
    mesh.from_pydata([(0, 0, 0), (1, 0, 0), (0, 0, 2)], [], [(0, 1, 2)])
    flag = add("Flag", mesh, (0, 0, 0))
    flag.shape_key_add(name="Basis")
    bend = flag.shape_key_add(name="Bend")
    bend.data[2].co.z = 3
    for frame, amount in [(1, 0.), (2, .5), (3, 1.)]:
        flag.location.x = amount
        flag.keyframe_insert("location", frame=frame)
        bend.value = amount
        bend.keyframe_insert("value", frame=frame)
    scene.frame_set(1)
    assert 'FINISHED' in bpy.ops.wm.alembic_export(
        filepath=str(OUT/"Flag.abc"), start=1, end=3, as_background_job=False)

    # A second, asymmetric sheet with a mirrored parent and indexed corner UVs.
    bpy.data.objects.remove(flag, do_unlink=True)
    nx, ny = 52, 36
    coords = [(x/nx, y/ny) for y in range(ny+1) for x in range(nx+1)]
    def cloth(u, v, wind):
        wave = math.sin(21*u + 3*v + wind*4)
        return (4*u + .32*v*v, u*(.22*wave + wind*.85*math.sin(math.pi*v)),
                2.7*v + u*(.3*wave + .65*wind - .45))
    mesh = bpy.data.meshes.new("Silk")
    faces = [(k, k+1, k+nx+2, k+nx+1) for k in range(nx*ny+ny) if k%(nx+1)<nx]
    mesh.from_pydata([cloth(u,v,0) for u,v in coords], [], faces)
    uv = mesh.uv_layers.new()
    for loop in mesh.loops:
        uv.data[loop.index].uv = coords[loop.vertex_index]
    for polygon in mesh.polygons:
        polygon.use_smooth = True
    # Blender omits normals for wholly smooth objects. One hard corner
    # forces the exporter to include an explicit face-varying normal stream.
    mesh.polygons[0].use_smooth = False
    sail = add("Sail", mesh, (0,0,0))
    rig = add("Rig", None, (0,0,0))
    rig.scale.x = -1
    sail.parent = rig
    sail.shape_key_add(name="Basis")
    gust = sail.shape_key_add(name="Gust")
    for pt,(u,v) in zip(gust.data,coords):
        pt.co = cloth(u,v,1)
    for frame, amount in [(0,0.), (12,.5), (24,1.)]:
        rig.location.x = amount
        rig.keyframe_insert("location",frame=frame)
        gust.value = amount
        gust.keyframe_insert("value",frame=frame)
    scene.frame_set(0)
    assert 'FINISHED' in bpy.ops.wm.alembic_export(
        filepath=str(OUT/"Sail.abc"), start=0, end=24, as_background_job=False)
elif MODE == "usd-playback":
    # Inspect evaluated world coordinates rather than the imported action
    # curves. The importer can drive motion through a cache or a parent.
    samples = {}
    for source in sorted(OUT.glob("*.usd[acz]")):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        assert 'FINISHED' in bpy.ops.wm.usd_import(filepath=str(source),import_textures_mode='IMPORT_NONE')
        current = bpy.context.scene
        meshes = sorted((o for o in current.objects if o.type=="MESH"),key=lambda o:o.name)
        times = [1,1.5,2,2.75,3] if source.stem=="pennant" else [1,6.25,13,25,37,48.5,49]
        poses = []
        for t in times:
            current.frame_set(int(t),subframe=t-int(t))
            graph = bpy.context.evaluated_depsgraph_get()
            objects = []
            for mesh in meshes:
                obj = mesh.evaluated_get(graph)
                world = (obj.matrix_world @ v.co for v in obj.data.vertices)
                objects.append([[p.x,p.z,-p.y] for p in world])
            poses.append(objects)
        samples[source.name] = dict(times=times,poses=poses)
    (OUT/"playback.json").write_text(json.dumps(samples))
elif MODE == "package-export":
    # Exercise Blender's own crate and package writer with a single camera.
    mote_engine.register()
    make_scene()
    settings.engine = 'CYCLES'
    mote_engine.unregister()
    key = scene.objects["Key"].data
    for name, normalized in (("normalized",True), ("single",False)):
        key.normalize = normalized
        key.energy = (36 if normalized else 12) * math.pi
        bpy.context.view_layer.update()
        for ext in ("usda","usdz"):
            assert 'FINISHED' in bpy.ops.wm.usd_export(filepath=str(OUT/(name+"."+ext)),export_normals=False)
elif MODE == "exchange":
    mote_engine.register()
    make_scene()
    settings.engine = 'CYCLES'
    mote_engine.unregister()
    other = add("Detail", scene.camera.data.copy(), (1,-4,1.1))
    other.rotation_euler = scene.camera.rotation_euler
    other.data.clip_start = .25
    other.data.clip_end = 234.5
    bpy.context.view_layer.update()
    assert 'FINISHED' in bpy.ops.wm.save_as_mainfile(filepath=str(OUT/"studio.blend"))
    for ext, writer in (("fbx",bpy.ops.export_scene.fbx), ("ply",bpy.ops.wm.ply_export),
                        ("stl",bpy.ops.wm.stl_export), ("abc",bpy.ops.wm.alembic_export),
                        ("usd",bpy.ops.wm.usd_export), ("usda",bpy.ops.wm.usd_export),
                        ("usdc",bpy.ops.wm.usd_export), ("usdz",bpy.ops.wm.usd_export),
                        ("obj",bpy.ops.wm.obj_export)):
        options = {"start":1,"end":1,"as_background_job":False} if ext == "abc" else {}
        assert 'FINISHED' in writer(filepath=str(OUT/("studio."+ext)),**options)
    # Odd dimensions and asymmetric RGB corners expose unintended scaling,
    # greyscale conversion and vertical flips in both packing modes.
    import struct
    import zlib
    def chunk(name,data):
        return struct.pack(">I",len(data))+name+data+struct.pack(">I",zlib.crc32(name+data))
    width,height = 513,7
    scanlines = b"".join(b"\0"+bytes(c for x in range(width) for c in (x%256,10*y,128))
                       for y in range(height))
    png = OUT/"stripes.png"
    png.write_bytes(b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">IIBBBBB",width,height,8,2,0,0,0))+
                    chunk(b"IDAT",zlib.compress(scanlines))+chunk(b"IEND",b""))
    ground = bpy.data.meshes["Floor"]
    layer = ground.uv_layers.new()
    for loop in ground.loops:
        layer.uv[loop.index].vector = [(0,0),(1,0),(1,1),(0,1)][loop.vertex_index]
    floor = bpy.data.materials["Floor"].node_tree
    link = floor.nodes.new("ShaderNodeTexImage")
    link.image = bpy.data.images.load(str(png))
    link.extension = "EXTEND"
    link.interpolation = "Closest"
    shader = floor.nodes["Principled BSDF"]
    shader.inputs["Metallic"].default_value = .3
    shader.inputs["IOR"].default_value = 1.42
    floor.links.new(link.outputs[0],shader.inputs["Base Color"])
    floor.links.new(link.outputs[0],shader.inputs["Roughness"])
    assert 'FINISHED' in bpy.ops.wm.save_as_mainfile(filepath=str(OUT/"textile.blend"))
    link.image.pack()
    uv_node = floor.nodes.new("ShaderNodeTexCoord")
    mapping = floor.nodes.new("ShaderNodeMapping")
    reroute = floor.nodes.new("NodeReroute")
    floor.links.new(uv_node.outputs["UV"],mapping.inputs["Vector"])
    floor.links.new(mapping.outputs["Vector"],reroute.inputs[0])
    floor.links.new(reroute.outputs[0],link.inputs["Vector"])
    assert mote_engine.direct_image(shader) == link
    mapping.inputs["Scale"].default_value[0] = 2
    assert mote_engine.direct_image(shader) is None
    assert mote_engine.image_branch(shader.inputs["Base Color"])
    mapping.inputs["Scale"].default_value[0] = 1
    assert 'FINISHED' in bpy.ops.wm.save_as_mainfile(filepath=str(OUT/"packed.blend"))
    floor.nodes.remove(link)
    shader.inputs["Metallic"].default_value = 0
    shader.inputs["IOR"].default_value = 1.5
    ground.uv_layers.remove(layer)
    # Save a separate lighting fixture. The ten format controls stay unchanged.
    sun = bpy.data.lights.new("Sun",'SUN')
    sun.energy,sun.angle,sun.normalize = 2,.1,True
    add("Sun",sun,(0,0,4))
    bulb = bpy.data.lights.new("Bulb",'POINT')
    bulb.energy,bulb.shadow_soft_size,bulb.normalize = 4*math.pi,.2,True
    add("Bulb",bulb,(0,-1,3))
    scene.world = bpy.data.worlds.new("Sky")
    sky = scene.world.node_tree.nodes["Background"]
    sky.inputs["Color"].default_value = (.4,.3,.2,1)
    sky.inputs["Strength"].default_value = .5
    glass = bpy.data.materials["Clay"].node_tree
    bsdf = glass.nodes["Principled BSDF"]
    bsdf.inputs["Transmission Weight"].default_value = 1
    bsdf.inputs["Roughness"].default_value = .25
    bsdf.inputs["IOR"].default_value = 1.52
    mix = glass.nodes.new("ShaderNodeMixShader")
    glass.links.new(glass.nodes.new("ShaderNodeLightPath").outputs["Is Shadow Ray"],mix.inputs[0])
    glass.links.new(bsdf.outputs[0],mix.inputs[1])
    glass.links.new(glass.nodes.new("ShaderNodeBsdfTransparent").outputs[0],mix.inputs[2])
    glass.links.new(mix.outputs[0],glass.nodes["Material Output"].inputs["Surface"])
    image = bpy.data.images.new("Glow",width=4,height=4,float_buffer=True)
    image.pixels.foreach_set([.25,.5,2,1]*16)
    image.filepath_raw = str(OUT/"glow.exr")
    image.file_format = "OPEN_EXR"
    image.save()
    image.pack()
    ground = bpy.data.meshes["Floor"]
    bpy.data.objects["Floor"].scale = (-2,1,1)
    for face in ground.polygons:
        face.use_smooth = True
    ground.normals_split_custom_set([(.6,0,.8)]*3+[(-.6,0,.8)]*3)
    ground.uv_layers.new()
    floor = bpy.data.materials["Floor"].node_tree
    tex = floor.nodes.new("ShaderNodeTexImage")
    tex.image = image
    scale = floor.nodes.new("ShaderNodeVectorMath")
    scale.operation = "SCALE"
    scale.inputs["Scale"].default_value = 2
    floor.links.new(tex.outputs["Color"],scale.inputs[0])
    shader = floor.nodes["Principled BSDF"]
    floor.links.new(scale.outputs[0],shader.inputs["Emission Color"])
    shader.inputs["Emission Strength"].default_value = 3
    bpy.context.view_layer.update()
    assert 'FINISHED' in bpy.ops.wm.save_as_mainfile(filepath=str(OUT/"sunroom.blend"))
    (OUT/"glow.exr").unlink()
    print("Scene exchange fixtures PASS")
elif MODE == "cloth":
    mote_engine.register()
    make_scene()
    bpy.data.objects.remove(bpy.data.objects["Clay"],do_unlink=True)
    from mathutils import Vector
    scene.camera.location = (1.35,-4.6,3.1)
    scene.camera.rotation_euler = (Vector((0,0,1.45))-scene.camera.location).to_track_quat('-Z','Y').to_euler()
    scene.camera.data.sensor_width = 39
    count, rows = 17, 11
    mesh = bpy.data.meshes.new("Silk")
    vertices = [((x-8)*.16, (y-5)*.16, .04*math.cos(.9*x)*math.sin(.65*y))
                for y in range(rows) for x in range(count)]
    quads = [(k,k+1,k+count+1,k+count) for y in range(rows-1)
             for k in range(y*count,(y+1)*count-1)]
    mesh.from_pydata(vertices,[],[tri for a,b,c,d in quads for tri in ((a,b,c),(a,c,d))])
    mesh.update()
    obj = add("Silk",mesh,(0,0,2.2))
    uv = mesh.uv_layers.new(name="weft")
    for i, loop in enumerate(mesh.loops):
        uv.uv[i].vector = (loop.vertex_index%count/(count-1), loop.vertex_index//count/(rows-1))
    for face in mesh.polygons:
        face.use_smooth = True
    mat = bpy.data.materials.new("Indigo")
    mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = [.12,.24,.74,1]
    mesh.materials.append(mat)
    pin = obj.vertex_groups.new(name="Pinned")
    pin.add([(rows-1)*count, rows*count-1],1.,'REPLACE')
    sim = obj.modifiers.new("Gravity", "CLOTH")
    sim.settings.quality = 5
    sim.settings.vertex_group_mass = pin.name
    sim.point_cache.frame_start, sim.point_cache.frame_end = 1, 21
    scene.frame_start, scene.frame_end = 1, 21
    scene.render.fps = 24
    start = time.monotonic()
    for timecode in range(1,22):
        scene.frame_set(timecode)
        bpy.context.view_layer.update()
    print(f"Blender pinned cloth solve {(time.monotonic()-start)*1000:.2f} ms")
    frame = bpy.context.scene.frame_current
    shot = mote_engine.deformation_shot(bpy.context, 16, 18)
    assert scene.frame_current==frame
    paths = {tr["path"]:tr for tr in shot["animation"]["tracks"]}
    positions = paths["/meshes/1/vertices"]["keys"]
    assert len(paths)==2 and "/meshes/1/normals/values" in paths
    assert len(positions[0]["value"])==count*rows
    assert math.dist(positions[0]["value"][8],positions[2]["value"][8])>.05
    assert math.dist(positions[0]["value"][-1],positions[2]["value"][-1])<1.e-5
    assert shot["meshes"][1]["uv_sets"][0]["name"]=="weft"
    shot["animation"]["frame"] = 17
    (OUT/"Silk.mote").write_text(json.dumps(shot,allow_nan=False))
    for timecode in (16,17,18):
        scene.frame_set(timecode)
        settings.filepath = str(OUT/f"silk-{timecode}.exr")
        assert bpy.ops.render.render(write_still=True)=={'FINISHED'}
        image = bpy.data.images.load(settings.filepath, check_existing=False)
        pixels = np.array(image.pixels[:],np.float32).reshape(120,160,4)[::-1]
        pixels.tofile(OUT/f"silk-{timecode}.rgba")
        bpy.data.images.remove(image)
    print("Evaluated cloth cache PASS")
elif MODE == "beads":
    mote_engine.register()
    make_scene()
    cloud = bpy.data.pointclouds.new("Beads")
    cloud.resize(3)
    cloud.attributes.new("radius", "FLOAT", "POINT")
    cloud.attributes.new("id", "INT", "POINT")
    cloud.attributes["id"].data.foreach_set("value", [19, 7, 31])
    cloud.attributes["position"].data.foreach_set("vector", [-1.5,0,.5, 0,0,2.25, 1,0,.375])
    cloud.attributes["radius"].data.foreach_set("value", [.5,.25,.375])
    mat = bpy.data.materials.new("Blue")
    mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = [.12,.55,.85,1]
    cloud.materials.append(mat)
    obj = add("Beads",cloud,(.25,.25,0))
    bpy.context.view_layer.update()
    def evaluated():
        return mote_engine.snapshot(bpy.context.evaluated_depsgraph_get())
    data = evaluated()
    selected = [i for i in data["instances"] if "primitive" in data["meshes"][i["mesh"]]]
    assert len(selected)==3 and len({i["mesh"] for i in selected})==1
    assert selected[0]["transform"][3] == [.25,2.25,-.25]
    render_final("beads")
    obj.mote_visibility.shadow = False
    bpy.context.view_layer.update()
    assert sum(i.get("visibility",{}).get("shadow") is False for i in evaluated()["instances"])==3
    cloud.attributes["radius"].data[0].value = 0
    cloud.update_tag()
    bpy.context.view_layer.update()
    try:
        evaluated()
    except ValueError as e:
        assert "positive point radii" in str(e)
    else:
        raise AssertionError("Accepted zero radius")
    print("Evaluated Blender point cloud PASS")
elif MODE == "world":
    mote_engine.register()
    make_scene()
    bpy.data.objects.remove(bpy.data.objects["Key"],do_unlink=True)
    scene.world = bpy.data.worlds.new("Studio")
    tree = scene.world.node_tree
    node = tree.nodes["Background"]
    node.inputs["Strength"].default_value = 1.5
    node.inputs["Color"].default_value = (.4,.55,.8,1)
    bpy.context.view_layer.update()
    render_final("world")
    image = bpy.data.images.new("Dome",width=4,height=2,float_buffer=True)
    values = [(1,.1,0),(.25,.125,.375),(1,.8,.5),(.25,.5,.125),
              (.125,.25,.5),(6,3,1),(.5,.25,.125),(.5,.25,.75)]
    image.pixels[:] = [c for rgb in values for c in (*rgb,1)]
    image.update()
    tex = tree.nodes.new("ShaderNodeTexEnvironment")
    tex.image = image
    tex.interpolation = 'Closest'
    tree.links.new(tex.outputs["Color"],node.inputs["Color"])
    bpy.context.view_layer.update()
    render_final("dome")
    # An independent camera miss checks Blender's own image orientation,
    # with bright colours in distinct longitude and latitude quadrants.
    settings.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = 1
    scene.cycles.use_denoising = False
    settings.filepath = str(OUT / "sky-probe.exr")
    assert bpy.ops.render.render(write_still=True) == {'FINISHED'}
    probe = bpy.data.images.load(settings.filepath,check_existing=False)
    pixels = np.array(probe.pixels[:], dtype=np.float32).reshape(120,160,4)[::-1]
    raw = np.fromfile(OUT / "dome-reference/frame.rgba",np.float32).reshape(pixels.shape)
    for x in (30,130):
        print("World orientation probe", x, pixels[8,x], raw[8,x], flush=True)
        assert np.allclose(pixels[8,x],raw[8,x],atol=.0001)
    print("World direction probes PASS",flush=True)
    mote_engine.unregister()
elif MODE == "porcelain":
    mote_engine.register()
    make_scene()
    m = bpy.data.materials["Clay"].mote_openpbr
    assert len(mote_engine.PBR_FIELDS)==41 and m.specular_ior==1.5
    m.enabled = True
    graph = bpy.data.texts.new("OpenPBR")
    graph.write(json.dumps(json.loads((OUT/"porcelain.mote").read_text())["materials"][1]))
    m.graph = graph
    render_final("porcelain")
    m.coat_weight = 0.
    render_final("uncoated")
    mesh = bpy.data.objects["Clay"].data.mote_refinement
    assert mesh.levels==0 and mesh.scheme=="linear" and mesh.seams=="reject" and mesh.normals=="auto"
    mesh.levels, mesh.scheme = 3, "loop"
    graph.clear()
    graph.write(json.dumps(json.loads((OUT/"relief.mote").read_text())["materials"][1]))
    bpy.context.view_layer.update()
    render_final("relief")
    assert mesh.strategy=="uniform" and mesh.min_levels==mesh.target_edge_pixels==mesh.target_displacement_error==0
    mesh.scheme,mesh.strategy,mesh.min_levels="linear","adaptive",1
    mesh.target_edge_pixels,mesh.target_displacement_error=22.,.01
    bpy.context.view_layer.update()
    render_final("tessellated")
    m.geometry_normal = (0,-1,0)
    assert mote_engine.openpbr_surface(m,[])["inputs"]["geometry_normal"]==[0,0,1]
    mote_engine.unregister()
elif MODE == "fabric":
    sys.path.insert(0,str(ROOT/"tests"))
    from mapped_blender import setup
    mote_engine.register()
    make_scene()
    setup(bpy)
    snapshot = mote_engine.snapshot(bpy.context.evaluated_depsgraph_get())
    assert snapshot["materials"][0]["maps"]["uv_set"] == "Fabric"
    assert len(snapshot["textures"]) == 3
    render_final("fabric")
    mote_engine.unregister()
elif MODE == "verify":
    compare("batch0001")
else:
    mote_engine.register()
    make_scene()
    render_final()
    if MODE == "gui":
        gui()
    else:
        bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "studio.blend"), copy=True)
        settings.image_settings.media_type = 'MULTI_LAYER_IMAGE'
        settings.image_settings.color_depth = '32'
        settings.image_settings.exr_codec = 'ZIP'
        settings.filepath = str(OUT / "passes.exr")
        scene.mote_geometry_passes = scene.mote_sampling_passes = True
        assert bpy.ops.render.render(write_still=True) == {'FINISHED'}
        scene.mote_geometry_passes = scene.mote_sampling_passes = False
        settings.image_settings.media_type = 'IMAGE'
        settings.image_settings.file_format = 'OPEN_EXR'
        scene.mote_noise_permille, scene.mote_pilot_spp, scene.mote_min_spp = 55, 12, 7
        render_final("adaptive")
        scene.mote_noise_permille = 0
        previous = scene.camera.data.clip_end
        scene.camera.data.clip_end = 4.25
        bpy.context.view_layer.update()
        render_final("clipped")
        scene.camera.data.clip_end = previous
        rays=bpy.data.objects["Clay"].mote_visibility
        assert rays.camera and rays.shadow and rays.secondary
        rays.camera=rays.secondary=False
        bpy.context.view_layer.update()
        render_final("shadow_only")
        rays.camera=rays.secondary=True
        lamp = bpy.data.lights.new("Rim", 'AREA')
        lamp.shape, lamp.size, lamp.size_y = 'RECTANGLE', 1, 2
        lamp.color, lamp.energy, lamp.normalize = (.15, .5, 1), 18 * math.pi, True
        rim = add("Rim", lamp, (3.2, .5, 1.6))
        rim.rotation_euler = (math.pi/2, 0, math.pi/2)
        bpy.context.view_layer.update()
        render_final("pair")
        # Supersede a finished but unpublished frame. Cancel the next in flight.
        graph = bpy.context.evaluated_depsgraph_get()
        data = mote_engine.snapshot(graph)
        assert len(data["lights"]) == 2
        camera = scene.camera
        camera.data.shift_x = .125
        camera.data.dof.use_dof = True
        camera.data.dof.aperture_fstop = 2
        camera.data.dof.focus_distance = 5
        bpy.context.view_layer.update()
        projection = camera.calc_matrix_camera(graph, x=160, y=120)
        frame = mote_engine.camera_frame(camera.matrix_world, projection, 1, camera.data)
        assert abs(frame['shift'][0]-.25) < 1e-6
        assert frame['radius'] == .0125 and frame['focus'] == 5
        worker = mote_engine.Worker()
        try:
            worker.submit(data, 160, 120, frame, 8, 42)
            while not worker.ready():
                time.sleep(.005)
            assert worker.finish(discard=True) is None and not worker.output.exists()
            assert worker.sample_progress() is None
            worker.submit(data, 160, 120, frame, 65536, 42)
            while 'progress 32 65536' not in worker.log.read_text():
                assert not worker.ready()
                time.sleep(.005)
            done, total = worker.sample_progress()
            assert total == 65536 and 32 <= done < total
            child = worker.child
        finally:
            worker.close()
        assert child.poll() is not None and not worker.dir.exists()
        print("Worker cancellation PASS", flush=True)
        mote_engine.unregister()
