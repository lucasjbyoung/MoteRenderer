#pragma once
#import <Metal/Metal.h>
#import <Foundation/Foundation.h>
#include "scene.h"
#include <cstdio>
#include <chrono>

namespace mote {
using AS=id<MTLAccelerationStructure>;
using Buffer=id<MTLBuffer>;
using Command=id<MTLCommandBuffer>;
using Encoder=id<MTLComputeCommandEncoder>;
using Pipeline=id<MTLComputePipelineState>;
using Time=std::chrono::steady_clock;
inline double ms(Time::time_point start) {
    return std::chrono::duration<double,std::milli>(Time::now()-start).count();
}
inline double finish(Command cmd) {
    check(cmd!=nil,"Command allocation");
    [cmd commit];
    [cmd waitUntilCompleted];
    check(cmd.status==MTLCommandBufferStatusCompleted,cmd.error ? cmd.error.localizedDescription.UTF8String:"Metal command failed");
    return 1000*(cmd.GPUEndTime-cmd.GPUStartTime);
}
struct Device {
    id<MTLDevice> gpu;
    id<MTLCommandQueue> queue;
    id<MTLLibrary> library=nil;
    Device() {
        gpu=MTLCreateSystemDefaultDevice();
        check(gpu && gpu.supportsRaytracing,"Metal ray tracing unavailable, choose the CPU backend");
        queue=[gpu newCommandQueue];
        check(queue!=nil,"No command queue");
        printf("Metal RT device=%s workingSet=%llu\n",gpu.name.UTF8String,(unsigned long long)gpu.recommendedMaxWorkingSetSize);
    }
    explicit Device(NSArray<NSString*> *files,NSString *base=@"src"):Device() {
        library=compile(files,base);
    }
    id<MTLLibrary> compile(NSArray<NSString*> *files,NSString *base,bool layered=false) const {
        NSError *err=nil;
        auto source=[NSMutableString string];
        if (layered) [source appendString:@"#define MOTE_PBR 1\n"];
        for (NSString *file in files) {
            auto path=[base stringByAppendingPathComponent:file];
            auto part=[NSString stringWithContentsOfFile:path encoding:NSUTF8StringEncoding error:&err];
            check(part!=nil,err ? err.localizedDescription.UTF8String:"Missing shader");
            [source appendFormat:@"%@\n",part];
        }
        auto options=[MTLCompileOptions new];
        options.mathMode=MTLMathModeSafe;
        auto compiled=[gpu newLibraryWithSource:source options:options error:&err];
        if (!compiled) throw std::runtime_error(err.localizedDescription.UTF8String);
        return compiled;
    }
    Pipeline pipeline(NSString *name,id<MTLLibrary> source=nil,int specialization=-1) const {
        NSError *err=nil;
        id<MTLFunction> fn;
        if (specialization>=0) {
            auto options=[MTLFunctionConstantValues new];
            bool procedural=(specialization&1)!=0,aniso=(specialization&2)!=0;
            [options setConstantValue:&procedural type:MTLDataTypeBool atIndex:0];
            [options setConstantValue:&aniso type:MTLDataTypeBool atIndex:1];
            bool glass=(specialization&4)!=0;
            [options setConstantValue:&glass type:MTLDataTypeBool atIndex:2];
            bool stable=(specialization&8)!=0;
            [options setConstantValue:&stable type:MTLDataTypeBool atIndex:3];
            bool analytic=(specialization&16)!=0;
            [options setConstantValue:&analytic type:MTLDataTypeBool atIndex:4];
            bool strands=(specialization&32)!=0;
            [options setConstantValue:&strands type:MTLDataTypeBool atIndex:5];
            bool hair=(specialization&64)!=0;
            [options setConstantValue:&hair type:MTLDataTypeBool atIndex:6];
            bool bounded=(specialization&128)!=0;
            [options setConstantValue:&bounded type:MTLDataTypeBool atIndex:7];
            bool rgb=(specialization&256)!=0;
            [options setConstantValue:&rgb type:MTLDataTypeBool atIndex:8];
            bool grid=(specialization&512)!=0;
            [options setConstantValue:&grid type:MTLDataTypeBool atIndex:9];
            bool sparse=(specialization&1024)!=0;
            [options setConstantValue:&sparse type:MTLDataTypeBool atIndex:10];
            bool rotated=(specialization&2048)!=0;
            [options setConstantValue:&rotated type:MTLDataTypeBool atIndex:11];
            bool hull=(specialization&8192)!=0;
            [options setConstantValue:&hull type:MTLDataTypeBool atIndex:13];
            bool paired=(specialization&16384)!=0;
            [options setConstantValue:&paired type:MTLDataTypeBool atIndex:14];
            bool dual=(specialization&32768)!=0;
            [options setConstantValue:&dual type:MTLDataTypeBool atIndex:15];
            bool thermal=(specialization&4096)!=0;
            [options setConstantValue:&thermal type:MTLDataTypeBool atIndex:12];
            bool facets=(specialization&65536)!=0;
            [options setConstantValue:&facets type:MTLDataTypeBool atIndex:16];
            bool nested=(specialization&131072)!=0;
            [options setConstantValue:&nested type:MTLDataTypeBool atIndex:17];
            fn=[(source ?: library) newFunctionWithName:name constantValues:options error:&err];
        } else fn=[(source ?: library) newFunctionWithName:name];
        if (!fn) throw std::runtime_error(err?err.localizedDescription.UTF8String:"Missing compute kernel");
        auto p=[gpu newComputePipelineStateWithFunction:fn error:&err];
        if (!p) throw std::runtime_error(err.localizedDescription.UTF8String);
        return p;
    }
    Buffer allocate(size_t bytes) const {
        check(bytes && bytes<=gpu.maxBufferLength,"Invalid buffer length");
        auto buf=[gpu newBufferWithLength:bytes options:MTLResourceStorageModeShared];
        check(buf!=nil,"Shared buffer allocation");
        return buf;
    }
    template<class T> Buffer upload(const std::vector<T> &v) const {
        auto buf=allocate(v.size()*sizeof(T));
        memcpy(buf.contents,v.data(),buf.length);
        return buf;
    }
};
inline void dispatch(Encoder enc,Pipeline pipe,size_t n) {
    check(enc!=nil,"Compute encoder allocation");
    [enc setComputePipelineState:pipe];
    [enc dispatchThreads:MTLSizeMake(n,1,1) threadsPerThreadgroup:MTLSizeMake(pipe.threadExecutionWidth,1,1)];
    [enc endEncoding];
}
struct Acceleration {
    NSMutableArray<id<MTLAccelerationStructure>> *bottom;
    AS top;
    Buffer vertices,indices;
    size_t scratchPeak=0, storage=0, meshStorage=0;
    double gpuMs=0,wallMs=0;
    uint commands=0;
    struct Build {
        AS result;
        MTLAccelerationStructureDescriptor *descriptor;
        size_t offset;
    };
    // Zero starts a new batch. A single large mesh keeps its original
    // working space. Every job reserves at least one byte.
    static constexpr size_t scratchOffset(size_t count,size_t used,size_t next) {
        constexpr size_t budget=8*1024*1024,alignment=256;
        if (!count || count>=32 || used>=budget) return 0;
        size_t offset=(used+alignment-1)/alignment*alignment;
        return next<=budget-offset?offset:0;
    }
    // Builds within one encoder may overlap. Give each a disjoint scratch
    // range and wait for the whole group before reusing any storage.
    void submit(const Device &d,const std::vector<Build> &group,size_t bytes) { @autoreleasepool {
        auto scratch=[d.gpu newBufferWithLength:bytes options:MTLResourceStorageModePrivate];
        check(scratch!=nil,"AS scratch allocation");
        auto cmd=[d.queue commandBuffer];
        auto encoder=[cmd accelerationStructureCommandEncoder];
        check(encoder!=nil,"AS encoder allocation");
        for (const auto &job:group)
            [encoder buildAccelerationStructure:job.result descriptor:job.descriptor
                                  scratchBuffer:scratch scratchBufferOffset:job.offset];
        [encoder endEncoding];
        scratchPeak=std::max<size_t>(scratchPeak,scratch.allocatedSize);
        gpuMs+=finish(cmd);
        ++commands;
    }}
    AS allocate(const Device &d,NSUInteger bytes) {
        auto result=[d.gpu newAccelerationStructureWithSize:bytes];
        check(result!=nil,"AS allocation");
        storage+=result.allocatedSize;
        return result;
    }
    void buildMeshes(const Device &d,const Geometry& g) {
        vertices=d.upload(g.vertices);
        indices=d.upload(g.indices);
        bottom=[NSMutableArray array];
        std::vector<Build> group;
        size_t bytes=0;
        for (auto m:g.meshes) { @autoreleasepool {
            auto tri=[MTLAccelerationStructureTriangleGeometryDescriptor descriptor];
            tri.vertexBuffer=vertices;
            tri.vertexBufferOffset=m.firstVertex*sizeof(float3);
            tri.vertexStride=sizeof(float3);
            tri.vertexFormat=MTLAttributeFormatFloat3;
            tri.indexBuffer=indices;
            tri.indexType=MTLIndexTypeUInt32;
            tri.indexBufferOffset=m.index*sizeof(uint);
            tri.triangleCount=m.triangles;
            tri.opaque=YES;
            auto mesh=[MTLPrimitiveAccelerationStructureDescriptor descriptor];
            if (m.shape) {
                auto bounds=[MTLAccelerationStructureBoundingBoxGeometryDescriptor descriptor];
                if (m.shape==LinearStrands) {
                    std::vector<float> boxes;
                    boxes.reserve(2ull*m.count);
                    for (uint j=0;j<m.count;j+=3) {
                        const auto *p=g.vertices.data()+m.firstVertex+j;
                        auto lo=simd_min(p[0]-p[2].x,p[1]-p[2].y);
                        auto hi=simd_max(p[0]+p[2].x,p[1]+p[2].y);
                        for (uint k=0;k<3;++k) boxes.push_back(std::nextafter(lo[k],-INFINITY));
                        for (uint k=0;k<3;++k) boxes.push_back(std::nextafter(hi[k],INFINITY));
                    }
                    bounds.boundingBoxBuffer=d.upload(boxes);
                    bounds.boundingBoxCount=m.count/3;
                } else {
                    float dz=m.shape==UnitSphere?1.f:1.e-5f;
                    bounds.boundingBoxBuffer=d.upload(std::vector<float>{-1,-1,-dz,1,1,dz});
                    bounds.boundingBoxCount=1;
                }
                bounds.boundingBoxStride=6*sizeof(float);
                mesh.geometryDescriptors=@[bounds];
            } else mesh.geometryDescriptors=@[tri];
            auto sizes=[d.gpu accelerationStructureSizesWithDescriptor:mesh];
            size_t required=std::max<NSUInteger>(1,sizes.buildScratchBufferSize);
            check(required<=d.gpu.maxBufferLength,"Mesh scratch buffer too large");
            size_t offset=scratchOffset(group.size(),bytes,required);
            if (!offset && !group.empty()) {
                submit(d,group,bytes);
                group.clear();
            }
            auto result=allocate(d,sizes.accelerationStructureSize);
            [bottom addObject:result];
            group.push_back({result,mesh,offset});
            bytes=offset+required;
        }}
        submit(d,group,bytes);
    }
    // The caller compares all vertex data, indices and mesh ranges before
    // passing a prior build. An older renderer may still use its original top.
    Acceleration(const Device &d,const Geometry& g,const Acceleration *prior=nullptr) {
        auto start=Time::now();
        g.validate();
        if (prior) {
            vertices=prior->vertices;
            indices=prior->indices;
            bottom=prior->bottom;
            storage=prior->meshStorage;
        } else buildMeshes(d,g);
        meshStorage=storage;
        // Every referenced mesh is complete before the instance build.
        std::vector<MTLAccelerationStructureUserIDInstanceDescriptor> instances;
        instances.reserve(g.instances.size());
        for (auto a:g.instances) {
            MTLAccelerationStructureUserIDInstanceDescriptor entry{};
            auto m=g.meshes[a.mesh];
            entry.userID=m.shape==LinearStrands?LinearStrands+m.firstVertex:m.shape;
            float3 cols[]={a.x,a.y,a.z,a.p};
            for (int j=0;j<4;++j) {
                auto v=cols[j];
                entry.transformationMatrix.columns[j]=MTLPackedFloat3(v.x,v.y,v.z);
            }
            entry.mask=a.mask;
            entry.accelerationStructureIndex=a.mesh;
            instances.push_back(entry);
        }
        auto scene=[MTLInstanceAccelerationStructureDescriptor descriptor];
        scene.instanceDescriptorType=MTLAccelerationStructureInstanceDescriptorTypeUserID;
        scene.instanceDescriptorStride=sizeof(MTLAccelerationStructureUserIDInstanceDescriptor);
        scene.instancedAccelerationStructures=bottom;
        scene.instanceDescriptorBuffer=d.upload(instances);
        scene.instanceCount=instances.size();
        auto sizes=[d.gpu accelerationStructureSizesWithDescriptor:scene];
        check(sizes.buildScratchBufferSize<=d.gpu.maxBufferLength,"Instance scratch buffer too large");
        top=allocate(d,sizes.accelerationStructureSize);
        submit(d,{{top,scene,0}},std::max<NSUInteger>(1,sizes.buildScratchBufferSize));
        wallMs=ms(start);
        printf("AS meshes=%zu instances=%zu build wall=%.3f ms commands=%.3f ms AS=%zu scratchMax=%zu input=%zu deviceNow=%zu bytes submissions=%u\n",
               g.meshes.size(),instances.size(),wallMs,gpuMs,storage,scratchPeak,
               size_t(vertices.allocatedSize+indices.allocatedSize+scene.instanceDescriptorBuffer.allocatedSize),
               size_t(d.gpu.currentAllocatedSize),commands);
    }
    void bind(Encoder enc,uint slot) const {
        [enc setAccelerationStructure:top atBufferIndex:slot];
        for (AS child in bottom) [enc useResource:child usage:MTLResourceUsageRead];
    }
};
}
