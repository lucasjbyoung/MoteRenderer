#pragma once
#include "studio_io.h"
#include <charconv>
#include <zlib.h>
#include <sstream>
#include <cerrno>
#include <cstring>
#include <type_traits>
#if defined(__APPLE__) && __MAC_OS_X_VERSION_MIN_REQUIRED < 260000
#include <xlocale.h>
#endif

namespace mote::exchange {
namespace fs=std::filesystem;
constexpr size_t MiB=1024*1024;
constexpr unsigned packedOffset=4096;

// Callers pass NUL-terminated text. Parsing a decimal must never change
// the host's locale or accept a locale-specific decimal separator.
inline bool decimal(const char *text,double &value) {
#if defined(__APPLE__) && __MAC_OS_X_VERSION_MIN_REQUIRED < 260000
    // Floating-point std::from_chars requires macOS 26. Match its general
    // decimal grammar, excluding strtod's whitespace, +, hex and specials.
    const char *first=text+(*text=='-');
    if (!((*first>='0' && *first<='9') || *first=='.') ||
        (*first=='0' && (first[1]=='x' || first[1]=='X'))) return false;
    struct NumericLocale {
        locale_t handle=newlocale(LC_NUMERIC_MASK,"C",nullptr);
        ~NumericLocale() { if (handle) freelocale(handle); }
    };
    static const NumericLocale classic;
    if (!classic.handle) return false;
    char *end=nullptr;
    errno=0;
    value=strtod_l(text,&end,classic.handle);
    return end!=text && !*end && std::isfinite(value) && !(errno==ERANGE && value==0);
#else
    auto end=text+std::strlen(text);
    auto r=std::from_chars(text,end,value);
    return r.ec==std::errc() && r.ptr==end && std::isfinite(value);
#endif
}
inline NSString *nameFor(NSString *file) {
    NSString *ext=file.pathExtension.lowercaseString;
    if ([ext isEqual:@"3ds"]) return @"import_3ds";
    if ([ext isEqual:@"ply"]) return @"import_ply";
    if ([ext isEqual:@"stl"]) return @"import_stl";
    if ([ext isEqual:@"vdb"]) return @"import_vdb";
    if ([ext isEqual:@"abc"]) return @"import_abc";
    if ([ext isEqual:@"obj"]) return @"import_obj";
    if ([ext isEqual:@"gltf"] || [ext isEqual:@"glb"]) return @"import_gltf";
    return nil;
}
inline NSData *dataFor(const fs::path &file,size_t limit) {
    check(fs::is_regular_file(file) && fs::file_size(file)<=limit,"Missing or oversized model resource");
    auto data=[NSData dataWithContentsOfFile:studio::label(file.string())];
    check(data && data.length && data.length<=limit,"Cannot read model resource");
    return data;
}
inline fs::path localName(NSString *name) {
    check(name.length && name.length<=2048 && strlen(name.UTF8String)==[name lengthOfBytesUsingEncoding:NSUTF8StringEncoding],
          "Invalid local asset name");
    return [[name stringByReplacingOccurrencesOfString:@"\\" withString:@"/"] fileSystemRepresentation];
}

struct PackedArrays {
    size_t remaining=512*MiB,encoded=0;
    template<class T> NSDictionary *pack(const std::vector<T> &v,uint width,bool delta=false) {
        size_t bytes=v.size()*sizeof(T),count=v.size()/width;
        check(bytes && bytes<=remaining,"Model exceeds the 512 MiB decoded array budget");
        remaining-=bytes;
        uLongf size=compressBound(bytes);
        NSMutableData *data=[NSMutableData dataWithLength:size];
        check(compress2((Bytef *)data.mutableBytes,&size,(const Bytef *)v.data(),bytes,1)==Z_OK,"Cannot pack mesh data");
        data.length=size;
        encoded+=4*((size+2)/3);
        check(encoded<=snapshotBytes,"Model exceeds the snapshot budget");
        NSString *z=[data base64EncodedStringWithOptions:0];
        if (delta) return @{@"count":@(count),@"zlib":z,@"delta":@YES};
        return @{@"count":@(count),@"zlib":z};
    }
};

// The model folder is the only root used for automatic dependencies. Explicit
// replacement paths are provided by a file panel or by the CLI operator.
struct Model {
    fs::path source;
    NSData *input;
    NSDictionary *options,*links;
    double scale;
    bool zUp,mapsEnabled;
    size_t texels=0,externalBytes=0,triangles=0,vertices=0,instanced=0;
    NSMutableArray *materials=[NSMutableArray array],*images=[NSMutableArray array],*names=[NSMutableArray array];
    NSMutableArray *meshes=[NSMutableArray array],*instances=[NSMutableArray array],*objects=[NSMutableArray array];
    NSMutableArray *maps=[NSMutableArray array];
    NSMutableOrderedSet *warnings=[NSMutableOrderedSet orderedSet],*dependencies=[NSMutableOrderedSet orderedSet];
    NSMutableDictionary *loaded=[NSMutableDictionary dictionary],*files=[NSMutableDictionary dictionary];
    NSMutableDictionary *skipped=[NSMutableDictionary dictionary],*extra=[NSMutableDictionary dictionary];
    std::set<unsigned> consumed;
    Framing bounds;
    Model(NSString *file,NSDictionary *settings,NSDictionary *overrides):
        source(file.fileSystemRepresentation),input([nameFor(file) isEqual:@"import_obj"]?nil:dataFor(source,32*MiB)),
        options(resolvedOptions(nameFor(file),settings)),links(overrides) {
        NSDictionary *units=@{@"m":@1,@"cm":@.01,@"mm":@.001,@"in":@.0254,@"ft":@.3048};
        scale=[units[options[@"units"]] doubleValue];
        zUp=[options[@"up_axis"] isEqual:@"z"];
        mapsEnabled=[options[@"textures"] isEqual:@"relative"];
        check(mapsEnabled || !links.count,"Enable textures before relinking");
    }
    double3 point(double3 v) const { return studio::axes(v,zUp)*scale; }

