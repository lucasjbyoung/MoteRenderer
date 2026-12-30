#pragma once
#include "cache_reader.h"

namespace mote::exchange::vdb {
inline NSDictionary *read(Model &model,bool (^cancelled)()) {
    auto options=model.options;
    auto data=runCacheReader(model,cancelled,@[options[@"grid"],[@(model.scale) stringValue],
                                              options[@"up_axis"],options[@"sampling"]],true);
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
    auto snapshot=decodeSnapshot(scene);
    configureRender(snapshot,resolvedOptions(@"render",@{}));
    NSMutableDictionary *report=[data mutableCopy];
    [report removeObjectForKey:@"values"];
    report[@"settings"]=options;
    report[@"metres_per_unit"]=@(model.scale);
    report[@"maps"]=@[];
    if ([data[@"reduced"] boolValue]) [model.warnings addObject:@"Fit averaged the grid. Fine detail may soften."];
    if ([data[@"grids"] count]>1) [model.warnings addObject:@"Only the selected grid is imported as density."];
    report[@"warnings"]=model.warnings.array;
    return @{@"snapshot":scene,@"report":report};
}
}
