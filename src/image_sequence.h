#pragma once
#include "sequence.h"
#include "image.h"

namespace mote::shot {
// Exactly one varying numeric field makes the mapping injective, including
// on a case-insensitive volume. No interpreted path or printf syntax.
struct ImageNames {
    NSString *pattern,*format;
    int padding;
    NSNumber *renumber;
    explicit ImageNames(NSDictionary *options) {
        fields(options,@[],@[@"template",@"padding",@"first_number",@"format"]);
        NSDictionary *schema=controls()[@"export_sequence"];
        pattern=options[@"template"] ?: schema[@"template"][@"default"];
        format=options[@"format"] ?: schema[@"format"][@"default"];
        padding=integer(options[@"padding"] ?: schema[@"padding"][@"default"],1,8);
        renumber=options[@"first_number"];
        if (renumber) integer(renumber);
        check([schema[@"format"][@"enum"] containsObject:format],"Unknown image sequence format");
        check([pattern isKindOfClass:NSString.class] && pattern.length<=96 &&
              [pattern componentsSeparatedByString:@"{frame}"].count==2,
              "Include {frame} exactly once in a template of up to 96 characters.");
        auto clean=[pattern stringByReplacingOccurrencesOfString:@"{frame}" withString:@"0"];
        auto allowed=[NSCharacterSet characterSetWithCharactersInString:
            @"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-. "];
        check([clean rangeOfCharacterFromSet:allowed.invertedSet].location==NSNotFound &&
              ![clean hasPrefix:@"."] && ![clean hasPrefix:@" "] && ![clean hasSuffix:@" "] &&
              ![clean hasSuffix:@"."] && ![clean containsString:@".."],
              "Use letters A–Z, digits, dots, dashes, spaces or underscores. Omit the extension and folder.");
    }
    NSString *filename(int index,int frame) const {
        int value=renumber ? renumber.intValue+index : frame;
        NSString *digits=[NSString stringWithFormat:@"%s%0*d",value<0?"-":"",padding,std::abs(value)];
        return [[pattern stringByReplacingOccurrencesOfString:@"{frame}" withString:digits]
                stringByAppendingPathExtension:format];
    }
    // Pure name preview for the Mac sheet. Changing padding never rereads a film.
    NSDictionary *preview(NSDictionary *info) const {
        int count=integer(info[@"count"],1,100000),start=integer(info[@"start"]);
        int step=integer(info[@"step"],1,2000000);
        check(int64_t(start)+int64_t(count-1)*step<=1000000,"Invalid frame range");
        NSMutableArray *examples=[NSMutableArray array];
        for (int i=0;i<std::min(count,3);i++) {
            int index=i==2?count-1:i,frame=start+index*step;
            [examples addObject:@{@"frame":@(frame),@"name":filename(index,frame)}];
        }
        NSMutableDictionary *result=[info mutableCopy];
        result[@"template"]=pattern; result[@"padding"]=@(padding);
        result[@"numbering"]=renumber?@"consecutive":@"source";
        if (renumber) result[@"first_number"]=renumber;
        result[@"format"]=format;
        result[@"preview"]=examples;
        result[@"available"]=@([info[@"formats"] containsObject:format]);
        return result;
    }
};

inline void linearTIFF(NSData *bytes,int w,int h,const fs::path &file) {
    check(bytes.length==size_t(w)*h*16,"Invalid linear frame length");
    ImageObject space(CGColorSpaceCreateWithName(kCGColorSpaceExtendedLinearSRGB));
    ImageObject provider(CGDataProviderCreateWithCFData((__bridge CFDataRef)bytes));
    ImageObject image(CGImageCreate(w,h,32,128,size_t(w)*16,space,
        kCGBitmapFloatComponents|kCGBitmapByteOrder32Little|kCGImageAlphaNoneSkipLast,provider,nullptr,
        false,kCGRenderingIntentDefault));
    auto url=[NSURL fileURLWithPath:name(file)];
    ImageObject writer(CGImageDestinationCreateWithURL((__bridge CFURLRef)url,CFSTR("public.tiff"),1,nullptr));
    CGImageDestinationAddImage(writer,image,nullptr);
    check(CGImageDestinationFinalize(writer),"Cannot write linear TIFF");
    // Refuse silent depth reduction on other macOS encoders.
    ImageObject reader(CGImageSourceCreateWithURL((__bridge CFURLRef)url,nullptr));
    NSDictionary *props=CFBridgingRelease(CGImageSourceCopyPropertiesAtIndex(reader,0,nullptr));
    check([props[(__bridge NSString *)kCGImagePropertyDepth] intValue]==32 &&
          [props[(__bridge NSString *)kCGImagePropertyIsFloat] boolValue],"Expected floating-point TIFF");
}

// The sequence may have been moved away from its scene or rendering app.
// Re-verify the manifest and every published frame for each export.
inline NSDictionary *exportSequence(const fs::path &source,NSDictionary *options,const fs::path &target,
        bool dry,NSString *expected,const std::function<bool()> &cancel,
        const std::function<void(int,int)> &progress) {
    auto begin=Clock::now();
    StoredRange range(source);
    check(!expected || [range.identity isEqual:expected],"Sequence changed. Reopen the folder.");
    ImageNames names(options);
    if (!target.empty()) {
        check(!target.filename().empty() && !fs::exists(fs::symlink_status(target)),
              "Choose a new folder. Existing files and folders cannot be replaced.");
        auto parent=target.has_parent_path()?target.parent_path():fs::path(".");
        check(fs::is_directory(parent),"The destination parent folder does not exist.");
        for (auto p=fs::canonical(parent);;p=p.parent_path()) {
            check(!fs::equivalent(source,p),"Choose a location outside the sequence folder.");
            if (p==p.root_path()) break;
        }
    }
    check(dry || !target.empty(),"Choose an output folder");
    auto formats=[NSMutableArray arrayWithArray:controls()[@"export_sequence"][@"format"][@"enum"]];
    auto files=[NSMutableArray array];
    bool tiff=[names.format isEqual:@"tiff"];
    NSString *key=tiff?@"frame.rgba":[@"frame." stringByAppendingString:names.format];
    auto staging=dry ? nullptr : std::make_unique<Staging>(target);
    unsigned long long size=0;
    for (int i=0;i<range.count;i++) { @autoreleasepool {
        check(!cancel(),"Image sequence export cancelled");
        int frame=range.first+i*range.step;
        auto folder=source/("frame-"+std::to_string(frame));
        if (!fs::exists(fs::symlink_status(folder)))
            throw std::runtime_error("Missing frame "+std::to_string(frame)+". Finish or resume the range first.");
        auto manifest=range.verify(folder,frame);
        if (!manifest[@"frame.png"]) [formats removeObject:@"png"];
        if (!manifest[@"frame.exr"]) [formats removeObject:@"exr"];
        if (!manifest[@"frame.rgba"]) [formats removeObjectsInArray:@[@"tiff",@"rgba"]];
        else check(fs::file_size(folder/"frame.rgba")==size_t(range.w)*range.h*16,"Invalid linear frame length");
        if (!dry) {
            check(manifest[key],"Selected format is unavailable for this range.");
            NSString *leaf=names.filename(i,frame);
            auto out=staging->dir/leaf.UTF8String;
            auto path=folder/key.UTF8String;
            if (tiff) {
                auto bytes=[NSData dataWithContentsOfFile:name(path) options:NSDataReadingMappedIfSafe error:nullptr];
                check([digest(bytes) isEqual:manifest[key]],"Linear frame changed during export");
                linearTIFF(bytes,range.w,range.h,out);
            } else {
                check(fs::copy_file(path,out) && [checksum(out) isEqual:manifest[key]],"Frame changed during export");
            }
            size+=fs::file_size(out);
            [files addObject:leaf];
        }
        if (i%std::max(1,range.count/200)==0 || i+1==range.count) progress(i+1,range.count);
    }}
    check(formats.count>0,"No common output format across the range");
    auto info=@{@"start":@(range.first),@"end":@(range.end),@"step":@(range.step),@"count":@(range.count),
                @"fps":range.fps,@"width":@(range.w),@"height":@(range.h),@"formats":formats,
                @"identity":range.identity};
    NSMutableDictionary *report=[names.preview(info) mutableCopy];
    report[@"dry_run"]=@(dry);
    check(!cancel(),"Image sequence export cancelled");
    if (!dry) {
        staging->publish(target);
        report[@"files"]=files;
        report[@"bytes"]=@(size);
        report[@"export_ms"]=@(elapsed(begin)*1000);
    }
    return report;
}
}
