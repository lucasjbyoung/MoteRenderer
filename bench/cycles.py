# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Mote Renderer contributors
# Distributed without warranty. See LICENSES/GPL-3.0-or-later.txt.

"""Run with the existing Blender CLI and --background --factory-startup."""
import bpy
from pathlib import Path
import sys
import time
sys.path.insert(0, str(Path(__file__).parent))
import studio

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = 'CYCLES'
prefs = bpy.context.preferences.addons['cycles'].preferences
prefs.compute_device_type = 'METAL'
prefs.refresh_devices()
for dev in prefs.devices:
    dev.use = dev.type == 'METAL'
    print('Cycles', dev.name, dev.type, dev.use)
assert any(d.use for d in prefs.devices)
scene.cycles.device = 'GPU'
scene.cycles.max_bounces = 10
scene.cycles.diffuse_bounces = 10
scene.cycles.use_denoising = False
scene.cycles.use_adaptive_sampling = False
scene.cycles.seed = 42
scene.cycles.pixel_filter_type = 'BOX'
scene.render.resolution_percentage = 100
scene.render.resolution_x = 160
scene.render.resolution_y = 120
scene.render.image_settings.file_format = 'OPEN_EXR'
scene.render.image_settings.color_depth = '32'
scene.render.image_settings.color_mode = 'RGB'
scene.render.use_persistent_data = True
scene.world = None
cam = bpy.data.cameras.new('Camera')
cam.lens = 50
cam.sensor_width = 56
cam.sensor_fit = 'HORIZONTAL'
scene.camera = bpy.data.objects.new('Camera', cam)
scene.collection.objects.link(scene.camera)
scene.camera.location = (0,1.4,5)
for name, (vertices, faces, color) in zip(('Floor','Clay','Key'),(studio.floor,studio.pyramid,studio.light)):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    scene.collection.objects.link(bpy.data.objects.new(name, mesh))
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    tree = mat.node_tree
    tree.nodes.clear()
    shader = tree.nodes.new('ShaderNodeEmission' if name == 'Key' else 'ShaderNodeBsdfDiffuse')
    shader.inputs['Color'].default_value = (*color,1)
    if name != 'Key':
        shader.inputs['Roughness'].default_value = 0
    tree.links.new(shader.outputs[0],tree.nodes.new('ShaderNodeOutputMaterial').inputs['Surface'])
    mesh.materials.append(mat)
for count in (1,32,32):
    scene.cycles.samples = count
    scene.render.filepath = str(Path('build/compare/cycles.exr').resolve())
    tick = time.perf_counter()
    bpy.ops.render.render(write_still=True)
    print('Cycles', count, 'spp incl write ms', 1000*(time.perf_counter()-tick))
