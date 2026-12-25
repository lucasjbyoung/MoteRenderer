#pragma once
#include "scene_import.h"

namespace mote::exchange {
// The converter sees a copy of a single linear frame and validated settings.
// Return independent bytes so callers never depend on the scratch directory.
inline NSDictionary *finish(NSData *pixels,NSUInteger w,NSUInteger h,NSDictionary *args,bool (^cancelled)()) {
    auto settings=resolvedOptions(@"finish",args);
    check(w && w<=16384 && h && h<=16384 && w*h<=[controls()[@"max_pixels"] unsignedIntValue] &&
          pixels.length==w*h*16,"Expected a complete linear RGBA frame");
    BlenderScratch scratch;
    auto folder=scratch.folder;
    auto path=[&](NSString *name){ return [folder stringByAppendingPathComponent:name]; };
    NSDictionary *spec=@{@"width":@(w),@"height":@(h),@"settings":settings};
    NSData *request=[NSJSONSerialization dataWithJSONObject:spec options:0 error:nullptr];
    check([request writeToFile:path(@"request.json") atomically:NO] &&
          [pixels writeToFile:path(@"source.rgba") atomically:NO],"Cannot stage the source film");
    runBlender(folder,@[@"--mote-finish"],
               "Finishing failed. Check Blender's OpenColorIO configuration, frame values and selected denoising device.",cancelled);
    NSData *png=dataFor(path(@"frame.png").fileSystemRepresentation,4*w*h+MiB);
    NSData *rgba=dataFor(path(@"frame.rgba").fileSystemRepresentation,pixels.length);
    NSData *report=dataFor(path(@"result.json").fileSystemRepresentation,MiB);
    id info=[NSJSONSerialization JSONObjectWithData:report options:0 error:nullptr];
    check([info isKindOfClass:NSDictionary.class] && [info[@"settings"] isEqual:settings] &&
          [info[@"width"] isEqual:@(w)] && [info[@"height"] isEqual:@(h)] &&
          png.length>8 && !memcmp(png.bytes,"\x89PNG\r\n\x1a\n",8) && rgba.length==pixels.length,
          "Incomplete finishing result");
    return @{@"frame.png":png,@"frame.rgba":rgba,@"result.json":report};
}
}
