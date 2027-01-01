// Welford moments of linear luminance. The pilot never enters the film.
// A disjoint sample range makes allocations independent of beauty prefixes.
inline void observe(LOCAL Moment &a,float3 color) {
    float y=dot(color,vec(.2126f,.7152f,.0722f));
    float delta=y-a.mean;
    ++a.count;
    a.mean+=delta/float(a.count);
    a.m2+=delta*(y-a.mean);
}
inline uint sampleLimit(SamplingPolicy policy,Moment pilot) {
    float tolerance=.001f*policy.noise*fmax(.01f,pilot.mean);
    float n=pilot.m2/float(pilot.count-1)/(tolerance*tolerance);
    if (!(n<policy.ceiling)) return policy.ceiling;
    // Use complete low discrepancy prefixes up to 32, then whole blocks.
    uint target=1;
    while (target<32 && float(target)<n) target*=2;
    if (n>32) target=uint(ceil(n/32))*32;
    if (target<policy.minimum) target=policy.minimum;
    return target<policy.ceiling?target:policy.ceiling;
}
// Keep the mapped Metal path outside the two sampling loops. Inlining
// this path produced intermittent incomplete batches and RGB differences
// on M5 Max when tracing glass. Preserve the layered and CPU compilation.
#if defined(__METAL_VERSION__) && !defined(MOTE_PBR)
__attribute__((noinline))
#else
inline
#endif
float3 measuredSample(WORLD world,Tables data,LOCAL const Settings &s,uint pixel,uint sampleId) {
    return path<true>(world,data,s,pixel,sampleId);
}
inline void measuredPath(WORLD world,Tables data,LOCAL const Settings &s,SamplingPolicy policy,uint i,
                         LOCAL Moment &record,LOCAL float3 &sum) {
    if (!s.first) {
        record=Moment{0,policy.ceiling,0,0};
        if (policy.noise && policy.minimum<policy.ceiling) {
            Settings probe=s;
            probe.independent=1;
            Moment pilot{};
            for (uint j=0;j<policy.pilot;++j) observe(pilot,measuredSample(world,data,probe,i,65536+j));
            // An invalid facet path in the disjoint pilot must also fail the pass.
            if (!isfinite(pilot.m2)) { sum=vec(NAN); return; }
            record.target=sampleLimit(policy,pilot);
        }
    }
    for (uint j=s.first;j<s.first+s.count && j<record.target;++j) {
        float3 color=measuredSample(world,data,s,i,j);
        sum+=color;
        observe(record,color);
    }
}
#undef WORLD
#undef READ
