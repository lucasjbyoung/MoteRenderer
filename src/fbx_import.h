#pragma once
#include "model_io.h"
#define UFBX_REAL_IS_FLOAT
#include "../build/ufbx/ufbx.h"
#undef UFBX_REAL_IS_FLOAT
#include <zlib.h>
#include <memory>

// The reader owns the parser only until it has built a portable v1 snapshot.
// Never let the parser fetch an external reference or run a host process.
namespace mote::exchange::fbx {
inline NSString *text(ufbx_string s) {
    return [[NSString alloc] initWithBytes:s.data length:s.length encoding:NSUTF8StringEncoding] ?: @"";
}
inline float3 xyz(ufbx_vec3 p) { return vec(p.x,p.y,p.z); }
inline NSArray *values(float3 p) { return components3(asDouble(p)); }

// Recognise exporters that duplicate complete geometry for each plant or prop.
// Hash buckets only narrow the search. Compare every stream we consume before
// sharing, including per-face slots. Material assignments belong to the node.
template<class List> bool same(List a,List b) {
    return a.count==b.count && (!a.count || !memcmp(a.data,b.data,a.count*sizeof(*a.data)));
}
inline bool equal(const ufbx_mesh &a,const ufbx_mesh &b) {
    return same(a.vertices,b.vertices) && same(a.vertex_indices,b.vertex_indices) &&
        same(a.faces,b.faces) && same(a.face_material,b.face_material) &&
        same(a.vertex_normal.values,b.vertex_normal.values) && same(a.vertex_normal.indices,b.vertex_normal.indices) &&
        same(a.vertex_uv.values,b.vertex_uv.values) && same(a.vertex_uv.indices,b.vertex_uv.indices);
}

struct Storage {
    size_t remaining=512*MiB,encoded=0;
    template<class T> NSDictionary *pack(const std::vector<T> &v,uint width,bool delta=false) {
        size_t bytes=v.size()*sizeof(T),count=v.size()/width;
        check(bytes && bytes<=remaining,"FBX exceeds the 512 MiB decoded array budget");
        remaining-=bytes;
        uLongf size=compressBound(bytes);
        NSMutableData *data=[NSMutableData dataWithLength:size];
        check(compress2((Bytef *)data.mutableBytes,&size,(const Bytef *)v.data(),bytes,1)==Z_OK,"Cannot pack FBX data");
        data.length=size;
        encoded+=4*((size+2)/3);
        check(encoded<=snapshotBytes,"FBX exceeds the snapshot budget");
        NSString *z=[data base64EncodedStringWithOptions:0];
        if (delta) return @{@"count":@(count),@"zlib":z,@"delta":@YES};
        return @{@"count":@(count),@"zlib":z};
    }

