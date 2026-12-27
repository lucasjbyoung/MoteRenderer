#pragma once
#include "scene_export.h"
#include "import_model.h"
#include <fstream>
#include <iomanip>
#include <limits>
#include <map>

namespace mote::delivery {
// Wavefront carries independent position, UV and normal indices. Flatten each
// placement in world space without welding corners across those three tables.
struct Wavefront {
    const Snapshot &s;
    const Geometry &g;
    struct Part {
        const Instance *placement;
        const Primvar *uv=nullptr,*normals=nullptr;
    };
    std::vector<Part> parts;
    std::map<uint,uint> materials,images;
    std::set<string> blocked,losses,notes;
    size_t vertices=0,triangles=0,uvs=0,normals=0,pixels=0;
    explicit Wavefront(const Snapshot &scene):s(scene),g(scene.geometry) {}

    static string name(uint index) { return "Map_"+std::to_string(index)+".png"; }
    static simd::double3 wide(float3 v) { return {v.x,v.y,v.z}; }
    // Cofactors divided by the determinant give the inverse transpose. Only
    // its sign survives normalisation. Match winding to the reflected basis.
    struct Basis {
        simd::double3 x,y,z;
        bool mirror;
        explicit Basis(const Instance &a):
            x(cross(wide(a.y),wide(a.z))),y(cross(wide(a.z),wide(a.x))),
            z(cross(wide(a.x),wide(a.y))),mirror(dot(wide(a.x),x)<0) {}
        float3 normal(float3 v) const {
            auto n=normalize(double(v.x)*x+double(v.y)*y+double(v.z)*z);
            if (mirror) n=-n;
            return vec(float(n.x),float(n.y),float(n.z));
        }
    };
    void surface(uint id) {
        const auto &m=s.materials.at(id);
        if (m.kind==Conductor) losses.insert("Metal becomes diffuse colour.");
        else if (m.kind==Dielectric) losses.insert("Glass becomes opaque diffuse colour.");
        else if (m.kind!=Diffuse) blocked.insert("Hair and layered materials require a surface conversion.");
        if (simd_reduce_max(m.emission)>0) losses.insert("Surface emission is omitted.");
        auto binding=s.surfaces.mappings.find(id);
        if (binding==s.surfaces.mappings.end()) return;
        auto &slot=binding->second.slot;
        if (slot.normalMap || slot.roughnessMap || slot.emissionMap)
            losses.insert("Normal, roughness and emission maps are omitted.");
        if (!slot.colorMap || !images.emplace(slot.colorMap,uint(images.size())).second) return;
        auto &im=s.surfaces.atlas.images.at(slot.colorMap-1);
        pixels+=size_t(im.width)*im.height;
        if (im.address==Udim || im.role==HDR) blocked.insert("HDR and tiled UV textures are unsupported.");
        if (im.bias!=0 || im.filter!=Trilinear) losses.insert("Texture filtering resets to trilinear with zero bias.");
    }
    void plan() {
        losses.insert("Cameras, lights and sky are omitted.");
        notes.insert("One static frame in metres, Y up. Placements become separate objects.");
        if (s.settings.medium.bounded || s.settings.medium.extinction!=0)
            blocked.insert("Fog and volumes are unsupported.");
        if (!s.refinements.empty() || !s.displacements.empty())
            blocked.insert("Refinement and displacement require a baked mesh.");
        for (auto &a:g.instances) {
            if (!a.mask) { losses.insert("Hidden placements are omitted."); continue; }
            if (a.mask!=255 || a.hidden) losses.insert("Per-ray visibility and masks become fully visible.");
            auto &m=g.meshes.at(a.mesh);
            if (m.shape!=Triangles) { blocked.insert("Only triangle meshes can be exported."); continue; }
            if (parts.size()>=16384) { blocked.insert("Use at most 16,384 objects."); break; }
            if (materials.emplace(a.material,uint(materials.size())).second) surface(a.material);
            Part part{&a};
            auto entry=s.surfaces.meshes.find(a.mesh);
            if (entry!=s.surfaces.meshes.end()) {
                auto &attrs=entry->second;
                if (!attrs.normals.values.empty()) part.normals=&attrs.normals;
                if (!attrs.uv.empty()) {
                    auto mapping=s.surfaces.mappings.find(a.material);
                    auto key=mapping==s.surfaces.mappings.end()?"st":mapping->second.uv;
                    part.uv=attrs.uv.count(key)?&attrs.uv.at(key):&attrs.uv.begin()->second;
                    if (attrs.uv.size()>1) losses.insert("Only the selected UV set is exported.");
                }
            }
            parts.push_back(part);
            triangles+=m.triangles;
            vertices+=m.count;
            if (part.uv) uvs+=part.uv->values.size();
            if (part.normals) normals+=part.normals->values.size();
        }
        if (parts.empty() && blocked.empty()) blocked.insert("No visible triangle meshes.");
        if (materials.size()>4096) blocked.insert("Use up to 4,096 materials.");
        if (images.size()>511 || pixels>1048576) blocked.insert("Use at most 511 colour maps and 1,048,576 texture pixels.");
        if (triangles>2000000 || vertices+uvs+normals>3000000)
            blocked.insert("Use up to 2 million triangles and 3 million position, UV and normal rows after expansion.");
    }
    void writeOBJ(const fs::path &file) const {
        std::ofstream out(file,std::ios::binary);
        out.imbue(std::locale::classic());
        out<<std::setprecision(std::numeric_limits<float>::max_digits10)
           <<"# Mote · metres, Y up\nmtllib Scene.mtl\n";
        size_t v=1,t=1,n=1,object=0;
        for (auto &part:parts) {
            const auto &a=*part.placement;
            auto &m=g.meshes.at(a.mesh);
            Basis basis(a);
            out<<"o Object_"<<std::setfill('0')<<std::setw(5)<<++object<<"\n";
            for (uint i=0;i<m.count;++i) {
                auto p=point(a,g.vertices.at(m.firstVertex+i));
                check(finite3(p),"Invalid transformed position");
                out<<"v "<<p.x<<" "<<p.y<<" "<<p.z<<"\n";
            }
            if (part.uv) for (auto uv:part.uv->values) out<<"vt "<<uv.x<<" "<<uv.y<<"\n";
            if (part.normals) for (auto value:part.normals->values) {
                auto p=basis.normal(value);
                check(finite3(p),"Invalid transformed normal");
                out<<"vn "<<p.x<<" "<<p.y<<" "<<p.z<<"\n";
            }
            out<<"usemtl Material_"<<materials.at(a.material)<<"\ns off\n";
            for (size_t i=0;i<3ull*m.triangles;i+=3) {
                out<<"f";
                for (size_t j=0;j<3;++j) {
                    auto k=i+(basis.mirror && j?3-j:j);
                    out<<" "<<v+g.indices.at(m.index+k);
                    if (part.uv || part.normals) out<<"/";
                    if (part.uv) out<<t+part.uv->indices.at(k);
                    if (part.normals) out<<"/"<<n+part.normals->indices.at(k);
                }
                out<<"\n";
            }
            v+=m.count;
            if (part.uv) t+=part.uv->values.size();
            if (part.normals) n+=part.normals->values.size();
            check(bool(out) && out.tellp()<=256ll*1024*1024,"Cannot write OBJ or output exceeds 256 MiB");
        }
        out.close();
        check(bool(out),"Cannot finish OBJ file");
    }
    void writeMTL(const fs::path &file) const {
        std::ofstream out(file,std::ios::binary);
        out.imbue(std::locale::classic());
        out<<std::setprecision(std::numeric_limits<float>::max_digits10);
        for (auto [id,index]:materials) {
            auto c=s.materials.at(id).color;
            out<<"newmtl Material_"<<index<<"\nKd "<<c.x<<" "<<c.y<<" "<<c.z<<"\n";
            auto binding=s.surfaces.mappings.find(id);
            if (binding==s.surfaces.mappings.end()) continue;
            auto ref=binding->second.slot.colorMap;
            if (ref) {
                bool clamp=s.surfaces.atlas.images.at(ref-1).address==Edge;
                out<<"map_Kd "<<(clamp?"-clamp on ":"")<<name(images.at(ref))<<"\n";
            }
        }
        out.close();
        check(bool(out),"Cannot finish MTL file");
    }
    void verify(const fs::path &file) const {
        NSDictionary *report=exchange::convert([NSString stringWithUTF8String:file.c_str()],
            @{@"textures":@"relative",@"normals":@"authored",@"colour_space":@"linear"},@{})[@"report"];
        check([report[@"instances"] unsignedIntegerValue]==parts.size() &&
              [report[@"triangles"] unsignedIntegerValue]==triangles &&
              [report[@"materials"] count]==materials.size() &&
              ![report[@"discarded_triangles"] unsignedIntegerValue] &&
              ![report[@"skipped_polygons"] unsignedIntegerValue],"OBJ verification failed for geometry or materials");
        std::set<string> resolved;
        for (NSDictionary *map in report[@"maps"]) {
            check([map[@"status"] isEqual:@"resolved"],"Cannot reopen OBJ colour map");
            resolved.insert([map[@"reference"] UTF8String]);
        }
        for (auto [ref,index]:images)
            check(resolved.count(name(index)),"Missing OBJ colour map");
        check(resolved.size()==images.size(),"OBJ colour map count changed");
    }
    NSDictionary *run(const Request &request) {
        plan();
        if (request.frame) losses.insert("Only the selected pose is exported. Animation and shutter samples are excluded.");
        auto files=[NSMutableArray arrayWithObjects:@"Scene.obj",@"Scene.mtl",nil];
        std::vector<string> maps;
        auto &atlas=s.surfaces.atlas;
        if (blocked.empty()) {
            maps.resize(images.size());
            for (auto [ref,index]:images)
                maps[index]=png(atlas,atlas.images.at(ref-1),true,!request.folder.empty(),losses,[](float3 p){return p;});
            for (uint i=0;i<maps.size();++i) [files addObject:[NSString stringWithUTF8String:name(i).c_str()]];
        }
        bool ready=blocked.empty() && (losses.empty() || request.allow);
        if (!request.folder.empty()) {
            check(ready,"Export blocked. Run without --output for the preflight report.");
            stage(request.folder,[&](const fs::path &dir) {
                writeOBJ(dir/"Scene.obj");
                writeMTL(dir/"Scene.mtl");
                for (uint i=0;i<maps.size();++i) {
                    std::ofstream out(dir/name(i),std::ios::binary);
                    out.write(maps[i].data(),maps[i].size());
                    out.close();
                    check(bool(out),"Cannot write OBJ texture");
                }
                verify(dir/"Scene.obj");
            });
        }
        return @{@"version":@1,@"format":@"obj",@"dry_run":@(request.folder.empty()),
            @"allow_lossy":@(request.allow),@"ready":@(ready),@"time":request.frame?:NSNull.null,
            @"width":@(s.settings.width),@"height":@(s.settings.height),@"lights":@0,
            @"meshes":@(parts.size()),@"instances":@(parts.size()),@"triangles":@(triangles),
            @"vertices":@(vertices),@"materials":@(materials.size()),@"maps":@(images.size()),@"files":files,
            @"blocked":strings(blocked),@"losses":strings(losses),@"notes":strings(notes)};
    }
};
}
