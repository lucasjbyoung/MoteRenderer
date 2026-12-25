"""Original linear strand study. All measurements are in metres."""
import json
import math
import random
import sys


def scene(pairs=205, steps=10):
    rng = random.Random(5729)
    pi, sin, cos = math.pi, math.sin, math.cos
    materials = [
        dict(kind="conductor", color=[.97,.56,.18], alpha=.24),
        dict(kind="conductor", color=[.07,.54,.65], alpha=.29),
        dict(kind="diffuse", color=[.008,.12,.18]),
        dict(kind="conductor", color=[.24,.72,.59], alpha=.32),
        dict(kind="diffuse", color=[.014,.026,.045]),
    ]
    groups = [dict(counts=[],points=[],widths=[]) for _ in materials[:-1]]
    def add(index, samples):
        g = groups[index]
        g["counts"].append(len(samples))
        for t, u, height, diameter in samples:
            # A bent central shaft, with a slight crown above the vanes.
            x, y = 4.67*(t-.5), .28*sin(pi*t)-.26+u
            g["points"].append([round(v,6) for v in
                                (.878*x-.479*y, .479*x+.878*y, height+.24*sin(1.4*pi*t))])
            g["widths"].append(round(diameter,7))
    add(0, [(i/72,0,.032,.064*(1-i/72)**.9+.002) for i in range(73)])
    for side in [-1,1]:
        for i in range(pairs):
            t = .105+.89*(i+rng.random()*.29)/pairs
            a = (t-.105)/.895
            reach = .72*(sin(pi*a)**.62)*(1.22-.48*a)
            span = min((1-t)*.93,.24*reach+.048)
            notch = max(0, 1-abs(a-(.48 if side==1 else .69))/.031)
            reach *= (1-.44*notch**3)*rng.uniform(.91,1.04)
            tilt = rng.uniform(-.04,.04)
            angle = 1.65*a+side*.25
            group = 1 if rng.random()>.24 else 2
            if a>.79 or sin(14*a+side)>.87:
                group = 3
            if i%37 in (0,1) or .805<a<.827:
                group = 0
            loose = rng.random()<.09
            line = []
            for j in range(steps+1):
                u = j/steps
                w = side*reach*(1.16*u-.16*u*u)
                x = t+span*(.48*u+.52*u*u)
                h = -.27*w*w+.12*w*cos(angle)+tilt*u+.008*sin(5*u+2*a)
                if loose:
                    h += .13*u**3
                    w *= 1+.12*u
                line.append((x,w,h,(.016 if not loose else .009)*(1-u**2.3)+.0012))
            add(group,line)
    meshes = [dict(strands=g) for g in groups]
    meshes.append(dict(vertices=[[-7,-6,-.88],[7,-6,-.88],[7,6,-.88],[-7,6,-.88]],indices=[0,1,2,0,2,3]))
    return dict(version=1,width=640,height=400,
                camera=dict(eye=[0,0,5],forward=[0,0,-1],right=[.51,0,0],up=[0,.31875,0]),
                lights=[
                  dict(center=[-1.6,2.4,2.7],u=[1.9,0,0],v=[0,-.64,.42],emission=[14,15,18]),
                  dict(center=[2,-2.3,1.45],u=[1.1,0,0],v=[0,-.36,-.47],emission=[17,10,4.8]),
                  dict(center=[.2,.1,5.4],u=[.4,0,0],v=[0,-1.6,0],emission=[5.6,7.4,10])],
                meshes=meshes, materials=materials,
                instances=[dict(mesh=i,material=i,id=name) for i,name in
                           enumerate(["Gold","Lagoon","Ink","Mint","Backdrop"])])


if __name__ == "__main__":
    print(json.dumps(scene(*map(int,sys.argv[1:])),separators=(",",":")))
