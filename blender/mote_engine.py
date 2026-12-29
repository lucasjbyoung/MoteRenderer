# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright 2026 Mote Renderer contributors
# Distributed without warranty. See LICENSES/GPL-3.0-or-later.txt.

"""Session-local Blender adapter. No host library is loaded by mote-render."""
import json
import math
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import weakref

import bpy
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "build/mote-render"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def world(v):
    # Blender right-handed Z up -> Mote right-handed Y up.
    return [v.x, v.z, -v.y]


def camera_frame(matrix, projection, scale, camera=None):
    require(abs(projection[3][3]) < 1e-6 and min(projection[0][0], projection[1][1]) > 0,
            "Mote requires perspective projection")
    x, y, z = (v.normalized() for v in matrix.to_3x3().col)
    frame = dict(eye=world(matrix.translation * scale), forward=world(-z),
                 right=world(x / projection[0][0]), up=world(y / projection[1][1]),
                 shift=[projection[0][2], projection[1][2]])
    if camera:
        frame.update(near_clip=camera.clip_start*scale,far_clip=camera.clip_end*scale)
    if camera and camera.dof.use_dof:
        dof = camera.dof
        require(dof.aperture_blades == 0 and dof.aperture_ratio == 1 and not dof.focus_subtarget,
                "Only round apertures and object or distance focus are supported")
        focus = dof.focus_distance
        if dof.focus_object:
            focus = (matrix.translation - dof.focus_object.matrix_world.translation).dot(z)
        frame.update(radius=camera.lens * .001 / (2 * dof.aperture_fstop), focus=focus * scale)
    return frame


def image_maps(node, active_uv, textures, resources):
    maps = {}
    for socket in node.inputs:
        if not socket.is_linked:
            continue
        key = {"Color":"color", "Base Color":"color", "Roughness":"roughness", "Normal":"normal"}.get(socket.name)
        require(key, f"Unsupported link to {socket.name}")
        link = socket.links[0]
        tangent_uv = ""
        if key == "normal":
            bump = link.from_node
            require(bump.type == 'NORMAL_MAP' and bump.space == 'TANGENT' and not bump.mute and
                    not bump.inputs['Strength'].is_linked and bump.inputs['Color'].is_linked,
                    "Expected tangent Normal Map with constant strength")
            maps["strength"] = bump.inputs['Strength'].default_value
            tangent_uv = bump.uv_map or active_uv
            link = bump.inputs['Color'].links[0]
        tex = link.from_node
        require(tex.type == 'TEX_IMAGE' and not tex.mute and tex.projection == 'FLAT' and
                link.from_socket.name == 'Color' and tex.image and tex.image.source in {'FILE','GENERATED'},
                "Expected a single flat Image Texture")
        require(tex.interpolation in {'Closest','Linear'} and tex.extension in {'REPEAT','EXTEND'},
                "Use closest or linear and repeat or extend")
        uv = active_uv
        vector = tex.inputs['Vector']
        if vector.is_linked:
            coord = vector.links[0].from_node
            require(coord.type == 'UVMAP' and not coord.mute and not coord.from_instancer, "Expected UV Map coordinates")
            uv = coord.uv_map or active_uv
        require(uv and maps.get("uv_set",uv)==uv and (not tangent_uv or tangent_uv==uv),
                "All material images and tangents require one common UV map")
        maps["uv_set"] = uv
        image = tex.image
        data = image.colorspace_settings.is_data
        require(key == "color" or data, "Normal and roughness images must be Non-Color")
        token = (image.as_pointer(), tex.extension, tex.interpolation)
        if token not in resources:
            w,h = image.size
            require(w and h and w*h <= 1024*1024 and image.channels == 4,
                    "Use RGBA textures up to one megapixel for the JSON bridge")
            values = np.empty(w*h*4, dtype=np.float32)
            image.pixels.foreach_get(values)
            rgba = values.reshape(-1,4)
            require(np.all(rgba[:,3]==1) and np.isfinite(rgba).all() and rgba.min()>=0 and rgba.max()<=1,
                    "Expected opaque image values in [0,1]")
            grey = np.array_equal(rgba[:,0],rgba[:,1]) and np.array_equal(rgba[:,0],rgba[:,2])
            resources[token] = (len(textures), grey)
            textures.append(dict(width=w, height=h, space="raw" if data else "linear",
                wrap="repeat" if tex.extension=='REPEAT' else "clamp",
                filter="nearest" if tex.interpolation=='Closest' else "trilinear",
                tiles=[dict(number=1001,pixels=rgba[:,:3].tolist())]))
        maps[key], grey = resources[token]
        require(key != "roughness" or grey, "Use a greyscale roughness map")
    return maps


def surface(material, scale, active_uv, textures, resources):
    if not material:
        return dict(kind="diffuse", color=[.8] * 3)
    options = getattr(material, "mote_openpbr", None)
    if options and options.enabled:
        return openpbr_surface(options, textures)
    tree = material.node_tree
    if not tree:
        return dict(kind="diffuse", color=list(material.diffuse_color[:3]))
    output = next((n for n in tree.nodes if n.type == 'OUTPUT_MATERIAL' and n.is_active_output), None)
    require(output and output.inputs['Surface'].is_linked and
            not any(i.is_linked for i in output.inputs if i.name not in {'Surface', 'Volume'}),
            f"{material.name} requires a single surface")
    node = output.inputs['Surface'].links[0].from_node
    require(node.type in {'BSDF_DIFFUSE', 'BSDF_GLASS', 'BSDF_PRINCIPLED'} and
            not node.mute, f"{material.name} requires Diffuse, Glass or basic Principled")
    maps = image_maps(node, active_uv, textures, resources)
    def mapped(desc):
        if maps:
            desc["maps"] = maps
            if "color" in maps:
                desc["color"] = [1,1,1]
        return desc
    def value(name):
        return node.inputs[name].default_value
    volume = output.inputs['Volume']
    absorption = None
    if volume.is_linked:
        medium = volume.links[0].from_node
        require(node.type == 'BSDF_GLASS' and medium.type == 'VOLUME_ABSORPTION' and
                not medium.mute and not any(i.is_linked for i in medium.inputs),
                "Only constant Volume Absorption on closed glass is supported")
        density = medium.inputs['Density'].default_value / scale
        absorption = [(1-c)*density for c in medium.inputs['Color'].default_value[:3]]
    rough = value('Roughness')
    if node.type == 'BSDF_GLASS':
        glass = dict(kind="dielectric", color=list(value('Color')[:3]), ior=value('IOR'),
                     alpha=max(.02, rough**2) if rough else 0)
        if absorption is not None:
            glass["absorption"] = absorption
        return mapped(glass)
    if node.type == 'BSDF_DIFFUSE':
        require(rough == 0, "Diffuse requires zero roughness")
        return mapped(dict(kind="diffuse", color=list(value('Color')[:3])))
    require(value('Metallic') in (0, 1) and value('Alpha') == 1 and
            not any(value(n) for n in ('Transmission Weight', 'Subsurface Weight',
                                       'Emission Strength', 'Coat Weight', 'Sheen Weight')),
            "Principled supports only opaque matte or fully metallic surfaces")
    color = list(value('Base Color')[:3])
    if value('Metallic'):
        return mapped(dict(kind="conductor", color=color, alpha=max(.02, rough**2)))
    return mapped(dict(kind="diffuse", color=color))


def emitter(lamp, matrix, scale):
    require(lamp.type in {"SUN","POINT"} or (lamp.type == 'AREA' and
            lamp.shape in {'SQUARE', 'RECTANGLE'} and lamp.spread >= math.pi - 1e-5),
            "Use a sun, point or rectangular area light with full spread")
    require(lamp.use_shadow and lamp.energy>=0,"Expected a nonnegative, shadow-casting light")
    tint = [1, 1, 1]
    if lamp.node_tree:
        output = next((n for n in lamp.node_tree.nodes if n.type == 'OUTPUT_LIGHT' and n.is_active_output), None)
        require(output and output.inputs['Surface'].is_linked, "Expected light emission")
        shader = output.inputs['Surface'].links[0].from_node
        require(shader.type == 'EMISSION' and not any(i.is_linked for i in shader.inputs),
                "Only constant light emission is supported")
        tint = [c * shader.inputs['Strength'].default_value for c in shader.inputs['Color'].default_value[:3]]
    power = lamp.energy * 2**lamp.exposure
    if lamp.use_temperature:
        tint = [x*y for x,y in zip(tint,lamp.temperature_color)]
    rgb = [c*t for c,t in zip(lamp.color,tint)]
    require(min(rgb)>=0,"Negative light colour")
    if lamp.type in {"POINT","SUN"}:
        require(lamp.normalize,"Use normalized point or sun lighting")
        if lamp.type == "SUN":
            angle = lamp.angle
            require(0 <= angle <= math.pi, "Sun diameter exceeds a hemisphere")
            return dict(kind="sun", direction=world(matrix.to_3x3().col[2].normalized()),
                        irradiance=[c*power for c in rgb], angle=angle)
        return dict(kind="point", center=world(matrix.translation*scale),
                    intensity=[c*power/(4*math.pi) for c in rgb], radius=lamp.shadow_soft_size*scale)
    u, v, z = matrix.to_3x3().col
    u = u * (.5 * lamp.size * scale)
    v = v * (-.5 * (lamp.size if lamp.shape == 'SQUARE' else lamp.size_y) * scale)
    if u.cross(v).dot(z) > 0:
        v.negate()
    area = 4 * u.cross(v).length
    require(area > 0, "Invalid emitter area")
    radiance = power / (math.pi * (area if lamp.normalize else 1))
    return dict(center=world(matrix.translation * scale), u=world(u), v=world(v),
                emission=[c*radiance for c in rgb])


def environment(world_data):
    if not world_data:
        return None
    tree = world_data.node_tree
    if not tree:
        return dict(width=1, height=1, pixels=[list(world_data.color)])
    target = next((n for n in tree.nodes if n.type == 'OUTPUT_WORLD' and n.is_active_output), None)
    require(target and not target.inputs["Volume"].is_linked, "Use one active World Output without a volume")
    surface_link = target.inputs["Surface"].links
    if not surface_link:
        return None
    background = surface_link[0].from_node
    require(background.type == 'BACKGROUND' and not background.mute and not background.inputs["Strength"].is_linked,
            "Use a Background with constant strength")
    strength = background.inputs["Strength"].default_value
    color = background.inputs["Color"]
    if not color.is_linked:
        return dict(width=1, height=1, pixels=[list(color.default_value[:3])], intensity=strength)
    link = color.links[0]
    node = link.from_node
    require(node.type == 'TEX_ENVIRONMENT' and not node.mute and node.projection == 'EQUIRECTANGULAR'
            and link.from_socket.name == 'Color' and not node.inputs["Vector"].is_linked
            and node.image and node.image.source in {'FILE','GENERATED'} and node.interpolation == 'Closest',
            "Use a Closest equirectangular Environment Texture without vector mapping")
    image = node.image
    w,h = image.size
    require(0 < w <= 4096 and 0 < h <= 2048 and w*h <= 1048576 and image.channels == 4,
            "Use an RGBA environment up to one megapixel")
    values = np.empty(w*h*4, dtype=np.float32)
    image.pixels.foreach_get(values)
    rgba = values.reshape(h,w,4)
    require(np.all(rgba[:,:,3] == 1) and np.isfinite(rgba).all() and rgba.min() >= 0,
            "Expected finite nonnegative opaque environment")
    # Blender's image centre looks along +X. First row here faces +Z in Blender.
    return dict(width=w, height=h, pixels=rgba[::-1,:,:3].reshape(-1,3).tolist(), intensity=strength, rotation=90)


