#pragma once
#include "animation.h"
#include "output.h"
#include "motion.h"
#include "preset.h"
#include <filesystem>
#include <functional>

namespace mote {
namespace fs=std::filesystem;
// Report the playhead, like point_stats. IDs follow the geometry pass, with air = 0.
inline NSDictionary *interiorStats(const Snapshot &s,const GlassAnalysis &analysis) {
    if (analysis.fallback)
        return @{@"model":@"isolated",@"reason":[NSString stringWithUTF8String:analysis.fallback]};
    auto &layers=analysis.layers;
    if (!layers.count) return nil;
    if (s.vessel.enabled()) {
        auto &v=s.vessel;
        uint glass=layers.shells[0].material,liquid=v.liquid;
        uint at=glassAt(layers,v.camera(s.settings.camera).eye);
        auto patch=[&](NSString *name,uint first,uint last,uint inside,uint outside) {
            return @{@"shape":name,@"instance":@(v.object+1),@"material":@(inside+1),
                     @"first_primitive":@(first),@"last_primitive":@(last),@"outside_material":@(outside),
                     @"inside_ior":@(s.materials[inside].ior),@"outside_ior":@(outside?s.materials[outside-1].ior:1)};
        };
        return @{@"model":@"vessel",@"camera_instance":@(at?v.object+1:0),
                 @"camera_material":@(at?layers.shells[at-1].material+1:0),@"level":@(v.level),
                 @"sampled_origin":@(bool(s.settings.camera.radius || s.settings.camera.nearClip)),
                 @"boundaries":@[patch(@"dry_glass",1,FreeSurface,glass,0),
                                 patch(@"liquid_surface",FreeSurface+1,WetWall,liquid,0),
                                 patch(@"wet_glass",WetWall+1,VesselFaces,glass,liquid+1)]};
    }
    auto object=[&](uint layer) { return layer?layers.shells[layer-1].object+1:0; };
    NSMutableArray *boundaries=[NSMutableArray array];
    for (uint i=0;i<layers.count;++i) {
        auto &b=layers.shells[i];
        float outside=b.parent?s.materials[layers.shells[b.parent-1].material].ior:1;
        [boundaries addObject:@{@"instance":@(b.object+1),@"material":@(b.material+1),
            @"shape":b.faces?@"convex_mesh":@"sphere",@"outside_instance":@(object(b.parent)),
            @"inside_ior":@(s.materials[b.material].ior),@"outside_ior":@(outside)}];
    }
    auto &camera=s.settings.camera;
    return @{@"model":@"containment",@"camera_instance":@(object(glassAt(layers,camera.eye))),
             @"sampled_origin":@(bool(camera.radius || camera.nearClip)),@"boundaries":boundaries};
}

inline bool insideFog(const Medium &fog,const FogHull &hull,float3 world) {
    if (hull.count) return hullSpan(hull,world,vec(0),0,1).length>0;
    if (!fog.bounded) return true;
    float3 eye=fogPoint(fog,world);
    return simd_reduce_min(eye-fog.lower)>=0 && simd_reduce_min(fog.upper-eye)>0;
}
inline NSDictionary *mediumStats(const Snapshot &s,const GlassAnalysis &glass,
                                 const DensityField *nested=nullptr) {
    const DensityField &field=nested?*nested:static_cast<const DensityField&>(s);
    auto &fog=s.settings.medium;
    if (fog.bounded || fog.extinction>0) {
        auto &camera=s.settings.camera;
        bool clear=glassAt(glass.layers,camera.eye)==0;
        float3 eye=fogPoint(fog,camera.eye);
        bool inBox=insideFog(fog,s.fogHull,camera.eye);
        float rho=inBox?1.f:0.f;
        if (fog.nx && inBox) {
            auto cell=[&](uint axis,uint n) {
                float width=(fog.upper[axis]-fog.lower[axis])/n;
                return std::min(n-1,uint((eye[axis]-fog.lower[axis])/width));
            };
            rho=field.density[cell(0,fog.nx)+fog.nx*(cell(1,fog.ny)+fog.ny*cell(2,fog.nz))];
        }
        NSMutableDictionary *stats=[@{@"shape":fog.bounded?@"box":@"global",
            @"extinction":@(fog.extinction),@"albedo":@(fog.albedo),@"g":@(fog.g),
            @"eye_in_fog":@((fog.extinction>0 || colouredFog(fog)) && clear && rho>0)} mutableCopy];
        if (fog.bounded) {
            if (s.fogHull.count) {
                stats[@"shape"]=@"convex_mesh";
                stats[@"boundary"]=@{@"triangles":@(s.fogHull.count),@"vertices":@(s.fogHull.count/2+2),
                    @"mirror":@[@"none",@"x",@"y",@"z"][s.fogMirror]};
            }
            auto rgb=[](float3 v) { return @[@(v.x),@(v.y),@(v.z)]; };
            size_t active=std::count_if(field.density.begin(),field.density.end(),[](float v){return v>0;});
            DensityLayout layout(field,fog,camera);
            stats[@"density"]=@{@"profile":@(field.densityProfile.c_str()),@"scale":@(field.densityScale),
                @"storage":@(field.densityStorage.c_str()),@"layout":!layout.cells?@"uniform":layout.sparse?@"sparse":@"dense",
                @"directory_bytes":@(layout.sparse?layout.tiles*sizeof(float):0),
                @"payload_bytes":@((layout.words()-(layout.sparse?layout.tiles:0))*sizeof(float)),
                @"render_bytes":@(layout.words()*sizeof(float)),@"active_tiles":@(layout.active),@"tile_count":@(layout.tiles),
                @"resolution":@[@(fog.nx),@(fog.ny),@(fog.nz)],@"active_cells":@(active),
                @"bytes":@(field.density.size()*sizeof(float)),@"eye_density":@(clear?rho:0.f)};
            if (field.densityTime.keys) {
                auto &t=field.densityTime;
                NSMutableDictionary *report=[stats[@"density"] mutableCopy];
                report[@"motion"]=@{@"frame":@(t.frame),@"lower":@(t.lower),@"upper":@(t.upper),
                    @"mix":@(t.mix),@"interpolation":t.hold?@"hold":@"linear",
                    @"keys":@(t.keys),@"key_bytes":@(t.keys*field.density.size()*sizeof(float))};
                auto &flow=field.densityFlow;
                if (flow.enabled) {
                    NSMutableDictionary *motion=[report[@"motion"] mutableCopy];
                    motion[@"velocity"]=@{@"vector":shot::triple(flow.velocity),@"scale":@(flow.scale),
                        @"vector_count":@(flow.vectors),@"vector_bytes":@(flow.vectors*sizeof(simd_double3)),
                        @"lower_seconds":@(flow.lowerSeconds),@"upper_seconds":@(flow.upperSeconds),
                        @"lower_shift":shot::triple(flow.lowerShift),@"upper_shift":shot::triple(flow.upperShift),
                        @"source_sum":@(flow.sourceSum),@"escaped_sum":@(flow.escapedSum)};
                    report[@"motion"]=motion;
                }
                stats[@"density"]=report;
            }
            stats[@"absorption"]=rgb(fog.absorption);
            stats[@"scattering"]=rgb(fog.scattering);
            auto &heat=field.temperature;
            bool thermal=heat.kelvin || !heat.values.empty();
            stats[@"emission"]=rgb(thermal?heat.manual:fog.emission);
            if (thermal) {
                float lo=12000,hi=0;
                size_t hottest=0;
                auto observe=[&](float k) { if (k>0) { lo=std::min(lo,k); hi=std::max(hi,k); } };
                if (!fog.nx) observe(heat.kelvin);
                else for (size_t i=0;i<field.density.size();++i)
                    if (field.density[i]>0 || heat.independent) {
                        auto k=heat.at(i,field.density[i]);
                        if (k>hi) hottest=i;
                        observe(k);
                    }
                uint slots=layout.sparse?layout.active*64:layout.cells;
                stats[@"temperature"]=@{@"mode":heat.base?@"density":heat.values.empty()?@"uniform":@"grid",
                    @"weighting":heat.independent?@"independent":@"density",@"light_only_cells":@(layout.lightOnly),
                    @"response":heat.baked?@"baked":heat.ramp.empty()?@"blackbody":@"ramp",
                    @"stops":@(heat.ramp.size()),@"strength":@(heat.strength),@"min_kelvin":@(hi?lo:0.f),@"max_kelvin":@(hi),
                    @"source_rgb":rgb(heat.radiance.empty() || !hi?heat.source(hi):heat.radiance[hottest]*heat.strength),@"reference_kelvin":@3000,
                    @"extra_bytes":@(fog.hotCells?slots*3*sizeof(float):0)};
            }
            stats[@"total_extinction"]=rgb(fogExtinction(fog));
            stats[@"total_scattering"]=rgb(fogScattering(fog));
            stats[@"rotation"]=rgb(s.fogRotation);
            stats[@"lower"]=rgb(fog.pivot.w ? fog.pivot.xyz-fogExtent(fog) : fog.lower);
            stats[@"upper"]=rgb(fog.pivot.w ? fog.pivot.xyz+fogExtent(fog) : fog.upper);
        }
        if (s.settings.second.bounded) {
            Snapshot other;
            other.settings.camera=camera;
            other.settings.medium=s.settings.second;
            other.fogRotation=s.secondRotation;
            other.fogMirror=s.secondMirror;
            other.fogHull=s.secondHull;
            NSDictionary *region=mediumStats(other,glass,&s.secondField);
            uint active=([stats[@"eye_in_fog"] boolValue]?1u:0u) | ([region[@"eye_in_fog"] boolValue]?2u:0u);
            // A priority region displaces the other even at zero extinction.
            if (fog.overlap==FogFirst && inBox) active&=1;
            if (fog.overlap==FogSecond && insideFog(s.settings.second,s.secondHull,camera.eye)) active&=2;
            uint rule=fog.overlap;
            if (s.gridAuthoredSecond) {
                NSMutableDictionary *first=[region mutableCopy];
                region=stats;
                stats=first;
                rule=swappedOverlap(rule);
                active=((active&1)<<1)|(active>>1);
            }
            stats[@"second"]=region;
            stats[@"overlap"]=fogOverlapNames()[rule];
            stats[@"eye_region"]=@(active);
            stats[@"eye_in_fog"]=@([stats[@"eye_region"] intValue]!=0);
        }
        return stats;
    }
    return nil;
}

inline NSDictionary *refinementStats(const RefinementStats &detail) {
    return @{@"vertices":@(detail.vertices),@"triangles":@(detail.triangles),
            @"instanced_triangles":@(detail.instanced),@"displaced_instances":@(detail.displaced),
            @"max_levels":@(detail.maxLevels),@"peak_metres":@(detail.peak),@"prepare_ms":@(detail.prepareMs),
            @"adaptive_meshes":@(detail.adaptive),@"transition_faces":@(detail.transitions),
            @"capped_edges":@(detail.capped),@"probe_points":@(detail.probes),
            @"tessellate_ms":@(detail.tessellateMs),@"displace_ms":@(detail.displaceMs)};
}
struct Staging {
    fs::path dir;
    explicit Staging(const fs::path &target) {
        check(!target.filename().empty() && !fs::exists(target),"Output must be a new directory");
        auto name=(target.parent_path()/".mote-XXXXXX").string();
        check(mkdtemp(name.data())!=nullptr,"Cannot create staging directory");
        dir=name;
    }
    ~Staging() { if (!dir.empty()) { std::error_code ec; fs::remove_all(dir,ec); } }
    void publish(const fs::path &target) {
        check(renamex_np(dir.c_str(),target.c_str(),RENAME_EXCL)==0,"Cannot publish output");
        dir.clear();
    }
};

inline NSDictionary *exposureSettings(const shot::Clip *clip,NSDictionary *settings) {
    check(clip || ![settings[@"aovs"] isEqual:@"motion"],"Motion vectors require an animated shot");
    if (!clip || !clip->shutter.active()) return nil;
    check(![settings[@"noise_permille"] unsignedIntValue],"Shutter sampling requires a fixed sample budget");
    check(![settings[@"aovs"] isEqual:@"sampling"] && ![settings[@"aovs"] isEqual:@"all"],
          "Shutter strata share time. Use geometry, motion or none until time-aware sampling statistics are available");
    auto window=clip->shutter;
    return @{@"open":@(window.open),@"close":@(window.close),@"slices":@(window.slices),
             @"effective_slices":@(window.strata([settings[@"spp"] unsignedIntValue])),
             @"pattern":window.midpoint?@"midpoint":@"stratified"};
}

inline std::unique_ptr<MotionMap> motionMap(const Snapshot &s,const shot::Clip *clip,double time,NSDictionary *settings) {
    if (![settings[@"aovs"] isEqual:@"motion"]) return nullptr;
    check(clip,"Motion vectors require an animated shot");
    check(s.refinements.empty() && s.displacements.empty(),"Motion vectors require unrefined, fixed topology");
    auto motion=std::make_unique<MotionMap>(s.settings);
    auto prepare=[&](MotionProjection &projection,double target) {
        if (target<clip->start || target>clip->end) return;
        auto pose=clip->instancesOnly?clip->retime(s,target):clip->pose(target);
        configureRender(pose,settings);
        projection.prepare(s,pose,clip->deforms);
    };
    prepare(motion->earlier,time-1);
    prepare(motion->later,time+1);
    return motion;
}

// CLI and app keep the evaluator and optional device cache alive for the entire call.
inline std::unique_ptr<Renderer> makeFrame(Snapshot s,NSDictionary *settings,const shot::Clip *clip,
                                           double time,MetalCache *cache,const std::function<bool()> &cancel) {
    auto submit=[cache](Snapshot pose)->std::unique_ptr<Renderer> {
        if (cache) return cache->create(std::move(pose));
        return std::make_unique<CpuRenderer>(std::move(pose));
    };
    if (clip && [settings[@"seed_mode"] isEqual:@"per_frame"]) s.settings.seed^=scramble(uint(int(floor(time))));
    if (!exposureSettings(clip,settings)) return submit(std::move(s));
    return std::make_unique<ExposureRenderer>(std::move(s),clip->shutter,[settings[@"spp"] unsignedIntValue],
        [=](const Snapshot &reference,double delta,uint seed) { @autoreleasepool {
            check(!cancel(),"Interrupted shutter");
            auto pose=clip->instancesOnly ? clip->retime(reference,time+delta)
                                         : clip->pose(time+delta,true);
            configureRender(pose,settings);
            pose.settings.seed=seed;
            return submit(std::move(pose));
        }});
}

// One film, one immutable snapshot and one atomic publication. Used by
// both the single-frame CLI and native sequence jobs in the CLI and app.
inline int drawFrame(Snapshot s,NSMutableDictionary *options,const fs::path &target,
                     MetalCache *cache,const fs::path &shaders,Clock::time_point start,bool validate,
                     const std::function<bool()> &cancelled,
                     const std::function<void(const fs::path &)> &seal={},const shot::Clip *clip=nullptr) {
    std::string backend=[options[@"backend"] UTF8String],format=[options[@"format"] UTF8String];
    std::string aovs=[options[@"aovs"] UTF8String];
    uint spp=[options[@"spp"] unsignedIntValue],seed=[options[@"seed"] unsignedIntValue];
    bool stats=aovs=="sampling" || aovs=="all";
    uint noise=[options[@"noise_permille"] unsignedIntValue];
    uint w=[options[@"width"] unsignedIntValue],h=[options[@"height"] unsignedIntValue];
    GlassAnalysis glass{};
    configureRender(s,options,&glass);
    auto diagnostic=[&](NSString *key,NSDictionary *stats) {
        if (!stats) return;
        options[key]=stats;
        if (validate) {
            NSData *json=[NSJSONSerialization dataWithJSONObject:stats options:NSJSONWritingSortedKeys error:nullptr];
            check(json!=nil,"Diagnostic encoding failed");
            printf("%s %.*s\n",key.UTF8String,int(json.length),static_cast<const char *>(json.bytes));
        }
    };
    if (clip && !clip->waves.terms.empty()) diagnostic(@"wave_stats",clip->waves.stats(s,[options[@"time"] doubleValue]));
    diagnostic(@"interior_stats",interiorStats(s,glass));
    diagnostic(@"medium_stats",mediumStats(s,glass));
    if (NSDictionary *window=exposureSettings(clip,options)) options[@"shutter"]=window;
    if (clip && [options[@"seed_mode"] isEqual:@"per_frame"])
        options[@"effective_seed"]=@(s.settings.seed^scramble(uint(int(floor([options[@"time"] doubleValue])))));
    if (clip && clip->points.size()) {
        size_t active=0;
        for (size_t i=clip->baseCount;i<s.geometry.instances.size();++i) active+=s.geometry.instances[i].mask!=0;
        options[@"point_stats"]=@{@"count":@(clip->points.size()),@"active":@(active),
            @"prototypes":@(clip->points.prototypes.size()),@"first_instance":@(clip->baseCount+1),
            @"point_bytes":@(clip->points.size()*sizeof(Particle))};
    }
    // Keep authored resolution for retimed shutter poses. Output metadata
    // describes the stored film, which can be a smaller window.
    uint fullWidth=s.settings.width,fullHeight=s.settings.height;
    if (options[@"region"]) {
        uint k=options[@"region_scale"]?[options[@"region_scale"] unsignedIntValue]:1;
        options[@"region_scale"]=@(k);
        options[@"width"]=@(fullWidth/k); options[@"height"]=@(fullHeight/k);
        diagnostic(@"region_stats",@{@"base_width":options[@"width"],@"base_height":options[@"height"],
            @"film_width":@(fullWidth),@"film_height":@(fullHeight),@"origin_x":@(s.settings.originX),
            @"origin_y":@(s.settings.originY),@"width":@(filmWidth(s.settings)),@"height":@(filmHeight(s.settings))});
    }
    auto motion=motionMap(s,clip,[options[@"time"] doubleValue],options);
    NSDictionary *projection=options[@"region"]?[options copy]:options;
    w=filmWidth(s.settings); h=filmHeight(s.settings);
    options[@"width"]=@(w); options[@"height"]=@(h);
    printf("scene %ux%u meshes=%zu instances=%zu lights=%zu load=%.3f ms\n",w,h,s.geometry.meshes.size(),
           s.geometry.instances.size(),s.lights.size(),1000*elapsed(start));
    auto fp=s.surfaces.footprints;
    if (fp.mesh || fp.affine || fp.dynamic || fp.fallback) {
        options[@"footprint_stats"]=@{@"mesh":@(fp.mesh),@"affine":@(fp.affine),@"nonlinear":@(fp.dynamic),
                                      @"fallback":@(fp.fallback),@"instructions":@(fp.instructions)};
        if (validate) {
            NSData *json=[NSJSONSerialization dataWithJSONObject:options[@"footprint_stats"]
                                                         options:NSJSONWritingSortedKeys error:nullptr];
            check(json!=nil,"Footprint diagnostic encoding failed");
            printf("footprint_stats %.*s\n",int(json.length),static_cast<const char *>(json.bytes));
        }
    }
    if (validate) {
        if (!s.refinements.empty() || !s.displacements.empty()) {
            auto prepared=prepareCPU(std::move(s));
            prepared.validate();
            NSData *json=[NSJSONSerialization dataWithJSONObject:refinementStats(prepared.detail)
                                                         options:NSJSONWritingSortedKeys error:nullptr];
            check(json!=nil,"Refinement diagnostic encoding failed");
            printf("refinement_stats %.*s\n",int(json.length),static_cast<const char *>(json.bytes));
        }
        return 0;
    }
    double loadMs=1000*elapsed(start);
    Staging staging(target);
    std::unique_ptr<MetalCache> local;
    if (!cache && backend=="metal") local=std::make_unique<MetalCache>(shaders.c_str());
    auto renderer=makeFrame(std::move(s),projection,clip,[options[@"time"] doubleValue],
                            backend=="metal"?(cache?cache:local.get()):nullptr,cancelled);
    double readyMs=1000*elapsed(start);
    uint batch=renderBatch(fullWidth,fullHeight);
    for (uint n=0;n<spp;) {
        check(!cancelled(),"Interrupted");
        uint step=std::min(batch,spp-n);
        check(renderer->pass(step),"Render stopped");
        n+=step;
        printf("progress %u %u\n",n,spp);
    }
    check(!cancelled(),"Interrupted");
    double tracedMs=1000*elapsed(start);
    auto film=renderer->read();
    auto detail=renderer->refinementStats();
    if (detail.triangles) options[@"refinement_stats"]=refinementStats(detail);
    for (auto p:film) check(finite3(p) && simd_reduce_min(p)>=0,"Invalid radiance");
    GeometryFilm geometry;
    if (motion || aovs=="geometry" || aovs=="all") geometry=renderer->readGeometry();
    MotionFilm vectors;
    if (motion) vectors=motion->resolve(geometry.data(),geometry.size());
    MomentFilm moments;
    if (noise || stats) {
        moments=renderer->readMoments();
        uint low=spp,high=0;
        uint64_t total=0;
        for (auto a:moments) {
            check(a.count && a.count==a.target && a.count<=spp,"Incomplete sampling film");
            low=std::min(low,a.count); high=std::max(high,a.count);
            total+=a.count;
        }
        uint probe=noise && [options[@"min_spp"] unsignedIntValue]<spp?[options[@"pilot_spp"] unsignedIntValue]:0;
        options[@"sample_stats"]=@{@"minimum":@(low),@"maximum":@(high),@"mean":@(double(total)/moments.size()),
                                    @"beauty_paths":@(total),@"pilot_paths":@(probe*uint64_t(moments.size()))};
        printf("Sampling beauty=%llu pilot=%llu range=%u..%u mean=%.6f\n",
               total,probe*uint64_t(moments.size()),low,high,double(total)/moments.size());
    }
    check(!cancelled(),"Interrupted");
    double renderMs=1000*elapsed(start);
    if (format!="images") {
        std::ofstream f(staging.dir/"frame.rgba",std::ios::binary);
        f.exceptions(std::ios::badbit|std::ios::failbit);
        std::vector<float> line(4*w,1);
        for (uint y=0;y<h;y++) {
            for (uint x=0;x<w;x++) for (int c=0;c<3;c++) line[4*x+c]=film[y*w+x][c];
            f.write(reinterpret_cast<const char *>(line.data()),line.size()*sizeof(float));
        }
        f.close();
    }
    if (format!="raw") save(film,w,h,(staging.dir/"frame").c_str());
    if (motion) saveMotion(staging.dir,vectors,w,h,format);
    if (stats) saveSampling(staging.dir,moments,w,h,format);
    if (!geometry.empty()) saveGeometry(staging.dir,geometry,w,h,format);
    std::ofstream info(staging.dir/"result.json");
    info.exceptions(std::ios::failbit|std::ios::badbit);
    options[@"render_ms"]=@(renderMs);
    NSMutableDictionary *performance=[@{@"load_ms":@(loadMs),@"setup_ms":@(readyMs-loadMs),
        @"integration_ms":@(tracedMs-readyMs),@"resolve_ms":@(renderMs-tracedMs),
        @"write_ms":@(1000*elapsed(start)-renderMs)} mutableCopy];
    if (backend=="metal") {
        auto gpu=renderer->gpuStats();
        NSMutableDictionary *device=[@{
            @"shaders":@{@"library_ms":@(gpu.shaders.libraryMs),@"libraries":@(gpu.shaders.libraries),
                         @"pipeline_ms":@(gpu.shaders.pipelineMs),@"pipelines":@(gpu.shaders.pipelines)},
            @"acceleration_ms":@(gpu.accelerationMs),@"acceleration_reused":@(gpu.reused),
            @"acceleration_wall_ms":@(gpu.accelerationWallMs),
            @"acceleration_commands":@(gpu.accelerationCommands),
            @"meshes_reused":@(gpu.meshesReused),
            @"acceleration_bytes":@(gpu.accelerationBytes),@"scratch_peak_bytes":@(gpu.scratchBytes),
            @"texel_bytes":@(gpu.textureBytes),
            @"displacement_ms":@(gpu.displacementMs),@"displacement_commands":@(gpu.displacementCommands),
            @"beauty_ms":@(gpu.beautyMs),@"beauty_commands":@(gpu.beautyCommands),
            @"geometry_ms":@(gpu.geometryMs),@"geometry_commands":@(gpu.geometryCommands)} mutableCopy];
        if (gpu.specialization>=0) {
            NSMutableDictionary *flags=[@{@"anisotropic":@(bool(gpu.specialization&2)),
                @"glass_footprints":@(bool(gpu.specialization&4))} mutableCopy];
            if (gpu.layered) flags[@"procedural"]=@(bool(gpu.specialization&1));
            device[gpu.layered?@"layered":@"mapped"]=flags;
        }
        performance[@"metal"]=device;
    }
    options[@"performance"]=performance;
    NSData *metadata=[NSJSONSerialization dataWithJSONObject:options options:NSJSONWritingSortedKeys error:nullptr];
    check(metadata!=nil,"Result encoding failed");
    info.write(static_cast<const char *>(metadata.bytes),metadata.length);
    info<<'\n';
    info.close();
    check(!cancelled(),"Interrupted");
    if (seal) seal(staging.dir);
    staging.publish(target);
    printf("complete backend=%s spp=%u seed=%u render=%.3f ms total=%.3f ms output=%s\n",
           backend.c_str(),spp,seed,renderMs,1000*elapsed(start),target.c_str());
    return 0;
}
}
