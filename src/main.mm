#include "output.h"
static void require(bool ok, const char *why) {
    if (!ok) { fprintf(stderr,"%s\n",why); exit(1); }
}
static_assert(sizeof(Scene)==208 && sizeof(Sphere)==48);
static Frame metalFrame(const Scene &scene) {
    auto device=MTLCreateSystemDefaultDevice();
    require(device!=nil,"No Metal device");
    printf("GPU=%s unified=%d rayTracing=%d recommendedWorkingSet=%llu\n",
           device.name.UTF8String,device.hasUnifiedMemory,device.supportsRaytracing,
           (unsigned long long)device.recommendedMaxWorkingSetSize);
    NSError *error=nil;
    NSMutableString *source=[NSMutableString string];
    for (NSString *path in @[@"src/trace.h",@"src/render.metal"]) {
        NSString *part=[NSString stringWithContentsOfFile:path encoding:NSUTF8StringEncoding error:&error];
        require(part!=nil,"Run from repository root");
        [source appendString:part];
    }
    auto opts=[MTLCompileOptions new];
    opts.mathMode=MTLMathModeSafe;
    auto lib=[device newLibraryWithSource:source options:opts error:&error];
    if (!lib) require(false,error.localizedDescription.UTF8String);
    auto queue=[device newCommandQueue];
    size_t count=scene.width*scene.height;
    auto buffer=[device newBufferWithLength:count*sizeof(float3) options:MTLResourceStorageModeShared];
    require(buffer && queue,"Metal allocation failed");
    printf("Film allocated=%zu deviceNow=%zu bytes\n",size_t(buffer.allocatedSize),size_t(device.currentAllocatedSize));
    auto out=(float3*)buffer.contents;
    for (NSString *name in @[@"probe",@"render"]) {
        bool probe=[name isEqualToString:@"probe"];
        auto kernel=[lib newFunctionWithName:name];
        require(kernel!=nil,"Missing kernel");
        auto pipeline=[device newComputePipelineStateWithFunction:kernel error:&error];
        if (!pipeline) require(false,error.localizedDescription.UTF8String);
        auto cmd=[queue commandBuffer];
        auto enc=[cmd computeCommandEncoder];
        [enc setComputePipelineState:pipeline];
        [enc setBytes:&scene length:sizeof(scene) atIndex:0];
        [enc setBuffer:buffer offset:0 atIndex:1];
        [enc dispatchThreads:MTLSizeMake(probe?1:count,1,1)
           threadsPerThreadgroup:MTLSizeMake(pipeline.threadExecutionWidth,1,1)];
        [enc endEncoding];
        [cmd commit];
        [cmd waitUntilCompleted];
        if (cmd.status!=MTLCommandBufferStatusCompleted)
            require(false,cmd.error.localizedDescription.UTF8String);
        if (probe) {
            require(length(out[0]-vec(3-scene.objects[0].radius,-1,1))<1e-5f,"Metal probe failed");
            puts("Metal hit/miss/Smith PASS");
        } else printf("GPU command %.6fs\n",cmd.GPUEndTime-cmd.GPUStartTime);
    }
    return Frame(out,out+count);
}

static double validate(const Frame &frame) {
    double total=0;
    for (auto p:frame) for (int c=0;c<3;c++) {
        require(std::isfinite(p[c]) && p[c]>=0,"Invalid radiance");
        total+=p[c];
    }
    double mean=total/(3*frame.size());
    printf("mean %.8f\n",mean);
    require(std::abs(mean-0.1472673)<0.0005,"Fixture mean drift");
    auto clay=frame[100*320+100], gold=frame[100*320+220];
    require(clay.x>3*clay.y && gold.x>gold.z && gold.y>gold.z && frame[0].x==0,
            "Fixture colors or framing changed");
    return mean;
}

int main(int argc, char **argv) { @autoreleasepool {
    const char *mode=argc==1?"--check":argv[1];
    bool cpu=strcmp(mode,"--metal")!=0, gpu=strcmp(mode,"--cpu")!=0;
    require(argc<=2 && (!cpu || !gpu || !strcmp(mode,"--check")),"usage: build/mote [--cpu|--metal|--check]");
    Scene s{};
    s.objects[0]={vec(-0.83f,0.8f,0),vec(0.78f,0.12f,0.055f),0.8f,0};
    s.objects[1]={vec(0.84f,0.69f,0.3f),vec(0.94f,0.62f,0.25f),0.69f,0.28f};
    s.objects[2]={vec(0,-60,0),vec(0.46f,0.53f,0.64f),60,0};
    s.eye=vec(0,1.52f,5);
    s.light=vec(-1,4,1.5f);
    s.radiance=vec(14);
    s.width=320; s.height=200; s.spp=64; s.seed=42;
    printf("%s %ux%u spp=%u seed=%u\n",NSProcessInfo.processInfo.operatingSystemVersionString.UTF8String,s.width,s.height,s.spp,s.seed);
    Frame ref,output;
    if (cpu) {
        auto start=Clock::now();
        ref.resize(s.width*s.height);
        for (uint i=0;i<ref.size();i++) ref[i]=pixel(s,i);
        printf("CPU %.6fs ",elapsed(start));
        validate(ref);
    }
    if (gpu) {
        auto start=Clock::now();
        output=metalFrame(s);
        printf("Metal incl setup %.6fs ",elapsed(start));
        validate(output);
    }
    if (gpu && cpu) {
        double err=0,energy=0;
        for (uint i=0;i<ref.size();i++) {
            float3 delta=ref[i]-output[i];
            err+=dot(delta,delta);
            energy+=dot(ref[i],ref[i]);
        }
        double relative=sqrt(err/energy);
        printf("linear RGB relative L2 %.8f\n",relative);
        require(relative<0.01,"CPU/Metal disagreement");
    }
    save(gpu?output:ref,s.width,s.height);
    return 0;
} }
