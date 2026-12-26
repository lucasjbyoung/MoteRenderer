#pragma once
#include "controls.h"

// Both the CLI and native app resolve the registry defaults and validate
// the same immutable snapshot before constructing a device.
namespace mote {
inline void configureRender(Snapshot &s,NSDictionary *options,GlassAnalysis *glass=nullptr) {
    NSDictionary *registry=controls()[@"render"];
    uint w=[options[@"width"] unsignedIntValue],h=[options[@"height"] unsignedIntValue];
    uint spp=[options[@"spp"] unsignedIntValue],seed=[options[@"seed"] unsignedIntValue];
    uint noise=[options[@"noise_permille"] unsignedIntValue];
    bool stats=[options[@"aovs"] isEqual:@"sampling"] || [options[@"aovs"] isEqual:@"all"];
    auto &r=s.settings;
    if (w || h) {
        check(w && h,"Specify both width and height");
        r.width=w; r.height=h;
    }
    w=r.width; h=r.height;
    check(w<=[registry[@"width"][@"maximum"] unsignedIntValue] &&
          h<=[registry[@"height"][@"maximum"] unsignedIntValue] &&
          size_t(w)*h<=[controls()[@"max_pixels"] unsignedIntValue],"Film exceeds CLI limits");
    r.depth=[options[@"depth"] unsignedIntValue];
    r.roulette=[options[@"roulette"] unsignedIntValue];
    r.independent=[options[@"sampler"] isEqual:@"independent"];
    NSString *filter=options[@"filter"];
    r.camera.reconstruction=[filter isEqual:@"tent"]?1:[filter isEqual:@"gaussian"]?2:0;
    r.camera.support=[options[@"filter_radius"] unsignedIntValue]/1000.f;
    r.seed=seed;
    s.stableHits=[options[@"hit_order"] isEqual:@"stable"];
    s.uniformLights=[options[@"light_sampling"] isEqual:@"uniform"];
    if (noise || stats) s.policy={spp,[options[@"min_spp"] unsignedIntValue],
                                   [options[@"pilot_spp"] unsignedIntValue],noise};
    s.validate(glass);
}

inline uint renderBatch(uint width,uint height) {
    return std::max(1u,std::min(32u,4000000u/(width*height)));
}
}
