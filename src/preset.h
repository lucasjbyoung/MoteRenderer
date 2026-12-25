#pragma once
#include "navigation.h"
#include <filesystem>

namespace mote {
// Validate portable settings even without a scene. Always check dimensions
// as a pair before merging so a half override cannot inherit a stale side.
inline void dimensionPair(NSDictionary *values) {
    check(bool(values[@"width"])==bool(values[@"height"]),"Specify both width and height");
}
inline NSMutableDictionary *renderSettings(NSDictionary *values) {
    dimensionPair(values);
    auto options=resolvedOptions(@"render",values);
    if (options[@"width"]) {
        auto area=[options[@"width"] unsignedLongLongValue]*[options[@"height"] unsignedLongLongValue];
        check(area<=[controls()[@"max_pixels"] unsignedLongLongValue],"Film exceeds CLI limits");
    }
    check(![options[@"noise_permille"] unsignedIntValue] ||
          [options[@"min_spp"] unsignedIntValue]<=[options[@"spp"] unsignedIntValue],
          "Adaptive minimum exceeds the sample budget");
#ifndef MOTE_EXR
    check([options[@"aovs"] isEqual:@"none"] || ![options[@"format"] isEqual:@"images"],
          "Auxiliary images require OpenEXR, choose raw or all");
#endif
    return options;
}

inline NSDictionary *presetDocument(id doc) {
    check([doc isKindOfClass:NSDictionary.class] && [doc count]==3,"Expected a render preset");
    NSNumber *v=doc[@"version"];
    check([v isKindOfClass:NSNumber.class] && CFGetTypeID((__bridge CFTypeRef)v)!=CFBooleanGetTypeID() &&
          [v isEqual:@1],"Expected render preset version 1");
    NSString *name=doc[@"name"];
    check([name isKindOfClass:NSString.class] && name.length && name.length<=64 &&
          [name rangeOfCharacterFromSet:NSCharacterSet.controlCharacterSet].location==NSNotFound &&
          [name isEqual:[name stringByTrimmingCharactersInSet:NSCharacterSet.whitespaceAndNewlineCharacterSet]],
          "Enter a name of up to 64 characters without leading or trailing spaces");
    NSDictionary *values=doc[@"settings"];
    check([values isKindOfClass:NSDictionary.class],"Expected render settings");
    auto options=renderSettings(values);
    // Optional additions to v1 receive the same defaults as legacy renders.
    for (NSString *key in controls()[@"preset"][@"document"][@"properties"][@"settings"][@"required"])
        check(values[key]!=nil,"Incomplete render preset");
    return @{@"version":@1,@"name":name,@"settings":options};
}
inline NSDictionary *readPreset(NSString *file) {
    check(file.length,"Expected a preset file");
    std::filesystem::path path(file.fileSystemRepresentation);
    auto limit=[controls()[@"preset"][@"max_bytes"] unsignedIntegerValue];
    check(std::filesystem::is_regular_file(path) && std::filesystem::file_size(path)<=limit,
          "Expected a local preset up to 16 KiB");
    NSData *data=[NSData dataWithContentsOfFile:file];
    check(data && data.length<=limit,"Cannot read preset");
    return presetDocument([NSJSONSerialization JSONObjectWithData:data options:0 error:nullptr]);
}
inline NSDictionary *findPreset(NSString *name) {
    check(name.length,"Expected a built-in name or a preset file");
    for (NSDictionary *item in controls()[@"preset"][@"builtins"])
        if ([item[@"name"] isEqual:name]) return item;
    return readPreset(name);
}
}