def strand_groups(curves, slots):
    """Read the evaluated hair data once. Keep local coordinates for affine instances."""
    count = len(curves.curves)
    if not count:
        return {}
    size = len(curves.points)
    require(0 < count <= 1048576 and 0 < size-count <= 1048576, "Invalid hair group size")
    attrs = curves.attributes
    def attribute(name, domain, kind):
        field = attrs.get(name)
        require(field and field.domain == domain and field.data_type == kind and
                len(field.data) == (size if domain == 'POINT' else count),
                f"Expected {domain} {kind} attribute {name} on hair")
        return field.data

    # Blender 5.3.1 stores Poly as 1. Absent curve_type means Catmull-Rom.
    require("curve_type" in attrs and all(row.value==1 for row in attribute("curve_type","CURVE","INT8")),
            "Use Poly hair curves. Cubic splines require explicit conversion.")
    if "cyclic" in attrs:
        require(not any(row.value for row in attribute("cyclic","CURVE","BOOLEAN")),
                "Cyclic hair curves are unsupported")
    offsets = np.empty(count+1,dtype=np.int32)
    curves.curve_offset_data.foreach_get("value",offsets)
    lengths = np.diff(offsets)
    require(offsets[0]==0 and offsets[-1]==size and np.all(lengths>=2),"Invalid hair offsets")
    points = np.empty(size*3,dtype=np.float32)
    attribute("position","POINT","FLOAT_VECTOR").foreach_get("vector",points)
    points = points.reshape(size,3)
    widths = np.empty(size,dtype=np.float32)
    attribute("radius","POINT","FLOAT").foreach_get("value",widths)
    widths *= 2
    require(np.isfinite(points).all() and np.max(np.abs(points))<=1e6,"Invalid hair centres")
    require(np.all((widths>=1e-7) & (widths<=1e5)), "Expected positive hair radii within the supported range")
    ids = None
    if "id" in attrs:
        ids = np.empty(count,dtype=np.int32)
        attribute("id","CURVE","INT").foreach_get("value",ids)
        require(len(np.unique(ids))==count, "Duplicate strand ID")
    roots = None
    if "surface_uv_coordinate" in attrs:
        roots = np.empty(count*2,dtype=np.float32)
        attribute("surface_uv_coordinate","CURVE","FLOAT2").foreach_get("vector",roots)
        roots = roots.reshape(count,2)
        require(np.isfinite(roots).all() and np.max(np.abs(roots))<=1e6,"Invalid hair root UVs")
    bindings = np.zeros(count,dtype=np.int32)
    if "material_index" in attrs:
        attribute("material_index","CURVE","INT").foreach_get("value",bindings)
    require(np.all((bindings>=0) & (bindings<max(1,slots))),"Invalid hair material slot")
    # Group in stable source order without a full point scan per material.
    order = np.argsort(bindings,kind="stable")
    result = {}
    for group in np.split(order,np.flatnonzero(np.diff(bindings[order]))+1):
        lens = lengths[group]
        first = np.cumsum(lens)-lens
        indices = np.arange(int(lens.sum()))+np.repeat(offsets[group]-first,lens)
        record = dict(counts=lens.tolist(),points=points[indices].tolist(),widths=widths[indices].tolist())
        if ids is not None:
            record["ids"] = ids[group].tolist()
        if roots is not None:
            record["root_uvs"] = roots[group].tolist()
        result[int(bindings[group[0]])] = dict(strands=record)
    return result


def snapshot(graph):
    scene = graph.scene_eval
    scale = scene.unit_settings.scale_length
    meshes, materials, instances = [], [], []
    seen, slots = {}, {}
    textures, resources = [], {}
    lights = []
    point_sphere = None
    point_count = 0
    for item in graph.object_instances:
        if not item.show_self:
            continue
        ob, matrix = item.object, item.matrix_world
        if ob.type in {'EMPTY', 'CAMERA', 'ARMATURE', 'LATTICE'}:
            continue
        if ob.type == 'LIGHT':
            lights.append(emitter(ob.data, matrix, scale))
            continue
        if ob.type == 'POINTCLOUD':
            cloud = ob.data
            count = len(cloud.points)
            if not count:
                continue
            point_count += count
            require(point_count <= 1000000, "Over one million evaluated points")
            if point_sphere is None:
                point_sphere = len(meshes)
                meshes.append(dict(primitive="sphere"))
            attrs = cloud.attributes
            require("radius" in attrs and attrs["radius"].data_type == 'FLOAT',
                    "Set a radius for each point")
            ids = [row.value for row in attrs["id"].data] if "id" in attrs else range(count)
            require(len(ids)==count and len(set(ids))==count, "Expected unique point IDs")
            bindings = attrs.get("material_index")
            visibility = ob.mote_visibility
            columns = [v*scale for v in matrix.to_3x3().col]
            for i in sorted(range(count), key=ids.__getitem__):
                slot = bindings.data[i].value if bindings else 0
                require(0 <= slot < max(1,len(ob.material_slots)), "Invalid point material")
                mat = ob.material_slots[slot].material if ob.material_slots else None
                binding = (mat,None)
                if binding not in slots:
                    slots[binding] = len(materials)
                    materials.append(surface(mat, scale, None, textures, resources))
                point = cloud.points[i]
                radius = point.radius
                require(math.isfinite(radius) and radius > 0, "Expected positive point radii")
                basis = [world(v*radius) for v in columns]
                instance = dict(mesh=point_sphere,material=slots[binding],
                                transform=basis+[world((matrix @ point.co)*scale)])
                if any(visibility.is_property_set(name) for name in VISIBILITY_FIELDS):
                    instance["visibility"] = {name:getattr(visibility,name) for name in VISIBILITY_FIELDS}
                instances.append(instance)
            continue
        require(ob.type in {'MESH','CURVES'}, f"Unsupported object {ob.name} ({ob.type})")
        mesh = ob.data
        key = mesh.as_pointer()
        hair = ob.type == 'CURVES'
        if hair and key not in seen:
            seen[key] = {}
            for slot, node in strand_groups(mesh,len(ob.material_slots)).items():
                seen[key][slot] = len(meshes)
                meshes.append(node)
        elif key not in seen:
            mesh.calc_loop_triangles()
            groups = {}
            for tri in mesh.loop_triangles:
                groups.setdefault(tri.material_index, []).append(tri)
            seen[key] = {}
            vertices = [list(v.co) for v in mesh.vertices]
            for slot, triangles in groups.items():
                seen[key][slot] = len(meshes)
                indices = [v for tri in triangles for v in tri.vertices]
                entry = dict(vertices=vertices, indices=indices)
                options = mesh.mote_refinement
                if any(options.is_property_set(name) for name in REFINEMENT_FIELDS):
                    entry["refinement"] = {name:getattr(options,name) for name in REFINEMENT_FIELDS
                                           if options.strategy=="adaptive" or name not in ADAPTIVE_FIELDS}
                loops = [i for tri in triangles for i in tri.loops]
                used = {index:k for k,index in enumerate(dict.fromkeys(loops))}
                refs = [used[i] for i in loops]
                if mesh.uv_layers:
                    entry["uv_sets"] = [dict(name=layer.name, values=[list(layer.uv[i].vector) for i in used],
                                             indices=refs) for layer in mesh.uv_layers]
                if mesh.has_custom_normals or any(tri.use_smooth for tri in triangles):
                    entry["normals"] = dict(values=[list(mesh.corner_normals[i].vector) for i in used], indices=refs)
                meshes.append(entry)
        # Keep mesh vertices local. Convert each evaluated instance basis exactly once.
        columns = [world(v * scale) for v in matrix.to_3x3().col] + [world(matrix.translation * scale)]
        for slot, mesh_id in seen[key].items():
            mat = ob.material_slots[slot].material if slot < len(ob.material_slots) else None
            if hair:
                active_uv = "st" if "root_uvs" in meshes[mesh_id]["strands"] else None
            else:
                active_uv = next((layer.name for layer in mesh.uv_layers if layer.active_render), None)
            binding = (mat,active_uv)
            if binding not in slots:
                slots[binding] = len(materials)
                materials.append(surface(mat, scale, active_uv, textures, resources))
            instance=dict(mesh=mesh_id, material=slots[binding], transform=columns)
            visibility=ob.mote_visibility
            if any(visibility.is_property_set(name) for name in VISIBILITY_FIELDS):
                instance["visibility"]={name:getattr(visibility,name) for name in VISIBILITY_FIELDS}
            instances.append(instance)
    sky = environment(scene.world)
    emission = any(m["kind"]=="open_pbr_surface" and m.get("inputs",{}).get("emission_luminance")
                   for m in materials)
    require(len(lights) <= 64 and (lights or sky or emission) and instances,
            "Mote needs meshes, strands or points and up to 64 lights, a World or a mesh emitter")
    data = dict(version=1, meshes=meshes, materials=materials, instances=instances)
    if lights:
        data["lights"] = lights
    if sky:
        data["environment"] = sky
    if textures:
        data["textures"] = textures
    return data


