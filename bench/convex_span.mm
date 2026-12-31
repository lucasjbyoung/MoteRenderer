// A compute-only probe, separate from final image and path timings.
#import <Metal/Metal.h>
#include "../src/scene.h"
#include "convex_span.h"
#include <chrono>
#include <cstring>
#include <cstdio>

using namespace mote;
static_assert(sizeof(SpanQuery)==48 && sizeof(Interval)==8);

static void exercise(id<MTLDevice> device,id<MTLComputePipelineState> pipeline,Instance a,const char *label) {
    Geometry g;
    g.add({vec(0),vec(1,0,0),vec(0,1,0),vec(0,0,1)},{0,2,1,0,1,3,0,3,2,1,2,3});
    interiors::Body body{};
    check(interiors::convex(g,a,body),"Expected a convex tetrahedron");
    std::vector<float4> planes;
    for (auto face:body.faces) {
        auto n=face.normal;
        planes.push_back(float4{float(n.x),float(n.y),float(n.z),
                          float(dot(n,face.point-interiors::precise(a.p)))});
    }
    g.indices.resize(9);
    g.meshes[0].triangles=3;
    interiors::Body open{};
    check(!interiors::convex(g,a,open),"An open boundary passed classification");

    // Use the known chord on the local line (x+uz, y+vz, z). The two
    // endpoints are z=0 and z=(1-x-y)/(1+u+v). This reference uses no
    // half-space iteration or normals from the implementation under test.
    std::vector<SpanQuery> rays;
    std::vector<Interval> target;
    auto axis=[&](float x,float y,float z) { return x*a.x+y*a.y+z*a.z; };
    for (int j=0;j<128;++j) for (int i=0;i<128;++i) {
        float x=(i+.25f)/128,y=(j+.25f)/128;
        float u=(i%5)/16.f,v=(j%7)/16.f;
        float3 slope=axis(u,v,1);
        double scale=length(interiors::precise(slope));
        double height=(1.-x-y)/(1.+u+v);
        auto add=[&](float z,bool reverse,float start,float end) {
            auto o=axis(x+u*z,y+v*z,z);
            rays.push_back({(a.p+o)-a.p,normalize(reverse?slope:-slope),start,end});
            double entry=std::max(double(start),(reverse?-z:z-height)*scale);
            double exit=std::min(double(end),(reverse?height-z:z)*scale);
            target.push_back(exit>entry?Interval{float(entry),float(exit-entry)}:Interval{});
        };
        add(1.25f,false,0,4);
        add(-.25f,true,0,2); // finite shadow segment
        add(1.25f,false,.8f,1.125f);
        add(.125f,false,0,1);
    }
    for (float x:{0.f,-.125f}) {
        rays.push_back({axis(x,.25f,.5f),normalize(-a.z),0,1});
        target.push_back({});
    }
    uint count=uint(planes.size());
    check(count==4 && convexSpan(planes.data(),0,rays[0]).metres==0,"Empty hull must not fill the ray");
    auto queue=[device newCommandQueue];
    auto input=[device newBufferWithBytes:rays.data() length:rays.size()*sizeof(SpanQuery) options:MTLResourceStorageModeShared];
    auto output=[device newBufferWithLength:target.size()*sizeof(Interval) options:MTLResourceStorageModeShared];
    check(queue && input && output,"Metal probe allocation failed");
    auto dispatch=[&] {
        auto cmd=[queue commandBuffer];
        auto enc=[cmd computeCommandEncoder];
        [enc setComputePipelineState:pipeline];
        [enc setBytes:planes.data() length:count*sizeof(float4) atIndex:0];
        [enc setBytes:&count length:sizeof(count) atIndex:1];
        [enc setBuffer:input offset:0 atIndex:2];
        [enc setBuffer:output offset:0 atIndex:3];
        [enc dispatchThreads:MTLSizeMake(rays.size(),1,1) threadsPerThreadgroup:MTLSizeMake(128,1,1)];
        [enc endEncoding];
        [cmd commit];
        [cmd waitUntilCompleted];
        check(cmd.status==MTLCommandBufferStatusCompleted,"Metal interval dispatch failed");
        return (cmd.GPUEndTime-cmd.GPUStartTime)*1e6;
    };
    dispatch();
    std::vector<Interval> gpu(target.size()),cpu(target.size());
    memcpy(gpu.data(),output.contents,output.length);
    double us=dispatch();
    check(!memcmp(gpu.data(),output.contents,output.length),"Metal interval replay changed");
    auto start=std::chrono::steady_clock::now();
    for (size_t i=0;i<rays.size();++i) cpu[i]=convexSpan(planes.data(),count,rays[i]);
    double elapsed=std::chrono::duration<double,std::micro>(std::chrono::steady_clock::now()-start).count();
    float worst=0;
    for (size_t i=0;i<rays.size();++i) for (auto value:{cpu[i],gpu[i]}) {
        auto ref=target[i];
        check(std::isfinite(value.entry) && std::isfinite(value.metres) &&
              (value.metres>0)==(ref.metres>0),"Incorrect interval coverage");
        worst=std::max({worst,std::abs(value.entry-ref.entry),std::abs(value.metres-ref.metres)});
    }
    printf("%s %zu intervals, CPU %.2f us, Metal %.2f us, worst %.8g m, exact GPU replay\n",
           label,rays.size(),elapsed,us,worst);
    // Eight float ulps at the largest local coordinate 2, with a
    // well-conditioned plane crossing and exactly representable origins.
    check(worst<=8*0x1p-22f,"Interval error exceeds test bound");
}

int main(int argc,char **argv) {
    @autoreleasepool {
        if (argc!=2) return 2;
        auto device=MTLCreateSystemDefaultDevice();
        NSError *error=nil;
        auto src=[NSString stringWithContentsOfFile:@(argv[1]) encoding:NSUTF8StringEncoding error:&error];
        auto opts=[MTLCompileOptions new];
        opts.mathMode=MTLMathModeSafe;
        auto lib=src?[device newLibraryWithSource:src options:opts error:&error]:nil;
        auto fn=[lib newFunctionWithName:@"intervals"];
        auto pipeline=fn?[device newComputePipelineStateWithFunction:fn error:&error]:nil;
        if (!pipeline) { NSLog(@"%@",error); return 1; }
        exercise(device,pipeline,identity(),"identity");
        exercise(device,pipeline,{vec(0,2,0),vec(-.5f,0,0),vec(0,0,-1),vec(14,2,-3),0,0,255,0},"reflected");
    }
}