    // Compact each material's vertex domain independently. Corner attributes
    // have their own indices so seams never split the geometric topology.
    template<class Attribute> NSDictionary *attribute(const Attribute &attr,const std::vector<uint> &corners,uint width,bool normal=false) {
        check(attr.values.count<=32000000,"Too many FBX attribute values");
        std::vector<uint> remap(attr.values.count,UINT_MAX),indices;
        std::vector<float> data;
        indices.reserve(corners.size());
        uint previous=0;
        for (uint corner:corners) {
            uint src=attr.indices.data[corner];
            check(src<remap.size(),"Invalid FBX attribute index");
            uint &dst=remap[src];
            if (dst==UINT_MAX) {
                auto &v=attr.values.data[src];
                if (normal && length_squared(vec(v.v[0],v.v[1],v.v[2]))<=1.e-16f) return nil;
                dst=uint(data.size()/width);
                for (uint i=0;i<width;i++) {
                    check(std::isfinite(v.v[i]),"Nonfinite FBX attribute");
                    data.push_back(v.v[i]);
                }
            }
            indices.push_back(dst-previous);
            previous=dst;
        }
        return @{@"values":pack(data,width),@"indices":pack(indices,1,true)};
    }
};

struct Part {
    uint slot;
    std::vector<uint> corners;
    // Preserve winding for reflected transforms. Rounding can collapse
    // different faces on different copies, so key by the exact omissions.
    std::map<std::pair<bool,std::vector<uint>>,uint> variants;
};
struct GeometrySource {
    const ufbx_mesh *mesh;
    std::vector<Part> parts;
};

// An opaque box can be a legitimate room or the exported boundary of a
// missing volume shader. Identify only closed, axis-aligned local boxes.
// Keep the source by default and let the artist decide for each camera.
struct Box {
    uint index;
    ufbx_matrix inverse;
    float3 lo,hi;
};
inline bool box(const ufbx_mesh &mesh,float3 &lo,float3 &hi) {
    if (mesh.num_vertices!=8 || mesh.num_triangles!=12 || mesh.material_parts.count!=1) return false;
    lo=vec(INFINITY); hi=-lo;
    for (auto v:mesh.vertices) { lo=simd_min(lo,xyz(v)); hi=simd_max(hi,xyz(v)); }
    if (simd_reduce_min(hi-lo)<=0) return false;
    uint mask=0;
    for (auto v:mesh.vertices) {
        uint corner=0;
        for (uint i=0;i<3;i++) {
            if (v.v[i]==hi[i]) corner|=1u<<i;
            else if (v.v[i]!=lo[i]) return false;
        }
        mask|=1u<<corner;
    }
    if (mask!=255) return false;
    uint sides[6]={};
    for (auto face:mesh.faces) {
        if (face.num_indices!=3 && face.num_indices!=4) return false;
        auto at=[&](uint k){return xyz(ufbx_get_vertex_vec3(&mesh.vertex_position,face.index_begin+k));};
        uint i=0;
        for (;i<3;i++) {
            uint k=1;
            while (k<face.num_indices && at(k)[i]==at(0)[i]) k++;
            if (k==face.num_indices) break;
        }
        if (i==3) return false;
        sides[2*i+(at(0)[i]==hi[i])]+=face.num_indices-2;
    }
    for (auto count:sides) if (count!=2) return false;
    return true;
}

struct Reader {
    fs::path root;
    bool (^cancelled)();
    Storage storage;
    std::vector<Box> boxes;
    Framing bounds;
    size_t triangles=0,stored=0,discarded=0,normalParts=0,texels=0,missing=0,textureBytes=0,hidden=0;
    NSMutableArray *meshes=[NSMutableArray array],*instances=[NSMutableArray array],*materials=[NSMutableArray array];
    NSMutableArray *images=[NSMutableArray array],*names=[NSMutableArray array],*objects=[NSMutableArray array];
    NSMutableArray *principled=[NSMutableArray array],*views=[NSMutableArray array],*lights=[NSMutableArray array];
    NSMutableOrderedSet *notes=[NSMutableOrderedSet orderedSet];
    std::map<std::pair<uint,bool>,uint> bindings;
    std::map<uint,GeometrySource *> sources;
    std::map<uLong,std::vector<std::unique_ptr<GeometrySource>>> buckets;
    explicit Reader(fs::path dir,bool (^stop)()):root(dir),cancelled(stop) {}
    void checkpoint() { check(!cancelled || !cancelled(),"FBX import cancelled"); }

