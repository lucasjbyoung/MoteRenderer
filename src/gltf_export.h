#pragma once
#include "scene_export.h"
#include "import_model.h"
#include <array>
#include <fstream>

namespace mote::delivery {
// A single evaluated snapshot. Keep glTF's material binding on the primitive,
// reusing a mesh for every placement with the same geometry and material.
struct GLTF {
    const Snapshot &s;
    const Geometry &g;
    const bool binary;
    std::set<string> losses,blocked,notes;
    NSMutableArray *views=[NSMutableArray array],*accessors=[NSMutableArray array];
    NSMutableArray *meshes=[NSMutableArray array],*materials=[NSMutableArray array];
    NSMutableArray *nodes=[NSMutableArray array],*roots=[NSMutableArray array];
    NSMutableArray *images=[NSMutableArray array],*samplers=[NSMutableArray array],*textures=[NSMutableArray array];
    std::map<std::pair<uint,uint>,uint> bindings;
    std::map<uint,uint> surfaces;
    std::map<std::pair<uint,int>,uint> maps;
    std::vector<string> pngs;
    string buffer,root;
    size_t placements=0,triangles=0,vertices=0,texels=0;
    explicit GLTF(const Snapshot &scene,bool glb):s(scene),g(scene.geometry),binary(glb) {}

    static NSArray *xyz(float3 v) { return @[@(double(v.x)),@(double(v.y)),@(double(v.z))]; }
    static NSArray *matrix(float3 x,float3 y,float3 z,float3 p) {
        auto a=[NSMutableArray array];
        for (auto v:{x,y,z,p}) { [a addObjectsFromArray:xyz(v)]; [a addObject:@0]; }
        a[15]=@1;
        return a;
    }
    static NSString *imageName(uint i) { return [NSString stringWithFormat:@"Map_%u.png",i]; }
    NSNumber *view(const void *data,size_t size,uint target=0) {
        while (buffer.size()%4) buffer.push_back(0);
        NSMutableDictionary *item=[@{@"buffer":@0,@"byteOffset":@(buffer.size()),@"byteLength":@(size)} mutableCopy];
        if (target) item[@"target"]=@(target);
        buffer.append(static_cast<const char *>(data),size);
        [views addObject:item];
        return @(views.count-1);
    }
    // Apple silicon is little endian. Pack scalars explicitly to avoid SIMD padding.
    NSNumber *attribute(const std::vector<float> &data,uint width,NSArray *lo=nil,NSArray *hi=nil) {
        NSMutableDictionary *a=[@{@"bufferView":view(data.data(),data.size()*4,34962),@"componentType":@5126,
                  @"count":@(data.size()/width),@"type":width==3?@"VEC3":@"VEC2"} mutableCopy];
        if (lo) { a[@"min"]=lo; a[@"max"]=hi; }
        [accessors addObject:a];
        return @(accessors.count-1);
    }
    NSDictionary *primitive(uint mesh,uint mat) {
        const auto &m=g.meshes.at(mesh);
        const Primvar *norm=nullptr,*uv=nullptr;
        auto attrs=s.surfaces.meshes.find(mesh);
        if (attrs!=s.surfaces.meshes.end()) {
            const auto &a=attrs->second;
            if (!a.normals.values.empty()) norm=&a.normals;
            if (!a.uv.empty()) {
                auto mapping=s.surfaces.mappings.find(mat);
                auto key=mapping!=s.surfaces.mappings.end()?mapping->second.uv:"st";
                uv=a.uv.count(key)?&a.uv.at(key):&a.uv.begin()->second;
                if (a.uv.size()>1) losses.insert("Only the selected UV set is exported.");
            }
        }
        std::vector<float> positions,normals,coords;
        std::vector<uint32_t> indices;
        // Split only at a UV or shading-normal seam. Assign indices in face order.
        std::map<std::array<uint,3>,uint32_t> corners;
        float3 lo=vec(FLT_MAX),hi=-lo;
        for (size_t i=0;i<3ull*m.triangles;++i) {
            auto v=g.indices.at(m.index+i);
            auto n=norm?norm->indices.at(i):0,t=uv?uv->indices.at(i):0;
            auto [it,fresh]=corners.emplace(std::array<uint,3>{v,n,t},uint32_t(corners.size()));
            indices.push_back(it->second);
            if (!fresh) continue;
            if (++vertices>300000) {
                blocked.insert("More than 300,000 vertices after splitting UV and normal seams.");
                return nil;
            }
            auto p=g.vertices.at(m.firstVertex+v);
            lo=simd_min(lo,p); hi=simd_max(hi,p);
            positions.insert(positions.end(),{p.x,p.y,p.z});
            if (norm) {
                auto a=normalize(norm->values.at(n));
                normals.insert(normals.end(),{a.x,a.y,a.z});
            }
            if (uv) {
                auto a=uv->values.at(t);
                coords.insert(coords.end(),{a.x,1.f-a.y});
            }
        }
        NSMutableDictionary *fields=[@{@"POSITION":attribute(positions,3,xyz(lo),xyz(hi))} mutableCopy];
        if (norm) fields[@"NORMAL"]=attribute(normals,3);
        if (uv) fields[@"TEXCOORD_0"]=attribute(coords,2);
        [accessors addObject:@{@"bufferView":view(indices.data(),indices.size()*4,34963),
            @"componentType":@5125,@"count":@(indices.size()),@"type":@"SCALAR"}];
        return @{@"attributes":fields,@"indices":@(accessors.count-1),@"material":@(surfaces.at(mat))};
    }

