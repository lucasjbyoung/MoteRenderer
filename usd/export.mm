// One evaluated frame. This target alone depends on the upstream USD SDK.
#import <Foundation/Foundation.h>
#include <pxr/usd/sdf/layer.h>
#include <arpa/inet.h>
#include <filesystem>
#include <fstream>
#include <iomanip>
#include <set>
#include <sstream>
#include <zlib.h>
#include "../src/scene.h"
#include "../src/animation.h"
#include "../src/render_options.h"

namespace mote {
Snapshot loadStage(const char *);
namespace {
namespace fs=std::filesystem;
using std::string;
constexpr size_t layerLimit=128u*1024*1024;
struct Writer {
    const Snapshot &s;
    const Geometry &g;
    std::set<uint> meshes,materials,images;
    std::set<string> blocked,losses,notes;
    std::ostringstream text;
    size_t visible=0;

    void uvName(const string &name) {
        // Only generated names and validated identifiers enter the layer.
        if (!pxr::SdfPath::IsValidIdentifier(name) || name=="normals" || name=="displayColor")
            blocked.insert("Rename UV sets to valid USD identifiers.");
    }
    explicit Writer(const Snapshot &scene):s(scene),g(s.geometry) {
        text.imbue(std::locale::classic());
        text<<std::setprecision(9);
        if (s.settings.medium.bounded || s.settings.medium.extinction!=0)
            blocked.insert("Fog and volumes are unsupported.");
        if (!s.refinements.empty() || !s.displacements.empty())
            blocked.insert("Refinement and displacement require a baked mesh.");
        if (s.environment.pixels.size()>1) blocked.insert("Textured skies are unsupported.");
        for (auto &l:s.lights)
            if (l.kind!=RectangleEmitter) blocked.insert("Use rectangle lights or a constant dome.");
        for (auto &a:g.instances) {
            if (!a.mask) { losses.insert("Hidden instances are omitted."); continue; }
            if (a.mask!=255) losses.insert("Partial traversal masks become fully enabled.");
            if (a.hidden) notes.insert("Ray visibility uses Mote primvars. Other renderers may ignore them.");
            meshes.insert(a.mesh);
            materials.insert(a.material);
            ++visible;
        }
        if (!visible) blocked.insert("No visible mesh placements.");
        if (visible>65536) blocked.insert("Export supports up to 65,536 placements.");
        if (visible>meshes.size()) notes.insert("Shared meshes use internal references. Mote expands them on import.");
        for (auto id:meshes) {
            if (g.meshes.at(id).shape!=Triangles) blocked.insert("Only triangle meshes can be exported.");
            auto it=s.surfaces.meshes.find(id);
            if (it!=s.surfaces.meshes.end()) for (auto &[name,p]:it->second.uv) uvName(name);
        }
        for (auto id:materials) {
            auto &m=s.materials.at(id);
            if (m.kind==Dielectric) losses.insert("Glass becomes opaque diffuse colour. Transmission and absorption are lost.");
            else if (m.kind!=Diffuse && m.kind!=Conductor)
                blocked.insert("Hair and layered materials need a supported surface conversion.");
            if (simd_reduce_max(m.emission)>0) blocked.insert("Emissive surfaces are unsupported.");
            if (m.kind==Conductor && m.alpha<.02f) losses.insert("Very smooth metal clamps to GGX alpha 0.02 on import.");
            auto it=s.surfaces.mappings.find(id);
            if (it==s.surfaces.mappings.end()) continue;
            uvName(it->second.uv);
            auto &slot=it->second.slot;
            if (slot.colorMap && simd_reduce_max(simd_abs(m.color-vec(1)))>0)
                losses.insert("A colour texture replaces its base tint.");
            if (slot.normalMap && slot.strength!=1) losses.insert("Normal strength is reset to one.");
            if (slot.emissionMap) blocked.insert("Emission maps are unsupported.");
            for (uint map:{slot.colorMap,slot.normalMap,slot.roughnessMap}) if (map) images.insert(map-1);
        }
        size_t pixels=0;
        for (auto id:images) {
            auto &im=s.surfaces.atlas.images.at(id);
            pixels+=size_t(im.width)*im.height;
            if (im.address==Udim || im.role==HDR) blocked.insert("HDR and tiled UV textures are unsupported.");
            if (im.filter!=Trilinear || im.bias!=0) losses.insert("Texture filtering resets to trilinear with zero bias.");
        }
        if (pixels>1048576) blocked.insert("The reader supports up to 1,048,576 texture pixels in total.");
        if (blocked.empty()) for (auto id:images) texture(id,{});
        if (!s.settings.camera.farClip) notes.insert("An unlimited camera far plane is written at 1,000,000 metres.");
        notes.insert("One static frame in metres, Y up. Sampling, render passes and edit history stay in Mote.");
    }
    void triplet(float3 v) { text<<"("<<v.x<<", "<<v.y<<", "<<v.z<<")"; }
    void transform(float3 x,float3 y,float3 z,float3 t) {
        text<<"        matrix4d xformOp:transform = (";
        for (auto v:{x,y,z}) text<<"("<<v.x<<", "<<v.y<<", "<<v.z<<", 0), ";
        text<<"("<<t.x<<", "<<t.y<<", "<<t.z<<", 1))\n"
            <<"        uniform token[] xformOpOrder = [\"xformOp:transform\"]\n";
    }
    template<class F> void list(size_t count,F emit) {
        text<<"[";
        for (size_t i=0;i<count;++i) {
            if (i) text<<", ";
            if (!(i%4096)) check(size_t(text.tellp())<layerLimit,"USD text exceeds 128 MiB");
            emit(i);
        }
        text<<"]";
    }
    static string imageName(uint id) { return "texture_"+std::to_string(id)+".png"; }

