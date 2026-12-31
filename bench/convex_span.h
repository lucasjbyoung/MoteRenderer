// Experimental interval probe. The shipping medium still uses fogSpan in transport.h.
#ifdef __METAL_VERSION__
#include <metal_stdlib>
using namespace metal;
#endif

// Origin is relative to the instance translation. Plane equations and
// normalised ray directions stay in world space, so distances are metres.
struct SpanQuery { float3 o,d; float start,end; };
struct Interval { float entry,metres; };

inline Interval convexSpan(
#ifdef __METAL_VERSION__
    constant
#endif
    const float4 *planes,uint count,SpanQuery ray) {
    float lo=ray.start,hi=ray.end;
    if (!count || hi<=lo) return {};
    for (uint i=0;i<count;++i) {
        float4 p=planes[i];
        float v=dot(p.xyz,ray.d),gap=p.w-dot(p.xyz,ray.o);
        if (v==0) {
            // No interior distance for a path running along a face.
            if (gap<=0) return {};
        } else {
            float t=gap/v;
            if (v<0) lo=fmax(lo,t);
            else hi=fmin(hi,t);
            if (hi<=lo) return {};
        }
    }
    return {lo,hi-lo};
}

#ifdef __METAL_VERSION__
kernel void intervals(constant float4 *planes [[buffer(0)]],
                      constant uint &count [[buffer(1)]],
                      device const SpanQuery *rays [[buffer(2)]],
                      device Interval *results [[buffer(3)]],
                      uint i [[thread_position_in_grid]]) {
    results[i]=convexSpan(planes,count,rays[i]);
}
#endif
