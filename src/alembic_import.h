#pragma once
#include "cache_reader.h"

namespace mote::exchange::abc {
inline NSDictionary *read(Model &model,bool (^cancelled)()) {
    bool animated=[model.options[@"mode"] isEqual:@"animation"];
    check(animated || [model.options[@"fps"] isEqual:@"24"],"Choose animation mode to set the Alembic frame rate");
    NSArray *rate=[model.options[@"fps"] componentsSeparatedByString:@"/"];
    auto data=runCacheReader(model,cancelled,@[[model.options[@"seconds"] stringValue] ?: @"first",
                     [@(model.scale) stringValue],model.options[@"up_axis"],model.options[@"normals"],
                     animated?rate[0]:@"0",rate.count==2?rate[1]:@"1"],false);
    check([data isKindOfClass:NSDictionary.class] && [data[@"items"] isKindOfClass:NSArray.class],
          "Invalid Alembic response");
    check(animated==(data[@"animation"]!=nil),"Alembic reader version mismatch");
    [model.names addObject:@"Clay"];
    [model.materials addObject:@{@"kind":@"diffuse",@"color":@[@.58,@.60,@.64]}];
    for (NSDictionary *item in data[@"items"]) {
        NSDictionary *mesh=item[@"mesh"];
        NSArray *points=mesh[@"vertices"];
        model.reserveGeometry(points.count,[mesh[@"indices"] count]/3);
        for (NSArray *p in (animated?item[@"bounds"]:points))
            model.bounds.include(double3{[p[0] doubleValue],[p[1] doubleValue],[p[2] doubleValue]});
        model.instance(item[@"name"],unsigned(model.meshes.count),0,item[@"transform"]);
        [model.meshes addObject:mesh];
    }
    if (animated) {
        model.extra[@"motion"]=data[@"motion"];
        [model.warnings addObject:@"Clay, with one light rig fitted to the sampled bounds. Transforms interpolate in world space."];
    } else [model.warnings addObject:@"One static polygon pose with clay and a fitted light rig. Materials and animation tracks are excluded."];
    [model.warnings addObjectsFromArray:data[@"warnings"]];
    model.extra[@"reader"]=@"Alembic Ogawa";
    for (NSString *key in @[@"start",@"end",@"seconds"]) model.extra[key]=data[key];
    model.skipped[@"hidden"]=data[@"hidden"];
    model.skipped[@"non_mesh"]=data[@"skipped"];
    return model.finish(unsigned(model.meshes.count),nil,data[@"animation"]);
}
}
