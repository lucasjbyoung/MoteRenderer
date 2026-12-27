// SPDX-License-Identifier: Apache-2.0
#pragma once
#include "scene_export.h"
#include "import_model.h"
#include <array>
#include <fstream>
#include <map>

namespace mote::delivery {
// Both formats carry one static triangle mesh. Keep a single table of
// rounded output coordinates so the plan, facet normals and file agree.
struct PolygonExport {
    const Snapshot &s;
    const Request &r;
    const bool ply;
    string units,axis;
    double metres;
    struct Part {
        const Instance *instance;
        const Primvar *normals=nullptr,*uv=nullptr;
    };
    struct Vertex { float3 p,n,uv; };
    struct Face { std::array<uint,3> index; float3 normal; };
    std::vector<Part> parts;
    std::vector<Vertex> vertices;
    std::vector<Face> faces;
    std::set<string> losses,blocked,notes;
    size_t triangles=0;
    bool normals=false,uvs=false;
    float3 lo=vec(0),hi=vec(0);

    PolygonExport(const Snapshot &scene,const Request &request):
        s(scene),r(request),ply(r.format=="ply"),
        units(r.units.empty()?(ply?"m":"mm"):r.units),axis(r.upAxis.empty()?(ply?"y":"z"):r.upAxis) {
        static const std::map<string,double> scales={{"m",1},{"cm",.01},{"mm",.001},{"in",.0254},{"ft",.3048}};
        check(scales.count(units) && (axis=="y" || axis=="z"),"Invalid export units or up axis");
        metres=scales.at(units);
    }
    float3 orient(float3 a) const { return axis=="y"?a:vec(a.x,-a.z,a.y); }
    void plan() {
        losses.insert("Materials, textures, cameras, lights and sky are omitted.");
        notes.insert("One binary mesh. Match the units and up axis on import.");
        if (!ply) notes.insert("STL uses facet normals. Watertightness is not checked.");
        if (r.frame) losses.insert("Only the selected pose is exported.");
        if (s.settings.medium.bounded || s.settings.medium.extinction!=0)
            blocked.insert("Fog and volumes are unsupported.");
        if (!s.refinements.empty() || !s.displacements.empty())
            blocked.insert("Refinement and displacement require a baked mesh.");
        for (auto &a:s.geometry.instances) {
            if (!a.mask) { losses.insert("Hidden placements are omitted."); continue; }
            if (a.mask!=255 || a.hidden) losses.insert("Per-ray visibility and masks become fully visible.");
            auto &m=s.geometry.meshes.at(a.mesh);
            if (m.shape!=Triangles) { blocked.insert("Only triangle meshes can be exported."); continue; }
            Part part{&a};
            auto attrs=s.surfaces.meshes.find(a.mesh);
            if (attrs!=s.surfaces.meshes.end()) {
                auto &data=attrs->second;
                if (!data.normals.values.empty()) part.normals=&data.normals;
                if (!data.uv.empty()) {
                    auto mapping=s.surfaces.mappings.find(a.material);
                    auto key=mapping==s.surfaces.mappings.end()?"st":mapping->second.uv;
                    part.uv=data.uv.count(key)?&data.uv.at(key):&data.uv.begin()->second;
                    if (ply && data.uv.size()>1) losses.insert("Only the selected UV set is exported.");
                }
            }
            if (!ply && (part.normals || part.uv)) losses.insert("STL drops vertex normals and UVs.");
            normals|=ply && part.normals;
            uvs|=ply && part.uv;
            parts.push_back(part);
            triangles+=m.triangles;
        }
        if (parts.empty() && blocked.empty()) blocked.insert("No visible triangle meshes.");
        if (triangles>250000) blocked.insert("Use at most 250,000 triangles after expanding instances.");
        if (parts.size()>1) losses.insert("Objects and instances merge into one mesh.");
        if (!blocked.empty()) return;
        faces.reserve(triangles);
        // STL readers weld equal positions. PLY instead indexes the complete
        // corner, local to each placement, to keep UV and normal seams.
        std::map<std::array<float,3>,uint> welded;
        for (auto &part:parts) {
            auto &a=*part.instance;
            auto &m=s.geometry.meshes.at(a.mesh);
            PlacementBasis basis(a);
            if (uvs && !part.uv) losses.insert("Missing UVs are filled with zero.");
            if (normals && !part.normals) notes.insert("Missing vertex normals use flat faces.");
            std::map<std::array<uint,3>,uint> corners;
            for (uint f=0;f<m.triangles;++f) {
                std::array<uint,3> k,pos;
                float3 p[3];
                for (uint j=0;j<3;++j) {
                    k[j]=3*f+(basis.mirror && j?3-j:j);
                    pos[j]=s.geometry.indices.at(m.index+k[j]);
                    auto v=orient(point(a,s.geometry.vertices.at(m.firstVertex+pos[j])));
                    p[j]=vec(float(v.x/metres),float(v.y/metres),float(v.z/metres));
                    if (!finite3(p[j])) { blocked.insert("Coordinates exceed the output range."); return; }
                }
                auto n=cross(exportPoint(p[1])-exportPoint(p[0]),exportPoint(p[2])-exportPoint(p[0]));
                double area2=dot(n,n)*metres*metres*metres*metres;
                if (!std::isfinite(area2) || area2<=1.e-24) {
                    blocked.insert("A triangle collapses at this scale. Try metres."); return;
                }
                n=normalize(n);
                Face face{{},vec(float(n.x),float(n.y),float(n.z))};
                for (uint j=0;j<3;++j) {
                    uint next=uint(vertices.size());
                    uint ni=part.normals && normals?part.normals->indices.at(k[j]):(normals?f:0);
                    uint ti=uvs && part.uv?part.uv->indices.at(k[j]):0;
                    auto v=p[j];
                    uint id=ply?corners.try_emplace(std::array<uint,3>{pos[j],ni,ti},next).first->second:
                                welded.try_emplace(std::array<float,3>{v.x,v.y,v.z},next).first->second;
                    face.index[j]=id;
                    if (id!=next) continue;
                    if (next>=300000) { blocked.insert("Use at most 300,000 vertices after seam splitting."); return; }
                    auto normal=normals && part.normals?orient(basis.normal(part.normals->values.at(ni))):face.normal;
                    auto uv=uvs && part.uv?part.uv->values.at(ti):vec(0);
                    check(finite3(normal),"Invalid transformed normal");
                    if (next==0) lo=hi=v;
                    lo=simd_min(lo,v); hi=simd_max(hi,v);
                    vertices.push_back({v,normal,uv});
                }
                faces.push_back(face);
            }
        }
    }

