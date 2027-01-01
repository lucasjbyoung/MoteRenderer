// Sampling stress and replay. Timings exclude pipeline creation and readback.
#include "../src/metal.h"
#include <algorithm>
#include <cstring>
using namespace mote;

int main() { @autoreleasepool { try {
    Device device(@[@"src/trace.h",@"src/geometry.h",@"src/transport.h",
                    @"src/facets.h",@"bench/facet_stress.metal"],@".");
    auto pipe=device.pipeline(@"facetStress",nil,65536);
    constexpr uint size=262144;
    auto buffer=device.allocate(size*sizeof(float4));
    auto output=static_cast<const float4*>(buffer.contents);
    std::vector<float4> reference(size);
    std::vector<double> times;
    unsigned longest=0;
    double peak=0;
    auto draw=[&](float4 config,uint seed,uint lanes=size) {
        auto cmd=[device.queue commandBuffer];
        auto encoder=[cmd computeCommandEncoder];
        [encoder setBuffer:buffer offset:0 atIndex:0];
        [encoder setBytes:&config length:sizeof(config) atIndex:1];
        [encoder setBytes:&seed length:sizeof(seed) atIndex:2];
        dispatch(encoder,pipe,lanes);
        return finish(cmd);
    };
    for (float index:{1.01f,1.10f,1.33f,1.52f,2.f,3.f}) for (float ratio:{index,1/index})
    for (float a:{.02f,.7f,1.f}) for (double degrees:{0.,45.,75.,89.,89.99}) {
        @autoreleasepool {
            double rad=degrees*3.141592653589793/180.;
            float4 config{float(std::sin(rad)),float(std::cos(rad)),a,ratio};
            for (uint seed:{42u,314u,2718u,1729u}) {
                times.push_back(draw(config,seed));
                unsigned sum=0;
                for (uint i=0;i<size;++i) {
                    unsigned count=unsigned(output[i].w);
                    if (!count) {
                        fprintf(stderr,"invalid ratio=%.8g alpha=%g degrees=%g seed=%u lane=%u\n",
                                ratio,a,degrees,seed,i);
                        return 1;
                    }
                    sum+=count;
                    longest=std::max(longest,count);
                }
                peak=std::max(peak,double(sum)/size);
                if (seed==42) std::memcpy(reference.data(),output,buffer.length);
            }
            draw(config,42);
            check(!std::memcmp(reference.data(),output,buffer.length),"Metal direction or order changed");
        }
    }
    std::sort(times.begin(),times.end());
    size_t middle=times.size()/2;
    printf("Facet paths=%zu peak mean=%.5f longest=%u median=%.4f ms per %u. Direction and order replay PASS\n",
           size*times.size(),peak,longest,.5*(times[middle-1]+times[middle]),size);
    // A nearly matched pair is outside the isolated air/solid domain.
    // The walk must signal exhaustion rather than invent an exit.
    draw(float4{1.f,.000174533f,1.f,1.00001f},42);
    size_t rejected=std::count_if(output,output+size,[](float4 p){return p.w==0;});
    check(rejected>size/2,"Expected unfinished nearly matched paths");
    printf("Out-of-domain near match: %zu rejected, no truncated samples accepted\n",rejected);
    // Long paths at adjacent glass indices. Keep the old isolated
    // limit as a negative control and inspect the signed exit direction.
    pipe=device.pipeline(@"nestedStress",nil,65536|131072);
    constexpr uint lanes=8192;
    for (float index:{1.33f,1.51998f,std::nextafter(1.52f,2.f)})
    for (bool reverse:{false,true}) for (double angle:{89.99,89.9999}) {
        @autoreleasepool {
            float4 config{float(std::cos(angle*3.141592653589793/180.)),1,
                          reverse?index:1.52f,reverse?1.52f:index};
            uint maxima=0,tail=0,reflections=0;
            double order=0,order2=0,z=0,z2=0;
            for (uint seed:{42u,314u,2718u,1729u}) {
                draw(config,seed,lanes);
                for (uint i=0;i<lanes;i++) {
                    auto r=output[i];
                    check(r.w>0,"Invalid nested facet output");
                    maxima=std::max(maxima,uint(r.w));
                    tail+=r.w>256;
                    order+=r.w;
                    order2+=double(r.w)*r.w;
                    reflections+=r.z>0;
                    z+=r.z;
                    z2+=double(r.z)*r.z;
                }
                if (seed==42) std::memcpy(reference.data(),output,lanes*sizeof(float4));
            }
            draw(config,42,lanes);
            check(!std::memcmp(reference.data(),output,lanes*sizeof(float4)),"Nested replay changed");
            if (config.w>config.z && index!=1.33f) check(tail>0,"Missing long-path control");
            printf("Moments %.17g %.17g %.4f %u %.17g %.17g %u %.17g %.17g %u %u\n",
                   config.z,config.w,angle,4*lanes,order,order2,reflections,z,z2,maxima,tail);
        }
    }
    puts("Nested exit, light estimates and replay PASS");
    return 0;
} catch (const std::exception &e) {fprintf(stderr,"%s\n",e.what()); return 1;} } }
