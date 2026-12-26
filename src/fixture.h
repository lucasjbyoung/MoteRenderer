#pragma once
#include "scene.h"
namespace mote {
inline Snapshot room(uint width=160,uint height=120) {
    Snapshot s;
    s.settings={{vec(0,1.5f,5),vec(0,0,-1),vec(.42f*width/height,0,0),vec(0,.42f,0),0,5,0,0},
                width,height,42,10,3,0,0,0,{}};
    s.lights={{vec(0,2.95f,-.25f),vec(.72f,0,0),vec(0,0,.55f),vec(10)}};
    s.materials={{vec(.68f),0,1,Diffuse,0},{vec(.72f,.12f,.055f),0,1,Diffuse,0},
                 {vec(.08f,.39f,.51f),0,1,Diffuse,0},{vec(.94f,.62f,.22f),.18f,1,Conductor,0},
                 {vec(1),.08f,1.5f,Dielectric,0}};
    auto &g=s.geometry;
    g.add({vec(-1,-1,0),vec(1,-1,0),vec(1,1,0),vec(-1,1,0)},{0,1,2,0,2,3});
    g.add({vec(-1,-1,-1),vec(1,-1,-1),vec(1,1,-1),vec(-1,1,-1),
           vec(-1,-1,1),vec(1,-1,1),vec(1,1,1),vec(-1,1,1)},
          {0,2,1,0,3,2,4,5,6,4,6,7,0,4,7,0,7,3,1,2,6,1,6,5,3,7,6,3,6,2,0,1,5,0,5,4});
    float3 x=vec(1,0,0),y=vec(0,1,0),z=vec(0,0,1);
    g.instances={
        {2*x,1.5f*y,z,vec(0,1.5f,-2),0,0,255,0},
        {2*x,-3*z,y,vec(0,0,1),0,0,255,0},
        {2*x,3*z,-y,vec(0,3,1),0,0,255,0},
        {-3*z,1.5f*y,x,vec(-2,1.5f,1),0,1,255,0},
        {3*z,1.5f*y,-x,vec(2,1.5f,1),0,2,255,0},
        {vec(.48f,0,.2f),.89f*y,vec(-.2f,0,.48f),vec(-.72f,.891f,-.58f),1,3,255,0},
        {vec(.51f,0,-.16f),.54f*y,vec(.16f,0,.51f),vec(.71f,.541f,.48f),1,4,255,0}};
    return s;
}
inline Snapshot fogRoom(uint width,uint height) {
    auto s=room(width,height);
    s.materials[4]={vec(.5f,.6f,.72f),0,1,Diffuse,0};
    s.settings.medium={.18f,.88f,.35f,0,{},{}};
    return s;
}
}