    GeometrySource &geometry(const ufbx_mesh *m) {
        auto &cached=sources[m->typed_id];
        if (cached) return *cached;
        uLong key=crc32_z(0,(const Bytef *)m->vertices.data,m->vertices.count*sizeof(ufbx_vec3));
        auto &bucket=buckets[key];
        for (auto &candidate:bucket) if (equal(*candidate->mesh,*m)) {
            cached=candidate.get();
            return *cached;
        }
        check(m->max_face_triangles<=65536 && m->num_triangles<=Refinement::instanceLimit,"FBX mesh or polygon too large");
        bucket.push_back(std::make_unique<GeometrySource>());
        cached=bucket.back().get();
        cached->mesh=m;
        std::vector<uint> scratch(m->max_face_triangles*3);
        for (const auto &part:m->material_parts) {
            if (!part.num_triangles) continue;
            auto &dst=cached->parts.emplace_back();
            dst.slot=part.index;
            dst.corners.reserve(part.num_triangles*3);
            for (uint face:part.face_indices) {
                auto f=m->faces.data[face];
                if (f.num_indices<3) continue;
                if ((face&16383)==0) checkpoint();
                uint n=ufbx_triangulate_face(scratch.data(),scratch.size(),m,f);
                check(n==f.num_indices-2,"Invalid FBX polygon");
                dst.corners.insert(dst.corners.end(),scratch.begin(),scratch.begin()+n*3);
            }
        }
        return *cached;
    }

    NSNumber *image(const ufbx_texture &t) {
        // Read only embedded or contained raster bytes. Never use the original
        // workstation's absolute path, even as a fallback for missing images.
        NSData *data=nil;
        size_t limit=std::min(32*MiB,64*MiB-textureBytes);
        if (t.content.size) {
            if (t.content.size>limit) return nil;
            data=[NSData dataWithBytesNoCopy:(void *)t.content.data length:t.content.size freeWhenDone:NO];
        } else {
            if (!t.relative_filename.length) return nil;
            auto path=localName(text(t.relative_filename));
            if (!studio::contained(path,root) || !fs::is_regular_file(root/path)) return nil;
            data=dataFor(root/path,limit);
        }
        textureBytes+=data.length;
        TextureInfo info{};
        ImageObject src(CGImageSourceCreateWithData((__bridge CFDataRef)data,nullptr));
        auto tile=decodeRaster(src,info,1001,true,4194304-texels);
        std::vector<uint8_t> pixels;
        pixels.reserve(tile.pixels.size()*3);
        for (auto p:tile.pixels) for (uint i=0;i<3;i++) pixels.push_back(uint8_t(lroundf(p[i]*255)));
        texels+=tile.pixels.size();
        NSMutableDictionary *payload=[storage.pack(pixels,3) mutableCopy];
        // The snapshot counts expanded float texels against the same budget.
        check(3*pixels.size()<=storage.remaining,"FBX texture budget exceeded");
        storage.remaining-=3*pixels.size();
        payload[@"encoding"]=@"rgb8";
        NSNumber *index=@(images.count);
        [images addObject:@{@"space":@"srgb",@"width":@(info.width),@"height":@(info.height),
            @"filter":@"trilinear",@"wrap":@"repeat",@"tiles":@[@{@"number":@1001,@"pixels":payload}]}];
        return index;
    }
    uint material(const ufbx_material *m,bool uv) {
        auto key=std::make_pair(m?m->typed_id:UINT_MAX,uv && m && m->fbx.diffuse_color.texture);
        auto it=bindings.find(key);
        if (it!=bindings.end()) return it->second;
        check(materials.count<4096,"Too many FBX materials");
        uint index=uint(materials.count);
        bindings.emplace(key,index);
        float3 color=vec(.55f);
        NSNumber *texture=nil;
        if (m) {
            auto &map=m->fbx.diffuse_color;
            if (map.has_value) color=xyz(map.value_vec3);
            if (m->fbx.diffuse_factor.has_value) color*=m->fbx.diffuse_factor.value_real;
            if (map.texture && map.texture_enabled) {
                if (uv) {
                    try { texture=image(*map.texture); }
                    catch (const std::runtime_error &) { texture=nil; }
                }
                if (!texture) ++missing;
            }
        }
        NSMutableDictionary *surface=[@{@"kind":@"diffuse",@"color":values(simd_clamp(color,vec(0),vec(1)))} mutableCopy];
        if (texture) surface[@"maps"]=@{@"color":texture};
        [materials addObject:surface];
        [names addObject:m && m->name.length?text(m->name):@"Default"];
        float roughness=m && m->pbr.roughness.has_value?m->pbr.roughness.value_real:.5f;
        float metal=m && m->pbr.metalness.has_value?m->pbr.metalness.value_real:0.f;
        [principled addObject:@{@"inputs":@{@"specular_roughness":@(std::clamp(roughness,.01f,1.f)),
                                             @"base_metalness":@(std::clamp(metal,0.f,1.f))}}];
        return index;
    }