def deformation_shot(context, first, last):
    """Collect an evaluated, fixed-topology clip. Caller owns cache preparation and file output."""
    from fractions import Fraction
    scene = context.scene
    require(type(first) is int and type(last) is int and -1000000 <= first < last <= 1000000
            and last-first < 65536, "Expected a contiguous deformation range")
    original, sub = scene.frame_current, scene.frame_subframe
    reference, witnesses, samples = None, None, {}
    budget = 0
    try:
        for frame in range(first, last+1):
            scene.frame_set(frame)
            graph = context.evaluated_depsgraph_get()
            evaluated = graph.scene_eval
            # Avoid retaining Blender's transient dependency graph objects.
            identities = [(item.object.original.name_full, tuple(item.persistent_id))
                          for item in graph.object_instances if item.show_self]
            require(witnesses is None or witnesses == identities, "Object identities changed in deformation shot")
            witnesses = identities
            sample = snapshot(graph)
            settings = evaluated.render
            cam = evaluated.camera
            require(cam and cam.data.type == "PERSP", "Select a perspective camera")
            w = settings.resolution_x*settings.resolution_percentage//100
            h = settings.resolution_y*settings.resolution_percentage//100
            proj = cam.calc_matrix_camera(graph, x=w, y=h, scale_x=settings.pixel_aspect_x,
                                          scale_y=settings.pixel_aspect_y)
            camera = camera_frame(cam.matrix_world, proj, evaluated.unit_settings.scale_length, cam.data)
            sample.update(width=w, height=h, camera=camera)
            for index, mesh in enumerate(sample["meshes"]):
                if "primitive" in mesh or "strands" in mesh:
                    continue
                for field, values in (("vertices", mesh.pop("vertices")),
                                      ("normals/values", mesh.get("normals", {}).pop("values", None))):
                    if values is None:
                        continue
                    path = f"/meshes/{index}/{field}"
                    keys = samples.setdefault(path, [])
                    require(len(keys)==frame-first and (not keys or len(keys[0]["value"])==len(values)),
                            "Vertex or normal counts changed in deformation shot")
                    budget += len(values)
                    require(budget<=4000000, "Split the clip into smaller deformation ranges")
                    keys.append(dict(time=frame, value=values))
            require(reference is None or reference==sample,
                    "Deformation capture requires fixed topology, UVs, bindings, transforms, camera and lighting")
            reference = sample
    finally:
        scene.frame_set(original, subframe=sub)
    tracks = []
    for path, keys in samples.items():
        require(len(keys)==last-first+1, "Missing deformation sample")
        _, _, index, field = path.split("/",3)
        mesh = reference["meshes"][int(index)]
        initial = keys[0]["value"]
        if field=="vertices":
            mesh["vertices"] = initial
        else:
            mesh["normals"]["values"] = initial
        if any(key["value"]!=initial for key in keys):
            tracks.append(dict(path=path, keys=keys))
    fps = Fraction(scene.render.fps / scene.render.fps_base).limit_denominator(1001)
    reference["animation"] = dict(start=first, end=last, fps=[fps.numerator,fps.denominator], tracks=tracks)
    return reference


class Worker:
    """One outstanding request per private directory. No bpy calls on background threads."""
    busy = False
    log_offset = 0

    def __init__(self):
        self.temp = tempfile.TemporaryDirectory(prefix="mote-blender-")
        self.dir = Path(self.temp.name)
        self.output = self.dir / "out"
        self.log = self.dir / "worker.log"
        with self.log.open("wb") as log:
            self.child = subprocess.Popen([CLI, "--preview-session"], cwd=self.dir,
                                          stdin=subprocess.PIPE, stdout=log, stderr=subprocess.STDOUT)

    def submit(self, data, w, h, camera, samples, seed, geometry=False,
               statistics=False, noise=0, minimum=4, pilot=16):
        require(not self.busy, "Previous frame still active")
        self.shape = (h, w, 4)
        self.start = time.monotonic()
        with (self.dir / "scene.mote").open("w") as stream:
            json.dump(dict(data, camera=camera, width=w, height=h), stream, allow_nan=False)
        self.aovs = "all" if geometry and statistics else "geometry" if geometry else "sampling" if statistics else "none"
        self.child.stdin.write(f"{samples} {seed} {self.aovs} {noise} {minimum} {pilot}\n".encode("ascii"))
        self.child.stdin.flush()
        self.busy = True

    def __del__(self):
        if getattr(self, "child", None):
            self.close()

    def ready(self):
        return self.output.exists() or self.child.poll() is not None

    def sample_progress(self):
        # Read a small tail of this submission only, without consuming finish()'s log.
        with self.log.open("rb") as stream:
            stream.seek(max(self.log_offset, stream.seek(0, 2)-2048))
            lines = stream.read(2048).split(b"\n")[:-1]
        for line in reversed(lines):
            if line.startswith(b"progress "):
                _, done, total = line.split()
                return int(done), int(total)
        return None

    def finish(self, discard=False):
        with self.log.open("rb") as stream:
            stream.seek(self.log_offset)
            log = stream.read().decode(errors="replace")
            self.log_offset = stream.tell()
        print(log, end="", flush=True)
        if not self.output.exists():
            raise RuntimeError(log.strip().splitlines()[-1] if log else "Metal worker stopped")
        if not discard:
            pixels = np.fromfile(self.output / "frame.rgba", dtype="<f4").reshape(self.shape)
            self.passes = []
            if self.aovs in ("geometry","all"):
                layout = np.dtype([("z", "<f4"), ("normal", "<f4", 3), ("ids", "<u4", 4)])
                values = np.fromfile(self.output / "frame.geom", dtype=layout).reshape(self.shape[:2])[::-1]
                require(values["ids"].max() <= 2**24, "Geometry ID exceeds Blender float precision")
                # Mote X,Y,Z -> Blender X,-Z,Y. Axial depth stays in metres.
                normals = values["normal"][..., [0,2,1]].copy()
                normals[..., 1] *= -1
                self.passes = [values["z"], normals] + [values["ids"][..., i] for i in range(4)]
            if self.aovs in ("sampling","all"):
                layout = np.dtype([("count","<u4"), ("mean","<f4"), ("variance","<f4"), ("error","<f4")])
                values = np.fromfile(self.output / "frame.stats", dtype=layout).reshape(self.shape[:2])[::-1]
                self.passes.extend(values[key] for key in layout.names)
        shutil.rmtree(self.output)
        self.busy = False
        if discard:
            print("Mote discarded superseded viewport frame", flush=True)
            return
        print(f"Mote Blender worker {(time.monotonic()-self.start)*1000:.3f} ms", flush=True)
        return pixels[::-1].copy()  # Combined and GPU textures are bottom first.

    def close(self):
        try:
            self.child.stdin.close()
        except BrokenPipeError:
            pass
        if self.busy and self.child.poll() is None:
            self.child.terminate()
        try:
            self.child.wait(timeout=.2)
        except subprocess.TimeoutExpired:
            self.child.kill()
            self.child.wait()
        self.child = None
        self.temp.cleanup()


def wake_viewport(area, worker):
    # Blender may coalesce tag_redraw inside view_draw. Wake the area from
    # the main event loop even when the mouse is idle. Hold no engine alive.
    ref = weakref.ref(worker)
    submitted = worker.start
    # A ready file precedes texture upload. Allow a bounded wait for a draw,
    # then space out redraws of the cached texture across window presents.
    ready_at = None
    delays = iter((.02, .04, .06, .10, .15, .25, .35, .5))
    def poll():
        nonlocal ready_at
        current = ref()
        if not current or not current.child or current.start != submitted:
            return None
        if current.busy:
            if not current.ready():
                return .01
            if ready_at is None:
                ready_at = time.monotonic()
            elif time.monotonic() - ready_at > 2:
                return None
        try:
            area.tag_redraw()
        except ReferenceError:
            return None
        return .05 if current.busy else next(delays, None)
    bpy.app.timers.register(poll, first_interval=.01)


GEOMETRY_PASSES = (("Mote Depth", "Z"), ("Mote Normal", "XYZ"), ("Mote Instance", "X"),
                   ("Mote Material", "X"), ("Mote Primitive", "X"), ("Mote Light", "X"))


SAMPLING_PASSES = (("Mote Samples", "X"), ("Mote Luminance", "X"), ("Mote Variance", "X"), ("Mote Std Error", "X"))


def pass_names(scene):
    return ((GEOMETRY_PASSES if scene.mote_geometry_passes else ()) +
            (SAMPLING_PASSES if scene.mote_sampling_passes else ()))


# Blender can construct a new engine for each frame. Lend an idle worker only
# within the same render operation. Never put a running job in this cache.
_sessions = {}


@bpy.app.handlers.persistent
def end_render(scene, *_):
    idle = _sessions.pop(scene.session_uid, None)
    if idle:
        idle.pop().close()


@bpy.app.handlers.persistent
def begin_render(scene, *_):
    end_render(scene)
    if scene.render.engine == 'MOTE':
        _sessions[scene.session_uid] = []


@bpy.app.handlers.persistent
def clear_renders(*_):
    for idle in _sessions.values():
        if idle:
            idle.pop().close()
    _sessions.clear()


def frame_problem(settings):
    if settings.use_border:
        return "Disable Render Region for Mote"
    if settings.use_multiview:
        return "Disable Stereoscopy for Mote"
    if settings.film_transparent:
        return "Use an opaque film for Mote"
    if settings.use_motion_blur:
        return "Disable Blender motion blur for Mote"


