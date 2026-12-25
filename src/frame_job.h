#pragma once
#include "renderer.h"
#include "output.h"
#include "geometry_output.h"
#include "preset.h"
#include <filesystem>
#include <functional>

namespace mote {
namespace fs=std::filesystem;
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

// One film, one immutable snapshot and one atomic publication. Used by
// both the single-frame CLI and native sequence jobs in the CLI and app.
inline int drawFrame(Snapshot s,NSMutableDictionary *options,const fs::path &target,
                     MetalCache *cache,const fs::path &shaders,Clock::time_point start,bool validate,
                     const std::function<bool()> &cancelled,
                     const std::function<void(const fs::path &)> &seal={}) {
    std::string backend=[options[@"backend"] UTF8String],format=[options[@"format"] UTF8String];
    std::string aovs=[options[@"aovs"] UTF8String];
    uint spp=[options[@"spp"] unsignedIntValue],seed=[options[@"seed"] unsignedIntValue];
    bool stats=aovs=="sampling" || aovs=="all";
    uint noise=[options[@"noise_permille"] unsignedIntValue];
    uint w=[options[@"width"] unsignedIntValue],h=[options[@"height"] unsignedIntValue];
    configureRender(s,options);
    w=s.settings.width; h=s.settings.height;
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
    std::unique_ptr<Renderer> renderer;
    if (cache) renderer=cache->create(std::move(s));
    else if (backend=="metal") renderer=metalRenderer(std::move(s),shaders.c_str());
    else renderer=std::make_unique<CpuRenderer>(std::move(s));
    double readyMs=1000*elapsed(start);
    uint batch=renderBatch(w,h);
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
    if (aovs=="geometry" || aovs=="all") geometry=renderer->readGeometry();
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