    void instance(const ufbx_node &node) {
        auto &matrix=node.geometry_to_world;
        auto a=identity();
        a.x=xyz(matrix.cols[0]); a.y=xyz(matrix.cols[1]); a.z=xyz(matrix.cols[2]); a.p=xyz(matrix.cols[3]);
        float det=dot(a.x,cross(a.y,a.z));
        check(std::isfinite(det) && finite3(a.p),"Nonfinite FBX transform");
        if (fabsf(det)<=1.e-12f) { discarded+=node.mesh->num_triangles; return; }
        auto &source=geometry(node.mesh);
        auto &mesh=*source.mesh;
        auto transform=@[values(a.x),values(a.y),values(a.z),values(a.p)];
        for (auto &part:source.parts) {
            checkpoint();
            const auto &ix=part.corners;
            std::vector<uint> omit;
            auto at=[&](uint i) { return xyz(ufbx_get_vertex_vec3(&mesh.vertex_position,ix[i])); };
            auto area=[](float3 u,float3 v) {
                float squared=length_squared(cross(u,v));
                check(std::isfinite(squared),"Invalid FBX vertex or transform");
                return squared>1.e-24f;
            };
            for (uint i=0;i<ix.size();i+=3) {
                if (!(i&65535)) checkpoint();
                auto p=at(i),q=at(i+1),r=at(i+2);
                auto x=point(a,p),y=point(a,q),z=point(a,r);
                if (!area(linearPart(a,q-p),linearPart(a,r-p)) || !area(y-x,z-x)) {
                    omit.push_back(i); continue;
                }
                bounds.include(asDouble(simd_min(x,simd_min(y,z))));
                bounds.include(asDouble(simd_max(x,simd_max(y,z))));
            }
            discarded+=omit.size();
            size_t count=ix.size()/3-omit.size();
            if (!count) continue;
            triangles+=count;
            check(triangles<=Refinement::sharedTriangleLimit && instances.count<262144,
                  "FBX exceeds 32 million instanced triangles or 262,144 mesh placements");
            auto [it,added]=part.variants.try_emplace(std::make_pair(det<0,std::move(omit)),uint(meshes.count));
            if (added) {
                stored+=count;
                check(stored<=Refinement::instanceLimit,"FBX exceeds 16 million stored triangles");
                const auto &skip=it->first.second;
                std::vector<uint> corners;
                corners.reserve(3*count);
                size_t j=0;
                for (uint i=0;i<ix.size();i+=3) {
                    if (j<skip.size() && i==skip[j]) { ++j; continue; }
                    corners.push_back(ix[i]);
                    corners.push_back(ix[i+(det<0?2:1)]);
                    corners.push_back(ix[i+(det<0?1:2)]);
                }
                auto position=storage.attribute(mesh.vertex_position,corners,3);
                NSMutableDictionary *row=[@{@"vertices":position[@"values"],@"indices":position[@"indices"]} mutableCopy];
                if (mesh.vertex_normal.exists) {
                    if (auto normals=storage.attribute(mesh.vertex_normal,corners,3,true)) {
                        row[@"normals"]=normals;
                        ++normalParts;
                    } else [notes addObject:@"Zero normals use flat shading on the affected parts."];
                }
                if (mesh.vertex_uv.exists) {
                    NSMutableDictionary *uv=[storage.attribute(mesh.vertex_uv,corners,2) mutableCopy];
                    uv[@"name"]=@"st";
                    row[@"uv_sets"]=@[uv];
                }
                [meshes addObject:row];
            }
            auto m=part.slot<node.materials.count?node.materials.data[part.slot]:nullptr;
            float3 low,high;
            if (count==12 && box(mesh,low,high))
                boxes.push_back({uint(instances.count),ufbx_matrix_invert(&matrix),low,high});
            [instances addObject:@{@"mesh":@(it->second),@"material":@(material(m,mesh.vertex_uv.exists)),@"transform":transform}];
            [objects addObject:text(node.name)];
        }
    }

