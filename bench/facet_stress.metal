// Exercise the production walk without scene traversal. Preserve every lane.
kernel void facetStress(device float4 *paths [[buffer(0)]],
                        constant float4 &config [[buffer(1)]],
                        constant uint &seed [[buffer(2)]],
                        uint i [[thread_position_in_grid]]) {
    float3 v=normalize(float3(-config.x,0,config.y));
    uint key=scramble(scramble(i)^seed)^scramble(0x40000000u);
    FacetLight light={normalize(float3(.5f,.3f,-1)),.1f,false};
    FacetLight sky={normalize(float3(-.2f,.3f,1)),.1f,false};
    auto walk=facetWalk(float3(0,0,1),v,config.z,config.w,key,63,light,sky);
    auto s=walk.next;
    bool valid=abs(length(s.direction)-1)<2.e-5f && s.pdf>0 && isfinite(s.pdf) &&
               walk.light>=0 && isfinite(walk.light) && walk.sky>=0 && isfinite(walk.sky) &&
               abs(s.weight.x*s.etaScale-1)<1.e-6f &&
               s.etaScale==(s.direction.z<0?config.w*config.w:1.f);
    paths[i]=float4(s.direction,valid?float(walk.order):0.f);
}

// A ratio computed after rounding the division can lose a substantial
// fraction of the contrast at adjacent FP32 indices. Supply both indices.
kernel void nestedStress(device float4 *paths [[buffer(0)]],
                         constant float4 &config [[buffer(1)]],
                         constant uint &seed [[buffer(2)]],
                         uint i [[thread_position_in_grid]]) {
    float3 v=normalize(float3(-sqrt(1-config.x*config.x),0,config.x));
    uint key=scramble(scramble(i)^seed)^scramble(0x40000000u);
    FacetLight light={normalize(float3(.5f,.3f,-1)),.1f,false};
    FacetLight sky={normalize(float3(-.2f,.3f,1)),.1f,false};
    float ratio=config.w/config.z;
    auto walk=facetWalk<true>(float3(0,0,1),v,config.y,ratio,key,63,light,sky,(config.w-config.z)/config.z);
    auto s=walk.next;
    // scramble(0) returns zero. At sub-quantum reflectance the first
    // draw must transmit. At two quanta the same draw must reflect.
    bool valid=nestedTransmission(0,0,0x1p-40f) && !nestedTransmission(0,0,0x1p-31f) &&
               !nestedTransmission(key,0,1.f) && nestedTransmission(key,0,0.f) &&
               abs(length(s.direction)-1)<2.e-5f && s.pdf>0 && isfinite(s.pdf) &&
               walk.light>=0 && isfinite(walk.light) && walk.sky>=0 && isfinite(walk.sky) &&
               abs(s.weight.x*s.etaScale-1)<1.e-6f &&
               s.etaScale==(s.direction.z<0?ratio*ratio:1.f);
    paths[i]=float4(s.direction,valid?float(walk.order):0.f);
}
