#pragma once
#include "render_options.h"

namespace mote {
Snapshot decodeSnapshot(id root);

inline NSMutableDictionary *resolvedOptions(NSString *section,NSDictionary *args) {
    NSDictionary *registry=controls()[section];
    auto values=[NSMutableDictionary dictionary];
    for (NSString *key in args) check(registry[key]!=nil,"Unknown control");
    for (NSString *key in registry) {
        NSDictionary *spec=registry[key];
        id value=args[key] ?: spec[@"default"];
        if (!value) continue;
        if (spec[@"enum"]) check([spec[@"enum"] containsObject:value],"Unknown control value");
        else if ([spec[@"type"] isEqual:@"string"]) {
            check([value isKindOfClass:NSString.class] && [value length]>0 &&
                  [value length]<=[spec[@"maxLength"] unsignedIntegerValue] &&
                  [value rangeOfCharacterFromSet:NSCharacterSet.controlCharacterSet].location==NSNotFound,
                  "Expected a nonempty control string within the length limit");
        } else {
            check([value isKindOfClass:NSNumber.class] && CFGetTypeID((__bridge CFTypeRef)value)!=CFBooleanGetTypeID(),
                  "Expected numeric control");
            double v=[value doubleValue];
            check(v>=[spec[@"minimum"] doubleValue] && v<=[spec[@"maximum"] doubleValue] &&
                  (![spec[@"type"] isEqual:@"integer"] || floor(v)==v),"Control outside supported range");
        }
        values[key]=value;
    }
    return values;
}

inline NSArray *components3(double3 v) { return @[@(v.x),@(v.y),@(v.z)]; }
inline double3 asDouble(float3 v) { return {v.x,v.y,v.z}; }
inline float3 asFloat(double3 v) { return {float(v.x),float(v.y),float(v.z)}; }

struct Framing {
    double3 lo={INFINITY,INFINITY,INFINITY},hi=-lo;
    void include(double3 p) { lo=simd_min(lo,p); hi=simd_max(hi,p); }
    double3 centre() const { return (lo+hi)*.5; }
    double radius() const { return length(hi-lo)*.5; }
    double distance(double w,double h) const {
        // Fit the entire bounding sphere including the near hemisphere.
        double half=std::min(w,h);
        return 1.08*radius()*sqrt(1+half*half)/half;
    }
};
// Build once on the viewport worker. Only referenced vertices contribute.
// The CLI keeps its one-shot scan and does not allocate a per-instance table.
struct ViewBounds {
    Framing scene;
    std::vector<Framing> objects;
};
inline Framing measureBounds(const Geometry &g,NSNumber *target,ViewBounds *cache=nullptr) {
    Framing bounds;
    if (cache) cache->objects.resize(g.instances.size());
    for (uint i=0;i<g.instances.size();++i) {
        const auto &a=g.instances[i];
        if (target && i!=target.unsignedIntValue) continue;
        if (!a.mask || (a.hidden&CameraRayMask)) continue;
        auto mesh=g.meshes[a.mesh];
        Framing part;
        if (mesh.shape==LinearStrands) {
            auto span=Geometry::radialSpan(a);
            for (uint j=0;j<mesh.count;j+=3) {
                auto p=g.vertices.data()+mesh.firstVertex+j;
                for (uint k=0;k<2;++k) {
                    auto centre=point(a,p[k]),r=span*p[2][k];
                    part.include(asDouble(centre-r)); part.include(asDouble(centre+r));
                }
            }
        } else if (mesh.shape) {
            auto span=simd_abs(a.x)+simd_abs(a.y);
            if (mesh.shape==UnitSphere) span+=simd_abs(a.z);
            part.include(asDouble(a.p-span));
            part.include(asDouble(a.p+span));
        }
        for (size_t j=0;j<3ull*mesh.triangles;++j)
            part.include(asDouble(point(a,g.vertices[mesh.firstVertex+g.indices[mesh.index+j]])));
        if (cache) cache->objects[i]=part;
        bounds.include(part.lo); bounds.include(part.hi);
    }
    return bounds;
}
inline Framing boundsForView(const Geometry &g,NSNumber *target,const ViewBounds *cache=nullptr) {
    Framing bounds;
    if (!cache) bounds=measureBounds(g,target);
    else if (!target) bounds=cache->scene;
    else if (target.unsignedIntValue<cache->objects.size()) bounds=cache->objects[target.unsignedIntValue];
    check(std::isfinite(bounds.radius()) && bounds.radius()>0,"No visible geometry to frame");
    return bounds;
}
inline NSDictionary *cameraRecord(Camera c) {
    NSMutableDictionary *record=[@{@"eye":components3(asDouble(c.eye)),@"forward":components3(asDouble(c.forward)),
             @"right":components3(asDouble(c.right)),@"up":components3(asDouble(c.up)),
             @"focus":@(double(c.focus)),@"radius":@(double(c.radius)),
             @"shift":@[@(double(c.shiftX)),@(double(c.shiftY))]} mutableCopy];
    if (c.nearClip) record[@"near_clip"]=@(double(c.nearClip));
    if (c.farClip) record[@"far_clip"]=@(double(c.farClip));
    return record;
}

// Re-orthogonalise after each rotation. Retain the camera's handedness,
// authored field of view and aspect ratio even after thousands of gestures.
inline Camera navigate(Camera c,const Geometry &geometry,NSDictionary *options,const ViewBounds *cache=nullptr) {
    NSString *mode=options[@"frame"];
    bool fit=![mode isEqual:@"keep"];
    check([mode isEqual:@"selection"]==(options[@"target"]!=nil),"Only frame selection requires target");
    if (!fit && ![options[@"yaw"] doubleValue] && ![options[@"pitch"] doubleValue] &&
        ![options[@"pan_x"] doubleValue] && ![options[@"pan_y"] doubleValue] &&
        [options[@"dolly"] doubleValue]==1) return c;
    double3 f=asDouble(c.forward),x=asDouble(c.right),y=asDouble(c.up);
    const double w=length(x),h=length(y);
    f=normalize(f); x=normalize(x); y=normalize(y);
    double d=c.focus;
    double3 eye=asDouble(c.eye);
    if (fit || d<=0) {
        auto bounds=boundsForView(geometry,options[@"target"],cache);
        if (fit) {
            d=bounds.distance(w,h);
            eye=bounds.centre()-f*d;
            c.shiftX=c.shiftY=0;
        } else d=std::max(bounds.radius()*.1,dot(bounds.centre()-eye,f));
    }
    double3 pivot=eye+f*d;
    auto rotate=[](double3 v,double3 axis,double deg) {
        double angle=deg*(M_PI/180.);
        return v*cos(angle)+cross(axis,v)*sin(angle)+axis*dot(axis,v)*(1-cos(angle));
    };
    double yaw=[options[@"yaw"] doubleValue],pitch=[options[@"pitch"] doubleValue];
    double sign=dot(cross(f,y),x)<0?-1.:1.;
    x=normalize(rotate(x,y,yaw));
    f=normalize(rotate(rotate(f,y,yaw),x,pitch));
    y=normalize(cross(x,f))*sign;
    x=normalize(cross(f,y))*sign;
    pivot+=2*d*(x*w*[options[@"pan_x"] doubleValue]+y*h*[options[@"pan_y"] doubleValue]);
    d*=[options[@"dolly"] doubleValue];
    c.eye=asFloat(pivot-f*d); c.forward=asFloat(f); c.right=asFloat(x*w); c.up=asFloat(y*h);
    c.focus=float(d);
    check(finite3(c.eye) && std::isfinite(c.focus) && c.focus>0,"Unrepresentable camera distance");
    return c;
}
}