    void lamp(const ufbx_node &node) {
        auto l=node.light;
        if (!l->cast_light || !(l->intensity>0)) return;
        auto power=values(xyz(l->color)*l->intensity);
        if (lights.count<64 && l->type==UFBX_LIGHT_POINT) {
            [lights addObject:@{@"kind":@"point",@"center":values(xyz(node.node_to_world.cols[3])),@"intensity":power}];
        } else if (lights.count<64 && l->type==UFBX_LIGHT_DIRECTIONAL) {
            auto d=xyz(ufbx_transform_direction(&node.node_to_world,l->local_direction));
            if (length_squared(d)>0) [lights addObject:@{@"kind":@"sun",@"direction":values(-normalize(d)),@"irradiance":power}];
        } else [notes addObject:@"Only up to 64 point and directional lights carry over."];
    }

    NSDictionary *camera(const ufbx_node &node) {
        auto &m=node.node_to_world;
        auto c=node.camera;
        auto forward=-xyz(m.cols[2]),right=cross(forward,xyz(m.cols[1]));
        double h=c->field_of_view_tan.y,w=c->field_of_view_tan.x;
        if (c->projection_mode!=UFBX_PROJECTION_MODE_PERSPECTIVE || !(h>0 && w>0 && h<100 && w<100) ||
            !(length_squared(right)>0 && length_squared(forward)>0)) return nil;
        forward=normalize(forward); right=normalize(right);
        auto up=normalize(cross(right,forward));
        double width=c->resolution_is_pixels?c->resolution.x:960,height=c->resolution_is_pixels?c->resolution.y:960*h/w;
        if (!(width>=1 && height>=1 && width<=16384 && height<=16384 && width*height<=33554432)) {
            width=std::min(960.,960*w/h); height=std::min(960.,960*h/w);
        }
        auto shot=@{@"eye":values(xyz(m.cols[3])),@"forward":values(forward),
                    @"right":values(right*float(w)),@"up":values(up*float(h))};
        NSMutableArray *inside=[NSMutableArray array];
        for (const auto &b:boxes) {
            auto eye=xyz(ufbx_transform_position(&b.inverse,m.cols[3]));
            if (simd_reduce_min(eye-b.lo)>0 && simd_reduce_min(b.hi-eye)>0)
                [inside addObject:@(b.index)];
        }
        return @{@"name":node.name.length?text(node.name):@"Camera",@"camera":shot,@"enclosures":inside,
                 @"width":@(std::max(1l,lround(width))),@"height":@(std::max(1l,lround(height))),@"light":views[0][@"light"]};
    }

