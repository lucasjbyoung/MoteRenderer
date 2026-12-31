#ifndef MOTE_PBR
// Keep the sample call outside the accumulation loop, as for measuredSample.
// Inlining here intermittently dropped colour channels on stable ties on M5 Max.
__attribute__((noinline))
float3 basicSample(instance_acceleration_structure world,Tables data,LOCAL const Settings &s,uint pixel,uint sampleId) {
    return path<false>(world,data,s,pixel,sampleId);
}
kernel void integrate(instance_acceleration_structure accel [[buffer(0)]],
                      constant Settings &config [[buffer(1)]],
                      device const float3 *positions [[buffer(2)]],
                      device const uint *indices [[buffer(3)]],
                      device const MeshRange *meshes [[buffer(4)]],
                      device const Instance *objects [[buffer(5)]],
                      device const Material *materials [[buffer(6)]],
                      device const float3 *previous [[buffer(7)]],
                      device float3 *next [[buffer(8)]],
                      device const AreaLight *lights [[buffer(9)]],
                      constant LightDistribution &distribution [[buffer(10)]],
                      device const float *density [[buffer(23)]],
                      constant FogHull &secondHull [[buffer(24)]],
                      uint i [[thread_position_in_grid]]) {
    Settings s=config;
    Tables data={positions,indices,meshes,objects,materials,lights,nullptr,nullptr,nullptr,nullptr,nullptr,nullptr,
                 density,&distribution,&secondHull};
    float3 sum=s.first?previous[i]:vec(0);
    uint pixel=filmIndex(s,i);
    for (uint j=0;j<s.count;++j) sum+=basicSample(accel,data,s,pixel,s.first+j);
    next[i]=sum;
}

#endif
// Reserve a single contiguous interval per SIMD group. Ordering between
// groups is irrelevant because RNG dimensions are keyed by film pixel.
kernel void compactSamples(device const float3 *previous [[buffer(0)]],
                           device float3 *next [[buffer(1)]],
                           device const Moment *current [[buffer(2)]],
                           device Moment *updated [[buffer(3)]],
                           device atomic_uint *queue [[buffer(4)]],
                           device uint *pixels [[buffer(5)]],
                           uint i [[thread_position_in_grid]],
                           uint lane [[thread_index_in_simdgroup]]) {
    uint keep=current[i].count<current[i].target;
    uint n=simd_sum(keep);
    uint offset=simd_prefix_exclusive_sum(keep);
    uint base=0;
    if (!lane && n) base=atomic_fetch_add_explicit(queue,n,memory_order_relaxed);
    base=simd_broadcast_first(base);
    if (keep) pixels[base+offset]=i;
    else {
        updated[i]=current[i];
        next[i]=previous[i];
    }
}

kernel void integrateMeasured(instance_acceleration_structure accel [[buffer(0)]],
                      constant Settings &config [[buffer(1)]],
                      device const float3 *positions [[buffer(2)]],
                      device const uint *indices [[buffer(3)]],
                      device const MeshRange *meshes [[buffer(4)]],
                      device const Instance *objects [[buffer(5)]],
                      device const Material *materials [[buffer(6)]],
                      device const float3 *previous [[buffer(7)]],
                      device float3 *next [[buffer(8)]],
                      device const AreaLight *lights [[buffer(9)]],
                      constant LightDistribution &distribution [[buffer(10)]],
                      device const float *density [[buffer(23)]],
                      constant FogHull &secondHull [[buffer(24)]],
                      device const SurfaceSlot *slots [[buffer(11)]],
                      device const Corner *corners [[buffer(12)]],
                      device const TextureInfo *images [[buffer(13)]],
                      device const uint *offsets [[buffer(14)]],
                      device const float3 *texels [[buffer(15)]],
                      device const SkyCell *sky [[buffer(16)]],
#ifdef MOTE_PBR
                      device const Instruction *program [[buffer(22)]],
#endif

                      constant SamplingPolicy &policy [[buffer(17)]],
                      device const Moment *current [[buffer(18)]],
                      device Moment *updated [[buffer(19)]],
                      device const uint *queue [[buffer(20)]],
                      device const uint *pixels [[buffer(21)]], uint i [[thread_position_in_grid]]) {
    Settings s=config;
    if (compactPolicy(policy,filmWidth(s),filmHeight(s)) && config.first>=policy.minimum) {
        if (i>=queue[0]) return;
        i=pixels[i];
    }
    Tables data={positions,indices,meshes,objects,materials,lights,slots,corners,images,offsets,texels,sky,density,
#ifdef MOTE_PBR
                 program,
#endif
                 &distribution,&secondHull};
    float3 sum=s.first?previous[i]:vec(0);
    Moment record=s.first?current[i]:Moment{};
    measuredPath(accel,data,s,policy,filmIndex(s,i),record,sum);
    updated[i]=record;
    next[i]=sum;
}

kernel void geometryAovs(instance_acceleration_structure accel [[buffer(0)]],
                      constant Settings &config [[buffer(1)]],
                      device const float3 *positions [[buffer(2)]],
                      device const uint *indices [[buffer(3)]],
                      device const MeshRange *meshes [[buffer(4)]],
                      device const Instance *objects [[buffer(5)]],
                      device const Material *materials [[buffer(6)]],
                      device GeometrySample *out [[buffer(8)]],
                      device const AreaLight *lights [[buffer(9)]],
                      constant LightDistribution &distribution [[buffer(10)]], uint i [[thread_position_in_grid]]) {
    Settings s=config;
    Tables data={positions,indices,meshes,objects,materials,lights,nullptr,nullptr,nullptr,nullptr,nullptr,nullptr,
#ifdef MOTE_PBR
                 nullptr,
#endif
                 nullptr,&distribution,nullptr};
    out[i]=geometrySample(accel,data,s.camera,s.width,s.height,filmIndex(s,i));
}
