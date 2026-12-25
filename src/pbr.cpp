// Standalone host-independent OpenPBR bridge, preprocessed separately for Metal.
// See docs/DEPENDENCIES.md for pinned header and lookup data provenance.
#ifdef __METAL_VERSION__
#include <openpbr.h>
#define vec float3
inline float3 toBSDF(float3 v) { return v; }
inline float3 fromBSDF(float3 v) { return v; }
#else
#include "renderer.h"
#include <glm/glm.hpp>
#include <dispatch/dispatch.h>
#include <cassert>
namespace adobe {
#define OPENPBR_ASSERT(expr,message) do { if (!(expr)) throw std::runtime_error(message); } while (false)
#define OPENPBR_ASSERT_UNREACHABLE(message) throw std::runtime_error(message)
#include <openpbr.h>
}
namespace mote {
using namespace adobe;
using std::pow;
#define WORLD const CpuWorld &
inline glm::vec3 toBSDF(float3 v) { return {v.x,v.y,v.z}; }
inline float3 fromBSDF(glm::vec3 v) { return vec(v.x,v.y,v.z); }
#endif
#include "pbr_fields.h"
#include <noise.h>
#include "patterns.h"

inline Evaluation pbrEvaluate(LOCAL const OpenPBR_PreparedBsdf &p,float3 l) {
    auto w=toBSDF(l);
    float pdf=openpbr_pdf(p,w);
    if (!(pdf>0)) return {vec(0),0};
    return {fromBSDF(openpbr_get_sum_of_diffuse_specular(openpbr_eval(p,w))),pdf};
}
inline Scatter pbrScatter(LOCAL const OpenPBR_PreparedBsdf &p,float a,float b,float c) {
    vec3 l;
    OpenPBR_DiffuseSpecular w;
    float pdf;
    OpenPBR_BsdfLobeType lobe;
    openpbr_sample(p,vec3(a,b,c),l,w,pdf,lobe);
    if (!(pdf>0)) return {vec(0),vec(0),0,1};
    return {normalize(fromBSDF(l)),fromBSDF(openpbr_get_sum_of_diffuse_specular(w)),pdf,1};
}
// Null crossings neither consume path depth nor move the physical MIS vertex.
// Keep a separate dimension block per bounce and shadow strategy.
inline Contact covered(WORLD world,Tables data,Query q,Contact hit,LOCAL const Settings &s,
                       uint depth,uint key,uint technique,RaySpread spread) {
    for (uint i=0;hit.t>=0 && i<64;++i) {
        Material m=data.materials[data.objects[hit.object].material];
        if (m.kind!=OpenPBR || !data.program[m.pad].c) break;
        auto surface=surfacePoint(data,hit);
        auto p=resolveSurface(data,m,hit,surface.p,surface.n,q.d,s,depth+(technique?1:0),spread);
        if (dimension(key,1024+192*depth+64*technique+i)<p.geometry_opacity) break;
        q.nearT=nextafter(hit.t,1.e30f);
        hit=traceScene(world,data,q);
    }
    return hit;
}
struct Interior { float3 sigma,albedo; float g; };
inline Interior interiorOf(LOCAL const OpenPBR_PreparedBsdf &bsdf) {
    auto v=bsdf.volume;
    if (!openpbr_is_homogeneous_volume(v)) return {};
    return {fromBSDF(v.extinction_coefficient),fromBSDF(v.albedo),bound(v.anisotropy,-.999f,.999f)};
}
// Equal mixture over three independent exponential densities. A zero rate
// contributes the whole survival mass and never schedules a collision.
inline float freeFlight(Interior medium,float distance,float pick,float u,LOCAL float3 &weight) {
    if (dot(medium.albedo,medium.albedo)==0) {
        weight*=beer(medium.sigma,distance);
        return distance;
    }
    float rate=medium.sigma[pick<1.f/3?0:pick<2.f/3?1:2];
    float t=rate>0?-log(1-u)/rate:distance;
    float3 tr=beer(medium.sigma,fmin(t,distance));
    float3 mass=t<distance?tr*medium.sigma:tr;
    float total=mass.x+mass.y+mass.z;
    weight*=total>0?3*mass/total:vec(0);
    if (t<distance) weight*=medium.albedo;
    return fmin(t,distance);
}
#define MOTE_LAYERED
#include "integrate.h"
#ifdef __METAL_VERSION__
kernel void displaceMesh(device const DetailPoint *points [[buffer(0)]],
                         device const Instruction *code [[buffer(1)]],
                         device const TextureInfo *images [[buffer(2)]],
                         device const uint *offsets [[buffer(3)]],
                         device const float3 *texels [[buffer(4)]],
                         device float3 *output [[buffer(5)]],uint i [[thread_position_in_grid]]) {
    Tables data{};
    data.program=code;
    data.images=images;
    data.offsets=offsets;
    data.texels=texels;
    output[i]=detailOffset(data,points[i]);
}
#else
void cpuOffsets(const Displacement &disp,const TextureAtlas &atlas,const std::vector<DetailPoint> &points,
                std::vector<float3> &output) {
    Tables data{};
    data.program=disp.code.data();
    data.images=atlas.images.data();
    data.offsets=atlas.offsets.data();
    data.texels=atlas.pixels.data();
    // Independent point evaluations only. Keep topology decisions and
    // displacement reconciliation in the original serial corner order.
    constexpr size_t block=512;
    struct Batch {
        Tables data;
        const DetailPoint *points;
        float3 *out;
        size_t count;
    } batch{data,points.data(),output.data(),points.size()};
    auto evaluate=[](void *context,size_t part) {
        auto &b=*static_cast<Batch *>(context);
        size_t end=std::min(b.count,(part+1)*block);
        for (size_t i=part*block;i<end;++i) b.out[i]=detailOffset(b.data,b.points[i]);
    };
    if (points.size()<4*block) {
        for (size_t i=0;i<points.size();i+=block) evaluate(&batch,i/block);
    } else dispatch_apply_f((points.size()+block-1)/block,DISPATCH_APPLY_AUTO,&batch,evaluate);
}
}
#endif
