#include "renderer.h"
#include "output.h"
#include "geometry_output.h"
#include "import_model.h"
#include "model_export.h"
#include "finish.h"
#include "preset.h"
#include "comparison.h"
#include "image.h"
#include "sky_input.h"
#include "contact_sheet.h"
#include "image_sequence.h"
#include "movie.h"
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
int exportStage(delivery::Request &,const char *);
void writeSnapshot(const Snapshot &);
#endif
}
using namespace mote;
static const char *usage=R"(mote-render info
mote-render schema
mote-render evaluate SHOT.mote --time FRAME
mote-render export-movie SEQUENCE_DIRECTORY [--codec h264|prores422|prores4444] [--timing timeline|consecutive]
    [--fps-num N --fps-den D] [--output NEW_FILE.mp4|NEW_FILE.mov] [--plan]
    Omit --output for verification and exact timing. Playback inherits the shot rate by default.
mote-render export-sequence SEQUENCE_DIRECTORY [--template 'frame.{frame}'] [--padding 1..8]
    [--first-number N] [--format png|tiff|exr|rgba] [--output NEW_DIRECTORY] [--plan]
    Verify all frames. Omit --output or use --plan to preview. Keep source numbers by default.
    TIFF requires linear RGBA. Other formats copy the original saved image.
mote-render contact-sheet SEQUENCE_DIRECTORY --output NEW_DIRECTORY [--page N]
    Verify up to 12 frames per page (one-based) and write contact.png.
mote-render sequence SHOT.mote [--start N --end N --step N] [--limit COUNT]
    (--plan | --output DIRECTORY [--resume]) [--retries 0..3] [--keep-going] [render options]
    --workflow FILE.json supplies preset name, start, end, step, retries and keep_going together.
    For a custom preset also pass its matching --preset FILE.motepreset.
    Queue JSON reports attempts, remaining frames and eta_ms. Failed frames exit 2.
    Keep going skips failed frames until 32 fail. Resume retries missing frames only.
    Optional --shutter '{"open":-0.25,"close":0.25,"slices":8,"pattern":"stratified"}'
    on animated render, validate or sequence. Use fixed samples with geometry or none.
    Endpoints inclusive. Limit pauses after newly rendered frames. Resume verifies existing output.
    render and validate accept --time FRACTIONAL_FRAME for animated snapshots.
mote-render preset NAME [--preset BUILTIN_OR_FILE] [--scene-size] [render options except --output]
mote-render preset-check FILE.motepreset
    Write a validated version 1 preset to stdout. Explicit settings override the preset.
mote-render import-scene TRUSTED_MODEL [--view camera|fit] [--camera N] [--lighting preview|source|daylight]
    [--enclosure keep|hide] [--normals source|flat] [--shading mapped|solid|clay|openpbr (layered build)] [--report]
    Reads FBX natively. Runs installed Blender on trusted BLEND, OBJ, USD, USDZ, PLY, STL or ABC.
    Camera zero uses the active or first perspective view. See --report for numbered views.
mote-render import-ply MESH.ply [--units m|cm|mm|in|ft] [--up-axis y|z]
    [--normals authored|smooth|flat] [--view perspective|front|top] [--report]
mote-render import-stl MESH.stl [--units mm|m|cm|in|ft] [--up-axis z|y]
    [--normals flat|smooth] [--view perspective|front|top] [--report]
    Native static meshes with studio lighting. import-scene explicitly uses Blender for PLY and STL.
mote-render import-vdb VOLUME.vdb [--grid NAME] [--sampling fit|exact] [--units m|cm|mm|in|ft]
    [--up-axis y|z] [--view perspective|front|top] [--report]
    [--temperature-grid NAME] [--temperature-mode kelvin|normalized] [--kelvin-min K] [--kelvin-max K]
    [--flame-grid NAME] [--flame-kelvin K] [--strength N] [--weighting density|independent]
    [--velocity-grid NAME] [--velocity-layout auto|centered|staggered] [--velocity-units world|index] [--velocity-scale N]
    [--next FILE.vdb ...] [--start-frame N] [--fps RATE] [--frame-step N] [--interpolation linear|hold]
    [--duration N]  Repeat --next in sample order. Duration is for a single velocity sample.
    Import trusted fog caches with mote-vdb. Default density, fit, metres and Y up.
