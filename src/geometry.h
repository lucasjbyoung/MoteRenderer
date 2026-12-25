// Included after trace.h on both backends. Matrices store three columns and translation.
enum Visibility : uint { CameraRayMask=1, ShadowRayMask=2, SecondaryRayMask=4, AllRayMask=7 };
struct Instance {
    float3 x,y,z,p;
    uint mesh, material, mask, hidden;
};
struct MeshRange { uint firstVertex, count, index, triangles; };
struct Query { float3 o,d; float nearT,farT; uint mask,pad; };
struct Contact { float t,u,v; uint object, primitive; };
inline float3 linearPart(Instance a,float3 v) { return v.x*a.x+v.y*a.y+v.z*a.z; }
inline float3 point(Instance a,float3 v) { return linearPart(a,v)+a.p; }
static_assert(sizeof(Instance)==80 && sizeof(MeshRange)==16 && sizeof(Query)==48 && sizeof(Contact)==20);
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
inline Contact traceMesh(instance_acceleration_structure accel, Query q) {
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
    candidates.reset(ray(q.o,traversalDirection(q.d),q.nearT,limit),accel,q.mask,params);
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
