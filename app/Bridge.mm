#import "Bridge.h"
#include "renderer.h"
#include "output.h"
#include "import_model.h"
#include "model_export.h"
#include "finish.h"
#include "preset.h"
#include "geometry_output.h"
#include "contact_sheet.h"
#include "image_sequence.h"
#include "movie.h"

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

@implementation MRScrub {
    std::unique_ptr<shot::Clip> clip;
    std::unique_ptr<Snapshot> prototype;
}
- (Snapshot)pose:(NSDictionary *)scene frame:(double)time {
    if (!clip) clip=std::make_unique<shot::Clip>(scene);
    if (!clip->instancesOnly) return clip->pose(time);
    if (!prototype) prototype=std::make_unique<Snapshot>(clip->pose(time));
    return clip->retime(*prototype,time);
}
@end

@interface MRImage ()
@property(nonatomic,readwrite,nullable,copy) NSDictionary<NSString *,id> *interiors;
@property(nonatomic,readwrite,nullable,copy) NSDictionary<NSString *,id> *mediumStats;
@end

@implementation MRImage {
    MomentFilm sampling;
    MotionFilm motion;
}
- (void)projectMotion:(const MotionMap &)projection {
    GeometryFilm pixels(_width*_height);
    check(_geometry.length==pixels.size()*sizeof(GeometrySample),"Missing motion input");
    memcpy(pixels.data(),_geometry.bytes,_geometry.length);
    motion=projection.resolve(pixels.data(),pixels.size());
}
- (void)retainSampling:(MomentFilm &&)moments {
    sampling=std::move(moments);
}
- (BOOL)writePassesAt:(NSString *)folder format:(NSString *)format error:(NSError **)error {
    try {
        std::filesystem::path dir(folder.fileSystemRepresentation);
        if (_geometry) {
            GeometryFilm pixels(_width*_height);
            check(_geometry.length==pixels.size()*sizeof(GeometrySample),"Incomplete geometry pass");
            memcpy(pixels.data(),_geometry.bytes,_geometry.length);
            saveGeometry(dir,pixels,uint(_width),uint(_height),format.UTF8String);
        }
        if (!motion.empty()) saveMotion(dir,motion,uint(_width),uint(_height),format.UTF8String);
        if (!sampling.empty()) saveSampling(dir,sampling,uint(_width),uint(_height),format.UTF8String);
        return YES;
    } catch (const std::exception &e) { report(error,e); return NO; }
}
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
        auto stats=renderer.gpuStats();
        _gpuMilliseconds=stats.beautyMs;
        _libraryMilliseconds=stats.shaders.libraryMs;
        _pipelineMilliseconds=stats.shaders.pipelineMs;
        _librariesCreated=stats.shaders.libraries;
        _pipelinesCreated=stats.shaders.pipelines;
        _accelerationWallMilliseconds=stats.accelerationWallMs;
        _accelerationReused=stats.reused;
        _meshesReused=stats.meshesReused;
    }
    return self;
}
// Return only the display image. No temporary files or auxiliary EXR writes.
- (NSData *)previewPNGWithError:(NSError **)error {
    try {
        const float *samples=static_cast<const float *>(_rgba.bytes);
        std::vector<unsigned char> rgb(_width*_height*3);
        for (size_t i=0;i<_width*_height;++i) for (int c=0;c<3;++c)
            rgb[3*i+c]=previewByte(samples[4*i+c]);
        ImageObject provider(CGDataProviderCreateWithData(nullptr,rgb.data(),rgb.size(),nullptr));
        ImageObject space(CGColorSpaceCreateWithName(kCGColorSpaceSRGB));
        ImageObject image(CGImageCreate(_width,_height,8,24,_width*3,space,kCGImageAlphaNone,
                                        provider,nullptr,false,kCGRenderingIntentDefault));
        auto output=[NSMutableData data];
        ImageObject writer(CGImageDestinationCreateWithData((__bridge CFMutableDataRef)output,CFSTR("public.png"),1,nullptr));
        CGImageDestinationAddImage(writer,image,nullptr);
        check(CGImageDestinationFinalize(writer),"Cannot encode frame preview");
        return output;
    } catch (const std::exception &e) { report(error,e); return nil; }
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
// the main thread. The serial worker can reset the film on a prepared scene.
@implementation MRViewport {
    std::unique_ptr<Snapshot> sceneData;
    std::unique_ptr<ViewBounds> bounds;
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
        if (!active || !active->restartCamera([pose lens])) {
            Snapshot s=*sceneData;
            s.settings.camera=[pose lens];
            active=cache->create(std::move(s));
        } else {
            puts("Mote Metal reused viewport scene");
        }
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
- (BOOL)prepareFramingWithError:(NSError **)error {
    try {
        auto index=std::make_unique<ViewBounds>();
        index->scene=measureBounds(sceneData->geometry,nil,index.get());
        bounds=std::move(index);
        return YES;
    } catch (const std::exception &e) { report(error,e); return NO; }
}
- (MRPose *)moveFrom:(MRPose *)base options:(NSDictionary *)options error:(NSError **)error {
    try {
        auto camera=navigate([base lens],sceneData->geometry,resolvedOptions(@"navigate",options),bounds.get());
        return [[MRPose alloc] initWithCamera:camera];
    } catch (const std::exception &e) { report(error,e); return nil; }
}
@end

@implementation MREngine {
    std::unique_ptr<MetalCache> cache;
}
+ (NSDictionary *)options { return controls()[@"render"]; }
+ (NSDictionary *)hairFields { return hairControls(); }
+ (NSDictionary *)fireColours {
    return controls()[@"snapshot"][@"properties"][@"medium"][@"properties"][@"temperature"]
                     [@"properties"][@"colour_ramp"][@"x-mote-presets"];
}
+ (NSDictionary *)presetRegistry { return controls()[@"preset"]; }
+ (NSDictionary *)surfaceSockets { return controls()[@"openpbr"][@"sockets"] ?: @{}; }
+ (NSDictionary *)validatedWorkflow:(NSData *)data error:(NSError **)error {
    try { return shot::workflow(data); }
    catch (const std::exception &e) { report(error,e); return nil; }
}
+ (NSDictionary *)validatedPreset:(NSDictionary *)document error:(NSError **)error {
    try { return presetDocument(document); }
    catch (const std::exception &e) { report(error,e); return nil; }
}
+ (NSUInteger)snapshotLimit { return snapshotBytes; }
+ (NSDictionary *)sceneOptions { return controls()[@"import_scene"]; }
+ (NSDictionary *)finishOptions { return controls()[@"finish"]; }
+ (NSDictionary *)finish:(MRImage *)image settings:(NSDictionary *)settings job:(MRJob *)job error:(NSError **)error {
    try { return exchange::finish(image.rgba,image.width,image.height,settings,^bool(){ return job.cancelled; }); }
    catch (const std::exception &e) { report(error,e); return nil; }
}
+ (NSDictionary *)sceneSource:(NSString *)path job:(MRJob *)job error:(NSError **)error {
    try { return exchange::sceneSource(path, ^bool(){ return job.cancelled; }); }
    catch (const std::exception &e) { report(error,e); return nil; }
}
+ (NSDictionary *)sceneVariant:(NSDictionary *)source settings:(NSDictionary *)settings error:(NSError **)error {
    try { return exchange::sceneVariant(source,settings); }
    catch (const std::exception &e) { report(error,e); return nil; }
}
+ (NSDictionary *)importOptionsForFile:(NSString *)file { return controls()[exchange::nameFor(file)]; }
+ (NSDictionary *)convertModel:(NSString *)path settings:(NSDictionary *)settings
                       links:(NSDictionary *)links frames:(NSArray *)frames job:(MRJob *)job error:(NSError **)error {
    try { return exchange::convert(path,settings,links,^bool(){return job.cancelled;},frames); }
    catch (const std::exception &e) { report(error,e); return nil; }
}
+ (NSDictionary *)exportModel:(NSDictionary *)scene format:(NSString *)format units:(NSString *)units upAxis:(NSString *)axis
                                               allowLossy:(BOOL)allow
                       folder:(NSString *)folder error:(NSError **)error {
    try {
        delivery::Request request(format.UTF8String);
        request.units=units.UTF8String;
        request.upAxis=axis.UTF8String;
        request.allow=allow;
        if (folder) request.folder=folder.fileSystemRepresentation;
        return delivery::exportModel(request,scene);
    } catch (const std::exception &e) { report(error,e); return nil; }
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
+ (NSDictionary *)moviePlan:(NSDictionary *)info options:(NSDictionary *)options error:(NSError **)error {
    try { return shot::MoviePlan(info,options).report(); }
    catch (const std::exception &e) { report(error,e); return nil; }
}
+ (NSDictionary *)movieSource:(NSString *)folder error:(NSError **)error {
    try {
        shot::StoredRange r(folder.fileSystemRepresentation);
        return @{@"start":@(r.first),@"end":@(r.end),@"step":@(r.step),@"width":@(r.w),@"height":@(r.h),
                 @"fps":r.fps,@"identity":r.identity};
    } catch (const std::exception &e) { report(error,e); return nil; }
}
+ (NSDictionary *)exportMovie:(NSString *)folder options:(NSDictionary *)options destination:(NSString *)destination
           identity:(NSString *)identity job:(MRJob *)job progress:(void (^)(NSInteger,NSInteger))progress
           error:(NSError **)error {
    try {
        return shot::exportMovie(folder.fileSystemRepresentation,options,destination.fileSystemRepresentation,
            identity,[&]{ return job.cancelled; },[&](int done,int count){ progress(done,count); });
    } catch (const std::exception &e) { report(error,e); return nil; }
}
+ (NSDictionary *)imageNames:(NSDictionary *)info options:(NSDictionary *)options error:(NSError **)error {
    try { return shot::ImageNames(options).preview(info); }
    catch (const std::exception &e) { report(error,e); return nil; }
}
+ (BOOL)renderImages:(NSDictionary *)scene settings:(NSDictionary *)settings range:(NSDictionary *)range
           options:(NSDictionary *)options destination:(NSString *)destination job:(MRJob *)job
           progress:(void (^)(NSInteger,NSInteger,NSInteger))progress error:(NSError **)error {
    try {
        // A direct export publishes one flat directory. Consume each completed
        // frame inside staging so the resumable queue's files never accumulate.
        auto root=[NSBundle.mainBundle.resourcePath stringByAppendingPathComponent:@"Shaders"];
        fs::path target(destination.fileSystemRepresentation);
        check(!fs::exists(fs::symlink_status(target)),"Choose a new folder. Existing files and folders cannot be replaced.");
        shot::ImageNames names(options);
        bool tiff=[names.format isEqual:@"tiff"],raw=tiff || [names.format isEqual:@"rgba"];
        check([self hasEXR] || ![names.format isEqual:@"exr"],"This build cannot render EXRs.");
        NSMutableDictionary *input=[settings mutableCopy];
        input[@"format"]=raw ? @"raw" : @"images";
        input[@"aovs"]=@"none";
        Staging stage(target);
        auto scratch=stage.dir/".range";
        int written=0;
        auto report=shot::sequence(scene,input,range,scratch,root.fileSystemRepresentation,false,false,
            [&]{ return job.cancelled; },[]{ return false; },[&](NSDictionary *update) {
                int frame=[update[@"frame"] intValue], count=[update[@"count"] intValue];
                if ([update[@"event"] isEqual:@"published"]) {
                    check(!job.cancelled,"Cancelled");
                    auto frameDir=scratch/("frame-"+std::to_string(frame));
                    auto file=stage.dir/names.filename(written,frame).UTF8String;
                    if (tiff) {
                        NSData *bytes=[NSData dataWithContentsOfFile:shot::name(frameDir/"frame.rgba")
                                                            options:NSDataReadingMappedIfSafe error:nullptr];
                        shot::linearTIFF(bytes,[input[@"width"] intValue],[input[@"height"] intValue],file);
                    } else {
                        fs::rename(frameDir/("frame."+std::string(names.format.UTF8String)),file);
                    }
                    fs::remove_all(frameDir);
                    ++written;
                }
                progress(frame,written,count);
            });
        if (NSDictionary *failure=[report[@"failures"] firstObject]) {
            NSString *reason=[NSString stringWithFormat:@"Frame %@ · %@",failure[@"frame"],failure[@"error"]];
            throw std::runtime_error(reason.UTF8String);
        }
        check(written==[report[@"count"] intValue] && written>0,"Incomplete image sequence");
        fs::remove_all(scratch);
        check(!job.cancelled,"Cancelled");
        stage.publish(target);
        return YES;
    } catch (const std::exception &e) { report(error,e); return NO; }
}
+ (NSDictionary *)exportSequence:(NSString *)source options:(NSDictionary *)options destination:(NSString *)destination
    identity:(NSString *)identity job:(MRJob *)job progress:(void (^)(NSInteger,NSInteger))progress error:(NSError **)error {
    try {
        return shot::exportSequence(source.fileSystemRepresentation,options,
            destination ? destination.fileSystemRepresentation : "",!destination,identity,
            [&]{ return job.cancelled; },[&](int done,int count){ progress(done,count); });
    } catch (const std::exception &e) { report(error,e); return nil; }
}
+ (NSDictionary *)sequencePlan:(NSDictionary *)scene settings:(NSDictionary *)settings
           range:(NSDictionary *)range error:(NSError **)error {
    try {
        return shot::sequence(scene,settings,range,{},{},false,true,[]{return false;},[]{return false;},
                              [](NSDictionary *){});
    } catch (const std::exception &e) { report(error,e); return nil; }
}
+ (NSData *)sequenceFrame:(NSString *)folder identity:(NSString *)identity frame:(NSInteger)frame
           raw:(BOOL)raw error:(NSError **)error {
    try {
        shot::StoredRange range(folder.fileSystemRepresentation);
        check([range.identity isEqual:identity],"The selected range changed");
        check(frame>=range.first && frame<=range.end && (frame-range.first)%range.step==0,
              "Choose a frame in this range on the selected step");
        auto dir=fs::path(folder.fileSystemRepresentation)/("frame-"+std::to_string(frame));
        NSDictionary *files=range.verify(dir,int(frame));
        NSString *file=raw?@"frame.rgba":@"frame.png";
        check(files[file],"The preset did not save this frame format");
        auto path=dir/file.UTF8String;
        check(fs::file_size(path)<=size_t(range.w)*range.h*16+1024*1024,"Unexpected frame size");
        NSData *data=[NSData dataWithContentsOfFile:shot::name(path)];
        check([files[file] isEqual:shot::digest(data)],"Frame changed during read");
        return data;
    } catch (const std::exception &e) { report(error,e); return nil; }
}
+ (NSData *)contactSheet:(NSString *)folder page:(NSInteger)page error:(NSError **)error {
    try {
        return shot::contactSheet(folder.fileSystemRepresentation,shot::integer(@(page),1,8334));
    } catch (const std::exception &e) { report(error,e); return nil; }
}
+ (NSDictionary *)sequence:(NSDictionary *)scene settings:(NSDictionary *)settings range:(NSDictionary *)range
           folder:(NSString *)folder resume:(BOOL)resume job:(MRJob *)job pause:(MRJob *)pause
           progress:(void (^)(NSDictionary<NSString *,id> *))progress error:(NSError **)error {
    try {
        auto root=[NSBundle.mainBundle.resourcePath stringByAppendingPathComponent:@"Shaders"];
        return shot::sequence(scene,settings,range,folder.fileSystemRepresentation,root.fileSystemRepresentation,
            resume,false,[&]{ return job.cancelled; },[&]{ return pause.cancelled; },
            [&](NSDictionary *record){ progress(record); });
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
- (MRImage *)scrub:(MRScrub *)session scene:(NSDictionary *)scene frame:(double)frame
          settings:(NSDictionary *)settings error:(NSError **)error {
    try {
        check(!session.cancelled,"Cancelled");
        auto snapshot=[session pose:scene frame:frame];
        NSMutableDictionary *options=resolvedOptions(@"render",settings);
        auto &r=snapshot.settings;
        double scale=std::min(1.,480./std::max(r.width,r.height));
        options[@"width"]=@(std::max(1u,uint(std::round(r.width*scale))));
        options[@"height"]=@(std::max(1u,uint(std::round(r.height*scale))));
        options[@"spp"]=@2;
        options[@"aovs"]=@"none";
        options[@"noise_permille"]=@0;
        configureRender(snapshot,options);
        uint width=r.width,height=r.height;
        auto cacheForFrame=[options[@"backend"] isEqual:@"metal"]?[self deviceCache]:nullptr;
        std::shared_ptr<Renderer> renderer=makeFrame(std::move(snapshot),options,nullptr,frame,cacheForFrame,[&]{return session.cancelled;});
        [session attach:renderer];
        check(renderer->pass(2) && !session.cancelled,"Cancelled");
        return [[MRImage alloc] initWithRenderer:*renderer width:width height:height samples:2 geometry:false reuse:nil];
    } catch (const std::exception &e) { report(error,e); return nil; }
}
- (MRImage *)render:(NSDictionary *)scene settings:(NSDictionary *)settings job:(MRJob *)job
               time:(NSNumber *)time previews:(BOOL)previews progress:(MRProgress)progress error:(NSError **)error {
    try {
        NSMutableDictionary *base=[settings mutableCopy];
        [base removeObjectsForKeys:@[@"region",@"region_scale"]];
        auto options=resolvedOptions(@"render",base);
        for (NSString *key in @[@"region",@"region_scale"]) if (settings[key]) options[key]=settings[key];
        check(!job.cancelled,"Cancelled");
        std::unique_ptr<shot::Clip> clip;
        if (scene[@"animation"]) clip=std::make_unique<shot::Clip>(scene);
        check(!time || clip,"Leave Frame empty for a still scene");
        double frameTime=time ? time.doubleValue : (clip ? clip->time : 0);
        auto snapshot=clip ? clip->pose(frameTime) : decodeSnapshot(scene);
        GlassAnalysis glass{};
        configureRender(snapshot,options,&glass);
        NSDictionary *interiors=interiorStats(snapshot,glass),*medium=mediumStats(snapshot,glass);
        uint batch=renderBatch(snapshot.settings.width,snapshot.settings.height);
        uint w=filmWidth(snapshot.settings),h=filmHeight(snapshot.settings),spp=[options[@"spp"] unsignedIntValue];
        bool measured=snapshot.policy.ceiling!=0;
        bool all=[options[@"aovs"] isEqual:@"all"];
        auto motion=motionMap(snapshot,clip.get(),frameTime,options);
        bool geometry=all || motion || [options[@"aovs"] isEqual:@"geometry"];
        MetalCache *cacheForFrame=[options[@"backend"] isEqual:@"metal"]?[self deviceCache]:nullptr;
        std::shared_ptr<Renderer> renderer=makeFrame(std::move(snapshot),options,clip.get(),
            frameTime,cacheForFrame,[&]{ return job.cancelled; });
        [job attach:renderer];
        auto last=Clock::now(),reported=last;
        for (uint n=0;n<spp;) { @autoreleasepool {
            uint step=std::min(batch,spp-n);
            check(renderer->pass(step) && !job.cancelled,"Cancelled");
            n+=step;
            MRImage *image=nil;
            if (previews && n<spp && (n==step || elapsed(last)>=.1)) {
                image=[[MRImage alloc] initWithRenderer:*renderer width:w height:h samples:n geometry:false reuse:nil];
                last=Clock::now();
            }
            if (image || n==spp || elapsed(reported)>=1./30) {
                progress(n,image);
                reported=Clock::now();
            }
        }}
        MomentFilm moments;
        if (measured) {
            moments=renderer->readMoments();
            for (auto m:moments)
                check(m.count && m.count==m.target && m.count<=spp,"Incomplete sampling film");
        }
        check(!job.cancelled,"Cancelled");
        MRImage *result=[[MRImage alloc] initWithRenderer:*renderer width:w height:h samples:spp geometry:geometry reuse:nil];
        result.interiors=interiors;
        result.mediumStats=medium;
        if (motion) [result projectMotion:*motion];
        if (all || [options[@"aovs"] isEqual:@"sampling"]) [result retainSampling:std::move(moments)];
        return result;
    } catch (const std::exception &e) { report(error,e); return nil; }
}
@end
