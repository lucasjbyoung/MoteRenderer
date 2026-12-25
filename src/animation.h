#pragma once
#include "exposure.h"
#include "controls.h"
#include <simd/simd.h>

namespace mote::shot {
inline void addID(NSString *name,NSMutableSet *ids) {
    if (!name) return;
    check([name isKindOfClass:NSString.class] && name.length && name.length<=128 &&
          [name rangeOfCharacterFromSet:[NSCharacterSet controlCharacterSet]].location==NSNotFound &&
          ![name containsString:@"/"] && ![name containsString:@"~"] && ![ids containsObject:name],
          "Expected unique instance id without slash, tilde or control characters");
    [ids addObject:name];
}
inline void fields(NSDictionary *doc,NSArray *required,NSArray *optional=@[]) {
    check([doc isKindOfClass:NSDictionary.class],"Expected animation record");
    for (id key in required) check(doc[key]!=nil,"Missing animation field");
    for (id key in doc) check([required containsObject:key] || [optional containsObject:key],"Unknown animation field");
}
inline NSArray *items(id data,NSUInteger n) {
    check([data isKindOfClass:NSArray.class] && [data count]==n,"Invalid animation vector length");
    return data;
}
inline double real(id v,double low=-1000000,double high=1000000) {
    check([v isKindOfClass:NSNumber.class] && CFGetTypeID((__bridge CFTypeRef)v)!=CFBooleanGetTypeID(),
          "Expected animation number");
    double x=[v doubleValue];
    check(x>=low && x<=high,"Animation number outside range");
    return x;
}
inline int integer(id v,int low=-1000000,int high=1000000) {
    double x=real(v,low,high);
    check(x==int(x),"Expected integer frame or rate");
    return int(x);
}
inline simd_double3 xyz(NSArray *v,double lo=-1e20,double hi=1e20) {
    items(v,3);
    return {real(v[0],lo,hi),real(v[1],lo,hi),real(v[2],lo,hi)};
}
inline NSArray *triple(simd_double3 v) { return @[@(v.x),@(v.y),@(v.z)]; }
struct Pose {
    simd_double3 position,scale;
    simd_quatd rotation;
    explicit Pose(NSArray *v) {
        items(v,4);
        simd_double3x3 basis={xyz(v[0]),xyz(v[1]),xyz(v[2])};
        position=xyz(v[3]);
        for (int i=0;i<3;i++) {
            scale[i]=simd_length(basis.columns[i]);
            check(scale[i]>1e-12,"Zero scale in animation");
            basis.columns[i]/=scale[i];
        }
        for (int i=0;i<3;i++)
            check(fabs(simd_dot(basis.columns[i],basis.columns[(i+1)%3]))<1.e-5,"Sheared animation key");
        if (simd_determinant(basis)<0) {
            scale.z=-scale.z;
            basis.columns[2]=-basis.columns[2];
        }
        rotation=simd_normalize(simd_quaternion(basis));
    }
    NSArray *mix(const Pose &b,double t) const {
        auto r=simd_matrix3x3(simd_slerp(rotation,b.rotation,t));
        auto s=scale+(b.scale-scale)*t;
        return @[triple(r.columns[0]*s.x),triple(r.columns[1]*s.y),triple(r.columns[2]*s.z),
                 triple(position+(b.position-position)*t)];
    }
};

struct Track {
    NSString *table,*field;
    NSInteger index=-1;
    NSArray *keys;
    bool hold,pose,scalar;
    Track(NSDictionary *row,NSDictionary *doc,NSDictionary *ids,NSMutableSet *used) {
        fields(row,@[@"path",@"keys"],@[@"interpolation"]);
        NSString *path=row[@"path"];
        check([path isKindOfClass:NSString.class] && [path hasPrefix:@"/"],"Invalid track path");
        NSArray *pieces=[path componentsSeparatedByString:@"/"];
        check(pieces.count==3 || pieces.count==4,"Invalid track depth");
        table=pieces[1]; field=pieces.lastObject;
        bool camera=[table isEqual:@"camera"],object=[table isEqual:@"instances"];
        bool material=[table isEqual:@"materials"],single=[table isEqual:@"light"];
        check(camera || object || material || single || [table isEqual:@"lights"],"Unsupported track table");
        NSDictionary *target=doc[table];
        if (camera || single) check(pieces.count==3,"Expected singleton track path");
        else {
            NSArray *rows=doc[table];
            check(pieces.count==4 && [rows isKindOfClass:NSArray.class],"Expected indexed track");
            NSString *part=pieces[2];
            if (object && [part hasPrefix:@"@"]) {
                NSNumber *resolved=ids[[part substringFromIndex:1]];
                check(resolved!=nil,"Unknown instance identity");
                index=resolved.integerValue;
            } else {
                index=part.integerValue;
                check([@(index).stringValue isEqual:part] && index>=0,"Invalid track index");
            }
            check(NSUInteger(index)<rows.count,"Unknown track target");
            target=rows[index];
        }
        check([target isKindOfClass:NSDictionary.class],"Missing track target");
        NSString *binding=[NSString stringWithFormat:@"%@/%ld/%@",table,(long)index,field];
        check(![used containsObject:binding],"Duplicate animation target");
        [used addObject:binding];
        id mode=row[@"interpolation"] ?: @"linear";
        hold=[mode isEqual:@"hold"];
        check(hold || [mode isEqual:@"linear"],"Unknown interpolation");
        pose=[field isEqual:@"transform"] || [field isEqual:@"pose"];
        bool mask=[field isEqual:@"mask"];
        scalar=mask || [field isEqual:@"radius"] || [field isEqual:@"focus"];
        if (camera) {
            check([@[@"pose",@"eye",@"focus",@"radius"] containsObject:field],"Invalid camera track");
            check(!([used containsObject:@"camera/-1/eye"] && [used containsObject:@"camera/-1/pose"]),
                  "Camera pose conflicts with eye");
        } else if (object) check((mask && hold) || [field isEqual:@"transform"],"Expected transform or held mask");
        else if (material) {
            check([@[@"color",@"emission"] containsObject:field] && ![target[@"kind"] isEqual:@"open_pbr_surface"] &&
                  (![field isEqual:@"emission"] || [target[@"kind"] isEqual:@"diffuse"]),"Unsupported material track");
        } else check([@[@"center",@"emission",@"intensity",@"irradiance"] containsObject:field] &&
                     target[field],"Invalid light track");
        keys=row[@"keys"];
        check([keys isKindOfClass:NSArray.class] && keys.count && keys.count<=65536,"Invalid key count");
        double prior=-INFINITY,sign=0;
        for (NSDictionary *key in keys) { @autoreleasepool {
            fields(key,@[@"time",@"value"]);
            double time=real(key[@"time"]);
            check(time>prior,"Keys must be in increasing time order");
            prior=time;
            id v=key[@"value"];
            if (pose) {
                Pose p(v);
                check(hold || !sign || p.scale.z*sign>0,"Transform changes handedness between keys");
                if (camera) check(fabs(p.scale.z-1)<1.e-5,"Camera pose requires unit back axis");
                sign=p.scale.z;
            } else if (mask) integer(v,0,255);
            else if (scalar) real(v,0,1e20);
            else if (camera || [field isEqual:@"center"]) xyz(v);
            else xyz(v,0,[field isEqual:@"color"]?1:1e20);
        }}
    }
    id sample(double time) const {
        NSUInteger lo=0,hi=keys.count;
        while (lo<hi) {
            NSUInteger mid=(lo+hi)/2;
            if ([keys[mid][@"time"] doubleValue]<=time) lo=mid+1;
            else hi=mid;
        }
        NSDictionary *a=keys[lo?lo-1:0];
        id v=a[@"value"];
        double t0=[a[@"time"] doubleValue];
        if (!lo || lo==keys.count || time==t0 || hold) return v;
        NSDictionary *b=keys[lo];
        id w=b[@"value"];
        double t=(time-t0)/([b[@"time"] doubleValue]-t0);
        if (pose) return Pose(v).mix(Pose(w),t);
        if (scalar) return @([v doubleValue]+([w doubleValue]-[v doubleValue])*t);
        return triple(xyz(v)+(xyz(w)-xyz(v))*t);
    }
};

// Compile targets and validate all keys once. Only animated tables and rows
// are copied at evaluation. Static mesh, texture and graph arrays stay shared.
struct Clip {
    NSDictionary *base;
    NSArray *rate;
    int start,end,step;
    double time;
    Shutter shutter;
    bool instancesOnly=true;
    std::vector<Track> tracks;
    explicit Clip(NSDictionary *doc) {
        check([doc isKindOfClass:NSDictionary.class],"Expected a scene with animation");
        NSDictionary *a=doc[@"animation"];
        fields(a,@[@"start",@"end",@"tracks"],@[@"frame",@"fps",@"step",@"shutter"]);
        if (NSDictionary *window=a[@"shutter"]) {
            fields(window,@[@"open",@"close"],@[@"slices",@"pattern"]);
            shutter.open=real(window[@"open"],-10,10);
            shutter.close=real(window[@"close"],shutter.open,10);
            shutter.slices=integer(window[@"slices"] ?: @8,1,256);
            id pattern=window[@"pattern"] ?: @"stratified";
            shutter.midpoint=[pattern isEqual:@"midpoint"];
            check(shutter.midpoint || [pattern isEqual:@"stratified"],"Unsupported shutter pattern");
        }
        start=integer(a[@"start"]); end=integer(a[@"end"]); step=integer(a[@"step"] ?: @1,1,2000000);
        check(start<=end,"Inverted frame range");
        time=real(a[@"frame"] ?: a[@"start"],start,end);
        rate=items(a[@"fps"] ?: @[@24,@1],2);
        for (id n in rate) integer(n,1,1000000);
        NSMutableDictionary *scene=[doc mutableCopy];
        [scene removeObjectForKey:@"animation"];
        base=scene;
        NSArray *instances=scene[@"instances"];
        check([instances isKindOfClass:NSArray.class],"Missing animation instances");
        auto ids=[NSMutableDictionary dictionary];
        auto names=[NSMutableSet set];
        for (NSUInteger i=0;i<instances.count;i++) {
            NSDictionary *item=instances[i];
            check([item isKindOfClass:NSDictionary.class],"Invalid instance");
            if (NSString *name=item[@"id"]) { addID(name,names); ids[name]=@(i); }
        }
        NSArray *rows=a[@"tracks"];
        check([rows isKindOfClass:NSArray.class] && rows.count<=65536,"Invalid animation tracks");
        auto used=[NSMutableSet set];
        for (id row in rows) {
            tracks.emplace_back(row,base,ids,used);
            instancesOnly&=[tracks.back().table isEqual:@"instances"];
        }
    }
    // Start with a validated native prototype. No JSON mesh, image or
    // shader decoding is needed when only instance bindings move.
    Snapshot retime(const Snapshot &prototype,double frame) const {
        check(instancesOnly,"Expected instance-only clip");
        Snapshot s=prototype;
        for (const auto &track:tracks) {
            auto &instance=s.geometry.instances.at(track.index);
            id value=track.sample(frame);
            if (track.pose) {
                NSArray *columns=value;
                auto axis=[](NSArray *v) {
                    auto a=xyz(v);
                    return vec(float(a.x),float(a.y),float(a.z));
                };
                instance.x=axis(columns[0]); instance.y=axis(columns[1]);
                instance.z=axis(columns[2]); instance.p=axis(columns[3]);
            } else instance.mask=[value unsignedIntValue];
        }
        return s;
    }
    NSDictionary *at(double frame) const {
        check(frame>=start && frame<=end,"Frame outside authored range");
        return sample(frame);
    }
    // Shutter times can fall outside the output range. Tracks hold beyond their last key.
    NSDictionary *sample(double frame) const {
        NSMutableDictionary *scene=[base mutableCopy];
        for (const auto &track:tracks) {
            id table=scene[track.table];
            if (table==base[track.table]) scene[track.table]=table=[table mutableCopy];
            NSMutableDictionary *target=table;
            if (track.index>=0) {
                NSMutableArray *rows=table;
                target=[rows[track.index] mutableCopy];
                rows[track.index]=target;
            }
            id value=track.sample(frame);
            if ([track.field isEqual:@"pose"]) {
                NSArray *columns=value;
                target[@"right"]=columns[0]; target[@"up"]=columns[1];
                target[@"forward"]=triple(-xyz(columns[2])); target[@"eye"]=columns[3];
            } else target[track.field]=value;
        }
        return scene;
    }
};
}
