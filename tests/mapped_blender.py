"""Original image nodes and an independent Mote description of their result."""
import json


def maps():
    return [
        [[.7,.18,.06],[.04,.43,.7],[.03,.12,.27],[.8,.63,.25]],
        [[.7,.5,.96],[.3,.5,.96],[.5,.3,.96],[.5,.7,.96]],
        [[v]*3 for v in (.38,.51,.25,.39)]]


def reference(studio):
    data = json.loads(studio.read_text())
    data['textures'] = [dict(width=2,height=2,space="linear" if i==0 else "raw",
                             tiles=[dict(number=1001,pixels=grid)]) for i,grid in enumerate(maps())]
    floor = data['meshes'][0]
    floor["uv_sets"] = [dict(name="Fabric", values=[[0,0],[4,0],[4,4],[0,4]],indices=floor["indices"])]
    floor["normals"] = dict(values=[[0,1,0]],indices=[0]*6)
    data['materials'][0] = dict(kind="conductor",alpha=.25,color=[1,1,1],
                                maps=dict(uv_set="Fabric",color=0,normal=1,strength=.65,roughness=2))
    return json.dumps(data)


def setup(bpy):
    floor = bpy.data.objects["Floor"].data
    for face in floor.polygons:
        face.use_smooth = True
    floor.uv_layers.new(name="Unused")
    layer = floor.uv_layers.new(name="Fabric")
    for i,loop in enumerate(floor.loops):
        layer.uv[i].vector = [(0,0),(4,0),(4,4),(0,4)][loop.vertex_index]
    tree = floor.materials[0].node_tree
    node = tree.nodes["Principled BSDF"]
    node.inputs["Metallic"].default_value = 1
    coord = tree.nodes.new("ShaderNodeUVMap")
    coord.uv_map = "Fabric"
    for i,grid in enumerate(maps()):
        image = bpy.data.images.new("Mote-"+str(i),width=2,height=2,float_buffer=True)
        if i:
            image.colorspace_settings.name="Non-Color"
        image.pixels[:] = [component for rgb in grid for component in (*rgb,1)]
        image.update()
        tex = tree.nodes.new("ShaderNodeTexImage")
        tex.image = image
        tree.links.new(coord.outputs["UV"],tex.inputs["Vector"])
        source = tex.outputs["Color"]
        if i==1:
            normal = tree.nodes.new("ShaderNodeNormalMap")
            normal.uv_map = "Fabric"
            normal.inputs["Strength"].default_value = .65
            tree.links.new(source,normal.inputs["Color"])
            source = normal.outputs["Normal"]
        tree.links.new(source,node.inputs[["Base Color","Normal","Roughness"][i]])
    bpy.context.view_layer.update()
