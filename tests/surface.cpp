// Independent numerical controls for attribute transport and image sampling.
#include "../src/renderer.h"
#include <cstdio>
using namespace mote;
namespace {
void expect(float3 a,float3 b,const char *message) {
    check(finite3(a) && length(a-b)<2.e-6f,message);
}
void imageChecks() {
    TextureAtlas atlas;
    TextureInfo t{};
    t.width=2; t.height=1; t.filter=Bilinear; t.role=SRGB;
    std::vector<Tile> tiles={{1001,{vec(.5f),vec(1)}}};
    auto sample=[&](float u,float v=0.5f,float span=0.f) {
        Tables a{};
        a.images=atlas.images.data(); a.offsets=atlas.offsets.data(); a.texels=atlas.pixels.data();
        return lookup(a,uint(atlas.images.size()),{vec(u,v,0),vec(span,0,0),vec(0)});
    };
    atlas.add(t,tiles);
    expect(sample(.25f),vec(.21404114f),"sRGB decode");
    expect(sample(0),vec(.60702057f),"Linear light repeat seam");
    expect(sample(-.25f),vec(1),"Negative repeat");
    t.role=Raw; t.address=Edge;
    atlas.add(t,tiles);
    expect(sample(-1),vec(.5f),"Clamp");
    expect(sample(1),vec(1),"Right edge");
    t.address=Udim; t.missing=vec(1,0,1);
    tiles.push_back({1002,{vec(0),vec(.5f)}});
    tiles.push_back({1011,{vec(.25f),vec(.25f)}});
    atlas.add(t,tiles);
    expect(sample(1),vec(.5f),"Bilinear UDIM seam");
    expect(sample(.25f,1),vec(.375f),"Vertical UDIM seam");
    expect(sample(2.25f),t.missing,"Sparse tile fallback");
    expect(sample(10.25f),t.missing,"UDIM row overflow");
    expect(sample(-.1f),t.missing,"UDIM negative");
    t.address=Repeat; t.filter=Trilinear; t.width=5; t.height=3;
    std::vector<float3> odd(15,vec(0));
    odd[14]=vec(1);
    atlas.add(t,{{1001,odd}});
    expect(sample(.9f,5.f/6),vec(1),"Texel centre");
    expect(sample(.1f,.2f,10),vec(1.f/15),"Odd size mip mean");
    t.width=2; t.height=1; t.bias=.5f;
    atlas.add(t,{{1001,{vec(0),vec(1)}}});
    expect(sample(.25f,.5f,.5f),vec(.25f),"Half level blend");
    t.filter=Nearest;
    atlas.add(t,{{1001,{vec(0),vec(1)}}});
    expect(sample(.49f),vec(0),"Point filter");
    // The footprint spans eight alternating columns but only one row.
    // Integrate red across columns without blurring the orthogonal green.
    t.filter=Anisotropic8; t.width=8; t.height=8; t.bias=0;
    std::vector<float3> stripes;
    for (uint y=0;y<8;y++) for (uint x=0;x<8;x++) stripes.push_back(vec(x%2,y%2,.25f));
    atlas.add(t,{{1001,stripes}});
    expect(sample(.5f,.0625f,1.f),vec(.5f,0,.25f),"Major-axis anisotropic average");
    Tables a{};
    a.images=atlas.images.data(); a.offsets=atlas.offsets.data(); a.texels=atlas.pixels.data();
    expect(lookup(a,uint(atlas.images.size()),{vec(.0625f,.5f,0),vec(0,0,0),vec(0,1,0)}),
           vec(0,.5f,.25f),"Rank-one vertical footprint");
}
void glassChecks() {
    Settings s{};
    s.width=1024; s.height=768;
    s.camera={vec(.2f,.1f,1),vec(0,0,-1),vec(.9f,0,0),vec(0,.7f,0),0,0,0,0};
    s.camera.radius=.15f; s.camera.focus=3.5f;
    float3 n=normalize(vec(.19f,-.36f,1));
    auto probe=[&](float dx,float dy,bool transmit) {
        auto r=primary(s.camera,.3f+2*dx/s.width,-.07f+2*dy/s.height,.63f,.54f);
        float t=-dot(n,r.o)/dot(n,r.d);
        float3 tangent=r.d-n*dot(n,r.d);
        float3 outgoing=r.d-2*dot(n,r.d)*n;
        if (transmit) {
            tangent/=1.55f;
            outgoing=tangent-n*sqrt(1-length_squared(tangent));
        }
        return CameraRay{r.o+r.d*t,outgoing};
    };
    auto ray=primary(s.camera,.3f,-.07f,.63f,.54f);
    for (bool transmit:{false,true}) {
        RaySpread d{};
        auto target=probe(0,0,transmit);
        throughGlass(d,s,0,length(target.o-ray.o),ray.d,n,n,target.d,1.55f,NormalGradient{});
        auto left=probe(-1,0,transmit),right=probe(1,0,transmit);
        auto up=probe(0,1,transmit),down=probe(0,-1,transmit);
        expect(d.ox,.5f*(right.o-left.o),"Glass origin dx");
        expect(d.oy,.5f*(up.o-down.o),"Glass origin dy");
        expect(d.dx,.5f*(right.d-left.d),"Glass direction dx");
        expect(d.dy,.5f*(up.d-down.d),"Glass direction dy");
        throughGlass(d,s,1,2,vec(1,0,0),vec(0,0,1),n,target.d,1.55f,NormalGradient{});
        expect(d.dx,vec(0),"Grazing fallback");
        expect(d.oy,vec(0),"Grazing origin fallback");
    }
    puts("Tilted glass fixed-lens differential and grazing fallback PASS");
}
void smoothGlassChecks() {
    float3 positions[]={vec(0),vec(1,0,0),vec(0,1,0)};
    uint ix[]={0,1,2};
    MeshRange mesh{0,3,0,1};
    Instance a=identity();
    a.x=vec(-2,0,0); a.y=vec(0,3,0); a.z=vec(0,0,.5f);
    Corner corners[]={{vec(0),normalize(vec(-.4f,.1f,1))},
                      {vec(1,0,0),normalize(vec(.6f,-.3f,1))},
                      {vec(0,1,0),normalize(vec(-.1f,.5f,1))}};
    Tables data{};
    data.positions=positions; data.indices=ix; data.meshes=&mesh; data.objects=&a; data.corners=corners;
    SurfaceSlot slot{HasNormal,0,0,0,0,1,0};
    Settings s{};
    s.width=1024; s.height=768;
    for (float side:{-1.f,1.f}) {
        float3 face=vec(0,0,side);
        float eta=side>0?1.5f:1.f/1.5f;
        s.camera={vec(-.6f,.8f,2*side),-face,vec(.9f,0,0),vec(0,.7f,0),0,0,0,0};
        s.camera.radius=.08f; s.camera.focus=3.5f;
        auto ray=[&](float x,float y) {
            return primary(s.camera,.02f+2*x/s.width,.03f+2*y/s.height,.63f,.54f);
        };
        auto hit=[](CameraRay r) { return r.o-r.d*(r.o.z/r.d.z); };
        auto normal=[&](float3 p) {
            float u=-p.x/2,v=p.y/3;
            auto n=corners[0].normal*(1-u-v)+corners[1].normal*u+corners[2].normal*v;
            return side*normalize(vec(-n.x/2,n.y/3,n.z*2));
        };
        auto r=ray(0,0);
        auto p=hit(r),n=normal(p);
        Contact contact{length(p-r.o),-p.x/2,p.y/3,0,0};
        NormalGradient gradient{};
        check(glassGradient(data,slot,contact,face,n,gradient),"Smooth gradient unavailable");
        for (bool transmit:{false,true}) {
            auto probe=[&](float x,float y) {
                auto sample=ray(x,y);
                auto q=hit(sample),m=normal(q);
                auto tangent=sample.d-dot(sample.d,m)*m;
                auto outgoing=tangent-dot(sample.d,m)*m;
                if (transmit) {
                    tangent/=eta;
                    outgoing=tangent-m*sqrt(1-length_squared(tangent));
                }
                return CameraRay{q,outgoing};
            };
            RaySpread d{};
            throughGlass(d,s,0,contact.t,r.d,face,n,probe(0,0).d,eta,gradient);
            auto left=probe(-1,0),right=probe(1,0),up=probe(0,1),down=probe(0,-1);
            expect(d.ox,.5f*(right.o-left.o),"Mirrored glass origin dx");
            expect(d.oy,.5f*(up.o-down.o),"Mirrored glass origin dy");
            expect(d.dx,.5f*(right.d-left.d),"Mirrored glass direction dx");
            expect(d.dy,.5f*(up.d-down.d),"Mirrored glass direction dy");
        }
    }
    // A collimated bundle has parallel rays with distinct origins.
    slot.flags=HasUV;
    RaySpread parallel{vec(-.02f,0,0),vec(0,.06f,0),vec(0),vec(0)};
    Material mat{};
    SurfaceFrame frame{};
    surfaceFrame(data,slot,Contact{1,.25f,.25f,0,0},vec(0,0,1),vec(0,0,-1),s,1,mat,frame,parallel);
    expect(frame.fp.dx,vec(.01f,0,0),"Parallel glass footprint dx");
    expect(frame.fp.dy,vec(0,.02f,0),"Parallel glass footprint dy");
    slot.flags=HasNormal;
    corners[1].normal=-corners[0].normal;
    NormalGradient singular{};
    check(!glassGradient(data,slot,Contact{1,.5f,0,0,0},vec(0,0,1),vec(0,0,1),singular),
          "Cancelling normals should discard derivatives");
    puts("Mirrored smooth glass both sides, parallel rays and singular fallback PASS");
}
void frameChecks() {
    float3 positions[]={vec(0),vec(1,0,0),vec(0,1,0)};
    uint ix[]={0,1,2};
    MeshRange mesh{0,3,0,1};
    Instance instance=identity();
    instance.x=vec(-2,0,0); instance.y=vec(0,3,0);
    Corner corners[]={ {vec(0),vec(1,0,1)}, {vec(1,0,0),vec(0,0,1)}, {vec(0,1,0),vec(0,0,1)} };
    Tables data{};
    data.positions=positions; data.indices=ix; data.meshes=&mesh; data.objects=&instance;
    data.corners=corners;
    Material material{};
    Settings config{};
    config.width=config.height=16;
    config.camera={vec(0,0,1),vec(0,0,-1),vec(1,0,0),vec(0,1,0),0,0,0,0};
    SurfaceSlot slot{HasNormal,0,0,0,0,1,0};
    auto normal=[&]() {
        return mappedSurface(data,slot,Contact{1,.25f,.25f,0,0},vec(0,0,1),vec(0,0,-1),config,0,material,RaySpread{});
    };
    expect(normal(),normalize(vec(-.25f,0,1)),"Inverse transpose and barycentrics");
    TextureAtlas atlas;
    TextureInfo t{};
    t.width=t.height=1; t.role=Raw;
    atlas.add(t,{{1001,{vec(1,.5f,1)}}});
    data.images=atlas.images.data(); data.offsets=atlas.offsets.data(); data.texels=atlas.pixels.data();
    slot.flags=HasUV; slot.normalMap=1;
    expect(normal(),normalize(vec(-1,0,1)),"Mirror instance tangent");
    corners[1].uv.x=-1;
    expect(normal(),normalize(vec(1,0,1)),"Mirror UV tangent");
    atlas.pixels[0]=vec(.5f,1,1);
    expect(normal(),normalize(vec(0,1,1)),"Mirror bitangent sign");
    slot.flags|=FlipGreen;
    expect(normal(),normalize(vec(0,-1,1)),"Negative Y on mirrored tangent basis");
    slot.flags=HasUV;
    slot.normalMap=0; slot.roughnessMap=1;
    atlas.pixels[0]=vec(.5f,.25f,.75f);
    for (auto flag:{0u,uint(RoughGreen),uint(RoughBlue)}) {
        slot.flags=HasUV|flag;
        normal();
        float expected=flag==0?.25f:flag==RoughGreen?.0625f:.5625f;
        check(material.alpha==expected,"Packed roughness channel");
    }
    slot.normalMap=1; slot.roughnessMap=0; slot.flags=HasUV;
    corners[1].uv=vec(0);
    expect(normal(),vec(0,0,1),"Singular UV");
    auto dp=uvSlope(vec(.25f,.5f,0),vec(.3f,0,-1),vec(0,0,1),vec(1,0,0),vec(0,1,0),vec(.5f,0,0),vec(0,1,0));
    expect(dp,vec(.125f,.5f,0),"UV gradient");
}
void furnace() {
    float3 ng=vec(0,0,1),ns=normalize(vec(1,0,1)),v=normalize(vec(1,0,.001f));
    check(shadingWeight(ng,ns,v,normalize(vec(1,0,-.1f)))==0,"Geometric leak");
    double total=0;
    for (int i=0;i<256;i++) for (int j=0;j<256;j++) {
        float z=(i+.5f)/256,phi=2*piM*(j+.5f)/256,r=sqrt(1-z*z);
        float3 l=vec(r*cos(phi),r*sin(phi),z);
        float w=shadingWeight(ng,ns,v,l),q=shadingWeight(ng,ns,l,v);
        check(w>=0 && w<=1,"Unbounded weight");
        float projected=w*dot(ns,l);
        check(fabs(projected*dot(ng,v)-q*dot(ns,v)*dot(ng,l))<1.e-6f,"Adjoint consistency");
        total+=projected;
    }
    double albedo=total*2/(256*256);
    check(albedo>0 && albedo<=1,"Shading normal furnace");
    printf("Grazing diffuse furnace, 45 degree shading normal %.8f (conservative)\n",albedo);
}
}
int main() {
    imageChecks();
    glassChecks();
    smoothGlassChecks();
    frameChecks();
    furnace();
    puts("Surface attributes, mirrors, UDIM, mip levels, grazing transport PASS");
}
