"""Independent layer integrals for two uniform volumes. No renderer intersections."""
from array import array
from copy import deepcopy
import math
from convex_fog import TETRA


def reference(layers, sky=1., sun=False):
    # Each tuple gives a known chord and the active contributors there.
    # A sun behind the camera sees the same attenuation on the return trip.
    result = []
    for k in range(3):
        transmitted, radiance = 1., 0.
        for length, *media in layers:
            rate, source = 0., 0.
            for m in media:
                scatter = m.get('scattering', [0]*3)[k]
                rate += m['extinction'] + m.get('absorption', [0]*3)[k] + scatter
                if sun:
                    g = m['g']
                    source += (scatter + m['albedo']*m['extinction'])*(1-g)/(1+g)**2
                else:
                    source += m.get('emission', [0]*3)[k]
            if sun:
                rate *= 2
            integral = -math.expm1(-length*rate)/rate if rate else length
            radiance += transmitted * source * integral
            transmitted *= math.exp(-rate*length)
        result.append(radiance + sky*transmitted)
    return result


def test(base, render, reverse, command, save):
    # First box occupies z=[0,1], second [-.5,.5]. Positive Z faces the camera.
    a = {k:v for k,v in base['medium'].items() if k != 'second'}
    b = dict(base['medium']['second'], center=[.5,.5,0])
    scene = dict(base, medium=dict(a, second=b, overlap='add'))
    for bad in ('blend', 1, True, None, ['add']):
        command('validate', save(dict(base, medium=dict(a, second=b, overlap=bad))), fail=True)
    command('validate', save(dict(base, medium=dict(a, overlap='add'))), fail=True)
    command('validate', save(dict(base, medium=dict(a, second=dict(b, overlap='add')))), fail=True)
    command('validate', save(dict(base, medium=dict(a, overlap='separate', second=b))), fail=True)
    command('validate', save(dict(base, medium=dict(a, second=dict(b,density=dict(profile='wisps')),
                                                  density=dict(profile='bank'), overlap='add'))), fail=True)

    def check(name, doc, layers, eye=0, tol=2e-6):
        target = reference(layers)
        worst = 0
        for backend in ('cpu','metal'):
            raw, stats = render(doc, backend)
            assert stats['overlap'] == doc['medium']['overlap']
            assert stats['eye_region'] == eye and stats['eye_in_fog'] == bool(eye), (name,stats)
            assert raw == render(reverse(doc),backend)[0], (backend,name,'swap')
            values = array('f',raw)
            assert all(map(math.isfinite,values))
            worst = max(worst, max(abs(x-target[i%4]) for i,x in enumerate(values) if i%4 != 3))
            assert worst < tol, (backend,name,target,values[:4],worst)
        print(f'Overlap {name} worst linear error {worst:.3g}')

    for mode, joint, eye in [('add',(a,b),3),('first',(a,),1),('second',(b,),2)]:
        doc = dict(scene,medium=dict(scene['medium'],overlap=mode))
        layers = [(.5,a),(.5,*joint),(.5,b)]
        check(mode,doc,layers)
        back = dict(doc,camera=dict(doc['camera'],eye=[.25,.125,-1],forward=[0,0,1],right=[-1e-5,0,0]))
        check('reverse '+mode, back, layers[::-1])
        inner = dict(doc,camera=dict(doc['camera'],eye=[.25,.125,.25]))
        check('inside '+mode, inner, [(.25,*joint),(.5,b)],eye)
        clipped = dict(doc,camera=dict(doc['camera'],near_clip=1.75,far_clip=2.25))
        check('clipped '+mode, clipped, [(.25,*joint),(.25,b)])
        glass = dict(doc,meshes=[dict(primitive='sphere')],
                     materials=[dict(kind='dielectric', color=[1]*3, ior=1.01)],
                     instances=[dict(mesh=0,material=0,transform=[
                         [.125,0,0],[0,.125,0],[0,0,.125],[.25,.125,.25]])])
        check('glass '+mode, glass, [(.5,a),(.25,*joint),(.5,b)],tol=1e-5)
        # Unit white Lambertian response with the point light inside both banks.
        dark = lambda m: dict(m,emission=[0]*3)
        shadow = deepcopy(doc)
        shadow.pop('environment')
        shadow['camera']['eye'][2] = -1.75
        shadow['medium'] = dict(dark(a),second=dark(b),overlap=mode)
        shadow['instances'][0]['mask'] = 255
        shadow['light'] = dict(kind='point',center=[.25,.125,.25],intensity=[2*math.pi*2.25**2]*3)
        check('point '+mode, shadow, [(.5,dark(b)),(.25,*map(dark,joint))])
        # Same minimum vertex on both volumes. Include a rotated inner box.
        coincident = dict(doc, medium=dict(a,second=dict(b,center=a['center']),overlap=mode))
        check('coincident '+mode,coincident,[(1,*joint)])
        nested = dict(doc,medium=dict(a,second=dict(b,center=a['center'],rotation=[0,90,0],size=[.5,1,1]),overlap=mode))
        check('nested '+mode,nested,[(.25,a),(.5,*joint),(.25,a)])
        hull = dict(doc,medium=dict(a,boundary=TETRA,second=b,overlap=mode))
        check('tetra '+mode,hull,[(.125,a),(.5,*joint),(.5,b)],tol=1e-4)
        # Opposing sloped faces leave .25 m common to the two tetrahedra.
        opposed = dict(b,center=a['center'],boundary=dict(TETRA,mirror='z'))
        hull = dict(doc,medium=dict(a,boundary=TETRA,second=opposed,overlap=mode))
        check('opposed '+mode,hull,[(.375,b),(.25,*joint),(.375,a)],tol=1e-4)
    vacuum = dict(b,extinction=0,absorption=[0]*3,emission=[0]*3)
    check('vacuum cutter',dict(inner,medium=dict(a,second=vacuum,overlap='second')),[(.75,vacuum)])
    check('touch',dict(scene,medium=dict(a,second=dict(b,center=[.5,.5,-.5]),overlap='add')),[(1,a),(1,b)])
    clear = dict(a,extinction=0,absorption=[0]*3)
    check('pure emission',dict(scene,medium=dict(clear,second=dict(vacuum,emission=[0,0,2]),overlap='add')),
          [(1,clear),(1,dict(vacuum,emission=[0,0,2]))])
    # Different coloured lobes. Averaging g or selecting a lobe without
    # correcting the per-channel weight gives the wrong colour here.
    red = dict(a,extinction=.25,albedo=.4,g=.45,absorption=[0]*3,scattering=[.6,.2,0],emission=[0]*3)
    blue = dict(b,g=-.25,absorption=[0]*3,scattering=[0,.2,.6],emission=[0]*3)
    for mode, joint in [('add',(red,blue)),('first',(red,)),('second',(blue,))]:
        d = dict(scene,width=48,height=48,medium=dict(red,second=blue,overlap=mode),
                 light=dict(kind='sun',direction=[0,0,1],irradiance=[4*math.pi]*3))
        d.pop('environment')
        value = reference([(.5,red),(.5,*joint),(.5,blue)],0,True)
        for backend in ('cpu','metal'):
            raw = render(d,backend,256,1)[0]
            assert raw == render(reverse(d),backend,256,1)[0]
            samples = array('f',raw)
            mean = [sum(samples[k::4])/(48*48) for k in range(3)]
            assert max(abs(x-y) for x,y in zip(mean,value)) < .006,(mode,backend,value,mean)
            print('Overlap HG',mode,backend,'expected',value,'observed',mean)
