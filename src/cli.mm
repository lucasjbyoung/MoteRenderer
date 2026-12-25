#include "renderer.h"
#include "output.h"
#include "geometry_output.h"
#include "import_model.h"
#include "finish.h"
#include "preset.h"
#include "comparison.h"
#include "image.h"
#include "sky_input.h"
#include <sstream>
#include <charconv>
#include <filesystem>
#include <fstream>
#include <mach-o/dyld.h>
#include <set>
#include <iostream>
#include <csignal>

namespace fs=std::filesystem;
namespace mote {
Snapshot loadSnapshot(const char *);
#ifdef MOTE_USD
Snapshot loadStage(const char *);
void writeSnapshot(const Snapshot &);
#endif
}
using namespace mote;
static const char *usage=R"(mote-render info
mote-render schema
mote-render preset NAME [--preset BUILTIN_OR_FILE] [--scene-size] [render options except --output]
mote-render preset-check FILE.motepreset
    Write a validated version 1 preset to stdout. Explicit settings override the preset.
mote-render import-scene TRUSTED_MODEL [--view camera|fit] [--camera N] [--lighting preview|source]
    [--normals source|flat] [--shading mapped|solid|clay|openpbr (layered build)] [--report]
    Runs a separate installed Blender on trusted BLEND, FBX, OBJ, USD, USDZ, PLY, STL or ABC.
    Camera zero uses the active or first perspective view. See --report for numbered views.
mote-render import-obj MODEL.obj [--units m|cm|mm|in|ft] [--up-axis y|z] [--normals authored|smooth|flat]
    [--colour-space linear|srgb] [--view perspective|front|top] [--textures relative|ignore] [--relink INDEX FILE.png]... [--report]
mote-render import-gltf MODEL.gltf|MODEL.glb [--units m|cm|mm|in|ft] [--up-axis y|z] [--view perspective|front|top|camera] [--camera N]
    [--shading native|diffuse|openpbr (layered build)] [--uv-transform source|identity] [--textures relative|ignore]
    [--relink INDEX FILE.png]... [--relink-packed INDEX FILE.png]... [--report]
mote-render import-3ds MODEL.3ds [--units m|cm|mm|in|ft] [--scale-mode multiply|divide|ignore]
    [--up-axis z|y] [--coordinates world|local]
    [--view perspective|front|top] [--textures relative|ignore] [--relink MATERIAL_INDEX IMAGE.png]... [--report]
    Writes a .mote snapshot to stdout. With --report, writes a JSON object containing snapshot and report.
mote-render navigate SCENE.mote [--frame keep|scene|selection] [--target INDEX] [--yaw DEGREES]
    [--pitch DEGREES] [--pan-x WIDTHS] [--pan-y HEIGHTS] [--dolly FACTOR]
    Writes the resolved settings and camera to stdout.
mote-render finish RESULT_DIR --output NEW_DIRECTORY [--view agx|standard|neutral]
    [--exposure STOPS] [--denoise off|metal|cpu] [--mix PERCENT]
    Uses a separate installed Blender. Writes a display PNG and separate linear frame.
mote-render compare REFERENCE_DIR CANDIDATE_DIR [--region X Y WIDTH HEIGHT]
mote-render environment MAP.exr
mote-render texture IMAGE.png [--space srgb|linear|raw]
mote-render texture IMAGE.exr --space hdr
mote-render validate SCENE [render options except --output]
mote-render render SCENE --output NEW_DIRECTORY [--preset BUILTIN_OR_FILE] [--scene-size] [--backend metal|cpu]
    [--spp 1..65536] [--seed UINT32] [--format images|raw|all]
    [--width PIXELS --height PIXELS] [--hit-order fast|stable] [--light-sampling power|uniform] [--aovs none|geometry|sampling|all]
    [--noise-permille 0..1000] [--min-spp 1..65536] [--pilot-spp 4..256]
    [--depth 1..64] [--roulette 1..65] [--sampler stratified|independent]