class MoteEngine(bpy.types.RenderEngine):
    bl_idname = "MOTE"
    bl_label = "Mote"
    bl_use_preview = False
    worker = None
    texture = None
    geometry = None
    signature = None

    def update_render_passes(self, scene, renderlayer):
        self.register_pass(scene, renderlayer, "Combined", 4, "RGBA", "COLOR")
        for name, channels in pass_names(scene):
            self.register_pass(scene, renderlayer, name, len(channels), channels,
                                   "VECTOR" if len(channels) == 3 else "VALUE")

    def render(self, depsgraph):
        scene = depsgraph.scene_eval
        settings = scene.render
        w, h = self.resolution_x, self.resolution_y
        job = None
        try:
            problem = frame_problem(settings)
            require(not problem, problem)
            obj = self.camera_override or scene.camera
            require(obj and obj.data.type == 'PERSP', "Select a perspective camera")
            projection = obj.calc_matrix_camera(depsgraph, x=w, y=h,
                                                scale_x=settings.pixel_aspect_x,
                                                scale_y=settings.pixel_aspect_y)
            camera = camera_frame(obj.matrix_world, projection, scene.unit_settings.scale_length, obj.data)
            frame = scene.frame_current
            self.update_stats("Mote", f"Rendering frame {frame} on Metal")
            key = depsgraph.scene.session_uid
            idle = _sessions.get(key)
            job = idle.pop() if idle else Worker()
            auxiliary = pass_names(scene)
            require(not scene.mote_noise_permille or scene.mote_min_spp <= scene.mote_samples,
                    "Minimum samples must not exceed final samples")
            data = snapshot(depsgraph)
            if self.test_break():
                return
            job.submit(data, w, h, camera, scene.mote_samples, scene.mote_seed,
                       scene.mote_geometry_passes, scene.mote_sampling_passes,
                       scene.mote_noise_permille, scene.mote_min_spp, scene.mote_pilot_spp)
            del data
            print(f"Mote Blender submitted frame {frame}", flush=True)
            last_progress = None
            next_poll = time.monotonic() + .1
            while not job.ready():
                if self.test_break():
                    return
                if time.monotonic() >= next_poll:
                    progress = job.sample_progress()
                    if progress and progress != last_progress:
                        done, total = progress
                        self.update_progress(done / total)
                        self.update_stats("Mote", f"Frame {frame}   ·   {done} / {total} samples")
                        last_progress = progress
                    next_poll = time.monotonic() + .1
                time.sleep(.005)
            rgba = job.finish()
            if self.test_break():
                return
            layer = depsgraph.view_layer_eval.name
            for name, channels in auxiliary:
                self.add_pass(name, len(channels), channels, layer=layer)
            result = self.begin_result(0, 0, w, h, layer=layer)
            try:
                passes = result.layers[0].passes
                passes['Combined'].rect = rgba.reshape(-1, 4)
                if auxiliary:
                    for (name, channels), data in zip(auxiliary, job.passes, strict=True):
                        values = np.ascontiguousarray(data, dtype=np.float32)
                        passes[name].rect = values.reshape(-1, len(channels))
                    if scene.mote_geometry_passes:
                        print(f"Mote Blender geometry passes {w}x{h}", flush=True)
                    if scene.mote_sampling_passes:
                        print(f"Mote Blender sampling passes {w}x{h}", flush=True)
            except Exception:
                self.end_result(result, cancel=True)
                raise
            self.end_result(result)
            self.update_progress(1)
            print(f"Mote Blender published Combined {w}x{h} {scene.mote_samples} spp frame {frame}", flush=True)
            if idle is not None and _sessions.get(key) is idle and not idle and job.child.poll() is None:
                job.passes = []
                idle.append(job)
                job = None
        except Exception as error:
            self.error_set(str(error))
            self.report({'ERROR'}, str(error))
            raise
        finally:
            if job:
                job.close()

    def view_update(self, context, depsgraph):
        try:
            data = snapshot(depsgraph)
            # Loading an unrelated image can also trigger a host update.
            # Camera and sample changes are handled by the draw signature.
            if data != self.geometry:
                self.geometry = data
                self.signature = self.texture = None
        except Exception as error:
            self.geometry = self.signature = self.texture = None
            self.viewport_error(error)

    def viewport_error(self, error):
        if self.worker:
            self.worker.close()
            self.worker = None
        self.update_stats("Mote", str(error))
        print("Mote viewport:", error, flush=True)

    def view_draw(self, context, depsgraph):
        import gpu
        from gpu_extras.presets import draw_texture_2d
        if self.geometry is None:
            return
        region, view, scene = context.region, context.region_data, context.scene
        w, h = region.width, region.height
        ratio = min(1, 640 / max(w, h))
        size = max(1, round(w * ratio)), max(1, round(h * ratio))
        signature = (size, tuple(map(tuple, view.view_matrix)), tuple(map(tuple, view.window_matrix)),
                     scene.mote_preview_samples, scene.mote_seed)
        try:
            if self.worker and self.worker.busy and not self.worker.ready():
                return
            if self.signature != signature:
                # Drop obsolete completions. Collapse rapid edits to the newest view.
                if self.worker and self.worker.busy:
                    self.worker.finish(discard=True)
                self.signature, self.texture = signature, None
                camera = camera_frame(view.view_matrix.inverted(), view.window_matrix,
                                      scene.unit_settings.scale_length)
                if not self.worker:
                    self.worker = Worker()
                self.worker.submit(self.geometry, *size, camera, *signature[-2:])
                self.update_stats("Mote", "Rendering on Metal")
                wake_viewport(context.area, self.worker)
                return
            if self.worker and self.worker.busy:
                pixels = self.worker.finish()
                # The viewport applies display conversion. Combined stays scene-linear.
                rgb = pixels[:, :, :3]
                rgb /= 1 + rgb
                buf = gpu.types.Buffer('FLOAT', pixels.size, pixels.ravel())
                self.texture = gpu.types.GPUTexture(size, format='RGBA32F', data=buf)
                self.update_stats("Mote", f"{size[0]} x {size[1]}, {scene.mote_preview_samples} spp")
                print(f"Mote Blender viewport {size} Metal", flush=True)
            if self.texture:
                draw_texture_2d(self.texture, (0, 0), w, h)
        except Exception as error:
            self.viewport_error(error)


PBR_FIELDS = {}


def openpbr_surface(options, textures):
    # The optional text block is data. It can carry a complete material and
    # self-contained local textures exported from a Mote scene or MCP revision.
    desc = dict(kind="open_pbr_surface")
    if options.graph:
        desc = json.loads(options.graph.as_string())
        require(isinstance(desc, dict) and desc.get("kind") == "open_pbr_surface",
                "Select a Mote OpenPBR material JSON text block")
        local = desc.pop("textures", [])
        require(isinstance(local, list), "Expected a local texture array")
        for node in desc.get("nodes", {}).values():
            if node["op"] == "image":
                i = node["inputs"]["texture"]
                require(type(i) is int and 0 <= i < len(local), "Missing local graph texture")
                node["inputs"]["texture"] += len(textures)
        textures.extend(local)
    values = desc.setdefault("inputs", {})
    for name, spec in PBR_FIELDS.items():
        # Authored overrides can replace a constant. Leave individual graph
        # connections intact. World axes in the JSON already use Mote Y up.
        if name in values and (isinstance(values[name], dict) or not options.is_property_set(name)):
            continue
        if not options.is_property_set(name):
            continue
        value = getattr(options, name)
        if spec["type"] == "vector3":
            value = [value[0], value[2], -value[1]]
        elif spec["type"] == "color3":
            value = list(value)
        if name in values or value != spec.get("default"):
            values[name] = value
    return desc


def refresh_material(options, context):
    options.id_data.update_tag()


class MoteSurface(bpy.types.PropertyGroup):
    enabled: bpy.props.BoolProperty(name="Use OpenPBR", update=refresh_material, description="Override the Blender surface for Mote")
    graph: bpy.props.PointerProperty(type=bpy.types.Text, name="Material JSON", update=refresh_material,
        description="Optional Mote OpenPBR graph. Connected inputs take precedence")


class MOTE_PT_surface(bpy.types.Panel):
    bl_label = "Mote OpenPBR"
    bl_space_type = 'PROPERTIES'
    bl_region_type = 'WINDOW'
    bl_context = "material"

    @classmethod
    def poll(cls, context):
        return context.engine == 'MOTE' and context.material is not None

    def draw(self, context):
        settings = context.material.mote_openpbr
        self.layout.prop(settings, "enabled")
        if not settings.enabled:
            return
        self.layout.prop(settings, "graph")
        linked, inputs = set(), {}
        if settings.graph:
            try:
                inputs = json.loads(settings.graph.as_string()).get("inputs", {})
                linked = {key for key, value in inputs.items() if isinstance(value, dict)}
            except (AttributeError, TypeError, KeyError, ValueError):
                self.layout.label(text="Check material JSON", icon='ERROR')
        last = None
        for name, spec in sorted(PBR_FIELDS.items(), key=lambda item: item[1]["socket"]):
            section = name.split("_")[0]
            if section != last:
                box = self.layout.box()
                box.label(text="Thin Film" if section == "thin" else section.title())
                last = section
            if name in linked:
                box.label(text=name.replace("_", " ").title(), icon='LINKED')
            elif settings.graph and name in inputs and not settings.is_property_set(name):
                box.label(text=f"{name} = {inputs[name]}")
                box.prop(settings, name, text="Override")
            else:
                box.prop(settings, name)
                if spec["type"] == "vector3" and not settings.is_property_set(name):
                    box.label(text="Using mesh frame")


VISIBILITY_FIELDS = {}


class MoteVisibility(bpy.types.PropertyGroup):
    __annotations__ = {}


class MOTE_PT_visibility(bpy.types.Panel):
    bl_label = "Mote Ray Visibility"
    bl_space_type = 'PROPERTIES'
    bl_region_type = 'WINDOW'
    bl_context = "object"

    @classmethod
    def poll(cls, context):
        return context.engine == 'MOTE' and context.object is not None and context.object.type in {'MESH','POINTCLOUD','CURVES'}

    def draw(self, context):
        for name in VISIBILITY_FIELDS:
            self.layout.prop(context.object.mote_visibility,name)


def register_visibility(schema):
    instance=schema["snapshot"]["properties"]["instances"]["items"]
    VISIBILITY_FIELDS.update(instance["properties"]["visibility"]["properties"])
    for name,spec in VISIBILITY_FIELDS.items():
        MoteVisibility.__annotations__[name]=bpy.props.BoolProperty(
            name=name.title(),default=spec["default"],description=spec["description"],update=refresh_material)
    bpy.utils.register_class(MoteVisibility)
    bpy.types.Object.mote_visibility=bpy.props.PointerProperty(type=MoteVisibility)
    bpy.utils.register_class(MOTE_PT_visibility)


REFINEMENT_FIELDS = {}
ADAPTIVE_FIELDS = {"min_levels","target_edge_pixels","target_displacement_error"}


class MoteRefinement(bpy.types.PropertyGroup):
    __annotations__ = {}


class MOTE_PT_refinement(bpy.types.Panel):
    bl_label = "Mote Subdivision and Displacement"
    bl_space_type = 'PROPERTIES'
    bl_region_type = 'WINDOW'
    bl_context = "data"

    @classmethod
    def poll(cls, context):
        return context.engine == 'MOTE' and context.mesh is not None

    def draw(self, context):
        settings = context.mesh.mote_refinement
        for name in REFINEMENT_FIELDS:
            row = self.layout.row()
            if name == "boundary":
                row.enabled = settings.scheme == "loop" and settings.levels > 0
            if name in ADAPTIVE_FIELDS:
                row.enabled = settings.strategy == "adaptive"
            row.prop(settings, name)


def register_refinement(schema):
    mesh = schema["snapshot"]["properties"]["meshes"]["items"]
    REFINEMENT_FIELDS.update(mesh["properties"]["refinement"]["properties"])
    for name, spec in REFINEMENT_FIELDS.items():
        args = dict(name=name.replace("_", " ").title(), description=spec["description"],
                    default=spec["default"], update=refresh_material)
        if "enum" in spec:
            prop = bpy.props.EnumProperty(items=[(s,s.title(),"") for s in spec["enum"]], **args)
        else:
            factory = bpy.props.IntProperty if spec["type"] == "integer" else bpy.props.FloatProperty
            prop = factory(min=spec["minimum"], max=spec["maximum"], **args)
        MoteRefinement.__annotations__[name] = prop
    bpy.utils.register_class(MoteRefinement)
    bpy.types.Mesh.mote_refinement = bpy.props.PointerProperty(type=MoteRefinement)
    bpy.utils.register_class(MOTE_PT_refinement)


def register_surface():
    schema = json.loads(subprocess.check_output([CLI, "schema"], timeout=10))
    register_refinement(schema)
    register_visibility(schema)
    PBR_FIELDS.update(schema.get("openpbr", {}).get("sockets", {}))
    if not PBR_FIELDS:
        return
    for name, spec in PBR_FIELDS.items():
        args = dict(name=name.replace("_", " ").title(), description=spec["description"], update=refresh_material)
        kind = spec["type"]
        if kind == "vector3":
            prop = bpy.props.FloatVectorProperty(subtype="DIRECTION", size=3,
                default=(0,0,1) if "normal" in name else (1,0,0), **args)
        elif kind == "color3":
            prop = bpy.props.FloatVectorProperty(subtype="COLOR", size=3, min=0, max=1,
                                                  default=spec["default"], **args)
        elif kind == "boolean":
            prop = bpy.props.BoolProperty(default=spec["default"], **args)
        else:
            prop = bpy.props.FloatProperty(default=spec["default"], min=spec["minimum"],
                                            max=spec["maximum"], precision=4, **args)
        MoteSurface.__annotations__[name] = prop
    bpy.utils.register_class(MoteSurface)
    bpy.types.Material.mote_openpbr = bpy.props.PointerProperty(type=MoteSurface)
    bpy.utils.register_class(MOTE_PT_surface)


