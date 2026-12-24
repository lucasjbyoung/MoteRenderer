"""Axis-aligned minification chart. Sixteen texels per pixel along U, half along V."""


def bands(width=32,height=16,method="trilinear",averaged=False):
    n=32
    texels=[[.5 if averaged else float(x%2),float((y//4)%2),y/31] for y in range(n) for x in range(n)]
    texture=dict(width=n,height=n,tiles=[dict(number=1001,pixels=texels)],filter=method)
    u,v=16*width/n,.5*height/n
    indices=[0,1,2,0,2,3]
    uv=dict(name="st",values=[[0,0],[u,0],[u,v],[0,v]],indices=indices)
    mesh=dict(vertices=[[-2,-1,0],[2,-1,0],[2,1,0],[-2,1,0]],indices=indices,uv_sets=[uv])
    material=dict(kind="open_pbr_surface",inputs=dict(emission_luminance=1,emission_color={"node":"bands"}),
                  nodes=dict(bands=dict(op="image",type="color3",inputs=dict(texture=0))))
    return dict(version=1,width=width,height=height,
                camera=dict(eye=[0,0,4],forward=[0,0,-1],right=[.5,0,0],up=[0,.25,0]),
                textures=[texture],meshes=[mesh],materials=[material],instances=[dict(mesh=0,material=0)])