    enum Channel { Colour, Normal, FlippedNormal, RoughR, RoughG, RoughB };
    NSNumber *texture(uint ref,Channel role) {
        auto [it,fresh]=maps.emplace(std::make_pair(ref,role),uint(images.count));
        if (!fresh) return @(it->second);
        const auto &atlas=s.surfaces.atlas;
        const auto &im=atlas.images.at(ref-1);
        texels+=size_t(im.width)*im.height;
        if (texels>1048576 || images.count>=510) blocked.insert("Use at most 510 maps and 1,048,576 texture pixels.");
        if (im.address==Udim || im.role==HDR) blocked.insert("HDR and tiled UV textures are unsupported.");
        if (!blocked.empty()) return @0;
        if (im.filter>Trilinear || im.bias!=0) losses.insert("Anisotropy and mip bias reset to standard filtering.");
        auto bytes=png(atlas,im,role==Colour,true,losses,[role](float3 p) {
            if (role>=RoughR) return vec(1,p[role-RoughR],1);
            if (role==FlippedNormal) p.y=1-p.y;
            return p;
        });
        uint i=it->second;
        if (binary) [images addObject:@{@"bufferView":view(bytes.data(),bytes.size()),@"mimeType":@"image/png"}];
        else {
            [images addObject:@{@"uri":imageName(i)}];
            pngs.push_back(std::move(bytes));
        }
        uint wrap=im.address==Edge?33071:10497;
        [samplers addObject:@{@"wrapS":@(wrap),@"wrapT":@(wrap),@"magFilter":@(im.filter==Nearest?9728:9729),
                             @"minFilter":@(im.filter==Nearest?9728:im.filter==Bilinear?9729:9987)}];
        [textures addObject:@{@"source":@(i),@"sampler":@(i)}];
        return @(i);
    }

    void material(uint index) {
        auto &m=s.materials.at(index);
        if (m.kind==Dielectric) losses.insert("Glass becomes opaque. Transmission and absorption are lost.");
        else if (m.kind!=Conductor && m.kind!=Diffuse)
            blocked.insert("Layered and hair materials require an explicit surface conversion.");
        if (simd_reduce_max(m.emission)>1) blocked.insert("Emission above one needs an extended material.");
        if (!blocked.empty()) return;
        bool metal=m.kind==Conductor;
        NSMutableArray *factor=[xyz(m.color) mutableCopy];
        [factor addObject:@1];
        NSMutableDictionary *pbr=[@{@"baseColorFactor":factor,@"metallicFactor":@(metal?1:0),
                    @"roughnessFactor":@(metal?std::sqrt(double(m.alpha)):1.)} mutableCopy];
        NSMutableDictionary *out=[@{@"pbrMetallicRoughness":pbr,@"doubleSided":@YES} mutableCopy];
        if (simd_reduce_max(m.emission)>0) {
            out[@"emissiveFactor"]=xyz(m.emission);
            notes.insert("Mote ignores emissive inputs on glTF import.");
        }
        auto mapping=s.surfaces.mappings.find(index);
        if (mapping!=s.surfaces.mappings.end()) {
            auto &slot=mapping->second.slot;
            if (slot.emissionMap) blocked.insert("Emission maps require baking.");
            if (slot.colorMap) pbr[@"baseColorTexture"]=@{@"index":texture(slot.colorMap,Colour)};
            if (slot.normalMap) {
                auto key=texture(slot.normalMap,slot.flags&FlipGreen?FlippedNormal:Normal);
                out[@"normalTexture"]=@{@"index":key,@"scale":@(slot.strength)};
                notes.insert("Normal maps rely on viewer tangents. Mote skips them on import.");
            }
            if (slot.roughnessMap) {
                auto key=texture(slot.roughnessMap,slot.flags&RoughGreen?RoughG:slot.flags&RoughBlue?RoughB:RoughR);
                pbr[@"roughnessFactor"]=@1;
                pbr[@"metallicRoughnessTexture"]=@{@"index":key};
                notes.insert("Reading packed roughness in Mote requires the OpenPBR build.");
            }
        }
        [materials addObject:out];
    }