mote-render import-abc CACHE.abc [--seconds TIME] [--units m|cm|mm|in|ft] [--up-axis y|z]
    [--normals authored|flat] [--view perspective|front|top] [--report]
    [--mode pose|animation] [--fps 24|25|30|48|50|60|24000/1001|30000/1001|60000/1001]
    Native Ogawa polygons. Seconds select a pose or the starting playhead. Requires mote-abc.
mote-render import-obj MODEL.obj [--units m|cm|mm|in|ft] [--up-axis y|z] [--normals authored|smooth|flat]
    [--colour-space linear|srgb] [--view perspective|front|top] [--textures relative|ignore] [--relink INDEX FILE.png]... [--report]
mote-render import-gltf MODEL.gltf|MODEL.glb [--units m|cm|mm|in|ft] [--up-axis y|z] [--view perspective|front|top|camera] [--camera N]
    [--shading native|diffuse|openpbr (layered build)] [--uv-transform source|identity] [--textures relative|ignore]
    [--relink INDEX FILE.png]... [--relink-packed INDEX FILE.png]... [--report]
mote-render import-3ds MODEL.3ds [--units m|cm|mm|in|ft] [--scale-mode multiply|divide|ignore]
    [--up-axis z|y] [--coordinates world|local]
    [--view perspective|front|top] [--textures relative|ignore] [--relink MATERIAL_INDEX IMAGE.png]... [--report]
    Writes a .mote snapshot to stdout. With --report, writes a JSON object containing snapshot and report.
mote-render strand SCENE.mote --instance ID --primitive ID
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
    [--region X Y WIDTH HEIGHT [--region-scale 1|2|4]] (render and validate only)
    [--spp 1..65536] [--seed UINT32] [--format images|raw|all]
    [--width PIXELS --height PIXELS] [--hit-order fast|stable] [--light-sampling power|uniform] [--aovs none|geometry|sampling|all|motion]
    [--noise-permille 0..1000] [--min-spp 1..65536] [--pilot-spp 4..256]
    [--filter box|tent|gaussian] [--filter-radius 0..4000] [--seed-mode locked|per_frame]
    [--depth 1..64] [--roulette 1..65] [--sampler stratified|independent]
Defaults: metal, 32 spp, seed 42, images. Resolution overrides preserve the authored frustum.
mote-render export-scene SHOT.mote [--format glb|gltf|obj|ply|stl] [--time FRAME]
    [--allow-lossy] [--output NEW_DIRECTORY]. Omit --output for a dry run.
    PLY and STL only: [--units m|cm|mm|in|ft] [--up-axis y|z]
Optional USD build: mote-render-usd export-scene SHOT.mote [--format usda|usdc|usdz|glb|gltf|obj|ply|stl] [--time FRAME | --animated]
    --animated writes supported shot keys to USDA, USDC or one USDZ package.
    [--allow-lossy] [--output NEW_DIRECTORY]. Omit --output for a dry run.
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
    auto parent=fs::canonical(path.data()).parent_path();
    if (parent.filename()=="MacOS" && parent.parent_path().filename()=="Contents")
        return parent.parent_path()/"Resources"/"Shaders";
    return parent.parent_path()/"src";
}
static volatile std::sig_atomic_t interrupted=0;
static void stop(int) { interrupted=1; }
static volatile std::sig_atomic_t pauseRequested=0;
static void pauseAfterFrame(int) { pauseRequested=1; }
static double frameNumber(const char *text) {
    double value;
    check(mote::exchange::decimal(text,value),"Invalid frame number");
    return value;
}