class MOTE_PT_sampling(bpy.types.Panel):
    bl_label = "Mote Metal"
    bl_space_type = 'PROPERTIES'
    bl_region_type = 'WINDOW'
    bl_context = "render"

    @classmethod
    def poll(cls, context):
        return context.engine == 'MOTE'

    def draw(self, context):
        for name in ("mote_samples", "mote_preview_samples", "mote_seed"):
            self.layout.prop(context.scene, name)
        self.layout.prop(context.scene, "mote_noise_permille")
        if context.scene.mote_noise_permille:
            self.layout.prop(context.scene, "mote_min_spp")
            self.layout.prop(context.scene, "mote_pilot_spp")
        self.layout.prop(context.scene, "mote_geometry_passes")
        self.layout.prop(context.scene, "mote_sampling_passes")
        self.layout.label(text="Area, sun, point and World lighting")


def refresh_passes(scene, context):
    for layer in scene.view_layers:
        layer.update_render_passes()


def animation_output(scene):
    """Describe Blender's output settings without disclosing a destination to an agent."""
    rd = scene.render
    image = rd.image_settings
    start, end, step = scene.frame_start, scene.frame_end, scene.frame_step
    frames = range(start, end+1, step)
    owner = image if image.color_management == 'OVERRIDE' else scene
    plan = dict(frame=scene.frame_current, subframe=scene.frame_subframe,
                start=start, end=end, step=step, count=len(frames), last=frames[-1] if frames else None,
                fps=rd.fps, fps_base=rd.fps_base, width=rd.resolution_x*rd.resolution_percentage//100,
                height=rd.resolution_y*rd.resolution_percentage//100, percentage=rd.resolution_percentage,
                save_output=rd.save_output, file_extension=rd.use_file_extension, format=image.file_format,
                media=image.media_type, color_management=image.color_management)
    if image.has_linear_colorspace:
        plan["color_space"] = (image.linear_colorspace_settings.name if owner == image
                               else "Scene Linear")
    else:
        plan.update(view=owner.view_settings.view_transform, exposure=owner.view_settings.exposure)
    if rd.is_movie_format:
        plan.update(container=rd.ffmpeg.format, codec=rd.ffmpeg.codec)
    else:
        plan.update(depth=image.color_depth, overwrite=rd.use_overwrite, placeholder=rd.use_placeholder)
    return plan


def draw_animation(panel, context):
    if context.engine != 'MOTE':
        return
    scene = context.scene
    rd = scene.render
    plan = animation_output(scene)
    box = panel.layout.box()
    col = box.column(align=True)
    count = plan["count"]
    fps = rd.fps / rd.fps_base
    col.label(text=f"{count:,} frame{'s' if count != 1 else ''}   ·   {fps:.6g} fps", icon='TIME')
    kind = plan.get("codec", plan["format"])
    col.label(text=f"{plan['width']} × {plan['height']}   ·   {kind}", icon='IMAGE_DATA')
    if not plan["save_output"]:
        col.label(text="Output disabled in Blender", icon='INFO')
    elif count:
        # Blender resolves relative paths, extension switches and movie ranges.
        first = Path(rd.frame_path(frame=plan["start"]))
        col.label(text=first.name, icon='FILE_MOVIE' if rd.is_movie_format else 'FILE_IMAGE')
        if not rd.is_movie_format and count > 1:
            col.label(text=Path(rd.frame_path(frame=plan["last"])).name, icon='FORWARD')
        if not rd.is_movie_format and not rd.use_overwrite:
            col.label(text="Skip existing files", icon='INFO')
    warning = frame_problem(rd)
    if warning:
        col.label(text=warning, icon='ERROR')
    row = box.row()
    row.enabled = not warning and count > 0 and rd.save_output
    row.operator("render.render", text="Render Animation", icon='RENDER_ANIMATION').animation = True


# Only add Mote to the relevant built-in panels. Preserve compatibility
# entries from other engines and undo our own additions on unregister.
_OUTPUT_PANELS = {
    "format", "frame_range", "time_stretching", "output", "output_color_management",
    "output_pixel_density", "encoding", "encoding_video", "encoding_audio",
    "post_processing", "stamp", "stamp_note", "stamp_burn", "color_management",
    "color_management_advanced", "color_management_curves", "color_management_white_balance",
}
_enabled_panels = []
_callbacks = ((bpy.app.handlers.render_init, begin_render),
              (bpy.app.handlers.render_complete, end_render),
              (bpy.app.handlers.render_cancel, end_render),
              (bpy.app.handlers.load_pre, clear_renders))


def register():
    bpy.types.Scene.mote_geometry_passes = bpy.props.BoolProperty(
        name="Geometry Passes", description="Depth, world normals and IDs for multilayer EXR",
        default=False, update=refresh_passes)
    bpy.types.Scene.mote_sampling_passes = bpy.props.BoolProperty(
        name="Sampling Passes", description="Samples, luminance, variance and estimated standard error",
        default=False, update=refresh_passes)
    bpy.types.Scene.mote_noise_permille = bpy.props.IntProperty(
        name="Final Noise Target (‰)", description="Zero for fixed samples. Estimate from a separate pilot",
        default=0, min=0, max=1000)
    bpy.types.Scene.mote_min_spp = bpy.props.IntProperty(name="Minimum Samples", default=4, min=1, max=65536)
    bpy.types.Scene.mote_pilot_spp = bpy.props.IntProperty(name="Pilot Samples", default=16, min=4, max=256)
    bpy.types.Scene.mote_samples = bpy.props.IntProperty(name="Samples", default=32, min=1, max=65536)
    bpy.types.Scene.mote_preview_samples = bpy.props.IntProperty(name="Viewport Samples", default=4, min=1, max=128)
    bpy.types.Scene.mote_seed = bpy.props.IntProperty(name="Seed", default=42, min=0)
    bpy.utils.register_class(MoteEngine)
    bpy.utils.register_class(MOTE_PT_sampling)
    register_surface()
    for name in sorted(_OUTPUT_PANELS):
        panel = getattr(bpy.types, "RENDER_PT_" + name, None)
        if panel and 'MOTE' not in panel.COMPAT_ENGINES:
            panel.COMPAT_ENGINES.add('MOTE')
            _enabled_panels.append(panel)
    bpy.types.RENDER_PT_frame_range.append(draw_animation)
    for handlers, callback in _callbacks:
        handlers.append(callback)


def unregister():
    for handlers, callback in _callbacks:
        handlers.remove(callback)
    clear_renders()
    bpy.types.RENDER_PT_frame_range.remove(draw_animation)
    for panel in _enabled_panels:
        panel.COMPAT_ENGINES.discard('MOTE')
    _enabled_panels.clear()
    bpy.utils.unregister_class(MOTE_PT_visibility)
    del bpy.types.Object.mote_visibility
    bpy.utils.unregister_class(MoteVisibility)
    VISIBILITY_FIELDS.clear()
    bpy.utils.unregister_class(MOTE_PT_refinement)
    del bpy.types.Mesh.mote_refinement
    bpy.utils.unregister_class(MoteRefinement)
    REFINEMENT_FIELDS.clear()
    if PBR_FIELDS:
        bpy.utils.unregister_class(MOTE_PT_surface)
        del bpy.types.Material.mote_openpbr
        bpy.utils.unregister_class(MoteSurface)
        PBR_FIELDS.clear()
    bpy.utils.unregister_class(MOTE_PT_sampling)
    bpy.utils.unregister_class(MoteEngine)
    del bpy.types.Scene.mote_noise_permille, bpy.types.Scene.mote_min_spp, bpy.types.Scene.mote_pilot_spp
    del bpy.types.Scene.mote_geometry_passes, bpy.types.Scene.mote_sampling_passes
    del bpy.types.Scene.mote_seed, bpy.types.Scene.mote_preview_samples, bpy.types.Scene.mote_samples


# Standalone import is intentionally separate from RenderEngine.snapshot.
# This process reads a trusted file at startup, then exits after one export.
def read_exchange(source):
    ext = source.suffix.lower()
    if ext == ".blend":
        return bpy.ops.wm.open_mainfile(filepath=str(source), load_ui=False, use_scripts=False)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    wm = bpy.ops.wm
    if ext in {".usd", ".usda", ".usdc", ".usdz"}:
        return wm.usd_import(filepath=str(source), import_textures_mode='IMPORT_NONE')
    if ext == ".obj":
        # Downloads sometimes add a numeric suffix to both files but leave
        # the original basename in mtllib. Stage only an exact sibling pair.
        import re
        base = re.sub(r"\s*\([0-9]+\)$", "", source.stem)
        sibling = source.with_suffix(".mtl")
        expected = source.with_name(base+".mtl") if base else None
        if expected and base != source.stem and sibling.is_file() and not expected.exists():
            with source.open("rb") as stream:
                header = stream.read(65536).splitlines()
            if any(line.split(maxsplit=1) == [b"mtllib", expected.name.encode()] for line in header):
                with tempfile.TemporaryDirectory() as folder:
                    alias = Path(folder)/source.name
                    alias.symlink_to(source)
                    (alias.parent/expected.name).symlink_to(sibling)
                    return wm.obj_import(filepath=str(alias))
    readers = {".obj":wm.obj_import, ".fbx":wm.fbx_import, ".ply":wm.ply_import,
               ".stl":wm.stl_import, ".abc":wm.alembic_import}
    require(ext in readers, "Unsupported scene format")
    return readers[ext](filepath=str(source))


def packed_mesh_array(values, dtype):
    import base64
    import zlib
    data = np.ascontiguousarray(values, dtype=dtype)
    # Transforms and camera records remain editable JSON. Only dense arrays
    # are packed, without reducing precision or quantizing positions.
    info = dict(count=len(data))
    if dtype=="<u4":
        # UV corner indices often advance by one for whole surfaces.
        # Unsigned differences preserve every bit across backward jumps.
        data = np.diff(data.reshape(-1),prepend=np.uint32(0))
        info["delta"] = True
    info["zlib"] = base64.b64encode(zlib.compress(data,1)).decode("ascii")
    return info


