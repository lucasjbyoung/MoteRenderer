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
