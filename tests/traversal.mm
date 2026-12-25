#include "../src/metal.h"
using namespace mote;

// Check the memory boundary independently of hardware-specific AS sizes.
constexpr size_t scratchBudget=8*1024*1024;
static_assert(Acceleration::scratchOffset(0,0,scratchBudget+1)==0);
static_assert(Acceleration::scratchOffset(1,1,1)==256);
static_assert(Acceleration::scratchOffset(31,512,1)==512);
static_assert(Acceleration::scratchOffset(32,512,1)==0);
static_assert(Acceleration::scratchOffset(1,257,scratchBudget-512)==512);
static_assert(Acceleration::scratchOffset(1,257,scratchBudget-511)==0);
static_assert(Acceleration::scratchOffset(1,scratchBudget+1,1)==0);

// World-space double precision plane intersection followed by a Gram solve.
// No shared transform or traversal arithmetic with the device.
static Contact reference(const Geometry &g,Query q,bool direct) {
    Contact best{-1,0,0,~0u,~0u};
    auto dbl=[](float3 x)->double3{return {x.x,x.y,x.z};};
    for (uint i=0;i<(direct?1:g.instances.size());++i) {
        auto a=direct?identity():g.instances[i];
        if (!(a.mask&q.mask)) continue;
        auto m=g.meshes[a.mesh];
        for (uint j=0;j<m.triangles;j++) {
            auto vertex=[&](uint k) {
                auto v=g.vertices[m.firstVertex+g.indices[m.index+3*j+k]];
                return dbl(a.p)+v.x*dbl(a.x)+v.y*dbl(a.y)+v.z*dbl(a.z);
            };
            auto p=vertex(0),u=vertex(1)-p,v=vertex(2)-p,n=cross(u,v);
            double den=dot(n,dbl(q.d));
            if (std::abs(den)<1e-12) continue;
            double t=dot(n,p-dbl(q.o))/den;
            if (t<q.nearT || t>q.farT || (best.t>=0 && t>=best.t)) continue;
            auto w=dbl(q.o)+t*dbl(q.d)-p;
            double uu=dot(u,u),uv=dot(u,v),vv=dot(v,v),det=uu*vv-uv*uv;
            double x=(dot(w,u)*vv-dot(w,v)*uv)/det,y=(dot(w,v)*uu-dot(w,u)*uv)/det;
            if (x>=0 && y>=0 && x+y<=1) best={float(t),float(x),float(y),i,j};
        }
    }
    return best;
}

int main() { @autoreleasepool { try {
    Geometry g;
    g.add({vec(0),vec(1,0,0),vec(1,1,0),vec(0,1,0)},{0,1,2,0,2,3});
    g.add({vec(0),vec(1,0,0),vec(0,1,0)},{0,1,2});
    g.instances={identity(),{vec(2,0,0),vec(0,0.5f,0.25f),vec(0,0,3),vec(2,1,-1),0,1,2,0},
                 {vec(0,1,0),vec(-1,0,0),vec(0,0,1),vec(1,0,1),1,2,4,0}};
    g.instances[0].mask=1;
    auto start=Time::now();
    Device d(@[@"trace.h",@"geometry.h",@"geometry.metal"]);
    Acceleration as(d,g);
    check(as.commands==2,"Expected one mesh batch and one instance build");
    for (bool direct:{true,false}) {
        std::vector<Query> rays;
        auto cast=[&](float x,float y,uint mask=255,float nearT=0,float farT=20) {
            rays.push_back({vec(x,y,4),vec(0,0,-1),nearT,farT,mask,0});
        };
        cast(0.75,0.25); cast(0.1,0.85); cast(-1,-1); cast(0.8,0.3,255,0,2);
        rays.push_back({vec(.35f,.8f,-1),vec(0,0,1),0,20,255,0});
        if (!direct) {
            cast(2.4,1.3); cast(3.5,1.1); cast(3.5,1.1,1); cast(.75,.25,1);
            cast(.75,.25,4); cast(.75,.25,255,3.5); cast(.75,.25,0);
            rays.push_back({vec(3,1.2f,3),normalize(vec(.1f,0,-1)),0,20,255,0});
        }
        auto input=d.upload(rays),output=d.allocate(sizeof(Contact)*rays.size());
        auto pipe=direct?d.pipeline(@"probeMesh"):d.pipeline(@"probeInstances",nil,0);
        auto cmd=[d.queue commandBuffer];
        auto enc=[cmd computeCommandEncoder];
        if (direct) [enc setAccelerationStructure:as.bottom[0] atBufferIndex:0];
        else as.bind(enc,0);
        [enc setBuffer:input offset:0 atIndex:1];
        [enc setBuffer:output offset:0 atIndex:2];
        dispatch(enc,pipe,rays.size());
        double gpu=finish(cmd);
        uint hits=0;
        float worst=0;
        for (size_t i=0;i<rays.size();i++) {
            auto a=reference(g,rays[i],direct),b=((Contact*)output.contents)[i];
            check(a.object==b.object && a.primitive==b.primitive,"Hit ID mismatch");
            float e=length(vec(a.t-b.t,a.u-b.u,a.v-b.v));
            check(e<1e-5f,"Distance or barycentric mismatch");
            worst=std::max(worst,e);
            hits+=a.t>=0;
        }
        printf("%s rays=%zu hits=%u maxError=%.8g GPU=%.3f ms PASS\n",direct?"BLAS":"TLAS",rays.size(),hits,worst,gpu);
    }
    printf("Traversal incl setup %.3f ms\n",ms(start));
    return 0;
} catch (const std::exception &e) { fprintf(stderr,"%s\n",e.what()); return 1; } } }
