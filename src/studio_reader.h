#pragma once
#include "scene.h"
#include <array>
#include <cstring>
#include <set>

// Static 3D Studio editor records. No file access, code execution or recursive
// descent into unknown chunks. Each reader is bounded by its immediate parent.
namespace mote::studio {
struct Reader {
    const uint8_t *p,*end;
    size_t *budget;
    bool more() const { return p!=end; }
    void done() const { check(!more(),"Unexpected data in 3DS record"); }
    const uint8_t *take(size_t n) {
        check(n<=size_t(end-p),"Truncated 3DS record");
        auto begin=p; p+=n; return begin;
    }
    uint word() { auto b=take(2); return b[0]|uint(b[1])<<8; }
    uint dword() { uint low=word(); return low|(word()<<16); }
    float scalar() {
        uint bits=dword(); float v;
        std::memcpy(&v,&bits,4);
        check(std::isfinite(v),"Non-finite 3DS number");
        return v;
    }
    double3 triple() { return {scalar(),scalar(),scalar()}; }
    std::string name() {
        auto start=p;
        while (p!=end && *p && p-start<512) ++p;
        check(p!=end && !*p,"Unterminated or long 3DS name");
        std::string s((const char *)start,size_t(p-start)); ++p;
        return s;
    }
    Reader child(uint &type) {
        check(*budget>0,"Too many 3DS chunks"); --*budget;
        type=word();
        uint size=dword();
        check(size>=6,"Invalid 3DS chunk length");
        auto first=take(size-6);
        return {first,p,budget};
    }
};
struct Face {
    std::array<uint,3> v;
    uint smooth=0;
    int group=-1;
};
struct Mesh {
    std::string name;
    std::vector<double3> positions;
    std::vector<simd::double2> uv;
    std::vector<Face> faces;
    std::vector<std::string> groups;
    simd::double3x3 matrix=matrix_identity_double3x3;
    double3 origin{};
    bool transformed=false;
};
struct Surface {
    std::string name,texture;
    double3 diffuse={.55,.55,.55};
    bool linear=false;
};

struct Editor {
    std::vector<Mesh> meshes;
    std::vector<Surface> materials;
    std::set<uint> skipped;
    size_t vertices=0,triangles=0;
    unsigned cameras=0,lights=0,animation=0;
    double scale=1;
    static void once(std::set<uint> &seen,uint tag) {
        check(seen.insert(tag).second,"Repeated 3DS field");
    }
    void faces(Reader r,Mesh &mesh) {
        uint n=r.word(),tag;
        check(n && (triangles+=n)<=250000,"Empty or excessive 3DS face list");
        for (uint i=0;i<n;++i) {
            Face f{{r.word(),r.word(),r.word()}};
            r.word(); // editor edge flags
            mesh.faces.push_back(f);
        }
        bool smooth=false;
        while (r.more()) {
            auto c=r.child(tag);
            if (tag==0x4130) {
                int id=int(mesh.groups.size());
                mesh.groups.push_back(c.name());
                uint count=c.word();
                for (uint i=0;i<count;++i) {
                    uint j=c.word();
                    check(j<n && mesh.faces[j].group<0,"Invalid or duplicate 3DS face assignment");
                    mesh.faces[j].group=id;
                }
                c.done();
            } else if (tag==0x4150) {
                check(!smooth,"Repeated 3DS smoothing groups"); smooth=true;
                for (auto &f:mesh.faces) f.smooth=c.dword();
                c.done();
            } else skipped.insert(tag);
        }
    }
    void geometry(Reader r,Mesh &mesh) {
        uint tag;
        std::set<uint> seen;
        while (r.more()) {
            auto c=r.child(tag);
            switch (tag) {
            case 0x4110: {
                once(seen,tag);
                uint n=c.word();
                check(n && (vertices+=n)<=300000,"Empty or excessive 3DS vertex list");
                for (uint i=0;i<n;++i) mesh.positions.push_back(c.triple());
                c.done(); break;
            }
            case 0x4120: once(seen,tag); faces(c,mesh); break;
            case 0x4140: {
                once(seen,tag);
                uint n=c.word();
                for (uint i=0;i<n;++i) mesh.uv.push_back(simd::double2{c.scalar(),c.scalar()});
                c.done(); break;
            }
            case 0x4160:
                once(seen,tag);
                for (auto &v:mesh.matrix.columns) v=c.triple();
                mesh.origin=c.triple(); mesh.transformed=true; c.done();
                check(std::abs(simd_determinant(mesh.matrix))>1e-12,"Singular 3DS object matrix");
                break;
            default: skipped.insert(tag);
            }
        }
        check(!mesh.positions.empty() && !mesh.faces.empty(),"Incomplete 3DS mesh");
        check(mesh.uv.empty() || mesh.uv.size()==mesh.positions.size(),"3DS UV count does not match vertices");
        for (auto &f:mesh.faces) for (auto i:f.v) check(i<mesh.positions.size(),"3DS vertex index out of range");
    }
    void material(Reader r) {
        check(materials.size()<4096,"Too many 3DS materials");
        Surface s;
        std::set<uint> seen;
        uint tag,sub;
        while (r.more()) {
            auto c=r.child(tag);
            if (tag==0xa000) { once(seen,tag); s.name=c.name(); c.done(); }
            else if (tag==0xa020) {
                once(seen,tag);
                while (c.more()) {
                    auto field=c.child(sub);
                    if (sub<0x10 || sub>0x13) { skipped.insert(sub); continue; }
                    double3 color;
                    bool linear=sub==0x12 || sub==0x13;
                    if (sub==0x10 || sub==0x13) color=field.triple();
                    else {
                        auto b=field.take(3);
                        color=double3{double(b[0]),double(b[1]),double(b[2])}/255.;
                    }
                    field.done();
                    check(simd_reduce_min(color)>=0 && simd_reduce_max(color)<=1,"Invalid 3DS diffuse colour");
                    if (linear || !s.linear) { s.diffuse=color; s.linear=linear; }
                }
            } else if (tag==0xa200) {
                once(seen,tag);
                while (c.more()) {
                    auto field=c.child(sub);
                    if (sub==0xa300) { once(seen,sub); s.texture=field.name(); field.done(); }
                    else skipped.insert(sub);
                }
            } else skipped.insert(tag);
        }
        check(!s.name.empty(),"Unnamed 3DS material");
        materials.push_back(std::move(s));
    }
    void object(Reader r) {
        auto name=r.name();
        uint tag;
        bool mesh=false;
        while (r.more()) {
            auto c=r.child(tag);
            if (tag==0x4100) {
                check(!mesh && meshes.size()<4096,"Repeated or excessive 3DS mesh");
                mesh=true; meshes.emplace_back(); meshes.back().name=name;
                geometry(c,meshes.back());
            } else if (tag==0x4600) ++lights;
            else if (tag==0x4700) ++cameras;
            else skipped.insert(tag);
        }
    }
    void edit(Reader r) {
        uint tag; bool scaled=false;
        while (r.more()) {
            auto c=r.child(tag);
            if (tag==0x4000) object(c);
            else if (tag==0xafff) material(c);
            else if (tag==0x0100) {
                check(!scaled,"Repeated 3DS master scale"); scaled=true;
                scale=c.scalar(); c.done(); check(scale>0,"Invalid 3DS scale");
            } else if (tag!=0x3d3e) skipped.insert(tag);
        }
    }
    Editor(const uint8_t *bytes,size_t count) {
        size_t budget=100000;
        Reader input{bytes,bytes+count,&budget};
        uint tag;
        auto root=input.child(tag);
        check(tag==0x4d4d,"Expected a 3D Studio file");
        input.done();
        bool found=false;
        while (root.more()) {
            auto c=root.child(tag);
            if (tag==0x3d3d) {
                check(!found,"Repeated 3DS editor chunk"); found=true; edit(c);
            } else if (tag==0xb000) ++animation;
            else if (tag!=2) skipped.insert(tag);
        }
        check(!meshes.empty(),"No static triangle meshes in this 3DS file");
    }
};
}