    NSData *resource(const fs::path &file,NSArray *suffixes,NSMutableDictionary *entry) {
        auto root=source.parent_path();
        if (!studio::contained(file,root)) { entry[@"status"]=@"outside"; return nil; }
        if (![suffixes containsObject:studio::label(file.extension().string()).lowercaseString]) {
            entry[@"status"]=@"unsupported"; return nil;
        }
        if (!fs::is_regular_file(root/file)) { entry[@"status"]=@"missing"; return nil; }
        auto key=studio::label(file.lexically_normal().string());
        if (!files[key]) {
            check(files.count<512,"Too many model dependencies");
            auto bytes=dataFor(root/file,std::min(32*MiB,64*MiB-externalBytes));
            externalBytes+=bytes.length;
            files[key]=bytes;
            [dependencies addObject:key];
        }
        entry[@"status"]=@"resolved";
        return files[key];
    }
    // nil bytes and a non-empty file mean a relative map. The report uses
    // logical references, never a replacement's absolute path.
    NSNumber *image(unsigned material,NSString *label,const fs::path &file,NSData *bytes,
                    bool packed=false,NSString *wrap=@"repeat",NSString *filter=@"trilinear") {
        auto key=@(material+(packed?packedOffset:0));
        NSMutableDictionary *entry=[@{@"reference":label,@"material":@(material),@"key":key,
                      @"slot":packed?@"metallic_roughness":@"color"} mutableCopy];
        [maps addObject:entry];
        if (!mapsEnabled) { entry[@"status"]=@"ignored"; return nil; }
        NSString *replacement=links[key];
        if (replacement) {
            consumed.insert(key.unsignedIntValue);
            check([replacement.pathExtension.lowercaseString isEqual:@"png"],"Expected replacement PNG");
            bytes=dataFor(replacement.fileSystemRepresentation,32*MiB);
            entry[@"status"]=@"relinked";
        } else if (bytes) entry[@"status"]=@"embedded";
        else if (!file.empty()) bytes=resource(file,@[@".png",@".jpg",@".jpeg"],entry);
        else entry[@"status"]=@"unsupported";
        if (bytes) {
            NSString *space=packed?@"raw":@"srgb";
            NSString *location=replacement ?: (file.empty()?label:studio::label(file.lexically_normal().string()));
            NSArray *identity=@[location,space,wrap,filter,@(replacement!=nil),@(file.empty())];
            if (!loaded[identity]) {
                TextureInfo texture{};
                try {
                    ImageObject src(CGImageSourceCreateWithData((__bridge CFDataRef)bytes,nullptr));
                    auto tile=decodeRaster(src,texture,1001,!replacement,1048576-texels);
                    texels+=tile.pixels.size();
                    auto pixels=[NSMutableArray arrayWithCapacity:tile.pixels.size()];
                    for (auto p:tile.pixels) [pixels addObject:components3(asDouble(p))];
                    loaded[identity]=@(images.count);
                    [images addObject:@{@"space":space,@"width":@(texture.width),@"height":@(texture.height),
                                        @"wrap":wrap,@"filter":filter,@"tiles":@[@{@"number":@1001,@"pixels":pixels}]}];
                } catch (const std::exception &) {
                    check(!replacement,"Expected a readable opaque RGB8 replacement within the texture budget");
                    entry[@"status"]=@"unreadable";
                }
            }
            if (loaded[identity]) { entry[@"index"]=loaded[identity]; return loaded[identity]; }
        }
        [warnings addObject:@"Unresolved maps use constant values. Relink an opaque RGB PNG or check the texture limits."];
        return nil;
    }
    void reserveGeometry(size_t n,size_t faces) {
        check(n>0 && faces>0 && n<=300000-vertices && faces<=250000-triangles && meshes.count<16384,
              "Empty or excessive model geometry");
        vertices+=n; triangles+=faces;
    }
    void instance(NSString *name,unsigned mesh,unsigned material,NSArray *transform=nil) {
        NSMutableDictionary *item=[@{@"mesh":@(mesh),@"material":@(material)} mutableCopy];
        if (transform) item[@"transform"]=transform;
        check(instances.count<16384,"Too many model instances");
        [instances addObject:item]; [objects addObject:name];
    }
    NSDictionary *finish(unsigned sourceMeshes,NSDictionary *camera=nil,NSDictionary *animation=nil) {
        check(consumed.size()==links.count,"Relink requires an existing texture slot");
        check(instances.count,"No triangle meshes in the selected scene");
        auto doc=studio::fittedRig(bounds,options[@"view"]);
        if (camera) {
            doc[@"camera"]=camera;
            NSArray *r=camera[@"right"],*u=camera[@"up"];
            auto span=[](NSArray *v) { return length(double3{[v[0] doubleValue],[v[1] doubleValue],[v[2] doubleValue]}); };
            double width=round(600*span(r)/span(u));
            check(width>=1 && width<=4096,"Unsupported camera aspect ratio");
            doc[@"width"]=@(width);
        }
        [doc addEntriesFromDictionary:@{@"meshes":meshes,@"instances":instances,@"materials":materials}];
        if (images.count) doc[@"textures"]=images;
        if (animation) doc[@"animation"]=animation;
        auto snapshot=decodeSnapshot(doc);
        configureRender(snapshot,resolvedOptions(@"render",@{}));
        double3 size=bounds.hi-bounds.lo;
        extra[@"dimensions_m"]=@{@"width":@(size.x),@"height":@(size.y),@"depth":@(size.z)};
        [extra addEntriesFromDictionary:@{@"settings":options,@"metres_per_unit":@(scale),
            @"bounds":@[components3(bounds.lo),components3(bounds.hi)],@"meshes":@(sourceMeshes),
            @"triangles":@(triangles),@"instances":@(instances.count),@"instanced_triangles":@(instanced?:triangles),
            @"objects":objects,@"materials":names,@"maps":maps,@"warnings":warnings.array,
            @"dependencies":dependencies.array,@"skipped":skipped}];
        return @{@"snapshot":doc,@"report":extra};
    }
};
}
