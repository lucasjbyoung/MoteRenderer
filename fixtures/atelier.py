"""Original, deterministic lathed still life. Usage: python3 fixtures/atelier.py > build/atelier.mote"""
from math import cos, sin, tau
import json
import sys

meshes, instances = [], []
materials = [
    dict(kind="diffuse", color=[.032, .055, .09]),       # midnight sweep
    dict(kind="diffuse", color=[.07, .14, .17]),         # slate
    dict(kind="conductor", color=[.97, .65, .32], alpha=.115),
    dict(kind="dielectric", color=[1, 1, 1], ior=1.51),
    dict(kind="diffuse", color=[.72, .205, .088]),       # fired clay
    dict(kind="diffuse", color=[.81, .64, .43]),
]


if "--tinted" in sys.argv:
    materials[3]["absorption"] = [9, 1.25, 3.5]


def lathe(profile, sides=96, fluting=0):
    # A profile follows the outer wall upward, across the lip and back down
    # the inside. Close the base and the recessed floor with opposing fans.
    vertices, indices = [], []
    for r, y in profile:
        first = len(vertices)
        for i in range(sides):
            a = tau*i/sides
            rad = r * (1 + fluting*cos(24*a))
            vertices.append([rad*cos(a), y, rad*sin(a)])
            if first:
                j, k = first+i, first+(i+1)%sides
                indices.extend([j-sides,j,k,j-sides,k,k-sides])
    for i in range(1, sides-1):
        indices.extend([0,i,i+1,first,first+i+1,first+i])
    meshes.append(dict(vertices=vertices, indices=indices))
    return len(meshes)-1


def place(mesh, material, x, y, z, radius=1, height=1):
    instances.append(dict(mesh=mesh, material=material,
                          transform=[[radius,0,0],[0,height,0],[0,0,radius],[x,y,z]]))


def plinth(x, z, r, h):
    place(disc, 1, x, .001, z, r, h-.037)
    place(disc, 2, x, h-.035, z, r*.988, .034)


# Seamless quarter-circle wall to floor transition.
sweep = [(0,8)] + [(2-2*cos(tau*i/128), -3-2*sin(tau*i/128)) for i in range(33)] + [(10,-5)]
meshes.append(dict(vertices=[[x,y,z] for y,z in sweep for x in (-12,12)],
                   indices=[2*i+k for i in range(len(sweep)-1) for k in (0,1,3,0,3,2)]))
place(0, 0, 0, 0, 0)
disc = lathe([(.97,0),(1,.035),(1,.966),(.976,1)], 128)
vase = lathe([(.46,0),(.5,.05),(.68,.65),(.68,1.39),(.66,1.54),(.58,1.68),(.31,1.9),
              (.26,2),(.26,2.34),(.22,2.34),(.22,2),(.28,1.87),(.55,1.65),(.62,1.52),
              (.64,1.39),(.64,.65),(.47,.1)], 144, .022)
bowl = lathe([(.27,0),(.31,.085),(.52,.17),(.7,.36),(.83,.64),(.88,.89),(.808,.89),
              (.77,.66),(.64,.41),(.49,.24),(.29,.15)], 20)
globe = lathe([(cos(a),sin(a)+sin(tau*37/160)) for a in [tau*i/160 for i in range(-37,40)]], 160)
plinth(-.86, -.5, .97, .52)
plinth(.79, .7, 1.05, .24)
place(vase, 4, -.86, .522, -.5)
place(bowl, 3, .79, .242, .7)
place(globe, 2, 1.49, .001, -.98, .81, .81)
place(globe, 5, -1.76, .001, .97, .37, .37)
place(globe, 2, -1.1, .001, 1.25, .26, .26)
tilt = .17
print(json.dumps(dict(
    version=1, width=960, height=600,
    camera=dict(eye=[0,2.65,8], forward=[0,-sin(tilt),-cos(tilt)], right=[.399,0,0],
                up=[0,.249375*cos(tilt),-.249375*sin(tilt)], radius=.025, focus=8),
    lights=[
        dict(center=[-3.8,3.6,1.9], u=[0,0,-1.5], v=[0,1.7,0], emission=[13,10,7]),
        dict(center=[4.45,2.1,-1], u=[0,0,.51], v=[0,2,0], emission=[7,12,19]),
        dict(center=[0,4.65,-1.4], u=[2,0,0], v=[0,0,.7], emission=[8,8,9]),
    ], materials=materials, meshes=meshes, instances=instances), separators=(',', ':')))
