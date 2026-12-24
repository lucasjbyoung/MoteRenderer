#import "Bridge.h"
#include "renderer.h"
#include "output.h"
#include "import_model.h"

using namespace mote;

static void report(NSError **error,const std::exception &e) {
    if (error) *error=[NSError errorWithDomain:@"Mote" code:1 userInfo:
        @{NSLocalizedDescriptionKey:[NSString stringWithUTF8String:e.what()] ?: @"Renderer failed"}];
}

@implementation MRJob {
    std::atomic<bool> stopped;
    std::mutex guard;
    std::weak_ptr<Renderer> current;
}
- (instancetype)init {
    if ((self=[super init])) stopped=false;
    return self;
}
- (void)cancel {
    stopped=true;
    std::lock_guard lock(guard);
    if (auto renderer=current.lock()) renderer->cancel();
}
- (void)attach:(const std::shared_ptr<Renderer> &)renderer {
    std::lock_guard lock(guard);
    current=renderer;
    check(!stopped,"Cancelled");
}
- (bool)cancelled { return stopped.load(); }
@end

@implementation MRImage
- (instancetype)initWithRenderer:(Renderer &)renderer width:(uint)w height:(uint)h samples:(uint)n geometry:(bool)geometry reuse:(NSData *)existing {
    if ((self=[super init])) {
        _width=w; _height=h; _samples=n;
        auto film=renderer.read();
        NSMutableData *rgba=[NSMutableData dataWithLength:film.size()*sizeof(simd_float4)];
        auto dst=static_cast<simd_float4 *>(rgba.mutableBytes);
        for (auto p:film) {
            check(finite3(p) && simd_reduce_min(p)>=0,"Invalid radiance");
            *dst++=simd_make_float4(p,1);
        }
        _rgba=rgba;
        if (existing) _geometry=existing;
        else if (geometry) {
            auto g=renderer.readGeometry();
            static_assert(sizeof(GeometrySample)==32);
            _geometry=[NSData dataWithBytes:g.data() length:g.size()*sizeof(GeometrySample)];
        }
        _gpuMilliseconds=renderer.gpuStats().beautyMs;
    }
    return self;
}
- (BOOL)encodeAt:(NSString *)stem error:(NSError **)error {
    try {
        Frame pixels(_width*_height);
        auto src=static_cast<const simd_float4 *>(_rgba.bytes);
        for (auto &p:pixels) { p=src->xyz; ++src; }
        save(pixels,uint(_width),uint(_height),stem.fileSystemRepresentation);
        return YES;
    } catch (const std::exception &e) { report(error,e); return NO; }
}
@end

@implementation MRPose {
    Camera lens;
}
- (instancetype)initWithCamera:(Camera)value {
    if ((self=[super init])) lens=value;
    return self;
}
- (Camera)lens { return lens; }
- (NSDictionary *)camera { return cameraRecord(lens); }
@end

// The decoded snapshot is immutable while dragging. Move only a camera on
// the main thread. The serial worker copies the scene for its next Metal job.
@implementation MRViewport {
    std::unique_ptr<Snapshot> sceneData;
    // The following state belongs exclusively to the engine's serial queue.
    std::unique_ptr<Renderer> active;
    MRPose *last;
    uint published;
    NSData *picking;
}
- (instancetype)initWithScene:(NSDictionary *)scene settings:(NSDictionary *)settings error:(NSError **)error {
    try {
        if ((self=[super init])) {
            auto s=decodeSnapshot(scene);
            auto options=resolvedOptions(@"render",settings);
            options[@"noise_permille"]=@0;
            options[@"aovs"]=@"none";
            configureRender(s,options);
            auto &r=s.settings;
            double scale=std::min(1.,640./std::max(r.width,r.height));
            r.width=std::max(1u,uint(std::round(r.width*scale)));
            r.height=std::max(1u,uint(std::round(r.height*scale)));
            _initial=[[MRPose alloc] initWithCamera:r.camera];
            sceneData=std::make_unique<Snapshot>(std::move(s));
        }
        return self;
    } catch (const std::exception &e) { report(error,e); return nil; }
}
- (MRImage *)previewWith:(MetalCache *)cache pose:(MRPose *)pose samples:(uint)samples {
    if (pose!=last || samples<=published) {
        Snapshot s=*sceneData;
        s.settings.camera=[pose lens];
        active=cache->create(std::move(s));
        last=pose;
        published=0;
        picking=nil;
    }
    check(active->pass(samples-published),"Viewport cancelled");
    published=samples;
    auto &r=sceneData->settings;
    // Picking rays are independent of the beauty sample count for a fixed pose.
    auto image=[[MRImage alloc] initWithRenderer:*active width:r.width height:r.height
                                        samples:samples geometry:samples>=32 reuse:picking];
    picking=image.geometry;
    return image;
}
- (MRPose *)moveFrom:(MRPose *)base options:(NSDictionary *)options error:(NSError **)error {
    try {
        auto camera=navigate([base lens],sceneData->geometry,resolvedOptions(@"navigate",options));
        return [[MRPose alloc] initWithCamera:camera];
    } catch (const std::exception &e) { report(error,e); return nil; }
}
@end

