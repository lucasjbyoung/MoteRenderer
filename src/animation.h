#pragma once
#include "exposure.h"
#include "particles.h"
#include "controls.h"
#include <simd/simd.h>

namespace mote { Snapshot decodeSnapshot(id root); }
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
    bool hold,pose,scalar,mesh,normals;
    Track(NSDictionary *row,NSDictionary *doc,NSDictionary *ids,NSMutableSet *used) {
        fields(row,@[@"path",@"keys"],@[@"interpolation"]);
        NSString *path=row[@"path"];
        check([path isKindOfClass:NSString.class] && [path hasPrefix:@"/"],"Invalid track path");
        NSArray *pieces=[path componentsSeparatedByString:@"/"];
        check(pieces.count>=3 && pieces.count<=5,"Invalid track depth");
        table=pieces[1]; field=pieces.lastObject;
        mesh=[table isEqual:@"meshes"];
        normals=mesh && pieces.count==5 && [pieces[3] isEqual:@"normals"] && [field isEqual:@"values"];
        if (normals) field=@"normals/values";
        bool camera=[table isEqual:@"camera"],object=[table isEqual:@"instances"];
        bool material=[table isEqual:@"materials"],single=[table isEqual:@"light"];
        check(mesh || camera || object || material || single || [table isEqual:@"lights"],"Unsupported track table");
        NSDictionary *target=doc[table];
        if (camera || single) check(pieces.count==3,"Expected singleton track path");
        else {
            NSArray *rows=doc[table];
            check((pieces.count==4 || normals) && [rows isKindOfClass:NSArray.class],"Expected indexed track");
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
        NSUInteger vectorCount=0;
        if (mesh) {
            check(normals || [field isEqual:@"vertices"],"Expected mesh positions or normal values");
            NSDictionary *attribute=normals?target[@"normals"]:target;
            check([attribute isKindOfClass:NSDictionary.class],"Missing normal binding");
            NSArray *values=attribute[normals?@"values":@"vertices"];
            check([values isKindOfClass:NSArray.class] && values.count,"A deformation track needs an unpacked base array");
            vectorCount=values.count;
        } else if (camera) {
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
        NSArray *previous=nil;
        for (NSDictionary *key in keys) { @autoreleasepool {
            fields(key,@[@"time",@"value"]);
            double time=real(key[@"time"]);
            check(time>prior,"Keys must be in increasing time order");
            prior=time;
            id v=key[@"value"];
            if (mesh) {
                NSArray *values=items(v,vectorCount);
                for (NSUInteger i=0;i<vectorCount;++i) {
                    auto r=xyz(values[i]);
                    if (normals) {
                        check(fabs(simd_length(r)-1.)<.002,"Expected unit normal key");
                        if (!hold && previous)
                            check(simd_dot(simd_normalize(r),simd_normalize(xyz(previous[i])))>-.99999,
                                  "Opposite normal keys require hold interpolation");
                    }
                }
                previous=values;
            } else if (pose) {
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
        if (mesh) {
            NSArray *from=v,*to=w;
            auto result=[NSMutableArray arrayWithCapacity:from.count];
            for (NSUInteger i=0;i<from.count;++i) {
                auto p=xyz(from[i]);
                auto r=p+(xyz(to[i])-p)*t;
                [result addObject:triple(normals?simd_normalize(r):r)];
            }
            return result;
        }
        if (pose) return Pose(v).mix(Pose(w),t);
        if (scalar) return @([v doubleValue]+([w doubleValue]-[v doubleValue])*t);
        return triple(xyz(v)+(xyz(w)-xyz(v))*t);
    }
};

inline Points readPoints(NSDictionary *entry,NSDictionary *scene,int start,NSArray *rate) {
    Points cloud;
    if (!entry) return cloud;
    fields(entry,@[@"prototypes",@"ids",@"indices",@"positions",@"radii"],
           @[@"origin",@"velocities",@"orientations",@"angular_velocities",@"births",@"deaths"]);
    cloud.origin=real(entry[@"origin"] ?: @(start));
    cloud.secondsPerFrame=[rate[1] doubleValue]/[rate[0] doubleValue];
    NSArray *prototypes=entry[@"prototypes"],*names=entry[@"ids"];
    check([prototypes isKindOfClass:NSArray.class] && prototypes.count>0 && prototypes.count<=65536,
          "Expected 1 to 65536 point prototypes");
    check([names isKindOfClass:NSArray.class] && names.count>0 && names.count<=1000000,"Expected 1 to 1000000 points");
    NSArray *meshes=scene[@"meshes"],*materials=scene[@"materials"];
    check([meshes isKindOfClass:NSArray.class] && [materials isKindOfClass:NSArray.class],"Missing point geometry");
    for (NSDictionary *p in prototypes) {
        fields(p,@[@"mesh",@"material"],@[@"basis"]);
        auto proto=identity(integer(p[@"mesh"],0,INT_MAX),integer(p[@"material"],0,INT_MAX));
        check(proto.mesh<meshes.count && proto.material<materials.count,"Invalid particle mesh or material");
        if (NSArray *basis=p[@"basis"]) {
            items(basis,3);
            auto column=[&](int i) {
                auto a=xyz(basis[i]);
                return vec(float(a.x),float(a.y),float(a.z));
            };
            proto.x=column(0); proto.y=column(1); proto.z=column(2);
            check(std::abs(dot(proto.x,cross(proto.y,proto.z)))>1.e-12,"Singular prototype basis");
        }
        cloud.prototypes.push_back(proto);
    }
    for (NSString *key in @[@"indices",@"positions",@"radii",@"velocities",@"orientations",
                             @"angular_velocities",@"births",@"deaths"])
        if (entry[key]) items(entry[key],names.count);
    cloud.particles.reserve(names.count);
    for (NSUInteger i=0;i<names.count;++i) { @autoreleasepool {
        Particle p;
        double number=real(names[i],0,UINT_MAX);
        check(number==floor(number),"Point IDs must be unsigned integers");
        p.id=uint(number);
        p.prototype=integer(entry[@"indices"][i],0,int(prototypes.count)-1);
        p.radius=real(entry[@"radii"][i],1.e-12,1.e10);
        p.position=xyz(entry[@"positions"][i]);
        if (entry[@"velocities"]) p.velocity=xyz(entry[@"velocities"][i]);
        if (entry[@"angular_velocities"]) p.spin=xyz(entry[@"angular_velocities"][i]);
        if (entry[@"orientations"]) {
            NSArray *q=items(entry[@"orientations"][i],4);
            simd_double4 v={real(q[0]),real(q[1]),real(q[2]),real(q[3])};
            check(fabs(simd_length(v)-1)<1.e-5,"Expected a unit XYZW quaternion");
            p.orientation=simd_quaternion(simd_normalize(v));
        }
        if (entry[@"births"]) p.birth=real(entry[@"births"][i]);
        if (entry[@"deaths"]) p.death=real(entry[@"deaths"][i]);
        check(p.birth<p.death,"Point death must follow birth");
        cloud.particles.push_back(p);
    }}
    auto &rows=cloud.particles;
    std::sort(rows.begin(),rows.end(),[](const Particle &a,const Particle &b){ return a.id<b.id; });
    for (size_t i=1;i<rows.size();++i) check(rows[i-1].id!=rows[i].id,"Duplicate point ID");
    return cloud;
}

// Prebake bounded local samples once per clip. Blend optical coefficients
// (through their common density multiplier), never transmittance or images.
struct DensityTrack {
    struct Key {
        double time;
        std::vector<float> cells,temperatures;
        std::vector<float3> radiance;
        std::vector<simd_double3> vectors;
    };
    std::vector<Key> keys;
    bool hold=false;
    bool moving=false,follow=false,bakedRadiance=false,independent=false;
    double velocityScale=1;
    int rateNum=24,rateDen=1;
    simd_double3 wind={},boxSize={};
    std::vector<simd_double3> velocities;
    void compile(NSDictionary *curve,NSDictionary *medium,NSArray *fps,size_t &remaining);
    void transport(DensityField &s,const Medium &medium,const Key &a,const Key &b,double mix,double frame) const;
    void apply(DensityField &s,const Medium &medium,double time) const {
        if (keys.empty()) return;
        auto it=std::upper_bound(keys.begin(),keys.end(),time,
            [](double t,const Key &key){return t<key.time;});
        const auto &a=it==keys.begin()?keys.front():*(it-1);
        const auto &b=it==keys.end() || it==keys.begin() || a.time==time ? a : *it;
        double w=hold || a.time==b.time ? 0. : (time-a.time)/(b.time-a.time);
        check(s.density.size()==a.cells.size(),"Changed density grid");
        s.densityTime={time,a.time,b.time,w,keys.size(),hold};
        if (moving || follow) return transport(s,medium,a,b,w,time);
        for (size_t i=0;i<a.cells.size();++i) {
            double x=a.cells[i],y=b.cells[i];
            s.density[i]=float(x+(y-x)*w)*s.densityScale;
        }
    }
    // A CLI frame is a standalone, editable, static v1 grid.
    void bake(NSMutableDictionary *scene,double frame,bool nested) const;
};

// A prescribed height field on a flat mesh. The rest level never comes from
// a previous pose, including when retiming the shutter or the motion pass.
struct WaveTrack {
    struct Term { double kx,kz,amplitude,phase; int cycles; };
    std::vector<Term> terms;
    uint mesh=0;
    int start=0,period=1;
    double scale=1,level=0;
    bool reverse=false;
    void compile(NSDictionary *spec,NSDictionary *scene,int first);
    double fraction(double frame) const {
        double t=std::fmod((frame-start)*(reverse?-1:1),double(period));
        return t==0 ? 0 : (t<0?t+period:t)/period;
    }
    void apply(Snapshot &s,double frame) const;
    void bake(NSMutableDictionary *scene,double frame) const;
    NSDictionary *stats(const Snapshot &s,double frame) const;
};

// Compile targets and validate all keys once. Only animated tables and rows
// are copied at evaluation. Static mesh, texture and graph arrays stay shared.
struct Clip {
    NSDictionary *base;
    NSArray *rate;
    int start,end,step;
    double time;
    Shutter shutter;
    Points points;
    WaveTrack waves;
    DensityTrack density,secondDensity;
    void applyFields(Snapshot &s,double frame) const {
        if (!waves.terms.empty()) waves.apply(s,frame);
        density.apply(s,s.settings.medium,frame);
        secondDensity.apply(s.secondField,s.settings.second,frame);
        // Re-evaluate the tie-breaker after transport, as in a baked pose.
        s.orderFogPose();
    }
    size_t baseCount;
    bool instancesOnly=true,deforms=false;
    std::vector<Track> tracks;
    explicit Clip(NSDictionary *doc) {
        check([doc isKindOfClass:NSDictionary.class],"Expected a scene with animation");
        if ([doc[@"meshes"] isKindOfClass:NSArray.class])
            for (id mesh in doc[@"meshes"]) if ([mesh isKindOfClass:NSDictionary.class])
                check(!mesh[@"vessel"],"Open vessels currently support static scenes only");
        NSDictionary *a=doc[@"animation"];
        fields(a,@[@"start",@"end",@"tracks"],@[@"frame",@"fps",@"step",@"shutter",@"points",@"density",@"density_pair",@"waves"]);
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
        if (a[@"density"] || a[@"density_pair"]) {
            size_t remaining=4194304;
            NSDictionary *outer=scene[@"medium"];
            check([outer isKindOfClass:NSDictionary.class],"Density keys require a local medium");
            NSDictionary *nested=outer[@"second"];
            check(!nested || [nested isKindOfClass:NSDictionary.class],"Invalid second medium");
            bool both=outer[@"density"] && nested[@"density"];
            if (NSDictionary *pair=a[@"density_pair"]) {
                fields(pair,@[],@[@"first",@"second"]);
                check(both && pair.count && !a[@"density"],
                      "Use one or both density_pair tracks on two grids without animation.density");
                if (pair[@"first"]) density.compile(pair[@"first"],outer,rate,remaining);
                if (pair[@"second"]) secondDensity.compile(pair[@"second"],nested,rate,remaining);
            } else {
                check(!both,"Use density_pair to identify the moving grids");
                density.compile(a[@"density"],outer[@"density"]?outer:nested,rate,remaining);
            }
        }
        NSArray *instances=scene[@"instances"];
        check([instances isKindOfClass:NSArray.class],"Missing animation instances");
        points=readPoints(a[@"points"],scene,start,rate);
        baseCount=instances.count;
        auto ids=[NSMutableDictionary dictionary];
        auto names=[NSMutableSet set];
        for (NSUInteger i=0;i<instances.count;i++) {
            NSDictionary *item=instances[i];
            check([item isKindOfClass:NSDictionary.class],"Invalid instance");
            if (NSString *name=item[@"id"]) {
                addID(name,names);
                check(!points.size() || ![name hasPrefix:@"point-"],"The point- ID prefix is reserved in particle scenes");
                ids[name]=@(i);
            }
        }
        NSArray *rows=a[@"tracks"];
        check([rows isKindOfClass:NSArray.class] && rows.count<=65536,"Invalid animation tracks");
        auto used=[NSMutableSet set];
        if (a[@"waves"]) {
            waves.compile(a[@"waves"],scene,start);
            deforms=true;
        }
        for (id row in rows) {
            tracks.emplace_back(row,base,ids,used);
            check(waves.terms.empty() || !tracks.back().mesh || tracks.back().index!=waves.mesh,
                  "Wave mesh already controls positions and normals");
            instancesOnly&=[tracks.back().table isEqual:@"instances"];
            deforms|=tracks.back().mesh && !tracks.back().normals;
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
        points.apply(s.geometry,baseCount,frame);
        applyFields(s,frame);
        return s;
    }
    Snapshot pose(double frame,bool handle=false) const {
        check(handle || (frame>=start && frame<=end),"Frame outside authored range");
        Snapshot s=decodeSnapshot(sample(frame));
        applyFields(s,frame);
        if (points.size()) {
            uint64_t faces=0;
            for (const auto &a:s.geometry.instances) faces+=Geometry::primitiveCount(s.geometry.meshes.at(a.mesh));
            for (const auto &p:points.particles)
                faces+=Geometry::primitiveCount(s.geometry.meshes.at(points.prototypes[p.prototype].mesh));
            check(faces<=Refinement::instanceLimit,"Too many instanced triangles or strand segments with points");
            points.apply(s.geometry,baseCount,frame);
        }
        return s;
    }
    // Explicit pose export resolves compact particles into ordinary v1 instances.
    NSDictionary *at(double frame) const {
        check(frame>=start && frame<=end,"Frame outside authored range");
        NSDictionary *result=sample(frame);
        if (!points.size() && density.keys.empty() && secondDensity.keys.empty() && waves.terms.empty()) return result;
        NSMutableDictionary *doc=[result mutableCopy];
        if (!waves.terms.empty()) waves.bake(doc,frame);
        if (!density.keys.empty()) density.bake(doc,frame,false);
        if (!secondDensity.keys.empty()) secondDensity.bake(doc,frame,true);
        if (!points.size()) return doc;
        NSMutableArray *rows=[doc[@"instances"] mutableCopy];
        auto axis=[](float3 v){ return @[@(v.x),@(v.y),@(v.z)]; };
        for (const auto &p:points.particles) { @autoreleasepool {
            auto a=points.sample(p,frame);
            [rows addObject:@{@"id":[NSString stringWithFormat:@"point-%u",p.id],
                              @"mesh":@(a.mesh),@"material":@(a.material),@"mask":@(a.mask),
                              @"transform":@[axis(a.x),axis(a.y),axis(a.z),axis(a.p)]}];
        }}
        doc[@"instances"]=rows;
        return doc;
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
            if (track.normals) {
                NSMutableDictionary *normals=[target[@"normals"] mutableCopy];
                normals[@"values"]=value;
                target[@"normals"]=normals;
            } else if ([track.field isEqual:@"pose"]) {
                NSArray *columns=value;
                target[@"right"]=columns[0]; target[@"up"]=columns[1];
                target[@"forward"]=triple(-xyz(columns[2])); target[@"eye"]=columns[3];
            } else target[track.field]=value;
        }
        return scene;
    }
};
}
