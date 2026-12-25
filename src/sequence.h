#pragma once
#include "animation.h"
#include "frame_job.h"
#include <CommonCrypto/CommonDigest.h>

namespace mote::shot {
inline NSData *json(NSDictionary *data) {
    auto value=[NSJSONSerialization dataWithJSONObject:data options:NSJSONWritingSortedKeys error:nullptr];
    check(value,"Cannot encode shot data");
    return value;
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
                        "shading.h","path.h","integrate.h","moments.h","path.metal"})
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

inline NSDictionary *sequence(NSDictionary *doc,NSDictionary *input,NSDictionary *range,const fs::path &target,
        const fs::path &shaders,bool resume,bool plan,const std::function<bool()> &cancel,
        const std::function<bool()> &pause,const std::function<void(int,int,int,bool)> &progress) {
    Clip clip(doc);
    fields(range,@[],@[@"start",@"end",@"step",@"limit"]);
    int start=integer(range[@"start"] ?: @(clip.start),clip.start,clip.end);
    int end=integer(range[@"end"] ?: @(clip.end),start,clip.end);
    int step=integer(range[@"step"] ?: @(clip.step),1,2000000);
    int limit=integer(range[@"limit"] ?: @100000,1,100000);
    int count=(end-start)/step+1;
    check(count<=100000,"More than 100000 frames in one range");
    auto settings=renderSettings(input);
    std::unique_ptr<Snapshot> prototype;
    {
        auto first=decodeSnapshot(clip.at(start));
        configureRender(first,settings);
        if ([settings[@"aovs"] isEqual:@"motion"]) motionMap(first,&clip,start,settings);
        settings[@"width"]=@(first.settings.width);
        settings[@"height"]=@(first.settings.height);
        if (clip.instancesOnly) prototype=std::make_unique<Snapshot>(std::move(first));
    }
    NSMutableDictionary *summary=[@{@"start":@(start),@"end":@(end),@"step":@(step),@"count":@(count),
                                     @"fps":clip.rate,@"settings":settings} mutableCopy];
    if (NSDictionary *window=exposureSettings(&clip,settings)) summary[@"shutter"]=window;
    if (plan) return summary;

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
    int completed=0,reused=0;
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
        }
    }}
    for (int i=0;i<count;i++) { @autoreleasepool {
        check(!cancel(),"Interrupted");
        int frame=start+i*step;
        if (existing[i]) ++reused;
        else {
            if (completed-reused>=limit || pause()) break;
            printf("begin-frame %d\n",frame);
            auto begin=Clock::now();
            NSMutableDictionary *options=[settings mutableCopy];
            options[@"time"]=@(frame); options[@"fps"]=clip.rate;
            auto snapshot=prototype ? clip.retime(*prototype,frame) : decodeSnapshot(clip.at(frame));
            if (metal && !cache) cache=std::make_unique<MetalCache>(shaders.c_str());
            drawFrame(std::move(snapshot),options,target/("frame-"+std::to_string(frame)),cache.get(),shaders,
                      begin,false,cancel,[&](const auto &dir) {
                writeNew(dir/"manifest.json",contents(dir,frame,identity));
            },&clip);
        }
        progress(frame,++completed,count,existing[i]);
    }}
    summary[@"completed"]=@(completed); summary[@"reused"]=@(reused);
    summary[@"state"]=completed==count?@"complete":@"paused";
    return summary;
}
}