def packed_corners(values, indices):
    # Keep splits and UV seams. Only bit-identical vectors can share an
    # index. First-use numbering also keeps forward differences compact.
    values = np.ascontiguousarray(values,dtype="<f4")
    rows = values.view(np.dtype((np.void,values.strides[0]))).reshape(-1)
    _,first,remap = np.unique(rows,return_index=True,return_inverse=True)
    order = np.argsort(first)
    reverse = np.empty(len(order),dtype=np.uint32)
    reverse[order] = np.arange(len(order),dtype=np.uint32)
    return dict(values=packed_mesh_array(values[first[order]],"<f4"),
                indices=packed_mesh_array(reverse[remap[indices]],"<u4"))


def exchange_glass(mat):
    """Translate only an active, fully transmitting constant dielectric.

    A common shadow override mixes that shader with a white Transparent
    shader using Is Shadow Ray. Keep the override on this material slot.
    """
    tree = mat.node_tree if mat else None
    if not tree:
        return None,False
    def source(socket):
        return socket.links[0].from_node if socket.is_linked else None
    output = next((n for n in tree.nodes if n.type=="OUTPUT_MATERIAL" and n.is_active_output),None)
    if not output or output.inputs["Volume"].is_linked:
        return None,False
    node = source(output.inputs["Surface"])
    bypass = False
    if node and node.type=="MIX_SHADER" and not node.mute:
        selector,main,shadow = node.inputs[:3]
        path,clear = source(selector),source(shadow)
        if (path and path.type=="LIGHT_PATH" and selector.links[0].from_socket.name=="Is Shadow Ray"
                and clear and clear.type=="BSDF_TRANSPARENT" and not clear.mute
                and not clear.inputs["Color"].is_linked
                and all(c==1 for c in clear.inputs["Color"].default_value[:3])):
            node,bypass = source(main),True
    if not node or node.mute or node.type not in {"BSDF_PRINCIPLED","BSDF_GLASS"}:
        return None,False
    inputs = node.inputs
    if node.type=="BSDF_PRINCIPLED":
        for name,wanted in (("Transmission Weight",1),("Metallic",0),("Alpha",1)):
            if inputs[name].is_linked or inputs[name].default_value!=wanted:
                return None,False
    if inputs["IOR"].is_linked or inputs["Roughness"].is_linked:
        return None,False
    eta = inputs["IOR"].default_value
    if not 1.01<=eta<=3:
        return None,False
    roughness = inputs["Roughness"].default_value
    return dict(kind="dielectric",color=[1,1,1],ior=eta,
                alpha=max(.02,roughness**2) if roughness else 0),bypass


def active_principled(mat):
    tree = mat.node_tree if mat else None
    output = next((n for n in tree.nodes if n.type=='OUTPUT_MATERIAL' and n.is_active_output),None) if tree else None
    if not output or not output.inputs["Surface"].is_linked:
        return None
    node = output.inputs["Surface"].links[0].from_node
    return node if node.type=='BSDF_PRINCIPLED' and not node.mute else None


def direct_image(shader):
    # An untransformed active UV is the only safe substitution for the
    # image node. Other coordinates need evaluation or explicit translation.
    links = shader.inputs["Base Color"].links
    if not links or links[0].from_socket.name!="Color":
        return None
    tex = links[0].from_node
    if tex.type!='TEX_IMAGE' or not tex.image or tex.mute or tex.projection!='FLAT':
        return None
    if tex.extension not in ('REPEAT','EXTEND') or tex.interpolation not in ('Closest','Linear'):
        return None
    coords = tex.inputs["Vector"].links
    # Node wranglers frequently insert a pass-through reroute and an
    # identity Point mapping. Follow only the exact UV identity chain.
    visited = set()
    while coords:
        node = coords[0].from_node
        if node in visited or node.mute:
            return None
        visited.add(node)
        if node.type == "REROUTE":
            coords = node.inputs[0].links
        elif node.type == "MAPPING" and node.vector_type == "POINT":
            for key,value in (("Location",0),("Rotation",0),("Scale",1)):
                pin = node.inputs[key]
                if pin.is_linked or tuple(pin.default_value) != (value,)*3:
                    return None
            coords = node.inputs["Vector"].links
        else:
            break
        if not coords:
            return None
    if coords:
        if not ((node.type=="TEX_COORD" and coords[0].from_socket.name=="UV" and not node.from_instancer) or
                            (node.type=="UVMAP" and not node.uv_map and not node.from_instancer)):
            return None
    return tex


def source_image(tex, available):
    image = tex.image
    w,h = image.size
    if (image.source!="FILE" or min(w,h)<1 or max(w,h)>16384 or w*h>available or
            image.channels!=4 or image.colorspace_settings.name not in {"sRGB","Linear Rec.709","Non-Color"}):
        return None
    data = np.empty(w*h*4,np.float32)
    image.pixels.foreach_get(data)
    rgba = data.reshape(-1,4)
    if not np.all(rgba[:,3]==1) or not np.isfinite(rgba).all():
        return None
    rgb = np.clip(rgba[:,:3],0,1)
    if image.is_float:
        pixels = packed_mesh_array(rgb,"<f4")
        space = "linear"
    else:
        pixels = packed_mesh_array(np.rint(rgb*255),"u1")
        pixels["encoding"] = "rgb8"
        space = "srgb" if image.colorspace_settings.name=="sRGB" else "linear"
    return dict(width=w,height=h,space=space,wrap="repeat" if tex.extension=="REPEAT" else "clamp",
                filter="nearest" if tex.interpolation=="Closest" else "trilinear",
                tiles=[dict(number=1001,pixels=pixels)])


def image_branch(socket):
    # Consider image inputs from trusted scenes. Never inspect group
    # implementations. Blender evaluates the artist's linked sockets.
    pending = list(socket.links)
    visited = set()
    found = False
    while pending:
        link = pending.pop()
        node = link.from_node
        if node.type=="TEX_COORD" and link.from_socket.name=="UV" and not node.from_instancer:
            continue
        if node in visited:
            continue
        visited.add(node)
        if node.type=='TEX_IMAGE':
            image = node.image
            if not image or image.source!="FILE" or node.projection!="FLAT":
                return False
            w,h = image.size
            if min(w,h)<=0 or w*h>32*1024*1024:
                return False
            found = True
        elif node.type in {'TEX_COORD','NEW_GEOMETRY','OBJECT_INFO','CAMERA','LIGHT_PATH','SCRIPT'}:
            return False
        pending.extend(link for pin in node.inputs for link in pin.links)
    return found


