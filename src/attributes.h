#pragma once
#include <map>
#include <utility>
#include "surface_types.h"
#include "program.h"
#include "material_network.h"

namespace mote {
struct Primvar {
    std::vector<float3> values;
    std::vector<uint> indices;
    void validate(size_t count,bool normal) const {
        check(!values.empty() && indices.size()==count,"Expected one attribute index per triangle corner");
        for (uint i:indices) check(i<values.size(),"Attribute index outside table");
        for (auto v:values) {
            check(finite3(v) && simd_reduce_max(simd_abs(v))<=1.e6f,"Invalid attribute magnitude");
            if (normal) check(length_squared(v)>1.e-16f,"Zero shading normal");
        }
    }
};
struct Attributes {
    Primvar normals;
    std::map<std::string,Primvar> uv;
    // Optional metadata per source polyline, before segment expansion.
    std::vector<int32_t> strandIds;
    std::vector<float3> rootUV;
};
struct Mapping {
    SurfaceSlot slot{0,0,0,0,0,1,0};
    std::string uv="st";
};
struct Tile {
    uint number;
    std::vector<float3> pixels;
};
inline float decodeSrgb(float c) {
    return c<=.04045f?c/12.92f:std::pow((c+.055f)/1.055f,2.4f);
}
// Area-weighted box resampling. Fractional source cells at odd dimensions
// preserve a constant image and the spatial mean down to the 1x1 level.
inline std::vector<float3> reduceMip(const std::vector<float3> &input,uint w,uint h) {
    uint xsize=std::max(1u,w/2),ysize=std::max(1u,h/2);
    std::vector<float3> output(size_t(xsize)*ysize);
    for (uint y=0;y<ysize;++y) for (uint x=0;x<xsize;++x) {
        double x0=double(x)*w/xsize,x1=double(x+1)*w/xsize;
        double y0=double(y)*h/ysize,y1=double(y+1)*h/ysize;
        float3 sum=vec(0);
        for (uint iy=uint(y0);iy<y1;++iy) for (uint ix=uint(x0);ix<x1;++ix) {
            double dx=std::min(x1,ix+1.)-std::max(x0,double(ix));
            double dy=std::min(y1,iy+1.)-std::max(y0,double(iy));
            sum+=input[iy*w+ix]*float(dx*dy);
        }
        output[y*xsize+x]=sum/float((x1-x0)*(y1-y0));
    }
    return output;
}
struct TextureAtlas {
    std::vector<TextureInfo> images;
    std::vector<uint> offsets;
    std::vector<float3> pixels;
    void add(TextureInfo tex,std::vector<Tile> tiles) {
        check(!tiles.empty() && tex.width && tex.height && tex.width<=16384 && tex.height<=16384 &&
              tex.address<=Udim && tex.filter<=Anisotropic16 && tex.role<=HDR &&
              std::abs(tex.bias)<=16 && finite3(tex.missing) && simd_reduce_min(tex.missing)>=0 &&
              simd_reduce_max(tex.missing)<=1,"Invalid texture settings");
        tex.levels=1;
        if (tex.filter>=Trilinear)
            for (uint n=std::max(tex.width,tex.height);n>1;n/=2) ++tex.levels;
        uint count=tex.address==Udim?999:1;
        const size_t end=offsets.size()+size_t(count)*tex.levels;
        check(tiles.size()<=count && end<UINT_MAX,"Too many tiles");
        tex.start=uint(offsets.size());
        offsets.resize(end,~0u);
        for (auto &tile:tiles) {
            check(tile.number>=1001 && tile.number<1001+count,"Invalid tile number");
            uint base=tex.start+(tile.number-1001)*tex.levels;
            check(offsets[base]==~0u,"Duplicate tile");
            auto &p=tile.pixels;
            uint w=tex.width,h=tex.height;
            check(p.size()==size_t(w)*h,"Texture texel count");
            for (auto &v:p) {
                check(finite3(v) && simd_reduce_min(v)>=0 && simd_reduce_max(v)<=(tex.role==HDR?65504.f:1.f),"Texture outside role range");
                if (tex.role==SRGB) v=vec(decodeSrgb(v.x),decodeSrgb(v.y),decodeSrgb(v.z));
            }
            for (uint level=0;level<tex.levels;++level) {
                check(pixels.size()+p.size()<UINT_MAX,"Texture atlas too large");
                offsets[base+level]=uint(pixels.size());
                pixels.insert(pixels.end(),p.begin(),p.end());
                if (level+1<tex.levels) {
                    p=reduceMip(p,w,h);
                    w=std::max(1u,w/2); h=std::max(1u,h/2);
                }
            }
        }
        images.push_back(tex);
    }
};
struct SurfaceBuffers {
    std::vector<SurfaceSlot> slots;
    std::vector<Corner> corners;
};
struct FootprintStats {
    uint mesh=0,affine=0,dynamic=0,fallback=0,instructions=0;
};
struct SurfaceData {
    FootprintStats footprints;
    std::map<uint,Attributes> meshes;
    std::map<uint,Mapping> mappings;
    TextureAtlas atlas;
    std::vector<Instruction> program;
    std::map<uint,SurfaceNetwork> networks;
    void prepare(const Geometry &g,const std::vector<Material> &materials,SurfaceBuffers *out=nullptr) const {
        for (auto &[id,attr]:meshes) {
            check(id<g.meshes.size(),"Missing attribute mesh");
            const auto &mesh=g.meshes[id];
            if (mesh.shape==LinearStrands) {
                size_t strands=size_t(g.vertices[mesh.firstVertex+mesh.count-1].z)+1;
                check(attr.uv.empty() && attr.normals.values.empty(),"Strands require root UVs without corner normals");
                if (!attr.strandIds.empty()) {
                    auto ids=attr.strandIds;
                    check(ids.size()==strands,"Expected one ID per strand");
                    std::sort(ids.begin(),ids.end());
                    check(std::adjacent_find(ids.begin(),ids.end())==ids.end(),"Duplicate strand ID");
                }
                if (!attr.rootUV.empty()) {
                    check(attr.rootUV.size()==strands,"Expected one UV per strand");
                    for (auto v:attr.rootUV)
                        check(finite3(v) && simd_reduce_max(simd_abs(v))<=1.e6f,"Invalid root UV");
                }
                continue;
            }
            size_t count=3ull*mesh.triangles;
            if (!attr.normals.values.empty() || !attr.normals.indices.empty()) attr.normals.validate(count,true);
            for (auto &[name,p]:attr.uv) {
                check(!name.empty() && name.size()<=128,"Invalid UV name");
                p.validate(count,false);
            }
        }
        for (auto &[id,bind]:mappings) {
            check(id<materials.size(),"Unknown material mapping");
            auto s=bind.slot;
            auto kind=materials[id].kind;
            check((kind==OpenPBR || s.colorMap || s.roughnessMap || s.normalMap || s.emissionMap) && !bind.uv.empty() &&
                  (!s.emissionMap || kind==Diffuse) && (!s.colorMap || kind!=Dielectric) && (!s.roughnessMap || (kind!=Diffuse && kind!=Hair)) &&
                  s.strength>=0 && s.strength<=8,"Invalid material map");
            check(!(s.flags&~uint(FlipGreen|RoughGreen|RoughBlue)) && (!(s.flags&FlipGreen) || s.normalMap) &&
                  (!(s.flags&(RoughGreen|RoughBlue)) || s.roughnessMap) &&
                  (s.flags&(RoughGreen|RoughBlue))!=(RoughGreen|RoughBlue),"Invalid channel selectors");
            for (auto m:{s.colorMap,s.normalMap,s.roughnessMap,s.emissionMap})
                check(m<=atlas.images.size(),"Unknown texture");
            check(!s.colorMap || atlas.images[s.colorMap-1].role!=HDR,"HDR textures require graph evaluation");
            for (auto m:{s.normalMap,s.roughnessMap})
                check(!m || atlas.images[m-1].role==Raw,"Normal and roughness maps require raw data");
        }
        std::map<std::pair<uint,std::string>,uint> first;
        for (auto &a:g.instances) {
            auto it=meshes.find(a.mesh);
            const Attributes *attr=it==meshes.end()?nullptr:&it->second;
            auto ref=mappings.find(a.material);
            const Primvar *uv=nullptr;
            std::string name;
            SurfaceSlot slot{};
            if (ref!=mappings.end()) {
                name=ref->second.uv;
                slot=ref->second.slot;
                if (g.meshes[a.mesh].shape==LinearStrands) {
                    check(attr && name=="st" && !attr->rootUV.empty(),"Strands need root_uvs for the st mapping");
                    check(!slot.normalMap,"A root UV cannot orient a tangent-space normal map");
                } else {
                    check(attr && attr->uv.count(name),"Mesh missing selected UV set");
                    uv=&attr->uv.at(name);
                }
                slot.flags|=HasUV;
            }
            if (attr && !attr->normals.values.empty()) slot.flags|=HasNormal;
            if (!out) continue;
            if (slot.flags) {
                auto key=std::make_pair(a.mesh,name);
                if (!first.count(key)) {
                    const auto &mesh=g.meshes[a.mesh];
                    size_t count=mesh.shape==LinearStrands?attr->rootUV.size():3ull*mesh.triangles;
                    check(out->corners.size()+count<UINT_MAX,"Corner buffer too large");
                    first[key]=uint(out->corners.size());
                    auto &ns=attr->normals;
                    if (mesh.shape==LinearStrands) {
                        for (auto root:attr->rootUV) out->corners.push_back({root,vec(0)});
                    } else for (size_t i=0;i<count;++i)
                        out->corners.push_back({uv?uv->values[uv->indices[i]]:vec(0),
                            ns.values.empty()?vec(0):normalize(ns.values[ns.indices[i]])});
                }
                slot.first=first.at(key);
            }
            out->slots.push_back(slot);
        }
    }
};
}