    // PNG rows start at the top, the atlas at the bottom.
    void texture(uint id,const fs::path &dir) {
        auto &atlas=s.surfaces.atlas;
        auto &im=atlas.images.at(id);
        auto start=atlas.offsets.at(im.start);
        std::vector<uint8_t> raw;
        bool rounded=false;
        for (uint row=im.height;row>0;--row) {
            raw.push_back(0);
            for (uint x=0;x<im.width;++x) {
                auto p=atlas.pixels.at(start+(row-1)*im.width+x);
                for (int c=0;c<3;++c) {
                    float v=p[c];
                    if (im.role==SRGB) v=v<=.0031308f?12.92f*v:1.055f*std::pow(v,1/2.4f)-.055f;
                    auto b=uint8_t(std::lround(255*std::clamp(v,0.f,1.f)));
                    raw.push_back(b);
                    float decoded=im.role==SRGB?decodeSrgb(b/255.f):b/255.f;
                    rounded|=std::abs(decoded-p[c])>1.e-6f;
                }
            }
        }
        if (rounded) losses.insert("Texture samples are rounded to 8-bit PNG.");
        if (dir.empty()) return;
        std::ofstream out(dir/imageName(id),std::ios::binary);
        out.write("\x89PNG\r\n\x1a\n",8);
        auto word=[&](uint n){ uint be=htonl(n);out.write((const char *)&be,4); };
        auto chunk=[&](const char *type,const uint8_t *data,size_t size) {
            word(uint(size));out.write(type,4);
            auto crc=crc32(0,(const Bytef *)type,4);
            if (size) {out.write((const char *)data,size);crc=crc32(crc,data,uInt(size));}
            word(uint(crc));
        };
        uint header[]={htonl(im.width),htonl(im.height),htonl(0x08020000),0};
        chunk("IHDR",(const uint8_t *)header,13);
        uLongf size=compressBound(raw.size());
        std::vector<uint8_t> compressed(size);
        check(compress(compressed.data(),&size,raw.data(),raw.size())==Z_OK,"Cannot compress texture");
        chunk("IDAT",compressed.data(),size);
        chunk("IEND",nullptr,0);
        out.close();
        check(bool(out),"Cannot write USD texture");
    }
    void camera() {
        auto &c=s.settings.camera;
        // 50 mm focal length, gate and offsets in tenths of a metre.
        float w=length(c.right),h=length(c.up);
        text<<"    def Camera \"Camera\" {\n"
            <<"        float focalLength = 0.5\n"
            <<"        float horizontalAperture = "<<w<<"\n"
            <<"        float verticalAperture = "<<h<<"\n"
            <<"        float horizontalApertureOffset = "<<w*c.shiftX*.5f<<"\n"
            <<"        float verticalApertureOffset = "<<h*c.shiftY*.5f<<"\n"
            <<"        float fStop = "<<(c.radius?.025f/c.radius:0)<<"\n"
            <<"        float focusDistance = "<<c.focus<<"\n"
            <<"        float2 clippingRange = ("<<c.nearClip<<", "<<(c.farClip?c.farClip:1.e6f)<<")\n";
        // Divide by the same lengths as the gate. SIMD reciprocal-square-root
        // normalisation can turn an axis-aligned basis into 0.99999994 and
        // move the depth AOV by several ulps on reimport.
        transform(c.right/w,c.up/h,-c.forward,c.eye);
        text<<"    }\n    def RenderSettings \"Render\" {\n"
            <<"        rel camera = </Mote/Camera>\n"
            <<"        uniform int2 resolution = ("<<s.settings.width<<", "<<s.settings.height<<")\n    }\n";
    }
    void lights() {
        uint i=0;
        for (auto &l:s.lights) {
            text<<"    def RectLight \"Light_"<<i++<<"\" {\n"
                <<"        float inputs:width = 2\n        float inputs:height = 2\n"
                <<"        bool inputs:normalize = false\n        float inputs:intensity = 1\n"
                <<"        color3f inputs:color = ";
            triplet(l.emission);text<<"\n";
            transform(l.u,-l.v,-normalize(cross(l.u,l.v)),l.center);
            text<<"    }\n";
        }
        if (s.environment.pixels.size()==1) {
            text<<"    def DomeLight \"Sky\" {\n        float inputs:intensity = "<<s.environment.intensity
                <<"\n        color3f inputs:color = ";
            triplet(s.environment.pixels[0]);text<<"\n    }\n";
        }
    }
    void material(uint id) {
        auto &m=s.materials.at(id);
        string path="/Mote/Material_"+std::to_string(id);
        text<<"    def Material \"Material_"<<id<<"\" {\n"
            <<"        token outputs:surface.connect = <"<<path<<"/Surface.outputs:surface>\n";
        auto it=s.surfaces.mappings.find(id);
        SurfaceSlot slot{};
        if (it!=s.surfaces.mappings.end()) {
            slot=it->second.slot;
            text<<"        def Shader \"UV\" {\n            uniform token info:id = \"UsdPrimvarReader_float2\"\n"
                <<"            string inputs:varname = \""<<it->second.uv<<"\"\n            float2 outputs:result\n        }\n";
            auto textureNode=[&](uint ref,string name) {
                if (!ref) return;
                auto &im=s.surfaces.atlas.images.at(ref-1);
                auto wrap=im.address==Edge?"clamp":"repeat";
                text<<"        def Shader \""<<name<<"\" {\n            uniform token info:id = \"UsdUVTexture\"\n"
                    <<"            asset inputs:file = @./"<<imageName(ref-1)<<"@\n"
                    <<"            token inputs:sourceColorSpace = \""<<(im.role==SRGB?"sRGB":"raw")<<"\"\n"
                    <<"            token inputs:wrapS = \""<<wrap<<"\"\n            token inputs:wrapT = \""<<wrap<<"\"\n"
                    <<"            float2 inputs:st.connect = <"<<path<<"/UV.outputs:result>\n";
                if (name=="Normal") {
                    bool flip=slot.flags&FlipGreen;
                    text<<"            float4 inputs:scale = (2, "<<(flip?-2:2)<<", 2, 1)\n"
                        <<"            float4 inputs:bias = (-1, "<<(flip?1:-1)<<", -1, 0)\n";
                }
                text<<"            float3 outputs:rgb\n            float outputs:r\n"
                    <<"            float outputs:g\n            float outputs:b\n        }\n";
            };
            textureNode(slot.colorMap,"Color");
            textureNode(slot.roughnessMap,"Roughness");
            textureNode(slot.normalMap,"Normal");
        }
        text<<"        def Shader \"Surface\" {\n            uniform token info:id = \"UsdPreviewSurface\"\n"
            <<"            float inputs:metallic = "<<(m.kind==Conductor?1:0)<<"\n";
        if (slot.colorMap) text<<"            color3f inputs:diffuseColor.connect = <"<<path<<"/Color.outputs:rgb>\n";
        else { text<<"            color3f inputs:diffuseColor = ";triplet(m.color);text<<"\n"; }
        if (slot.roughnessMap) text<<"            float inputs:roughness.connect = <"<<path<<"/Roughness.outputs:"
            <<(slot.flags&RoughGreen?"g":slot.flags&RoughBlue?"b":"r")<<">\n";
        else text<<"            float inputs:roughness = "<<(m.kind==Conductor?std::sqrt(m.alpha):1)<<"\n";
        if (slot.normalMap) text<<"            normal3f inputs:normal.connect = <"<<path<<"/Normal.outputs:rgb>\n";
        text<<"            token outputs:surface\n        }\n    }\n";
    }
    void mesh(uint id) {
        auto &m=g.meshes.at(id);
        text<<"    class Mesh \"Geometry_"<<id<<"\" {\n        uniform token subdivisionScheme = \"none\"\n"
            <<"        point3f[] points = ";
        list(m.count,[&](size_t i){triplet(g.vertices[m.firstVertex+i]);});
        text<<"\n        int[] faceVertexCounts = ";
        list(m.triangles,[&](size_t){text<<3;});
        text<<"\n        int[] faceVertexIndices = ";
        list(3ull*m.triangles,[&](size_t i){text<<g.indices[m.index+i];});
        text<<"\n";
        auto entry=s.surfaces.meshes.find(id);
        if (entry!=s.surfaces.meshes.end()) {
            auto attr=[&](const Primvar &p,string name,bool normal) {
                if (p.values.empty()) return;
                text<<"        "<<(normal?"normal3f":"texCoord2f")<<"[] primvars:"<<name<<" = ";
                list(p.values.size(),[&](size_t i) {
                    auto v=p.values[i];
                    if (normal) triplet(v); else text<<"("<<v.x<<", "<<v.y<<")";
                });
                text<<" (interpolation = \"faceVarying\")\n        int[] primvars:"<<name<<":indices = ";
                list(p.indices.size(),[&](size_t i){text<<p.indices[i];});
                text<<"\n";
            };
            attr(entry->second.normals,"normals",true);
            for (auto &[name,p]:entry->second.uv) attr(p,name,false);
        }
        text<<"    }\n";
    }
    void publish(const fs::path &folder,const string &file) {
        text<<"#usda 1.0\n(\n    defaultPrim = \"Mote\"\n    metersPerUnit = 1\n"
            <<"    upAxis = \"Y\"\n    renderSettingsPrimPath = \"/Mote/Render\"\n)\n"
            <<"def Xform \"Mote\" {\n";
        camera();lights();
        for (auto id:materials) material(id);
        for (auto id:meshes) mesh(id);
        uint i=0;
        for (auto &a:g.instances) if (a.mask) {
            text<<"    def Mesh \"Object_"<<std::setw(6)<<std::setfill('0')<<i++<<"\" (\n"
                <<"        prepend references = </Mote/Geometry_"<<a.mesh<<">\n"
                <<"        prepend apiSchemas = [\"MaterialBindingAPI\"]\n    ) {\n"
                <<"        rel material:binding = </Mote/Material_"<<a.material<<">\n";
            if (a.hidden&CameraRayMask) text<<"        bool primvars:mote:visible_camera = false (interpolation = \"constant\")\n";
            if (a.hidden&ShadowRayMask) text<<"        bool primvars:mote:visible_shadow = false (interpolation = \"constant\")\n";
            if (a.hidden&SecondaryRayMask) text<<"        bool primvars:mote:visible_secondary = false (interpolation = \"constant\")\n";
            transform(a.x,a.y,a.z,a.p);
            text<<"    }\n";
        }
        text<<"}\n";
        check(bool(text) && size_t(text.tellp())<=layerLimit,"USD text exceeds 128 MiB");
        // Author both encodings through the same pinned USD layer library.
        auto layer=pxr::SdfLayer::CreateAnonymous("scene.usda");
        check(layer && layer->ImportFromString(text.str()),"OpenUSD rejected the generated layer");
        auto dest=fs::absolute(folder);
        check(!dest.filename().empty() && dest.filename()!="." && dest.filename()!=".." &&
              fs::is_directory(dest.parent_path()) && !fs::exists(fs::symlink_status(dest)),
              "Choose a new export folder in an existing directory");
        string temp=(dest.parent_path()/".mote-usd-XXXXXX").string();
        check(mkdtemp(temp.data())!=nullptr,"Cannot stage the export in this directory");
        struct Cleanup {
            fs::path dir;
            ~Cleanup() { if (!dir.empty()) {std::error_code ec; fs::remove_all(dir,ec);} }
        } cleanup{temp};
        auto root=fs::path(temp)/file;
        for (auto id:images) texture(id,temp);
        check(layer->Export(root.string()) && fs::file_size(root)<=layerLimit,"USD layer failed or exceeds 128 MiB");
        auto replay=loadStage(root.c_str());
        check(replay.geometry.instances.size()==visible && replay.lights.size()==s.lights.size() &&
              replay.settings.width==s.settings.width && replay.settings.height==s.settings.height,
              "Export verification failed for placements, lighting or resolution");
        check(renamex_np(temp.c_str(),dest.c_str(),RENAME_EXCL)==0,"Cannot publish export. Choose a new folder.");
        cleanup.dir.clear();
    }
};
NSArray *strings(const std::set<string> &items) {
    auto result=[NSMutableArray array];
    for (auto &s:items) [result addObject:[NSString stringWithUTF8String:s.c_str()]];
    return result;
}
}

int exportStage(int argc,const char *const *argv) {
    check(argc>=3,"Expected export-scene SHOT.mote");
    string format="usda";
    fs::path folder;
    NSNumber *frame=nil;
    bool allow=false;
    std::set<string> seen;
    for (int i=3;i<argc;++i) {
        string key=argv[i];
        check(seen.insert(key).second,"Duplicate export option");
        if (key=="--allow-lossy") {allow=true;continue;}
        check(++i<argc && *argv[i],"Missing export option value");
        if (key=="--format") format=argv[i];
        else if (key=="--output") folder=argv[i];
        else if (key=="--time") {
            char *end=nullptr;
            double value=std::strtod(argv[i],&end);
            check(end!=argv[i] && !*end && std::isfinite(value),"Invalid frame");
            frame=@(value);
        } else throw std::runtime_error("Unknown export option");
    }
    check(format=="usda" || format=="usdc","Choose usda or usdc");
    auto file=fs::path(argv[2]);
    check(file.extension()==".mote" && fs::is_regular_file(file) && fs::file_size(file)<=snapshotBytes,
          "Expected a .mote file up to 256 MiB");
    NSData *bytes=[NSData dataWithContentsOfFile:[NSString stringWithUTF8String:argv[2]]];
    check(bytes && bytes.length<=snapshotBytes,"Cannot read input scene");
    NSDictionary *doc=[NSJSONSerialization JSONObjectWithData:bytes options:0 error:nullptr];
    check([doc isKindOfClass:NSDictionary.class],"Invalid .mote document");
    Snapshot scene;
    if (doc[@"animation"]) {
        shot::Clip clip(doc);
        if (!frame) frame=@(clip.time);
        scene=clip.pose(frame.doubleValue);
    } else {
        check(!frame,"--time requires an animated scene");
        scene=decodeSnapshot(doc);
    }
    NSDictionary *defaults=controls()[@"render"];
    configureRender(scene,@{@"depth":defaults[@"depth"][@"default"],@"roulette":defaults[@"roulette"][@"default"]});
    Writer writer(scene);
    if (frame) writer.notes.insert("Only the selected pose is exported. Animation and shutter samples are excluded.");
    bool ok=writer.blocked.empty() && (allow || writer.losses.empty());
    string root="Scene."+format;
    auto files=[NSMutableArray arrayWithObject:[NSString stringWithUTF8String:root.c_str()]];
    for (auto id:writer.images) [files addObject:[NSString stringWithUTF8String:Writer::imageName(id).c_str()]];
    if (!folder.empty()) {
        check(ok,"Export blocked. Run without --output for the preflight report.");
        writer.publish(folder,root);
    }
    NSDictionary *report=@{@"version":@1,@"format":[NSString stringWithUTF8String:format.c_str()],
        @"dry_run":@(folder.empty()),@"allow_lossy":@(allow),@"ready":@(ok),
        @"width":@(scene.settings.width),@"height":@(scene.settings.height),
        @"instances":@(writer.visible),@"meshes":@(writer.meshes.size()),@"materials":@(writer.materials.size()),
        @"lights":@(scene.lights.size()),@"files":files,@"time":frame ?: NSNull.null,
        @"blocked":strings(writer.blocked),@"losses":strings(writer.losses),@"notes":strings(writer.notes)};
    auto data=[NSJSONSerialization dataWithJSONObject:report options:NSJSONWritingSortedKeys error:nullptr];
    check(data && fwrite(data.bytes,1,data.length,stdout)==data.length,"Cannot write USD report");
    return 0;
}
}
