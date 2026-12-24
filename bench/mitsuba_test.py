"""Isolated stock Mitsuba process, no Mote or USD linkage."""
import math
import time
import mitsuba as mi
import drjit as dr
import studio

mi.set_variant('metal_ad_rgb')
print('Mitsuba', mi.__version__, mi.variant(), 'Dr.Jit', dr.__version__)

def shape(name, spec):
    vertices, faces, color = spec
    props = mi.Properties()
    if name == 'key':
        props['emitter'] = mi.load_dict({'type':'area', 'radiance':{'type':'rgb','value':list(color)}})
    else:
        props['bsdf'] = mi.load_dict({'type':'diffuse', 'reflectance':{'type':'rgb','value':list(color)}})
    mesh = mi.Mesh(name, len(vertices), len(faces), props)
    data = mi.traverse(mesh)
    data['vertex_positions'] = [x for p in vertices for x in p]
    data['faces'] = [x for f in faces for x in f]
    data.update()
    return mesh

scene = mi.load_dict({
    'type':'scene',
    'integrator':{'type':'path','max_depth':11,'rr_depth':3},
    'sensor':{'type':'perspective','fov':math.degrees(2*math.atan(.56)), 'fov_axis':'x',
              'to_world':mi.ScalarTransform4f().look_at(origin=[0,1.4,5],target=[0,1.4,0],up=[0,1,0]),
              'film':{'type':'hdrfilm','width':160,'height':120,'rfilter':{'type':'box'}}},
    'floor':shape('floor',studio.floor), 'pyramid':shape('clay',studio.pyramid),
    'light':shape('key',studio.light)})
for count in (1,32,32):
    tick = time.perf_counter()
    image = mi.render(scene,spp=count,seed=42)
    dr.eval(image)
    dr.sync_thread()
    render = time.perf_counter()
    mi.Bitmap(image).write('build/compare/mitsuba.exr')
    print('Mitsuba',count,'spp render ms',1000*(render-tick),'incl write ms',1000*(time.perf_counter()-tick))
dr.whos()