Defaults: metal, 32 spp, seed 42, images. Resolution overrides preserve the authored frustum.
Optional USD build: mote-render-usd snapshot STAGE.usd (write snapshot v1 JSON to stdout))";

static uint number(const std::string &s) {
    uint n;
    auto end=s.data()+s.size();
    auto r=std::from_chars(s.data(),end,n);
    check(r.ec==std::errc() && r.ptr==end,"Expected unsigned integer");
    return n;
}
static fs::path resources() {
    uint32_t size=0;
    _NSGetExecutablePath(nullptr,&size);
    std::vector<char> path(size);
    check(_NSGetExecutablePath(path.data(),&size)==0,"Executable path");
    return fs::canonical(path.data()).parent_path().parent_path()/"src";
}
static NSDictionary *refinementStats(const RefinementStats &detail) {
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
static volatile std::sig_atomic_t interrupted=0;
static void stop(int) { interrupted=1; }

static int run(int argc,const char *const *argv,MetalCache *cache=nullptr) {
    std::string action=argc>1?argv[1]:"";
    if (argc==2 && action=="--help") { puts(usage); return 0; }
    if (action=="import-scene" || action=="import-3ds" || action=="import-obj" || action=="import-gltf" || action=="navigate" || action=="finish") {
        check(argc>=3,usage);
        bool finishing=action=="finish",importing=!finishing && action!="navigate",report=false;
        fs::path output;
        NSString *section=[[NSString stringWithUTF8String:action.c_str()] stringByReplacingOccurrencesOfString:@"-" withString:@"_"];
        auto args=[NSMutableDictionary dictionary],links=[NSMutableDictionary dictionary];
        for (int i=3;i<argc;++i) {
            std::string option=argv[i];
            if (option=="--report" && importing && !report) { report=true; continue; }
            check(option.rfind("--",0)==0 && option.find('_')==std::string::npos && ++i<argc,usage);
            if (option=="--output" && finishing) {
                check(output.empty() && *argv[i],"Expected one output directory");
                output=argv[i];
                continue;
            }
            bool packed=option=="--relink-packed" && action=="import-gltf";
            if ((option=="--relink" || packed) && importing) {
                unsigned slot=number(argv[i]);
                check(slot<exchange::packedOffset,"Invalid map material index");
                auto index=@(slot+(packed?exchange::packedOffset:0));
                check(!links[index] && ++i<argc,"Expected one replacement PNG per material");
                NSString *file=[NSString stringWithUTF8String:argv[i]];
                check(file.length,"Expected a replacement file"); links[index]=file; continue;
            }
            std::replace(option.begin(),option.end(),'-','_');
            NSString *key=[NSString stringWithUTF8String:option.c_str()+2];
            NSDictionary *spec=key?controls()[section][key]:nil;
            check(spec && !args[key],"Unknown or repeated option");
            if (spec[@"enum"]) {
                NSString *value=[NSString stringWithUTF8String:argv[i]];
                check(value!=nil,"Invalid option value");
                args[key]=value;
            } else if ([spec[@"type"] isEqual:@"integer"]) args[key]=@(number(argv[i]));
            else {
                double v;
                check(exchange::decimal(argv[i],v),"Expected number");
                args[key]=@(v);
            }
        }
        NSDictionary *result;
        if (finishing) {
            check(!output.empty(),"--output required");
            std::signal(SIGINT,stop);
            std::signal(SIGTERM,stop);
            FilmReader input(argv[2]);
            Staging staging(output);
            auto pixels=[NSMutableData dataWithLength:size_t(input.width)*input.height*16];
            check(pixels && input.input.read((char *)pixels.mutableBytes,pixels.length),"Cannot read source film");
            auto files=exchange::finish(pixels,input.width,input.height,args,^bool(){return interrupted!=0;});
            for (NSString *name in files) {
                auto path=staging.dir/name.UTF8String;
                check([files[name] writeToFile:[NSString stringWithUTF8String:path.c_str()] atomically:NO],"Finish write failed");
            }
            check(!interrupted,"Finish cancelled");
            staging.publish(output);
            NSData *info=files[@"result.json"];
            check(fwrite(info.bytes,1,info.length,stdout)==info.length,"Finish report failed");
            return 0;
        }
        if (action=="import-scene") {
            check(!links.count,"Scene conversion does not take relink arguments");
            auto file=[NSString stringWithUTF8String:argv[2]];
            check(file.length,"Invalid model path");
            auto converted=exchange::sceneVariant(exchange::sceneSource(file),args);
            auto checkScene=decodeSnapshot(converted[@"snapshot"]);
            configureRender(checkScene,resolvedOptions(@"render",@{}));
            result=report?converted:converted[@"snapshot"];
        } else if (importing) {
            auto file=[NSString stringWithUTF8String:argv[2]];
            check(file && [exchange::nameFor(file) isEqual:section],"Model extension does not match import command");
            auto converted=exchange::convert(file,args,links);
            result=report?converted:converted[@"snapshot"];
        } else {
            auto scene=loadSnapshot(argv[2]);
            configureRender(scene,resolvedOptions(@"render",@{}));
            auto opts=resolvedOptions(section,args);
            scene.settings.camera=navigate(scene.settings.camera,scene.geometry,opts);
            scene.validate();
            result=@{@"settings":opts,@"camera":cameraRecord(scene.settings.camera)};
        }
        NSData *json=[NSJSONSerialization dataWithJSONObject:result options:NSJSONWritingSortedKeys error:nullptr];
        check(json && json.length<=snapshotBytes,"Conversion exceeds the snapshot limit");
        check(fwrite(json.bytes,1,json.length,stdout)==json.length,"Conversion output failed");
        return 0;
    }
    if (action=="environment") {
        check(argc==3,usage);
#ifdef MOTE_EXR
        auto map=readEnvironment(argv[2]);
        auto &frame=map.pixels;
        auto w=map.width,h=map.height;
        auto pixels=[NSMutableArray arrayWithCapacity:frame.size()];
        for (auto p:frame) {
            [pixels addObject:@[@(double(p.x)),@(double(p.y)),@(double(p.z))]];
        }
        NSDictionary *object=@{@"width":@(w),@"height":@(h),@"pixels":pixels,@"rotation":@(map.rotation)};
        NSData *json=[NSJSONSerialization dataWithJSONObject:object options:NSJSONWritingSortedKeys error:nullptr];
        check(json && fwrite(json.bytes,1,json.length,stdout)==json.length,"Environment output failed");
        return 0;
#else
        throw std::runtime_error("Environment EXR import requires OpenEXR");
#endif
    }
    if (action=="texture") {
        check(argc==3 || (argc==5 && std::string(argv[3])=="--space"),usage);
        NSString *role=argc==3?@"srgb":[NSString stringWithUTF8String:argv[4]];
        NSArray *roles=controls()[@"snapshot"][@"properties"][@"textures"][@"items"][@"properties"][@"space"][@"enum"];
        check(role && [roles containsObject:role],"Unknown texture colour role");
        TextureInfo info{};
        Tile tile;
        if ([role isEqual:@"hdr"]) tile=readHDR(argv[2],info);
        else tile=readPNG(argv[2],info);
        check(tile.pixels.size()<=1048576,"Use up to one megapixel for JSON texture import");
        auto pixels=[NSMutableArray arrayWithCapacity:tile.pixels.size()];
        for (auto p:tile.pixels) [pixels addObject:@[@(double(p.x)),@(double(p.y)),@(double(p.z))]];
        NSDictionary *object=@{@"width":@(info.width),@"height":@(info.height),@"space":role,
                               @"tiles":@[@{@"number":@1001,@"pixels":pixels}]};
        NSData *json=[NSJSONSerialization dataWithJSONObject:object options:NSJSONWritingSortedKeys error:nullptr];
        check(json && fwrite(json.bytes,1,json.length,stdout)==json.length,"Texture output failed");
        return 0;
    }
    if (action=="compare") {
        bool crop=argc==9 && std::string(argv[4])=="--region";
        check(argc==4 || crop,usage);
        uint region[4]{};
        if (crop) for (uint i=0;i<4;i++) region[i]=number(argv[5+i]);
        NSDictionary *metrics=compareFilms(argv[2],argv[3],crop,region[0],region[1],region[2],region[3]);
        NSData *json=[NSJSONSerialization dataWithJSONObject:metrics options:NSJSONWritingSortedKeys error:nullptr];
        check(json && fwrite(json.bytes,1,json.length,stdout)==json.length,"Comparison output failed");
        putchar('\n');
        return 0;
    }
    if ((argc==2 && action=="schema") || (argc==3 && action=="preset-check")) {
        NSDictionary *doc=action=="schema"?controls():readPreset([NSString stringWithUTF8String:argv[2]]);
        NSData *json=[NSJSONSerialization dataWithJSONObject:doc options:NSJSONWritingSortedKeys error:nullptr];
        check(json!=nil,"Control schema encoding failed");
        fwrite(json.bytes,1,json.length,stdout);
        putchar('\n');
        return 0;
    }
    if (argc==2 && action=="info") {
        printf("Mote snapshot=1 arm64=%d metalRT=%d exr=%d usd=%d openpbr=%d\n",
#if defined(__arm64__)
               1,
#else
               0,
#endif
               supportsMetalRT(),
#ifdef MOTE_EXR
               1,
#else
               0,
#endif
#ifdef MOTE_USD
               1,
#else
               0,
#endif
#ifdef MOTE_PBR
               1
#else
               0
#endif
        );
        return 0;
    }
    bool validate=action=="validate";
#ifdef MOTE_USD
    if (action=="snapshot" && argc==3) {
        auto ext=fs::path(argv[2]).extension();
        check(ext==".usd" || ext==".usda" || ext==".usdc","Expected USD stage");
        writeSnapshot(loadStage(argv[2]));
        return 0;
    }
#endif
    bool composing=action=="preset",sceneSize=false;
    check(((validate || composing) && argc>=3) || (action=="render" && argc>=5),usage);
    NSDictionary *base=nil;
    NSDictionary *registry=controls()[@"render"];
    NSMutableDictionary *options=[NSMutableDictionary dictionary];
    fs::path target;
    std::set<std::string> seen;
    for (int i=3;i<argc;++i) {
        std::string key=argv[i];
        check(seen.insert(key).second,"Repeated option");
        if (key=="--scene-size") { sceneSize=true; continue; }
        check(++i<argc,usage);
        std::string v=argv[i];
        if (key=="--preset") { base=findPreset([NSString stringWithUTF8String:argv[i]]); continue; }
        if (key=="--output") { check(!validate && !composing,"No output directory for this command"); target=v; continue; }
        check(key.rfind("--",0)==0 && key.find('_')==std::string::npos,"Invalid option");
        std::replace(key.begin(),key.end(),'-','_');
        NSString *name=[NSString stringWithUTF8String:key.c_str()+2];
        check(name!=nil && registry[name]!=nil,"Unknown option");
        NSDictionary *spec=registry[name];
        if (spec[@"enum"]) {
            NSString *value=[NSString stringWithUTF8String:v.c_str()];
            check(value && [spec[@"enum"] containsObject:value],"Unknown option value");
            options[name]=value;
        } else {
            uint value=number(v);
            check(value>=[spec[@"minimum"] unsignedIntValue] && value<=[spec[@"maximum"] unsignedIntValue],
                  "Option outside supported range");
            options[name]=@(value);
        }
    }
    dimensionPair(options);
    check(!sceneSize || !options[@"width"],"Do not combine scene size with fixed dimensions");
    if (base) {
        NSMutableDictionary *settings=[base[@"settings"] mutableCopy];
        if (sceneSize) [settings removeObjectsForKeys:@[@"width",@"height"]];
        [settings addEntriesFromDictionary:options];
        options=settings;
    }
    options=renderSettings(options);
    if (composing) {
        auto name=[NSString stringWithUTF8String:argv[2]];
        check(name,"Invalid preset name");
        auto doc=presetDocument(@{@"version":@1,@"name":name,@"settings":options});
        auto json=[NSJSONSerialization dataWithJSONObject:doc options:NSJSONWritingSortedKeys error:nullptr];
        check(json && fwrite(json.bytes,1,json.length,stdout)==json.length,"Preset output failed");
        putchar('\n');
        return 0;
    }
    check(validate || !target.empty(),"--output required");
    std::string backend=[options[@"backend"] UTF8String],format=[options[@"format"] UTF8String];
    std::string aovs=[options[@"aovs"] UTF8String];
    uint spp=[options[@"spp"] unsignedIntValue],seed=[options[@"seed"] unsignedIntValue];
    bool stats=aovs=="sampling" || aovs=="all";
    uint noise=[options[@"noise_permille"] unsignedIntValue];
    uint w=[options[@"width"] unsignedIntValue],h=[options[@"height"] unsignedIntValue];
    auto start=Clock::now();
    auto ext=fs::path(argv[2]).extension();
    Snapshot s;
    if (ext==".mote") s=loadSnapshot(argv[2]);
    else if (exchange::nameFor([NSString stringWithUTF8String:argv[2]]))
        s=decodeSnapshot(exchange::convert([NSString stringWithUTF8String:argv[2]],@{},@{})[@"snapshot"]);
#ifdef MOTE_USD
    else if (ext==".usd" || ext==".usda" || ext==".usdc") s=loadStage(argv[2]);
#endif
    else throw std::runtime_error("Expected .mote, .3ds, .obj, .gltf or .glb scene or use optional USD build for USD stages");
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
    std::signal(SIGINT,stop);
    std::signal(SIGTERM,stop);
    Staging staging(target);
    std::unique_ptr<Renderer> renderer;
    if (cache) renderer=cache->create(std::move(s));
    else if (backend=="metal") renderer=metalRenderer(std::move(s),resources().c_str());
    else renderer=std::make_unique<CpuRenderer>(std::move(s));
    double readyMs=1000*elapsed(start);
    uint batch=renderBatch(w,h);
    for (uint n=0;n<spp;) {
        check(!interrupted,"Interrupted");
        uint step=std::min(batch,spp-n);
        check(renderer->pass(step),"Render stopped");
        n+=step;
        printf("progress %u %u\n",n,spp);
    }
    check(!interrupted,"Interrupted");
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
    check(!interrupted,"Interrupted");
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
    check(!interrupted,"Interrupted");
    staging.publish(target);
    printf("complete backend=%s spp=%u seed=%u render=%.3f ms total=%.3f ms output=%s\n",
           backend.c_str(),spp,seed,renderMs,1000*elapsed(start),target.c_str());
    return 0;
}
// Private lockstep protocol for Blender. One outstanding request per private
// working directory. The adapter removes out/ before sending the next request.
static int preview() {
    MetalCache device(resources().c_str());
    std::string line;
    while (!interrupted && std::getline(std::cin,line)) { @autoreleasepool {
        std::istringstream input(line);
        std::string spp,seed,aovs="none",noise="0",minimum="4",pilot="16",extra;
        check(bool(input>>spp>>seed),"Incomplete preview request");
        if (input>>aovs && input>>noise)
            check(bool(input>>minimum>>pilot) && !(input>>extra),"Expected adaptive target, minimum and pilot");
        const char *args[]={"mote-render","render","scene.mote","--format","raw",
                           "--output","out","--spp",spp.c_str(),"--seed",seed.c_str(),"--aovs",aovs.c_str(),
                           "--noise-permille",noise.c_str(),"--min-spp",minimum.c_str(),"--pilot-spp",pilot.c_str()};
        run(int(std::size(args)),args,&device);
    }}
    return 0;
}
int main(int argc,char **argv) { @autoreleasepool {
    setvbuf(stdout,nullptr,_IOLBF,0);
    try {
        if (argc==2 && std::string(argv[1])=="--preview-session") return preview();
        return run(argc,argv);
    }
    catch (const std::exception &e) { fprintf(stderr,"mote-render: %s\n",e.what()); return 1; }
}}