@implementation MREngine {
    std::unique_ptr<MetalCache> cache;
}
+ (NSDictionary *)options { return controls()[@"render"]; }
+ (NSDictionary *)importOptionsForFile:(NSString *)file { return controls()[exchange::nameFor(file)]; }
+ (NSDictionary *)convertModel:(NSString *)path settings:(NSDictionary *)settings
                       links:(NSDictionary *)links error:(NSError **)error {
    try { return exchange::convert(path,settings,links); }
    catch (const std::exception &e) { report(error,e); return nil; }
}
- (MetalCache *)deviceCache {
    if (!cache) {
        auto root=[NSBundle.mainBundle.resourcePath stringByAppendingPathComponent:@"Shaders"];
        cache=std::make_unique<MetalCache>(root.fileSystemRepresentation);
    }
    return cache.get();
}
- (MRImage *)preview:(MRViewport *)viewport pose:(MRPose *)pose samples:(NSUInteger)samples error:(NSError **)error {
    try {
        check(samples==2 || (samples>=32 && samples<=256 && samples%32==0),"Invalid viewport sampling budget");
        return [viewport previewWith:[self deviceCache] pose:pose samples:uint(samples)];
    } catch (const std::exception &e) { report(error,e); return nil; }
}
+ (BOOL)hasEXR {
#ifdef MOTE_EXR
    return YES;
#else
    return NO;
#endif
}
+ (BOOL)validate:(NSDictionary *)scene error:(NSError **)error {
    try {
        auto snapshot=decodeSnapshot(scene);
        configureRender(snapshot,resolvedOptions(@"render",@{}));
        if (!snapshot.refinements.empty() || !snapshot.displacements.empty())
            prepareCPU(std::move(snapshot)).validate();
        return YES;
    } catch (const std::exception &e) { report(error,e); return NO; }
}
- (MRImage *)render:(NSDictionary *)scene settings:(NSDictionary *)settings job:(MRJob *)job
           progress:(MRProgress)progress error:(NSError **)error {
    try {
        auto options=resolvedOptions(@"render",settings);
        check(!job.cancelled,"Cancelled");
        auto snapshot=decodeSnapshot(scene);
        configureRender(snapshot,options);
        uint w=snapshot.settings.width,h=snapshot.settings.height,spp=[options[@"spp"] unsignedIntValue];
        bool measured=snapshot.policy.ceiling!=0;
        bool geometry=[options[@"aovs"] isEqual:@"geometry"];
        std::shared_ptr<Renderer> renderer;
        if ([options[@"backend"] isEqual:@"metal"]) {
            renderer=[self deviceCache]->create(std::move(snapshot));
        } else renderer=std::make_shared<CpuRenderer>(std::move(snapshot));
        [job attach:renderer];
        auto last=Clock::now(),reported=last;
        uint batch=renderBatch(w,h);
        for (uint n=0;n<spp;) { @autoreleasepool {
            uint step=std::min(batch,spp-n);
            check(renderer->pass(step) && !job.cancelled,"Cancelled");
            n+=step;
            MRImage *image=nil;
            if (n<spp && (n==step || elapsed(last)>=.1)) {
                image=[[MRImage alloc] initWithRenderer:*renderer width:w height:h samples:n geometry:false reuse:nil];
                last=Clock::now();
            }
            if (image || n==spp || elapsed(reported)>=1./30) {
                progress(n,image);
                reported=Clock::now();
            }
        }}
        if (measured) {
            for (auto m:renderer->readMoments())
                check(m.count && m.count==m.target && m.count<=spp,"Incomplete sampling film");
        }
        check(!job.cancelled,"Cancelled");
        return [[MRImage alloc] initWithRenderer:*renderer width:w height:h samples:spp geometry:geometry reuse:nil];
    } catch (const std::exception &e) { report(error,e); return nil; }
}
@end