    string header() const {
        if (!ply) {
            string value="Mote STL, "+units+", "+axis+" up";
            value.resize(80,' ');
            return value;
        }
        string value="ply\nformat binary_little_endian 1.0\ncomment Mote "+units+", "+axis+" up\n";
        value+="element vertex "+std::to_string(vertices.size())+"\nproperty float x\nproperty float y\nproperty float z\n";
        if (normals) value+="property float nx\nproperty float ny\nproperty float nz\n";
        if (uvs) value+="property float s\nproperty float t\n";
        value+="element face "+std::to_string(faces.size())+"\nproperty list uchar int vertex_indices\nend_header\n";
        return value;
    }
    void write(const fs::path &file,const string &head,size_t bytes) const {
        std::ofstream out(file,std::ios::binary);
        auto word=[&](uint32_t n) {
            uint8_t b[]={uint8_t(n),uint8_t(n>>8),uint8_t(n>>16),uint8_t(n>>24)};
            out.write((const char *)b,4);
        };
        auto real=[&](float v) { uint32_t n; std::memcpy(&n,&v,4); word(n); };
        auto triple=[&](float3 p) { real(p.x); real(p.y); real(p.z); };
        out.write(head.data(),head.size());
        if (ply) {
            for (auto &v:vertices) {
                triple(v.p);
                if (normals) triple(v.n);
                if (uvs) { real(v.uv.x); real(v.uv.y); }
            }
            for (auto &face:faces) {
                out.put(3);
                for (auto i:face.index) word(i);
            }
        } else {
            word(uint32_t(faces.size()));
            for (auto &face:faces) {
                triple(face.normal);
                for (auto i:face.index) triple(vertices[i].p);
                out.put(0); out.put(0);
            }
        }
        out.close();
        check(bool(out) && fs::file_size(file)==bytes,"Incomplete mesh export");
        NSDictionary *options=@{@"units":@(units.c_str()),@"up_axis":@(axis.c_str())};
        NSDictionary *report=exchange::convert(@(file.c_str()),options,@{})[@"report"];
        check([report[@"triangles"] unsignedIntegerValue]==triangles &&
              [report[@"points"] unsignedIntegerValue]==vertices.size() &&
              ![report[@"opposed_normals"] unsignedIntegerValue] &&
              ![report[@"discarded_triangles"] unsignedIntegerValue] &&
              ![report[@"skipped_polygons"] unsignedIntegerValue] &&
              [report[@"vertex_normals"] boolValue]==normals && [report[@"vertex_uvs"] boolValue]==uvs,
              "Mesh verification failed");
    }
    NSDictionary *run() {
        plan();
        string name=ply?"Scene.ply":"Scene.stl";
        auto head=header();
        size_t bytes=ply?head.size()+vertices.size()*(12+12*normals+8*uvs)+faces.size()*13:84+50*faces.size();
        bool valid=blocked.empty(),ready=valid && r.allow;
        if (!r.folder.empty()) {
            check(ready,"Export blocked. Run without --output for the preflight report.");
            stage(r.folder,[&](const fs::path &dir) {write(dir/name,head,bytes);});
        }
        auto size=exportPoint(hi)-exportPoint(lo);
        return @{@"version":@1,@"format":@(r.format.c_str()),@"dry_run":@(r.folder.empty()),
            @"allow_lossy":@(r.allow),@"ready":@(ready),@"time":r.frame?:NSNull.null,
            @"width":@(s.settings.width),@"height":@(s.settings.height),@"lights":@0,
            @"units":@(units.c_str()),@"up_axis":@(axis.c_str()),@"size_xyz":valid?@[@(size.x),@(size.y),@(size.z)]:@[],
            @"file_bytes":@(valid?bytes:0),@"meshes":@(valid?1:0),@"instances":@(parts.size()),
            @"triangles":@(triangles),@"vertices":@(valid?vertices.size():0),@"materials":@0,@"maps":@0,
            @"vertex_normals":@(normals),@"vertex_uvs":@(uvs),@"files":@[@(name.c_str())],
            @"blocked":strings(blocked),@"losses":strings(losses),@"notes":strings(notes)};
    }
};
}
