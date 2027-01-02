"""Sounding, a filled optical tank against a brass measuring scale."""

import math


def scene():
    a = math.radians(24)
    c, s = math.cos(a), math.sin(a)

    def turn(pos):
        x, y, z = pos
        return [x * c + z * s, y, z * c - x * s]

    def pose(x, y, z, w=1, h=1, d=1):
        return list(map(turn, [[w, 0, 0], [0, h, 0], [0, 0, d], [x, y, z]]))

    vessel = dict(size=[2.4, 1.74, 1.42], wall=0.069, base=0.136, fill=0.62, liquid=1)
    # Unit block with its centre at the origin. Reuse the same geometry for
    # the plinth, backdrop and the fine graduations behind the liquid.
    vertices = [[x, y, z] for z in (-0.5, 0.5) for y in (-0.5, 0.5) for x in (-0.5, 0.5)]
    cube = dict(
        vertices=vertices,
        indices=[
            0,
            2,
            3,
            0,
            3,
            1,
            4,
            5,
            7,
            4,
            7,
            6,
            0,
            4,
            6,
            0,
            6,
            2,
            1,
            3,
            7,
            1,
            7,
            5,
            0,
            1,
            5,
            0,
            5,
            4,
            2,
            6,
            7,
            2,
            7,
            3,
        ],
    )
    objects = [dict(id="Tank", mesh=0, material=0, transform=pose(0, 0.111, 0))]

    def block(name, material, transform, group="Studio"):
        objects.append(dict(id=name, group=group, mesh=1, material=material, transform=transform))

    block("Brass inlay", 2, pose(0, 0.087, 0, 2.58, 0.046, 1.6))
    block("Pedestal", 3, pose(0, 0.033, 0, 2.64, 0.063, 1.66))
    block("Floor", 3, [[20, 0, 0], [0, 0.2, 0], [0, 0, 20], [0, -0.1, 0]])
    block("Backdrop", 4, [[20, 0, 0], [0, 10, 0], [0, 0, 0.2], [0, 4, -3.8]])
    for i in range(21):
        width = 0.32 if i % 5 == 0 else 0.135
        block(
            f"Mark {i}", 5, pose(-1.12 + width / 2, 0.32 + 0.069 * i, 0.714, width, 0.009, 0.005), "Gauge"
        )
    for i, x in enumerate((-0.9, -0.43, 0.04, 0.51, 0.98)):
        height = 1.56 - abs(i - 2) * 0.29
        block(f"Flute {i}", 2, pose(x, height / 2 + 0.005, -1.13, 0.076, height, 0.075), "Brass")
    return dict(
        version=1,
        width=704,
        height=440,
        camera=dict(
            eye=[0, 2.68, 5.55],
            forward=[0, -0.316227766, -0.948683298],
            right=[0.437, 0, 0],
            up=[0, 0.259112876, -0.086370959],
        ),
        lights=[
            dict(center=[-2.7, 3.2, 1.85], u=[0.54, 0, 0.72], v=[0, -1.32, 0], emission=[16, 19, 23]),
            dict(center=[3.45, 1.6, -1.3], u=[0, 0, 0.36], v=[0, 1.65, 0], emission=[20, 11, 5]),
            dict(center=[-0.6, 3.45, -1.3], u=[1.35, 0, 0], v=[0, 0, 0.5], emission=[6, 8, 10]),
            dict(kind="point", center=[-3, 0.25, -3.15], intensity=[1, 4, 12]),
            dict(kind="point", center=[2.92, 0.51, -3.2], intensity=[8, 4, 1.5]),
        ],
        materials=[
            dict(kind="dielectric", color=[1] * 3, ior=1.52, absorption=[0.045, 0.036, 0.062]),
            dict(kind="dielectric", color=[1] * 3, ior=1.33, absorption=[2.5, 0.21, 0.48]),
            dict(kind="conductor", color=[0.86, 0.52, 0.19], alpha=0.16),
            dict(kind="conductor", color=[0.075, 0.098, 0.134], alpha=0.18),
            dict(kind="diffuse", color=[0.11, 0.17, 0.235]),
            dict(kind="diffuse", color=[0.8, 0.59, 0.25], emission=[0.85, 0.54, 0.18]),
        ],
        meshes=[dict(vessel=vessel), cube],
        instances=objects,
    )


if __name__ == "__main__":
    import json

    print(json.dumps(scene(), separators=(",", ":")))
