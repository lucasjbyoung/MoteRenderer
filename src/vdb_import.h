#pragma once
#include "cache_reader.h"

namespace mote::exchange::vdb {
// Rebuild dense arrays before snapshot validation. Packed offsets cover
// both smoke and any independent source, including its velocity.
inline NSDictionary *expandSample(NSDictionary *sample,NSArray *resolution,size_t cells) {
    check([sample isKindOfClass:NSDictionary.class] && [sample[@"resolution"] isEqual:resolution],
          "Inconsistent OpenVDB sample resolution");
    NSArray *indices=sample[@"occupied"];
    if (!indices) return sample;
    check([indices isKindOfClass:NSArray.class] && indices.count*2<cells,"Invalid OpenVDB occupancy");
    std::vector<size_t> offsets;
    offsets.reserve(indices.count);
    for (NSNumber *n in indices) {
        check([n isKindOfClass:NSNumber.class] && CFGetTypeID((__bridge CFTypeRef)n)!=CFBooleanGetTypeID() &&
              n.doubleValue==n.unsignedIntegerValue && n.unsignedIntegerValue<cells &&
              (offsets.empty() || offsets.back()<n.unsignedIntegerValue),"Invalid OpenVDB cell index");
        offsets.push_back(n.unsignedIntegerValue);
    }
    NSMutableDictionary *expanded=[sample mutableCopy];
    [expanded removeObjectForKey:@"occupied"];
    NSArray *zeroVector=@[@0,@0,@0];
    for (NSString *key in @[@"values",@"temperatures",@"radiance",@"vectors"]) {
        NSArray *packed=sample[key];
        if (!packed && ![key isEqual:@"values"]) continue;
        check([packed isKindOfClass:NSArray.class] && packed.count==offsets.size(),"Invalid packed OpenVDB field");
        id zero=([key isEqual:@"radiance"] || [key isEqual:@"vectors"])?(id)zeroVector:@0;
        auto full=[NSMutableArray arrayWithCapacity:cells];
        for (size_t i=0,j=0;i<cells;++i)
            [full addObject:j<offsets.size() && offsets[j]==i ? packed[j++] : zero];
        expanded[key]=[full copy];
    }
    return expanded;
}

inline NSDictionary *read(Model &model,bool (^cancelled)(),NSArray *files) {
    auto options=model.options;
    bool temperature=options[@"temperature_grid"]!=nil,flame=options[@"flame_grid"]!=nil;
    bool hot=temperature || flame,flow=options[@"velocity_grid"]!=nil;
    bool independent=[options[@"weighting"] isEqual:@"independent"];
    check(!independent || hot,"Independent weighting requires a temperature or flame grid");
    bool normalized=[options[@"temperature_mode"] isEqual:@"normalized"];
    check(!hot || ![options[@"grid"] isEqual:options[@"temperature_grid"]],"Choose a distinct temperature grid");
    check(!flame || (![options[@"grid"] isEqual:options[@"flame_grid"]] &&
          ![options[@"flame_grid"] isEqual:options[@"temperature_grid"]]),"Choose a distinct flame grid");
    check((flame && !temperature) || [options[@"flame_kelvin"] intValue]==3000,
          "Flame kelvin requires a flame grid without a temperature grid");
    check(temperature || !normalized,"Choose a temperature grid first");
    check(hot || [options[@"strength"] doubleValue]==.25,"Choose a temperature or flame grid first");
    int low=[options[@"kelvin_min"] intValue],high=[options[@"kelvin_max"] intValue];
    check(normalized || (low==1200 && high==3200),"Kelvin endpoints require normalized temperatures");
    check(low<high,"The Kelvin endpoints must increase");
    check(flow || ([options[@"velocity_layout"] isEqual:@"auto"] &&
          [options[@"velocity_units"] isEqual:@"world"] && [options[@"velocity_scale"] doubleValue]==1),
          "Choose a velocity grid first");
    int start=[options[@"start_frame"] intValue],spacing=[options[@"frame_step"] intValue];
    int duration=[options[@"duration"] intValue];
    check(files.count || (spacing==1 && [options[@"interpolation"] isEqual:@"linear"]),"Choose more frames to set spacing or interpolation");
    check((flow && !files.count) || duration==25,"Duration requires a single file with velocity");
    check(files.count || flow || (start==1 && [options[@"fps"] isEqual:@"24"]),"Timing requires velocity or a sequence");
    check(files.count<=15,"Expected at most 16 files");
    int end=start+(files.count?int(files.count)*spacing:duration-1);
    check(end<=1000000,"Last frame exceeds 1000000");
    NSMutableDictionary *request=[options mutableCopy];
    request[@"sparse_transfer"]=@YES;
    auto json=[NSJSONSerialization dataWithJSONObject:request options:0 error:nullptr];
    auto data=runCacheReader(model,cancelled,@[options[@"grid"],[@(model.scale) stringValue],
                                              options[@"up_axis"],options[@"sampling"],
                                              [[NSString alloc] initWithData:json encoding:NSUTF8StringEncoding]],true,files);
    NSArray *extra=data[@"additional"];
    check((!extra || [extra isKindOfClass:NSArray.class]) && extra.count==files.count && hot==(data[@"temperatures"]!=nil) &&
          flow==(data[@"vectors"]!=nil) && (!flow || data[@"velocity_layout"]) &&
          (!flame || (data[@"peak_flame"] && data[@"radiance"])),"OpenVDB reader version mismatch. Rebuild mote-vdb.");
    NSArray *resolution=data[@"resolution"];
    check([resolution isKindOfClass:NSArray.class] && resolution.count==3,"Missing OpenVDB resolution");
    size_t cells=1;
    for (NSNumber *axis in resolution) {
        check([axis isKindOfClass:NSNumber.class] && axis.intValue>=1 && axis.intValue<=64 &&
              axis.doubleValue==axis.intValue,"Invalid OpenVDB resolution");
        cells*=axis.intValue;
    }
    check(cells*(extra.count+1)<=524288,"OpenVDB frames exceed 524288 output cells in total");
    auto expand=[&](NSDictionary *sample) {
        auto full=expandSample(sample,resolution,cells);
        check(independent==(full[@"light_only_cells"]!=nil),"OpenVDB weighting mismatch. Rebuild mote-vdb.");
        return full;
    };
    data=expand(data);
    check([data[@"bounds"] count]==2,"Missing OpenVDB bounds");
    for (NSArray *p in data[@"bounds"])
        model.bounds.include(double3{[p[0] doubleValue],[p[1] doubleValue],[p[2] doubleValue]});
    auto scene=studio::fittedRig(model.bounds,options[@"view"]);
    double3 lo=model.bounds.lo,hi=model.bounds.hi;
    // The geometry system requires an instance. Keep a box for framing only.
    auto vertices=[NSMutableArray array];
    for (int i=0;i<8;++i)
        [vertices addObject:components3(double3{i&1?hi.x:lo.x,i&2?hi.y:lo.y,i&4?hi.z:lo.z})];
    scene[@"materials"]=@[@{@"kind":@"diffuse",@"color":@[@.5,@.5,@.5]}];
    scene[@"meshes"]=@[@{@"vertices":vertices,@"indices":@[@0,@2,@3,@0,@3,@1,@4,@5,@7,@4,@7,@6,
        @0,@1,@5,@0,@5,@4,@2,@6,@7,@2,@7,@3,@0,@4,@6,@0,@6,@2,@1,@3,@7,@1,@7,@5]}];
    scene[@"instances"]=@[@{@"mesh":@0,@"material":@0,@"mask":@0}];
    scene[@"environment"]=@{@"width":@1,@"height":@1,@"pixels":@[@[@.009,@.018,@.041]]};
    scene[@"lights"]=@[
        @{@"kind":@"sun",@"direction":components3(normalize(double3{-1.,.8,-.6})),@"irradiance":@[@18,@10,@5]},
        @{@"kind":@"sun",@"direction":components3(normalize(double3{1.,.1,.3})),@"irradiance":@[@1,@2.4,@5.5]}];
    scene[@"medium"]=@{@"center":data[@"center"],@"rotation":data[@"rotation"],@"size":data[@"size"],
        @"extinction":@(10./simd_reduce_max(hi-lo)),@"albedo":@.92,@"g":@.18,
        @"density":@{@"profile":@"custom",@"resolution":data[@"resolution"],@"values":data[@"values"]}};
    if (hot) {
        NSMutableDictionary *medium=[scene[@"medium"] mutableCopy];
        NSMutableDictionary *heat=[@{@"values":data[@"temperatures"],@"strength":options[@"strength"]} mutableCopy];
        if (data[@"radiance"]) heat[@"radiance"]=data[@"radiance"];
        if (independent) heat[@"weighting"]=@"independent";
        medium[@"temperature"]=heat;
        scene[@"medium"]=medium;
    }
    auto summaries=[NSMutableArray array];
    if (files.count || flow) {
        auto keys=[NSMutableArray array];
        for (NSUInteger i=0;i<=extra.count;++i) {
            NSDictionary *sample=i?expand(extra[i-1]):data;
            NSNumber *time=@(start+int(keys.count)*spacing);
            NSMutableDictionary *key=[@{@"time":time} mutableCopy];
            if (keys.count) for (NSString *field in @[@"values",@"temperatures",@"radiance",@"vectors"])
                if (sample[field]) key[field]=sample[field];
            [keys addObject:key];
            NSMutableDictionary *stats=[@{@"time":time} mutableCopy];
            for (NSString *field in @[@"active_voxels",@"active_tiles",@"peak",@"peak_kelvin",@"peak_flame",
                                       @"peak_speed",@"velocity_layout",@"velocity_tag",@"light_only_cells"])
                if (sample[field]) stats[field]=sample[field];
            [summaries addObject:stats];
        }
        NSMutableDictionary *track=[@{@"keys":keys,@"interpolation":options[@"interpolation"]} mutableCopy];
        if (flow) track[@"velocity"]=@{@"vectors":data[@"vectors"],@"scale":options[@"velocity_scale"]};
        if (hot) track[@"temperature_transport"]=@"follow";
        NSArray *rate=[options[@"fps"] componentsSeparatedByString:@"/"];
        scene[@"animation"]=@{@"start":@(start),@"end":@(end),@"frame":@(start),@"tracks":@[],@"density":track,
                              @"fps":@[@([rate[0] intValue]),@(rate.count==2?[rate[1] intValue]:1)]};
    }
    auto snapshot=decodeSnapshot(scene);
    configureRender(snapshot,resolvedOptions(@"render",@{}));
    NSMutableDictionary *report=[data mutableCopy];
    [report removeObjectsForKeys:@[@"values",@"temperatures",@"radiance",@"vectors",@"additional"]];
    if (summaries.count) report[@"frames"]=summaries;
    report[@"settings"]=options;
    report[@"metres_per_unit"]=@(model.scale);
    report[@"maps"]=@[];
    if ([data[@"reduced"] boolValue]) [model.warnings addObject:@"Fit averaged the grid. Fine detail may soften."];
    if ([data[@"grids"] count]>1 && !hot && !flow) [model.warnings addObject:@"Only the selected grid is imported as density."];
    if (flow) [model.warnings addObject:independent
        ? @"Velocity moves fields inside the shared box. Outflow leaves the box."
        : @"Velocity moves smoke inside the shared density bounds. Outflow leaves the box."];
    if (independent) [model.warnings addObject:@"Independent light includes the selected scalar grids, even where smoke is absent."];
    else if (flame) [model.warnings addObject:@"Flame weights thermal emission only where smoke has density."];
    report[@"warnings"]=model.warnings.array;
    return @{@"snapshot":scene,@"report":report};
}
}