    NSDictionary *camera() {
        auto &c=s.settings.camera;
        double w=length(c.right),h=length(c.up);
        if (dot(cross(c.right,c.up),-c.forward)<=0) blocked.insert("Use a right-handed camera.");
        if (round(600*w/h)<1 || round(600*w/h)>4096) blocked.insert("Camera aspect exceeds the import range.");
        if (c.shiftX || c.shiftY) losses.insert("The camera is centred. Film shift is lost.");
        if (c.radius) losses.insert("Depth of field becomes a pinhole camera.");
        double front=c.nearClip;
        if (!front) {
            front=c.farClip?std::min(.0001,double(c.farClip)*.5):.0001;
            if (front<FLT_MIN) blocked.insert("Camera clipping range is too small.");
            losses.insert("The camera needs a positive near plane, at most 0.1 mm from the eye.");
        }
        NSMutableDictionary *lens=[@{@"aspectRatio":@(w/h),@"yfov":@(2*atan(h)),@"znear":@(front)} mutableCopy];
        if (c.farClip) lens[@"zfar"]=@(double(c.farClip));
        [roots addObject:@(nodes.count)];
        [nodes addObject:@{@"name":@"Camera",@"camera":@0,
                           @"matrix":matrix(normalize(c.right),normalize(c.up),-c.forward,c.eye)}];
        return @{@"type":@"perspective",@"perspective":lens};
    }
    void build() {
        notes.insert("One static frame in metres, Y up. Keep the .mote master for rendering and edits.");
        if (!s.lights.empty() || s.environment.width)
            losses.insert("Lights and sky are omitted. Choose lighting in the destination app.");
        if (s.settings.medium.bounded || s.settings.medium.extinction!=0)
            blocked.insert("Fog and volumes are unsupported.");
        if (!s.refinements.empty() || !s.displacements.empty())
            blocked.insert("Refinement and displacement require a baked mesh.");
        size_t total=0;
        for (auto &a:g.instances) {
            if (!a.mask) { losses.insert("Hidden placements are omitted."); continue; }
            if (a.mask!=255 || a.hidden) losses.insert("Per-ray visibility and masks become fully visible.");
            if (!Snapshot::orthogonal(a.x,a.y) || !Snapshot::orthogonal(a.x,a.z) || !Snapshot::orthogonal(a.y,a.z))
                blocked.insert("Bake sheared transforms before exporting.");
            auto &m=g.meshes.at(a.mesh);
            if (m.shape!=Triangles) blocked.insert("Only triangle meshes can be exported.");
            total+=m.triangles;
            ++placements;
            if (placements>16384 || total>4000000) {
                blocked.insert("Use up to 16,384 placements and 4,000,000 placed triangles.");
                break;
            }
            if (bindings.emplace(std::make_pair(a.mesh,a.material),uint(bindings.size())).second)
                triangles+=m.triangles;
            surfaces.emplace(a.material,uint(surfaces.size()));
        }
        if (!placements) blocked.insert("No visible mesh placements.");
        if (triangles>250000) blocked.insert("More than 250,000 triangles across mesh and material pairs.");
        if (surfaces.size()>=4096) blocked.insert("Use fewer than 4,096 materials.");
        if (!blocked.empty()) return;
        // Tables are ordered by first use, independent of the source's sparse IDs.
        for (auto &a:g.instances) if (a.mask) {
            if (surfaces.at(a.material)==materials.count) material(a.material);
            if (!blocked.empty()) return;
            auto mesh=bindings.at({a.mesh,a.material});
            if (mesh==meshes.count) {
                auto part=primitive(a.mesh,a.material);
                if (!part) return;
                [meshes addObject:@{@"primitives":@[part]}];
            }
            [roots addObject:@(nodes.count)];
            [nodes addObject:@{@"mesh":@(mesh),@"matrix":matrix(a.x,a.y,a.z,a.p),
                               @"name":[NSString stringWithFormat:@"Object_%lu",nodes.count+1]}];
        }
        auto lens=camera();
        if (!blocked.empty()) return;
        notes.insert("Metal and diffuse colours use glTF metallic-roughness shading. Appearance depends on the viewer.");
        NSMutableDictionary *data=[@{@"byteLength":@(buffer.size())} mutableCopy];
        if (!binary) data[@"uri"]=@"Scene.bin";
        NSMutableDictionary *doc=[@{@"asset":@{@"version":@"2.0",@"generator":@"Mote"},@"scene":@0,
            @"scenes":@[@{@"nodes":roots}],@"nodes":nodes,@"cameras":@[lens],@"materials":materials,
            @"meshes":meshes,@"accessors":accessors,@"bufferViews":views,@"buffers":@[data]} mutableCopy];
        if (images.count) {
            doc[@"images"]=images;
            doc[@"textures"]=textures;
            doc[@"samplers"]=samplers;
        }
        auto json=[NSJSONSerialization dataWithJSONObject:doc options:NSJSONWritingSortedKeys error:nullptr];
        check(json,"Cannot encode glTF");
        if (binary) {
            uint32_t size=uint32_t((json.length+3)&~size_t(3));
            while (buffer.size()%4) buffer.push_back(0);
            uint32_t header[]={0x46546c67,2,uint32_t(28+size+buffer.size()),size,0x4e4f534a};
            root.append((const char *)header,sizeof(header));
            root.append((const char *)json.bytes,json.length);
            root.append(size-json.length,' ');
            uint32_t chunk[]={uint32_t(buffer.size()),0x004e4942};
            root.append((const char *)chunk,sizeof(chunk));
            root+=buffer;
        } else root.assign((const char *)json.bytes,json.length);
        if (root.size()>32ull*1024*1024) blocked.insert("The scene exceeds the 32 MiB root file limit.");
    }
    static void write(const fs::path &path,const string &bytes) {
        std::ofstream out(path,std::ios::binary);
        out.write(bytes.data(),bytes.size());
        out.close();
        check(bool(out),"Could not write the export. Check available space.");
    }
    NSDictionary *run(const Request &r) {
        build();
        if (r.frame) losses.insert("Only the selected pose is exported. Animation and shutter samples are excluded.");
        bool ready=blocked.empty() && (losses.empty() || r.allow);
        NSString *name=binary?@"Scene.glb":@"Scene.gltf";
        auto files=[NSMutableArray arrayWithObject:name];
        if (!binary) [files addObject:@"Scene.bin"];
        for (uint i=0;i<pngs.size();++i) [files addObject:imageName(i)];
        if (!r.folder.empty()) {
            check(ready,"Export blocked. Run without --output for the preflight report.");
            stage(r.folder,[&](const fs::path &temp) {
                auto file=temp/name.UTF8String;
                write(file,root);
                if (!binary) write(temp/"Scene.bin",buffer);
                for (uint i=0;i<pngs.size();++i) write(temp/imageName(i).UTF8String,pngs[i]);
                NSDictionary *replay=exchange::convert([NSString stringWithUTF8String:file.c_str()],
                    @{@"view":@"camera",@"shading":@"native",@"textures":@"relative"},@{})[@"report"];
                check([replay[@"instances"] unsignedIntegerValue]==placements &&
                      [replay[@"meshes"] unsignedIntegerValue]==bindings.size() &&
                      [replay[@"triangles"] unsignedIntegerValue]==triangles &&
                      [replay[@"materials"] count]==surfaces.size() && [replay[@"selected"] intValue]==1,
                      "glTF verification failed for geometry, materials or camera");
                for (NSDictionary *map in replay[@"maps"])
                    check([map[@"status"] isEqual:binary?@"embedded":@"resolved"],"Cannot reopen a colour map");
            });
        }
        return @{@"version":@1,@"format":binary?@"glb":@"gltf",@"dry_run":@(r.folder.empty()),
            @"allow_lossy":@(r.allow),@"ready":@(ready),@"time":r.frame?:NSNull.null,
            @"width":@(s.settings.width),@"height":@(s.settings.height),@"instances":@(placements),
            @"meshes":@(bindings.size()),@"triangles":@(triangles),@"vertices":@(vertices),
            @"materials":@(surfaces.size()),@"lights":@0,@"maps":@(images.count),@"files":files,
            @"blocked":strings(blocked),@"losses":strings(losses),@"notes":strings(notes)};
    }
};
inline NSDictionary *exportGLTF(Request &r,NSDictionary *doc) {
    check(r.format=="glb" || r.format=="gltf","Choose glb or gltf");
    auto scene=r.evaluate(doc);
    return GLTF(scene,r.format=="glb").run(r);
}
}
