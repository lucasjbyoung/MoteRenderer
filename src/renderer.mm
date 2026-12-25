#include "renderer.h"
#include "metal.h"
namespace mote {
namespace {
bool equal(float3 a,float3 b) { return a.x==b.x && a.y==b.y && a.z==b.z; }
bool sameGeometry(const Geometry &a,const Geometry &b) {
    if (a.indices!=b.indices || a.meshes.size()!=b.meshes.size() ||
        a.instances.size()!=b.instances.size() || a.vertices.size()!=b.vertices.size()) return false;
    for (size_t i=0;i<a.meshes.size();i++) {
        auto x=a.meshes[i],y=b.meshes[i];
        if (x.firstVertex!=y.firstVertex || x.count!=y.count || x.index!=y.index || x.triangles!=y.triangles)
            return false;
    }
    for (size_t i=0;i<a.instances.size();i++) {
        auto x=a.instances[i],y=b.instances[i];
        if (x.mesh!=y.mesh || x.mask!=y.mask || !equal(x.x,y.x) || !equal(x.y,y.y) ||
            !equal(x.z,y.z) || !equal(x.p,y.p)) return false;
    }
    for (size_t i=0;i<a.vertices.size();i++) if (!equal(a.vertices[i],b.vertices[i])) return false;
    return true;
}
struct StaticGeometry {
    const Geometry source;
    Acceleration accel;
    Buffer meshes;
    StaticGeometry(const Device &device,const Geometry &g):source(g),accel(device,g),meshes(device.upload(g.meshes)) {}
};
}
struct MetalCache::Impl {
    NSString *base;
    Device device;
#ifdef MOTE_PBR
    id<MTLLibrary> layeredLibrary=nil;
    Pipeline layeredMeasured[16]={};
    Pipeline displacement=nil;
    void loadLayered() {
        if (!layeredLibrary) {
            NSString *model=[[NSFileManager defaultManager] fileExistsAtPath:[base stringByAppendingPathComponent:@"pbr.metal"]]
                              ?@"pbr.metal":@"../build/pbr/pbr.metal";
            layeredLibrary=device.compile(@[@"trace.h",@"geometry.h",@"transport.h",@"surface_types.h",@"program.h",
                        @"tables.h",@"shading.h",@"path.h",@"integrate.h",model,@"moments.h",@"path.metal"],base,true);
        }
    }
    double displace(const Displacement &d,const TextureAtlas &atlas,const std::vector<DetailPoint> &points,
                  std::vector<float3> &out) { @autoreleasepool {
        loadLayered();
        if (!displacement) displacement=device.pipeline(@"displaceMesh",layeredLibrary,1);
        auto input=device.upload(points);
        auto upload=[&](const auto &v){return v.empty()?input:device.upload(v);};
        auto output=device.allocate(out.size()*sizeof(float3));
        memset(output.contents,0xff,output.length);
        auto cmd=[device.queue commandBuffer];
        auto enc=[cmd computeCommandEncoder];
        [enc setBuffer:input offset:0 atIndex:0];
        [enc setBuffer:device.upload(d.code) offset:0 atIndex:1];
        [enc setBuffer:upload(atlas.images) offset:0 atIndex:2];
        [enc setBuffer:upload(atlas.offsets) offset:0 atIndex:3];
        [enc setBuffer:upload(atlas.pixels) offset:0 atIndex:4];
        [enc setBuffer:output offset:0 atIndex:5];
        dispatch(enc,displacement,points.size());
        double ms=finish(cmd);
        memcpy(out.data(),output.contents,output.length);
        printf("Metal displacement corners=%zu GPU=%.3f ms\n",points.size(),ms);
        return ms;
    }}
    Pipeline layers(uint variant) {
        loadLayered();
        auto &pipe=layeredMeasured[variant];
        if (!pipe) pipe=device.pipeline(@"integrateMeasured",layeredLibrary,int(variant));
        return pipe;
    }
#endif
    Pipeline basic[2]={},measuredPipeline[8]={},compactPipeline=nil,geometryPipeline[2]={};
    std::shared_ptr<StaticGeometry> current;
    explicit Impl(const char *dir):
        base([NSString stringWithUTF8String:dir]),
        device(@[@"trace.h",@"geometry.h",@"transport.h",@"surface_types.h",@"tables.h",@"shading.h",
                 @"path.h",@"integrate.h",@"moments.h",@"path.metal"],base) {}
    std::shared_ptr<StaticGeometry> acquire(const Geometry &g,bool &reused) {
        reused=current && sameGeometry(current->source,g);
        if (!reused)
            current=std::make_shared<StaticGeometry>(device,g);
        else puts("Metal reused static geometry and acceleration structures");
        return current;
    }
};

class MetalRenderer final:public Renderer {
    std::shared_ptr<MetalCache::Impl> context;
    std::shared_ptr<StaticGeometry> geometry;
    Buffer objects,materials,previous,next,lights;
    Buffer program=nil;
    uint variant=0;
    Buffer slots,corners,images,offsets,texels,skyBuffer;
    Buffer current,updated,activeCount,activePixels;
    bool extended() const { return program || !attributes.corners.empty() || !sky.empty() || scene.policy.ceiling; }
    void bind(Encoder enc,const Settings &s,Buffer output) {
        auto &accel=geometry->accel;
        accel.bind(enc,0);
        [enc setBytes:&s length:sizeof(s) atIndex:1];
        Buffer args[]={accel.vertices,accel.indices,geometry->meshes,objects,materials,previous,output,lights};
        [enc setBytes:&distribution length:sizeof(distribution) atIndex:10];
        for (int i=0;i<8;i++) [enc setBuffer:args[i] offset:0 atIndex:i+2];
        if (output==next && extended()) {
            if (scene.policy.ceiling) {
                [enc setBytes:&scene.policy length:sizeof(scene.policy) atIndex:17];
                [enc setBuffer:current offset:0 atIndex:18];
                [enc setBuffer:updated offset:0 atIndex:19];
                [enc setBuffer:activeCount offset:0 atIndex:20];
                [enc setBuffer:activePixels offset:0 atIndex:21];
            }
            if (program) [enc setBuffer:program offset:0 atIndex:22];
            Buffer surface[]={slots,corners,images,offsets,texels,skyBuffer};
            for (int i=0;i<6;++i) [enc setBuffer:surface[i] offset:0 atIndex:11+i];
        }
    }
    void geometryPass(GeometryFilm &out) override { @autoreleasepool {
        auto &pipe=context->geometryPipeline[scene.stableHits];
        if (!pipe) pipe=context->device.pipeline(@"geometryAovs",nil,scene.stableHits?8:0);
        Buffer output=context->device.allocate(size*sizeof(GeometrySample));
        auto cmd=[context->device.queue commandBuffer];
        auto enc=[cmd computeCommandEncoder];
        bind(enc,scene.settings,output);
        dispatch(enc,pipe,size);
        double gpu=finish(cmd);
        ++gpuProfile.geometryCommands;
        gpuProfile.geometryMs+=gpu;
        memcpy(out.data(),output.contents,output.length);
        printf("Mote Metal geometry pixels=%zu bytes=%lu command=%.3f ms\n",size,output.length,gpu);
    }}
    bool run(Settings s) override { @autoreleasepool {
        auto cmd=[context->device.queue commandBuffer];
        // One submitting thread waits for completion before reusing the queue.
        // The separate encoders use Metal's tracked buffer dependencies.
        if (compactPolicy(scene.policy,s.width,s.height) && s.first>=scene.policy.minimum) {
            if (!context->compactPipeline) context->compactPipeline=context->device.pipeline(@"compactSamples");
            *static_cast<uint*>(activeCount.contents)=0;
            auto compact=[cmd computeCommandEncoder];
            Buffer fields[]={previous,next,current,updated,activeCount,activePixels};
            for (int i=0;i<6;++i) [compact setBuffer:fields[i] offset:0 atIndex:i];
            dispatch(compact,context->compactPipeline,size);
        }
        auto enc=[cmd computeCommandEncoder];
        bind(enc,s,next);
        Pipeline pipe;
#ifdef MOTE_PBR
        if (program) pipe=context->layers(variant);
        else
#endif
        if (scene.policy.ceiling) {
            // Only the layered library uses bit zero (procedural noise).
            auto &cached=context->measuredPipeline[variant>>1];
            if (!cached) cached=context->device.pipeline(@"integrateMeasured",context->device.library,int(variant));
            pipe=cached;
        } else {
            check(!extended(),"Mapped Metal scenes require sample tracking");
            auto &cached=context->basic[scene.stableHits];
            if (!cached) cached=context->device.pipeline(@"integrate",nil,scene.stableHits?8:0);
            pipe=cached;
        }
        dispatch(enc,pipe,size);
        double gpu=finish(cmd);
        if (scene.policy.ceiling) {
            const auto *records=static_cast<const Moment *>(updated.contents);
            for (size_t i=0;i<size;i++) {
                const auto &r=records[i];
                if (!r.target || r.target>scene.policy.ceiling || r.count!=std::min(r.target,s.first+s.count)) {
                    fprintf(stderr,"Mote Metal incomplete pixel=%zu samples=[%u,%u) count=%u target=%u "
                                   "ceiling=%u variant=%u layered=%d\n",i,s.first,s.first+s.count,
                            r.count,r.target,scene.policy.ceiling,variant,program!=nil);
                    throw std::runtime_error("Incomplete Metal sampling batch");
                }
            }
        }
        ++gpuProfile.beautyCommands;
        gpuProfile.beautyMs+=gpu;
        printf("Mote Metal samples=[%u,%u) command=%.3f ms\n",s.first,s.first+s.count,gpu);
        return true;
    }}
    const float3 *front() const override { return (const float3*)previous.contents; }
    const Moment *moments() const override { return (const Moment*)current.contents; }
    void publish() override {
        auto tmp=previous; previous=next; next=tmp;
        if (scene.policy.ceiling) { tmp=current; current=updated; updated=tmp; }
    }
public:
    MetalRenderer(Snapshot s,std::shared_ptr<MetalCache::Impl> c,double displacementMs,uint displacementCommands):
        Renderer(std::move(s)),context(std::move(c)),geometry(context->acquire(scene.geometry,gpuProfile.reused)),
        objects(context->device.upload(scene.geometry.instances)),materials(context->device.upload(scene.materials)),
        previous(context->device.allocate(size*sizeof(float3))),next(context->device.allocate(size*sizeof(float3))),
        lights(scene.lights.empty()?objects:context->device.upload(scene.lights)) {
        const auto &atlas=scene.surfaces.atlas;
        if (scene.stableHits) {
            variant|=8;
            puts("Mote Metal stable hit order");
        }
        gpuProfile.accelerationBytes=geometry->accel.storage;
        if (!gpuProfile.reused) {
            gpuProfile.accelerationMs=geometry->accel.gpuMs;
            gpuProfile.scratchBytes=geometry->accel.scratchPeak;
        }
        gpuProfile.displacementMs=displacementMs;
        gpuProfile.displacementCommands=displacementCommands;
        gpuProfile.textureBytes=atlas.pixels.size()*sizeof(float3);
        auto upload=[&](const auto &v) { return v.empty()?objects:context->device.upload(v); };
        if (scene.policy.ceiling) {
            current=context->device.allocate(size*sizeof(Moment));
            updated=context->device.allocate(size*sizeof(Moment));
            bool pack=compactPolicy(scene.policy,scene.settings.width,scene.settings.height);
            activeCount=pack?context->device.allocate(sizeof(uint)):objects;
            activePixels=pack?context->device.allocate(size*sizeof(uint)):objects;
            if (pack) printf("Metal adaptive work queue %zu pixels\n",size);
            printf("Metal sampling statistics buffers=%zu bytes\n",size_t(current.allocatedSize+updated.allocatedSize));
        }
        // Specialize both measured libraries from the immutable snapshot.
        // Normals alone must not pull the glass differential into the kernel.
        bool mips=false;
        for (const auto &image:atlas.images) {
            if (image.filter>=Anisotropic2) variant|=2;
            mips|=image.levels>1;
        }
        if (mips) for (const auto &mat:scene.materials)
            if (mat.kind==Dielectric) variant|=4;
#ifdef MOTE_PBR
        if (!scene.surfaces.program.empty()) {
            for (const auto &instruction:scene.surfaces.program)
                if (instruction.op>=Noise2D && instruction.op<=Worley3D) variant|=1;
            gpuProfile.layered=true;
            program=upload(scene.surfaces.program);
            printf("Mote layered specialization procedural=%u anisotropic=%u glass_footprints=%u\n",
                   variant&1,(variant>>1)&1,(variant>>2)&1);
            printf("Mote Metal OpenPBR instructions=%zu bytes=%lu\n",scene.surfaces.program.size(),program.length);
        }
#endif
        if (scene.policy.ceiling) {
            gpuProfile.specialization=int(variant);
            if (!program) printf("Mote mapped specialization anisotropic=%u glass_footprints=%u\n",
                                 (variant>>1)&1,(variant>>2)&1);
        }
        skyBuffer=upload(sky);
        slots=upload(attributes.slots);
        corners=upload(attributes.corners);
        images=upload(atlas.images);
        offsets=upload(atlas.offsets);
        texels=upload(atlas.pixels);
        if (!attributes.corners.empty())
            printf("Metal mapped corners=%zu images=%zu texels=%zu\n",attributes.corners.size(),atlas.images.size(),atlas.pixels.size());
        printf("Film buffers=%zu deviceNow=%zu bytes\n",size_t(previous.allocatedSize+next.allocatedSize),
               size_t(context->device.gpu.currentAllocatedSize));
    }
};
bool supportsMetalRT() { return MTLCreateSystemDefaultDevice().supportsRaytracing; }
MetalCache::MetalCache(const char *dir):impl(std::make_shared<Impl>(dir)) {}
std::unique_ptr<Renderer> MetalCache::create(Snapshot s) {
    double displacementMs=0;
    uint displacementCommands=0;
#ifdef MOTE_PBR
    realizeGeometry(s,[&](auto &...args){
        displacementMs+=impl->displace(args...);
        ++displacementCommands;
    });
#else
    realizeGeometry(s,cpuOffsets);
#endif
    // Keep all mapped, sky and layered scenes on the checked pipeline even
    // when the client doesn't request a separate statistics file.
    if (!s.policy.ceiling && (s.environment.width || !s.surfaces.program.empty() ||
                             !s.surfaces.meshes.empty() || !s.surfaces.mappings.empty()))
        s.policy={65536,1,0,0};
    return std::make_unique<MetalRenderer>(std::move(s),impl,displacementMs,displacementCommands);
}
std::unique_ptr<Renderer> metalRenderer(Snapshot s,const char *dir) {
    return MetalCache(dir).create(std::move(s));
}
}
