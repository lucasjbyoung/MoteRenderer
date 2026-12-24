#pragma once
#include "studio_reader.h"
#include "navigation.h"
#include "image.h"
#include <map>

namespace mote::studio {
namespace fs=std::filesystem;
inline NSString *label(const std::string &name) {
    auto string=[NSString stringWithUTF8String:name.c_str()];
    return string ?: [[NSString alloc] initWithBytes:name.data() length:name.size() encoding:NSISOLatin1StringEncoding];
}
inline double3 axes(double3 v,bool zUp) { return zUp?double3{v.x,v.z,-v.y}:v; }

// Keep the authored matrix as the instance basis. In world mode the inverse
// restores object-space positions before the renderer applies the basis once.
struct Placement {
    simd::double3x3 basis;
    double3 origin;
    std::vector<double3> vertices,world;
    Placement(const Mesh &mesh,bool local,double scale,bool zUp) {
        auto inv=simd_inverse(mesh.matrix);
        for (uint i=0;i<3;++i) basis.columns[i]=axes(mesh.matrix.columns[i],zUp);
        origin=axes(mesh.origin,zUp)*scale;
        for (auto p:mesh.positions) {
            auto v=(local?p:simd_mul(inv,p-mesh.origin))*scale;
            vertices.push_back(v);
            world.push_back(simd_mul(basis,v)+origin);
        }
    }
    NSArray *transform() const {
        return @[components3(basis.columns[0]),components3(basis.columns[1]),components3(basis.columns[2]),components3(origin)];
    }
};

// Compute area-weighted corner normals before splitting by material. Duplicate
// positions at UV seams share a fan. Only directly intersecting masks contribute.
struct Fans {
    struct Fan {
        std::map<uint,double3> contributions,cache;
    };
    std::map<std::array<double,3>,Fan> byPosition;
    std::vector<double3> areas;
    std::vector<Fan *> fans;
    size_t &remaining;
    Fans(const Mesh &mesh,const Placement &p,size_t &budget):remaining(budget) {
        for (auto v:mesh.positions) fans.push_back(&byPosition[{v.x,v.y,v.z}]);
        for (auto &f:mesh.faces) {
            auto a=p.world[f.v[0]],b=p.world[f.v[1]],c=p.world[f.v[2]];
            auto n=cross(b-a,c-a);
            check(length_squared(n)>1e-24 && std::isfinite(length_squared(n)),"Degenerate 3DS triangle");
            areas.push_back(n);
            if (f.smooth) for (auto i:f.v) fans[i]->contributions[f.smooth]+=n;
        }
    }
    double3 normal(uint face,uint index,uint mask) {
        if (!mask) return areas[face];
        auto &fan=*fans[index];
        auto it=fan.cache.find(mask);
        if (it!=fan.cache.end()) return it->second;
        check(fan.contributions.size()<=remaining,"Excessive 3DS smoothing complexity");
        remaining-=fan.contributions.size();
        double3 sum{};
        for (auto &[bits,n]:fan.contributions) if (bits&mask) sum+=n;
        if (length_squared(sum)<1e-24) return areas[face];
        fan.cache[mask]=sum;
        return sum;
    }
};

inline bool contained(const fs::path &file,const fs::path &root) {
    if (file.empty() || file.is_absolute() || file.string().find(':')!=std::string::npos) return false;
    auto path=root;
    for (const auto &part:file) {
        if (part=="..") return false;
        if (part==".") continue;
        path/=part;
        if (fs::is_symlink(fs::symlink_status(path))) return false;
    }
    return true;
}
inline NSDictionary *png(const fs::path &file,size_t &texels) {
    TextureInfo info{};
    auto tile=readPNG(file.string(),info);
    check(tile.pixels.size()<=1048576-texels,"3DS texture budget exceeded");
    texels+=tile.pixels.size();
    auto pixels=[NSMutableArray arrayWithCapacity:tile.pixels.size()];
    for (auto p:tile.pixels) [pixels addObject:components3(asDouble(p))];
    return @{@"space":@"srgb",@"width":@(info.width),@"height":@(info.height),
             @"tiles":@[@{@"number":@1001,@"pixels":pixels}]};
}

inline NSMutableDictionary *fittedRig(const Framing &bounds,NSString *view) {
    auto centre=bounds.centre();
    double r=bounds.radius(),distance=bounds.distance(.55,.34375);
    check(std::isfinite(r) && r>0,"Invalid model bounds");
    auto direction=normalize(double3{-.65,-.45,-1}),up=double3{0,1,0};
    if ([view isEqual:@"front"]) direction=double3{0,0,-1};
    if ([view isEqual:@"top"]) { direction=double3{0,-1,0}; up=double3{0,0,-1}; }
    auto right=normalize(cross(direction,up)); up=normalize(cross(right,direction));
    auto camera=@{@"eye":components3(centre-direction*distance),@"forward":components3(direction),
                  @"right":components3(right*.55),@"up":components3(up*.34375),@"focus":@(distance)};
    auto light=[&](double3 delta,double3 emission) {
        auto normal=normalize(-delta);
        auto u=normalize(cross(up,normal));
        return @{@"center":components3(centre+delta*r),@"u":components3(u*r),
                 @"v":components3(cross(normal,u)*r),@"emission":components3(emission)};
    };
    // Keep the emitters outside the fitted frustum in all three views.
    auto lights=@[light(-right*2.6+up*2.-direction*1.6,double3{22,20,17}),
                  light(right*2.9+up*.65-direction*1.4,double3{12,15,19})];
    return [@{@"version":@1,@"width":@960,@"height":@600,@"camera":camera,@"lights":lights} mutableCopy];
}

inline NSDictionary *convert(NSString *path,NSDictionary *requested,NSDictionary<NSNumber *,NSString *> *links) {
    auto options=resolvedOptions(@"import_3ds",requested);
    fs::path file(path.fileSystemRepresentation);
    check(fs::is_regular_file(file) && fs::file_size(file)<=32*1024*1024,"Expected a 3DS file up to 32 MiB");
    NSData *bytes=[NSData dataWithContentsOfFile:path];
    check(bytes.length>=6 && bytes.length<=32*1024*1024,"Cannot read 3DS data");
    Editor src((const uint8_t *)bytes.bytes,bytes.length);
    bool zUp=[options[@"up_axis"] isEqual:@"z"],local=[options[@"coordinates"] isEqual:@"local"];
    bool maps=[options[@"textures"] isEqual:@"relative"];
    NSDictionary *units=@{@"m":@1,@"cm":@.01,@"mm":@.001,@"in":@.0254,@"ft":@.3048};
    double scale=[units[options[@"units"]] doubleValue];
    if ([options[@"scale_mode"] isEqual:@"multiply"]) scale*=src.scale;
    if ([options[@"scale_mode"] isEqual:@"divide"]) scale/=src.scale;
    auto materials=[NSMutableArray array],textures=[NSMutableArray array],names=[NSMutableArray array];
    auto objects=[NSMutableArray array],meshes=[NSMutableArray array],instances=[NSMutableArray array];
    auto assets=[NSMutableArray array]; auto warnings=[NSMutableOrderedSet orderedSet];
    auto unknown=[NSMutableArray array];
    for (uint tag:src.skipped) [unknown addObject:[NSString stringWithFormat:@"0x%04X",tag]];
    [warnings addObject:@"Legacy shading is approximated with diffuse surfaces. A fitted camera and studio lights replace the original rig."];
    if (src.cameras || src.lights || src.animation)
        [warnings addObject:@"Camera, light and keyframe records were skipped. Only the static editor pose is imported."];
    if (unknown.count) [warnings addObject:@"Some unsupported chunks were skipped. See the import report."];
    std::map<std::string,uint> ids;
    std::map<fs::path,uint> loaded;
    size_t texels=0,work=32000000;
    for (NSNumber *key in links)
        check(maps && key.unsignedIntegerValue<src.materials.size() &&
              !src.materials[key.unsignedIntegerValue].texture.empty(),"Relink requires an existing map and enabled textures");
    for (uint i=0;i<src.materials.size();++i) {
        auto &s=src.materials[i];
        check(ids.emplace(s.name,i).second,"Duplicate 3DS material name");
        [names addObject:label(s.name)];
        auto color=s.diffuse;
        if (!s.linear) for (uint j=0;j<3;++j) color[j]=decodeSrgb(float(color[j]));
        NSMutableDictionary *mat=[@{@"kind":@"diffuse",@"color":components3(color)} mutableCopy];
        [materials addObject:mat];
        if (s.texture.empty()) continue;
        auto key=@(i);
        auto ref=[label(s.texture) stringByReplacingOccurrencesOfString:@"\\" withString:@"/"];
        NSMutableDictionary *report=[@{@"material":key,@"reference":ref} mutableCopy];
        [assets addObject:report];
        fs::path relative(ref.fileSystemRepresentation);
        NSString *replacement=links[key];
        try {
            if (!maps) { report[@"status"]=@"ignored"; continue; }
            if (!replacement && !contained(relative,file.parent_path())) {
                report[@"status"]=@"outside"; continue;
            }
            auto image=replacement?fs::path(replacement.fileSystemRepresentation):file.parent_path()/relative;
            if (!fs::is_regular_file(image)) { check(!replacement,"Missing replacement"); report[@"status"]=@"missing"; continue; }
            if (![[label(image.extension().string()) lowercaseString] isEqual:@".png"]) {
                check(!replacement,"Invalid replacement"); report[@"status"]=@"unsupported"; continue;
            }
            auto path=image.lexically_normal();
            auto known=loaded.find(path);
            if (known==loaded.end()) {
                auto tex=png(image,texels);
                known=loaded.emplace(path,uint(textures.count)).first;
                [textures addObject:tex];
            }
            auto index=@(known->second);
            mat[@"maps"]=@{@"color":index};
            report[@"index"]=index;
            report[@"status"]=replacement?@"relinked":@"resolved";
        } catch (const std::exception &) { report[@"status"]=@"unreadable"; }
        if (replacement) check(report[@"index"]!=nil,"Expected a readable opaque RGB PNG replacement");
    }
    for (NSDictionary *asset in assets)
        if (!asset[@"index"] && maps) [warnings addObject:@"Unresolved maps use the material colour. Relink an opaque RGB PNG to restore a map."];
    std::map<uint,uint> withoutUV;
    Framing bounds;
    uint smooth=0,matrixCount=0,uvCount=0;
    for (auto &mesh:src.meshes) {
        Placement placement(mesh,local,scale,zUp);
        Fans fans(mesh,placement,work);
        matrixCount+=mesh.transformed;
        uvCount+=!mesh.uv.empty();
        std::vector<uint> groups;
        for (auto &group:mesh.groups) {
            auto it=ids.find(group);
            groups.push_back(it==ids.end()?UINT_MAX:it->second);
        }
        std::map<uint,std::vector<uint>> parts;
        for (uint i=0;i<mesh.faces.size();++i) {
            auto &f=mesh.faces[i];
            uint id=f.group<0?UINT_MAX:groups[f.group];
            smooth+=f.smooth!=0;
            if (id==UINT_MAX) {
                if (!ids.count("")) {
                    ids[""]=uint(materials.count);
                    [materials addObject:@{@"kind":@"diffuse",@"color":@[@.55,@.55,@.55]}];
                    [names addObject:@"Default"];
                    [warnings addObject:@"Faces with no known material use a neutral diffuse surface."];
                }
                id=ids[""];
            }
            if (mesh.uv.empty() && materials[id][@"maps"]) {
                if (!withoutUV.count(id)) {
                    NSMutableDictionary *copy=[materials[id] mutableCopy];
                    [copy removeObjectForKey:@"maps"];
                    withoutUV[id]=uint(materials.count);
                    [materials addObject:copy]; [names addObject:[names[id] stringByAppendingString:@" (no UV)"]];
                    [warnings addObject:@"Meshes without UVs use the untextured colour."];
                }
                id=withoutUV[id];
            }
            parts[id].push_back(i);
        }
        for (auto &[id,faces]:parts) {
            check(meshes.count<16384,"Too many 3DS material groups");
            auto points=[NSMutableArray array],ix=[NSMutableArray array],uv=[NSMutableArray array];
            auto normals=[NSMutableArray array],ni=[NSMutableArray array];
            std::map<uint,uint> table;
            for (auto i:faces) {
                auto &face=mesh.faces[i];
                for (auto j:face.v) {
                    if (!table.count(j)) {
                        table[j]=uint(points.count);
                        [points addObject:components3(placement.vertices[j])];
                        bounds.include(placement.world[j]);
                        if (!mesh.uv.empty()) [uv addObject:@[@(mesh.uv[j].x),@(mesh.uv[j].y)]];
                    }
                    [ix addObject:@(table[j])];
                    auto n=normalize(simd_mul(simd_transpose(placement.basis),fans.normal(i,j,face.smooth)));
                    [ni addObject:@(normals.count)]; [normals addObject:components3(n)];
                }
            }
            NSMutableDictionary *geometry=[@{@"vertices":points,@"indices":ix,@"normals":@{@"values":normals,@"indices":ni}} mutableCopy];
            if (uv.count) geometry[@"uv_sets"]=@[@{@"name":@"st",@"values":uv,@"indices":ix}];
            auto name=mesh.name.empty()?@"Mesh":label(mesh.name);
            [objects addObject:parts.size()==1?name:[NSString stringWithFormat:@"%@ · %@",name,names[id]]];
            [instances addObject:@{@"mesh":@(meshes.count),@"material":@(id),@"transform":placement.transform()}];
            [meshes addObject:geometry];
        }
    }
    auto doc=fittedRig(bounds,options[@"view"]);
    [doc addEntriesFromDictionary:@{@"meshes":meshes,@"instances":instances,@"materials":materials}];
    if (textures.count) doc[@"textures"]=textures;
    auto snapshot=decodeSnapshot(doc);
    configureRender(snapshot,resolvedOptions(@"render",@{}));
    auto report=@{@"settings":options,@"metres_per_unit":@(scale),@"master_scale":@(src.scale),
        @"bounds":@[components3(bounds.lo),components3(bounds.hi)],@"meshes":@(src.meshes.size()),
        @"triangles":@(src.triangles),@"smooth_faces":@(smooth),@"matrices":@(matrixCount),@"uv_meshes":@(uvCount),
        @"objects":objects,@"materials":names,@"maps":assets,@"warnings":warnings.array,
        @"skipped":@{@"cameras":@(src.cameras),@"lights":@(src.lights),@"keyframe_blocks":@(src.animation),@"chunks":unknown}};
    return @{@"snapshot":doc,@"report":report};
}
}
