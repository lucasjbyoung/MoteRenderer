kernel void render(constant Scene &scene [[buffer(0)]],
                   device float3 *out [[buffer(1)]], uint i [[thread_position_in_grid]]) {
    Scene sc=scene;
    out[i]=pixel(sc,i);
}
kernel void probe(constant Scene &scene [[buffer(0)]],
                  device float3 *out [[buffer(1)]], uint i [[thread_position_in_grid]]) {
    Sphere s=scene.objects[0];
    out[i]=float3(intersectSphere(s.center+float3(0,0,3),float3(0,0,-1),s),
                  intersectSphere(s.center+float3(0,0,3),float3(1,0,0),s),
                  smith(1,0.25f));
}
