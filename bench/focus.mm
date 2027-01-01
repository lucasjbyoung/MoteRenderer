// Standalone compute experiment. Run from the project root via focus.py.
#include "../src/metal.h"
#include "focus.h"
#include "focus_reference.h"
#include <iostream>
#include <dispatch/dispatch.h>

using namespace mote;
static_assert(sizeof(Trial)==28 && sizeof(Photon)==16 && Cells==Lanes*4);
static_assert(Photons*uint64_t(62000)<UINT32_MAX);

static void printFilm(const float *image,uint count) {
    for (uint i=0;i<count;++i) {
        check(std::isfinite(image[i]) && image[i]>=0,"Invalid radiance");
        printf(" %.9g",image[i]);
    }
    puts("");
    fflush(stdout);
}

// Compare the unsorted, full photon list to the actual GPU counting sort
// and gather, outside the timed runs. Check tickets even for culled paths.
static void verify(const Photon *paths,const Photon *sorted,const uint *starts,
                   const float *image,float radius,uint batch) {
    std::vector<bool> seen(batch);
    check(starts[0]==0,"First bin");
    for (uint i=1;i<=Outside;++i)
        check(starts[i-1]<=starts[i] && starts[i]<=batch,"Invalid bin offset");
    for (uint i=0;i<batch;++i) {
        auto &p=paths[i];
        check(p.power<=62000 && std::isfinite(p.x) && std::isfinite(p.y),"Invalid photon");
        uint cell=Outside;
        if (p.power && std::abs(p.x)<.064f && std::abs(p.y)<.064f) {
            int x=16+int(std::floor(p.x*250.f)),y=16+int(std::floor(p.y*250.f));
            check(x>=0 && y>=0 && x<32 && y<32,"Invalid photon coordinates");
            cell=uint(y)*Bins+uint(x);
        }
        uint index=starts[cell]+p.ticket;
        check(index<(cell==Outside?batch:starts[cell+1]) && !seen[index] &&
              !memcmp(&p,sorted+index,sizeof(p)),"Dropped or duplicated photon");
        seen[index]=true;
    }
    for (uint pixel=0;pixel<Pixels;++pixel) {
        float x=(int(pixel%Side)-16)*.0025f,y=(int(pixel/Side)-16)*.0025f;
        uint64_t sum=0,ambiguous=0;
        for (uint i=0;i<batch;++i) {
            auto &p=paths[i];
            float dx=p.x-x,dy=p.y-y,d2=dx*dx+dy*dy;
            if (d2<radius*radius) sum+=p.power;
            // Allow one rounding in the final squared distance on Metal.
            if (std::abs(d2-radius*radius)<=2*FLT_EPSILON*radius*radius) ambiguous+=p.power;
        }
        double scale=4*.05*.05*.45*.45/4*.75/(M_PI*radius*radius*batch*PowerScale);
        check(std::abs(image[pixel]-sum*scale)<=scale*(ambiguous+sum*1e-6),
              "Indexed and brute-force disks disagree");
    }
}

// Test the actual scrambled GPU points before timing. Distribute four
// high bits over the four coordinates in all 35 ways, including zeros.
static void checkEmission(Device &device,id<MTLBuffer> film) {
    auto pipeline=device.pipeline(@"emissionCells");
    auto cmd=[device.queue commandBuffer];
    auto enc=[cmd computeCommandEncoder];
    [enc setComputePipelineState:pipeline];
    [enc setBuffer:film offset:0 atIndex:0];
    [enc dispatchThreadgroups:MTLSizeMake(8,1,1) threadsPerThreadgroup:MTLSizeMake(32,1,1)];
    [enc endEncoding];
    finish(cmd);
    static_assert(8*32*4*sizeof(uint)<=Pixels*sizeof(float));
    auto cells=static_cast<const uint *>(film.contents);
    for (uint start=0;start<256;start+=32)
        for (uint x=0;x<=4;++x) for (uint y=0;y<=4-x;++y) for (uint z=0;z<=4-x-y;++z) {
            uint bits[]={x,y,z,4-x-y-z},counts[16]={};
            for (uint i=start;i<start+32;++i) {
                uint bin=0;
                for (uint j=0;j<4;++j)
                    bin=(bin<<bits[j])|(cells[4*i+j]>>(4-bits[j]));
                check(bin<16 && ++counts[bin]<=2,"Unbalanced emission sample");
            }
        }
}

