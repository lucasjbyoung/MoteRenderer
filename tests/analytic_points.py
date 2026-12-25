"""Independent pinhole solutions for unit spheres, discs and affine copies."""
from array import array
import json
import math
from pathlib import Path
import struct


def test(work, command):
    source = Path(__file__).resolve().parents[1] / "fixtures/particles.mote"
    scene = json.loads(source.read_bytes())
    scene.pop("animation")
    scene.update(width=101, height=81, camera=dict(eye=[0, 0, 4], forward=[0, 0, -1],
                 right=[.5, 0, 0], up=[0, .4, 0]), meshes=[dict(primitive="sphere")],
                 instances=[dict(mesh=0, material=0)])
    scene["lights"] = scene["lights"][:1]
    scene["materials"] = [dict(kind="diffuse", color=[.25, .42, .81])]
    path = work / "analytic.mote"

    def draw(label, reference):
        path.write_text(json.dumps(scene))
        frames = []
        for backend in ("cpu", "metal"):
            folder = work / f"analytic-{label}-{backend}"
            log = command("render", path, "--backend", backend, "--spp", "8", "--output", folder,
                          "--format", "raw", "--aovs", "geometry")
            if backend == "metal":
                assert "Mote Metal analytic shapes" in log and "Mote Metal geometry pixels" in log
            frames.append(array("f", (folder/"frame.rgba").read_bytes()))
            hits = struct.iter_unpack("<4f4I", (folder/"frame.geom").read_bytes())
            worst = count = 0
            for i, hit in enumerate(hits):
                x = (2*(i%101+.5)/101-1)*.5
                y = (1-2*(i//101+.5)/81)*.4
                expected = reference(x, y)
                if expected is None:
                    assert hit[4] == 0, (backend, label, i, hit)
                    continue
                assert hit[4:7] == (1, 1, 1), (backend, label, i, hit)
                worst = max(worst, math.dist(hit[:4], expected))
                count += 1
            assert count and worst < .00015, (label, backend, worst)
            print(label, backend, "covered", count, "max depth/normal error", worst)
        a, b = frames
        diff = sum((x-y)**2 for i,(x,y) in enumerate(zip(a,b)) if i%4 != 3)
        power = sum(x*x for i,x in enumerate(a) if i%4 != 3)
        assert diff < .0001*power or diff == power == 0, (label, diff, power)
        return a

    def sphere(x, y, rx=1, ry=1, exit_hit=False):
        a = (x/rx)**2+(y/ry)**2+1
        h = 16-15*a
        if h < 0:
            return None
        z = (4+(1 if exit_hit else -1)*math.sqrt(h))/a
        n = [x*z/rx**2, y*z/ry**2, 4-z]
        return [z]+[v/math.hypot(*n) for v in n]

    plain = draw("sphere", sphere)
    scene["instances"][0]["transform"] = [[-1.2,0,0], [0,.7,0], [0,0,1], [0,0,0]]
    assert plain != draw("ellipsoid", lambda x,y: sphere(x,y,1.2,.7))
    scene["instances"][0].pop("transform")
    scene["camera"]["eye"] = [0,0,0]
    def interior(x,y):
        z = 1/math.hypot(x,y,1)
        return [z, x*z, y*z, -z]
    draw("inside", interior)
    scene["camera"]["eye"] = [0,0,4]
    scene["materials"][0] = dict(kind="dielectric", color=[1,1,1], ior=1.5, absorption=[.1,.3,.5])
    draw("closed-glass", sphere)
    scene["meshes"][0] = dict(primitive="disc")
    path.write_text(json.dumps(scene))
    command("validate", path, fail=True)
    scene["materials"][0] = dict(kind="diffuse", color=[.25, .42, .81])
    scene["instances"][0]["transform"] = [[.8,0,-.6], [0,1,0], [.6,0,.8], [0,0,0]]
    def disc(x,y):
        z = 4/(1-.75*x)
        return [z,.6,0,.8] if (x*z/.8)**2+(y*z)**2 <= 1 else None
    assert plain != draw("disc", disc)
    print("Analytic sphere, mirrored ellipsoid, interior exit, glass and tilted disc PASS")
