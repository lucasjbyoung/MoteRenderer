#pragma once
#include "contact_sheet.h"
#import <AVFoundation/AVFoundation.h>
#include <thread>

namespace mote::shot {
// Time is always in integer ticks. A final unsampled tail belongs to
// the last image, even if the range ended between two stride points.
struct MoviePlan {
    int first,end,step,count,w,h,num,den,ticks;
    NSString *codec,*timing,*ext;
    NSArray *sourceRate;
    bool h264;
    MoviePlan(NSDictionary *info,NSDictionary *options) {
        fields(options,@[],@[@"codec",@"timing",@"fps_num",@"fps_den"]);
        NSDictionary *schema=controls()[@"export_movie"];
        codec=options[@"codec"] ?: schema[@"codec"][@"default"];
        timing=options[@"timing"] ?: schema[@"timing"][@"default"];
        check([schema[@"codec"][@"enum"] containsObject:codec],"Unknown movie codec");
        check([schema[@"timing"][@"enum"] containsObject:timing],"Unknown movie timing");
        h264=[codec isEqual:@"h264"];
        ext=h264?@"mp4":@"mov";
        w=integer(info[@"width"],1,16384); h=integer(info[@"height"],1,16384);
        check(w%2==0 && h%2==0 && std::min(w,h)>=64 && std::max(w,h)<=4096 && std::min(w,h)<=2160,
              "Use even dimensions from 64 × 64 to 4096 × 2160 or its portrait equivalent.");
        first=integer(info[@"start"]); end=integer(info[@"end"],first);
        step=integer(info[@"step"],1,2000000); count=(end-first)/step+1;
        check(count<=100000,"Too many movie frames");
        sourceRate=items(info[@"fps"],2);
        check((options[@"fps_num"]!=nil)==(options[@"fps_den"]!=nil),"Supply both playback rate fields.");
        num=integer(options[@"fps_num"] ?: sourceRate[0],1,1000000);
        den=integer(options[@"fps_den"] ?: sourceRate[1],1,1000000);
        check(num>=den && num<=120*den,"Choose a playback rate from 1 to 120 fps.");
        ticks=[timing isEqual:@"timeline"]?end-first+1:count;
        check(int64_t(std::min(stride(),ticks))*den<=UINT32_MAX,"A held frame exceeds the movie time limit.");
    }
    int stride() const { return [timing isEqual:@"timeline"]?step:1; }
    CMTime time(int tick) const { return CMTimeMake(int64_t(tick)*den,num); }
    NSDictionary *report() const {
        return @{@"start":@(first),@"end":@(end),@"step":@(step),@"count":@(count),
                 @"width":@(w),@"height":@(h),@"codec":codec,@"container":ext,@"timing":timing,
                 @"source_fps":sourceRate,@"fps_num":@(num),@"fps_den":@(den),@"ticks":@(ticks),
                 @"duration":@[@(int64_t(ticks)*den),@(num)],@"last_ticks":@(ticks-(count-1)*stride()),
                 @"colour":@"sRGB preview · Rec. 709 primaries and matrix",@"audio":@NO};
    }
};

inline void movieCheck(bool ok,NSError *error,const char *otherwise) {
    if (!ok) throw std::runtime_error(error.localizedDescription.UTF8String ?: otherwise);
}

inline void appendMovieFrame(AVAssetWriterInput *input,AVAssetWriter *writer,
                             const MoviePlan &p,int i,const fs::path &folder,NSDictionary *files) {
    CVPixelBufferRef raw=nullptr;
    check(CVPixelBufferCreate(nullptr,p.w,p.h,kCVPixelFormatType_32BGRA,nullptr,&raw)==kCVReturnSuccess,
          "Cannot allocate movie image");
    ImageObject buffer(raw);
    check(CVPixelBufferLockBaseAddress(raw,0)==kCVReturnSuccess,"Cannot map movie image");
    {
        struct Unlock { CVPixelBufferRef value; ~Unlock(){ CVPixelBufferUnlockBaseAddress(value,0); } } unlock{raw};
        ImageObject space(CGColorSpaceCreateWithName(kCGColorSpaceSRGB));
        ImageObject ctx(CGBitmapContextCreate(CVPixelBufferGetBaseAddress(raw),p.w,p.h,8,
            CVPixelBufferGetBytesPerRow(raw),space,uint32_t(kCGImageAlphaPremultipliedFirst)|uint32_t(kCGBitmapByteOrder32Little)));
        CGContextSetBlendMode(ctx,kCGBlendModeCopy);
        CGContextSetInterpolationQuality(ctx,kCGInterpolationNone);
        drawTile(ctx,CGRectMake(0,0,p.w,p.h),folder,files,p.w,p.h,space);
    }
    CVBufferSetAttachment(raw,kCVImageBufferColorPrimariesKey,kCVImageBufferColorPrimaries_ITU_R_709_2,kCVAttachmentMode_ShouldPropagate);
    CVBufferSetAttachment(raw,kCVImageBufferTransferFunctionKey,kCVImageBufferTransferFunction_sRGB,kCVAttachmentMode_ShouldPropagate);
    CVBufferSetAttachment(raw,kCVImageBufferYCbCrMatrixKey,kCVImageBufferYCbCrMatrix_ITU_R_709_2,kCVAttachmentMode_ShouldPropagate);
    CMVideoFormatDescriptionRef description=nullptr;
    check(CMVideoFormatDescriptionCreateForImageBuffer(nullptr,raw,&description)==noErr,"Cannot describe image");
    ImageObject format(description);
    int tick=i*p.stride();
    CMSampleTimingInfo timing{p.time(std::min(p.stride(),p.ticks-tick)),p.time(tick),kCMTimeInvalid};
    CMSampleBufferRef sample=nullptr;
    check(CMSampleBufferCreateReadyWithImageBuffer(nullptr,raw,description,&timing,&sample)==noErr,
          "Cannot create timed image");
    ImageObject item(sample);
    bool ok=[input appendSampleBuffer:sample];
    movieCheck(ok,writer.error,"Movie encoder rejected a frame");
}

inline NSDictionary *exportMovie(const fs::path &source,NSDictionary *options,const fs::path &target,
        NSString *expected,const std::function<bool()> &cancel,const std::function<void(int,int)> &progress) {
    auto begin=Clock::now();
    StoredRange range(source);
    check(!expected || [range.identity isEqual:expected],"The range changed. Reopen the folder.");
    MoviePlan p(@{@"width":@(range.w),@"height":@(range.h),@"fps":range.fps,@"start":@(range.first),
                  @"end":@(range.end),@"step":@(range.step)},options);
    NSMutableDictionary *report=[p.report() mutableCopy];
    report[@"identity"]=range.identity;
    report[@"dry_run"]=@(target.empty());
    if (!target.empty()) {
        check(!fs::exists(fs::symlink_status(target)),"Choose a new movie name. Existing files are never replaced.");
        check([name(target).pathExtension.lowercaseString isEqual:p.ext],"Movie extension does not match the codec.");
        auto parent=target.has_parent_path()?target.parent_path():fs::path(".");
        check(fs::is_directory(parent),"Choose an existing parent folder.");
        for (auto a=fs::canonical(parent);;a=a.parent_path()) {
            check(!fs::equivalent(source,a),"Save the movie outside the source range.");
            if (a==a.root_path()) break;
        }
    }
    auto checkpoint=[&]{ check(!cancel(),"Movie export cancelled"); };
    auto folder=[&](int i){ return source/("frame-"+std::to_string(p.first+i*p.step)); };
    // Validate every manifest before opening the writer. Pin the selected
    // image digest for drawTile's read without retaining decoded frames.
    auto sources=[NSMutableArray arrayWithCapacity:p.count];
    for (int i=0;i<p.count;++i) { @autoreleasepool {
        checkpoint();
        auto files=range.verify(folder(i),p.first+i*p.step);
        NSString *key=files[@"frame.png"]?@"frame.png":@"frame.rgba";
        [sources addObject:@{key:files[key]}];
        if (i%std::max(1,p.count/200)==0 || i+1==p.count) progress(i+1,p.count);
    }}
    checkpoint();
    if (target.empty()) return report;
    Staging stage(target);
    auto file=stage.dir/target.filename();
    NSError *error=nil;
    AVAssetWriter *writer=[[AVAssetWriter alloc] initWithURL:[NSURL fileURLWithPath:name(file)]
        fileType:p.h264?AVFileTypeMPEG4:AVFileTypeQuickTimeMovie error:&error];
    movieCheck(writer!=nil,error,"Cannot create movie writer");
    writer.movieTimeScale=p.num;
    NSMutableDictionary *settings=[@{AVVideoCodecKey:p.h264?AVVideoCodecTypeH264:
            [p.codec isEqual:@"prores4444"]?AVVideoCodecTypeAppleProRes4444:AVVideoCodecTypeAppleProRes422,
        AVVideoWidthKey:@(p.w),AVVideoHeightKey:@(p.h),
        AVVideoColorPropertiesKey:@{AVVideoColorPrimariesKey:AVVideoColorPrimaries_ITU_R_709_2,
            AVVideoTransferFunctionKey:(__bridge NSString *)kCVImageBufferTransferFunction_sRGB,
            AVVideoYCbCrMatrixKey:AVVideoYCbCrMatrix_ITU_R_709_2}} mutableCopy];
    if (p.h264) {
        int rate=int(std::clamp(double(p.w)*p.h*p.num/p.den*.6,1500000.,160000000.));
        settings[AVVideoCompressionPropertiesKey]=@{AVVideoAverageBitRateKey:@(rate),
            AVVideoAllowFrameReorderingKey:@NO,AVVideoProfileLevelKey:AVVideoProfileLevelH264HighAutoLevel};
    }
    check([writer canApplyOutputSettings:settings forMediaType:AVMediaTypeVideo],"Unsupported movie settings");
    AVAssetWriterInput *input=[[AVAssetWriterInput alloc] initWithMediaType:AVMediaTypeVideo outputSettings:settings];
    input.mediaTimeScale=p.num;
    check([writer canAddInput:input],"This movie encoder is unavailable.");
    [writer addInput:input];
    bool started=[writer startWriting];
    movieCheck(started,writer.error,"Cannot start movie writer");
    try {
        [writer startSessionAtSourceTime:kCMTimeZero];
        for (int i=0;i<p.count;++i) { @autoreleasepool {
            checkpoint();
            auto wait=Clock::now();
            while (!input.readyForMoreMediaData) {
                checkpoint();
                movieCheck(writer.status==AVAssetWriterStatusWriting,writer.error,"Movie writer stopped");
                check(elapsed(wait)<30,"Movie encoder timed out");
                std::this_thread::sleep_for(std::chrono::milliseconds(2));
            }
            appendMovieFrame(input,writer,p,i,folder(i),sources[i]);
            if (i%std::max(1,p.count/200)==0 || i+1==p.count) progress(p.count+i+1,p.count);
        }}
        [writer endSessionAtSourceTime:p.time(p.ticks)];
        [input markAsFinished];
        auto finished=dispatch_semaphore_create(0);
        [writer finishWritingWithCompletionHandler:^{dispatch_semaphore_signal(finished);}];
        auto wait=Clock::now();
        while (dispatch_semaphore_wait(finished,dispatch_time(DISPATCH_TIME_NOW,50000000))) {
            checkpoint();
            check(elapsed(wait)<60,"Movie finalisation timed out");
        }
        movieCheck(writer.status==AVAssetWriterStatusCompleted,writer.error,"Cannot finish movie");
    } catch (...) {
        if (writer.status==AVAssetWriterStatusWriting) [writer cancelWriting];
        throw;
    }
    auto size=fs::file_size(file);
    check(size>0 && [StoredRange(source).identity isEqual:range.identity],"Movie source changed");
    checkpoint();
    check(renamex_np(file.c_str(),target.c_str(),RENAME_EXCL)==0,"Cannot publish movie. Choose a new filename.");
    report[@"bytes"]=@(size);
    report[@"files"]=@[name(target.filename())];
    report[@"export_ms"]=@(elapsed(begin)*1000);
    return report;
}
}