static void measure(uint batch) {
    Device device(@[@"src/trace.h",@"src/geometry.h",@"src/transport.h",
                    @"bench/focus.h",@"bench/focus.metal"],@".");
    auto camera=device.pipeline(@"cameraPaths"),clear=device.pipeline(@"clearBins");
    auto emit=device.pipeline(@"emitPaths"),prefix=device.pipeline(@"prefixBins");
    auto sort=device.pipeline(@"sortBins"),merge=device.pipeline(@"mergeDisk");
    auto film=device.allocate(Pixels*sizeof(float));
    checkEmission(device,film);
    // One pool for the paired comparison. Camera paths only touch film.
    auto counts=device.allocate((Cells+1)*sizeof(uint));
    auto paths=device.allocate(batch*sizeof(Photon));
    auto sorted=device.allocate(paths.length);
    size_t bytes=film.length+counts.length+paths.length+sorted.length;
    check(bytes<=4*1024*1024,"Exceeded 4 MiB buffer cap");
    uint method,seed,blocks,radiusUM;
    int lightMM;
    while (std::cin>>method>>seed>>blocks>>lightMM>>radiusUM) @autoreleasepool {
        check(method<=CellNet && lightMM>=-40 && lightMM<=40 && (method!=Mirror || !lightMM) &&
              blocks>=(method==CellNet?16u:1u) && blocks<=(method==Merge?256u:4096u) &&
              (method==Merge?(radiusUM>=500 && radiusUM<=12500):!radiusUM),"Invalid trial");
        auto start=Time::now();
        Trial q={method,seed,blocks,0,lightMM*.001f,0,batch};
        auto cmd=[device.queue commandBuffer];
        auto encode=[&](Pipeline pipeline,uint groups,uint lanes) {
            auto enc=[cmd computeCommandEncoder];
            check(enc && lanes<=pipeline.maxTotalThreadsPerThreadgroup,"Invalid dispatch");
            [enc setComputePipelineState:pipeline];
            [enc setBytes:&q length:sizeof(q) atIndex:0];
            [enc setBuffer:film offset:0 atIndex:1];
            if (method==Merge) {
                [enc setBuffer:counts offset:0 atIndex:2];
                [enc setBuffer:paths offset:0 atIndex:3];
                [enc setBuffer:sorted offset:0 atIndex:4];
            }
            [enc dispatchThreadgroups:MTLSizeMake(groups,1,1) threadsPerThreadgroup:MTLSizeMake(lanes,1,1)];
            [enc endEncoding];
        };
        if (method==Merge) {
            for (q.pass=0;q.pass<blocks;++q.pass) {
                q.radius=radiusUM*1e-6f*std::pow(q.pass+1.,-1./6);
                encode(clear,Cells/Lanes,Lanes);
                encode(emit,batch/Lanes,Lanes);
                encode(prefix,1,Lanes);
                encode(sort,batch/Lanes,Lanes);
                encode(merge,Pixels,Lanes);
            }
        } else encode(camera,method==Mirror?1024:Pixels,Lanes);
        double gpu=finish(cmd),wall=ms(start);
        auto image=static_cast<const float *>(film.contents);
        if (method==Merge && blocks==1)
            verify((Photon *)paths.contents,(Photon *)sorted.contents,(uint *)counts.contents,image,q.radius,batch);
        printf("%.9g %.9g %zu %.9g %u",gpu,wall,bytes,q.radius,
               method==Merge?((uint *)counts.contents)[Outside]:0);
        printFilm(image,method==Mirror?1024:Pixels);
    }
}

int main(int argc,char **argv) {
    @autoreleasepool {
        try {
            if (argc==2 && !strcmp(argv[1],"reference")) {
                int mm,steps,factor;
                while (std::cin>>mm>>steps>>factor) {
                    check(mm>=-40 && mm<=40 && steps>=1024 && steps<=262144 &&
                          factor>=1 && factor<=4,"Invalid reference");
                    int n=Side*factor;
                    std::vector<double> reference(n*n);
                    double *out=reference.data();
                    dispatch_apply(n*n,dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0),^(size_t i){
                        double x=((i%n+.5)/factor-Side*.5)*.0025;
                        double y=((i/n+.5)/factor-Side*.5)*.0025;
                        out[i]=reference::focus(x,y,.001*mm,steps);
                    });
                    for (double value:reference) printf(" %.14g",value);
                    puts("");
                    fflush(stdout);
                }
            } else if (argc==1 || (argc==2 && !strcmp(argv[1],"65536"))) measure(Photons);
            else if (argc==2 && !strcmp(argv[1],"32768")) measure(32768);
            else if (argc==2 && !strcmp(argv[1],"16384")) measure(16384);
            else return 2;
        } catch (const std::exception &e) {
            fprintf(stderr,"%s\n",e.what());
            return 1;
        }
    }
}