static int run(int argc,const char *const *argv,MetalCache *cache=nullptr) {
    std::string action=argc>1?argv[1]:"";
    if (action=="export-sequence" || action=="export-movie") {
        bool movie=action=="export-movie";
        check(argc>=3,usage);
        fs::path target;
        bool plan=false;
        auto options=[NSMutableDictionary dictionary];
        std::set<std::string> seen;
        for (int i=3;i<argc;i++) {
            std::string key=argv[i];
            check(seen.insert(key).second,"Repeated option");
            if (key=="--plan") { plan=true; continue; }
            check(++i<argc,usage);
            if (key=="--output") {
                check(*argv[i],"Empty destination");
                target=argv[i];
            } else if (movie) {
                if (key=="--fps-num" || key=="--fps-den")
                    options[key=="--fps-num"?@"fps_num":@"fps_den"]=@(number(argv[i]));
                else {
                    check(key=="--codec" || key=="--timing",usage);
                    NSString *value=[NSString stringWithUTF8String:argv[i]];
                    check(value,"Invalid movie option");
                    options[key=="--codec"?@"codec":@"timing"]=value;
                }
            } else if (key=="--template" || key=="--format") {
                NSString *value=[NSString stringWithUTF8String:argv[i]];
                check(value,"Invalid text");
                options[key=="--format" ? @"format" : @"template"]=value;
            } else if (key=="--padding") options[@"padding"]=@(number(argv[i]));
            else if (key=="--first-number") options[@"first_number"]=@(frameNumber(argv[i]));
            else check(false,usage);
        }
        std::signal(SIGINT,stop);
        std::signal(SIGTERM,stop);
        auto report=movie ? shot::exportMovie(argv[2],options,plan ? fs::path() : target,nil,
            []{ return interrupted!=0; },[](int,int){}) :
            shot::exportSequence(argv[2],options,target,plan || target.empty(),nil,
            []{ return interrupted!=0; },[](int,int){});
        puts([[NSString alloc] initWithData:shot::json(report) encoding:NSUTF8StringEncoding].UTF8String);
        return 0;
    }
    if (action=="contact-sheet") {
        check(argc==5 || argc==7,usage);
        fs::path target;
        int page=1;
        std::set<std::string> seen;
        for (int i=3;i<argc;i+=2) {
            std::string key=argv[i];
            check(seen.insert(key).second,"Repeated option");
            if (key=="--page") page=shot::integer(@(number(argv[i+1])),1,8334);
            else if (key=="--output") target=argv[i+1];
            else check(false,usage);
        }
        check(!target.empty(),"--output required");
        auto data=shot::contactSheet(argv[2],page);
        Staging output(target);
        check([data writeToFile:shot::name(output.dir/"contact.png") options:NSDataWritingWithoutOverwriting error:nullptr],
              "Cannot write contact sheet");
        output.publish(target);
        return 0;
    }
    if (argc==2 && action=="--help") { puts(usage); return 0; }
    if (action=="import-scene" || action=="import-3ds" || action=="import-vdb" || action=="import-abc" || action=="import-ply" || action=="import-stl" || action=="import-obj" || action=="import-gltf" || action=="navigate" || action=="strand" || action=="finish") {
        check(argc>=3,usage);
        bool finishing=action=="finish",importing=!finishing && action!="navigate" && action!="strand",report=false;
        fs::path output;
        NSString *section=[[NSString stringWithUTF8String:action.c_str()] stringByReplacingOccurrencesOfString:@"-" withString:@"_"];
        auto args=[NSMutableDictionary dictionary],links=[NSMutableDictionary dictionary];
        auto files=[NSMutableArray array];
        for (int i=3;i<argc;++i) {
            std::string option=argv[i];
            if (option=="--report" && importing && !report) { report=true; continue; }
            check(option.rfind("--",0)==0 && option.find('_')==std::string::npos && ++i<argc,usage);
            if (option=="--next" && action=="import-vdb") {
                NSString *path=[NSString stringWithUTF8String:argv[i]];
                check(path.length && files.count<15,"Expected up to 15 additional VDB files");
                [files addObject:path]; continue;
            }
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
            if ([spec[@"type"] isEqual:@"string"]) {
                NSString *value=[NSString stringWithUTF8String:argv[i]];
                check(value!=nil,"Invalid option value");
                args[key]=value;
            } else if ([spec[@"type"] isEqual:@"integer"] && ![key isEqual:@"start_frame"]) args[key]=@(number(argv[i]));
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
        if (action=="strand") {
            auto scene=loadSnapshot(argv[2]);
            configureRender(scene,resolvedOptions(@"render",@{}));
            scene.validate();
            auto opts=resolvedOptions(section,args);
            uint instance=[opts[@"instance"] unsignedIntValue],segment=[opts[@"primitive"] unsignedIntValue];
            auto &g=scene.geometry;
            check(instance && instance<=g.instances.size(),"Expected an instance ID from the geometry pass");
            uint index=g.instances[instance-1].mesh;
            const auto &m=g.meshes.at(index);
            check(m.shape==LinearStrands && segment && segment<=m.count/3,"Expected a strand segment ID");
            auto record=g.vertices.data()+m.firstVertex;
            uint strand=uint(record[3*segment-1].z);
            uint first=segment-1;
            while (first && uint(record[3*first-1].z)==strand) --first;
            NSMutableDictionary *info=[@{@"mesh":@(index),@"strand":@(strand),@"segment":@(segment-1-first)} mutableCopy];
            if (auto it=scene.surfaces.meshes.find(index);it!=scene.surfaces.meshes.end()) {
                if (!it->second.strandIds.empty()) info[@"id"]=@(it->second.strandIds.at(strand));
                if (!it->second.rootUV.empty()) {
                    auto uv=it->second.rootUV.at(strand);
                    info[@"root_uv"]=@[@(double(uv.x)),@(double(uv.y))];
                }
            }
            result=info;
        } else if (action=="import-scene") {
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
            auto converted=exchange::convert(file,args,links,nil,files);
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
#ifdef MOTE_USD
        if (action=="schema") {
            NSMutableDictionary *full=[doc mutableCopy],*section=[doc[@"export_scene"] mutableCopy];
            NSMutableDictionary *format=[section[@"format"] mutableCopy];
            NSArray *usd=doc[@"usd_export_formats"];
            format[@"enum"]=[usd arrayByAddingObjectsFromArray:format[@"enum"]];
            format[@"default"]=usd.firstObject;
            [section addEntriesFromDictionary:doc[@"usd_export_options"]];
            section[@"format"]=format;
            full[@"export_scene"]=section;
            doc=full;
        }
#endif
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
    if (action=="evaluate" && argc==5 && std::string(argv[3])=="--time") {
        shot::Clip clip(shot::readScene(argv[2]));
        NSDictionary *frame=clip.at(frameNumber(argv[4]));
        auto snapshot=decodeSnapshot(frame);
        configureRender(snapshot,renderSettings(@{}));
        NSData *data=shot::json(frame);
        check(fwrite(data.bytes,1,data.length,stdout)==data.length,"Cannot write evaluated scene");
        return 0;
    }
    bool sequence=action=="sequence",plan=false,resume=false;
    NSDictionary *workflow=nil;
    NSMutableDictionary *range=[NSMutableDictionary dictionary];
    NSNumber *time=nil;
    NSDictionary *window=nil;
    auto document=[&] {
        NSDictionary *root=shot::readScene(argv[2]);
        if (!window) return root;
        check([root[@"animation"] isKindOfClass:NSDictionary.class],"Shutter requires an animated scene");
        NSMutableDictionary *copy=[root mutableCopy],*animation=[root[@"animation"] mutableCopy];
        animation[@"shutter"]=window;
        copy[@"animation"]=animation;
        return (NSDictionary *)copy;
    };
    if (action=="export-scene") {
        auto started=Clock::now();
        auto finish=[&](const delivery::Request &request,int result) {
            if (!result && !request.folder.empty())
                fprintf(stderr,"Export time %.2f ms\n",std::chrono::duration<double,std::milli>(Clock::now()-started).count());
            return result;
        };
#ifdef MOTE_USD
        delivery::Request request(argc,argv,"usda");
        if (request.format=="usda" || request.format=="usdc" || request.format=="usdz") return finish(request,exportStage(request,argv[2]));
#else
        delivery::Request request(argc,argv,"glb");
#endif
        auto report=delivery::exportModel(request,request.read(argv[2]));
        auto data=[NSJSONSerialization dataWithJSONObject:report options:NSJSONWritingSortedKeys error:nullptr];
        check(data && fwrite(data.bytes,1,data.length,stdout)==data.length,"Cannot write export report");
        return finish(request,0);
    }
#ifdef MOTE_USD
    auto usdStage=[&] {
        auto ext=[NSString stringWithUTF8String:argv[2]].pathExtension.lowercaseString;
        return [@[@"usd",@"usda",@"usdc",@"usdz"] containsObject:ext];
    };
    if (action=="snapshot" && argc==3) {
        check(usdStage(),"Expected USD stage");
        writeSnapshot(loadStage(argv[2]));
        return 0;
    }
#endif
    NSArray *region=nil;
    NSNumber *regionScale=nil;
    bool composing=action=="preset",sceneSize=false;
    check(((validate || composing || sequence) && argc>=3) || (action=="render" && argc>=5),usage);
    NSDictionary *base=nil;
    NSDictionary *registry=controls()[@"render"];
    NSMutableDictionary *options=[NSMutableDictionary dictionary];
    fs::path target;
    std::set<std::string> seen;
    for (int i=3;i<argc;++i) {
        std::string key=argv[i];
        check(seen.insert(key).second,"Repeated option");
        if (sequence && key=="--keep-going") { range[@"keep_going"]=@YES; continue; }
        if (sequence && key=="--retries") { check(++i<argc,usage); range[@"retries"]=@(number(argv[i])); continue; }
        if (sequence && key=="--plan") { plan=true; continue; }
        if (sequence && key=="--resume") { resume=true; continue; }
        if (key=="--scene-size") { sceneSize=true; continue; }
        check(++i<argc,usage);
        std::string v=argv[i];
        if (!sequence && !composing && key=="--region") {
            check(i+3<argc,"Expected --region X Y WIDTH HEIGHT");
            region=@[@(number(v)),@(number(argv[i+1])),@(number(argv[i+2])),@(number(argv[i+3]))];
            i+=3;
            continue;
        }
        if (!sequence && !composing && key=="--region-scale") { regionScale=@(number(v)); continue; }
        if (!composing && key=="--shutter") {
            NSData *bytes=[NSData dataWithBytes:v.data() length:v.size()];
            window=[NSJSONSerialization JSONObjectWithData:bytes options:0 error:nullptr];
            check([window isKindOfClass:NSDictionary.class],"Expected a JSON shutter object");
            continue;
        }
        if (!sequence && !composing && key=="--time") { time=@(frameNumber(argv[i])); continue; }
        if (sequence && (key=="--start" || key=="--end" || key=="--step" || key=="--limit")) {
            range[[NSString stringWithUTF8String:argv[i-1]+2]]=@(frameNumber(argv[i]));
            continue;
        }
        if (sequence && key=="--workflow") {
            check(fs::is_regular_file(fs::symlink_status(v)) && fs::file_size(v)<=16384,
                  "Choose a local workflow up to 16 KiB");
            workflow=shot::workflow([NSData dataWithContentsOfFile:shot::name(v)]);
            continue;
        }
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
    if (workflow) {
        check(range.count==(range[@"limit"] ? 1u : 0u),"Do not mix workflow and range flags");
        if (!base) {
            for (NSDictionary *item in controls()[@"preset"][@"builtins"])
                if ([item[@"name"] isEqual:workflow[@"preset"]]) base=item;
        }
        check([base[@"name"] isEqual:workflow[@"preset"]],"Supply the matching preset for this workflow");
        for (NSString *key in workflow) if (![key isEqual:@"preset"]) range[key]=workflow[key];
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
    if (region) options[@"region"]=region;
    if (regionScale) options[@"region_scale"]=regionScale;
    if (composing) {
        auto name=[NSString stringWithUTF8String:argv[2]];
        check(name,"Invalid preset name");
        auto doc=presetDocument(@{@"version":@1,@"name":name,@"settings":options});
        auto json=[NSJSONSerialization dataWithJSONObject:doc options:NSJSONWritingSortedKeys error:nullptr];
        check(json && fwrite(json.bytes,1,json.length,stdout)==json.length,"Preset output failed");
        putchar('\n');
        return 0;
    }
    if (sequence) {
        check(plan ? (target.empty() && !resume) : !target.empty(),"Choose --plan or --output DIRECTORY");
        auto doc=document();
        std::signal(SIGINT,stop);
        std::signal(SIGTERM,stop);
        std::signal(SIGUSR1,pauseAfterFrame);
        auto result=shot::sequence(doc,options,range,target,resources(),resume,plan,
            []{return interrupted!=0;},[]{return pauseRequested!=0;},
            [](NSDictionary *update) {
                int frame=[update[@"frame"] intValue];
                NSString *event=update[@"event"];
                if ([event isEqual:@"rendering"] || [event isEqual:@"retrying"]) printf("begin-frame %d\n",frame);
                if ([event isEqual:@"published"])
                    printf("sequence %d %d %d 0\n",frame,[update[@"completed"] intValue],[update[@"count"] intValue]);
                NSData *record=shot::json(update);
                printf("queue %.*s\n",int(record.length),static_cast<const char *>(record.bytes));
                fflush(stdout);
            });
        puts([[NSString alloc] initWithData:shot::json(result) encoding:NSUTF8StringEncoding].UTF8String);
        return [result[@"state"] isEqual:@"failed"]?2:0;
    }
    check(validate || !target.empty(),"--output required");
    auto start=Clock::now();
    auto ext=fs::path(argv[2]).extension();
    Snapshot s;
    std::unique_ptr<shot::Clip> clip;
    if (time || window || ext==".mote") {
        auto doc=document();
        if (time || doc[@"animation"]) {
            clip=std::make_unique<shot::Clip>(doc);
            time=time ?: @(clip->time);
            s=clip->pose(time.doubleValue);
            options[@"time"]=time;
            options[@"fps"]=clip->rate;
        } else s=decodeSnapshot(doc);
    }
    else if ([[NSString stringWithUTF8String:argv[2]].pathExtension.lowercaseString isEqual:@"fbx"])
        s=decodeSnapshot(exchange::sceneVariant(exchange::sceneSource([NSString stringWithUTF8String:argv[2]]),@{})[@"snapshot"]);
    else if (exchange::nameFor([NSString stringWithUTF8String:argv[2]]))
        s=decodeSnapshot(exchange::convert([NSString stringWithUTF8String:argv[2]],@{},@{})[@"snapshot"]);
#ifdef MOTE_USD
    else if (usdStage()) s=loadStage(argv[2]);
#endif
    else throw std::runtime_error("Expected .mote, .3ds, .obj, .abc, .vdb, .ply, .stl, .fbx, .gltf or .glb scene or use optional USD build for USD stages");
    std::signal(SIGINT,stop);
    std::signal(SIGTERM,stop);
    return drawFrame(std::move(s),options,target,cache,resources(),start,validate,[]{return interrupted!=0;},{},clip.get());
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
