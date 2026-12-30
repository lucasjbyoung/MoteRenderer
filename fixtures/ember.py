"""Write the Ember thermal study to stdout. Redirect to build/Ember.mote."""
import json
from math import cos, exp, pi, sin


def column(x, y, z):
    # Folded curtains of gas, shaped in local coordinates. The ramp
    # derives temperature from their combined density in each voxel.
    bend = .21*y*sin(11*y+3.4*z)+.07*sin(5*y)+.038*sin(31*y+7*z)
    twist = .65*sin(8*y)+.3*cos(13*y)
    x -= bend
    u = x*cos(twist)+z*sin(twist)
    v = z*cos(twist)-x*sin(twist)
    width = .32*(1-y)**.65
    folds = .12*sin(12*u+8*y)+.045*cos(16*y-19*u)+.014*sin(30*u+27*y)
    a = (v-folds)/(.054+.05*(1-y))
    b = (u+.126*sin(16*y+8*v))/.1
    knot = .66*exp(-.5*a*a-(u/width)**2)
    lick = .49*exp(-.5*b*b-((v+.05)/(width*.81))**2)
    core = .6*exp(-21*(u*u+v*v)-40*y*y)
    tuft = .52*exp(-((u-.2*sin(10*y+3))/.089)**2-((v+.24-.11*cos(15*y))/.11)**2)
    return round((core+knot+lick+tuft)*(1-y**3), 4)


def turned(profile):
    # A closed lathed cross section, with each ring sharing its seam.
    n = 160
    vertices = [[r*cos(i*2*pi/n),y,r*sin(i*2*pi/n)] for r,y in profile for i in range(n)]
    indices = []
    for j in range(len(profile)):
        a,b = j*n,(j+1)%len(profile)*n
        for i in range(n):
            k = (i+1)%n
            indices.extend([a+i,b+i,a+k,a+k,b+i,b+k])
    return dict(vertices=vertices,indices=indices)


def study():
    scene = dict(version=1,width=864,height=864,instances=[],meshes=[])
    pitch, f = .278, .259
    scene["camera"] = dict(eye=[0,2.028,4.56],forward=[0,-sin(pitch),-cos(pitch)],
                           right=[f,0,0],up=[0,f*cos(pitch),-f*sin(pitch)])
    scene["environment"] = dict(width=1,height=1,pixels=[[.014,.019,.029]])
    scene["lights"] = [
        dict(center=[-1.4,.5,3.8],u=[-.57,0,0],v=[0,1.1,0],emission=[2.6,1.5,.85]),
        dict(center=[2.27,1.15,-1.57],u=[.28,0,0],v=[0,1.1,0],emission=[3.5,1.5,.8]),
        dict(center=[-2.4,1.4,1.5],u=[-.22,0,-.5],v=[0,1.16,0],emission=[3.8,2.1,1.4]),
        dict(center=[2.6,1.66,-1.5],u=[.32,0,.53],v=[0,1.24,0],emission=[1.6,3.6,5.1])]
    scene["materials"] = [
        dict(kind="conductor",color=[.92,.5,.23],alpha=.035),
        dict(kind="conductor",color=[.085,.115,.132],alpha=.19),
        dict(kind="conductor",color=[.054,.064,.084],alpha=.26)]

    def add(name,material,profile):
        scene["instances"].append(dict(id=name,mesh=len(scene["meshes"]),material=material))
        scene["meshes"].append(turned(profile))

    add("Pool",2,[(84,-.02),(84,0),(.001,0),(.001,-.02)])
    add("Foot",1,[(.34,.004),(.38,.01),(.38,.06),(.29,.08),(.23,.14),(.01,.14),(.01,.004)])
    add("Fillet",0,[(.381,.024),(.381,.036),(.368,.036),(.368,.024)])
    add("Brazier",0,[(.01,.132),(.27,.132),(.37,.16),(.53,.224),(.68,.315),
                     (.731,.383),(.73,.404),(.718,.411),(.701,.39),(.635,.33),
                     (.51,.27),(.32,.214),(.01,.207)])
    add("Inlay",1,[(.713,.356),(.733,.383),(.733,.394),(.716,.388)])
    field = [column((i-31.5)/42,(j+.5)/64,(k-31.5)/42)
             for k in range(64) for j in range(64) for i in range(64)]
    scene["medium"] = dict(
        center=[0,.997,.2],rotation=[13,26,1],size=[1.52,1.7,1.52],extinction=.65,albedo=0,g=0,
        density=dict(profile="custom",resolution=[64]*3,values=field),
        temperature=dict(base_kelvin=1700,kelvin=3240,density_range=[0,1.18],strength=11))
    return scene


if __name__ == "__main__":
    print(json.dumps(study(), separators=(",",":")))
