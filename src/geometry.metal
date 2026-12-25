kernel void probeMesh(primitive_acceleration_structure accel [[buffer(0)]],
                      device const Query *rays [[buffer(1)]],
                      device Contact *out [[buffer(2)]], uint i [[thread_position_in_grid]]) {
    Query q=rays[i];
    intersector<triangle_data> search;
    search.assume_geometry_type(geometry_type::triangle);
    auto h=search.intersect(ray(q.o,traversalDirection(q.d),q.nearT,q.farT),accel);
    if (h.type==intersection_type::none) out[i]=Contact{-1,0,0,~0u,~0u};
    else out[i]=Contact{h.distance,h.triangle_barycentric_coord.x,h.triangle_barycentric_coord.y,0,h.primitive_id};
}
kernel void probeInstances(instance_acceleration_structure accel [[buffer(0)]],
                           device const Query *rays [[buffer(1)]],
                           device Contact *out [[buffer(2)]], uint i [[thread_position_in_grid]]) {
    // This traversal probe specializes the triangle-only pipeline.
    out[i]=traceMesh(accel,rays[i],nullptr);
}
