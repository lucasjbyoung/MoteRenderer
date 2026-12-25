// Isolate the extra work of constructing a new renderer for every pose.
// Both paths have warm pipeline caches and the same acceleration structure.
#include "../src/renderer.h"
#include "../src/navigation.h"
#include <chrono>
#include <cstdio>
#include <cstring>

namespace mote { Snapshot loadSnapshot(const char *path); }
using namespace mote;

int main(int argc,char **argv) { @autoreleasepool { try {
    check(argc==2,"Pass a Mote snapshot");
    auto source=loadSnapshot(argv[1]);
    configureRender(source,resolvedOptions(@"render",@{@"hit_order":@"stable"}));
    auto &s=source.settings;
    double scale=std::min(1.,640./std::max(s.width,s.height));
    s.width=std::max(1u,uint(std::round(s.width*scale)));
    s.height=std::max(1u,uint(std::round(s.height*scale)));
    MetalCache cache("src");
    using Clock=std::chrono::steady_clock;
    auto elapsed=[](Clock::time_point time) {
        return std::chrono::duration<double,std::milli>(Clock::now()-time).count();
    };
    auto start=Clock::now();
    auto active=cache.create(source);
    check(active->pass(2),"Warmup failed");
    active->read();
    printf("Entry %u x %u, 2 spp %.3f ms\n",s.width,s.height,elapsed(start));
    std::vector<double> wall[2],gpu[2];
    for (int i=0;i<9;++i) { @autoreleasepool {
        s.camera.shiftX=float(i-4)*.015f;
        Pixels pixels[2];
        GeometryFilm hits[2];
        for (int j=0;j<2;++j) { @autoreleasepool {
            int reuse=(i+j)%2;
            auto started=Clock::now();
            if (reuse) check(active->restartCamera(s.camera),"Camera-dependent setup needs a fresh render");
            else active=cache.create(source);
            check(active->pass(2),"Motion pass failed");
            pixels[reuse]=active->read();
            wall[reuse].push_back(elapsed(started));
            auto stats=active->gpuStats();
            check(stats.reused && stats.beautyCommands==1,"Expected one command and a warm cache");
            gpu[reuse].push_back(stats.beautyMs);
            if (i%4==0) hits[reuse]=active->readGeometry();
        }}
        for (size_t p=0;p<pixels[0].size();++p)
            check(length(pixels[0][p]-pixels[1][p])==0,"Pose changed linear colour");
        if (!hits[0].empty())
            check(!memcmp(hits[0].data(),hits[1].data(),hits[0].size()*sizeof(GeometrySample)),"Pose changed picking");
    }}
    auto median=[](auto &v){std::sort(v.begin(),v.end());return v[v.size()/2];};
    for (int i:{0,1})
        printf("%s median 2 spp %.3f ms Metal %.3f ms\n",i?"Reset":"Recreate",median(wall[i]),median(gpu[i]));
    puts("All 9 linear poses and 3 pinhole passes match PASS");
    return 0;
} catch (const std::exception &e) { fprintf(stderr,"%s\n",e.what()); return 1; } } }