def uv_tiles(jobs, size):
    # Render a temporary orthographic UV chart. This approximates one tile
    # of colour, not a BSDF or a lighting bake. The source is never saved.
    if not jobs:
        return {}
    scene = bpy.data.scenes.new("Mote UV chart")
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 1
    scene.cycles.use_denoising = False
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.filter_width = .01
    scene.cycles.device = 'CPU'
    scene.render.use_compositing = False
    scene.render.use_sequencer = False
    scene.render.resolution_percentage = 100
    side = math.ceil(math.sqrt(len(jobs)))
    n = side*size
    scene.render.resolution_x = scene.render.resolution_y = n
    cam = bpy.data.cameras.new("UV")
    cam.type, cam.ortho_scale = 'ORTHO', side
    obj = bpy.data.objects.new("UV camera",cam)
    scene.collection.objects.link(obj)
    obj.location = (side*.5,side*.5,2)
    scene.camera = obj
    for i,(mat,key) in enumerate(jobs):
        duplicate = mat.copy()
        tree = duplicate.node_tree
        pin = active_principled(duplicate).inputs[key]
        socket = pin.links[0].from_socket
        emit = tree.nodes.new("ShaderNodeEmission")
        tree.links.new(socket,emit.inputs["Color"])
        output = next(t for t in tree.nodes if t.type=='OUTPUT_MATERIAL' and t.is_active_output)
        tree.links.new(emit.outputs[0],output.inputs["Surface"])
        for k in ("Volume","Displacement"):
            for link in list(output.inputs[k].links):
                tree.links.remove(link)
        mesh = bpy.data.meshes.new("Unit tile")
        corners = [(0,0),(1,0),(1,1),(0,1)]
        mesh.from_pydata([(x,y,0) for x,y in corners],[],[(0,1,2,3)])
        uv = mesh.uv_layers.new(name="st")
        for loop in mesh.loops:
            uv.uv[loop.index].vector = corners[loop.vertex_index]
        mesh.materials.append(duplicate)
        tile = bpy.data.objects.new("UV tile",mesh)
        scene.collection.objects.link(tile)
        tile.location = (i%side,i//side,0)
    scene.render.image_settings.file_format = "OPEN_EXR"
    scene.render.image_settings.color_depth = "32"
    with tempfile.TemporaryDirectory() as folder:
        scene.render.filepath = str(Path(folder)/"tiles.exr")
        require('FINISHED' in bpy.ops.render.render(scene=scene.name,write_still=True),"UV preview failed")
        image = bpy.data.images.load(scene.render.filepath,check_existing=False)
        data = np.empty(n*n*4,dtype=np.float32)
        image.pixels.foreach_get(data)
        chart = data.reshape(n,n,4)
    result = {}
    for i,job in enumerate(jobs):
        x,y = (i%side)*size,(i//side)*size
        pixels = chart[y:y+size,x:x+size,:3].reshape(-1,3)
        if np.isfinite(pixels).all():
            result[job] = np.clip(pixels,0,65504 if job[1]=="Emission Color" else 1)
    return result


def exchange_tiles():
    base,glow,finish,full = [],[],[],{}
    remaining = 16*1024*1024
    for mat in sorted(bpy.data.materials,key=lambda item:item.name):
        shader = active_principled(mat)
        if not shader:
            continue
        vals = shader.inputs
        if not vals["Emission Strength"].is_linked and vals["Emission Strength"].default_value>0 and image_branch(vals["Emission Color"]):
            glow.append((mat,"Emission Color"))
        if image_branch(vals["Roughness"]):
            finish.append((mat,"Roughness"))
        tex = direct_image(shader)
        raw = source_image(tex,remaining) if tex else None
        if raw:
            full[mat] = raw
            remaining -= raw["width"]*raw["height"]
        elif image_branch(vals["Base Color"]):
            base.append((mat,"Base Color"))
    charts = {}
    for jobs,size in ((glow[:4],1024),(base[:60],256),(finish[:32],256)):
        try:
            charts.update(uv_tiles(jobs,size))
        except (OSError,RuntimeError,ValueError):
            # A missing Cycles engine or failed chart leaves geometry usable.
            continue
    return charts,full,len(glow)+len(base)+len(finish)-len(charts)


def surface_parameters(mat, surface, uv, tiles, textures, warnings):
    if not mat or surface["kind"]=="dielectric" or "emission" in surface:
        return None
    node = active_principled(mat)
    if not node:
        warnings.add(f"{mat.name}: unsupported surface graph, using viewport colour.")
        return None
    params = node.inputs
    supported = {"Base Color","Roughness"}
    lost = [f"{p.name} ({p.links[0].from_node.type})" for p in params if p.is_linked and p.name not in supported]
    if params["Base Color"].is_linked and "color" not in surface.get("maps",{}):
        if params["Base Color"].links[0].from_node.type!="RGB":
            lost.append("Base Color")
    result = dict(inputs={})
    fields = (("Metallic","base_metalness",0,1),("Roughness","specular_roughness",0,1),
              ("IOR","specular_ior",1,4),("Coat Weight","coat_weight",0,1),
              ("Coat Roughness","coat_roughness",0,1),("Sheen Weight","fuzz_weight",0,1),
              ("Sheen Roughness","fuzz_roughness",0,1))
    for key,out,low,high in fields:
        if not params[key].is_linked:
            result["inputs"][out] = min(high,max(low,params[key].default_value))
    if params["Roughness"].is_linked:
        pixels = tiles.get((mat.original,"Roughness")) if uv else None
        if pixels is not None:
            size = math.isqrt(len(pixels))
            payload = packed_mesh_array(pixels,"<f2")
            payload["encoding"] = "rgb16f"
            result["roughness_texture"] = len(textures)
            textures.append(dict(width=size,height=size,space="raw",wrap="repeat",filter="trilinear",
                                 tiles=[dict(number=1001,pixels=payload)]))
        else:
            lost.append("Roughness")
    if lost:
        warnings.add(f"{mat.name}: omitted inputs " + ", ".join(lost) + ".")
    return result


def preview_material(mat, uv, textures, tiles, full):
    shader = active_principled(mat)
    if not shader:
        return dict(kind="diffuse",color=np.clip(mat.diffuse_color[:3],0,1).tolist() if mat else [.55]*3)
    socket = shader.inputs["Base Color"]
    tint = list(socket.default_value[:3])
    texture = socket.links[0].from_node if socket.is_linked else None
    if texture and texture.type=='RGB':
        tint = list(texture.outputs[0].default_value[:3])
    desc = dict(kind="diffuse",color=np.clip(tint,0,1).tolist())
    if shader.inputs["Metallic"].default_value>=.5:
        desc.update(kind="conductor",alpha=max(.02,shader.inputs["Roughness"].default_value**2))
    def attach(key,socket,scale):
        pixels = tiles.get((mat.original,socket))
        if not uv or pixels is None:
            return False
        size = math.isqrt(len(pixels))
        maps = desc.setdefault("maps",dict(uv_set="st"))
        maps[key] = len(textures)
        desc[key] = [scale]*3
        payload = packed_mesh_array(pixels,"<f2")
        payload["encoding"] = "rgb16f"
        textures.append(dict(width=size,height=size,space="hdr" if key=="emission" else "linear",
                             wrap="repeat",filter="trilinear",
                             tiles=[dict(number=1001,pixels=payload)]))
        return True
    if uv and mat.original in full:
        desc.update(color=[1,1,1],maps=dict(uv_set="st",color=len(textures)))
        textures.append(full[mat.original])
    else:
        attach("color","Base Color",1)
    strength = shader.inputs["Emission Strength"]
    emission = shader.inputs["Emission Color"]
    if desc["kind"]=="diffuse" and not strength.is_linked and strength.default_value>0:
        value = strength.default_value
        if not emission.is_linked:
            desc["emission"] = [c*value for c in emission.default_value[:3]]
        else:
            attach("emission","Emission Color",value)
    return desc


def scene_views(graph, lo, hi):
    from mathutils import Vector
    s = graph.scene_eval
    scale = s.unit_settings.scale_length
    aspect = s.render.resolution_x*s.render.pixel_aspect_x/(s.render.resolution_y*s.render.pixel_aspect_y)
    width = max(1,round(960*min(aspect,1)))
    height = max(1,round(960*min(1/aspect,1)))
    views = []
    active = 0
    radius = max(float(np.linalg.norm(hi-lo)/2),.001)
    def view(name, camera, w, h, size):
        f,x,y = (Vector(camera[k]).normalized() for k in ("forward","right","up"))
        # Soft fill behind the lens. This is an explicit inspection rig.
        clip = camera.get("near_clip",0)
        center = Vector(camera["eye"])+(clip-.05*size)*f
        light = dict(center=list(center), u=list(x*size*.7),
                     v=list(y*(-size*.5)), emission=[3.5]*3)
        views.append(dict(name=name,camera=camera,width=w,height=h,light=light))
    f = Vector((-.52,-.35,-1)).normalized()
    x = f.cross(Vector((0,1,0))).normalized()
    distance = radius*3.3
    frame = dict(eye=list(Vector((lo+hi)/2)-f*distance),forward=list(f),
                 right=list(x*.60),up=list(x.cross(f)*.375),focus=distance)
    view("Frame scene",frame,960,600,distance*.8)
    for ob in sorted(s.objects,key=lambda item:item.name):
        if ob.type != 'CAMERA' or ob.data.type != 'PERSP' or ob.hide_render:
            continue
        projection = ob.calc_matrix_camera(graph, x=width, y=height)
        matrix = ob.matrix_world.to_quaternion().to_matrix().to_4x4()
        matrix.translation = ob.matrix_world.translation
        camera = camera_frame(matrix,projection,scale)
        camera["near_clip"] = ob.data.clip_start*scale
        camera["far_clip"] = ob.data.clip_end*scale
        if s.camera and ob.name == s.camera.name:
            active = len(views)
        view(ob.name,camera,width,height,min(radius,2))
    return views, active or int(len(views)>1)


def exchange_file(source, destination):
    require(bpy.app.background and bpy.app.online_access is False, "Start a private offline background process")
    require('FINISHED' in read_exchange(source), "Blender could not open the scene")
    tiles,full,missed = exchange_tiles()
    approximations = set()
    parameters = []
    for image in bpy.data.images:
        if image.source=="FILE" and not image.packed_file and not all(image.size):
            approximations.add(f"{image.name}: image unavailable.")
    graph = bpy.context.evaluated_depsgraph_get()
    scale = graph.scene_eval.unit_settings.scale_length
    meshes, materials, instances, textures = [], [], [], []
    objects, names, lights = [], [], []
    slots, skipped = {}, {}
    shadow_bypass = set()
    lo,hi = np.full(3,np.inf),np.full(3,-np.inf)
    faces = dropped = strand_count = segments = 0

    def read(collection, key, width, kind):
        data = np.empty(len(collection)*width,dtype=kind)
        collection.foreach_get(key,data)
        return data.reshape(-1,width) if width > 1 else data

    def material_index(mat, uv):
        binding = (mat,uv)
        if binding not in slots:
            slots[binding] = len(materials)
            names.append(mat.name if mat else "Default")
            glass,bypass = exchange_glass(mat)
            if bypass:
                shadow_bypass.add(slots[binding])
            materials.append(glass or preview_material(mat,uv,textures,tiles,full))
            parameters.append(surface_parameters(mat,materials[-1],uv,tiles,textures,approximations))
        return slots[binding]

    for entry in graph.object_instances:
        ob = entry.object
        if not entry.show_self or ob.hide_render or ob.type in {'EMPTY','CAMERA','ARMATURE','LATTICE'}:
            continue
        matrix = entry.matrix_world
        if ob.type == 'LIGHT' and len(lights)<64:
            try:
                lights.append(emitter(ob.data,matrix,scale))
                continue
            except ValueError:
                pass
        if ob.type == 'CURVES':
            columns = [world(v*scale) for v in matrix.to_3x3().col]
            position = world(matrix.translation*scale)
            basis = np.array(columns,dtype=np.float64)
            # Axis extents of each affine ball are the lengths of its basis rows.
            extent = np.linalg.norm(basis,axis=0)
            for key,node in strand_groups(ob.data,len(ob.material_slots)).items():
                group = node["strands"]
                strand_count += len(group["counts"])
                segments += len(group["points"])-len(group["counts"])
                require(faces+segments<=16000000, "Over 16 million triangles and strand segments")
                centres = np.asarray(group["points"]) @ basis + position
                span = .5*np.asarray(group["widths"])[:,None]*extent
                lo = np.minimum(lo,(centres-span).min(axis=0))
                hi = np.maximum(hi,(centres+span).max(axis=0))
                mat = ob.material_slots[key].material if ob.material_slots else None
                material = material_index(mat,"root_uvs" in group)
                objects.append(ob.name)
                instances.append(dict(mesh=len(meshes),material=material,transform=columns+[position]))
                meshes.append(node)
            continue
        if ob.type != 'MESH':
            skipped[ob.type] = skipped.get(ob.type,0)+1
            continue
        mesh = ob.data
        mesh.calc_loop_triangles()
        tris = mesh.loop_triangles
        if not len(tris):
            continue
        require(faces+segments+len(tris)<=16000000, "Over 16 million triangles and strand segments")
        p = read(mesh.vertices,"co",3,np.float32)
        idx = read(tris,"vertices",3,np.int32)
        slot = read(tris,"material_index",1,np.int32)
        # Bake world positions once, retaining indexed vertices, including
        # non-uniform transforms. Reject collapsed faces after float rounding.
        transform = np.array([world(col*scale) for col in matrix.to_3x3().col],dtype=np.float64)
        points = (p @ transform + world(matrix.translation*scale)).astype(np.float32)
        require(np.isfinite(points).all(), "Invalid vertex position")
        valid = np.empty(len(idx),dtype=bool)
        for start in range(0,len(idx),131072):
            block = idx[start:start+131072]
            a,b,c = (points[v] for v in block.T)
            cross = np.cross(b-a,c-a)
            valid[start:start+len(block)] = np.einsum("ij,ij->i",cross,cross)>1e-24
        dropped += int((~valid).sum())
        uv = next((layer for layer in mesh.uv_layers if layer.active_render),mesh.uv_layers.active)
        corners = coords = shading = None
        mirrored = np.linalg.det(transform)<0
        if mirrored:
            idx = idx[:,::-1]
        if mesh.has_custom_normals or mesh.normals_domain!="FACE":
            try:
                inverse = np.linalg.inv(transform.T)
                raw = read(mesh.corner_normals,"vector",3,np.float32)
                shading = raw @ inverse
                lengths = np.linalg.norm(shading,axis=1)
                require(len(raw)==len(mesh.loops) and np.isfinite(lengths).all(),"Invalid corner normals")
                shading = (shading/np.maximum(lengths[:,None],1e-30)).astype(np.float32)
            except np.linalg.LinAlgError:
                skipped["SINGULAR NORMAL TRANSFORM"] = skipped.get("SINGULAR NORMAL TRANSFORM",0)+1
        for key in np.unique(slot[valid]):
            use = valid & (slot == key)
            mat = ob.material_slots[key].material if key < len(ob.material_slots) else None
            material = material_index(mat,uv is not None)
            unique,refs = np.unique(idx[use].reshape(-1),return_inverse=True)
            positions = points[unique]
            lo = np.minimum(lo,positions.min(axis=0))
            hi = np.maximum(hi,positions.max(axis=0))
            faces += len(refs)//3
            node = dict(vertices=packed_mesh_array(positions,"<f4"),indices=packed_mesh_array(refs,"<u4"))
            mapped = "maps" in materials[material] or "roughness_texture" in (parameters[material] or {})
            if mapped or shading is not None:
                if corners is None:
                    corners = read(tris,"loops",3,np.int32)
                    if mirrored:
                        corners = corners[:,::-1]
                values,indices = np.unique(corners[use].reshape(-1),return_inverse=True)
                if shading is not None:
                    if np.all(lengths[values]>1e-20):
                        node["normals"] = packed_corners(shading[values],indices)
                    else:
                        skipped["INVALID NORMAL SET"] = skipped.get("INVALID NORMAL SET",0)+1
                if mapped:
                    if coords is None:
                        coords = read(uv.uv,"vector",2,np.float32)
                    node["uv_sets"] = [dict(name="st",**packed_corners(coords[values],indices))]
            objects.append(ob.name)
            instances.append(dict(mesh=len(meshes),material=material))
            meshes.append(node)
    require(faces+segments>0, "No visible mesh triangles or hair segments")
    # Blender's parallel readers can enumerate identical objects in different
    # orders. Canonicalise before assigning snapshot IDs, including the two
    # levels of indirection via materials and colour maps. Do not retain
    # references to transient depsgraph instances to sort them.
    def part_key(i):
        key = (objects[i],names[instances[i]["material"]])
        if "strands" in meshes[i]:
            return (*key,1,instances[i]["transform"],json.dumps(meshes[i],separators=(",",":")))
        return (*key,0,meshes[i]["vertices"]["zlib"],meshes[i]["indices"]["zlib"])
    order = sorted(range(len(meshes)),key=part_key)
    objects = [objects[i] for i in order]
    meshes = [meshes[i] for i in order]
    bindings = [instances[i]["material"] for i in order]
    material_ids = {m:i for i,m in enumerate(dict.fromkeys(bindings))}
    materials = [materials[m] for m in material_ids]
    parameters = [parameters[m] for m in material_ids]
    names = [names[m] for m in material_ids]
    instances = [dict(instances[order[i]],mesh=i,material=material_ids[m]) for i,m in enumerate(bindings)]
    for item,m in zip(instances,bindings):
        if m in shadow_bypass:
            item["visibility"] = dict(shadow=False)
    image_ids = {}
    for material in materials:
        if "maps" in material:
            maps = material["maps"]
            for field in ("color","emission"):
                if field in maps:
                    maps[field] = image_ids.setdefault(maps[field],len(image_ids))
    for binding in parameters:
        if binding and "roughness_texture" in binding:
            key = binding["roughness_texture"]
            binding["roughness_texture"] = image_ids.setdefault(key,len(image_ids))
    textures = [textures[i] for i in image_ids]
    lights.sort(key=lambda light: json.dumps(light,sort_keys=True))
    try:
        sky = environment(graph.scene_eval.world)
    except ValueError:
        skipped["WORLD"] = 1
        sky = None
    views,active = scene_views(graph,lo,hi)
    doc = dict(version=1,meshes=meshes,materials=materials,instances=instances)
    if textures:
        doc["textures"] = textures
    notes = ["Static evaluated meshes and open Poly hair. Legacy curves, animation and volumes are omitted.",
             "Simplified materials. Clear glass preserves IOR, roughness and supported shadow overrides. No glass tint or nested interiors.",
             "UV charts cover one repeating tile, 256 px for colour and 1024 px for emission. View and object inputs can differ."]
    if "WORLD" in skipped:
        notes.insert(0,"The World shader could not be imported. Try Daylight for an exterior.")
    missing = sum(1 for mesh in bpy.data.meshes if mesh.is_missing)
    if missing:
        notes.insert(0,f"{missing} linked meshes are missing. Restore the source libraries in Blender before importing.")
    if missed:
        notes.append(f"{missed} image inputs exceeded the preview budget or failed chart evaluation.")
    if dropped:
        notes.append(f"Discarded {dropped} collapsed or sub-threshold triangles.")
    if skipped:
        notes.append("Skipped " + ", ".join(f"{n} {kind.lower()}" for kind,n in sorted(skipped.items())) + ".")
    notes.extend(sorted(approximations)[:256])
    if len(approximations)>256:
        notes.append(f"{len(approximations)-256} further material warnings omitted.")
    report = dict(principled=parameters,format=source.suffix[1:].upper(),blender=bpy.app.version_string,objects=objects,materials=names,
                  views=views,active=active,source_lights=lights,bounds=[lo.tolist(),hi.tolist()],meshes=len(meshes),
                  triangles=faces,strands=strand_count,segments=segments,discarded=dropped,packed_maps=len(textures),warnings=notes,
                  normal_parts=sum('normals' in m for m in meshes),
                  full_resolution_maps=sum(t["tiles"][0]["pixels"].get("encoding")!="rgb16f" for t in textures),
                  emission_maps=sum(t["space"]=="hdr" for t in textures),
                  glass_parts=sum(materials[i["material"]]["kind"]=="dielectric" for i in instances),
                  shadow_bypasses=sum("visibility" in i for i in instances))
    if source.suffix.lower() == ".blend":
        report["blender_output"] = animation_output(bpy.context.scene)
    if sky:
        report["source_environment"] = sky
    with destination.open("x") as stream:
        json.dump(dict(snapshot=doc,report=report),stream,allow_nan=False,separators=(",",":"))


def denoise_rgb(data, device):
    """Run OIDN's colour-only HDR filter on a distinct, explicit device."""
    import ctypes as ct
    start = time.perf_counter()
    lib = Path(bpy.app.binary_path).parents[1]/"Resources/lib/libOpenImageDenoise.dylib"
    api = ct.CDLL(str(lib))
    P, I, S, C = ct.c_void_p, ct.c_int, ct.c_size_t, ct.c_char_p

    def function(name, result, *args):
        fn = getattr(api, "oidn"+name)
        fn.argtypes, fn.restype = args, result
        return fn

    error = function("GetDeviceError", I, P, ct.POINTER(C))
    dev = function("NewDevice", P, I)({"cpu":1, "metal":5}[device])
    def check_error():
        msg = C()
        if error(dev,ct.byref(msg)):
            raise RuntimeError(msg.value.decode(errors="replace") if msg.value else "OIDN failed")

    check_error()
    if not dev:
        raise RuntimeError("OIDN device unavailable")
    buffers = []
    filt = None
    try:
        function("CommitDevice",None,P)(dev)
        check_error()
        get = function("GetDeviceInt",I,P,C)
        version = get(dev,b"version")
        if version//10000 != 2:
            raise RuntimeError("Expected OIDN 2")
        filt = function("NewFilter",P,P,C)(dev,b"RT")
        check_error()
        h,w,channels = data.shape
        assert channels==3 and data.dtype==np.float32 and data.flags.c_contiguous
        out = np.empty_like(data)
        for name in (b"color",b"output"):
            buf = function("NewBuffer",P,P,S)(dev,data.nbytes)
            check_error()
            buffers.append(buf)
            function("SetFilterImage",None,P,C,P,I,S,S,S,S,S)(filt,name,buf,3,w,h,0,0,0)
            check_error()
        function("WriteBuffer",None,P,S,S,P)(buffers[0],0,data.nbytes,data.ctypes.data)
        function("SetFilterBool",None,P,C,ct.c_bool)(filt,b"hdr",True)
        function("CommitFilter",None,P)(filt)
        check_error()
        function("ExecuteFilter",None,P)(filt)
        check_error()
        function("ReadBuffer",None,P,S,S,P)(buffers[1],0,out.nbytes,out.ctypes.data)
        check_error()
        return out, dict(oidn=version,filter="RT HDR",device=device,
                         denoise_ms=1000*(time.perf_counter()-start))
    finally:
        if filt:
            function("ReleaseFilter",None,P)(filt)
        for buf in buffers:
            function("ReleaseBuffer",None,P)(buf)
        function("ReleaseDevice",None,P)(dev)


def finish_frame(folder):
    import PyOpenColorIO as ocio
    import struct
    import zlib
    spec = json.loads((folder/"request.json").read_text())
    w,h,settings = spec["width"],spec["height"],spec["settings"]
    raw = np.fromfile(folder/"source.rgba",dtype="<f4").reshape(h,w,4)
    if not np.isfinite(raw).all():
        raise ValueError("Non-finite source")
    report = dict(spec,blender=bpy.app.version_string,ocio=ocio.__version__)
    if settings["denoise"]!="off":
        color = np.ascontiguousarray(raw[:,:,:3])
        result,metrics = denoise_rgb(np.maximum(color,0),settings["denoise"])
        if not np.isfinite(result).all():
            raise ValueError("Non-finite denoised frame")
        mix = settings["mix"]/100
        raw[:,:,:3] = color*(1-mix)+np.maximum(result,0)*mix
        report.update(metrics)
    raw.tofile(folder/"frame.rgba")
    start = time.perf_counter()
    display = "sRGB"
    view = {"agx":"AgX","standard":"Standard","neutral":"Khronos PBR Neutral"}[settings["view"]]
    config = ocio.GetCurrentConfig()
    src = config.getColorSpace("scene_linear").getName()
    if src!="Linear Rec.709":
        raise RuntimeError("Expected Blender linear Rec.709")
    transform = ocio.DisplayViewTransform(src=src,display=display,view=view)
    apply = config.getProcessor(transform).getDefaultCPUProcessor()
    pixels = np.ascontiguousarray(raw[:,:,:3]*np.float32(2**settings["exposure"]))
    apply.applyRGB(pixels)
    if not np.isfinite(pixels).all():
        raise ValueError("Non-finite display transform")
    report.update(source=src,display=display,transform=view,display_ms=1000*(time.perf_counter()-start))

    def chunk(kind,data):
        return struct.pack(">I",len(data))+kind+data+struct.pack(">I",zlib.crc32(kind+data))
    rows = np.zeros((h,1+3*w),np.uint8)
    rows[:,1:] = np.rint(255*np.clip(pixels,0,1)).reshape(h,3*w)
    with (folder/"frame.png").open("xb") as f:
        f.write(b"\x89PNG\r\n\x1a\n")
        f.write(chunk(b"IHDR",struct.pack(">IIBBBBB",w,h,8,2,0,0,0)))
        f.write(chunk(b"sRGB",b"\x00"))
        f.write(chunk(b"IDAT",zlib.compress(rows.tobytes(),3)))
        f.write(chunk(b"IEND",b""))
    (folder/"result.json").write_text(json.dumps(report,allow_nan=False,sort_keys=True))


if __name__ == "__main__":
    import sys
    args = sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else []
    if args == ["--mote-finish"]:
        finish_frame(Path.cwd())
    elif args[:1] == ["--mote-exchange"]:
        src, dst = args[1:]
        exchange_file(Path(src),Path(dst))
    else:
        register()
