kernel void waveProbe(device const WaveRay *rays [[buffer(0)]],
                      constant WaveField *fields [[buffer(1)]],
                      device WaveResult *results [[buffer(2)]],
                      uint i [[thread_position_in_grid]]) {
    WaveRay ray=rays[i];
    WaveField field=fields[ray.field];
    results[i]=firstWave(ray,field);
}

// Isolated lake BLAS. Both kernels return depth and a unit surface normal.
#include <metal_raytracing>
kernel void waveTriangles(metal::raytracing::primitive_acceleration_structure accel [[buffer(0)]],
                          device const WaveRay *rays [[buffer(1)]],
                          device const uint *indices [[buffer(2)]],
                          device const float3 *normals [[buffer(3)]],
                          device WaveResult *out [[buffer(4)]],
                          uint i [[thread_position_in_grid]]) {
    using namespace metal::raytracing;
    WaveRay q=rays[i];
    intersector<triangle_data> search;
    search.assume_geometry_type(geometry_type::triangle);
    auto h=search.intersect(ray(q.origin,q.direction,q.nearT,q.farT),accel);
    WaveResult result={-1,0,0,0,WaveMiss,0,0};
    if (h.type!=intersection_type::none) {
        uint j=3*h.primitive_id;
        float2 uv=h.triangle_barycentric_coord;
        float3 n=normalize((1-uv.x-uv.y)*normals[indices[j]]+
                           uv.x*normals[indices[j+1]]+uv.y*normals[indices[j+2]]);
        result={h.distance,n.x,n.y,n.z,WaveHit,0,0};
    }
    out[i]=result;
}
