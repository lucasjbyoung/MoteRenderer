#pragma once
#include "animation.h"
#include <array>
#include "frame_job.h"
#include <CommonCrypto/CommonDigest.h>

namespace mote::shot {
inline NSData *json(NSDictionary *data) {
    auto value=[NSJSONSerialization dataWithJSONObject:data options:NSJSONWritingSortedKeys error:nullptr];
    check(value,"Cannot encode shot data");
    return value;
}
// A portable subset of mote_sequence arguments. Never use an embedded
// string as a path, a job ID or permission to start a render.
inline NSDictionary *workflow(NSData *data) {
    check(data.length && data.length<=16384,"Choose a workflow up to 16 KiB");
    id input=[NSJSONSerialization JSONObjectWithData:data options:0 error:nullptr];
    check([input isKindOfClass:NSDictionary.class],"Expected a JSON workflow");
    fields(input,@[@"preset",@"start",@"end",@"step",@"retries",@"keep_going"],@[]);
    NSString *label=input[@"preset"];
    check([label isKindOfClass:NSString.class] && label.length && label.length<=64 &&
          [label rangeOfCharacterFromSet:NSCharacterSet.controlCharacterSet].location==NSNotFound,
          "Invalid workflow preset name");
    const int start=integer(input[@"start"]), end=integer(input[@"end"],start);
    int step=integer(input[@"step"],1,2000000);
    integer(input[@"retries"],0,3);
    check((end-start)/step<100000 && CFGetTypeID((__bridge CFTypeRef)input[@"keep_going"])==CFBooleanGetTypeID(),
          "Check the workflow frame count and Keep Going flag");
    return input;
}
inline NSString *name(const fs::path &file) {
    auto result=[NSString stringWithUTF8String:file.c_str()];
    check(result,"Invalid path encoding");
    return result;
}
inline NSDictionary *readScene(const fs::path &file) {
    check(file.extension()==".mote" && fs::is_regular_file(file) && fs::file_size(file)<=snapshotBytes,
          "Expected an animated .mote file up to 256 MiB");
    auto bytes=[NSData dataWithContentsOfFile:name(file)];
    check(bytes && bytes.length<=snapshotBytes,"Cannot load animated scene");
    id doc=[NSJSONSerialization JSONObjectWithData:bytes options:0 error:nullptr];
    check([doc isKindOfClass:NSDictionary.class],"Invalid scene JSON");
    return doc;
}
inline NSString *digest(NSData *bytes) {
    check(bytes && bytes.length<=UINT_MAX,"Cannot read frame or render dependency");
    unsigned char hash[CC_SHA256_DIGEST_LENGTH];
    CC_SHA256(bytes.bytes,CC_LONG(bytes.length),hash);
    return [[NSData dataWithBytes:hash length:sizeof(hash)] base64EncodedStringWithOptions:0];
}
inline NSString *checksum(const fs::path &file) {
    check(fs::is_regular_file(fs::symlink_status(file)) && fs::file_size(file)<=UINT_MAX,
          "Missing or invalid output file or dependency");
    return digest([NSData dataWithContentsOfFile:name(file) options:NSDataReadingMappedIfSafe error:nullptr]);
}
inline NSString *buildIdentity(const fs::path &shaders,bool metal) {
    auto parts=[NSMutableDictionary dictionary];
    parts[@"executable"]=checksum(fs::canonical(NSBundle.mainBundle.executablePath.fileSystemRepresentation));
    if (metal) {
        for (auto file:{"trace.h","geometry.h","transport.h","surface_types.h","tables.h",
                        "shading.h","path.h","fibre.h","facets.h","integrate.h","moments.h","path.metal"})
            parts[name(file)]=checksum(shaders/file);
#ifdef MOTE_PBR
        parts[@"program"]=checksum(shaders/"program.h");
        parts[@"pbr"]=checksum(fs::exists(shaders/"pbr.metal")?shaders/"pbr.metal":shaders/"../build/pbr/pbr.metal");
#endif
        id<MTLDevice> device=MTLCreateSystemDefaultDevice();
        check(device && device.supportsRaytracing,"Metal ray tracing unavailable");
        parts[@"gpu"]=@(device.registryID);
    }
    parts[@"os"]=NSProcessInfo.processInfo.operatingSystemVersionString;
    return digest(json(parts));
}
inline void writeNew(const fs::path &file,NSDictionary *doc) {
    check([json(doc) writeToFile:name(file) options:NSDataWritingWithoutOverwriting error:nullptr],
          "Failed to write frame manifest");
}
inline NSDictionary *contents(const fs::path &folder,int frame,NSString *identity) {
    NSMutableDictionary *outputs=[NSMutableDictionary dictionary];
    for (auto &entry:fs::directory_iterator(folder)) { @autoreleasepool {
        const auto &file=entry.path();
        if (file.filename()=="manifest.json") continue;
        outputs[name(file.filename())]=checksum(file);
    }}
    check(outputs[@"result.json"] && (outputs[@"frame.png"] || outputs[@"frame.rgba"]),"Missing sequence output");
    return @{@"frame":@(frame),@"sequence":identity,@"files":outputs};
}
inline bool matches(const fs::path &file,NSDictionary *doc) {
    NSData *expected=json(doc);
    return fs::is_regular_file(fs::symlink_status(file)) && fs::file_size(file)==expected.length &&
        [expected isEqualToData:[NSData dataWithContentsOfFile:name(file)]];
}

// Sequence review and image export read the published range, independent of
// the current scene and executable. Only the original build may resume tracing.
struct StoredRange {
    int first,end,step,count,w,h;
    NSArray *fps;
    NSString *identity;
    explicit StoredRange(const fs::path &target) {
        auto path=target/"sequence.json";
        check(fs::is_directory(fs::symlink_status(target)) && fs::is_regular_file(fs::symlink_status(path)) &&
              fs::file_size(path)<=1024*1024,"Expected a Mote sequence directory");
        NSData *bytes=[NSData dataWithContentsOfFile:name(path)];
        check(bytes!=nil,"Cannot read sequence");
        NSDictionary *doc=[NSJSONSerialization JSONObjectWithData:bytes options:0 error:nullptr];
        fields(doc,@[@"version",@"build",@"scene",@"range"]);
        check([doc[@"version"] isEqual:@1] && [doc[@"range"] isKindOfClass:NSDictionary.class],"Unknown sequence");
        NSDictionary *range=doc[@"range"],*settings=range[@"settings"];
        check([settings isKindOfClass:NSDictionary.class],"Invalid sequence settings");
        w=integer(settings[@"width"],1,16384); h=integer(settings[@"height"],1,16384);
        first=integer(range[@"start"]); end=integer(range[@"end"],first); step=integer(range[@"step"],1,2000000);
        count=integer(range[@"count"],1,100000);
        check(int64_t(w)*h<=33554432 && count==(end-first)/step+1,"Invalid sequence bounds");
        fps=items(range[@"fps"],2);
        for (id n in fps) integer(n,1,1000000);
        identity=digest(bytes);
    }
    NSDictionary *verify(const fs::path &folder,int frame) const {
        check(fs::is_directory(fs::symlink_status(folder)),"Invalid sequence frame");
        auto expected=contents(folder,frame,identity);
        check(matches(folder/"manifest.json",expected),"Frame verification failed");
        return expected[@"files"];
    }
};

// Statistics belong to one invocation. Queue policy and timings must never
// affect frame identity, sample dimensions, or a resumed job's estimates.
struct FrameTimes {
    std::array<double,5> recent{};
    int rendered=0;
    void add(double ms) {
        // Pipeline creation and the first acceleration build can dwarf steady-state work.
        if (++rendered>1) recent[(rendered-2) % recent.size()]=ms;
    }
    id estimate(int remaining) const {
        if (!remaining) return @0;
        if (rendered<2) return NSNull.null;
        double sum=0;
        for (double t:recent) sum+=t;
        return @(sum/std::min(rendered-1,int(recent.size()))*remaining);
    }
};
constexpr int sheetFrames=12;
inline NSDictionary *sequence(NSDictionary *doc,NSDictionary *input,NSDictionary *range,const fs::path &target,
        const fs::path &shaders,bool resume,bool plan,const std::function<bool()> &cancel,
        const std::function<bool()> &pause,const std::function<void(NSDictionary *)> &progress) {
    Clip clip(doc);
    fields(range,@[],@[@"start",@"end",@"step",@"limit",@"retries",@"keep_going"]);
    int start=integer(range[@"start"] ?: @(clip.start),clip.start,clip.end);
    int end=integer(range[@"end"] ?: @(clip.end),start,clip.end);
    int step=integer(range[@"step"] ?: @(clip.step),1,2000000);
    int limit=integer(range[@"limit"] ?: @100000,1,100000);
    int retries=integer(range[@"retries"] ?: @0,0,3);
    id keep=range[@"keep_going"] ?: @NO;
    check(CFGetTypeID((__bridge CFTypeRef)keep)==CFBooleanGetTypeID(),"Expected a boolean for keep_going");
    int count=(end-start)/step+1;
    check(count<=100000,"More than 100000 frames in one range");
    auto settings=renderSettings(input);
    std::unique_ptr<Snapshot> prototype;
    {
        auto first=clip.pose(start);
        configureRender(first,settings);
        if ([settings[@"aovs"] isEqual:@"motion"]) motionMap(first,&clip,start,settings);
        settings[@"width"]=@(first.settings.width);
        settings[@"height"]=@(first.settings.height);
        if (clip.instancesOnly) prototype=std::make_unique<Snapshot>(std::move(first));
    }
    NSMutableDictionary *summary=[@{@"start":@(start),@"end":@(end),@"step":@(step),@"count":@(count),
                                     @"fps":clip.rate,@"settings":settings} mutableCopy];
    if (NSDictionary *window=exposureSettings(&clip,settings)) summary[@"shutter"]=window;
    auto queue=@{@"retries":@(retries),@"keep_going":keep,@"pages":@((count+sheetFrames-1)/sheetFrames)};
    if (plan) { [summary addEntriesFromDictionary:queue]; return summary; }

    // A playhead move cannot change this explicit render range.
    NSMutableDictionary *source=[doc mutableCopy],*anim=[doc[@"animation"] mutableCopy];
    [anim removeObjectForKey:@"frame"];
    source[@"animation"]=anim;
    bool metal=[settings[@"backend"] isEqual:@"metal"];
    NSString *sceneHash;
    @autoreleasepool { sceneHash=digest(json(source)); }
    NSDictionary *manifest=@{@"version":@1,@"scene":sceneHash,@"build":buildIdentity(shaders,metal),
                             @"range":[summary copy]};
    NSString *identity=digest(json(manifest));
    check(!cancel(),"Interrupted");
    if (resume) {
        check(fs::is_directory(fs::symlink_status(target)) && matches(target/"sequence.json",manifest),
              "Resume requires the same scene, range, settings, build and device");
    } else {
        Staging staging(target);
        writeNew(staging.dir/"sequence.json",manifest);
        staging.publish(target);
    }
    std::unique_ptr<MetalCache> cache;
    [summary addEntriesFromDictionary:queue];
    int reused=0;
    // Verify all previously published frames before extending a partial run.
    std::vector<bool> existing(count,false);
    for (int i=0;i<count;i++) { @autoreleasepool {
        check(!cancel(),"Interrupted");
        int frame=start+i*step;
        auto folder=target/("frame-"+std::to_string(frame));
        auto state=fs::symlink_status(folder);
        if (fs::exists(state)) {
            check(resume && fs::is_directory(state) &&
                  matches(folder/"manifest.json",contents(folder,frame,identity)),
                  "Frame verification failed. Use a fresh destination or restore the complete original frame");
            existing[i]=true;
            ++reused;
        }
    }}
    FrameTimes times;
    int attempts=0;
    auto failures=[NSMutableArray array];
    auto stats=[&] {
        int completed=reused+times.rendered;
        int remaining=count-completed-int(failures.count);
        return @{@"completed":@(completed),@"reused":@(reused),@"rendered":@(times.rendered),
                 @"attempts":@(attempts),@"failed":@(failures.count),@"remaining":@(remaining),
                 @"eta_ms":times.estimate(remaining)};
    };
    auto notify=[&](NSString *event,int frame,int attempt,NSString *reason=nil,double frameMs=0) {
        NSMutableDictionary *update=[stats() mutableCopy];
        update[@"event"]=event;
        update[@"frame"]=@(frame);
        update[@"count"]=@(count);
        update[@"attempt"]=@(attempt);
        if (frameMs>0) update[@"frame_ms"]=@(frameMs);
        if (reason) update[@"reason"]=reason;
        progress(update);
    };
    notify(@"verified",start,0);
    for (int i=0;i<count;i++) { @autoreleasepool {
        check(!cancel(),"Interrupted");
        if (existing[i]) continue;
        if (times.rendered>=limit || pause()) break;
        int frame=start+i*step;
        auto folder=target/("frame-"+std::to_string(frame));
        auto frameStart=Clock::now();
        for (int attempt=1;;++attempt) {
            check(!cancel(),"Interrupted");
            ++attempts;
            notify(attempt==1?@"rendering":@"retrying",frame,attempt);
            try {
                auto begin=Clock::now();
                NSMutableDictionary *options=[settings mutableCopy];
                options[@"time"]=@(frame); options[@"fps"]=clip.rate;
                auto snapshot=prototype ? clip.retime(*prototype,frame) : clip.pose(frame);
                if (metal && !cache) cache=std::make_unique<MetalCache>(shaders.c_str());
                drawFrame(std::move(snapshot),options,folder,cache.get(),shaders,begin,false,cancel,[&](const auto &dir) {
                    writeNew(dir/"manifest.json",contents(dir,frame,identity));
                },&clip);
            } catch (const std::runtime_error &error) {
                // Staging has unwound. Never repeat a cancelled or conflicting publication.
                if (cancel() || fs::exists(fs::symlink_status(folder))) throw;
                cache.reset();
                if (attempt<=retries && !pause()) continue;
                NSString *reason=[NSString stringWithUTF8String:error.what()] ?: @"Frame failed";
                if (reason.length>512) reason=[reason substringToIndex:512];
                [failures addObject:@{@"frame":@(frame),@"attempts":@(attempt),@"error":reason}];
                notify(@"failed",frame,attempt,reason);
                break;
            }
            double frameMs=1000*elapsed(frameStart);
            times.add(frameMs);
            notify(@"published",frame,attempt,nil,frameMs);
            break;
        }
        if (failures.count && (![keep boolValue] || failures.count>=32)) break;
    }}
    [summary addEntriesFromDictionary:stats()];
    summary[@"failures"]=failures;
    summary[@"state"]=failures.count?@"failed":([summary[@"completed"] intValue]==count?@"complete":@"paused");
    if (failures.count) summary[@"error"]=[failures firstObject][@"error"];
    return summary;
}
}