    NSDictionary *convert(const ufbx_scene &scene) {
        check(scene.nodes.count<=262144 && scene.materials.count<=4096,"Too many FBX nodes or materials");
        std::vector<ufbx_node *> nodes(scene.nodes.begin(),scene.nodes.end());
        std::stable_sort(nodes.begin(),nodes.end(),[](auto a,auto b) {return strcmp(a->name.data,b->name.data)<0;});
        for (auto n:nodes) @autoreleasepool {
            checkpoint();
            if (!n->visible) { if (n->mesh) ++hidden; continue; }
            if (n->mesh && n->mesh->num_triangles) instance(*n);
            if (n->light) lamp(*n);
        }
        check(triangles>0,"No visible static FBX triangles. Check visibility, scale and mesh types.");
        auto fit=studio::fittedRig(bounds,@"fit");
        [views addObject:@{@"name":@"Frame scene",@"width":fit[@"width"],@"height":fit[@"height"],
                           @"camera":fit[@"camera"],@"light":fit[@"lights"][0]}];
        NSUInteger active=0;
        for (auto n:nodes) if (n->camera && n->visible) {
            auto view=camera(*n);
            if (!view || views.count>4096) { [notes addObject:@"Some camera projections or views were skipped."]; continue; }
            if (!active || [view[@"name"] isEqual:text(scene.settings.default_camera)]) active=views.count;
            [views addObject:view];
        }
        if (missing) [notes addObject:[NSString stringWithFormat:@"%zu unavailable colour maps. Check UVs and relative PNG or JPEG files. Using material colours.",missing]];
        if (!lights.count) [notes addObject:@"No supported source lights. Try Daylight for an exterior."];
        else [notes addObject:@"Source light intensity and falloff are approximate."];
        [notes addObject:@"Static FBX meshes and simplified materials. No skinning, animation, procedural shaders or opacity."];
        if (discarded) [notes addObject:[NSString stringWithFormat:@"Discarded %zu collapsed triangles.",discarded]];
        if (hidden) [notes addObject:[NSString stringWithFormat:@"Skipped %zu hidden mesh nodes.",hidden]];
        NSMutableDictionary *doc=[@{@"version":@1,@"meshes":meshes,@"instances":instances,@"materials":materials} mutableCopy];
        if (images.count) doc[@"textures"]=images;
        auto report=@{@"format":@"FBX",@"reader":@"ufbx 0.25.0",@"views":views,@"active":@(active),@"source_lights":lights,
            @"objects":objects,@"materials":names,@"principled":principled,@"meshes":@(meshes.count),
            @"bounds":@[components3(bounds.lo),components3(bounds.hi)],@"triangles":@(triangles),@"stored_triangles":@(stored),
            @"discarded":@(discarded),@"hidden":@(hidden),@"normal_parts":@(normalParts),@"packed_maps":@(images.count),
            @"full_resolution_maps":@(images.count),@"missing_maps":@(missing),@"warnings":notes.array};
        return @{@"snapshot":doc,@"report":report};
    }
};

inline NSDictionary *read(const fs::path &path,bool (^cancelled)()) {
    check(fs::file_size(path)<=2ull*1024*MiB,"FBX exceeds the 2 GiB input limit");
    Reader reader(path.parent_path(),cancelled);
    ufbx_load_opts opts{};
    opts.file_format=UFBX_FILE_FORMAT_FBX;
    opts.target_axes=opts.target_camera_axes=ufbx_axes_right_handed_y_up;
    opts.target_unit_meters=1;
    opts.ignore_animation=true;
    opts.load_external_files=false;
    opts.node_depth_limit=256;
    opts.temp_allocator.memory_limit=512*MiB;
    opts.result_allocator.memory_limit=5ull*1024*MiB;
    opts.progress_cb.user=&reader;
    opts.progress_cb.fn=[](void *user,const ufbx_progress *) {
        auto &r=*static_cast<Reader *>(user);
        return r.cancelled && r.cancelled()?UFBX_PROGRESS_CANCEL:UFBX_PROGRESS_CONTINUE;
    };
    ufbx_error error{};
    std::unique_ptr<ufbx_scene,decltype(&ufbx_free_scene)> scene(ufbx_load_file(path.c_str(),&opts,&error),ufbx_free_scene);
    reader.checkpoint();
    if (!scene) throw std::runtime_error("Cannot read FBX. "+std::string(error.description.data,error.description.length));
    return reader.convert(*scene);
}
}
