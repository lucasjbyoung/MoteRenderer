// Included after trace.h on both backends. Matrices store three columns and translation.
enum Visibility : uint { CameraRayMask=1, ShadowRayMask=2, SecondaryRayMask=4, AllRayMask=7 };
struct Instance {
    float3 x,y,z,p;
    uint mesh, material, mask, hidden;
};
enum PrimitiveShape : uint { Triangles=0, UnitSphere=1, UnitDisc=2, LinearStrands=3 };
struct MeshRange { uint firstVertex, count, index, triangles, shape=Triangles; };
// Only the low byte is a traversal mask. For a ray departing a hair
// event the upper bits hold a 20-bit segment ID and flags for the
// overlapping caps on either side. A zero origin never skips a hit.
// Keep the ray ABI at 48 B. Geometry::strandLimit is 2^20.
enum FibreExit : uint { PreviousSpan=1u<<20, NextSpan=1u<<21 };
struct Query { float3 o,d; float nearT,farT; uint mask,origin; };
struct FibreOrigin { uint instance,segment; };
inline Query leaving(Query q,FibreOrigin source) {
    q.origin=source.instance;
    if (source.instance) q.mask=(q.mask&255u)|(source.segment<<8);
    return q;
}
inline bool consumed(Query q,uint object,uint segment) {
    if (q.origin!=object+1) return false;
    uint tag=q.mask>>8, centre=tag&(PreviousSpan-1);
    return segment==centre || ((tag&PreviousSpan) && segment+1==centre) ||
           ((tag&NextSpan) && segment==centre+1);
}
inline uint departureSpan(Query q) { return (q.mask>>8)&(PreviousSpan-1); }
inline bool adjacentSpan(Query q,uint object,uint segment) {
    uint from=departureSpan(q);
    return q.origin==object+1 && (from+1==segment || segment+1==from);
}
inline bool sharedJoint(float3 p,float3 e,float r,float dr) {
    float den=dot(e,e)-dr*dr;
    float u=den>0?fmin(1.f,fmax(0.f,(dot(p,e)+r*dr)/den)):(dr>0?1.f:0.f);
    float3 delta=p-u*e;
    float radius=r+u*dr+8*0x1p-23f*(length(e)+r);
    return dot(delta,delta)<=radius*radius;
}
struct Contact { float t,u,v; uint object, primitive; float w=0; };
// The neighbouring span can start inside the chord integrated at the
// preceding hair event, even if the launch point was outside that span.
// Both sweeps are convex. An entry inside the consumed span continues
// the same crossing. An entry after a gap is a new hit and must remain.
inline bool internalEntry(Contact h,float3 start,float3 radii,float3 a,float3 b,float3 sourceRadii) {
    if (radii.z!=sourceRadii.z) return false;
    float3 p=vec(h.u,h.v,h.w)+(start-a);
    return sharedJoint(p,b-a,sourceRadii.x,sourceRadii.y-sourceRadii.x);
}
inline float3 linearPart(Instance a,float3 v) { return v.x*a.x+v.y*a.y+v.z*a.z; }
inline float3 point(Instance a,float3 v) { return linearPart(a,v)+a.p; }
static_assert(sizeof(Instance)==80 && sizeof(MeshRange)==20 && sizeof(Query)==48 && sizeof(Contact)==24);
// Work in prototype space without renormalizing d. The perpendicular
// distance at closest approach avoids subtracting two squared ray ranges.
inline Contact traceAnalytic(uint shape,float3 o,float3 d,float nearT,uint object) {
    Contact miss={-1,0,0,~0u,~0u};
    float t;
    float3 p;
    if (shape==UnitDisc) {
        if (d.z==0) return miss;
        t=-o.z/d.z;
        if (!(t>=nearT)) return miss;
        p=o+t*d;
        p.z=0;
        if (!(dot(p,p)<=1)) return miss;
    } else {
        float a=dot(d,d);
        if (!(a>0)) return miss;
        float centre=-dot(o,d)/a;
        float3 closest=o+centre*d;
        // Project out axial roundoff before computing the half chord.
        closest-=d*(dot(closest,d)/a);
        float h=1-dot(closest,closest);
        if (h<0) return miss;
        float along=sqrt(h/a);
        if (centre-along>=nearT) along=-along;
        t=centre+along;
        if (!(t>=nearT)) return miss;
        p=normalize(closest+along*d);
    }
    return {t,p.x,p.y,object,0,p.z};
}
// Form the residual without rounding a product on the scale of the
// camera distance. Thin segments can be much smaller than this product.
inline float3 rayResidual(float3 offset,float t,float3 d) {
#ifdef __METAL_VERSION__
    return fma(d,vec(t),offset);
#else
    return vec(std::fma(d.x,t,offset.x),std::fma(d.y,t,offset.y),std::fma(d.z,t,offset.z));
#endif
}
// The convex hull of two balls is the exact envelope of a linear sweep
// with linearly interpolated radius. Its tangent circles are offset from
// the centres. A flat-ended frustum plus hemispheres would leave a crease.
// Return the contact relative to the first endpoint so computing the
// normal never has to subtract two nearly equal absolute coordinates.
inline Contact traceStrand(float3 a,float3 b,float3 radii,float3 origin,float3 d,
                           float nearT,uint object,uint primitive) {
    Contact miss={-1,0,0,~0u,~0u};
    float3 axis=b-a;
    float len=sqrt(dot(axis,axis)),dr=radii.y-radii.x;
    if (fabs(dr)>=len) {
        float3 centre=dr>0?b:a;
        float r=fmax(radii.x,radii.y);
        Contact h=traceAnalytic(UnitSphere,(origin-centre)/r,d/r,nearT,object);
        if (h.t<0) return miss;
        float3 p=(centre-a)+r*vec(h.u,h.v,h.w);
        return {h.t,p.x,p.y,object,primitive,p.z};
    }
    axis/=len;
    float dd=dot(d,d);
    if (!(dd>0)) return miss;
    // Shift the ray close to the segment before solving the quadratic.
    // Do not normalize d: its parameter is world ray distance.
    float3 o=origin-a;
    float base=-dot(o,d)/dd;
    o=rayResidual(o,base,d);
    float k=dr/len,c2=(1-k)*(1+k);
    // Minimise the transverse offset as well. Near a fine tip the
    // longitudinal projection alone leaves B² and AC nearly equal.
    float3 v=cross(d,axis),x=cross(o,axis);
    float vv=dot(v,v);
    float shift=vv>1.e-6f*dd?-dot(x,v)/vv:0;
    x+=shift*v;
    float dz=dot(d,axis),z=dot(o,axis)+shift*dz;
    float r=radii.x+k*z,s=k*dz;
    float A=c2*vv-s*s,B=c2*dot(x,v)-r*s,C=c2*dot(x,x)-r*r;
    float low=-k*radii.x,high=len-k*radii.y;
    Contact best=miss;
    float disc=B*B-A*C;
    if (disc>=0) {
        float root=sqrt(disc);
        float q=-B-(B<0?-root:root);
        for (uint j=0;j<2;++j) {
            if ((j?q:A)==0) continue;
            float t=j?C/q:q/A;
            float h=z+t*dz,dist=base+(shift+t);
            if (h>=low && h<=high && dist>=nearT && (best.t<0 || dist<best.t)) {
                float3 p=rayResidual(o,shift+t,d);
                best=Contact{dist,p.x,p.y,object,primitive,p.z};
            }
        }
    }
    // Use the original centre for both copies of a shared endpoint. This
    // makes the cap distance bit-identical on the two adjacent segments.
    for (uint j=0;j<2;++j) {
        float3 centre=j?b:a,offset=origin-centre;
        float mid=-dot(offset,d)/dd;
        float3 p=rayResidual(offset,mid,d);
        p-=d*(dot(p,d)/dd);
        float h=radii[j]*radii[j]-dot(p,p);
        if (h<0) continue;
        float chord=sqrt(h/dd);
        for (uint end=0;end<2;++end) {
            float delta=end?chord:-chord,t=mid+delta;
            float3 n=p+delta*d;
            float plane=dot(n,axis)+k*radii[j];
            if ((j?plane>=0:plane<=0) && t>=nearT && (best.t<0 || t<best.t)) {
                float3 pos=(centre-a)+n;
                best=Contact{t,pos.x,pos.y,object,primitive,pos.z};
            }
        }
    }
    return best;
}
inline float3 strandNormal(float3 a,float3 b,float3 radii,float3 p) {
    float3 e=b-a;
    float dr=radii.y-radii.x,den=dot(e,e)-dr*dr;
    float u=den>0?fmin(1.f,fmax(0.f,(dot(p,e)+radii.x*dr)/den)):(dr>0?1.f:0.f);
    float3 n=p-u*e;
    return dot(n,n)>0?normalize(n):normalize(e);
}
#ifdef __METAL_VERSION__
#include <metal_raytracing>
using namespace metal::raytracing;
// At an exact zero direction Metal can miss both sides of a shared edge
// on an axis plane. Give only the traversal query a finite reciprocal.
// Even at t=1e20 the change per axis is below 8e-11 metres.
inline float3 traversalDirection(float3 d) {
    return select(d,float3(0x1p-100f),d==float3(0));
}
constant bool stableHitOrder [[function_constant(3)]];
constant bool analyticShapes [[function_constant(4)]];
constant bool strandShapes [[function_constant(5)]];
constant bool fibreTransport [[function_constant(6)]];
constant bool boundedFog [[function_constant(7)]];
constant bool rgbFog [[function_constant(8)]];
constant bool densityGrid [[function_constant(9)]];
constant bool sparseDensity [[function_constant(10)]];
constant bool rotatedDensity [[function_constant(11)]];
constant bool thermalGrid [[function_constant(12)]];
constant bool convexFog [[function_constant(13)]];
constant bool pairedFog [[function_constant(14)]];
constant bool dualGrid [[function_constant(15)]];
inline Contact traceMixed(instance_acceleration_structure accel,Query q,device const float3 *positions) {
    intersection_params params;
    params.force_opacity(forced_opacity::non_opaque);
    intersection_query<triangle_data,instancing> candidates;
    candidates.reset(ray(q.o,traversalDirection(q.d),q.nearT,q.farT),accel,q.mask&255u,params);
    Contact best={-1,0,0,~0u,~0u};
    // Keep ties in snapshot order across triangle and box candidates.
    while (candidates.next()) {
        uint i=candidates.get_candidate_instance_id();
        Contact hit;
        if (candidates.get_candidate_intersection_type()==intersection_type::triangle) {
            float2 uv=candidates.get_candidate_triangle_barycentric_coord();
            hit=Contact{candidates.get_candidate_triangle_distance(),uv.x,uv.y,i,candidates.get_candidate_primitive_id()};
        } else {
            uint tag=candidates.get_candidate_user_instance_id();
            float3 o=candidates.get_candidate_ray_origin(),d=candidates.get_candidate_ray_direction();
            if (strandShapes && tag>=LinearStrands) {
                uint j=candidates.get_candidate_primitive_id(),first=tag-LinearStrands+3*j;
                if (fibreTransport && consumed(q,i,j)) continue;
                hit=traceStrand(positions[first],positions[first+1],positions[first+2],o,d,q.nearT,i,j);
                if (fibreTransport && hit.t>=q.nearT && adjacentSpan(q,i,j)) {
                    uint k=tag-LinearStrands+3*departureSpan(q);
                    if (internalEntry(hit,positions[first],positions[first+2],
                                      positions[k],positions[k+1],positions[k+2])) continue;
                }
            } else hit=traceAnalytic(tag,o,d,q.nearT,i);
        }
        if (hit.t>=q.nearT && hit.t<q.farT && (best.t<0 || hit.t<best.t ||
            (hit.t==best.t && (i<best.object || (i==best.object && hit.primitive<best.primitive))))) best=hit;
    }
    return best;
}
inline Contact traceMesh(instance_acceleration_structure accel, Query q,device const float3 *positions) {
    if (analyticShapes) return traceMixed(accel,q,positions);
    intersector<triangle_data,instancing> search;
    search.assume_geometry_type(geometry_type::triangle);
    auto h=search.intersect(ray(q.o,traversalDirection(q.d),q.nearT,q.farT),accel,q.mask);
    if (h.type==intersection_type::none) return {-1,0,0,~0u,~0u};
    Contact best={h.distance,h.triangle_barycentric_coord.x,h.triangle_barycentric_coord.y,h.instance_id,h.primitive_id};
    if (!stableHitOrder) return best;
    // A hardware closest hit need not break ties in snapshot order. Bound
    // the second traversal by that distance, retaining exactly equal hits
    // even with an exclusive upper bound. Never commit a candidate here:
    // committing can prune another triangle at the same distance.
    float limit=min(q.farT,as_type<float>(as_type<uint>(best.t)+1u));
    intersection_params params;
    params.assume_geometry_type(geometry_type::triangle);
    params.force_opacity(forced_opacity::non_opaque);
    intersection_query<triangle_data,instancing> candidates;
    candidates.reset(ray(q.o,traversalDirection(q.d),q.nearT,limit),accel,q.mask&255u,params);
    while (candidates.next()) {
        float t=candidates.get_candidate_triangle_distance();
        uint i=candidates.get_candidate_instance_id(), j=candidates.get_candidate_primitive_id();
        if (t<best.t || (t==best.t && (i<best.object || (i==best.object && j<best.primitive)))) {
            float2 uv=candidates.get_candidate_triangle_barycentric_coord();
            best=Contact{t,uv.x,uv.y,i,j};
        }
    }
    return best;
}
#endif
