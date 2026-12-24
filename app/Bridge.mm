#import "Bridge.h"
#include "renderer.h"
#include "output.h"
#include "render_options.h"

namespace mote { Snapshot decodeSnapshot(id root); }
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
- (instancetype)initWithRenderer:(Renderer &)renderer width:(uint)w height:(uint)h samples:(uint)n geometry:(bool)geometry {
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
        if (geometry) {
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

@implementation MREngine {
    std::unique_ptr<MetalCache> cache;
}
+ (NSDictionary *)options { return controls()[@"render"]; }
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
        NSMutableDictionary *options=[NSMutableDictionary dictionary];
        NSDictionary *registry=[self options];
        for (NSString *key in registry) options[key]=registry[key][@"default"];
        configureRender(snapshot,options);
        if (!snapshot.refinements.empty() || !snapshot.displacements.empty())
            prepareCPU(std::move(snapshot)).validate();
        return YES;
    } catch (const std::exception &e) { report(error,e); return NO; }
}
- (MRImage *)render:(NSDictionary *)scene settings:(NSDictionary *)settings job:(MRJob *)job
           progress:(MRProgress)progress error:(NSError **)error {
    try {
        auto options=[NSMutableDictionary dictionary];
        NSDictionary *registry=[MREngine options];
        for (NSString *key in registry) {
            NSDictionary *spec=registry[key];
            id value=settings[key] ?: spec[@"default"];
            if (!value) continue;
            if (spec[@"enum"]) check([spec[@"enum"] containsObject:value],"Unknown option");
            else check([value isKindOfClass:NSNumber.class] && [value doubleValue]>=[spec[@"minimum"] doubleValue]
                && [value doubleValue]<=[spec[@"maximum"] doubleValue] && [value unsignedIntValue]==[value doubleValue],
                "Setting outside supported range");
            options[key]=value;
        }
        check(!job.cancelled,"Cancelled");
        auto snapshot=decodeSnapshot(scene);
        configureRender(snapshot,options);
        uint w=snapshot.settings.width,h=snapshot.settings.height,spp=[options[@"spp"] unsignedIntValue];
        bool measured=snapshot.policy.ceiling!=0;
        bool geometry=[options[@"aovs"] isEqual:@"geometry"];
        std::shared_ptr<Renderer> renderer;
        if ([options[@"backend"] isEqual:@"metal"]) {
            if (!cache) {
                auto root=[NSBundle.mainBundle.resourcePath stringByAppendingPathComponent:@"Shaders"];
                cache=std::make_unique<MetalCache>(root.fileSystemRepresentation);
            }
            renderer=cache->create(std::move(snapshot));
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
                image=[[MRImage alloc] initWithRenderer:*renderer width:w height:h samples:n geometry:false];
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
        return [[MRImage alloc] initWithRenderer:*renderer width:w height:h samples:spp geometry:geometry];
    } catch (const std::exception &e) { report(error,e); return nil; }
}
@end
