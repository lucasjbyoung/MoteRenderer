#pragma once
#include "scene.h"
#include <chrono>
#include <cstdio>
#include <numeric>
#include <unordered_map>

namespace mote {
#ifdef MOTE_PBR
void cpuOffsets(const Displacement &,const TextureAtlas &,const std::vector<DetailPoint> &,std::vector<float3> &);
#else
inline void cpuOffsets(const Displacement &,const TextureAtlas &,const std::vector<DetailPoint> &,std::vector<float3> &) {
    throw std::runtime_error("Displacement requires the OpenPBR build");
}
#endif
namespace refinement {
// Traverse original faces in order. Edge IDs and sums never depend on hash order.
struct Mesh {
    std::vector<float3> p;
    std::vector<uint> ix;
    Attributes attr;
};
inline float3 unit(float3 v) {
    check(length_squared(v)>1.e-24f && finite3(v) && std::isfinite(length_squared(v)),
          "Undefined refinement normal or tangent");
    return normalize(v);
}
inline void children(std::vector<uint> &out,uint a,uint b,uint c,uint ab,uint bc,uint ca) {
    out.insert(out.end(),{a,ab,ca,ab,b,bc,ca,bc,c,ab,bc,ca});
}
// Attributes are independent triangle-corner data. In particular two chart
// boundaries can share a position and have distinct values at its midpoint.
inline void split(Primvar &field,bool normals) {
    if (field.indices.empty()) return;
    Primvar out;
    out.values.reserve(2*field.indices.size());
    out.indices.reserve(4*field.indices.size());
    for (uint i=0;i<field.indices.size();i+=3) {
        uint first=uint(out.values.size());
        auto value=[&](uint j) {
            auto v=field.values[field.indices[i+j]];
            return normals?unit(v):v;
        };
        float3 a=value(0),b=value(1),c=value(2);
        out.values.insert(out.values.end(),{a,b,c,(a+b)*.5f,(b+c)*.5f,(c+a)*.5f});
        children(out.indices,first,first+1,first+2,first+3,first+4,first+5);
    }
    field=std::move(out);
}
struct Edge { uint corner,opposite=~0u,other=~0u; };
inline uint next(uint i) { return i%3==2?i-2:i+1; }
struct Topology {
    std::vector<Edge> edges;
    std::vector<uint> ids;
};
inline Topology topology(const Mesh &m) {
    const auto &ix=m.ix;
    Topology result;
    auto &edges=result.edges;
    result.ids.resize(ix.size());
    std::unordered_map<uint64_t,uint> ids;
    std::vector<uint> parent(ix.size()),fan(m.p.size(),~0u);
    std::iota(parent.begin(),parent.end(),0);
    auto root=[&](uint i) {
        while (parent[i]!=i) i=parent[i]=parent[parent[i]];
        return i;
    };
    for (uint i=0;i<ix.size();++i) {
        uint a=ix[i],b=ix[next(i)];
        uint64_t key=(uint64_t(std::min(a,b))<<32)|std::max(a,b);
        auto found=ids.emplace(key,uint(edges.size()));
        uint id=found.first->second;
        if (found.second) edges.push_back({i});
        else {
            auto &edge=edges[id];
            check(edge.opposite==~0u && ix[edge.corner]==b,"Subdivision needs consistently wound manifold edges");
            edge.opposite=ix[next(next(i))];
            edge.other=i;
            parent[root(i)]=root(next(edge.corner));
            parent[root(next(i))]=root(edge.corner);
        }
        result.ids[i]=id;
    }
    for (uint i=0;i<ix.size();++i) {
        uint &f=fan[ix[i]];
        if (f==~0u) f=root(i);
        check(f==root(i),"Subdivision needs a connected vertex fan");
    }
    return result;
}
inline void subdivide(Mesh &m,const Refinement &r) {
    auto &v=m.p;
    auto &ix=m.ix;
    auto [edges,middle]=topology(m);
    uint count=uint(v.size());
    for (auto &id:middle) id+=count;
    std::vector<float3> sum(count,vec(0)),border(count,vec(0));
    std::vector<uint> degree(count),open(count);
    v.reserve(count+edges.size());
    for (auto e:edges) {
        uint i=e.corner,a=ix[i],b=ix[next(i)];
        float3 midpoint=.5f*v[a]+.5f*v[b];
        if (r.loop) {
            ++degree[a]; ++degree[b];
            sum[a]+=v[b]; sum[b]+=v[a];
            if (e.opposite==~0u) {
                ++open[a]; ++open[b];
                border[a]+=v[b]; border[b]+=v[a];
            } else midpoint=.75f*midpoint+.125f*(v[ix[next(next(i))]]+v[e.opposite]);
        }
        v.push_back(midpoint);
    }
    if (r.loop) for (uint i=0;i<count;++i) {
        uint n=degree[i];
        if (!n) continue;
        if (open[i]) {
            check(open[i]==2,"Nonmanifold subdivision boundary");
            if (!r.pin) v[i]=.75f*v[i]+.125f*border[i];
        } else {
            check(n>=3,"Invalid Loop valence");
            float beta=n==3?3.f/16:3.f/(8*n);
            v[i]=(1-n*beta)*v[i]+beta*sum[i];
        }
    }
    std::vector<uint> out;
    out.reserve(4*ix.size());
    for (uint i=0;i<ix.size();i+=3)
        children(out,ix[i],ix[i+1],ix[i+2],middle[i],middle[i+1],middle[i+2]);
    ix=std::move(out);
    split(m.attr.normals,true);
    for (auto &item:m.attr.uv) split(item.second,false);
}
inline Primvar smooth(const Mesh &m) {
    Primvar ns;
    ns.indices=m.ix;
    ns.values.resize(m.p.size(),vec(0));
    for (uint i=0;i<m.ix.size();i+=3) {
        uint a=m.ix[i],b=m.ix[i+1],c=m.ix[i+2];
        auto n=cross(m.p[b]-m.p[a],m.p[c]-m.p[a]);
        ns.values[a]+=n; ns.values[b]+=n; ns.values[c]+=n;
    }
    std::vector<bool> used(m.p.size());
    for (uint i:m.ix) used[i]=true;
    for (uint i=0;i<m.p.size();++i) ns.values[i]=used[i]?unit(ns.values[i]):vec(0,0,1);
    return ns;
}
// Final offsets and adaptive probes use identical transforms and tangent conventions.
struct Frames {
    const Mesh &m;
    Instance a;
    bool tangent;
    const Primvar *uv;
    const Primvar &ns;
    float3 x=cross(a.y,a.z),y=cross(a.z,a.x),z=cross(a.x,a.y);
    float det=dot(a.x,x);

    DetailPoint sample(uint i,float3 pos,float3 normal,float3 st) const {
        DetailPoint p{};
        p.objectP=pos;
        p.position=point(a,pos);
        p.n=unit((x*normal.x+y*normal.y+z*normal.z)/det);
        p.t=tangentFor(p.n);
        p.b=cross(p.n,p.t);
        if (!uv) return p;
        p.uv=st;
        uint j=next(i),k=next(j);
        auto u=coord(j)-coord(i),v=coord(k)-coord(i);
        float area=u.x*v.y-u.y*v.x;
        if (std::abs(area)<1.e-16f) {
            check(!tangent,"Vector displacement requires nondegenerate UVs");
            return p;
        }
        auto e=linearPart(a,position(j)-position(i)),f=linearPart(a,position(k)-position(i));
        auto t=(e*v.y-f*u.y)/area,b=(f*u.x-e*v.x)/area;
        t-=p.n*dot(t,p.n);
        if (length_squared(t)<1.e-24f && !tangent) return p;
        p.t=unit(t);
        p.b=cross(p.n,p.t);
        if (dot(p.b,b)<0) p.b=-p.b;
        return p;
    }
    float3 coord(uint i) const { return uv?uv->values[uv->indices[i]]:vec(0); }
    float3 position(uint i) const { return m.p[m.ix[i]]; }
    float3 normal(uint i) const { return ns.values[ns.indices[i]]; }
    DetailPoint corner(uint i) const { return sample(i,position(i),normal(i),coord(i)); }
};
inline const Primvar *mapping(const Mesh &m,const Snapshot &s,Instance a) {
    auto it=s.surfaces.mappings.find(a.material);
    return it==s.surfaces.mappings.end()?nullptr:&m.attr.uv.at(it->second.uv);
}
inline float checkedDistance(float3 v,const Refinement &r) {
    float distance=simd_length(v);
    check(finite3(v) && std::isfinite(distance),"Nonfinite displacement");
    check(!r.bound || distance<=r.bound*(1+1.e-6f),"Exceeded max_displacement");
    return distance;
}
template<class Eval>
inline float displace(Mesh &m,const Refinement &r,const Snapshot &s,Instance a,const Displacement &d,Eval &eval) {
    Primvar generated;
    if (m.attr.normals.indices.empty()) generated=smooth(m);
    Frames frame{m,a,d.tangent,mapping(m,s,a),generated.indices.empty()?m.attr.normals:generated};
    std::vector<DetailPoint> points(m.ix.size());
    for (uint i=0;i<m.ix.size();++i) points[i]=frame.corner(i);
    std::vector<float3> offsets(points.size());
    eval(d,s.surfaces.atlas,points,offsets);
    struct Sum { double3 delta{}; uint count=0; float3 first{}; };
    std::vector<Sum> sums(m.p.size());
    float peak=0;
    for (uint i=0;i<m.ix.size();++i) {
        auto v=offsets[i];
        float distance=checkedDistance(v,r);
        peak=std::max(peak,distance);
        auto &sum=sums[m.ix[i]];
        if (!sum.count) sum.first=v;
        else check(r.average || simd_length(sum.first-v)<=1.e-6f*(1+distance),
                   "Displacement seam at shared vertex. Fix the chart or enable average");
        ++sum.count;
        sum.delta+=double3{v.x,v.y,v.z};
    }
    for (uint i=0;i<m.p.size();++i) if (sums[i].count) {
        auto delta=sums[i].delta/double(sums[i].count);
        float3 w=vec(delta.x,delta.y,delta.z);
        m.p[i]+=vec(dot(frame.x,w),dot(frame.y,w),dot(frame.z,w))/frame.det;
    }
    return peak;
}
// The first pass charges the base cost of every prototype. Every marked
// incident corner adds exactly one child face, including transition faces.
struct Budget {
    uint64_t faces=0,instanced=0,segments=0,attributes=0,vertices=0;
    void charge(uint64_t count,size_t copies,size_t unique,size_t charts) {
        check(count<=(Refinement::instanceLimit-instanced-segments)/copies,"Too many instanced triangles after refinement");
        instanced+=count*copies;
        faces+=count*unique;
        attributes+=count*unique*(1+charts);
        check(faces<=Refinement::faceLimit && vertices<=Refinement::vertexLimit &&
              attributes<=Refinement::attributeLimit,"Refinement budget exceeded");
    }
};
inline double3 wide(float3 v) { return {v.x,v.y,v.z}; }
inline bool tooLong(float3 p,float3 q,Instance a,const Settings &s,const Refinement &r) {
    if (r.target && simd_length(wide(linearPart(a,q-p)))>r.target) return true;
    if (!r.pixels) return false;
    // The principal point cancels in a difference. A segment through the
    // eye plane has no finite projection. Never cull secondary geometry.
    const auto &c=s.camera;
    double3 x=wide(point(a,p))-wide(c.eye),y=wide(point(a,q))-wide(c.eye);
    double z0=simd_dot(x,wide(c.forward)),z1=simd_dot(y,wide(c.forward));
    if (z0<=0 || z1<=0) return z0>0 || z1>0;
    auto d=x/z0-y/z1;
    auto axis=[&](float3 v,uint extent) {
        return (.5*extent)*simd_dot(d,wide(v))/simd_length_squared(wide(v));
    };
    double dx=axis(c.right,s.width),dy=axis(c.up,s.height);
    return dx*dx+dy*dy>double(r.pixels)*r.pixels;
}

// Deterministic topology on CPU even for Metal renders. Bound temporary
// storage independently of the scene. Probe both sides of every UV seam.
inline void probe(const Mesh &m,Instance a,const Snapshot &s,const Displacement &d,
                  const Refinement &r,const Topology &t,std::vector<uint> &marked,RefinementStats &stats) {
    stats.probes+=7*(m.ix.size()/3);
    check(stats.probes<=Refinement::probeLimit,"Adaptive displacement probe budget exceeded");
    Frames f{m,a,d.tangent,mapping(m,s,a),m.attr.normals};
    constexpr uint batch=4096;
    std::vector<DetailPoint> points;
    std::vector<float3> offsets;
    for (uint start=0;start<m.ix.size();start+=3*batch) {
        uint end=std::min(start+3*batch,uint(m.ix.size()));
        points.resize(7*((end-start)/3));
        offsets.resize(points.size());
        for (uint i=start,k=0;i<end;i+=3,k+=7) {
            float3 p=vec(0),n=vec(0),uv=vec(0);
            for (uint j=0;j<3;++j) {
                uint u=i+j,v=next(u);
                points[k+j]=f.corner(u);
                points[k+3+j]=f.sample(u,.5f*(f.position(u)+f.position(v)),
                    .5f*(unit(f.normal(u))+unit(f.normal(v))),.5f*(f.coord(u)+f.coord(v)));
                p+=f.position(u);
                n+=unit(f.normal(u));
                uv+=f.coord(u);
            }
            points[k+6]=f.sample(i,p/3.f,n/3.f,uv/3.f);
        }
        cpuOffsets(d,s.surfaces.atlas,points,offsets);
        for (auto v:offsets) checkedDistance(v,r);
        for (uint i=start,k=0;i<end;i+=3,k+=7) {
            bool splitEdge=false;
            double3 sum{};
            for (uint j=0;j<3;++j) {
                auto x=wide(offsets[k+j]),y=wide(offsets[k+(j+1)%3]);
                sum+=x;
                if (simd_length(wide(offsets[k+3+j])-.5*(x+y))>r.error) {
                    marked[t.ids[i+j]]=1;
                    splitEdge=true;
                }
            }
            // Catch interior features missed by all three edge tests.
            if (!splitEdge && simd_length(wide(offsets[k+6])-sum/3.)>r.error)
                for (uint j=0;j<3;++j) marked[t.ids[i+j]]=1;
        }
    }
}

// Each triangle has three corner slots and up to three midpoint slots.
// Encode its children once, then reuse exactly that order for every chart.
struct Pattern {
    uint8_t corners[12]{};
    uint8_t size=0;
    void add(uint8_t a,uint8_t b,uint8_t c) {
        corners[size++]=a; corners[size++]=b; corners[size++]=c;
    }
    void emit(std::vector<uint> &out,const uint *v) const {
        for (uint j=0;j<size;++j) out.push_back(v[corners[j]]);
    }
};
inline Pattern pattern(const Mesh &m,const uint *v) {
    Pattern p;
    uint count=0;
    for (uint j=3;j<6;++j) count+=v[j]!=~0u;
    if (!count) p.add(0,1,2);
    else if (count==3) {
        p.add(0,3,5); p.add(3,1,4); p.add(5,4,2); p.add(3,4,5);
    } else {
        uint a=0;
        while (v[3+a]==~0u || v[3+(a+2)%3]!=~0u) ++a;
        uint b=(a+1)%3,c=(a+2)%3,ab=3+a,bc=3+b;
        if (count==1) {
            p.add(a,ab,c); p.add(ab,b,c);
        } else {
            p.add(ab,b,bc);
            // Use the shorter local diagonal for the remaining quad.
            auto length2=[&](uint i,uint j) { return simd_length_squared(wide(m.p[v[i]])-wide(m.p[v[j]])); };
            if (length2(a,bc)<=length2(ab,c)) {
                p.add(a,ab,bc); p.add(a,bc,c);
            } else {
                p.add(a,ab,c); p.add(ab,bc,c);
            }
        }
    }
    return p;
}
inline void splitMarked(Mesh &m,const Topology &t,std::vector<uint> &marked,uint extra,RefinementStats &stats) {
    for (uint j=0;j<marked.size();++j) {
        if (!marked[j]) { marked[j]=~0u; continue; }
        uint i=t.edges[j].corner;
        marked[j]=uint(m.p.size());
        m.p.push_back(.5f*m.p[m.ix[i]]+.5f*m.p[m.ix[next(i)]]);
    }
    std::vector<Pattern> plan(m.ix.size()/3);
    std::vector<uint> out;
    out.reserve(m.ix.size()+3*extra);
    for (uint i=0;i<m.ix.size();i+=3) {
        uint v[]={m.ix[i],m.ix[i+1],m.ix[i+2],marked[t.ids[i]],marked[t.ids[i+1]],marked[t.ids[i+2]]};
        auto &p=plan[i/3];
        p=pattern(m,v);
        if (p.size==6 || p.size==9) ++stats.transitions;
        p.emit(out,v);
    }
    auto interpolate=[&](Primvar &field,bool normals) {
        if (field.indices.empty()) return;
        Primvar result;
        result.values.reserve(m.ix.size()+extra);
        result.indices.reserve(out.size());
        for (uint i=0;i<m.ix.size();i+=3) {
            auto value=[&](uint j) {
                auto v=field.values[field.indices[j]];
                return normals?unit(v):v;
            };
            uint v[6]{};
            for (uint j=0;j<3;++j) {
                v[j]=uint(result.values.size());
                result.values.push_back(value(i+j));
                if (marked[t.ids[i+j]]!=~0u) {
                    v[3+j]=uint(result.values.size());
                    result.values.push_back(.5f*(value(i+j)+value(next(i+j))));
                }
            }
            plan[i/3].emit(result.indices,v);
        }
        field=std::move(result);
    };
    interpolate(m.attr.normals,true);
    for (auto &item:m.attr.uv) interpolate(item.second,false);
    m.ix=std::move(out);
}
// Avoid connecting a short marked edge to a distant vertex. Propagate
// along strictly longer edges, visiting each newly marked edge once.
inline void balance(const Mesh &m,const Topology &t,std::vector<uint> &marked) {
    std::vector<uint> queue;
    for (uint j=0;j<marked.size();++j) if (marked[j]) queue.push_back(j);
    auto length2=[&](uint i) {
        return simd_length_squared(wide(m.p[m.ix[i]])-wide(m.p[m.ix[next(i)]]));
    };
    for (size_t j=0;j<queue.size();++j) {
        auto e=t.edges[queue[j]];
        for (uint i:{e.corner,e.other}) {
            if (i==~0u) continue;
            uint k=next(i),l=next(k);
            uint longest=length2(k)>=length2(l)?k:l;
            uint id=t.ids[longest];
            if (!marked[id] && length2(longest)>length2(i)) {
                queue.push_back(id);
                marked[id]=1;
            }
        }
    }
}
inline uint adapt(Mesh &m,const Refinement &r,const Snapshot &s,const std::vector<uint> &instances,
                  size_t unique,Budget &budget,RefinementStats &stats) {
    ++stats.adaptive;
    for (uint level=0;;++level) {
        auto t=topology(m);
        std::vector<uint> marked(t.edges.size(),level<r.minimum);
        if (level>=r.minimum) for (uint i:instances) {
            auto a=s.geometry.instances[i];
            if (r.target || r.pixels) for (uint j=0;j<t.edges.size();++j) {
                uint k=t.edges[j].corner;
                if (!marked[j] && tooLong(m.p[m.ix[k]],m.p[m.ix[next(k)]],a,s.settings,r))
                    marked[j]=1;
            }
            auto d=s.displacements.find(a.material);
            if (r.error && d!=s.displacements.end()) probe(m,a,s,d->second,r,t,marked,stats);
        }
        if (level==r.levels) {
            stats.capped+=std::count(marked.begin(),marked.end(),1u);
            return level;
        }
        if (r.error && level>=r.minimum) balance(m,t,marked);
        uint extra=0;
        for (uint id:t.ids) extra+=marked[id];
        if (!extra) return level;
        budget.charge(extra,instances.size(),unique,m.attr.uv.size());
        splitMarked(m,t,marked,extra,stats);
    }
}
}
template<class Eval>
inline void realizeGeometry(Snapshot &s,Eval eval) {
    using namespace refinement;
    if (s.refinements.empty() && s.displacements.empty()) return;
    auto start=std::chrono::steady_clock::now();
    s.validate();
    auto &source=s.geometry;
    // Preserve the source compatibility decision after baking removes the recipes.
    for (auto &a:source.instances)
        if (a.mask && a.hidden!=AllRayMask && s.materials[a.material].kind==Dielectric &&
            (s.refinements.count(a.mesh) || s.displacements.count(a.material))) s.refinedGlass=true;
    std::map<uint,std::vector<uint>> groups;
    for (uint i=0;i<source.instances.size();++i) groups[source.instances[i].mesh].push_back(i);
    Budget budget;
    std::map<uint,size_t> uniqueCopies;
    std::map<uint,bool> hasDisplacement;
    auto &stats=s.detail;
    stats={};
    auto milliseconds=[](auto t) { return std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-t).count(); };
    for (auto &[id,instances]:groups) {
        auto &r=s.refinements[id];
        r.validate();
        auto range=source.meshes[id];
        if (range.shape) {
            if (range.shape==LinearStrands) {
                budget.segments+=uint64_t(range.count/3)*instances.size();
                check(budget.instanced+budget.segments<=Refinement::instanceLimit,"Too many instanced segments");
            }
            for (uint i:instances)
                check(!s.displacements.count(source.instances[i].material),"Analytic shapes do not support displacement");
            continue;
        }
        if (!r.adaptive && r.target>0 && r.levels) {
            // One level for the entire prototype. A larger or sheared copy
            // must contribute to the decision without introducing T-junctions.
            double longest=0;
            auto ix=source.indices.data()+range.index;
            auto v=source.vertices.data()+range.firstVertex;
            for (uint i:instances) for (uint j=0;j<3*range.triangles;++j) {
                float3 edge=linearPart(source.instances[i],v[ix[j]]-v[ix[next(j)]]);
                longest=std::max(longest,simd_length(double3{edge.x,edge.y,edge.z}));
            }
            uint steps=0;
            while (steps<r.levels && longest>r.target) { ++steps; longest*=.5; }
            r.levels=steps;
        }
        uint64_t count=uint64_t(range.triangles)<<(r.adaptive?0:2*r.levels);
        size_t unique=0;
        bool shared=false;
        for (uint i:instances) {
            if (s.displacements.count(source.instances[i].material)) ++unique;
            else shared=true;
        }
        check(!r.error || unique,"Displacement error target needs a displaced instance");
        hasDisplacement[id]=unique>0;
        uniqueCopies[id]=unique+shared;
        budget.vertices+=uint64_t(range.count)*uniqueCopies[id];
        budget.charge(count,instances.size(),uniqueCopies[id],s.surfaces.meshes[id].uv.size());
    }
    Geometry out;
    out.instances=source.instances;
    std::map<uint,Attributes> data;
    float peak=0;
    size_t displaced=0;
    for (auto &[id,instances]:groups) {
        auto range=source.meshes[id];
        if (range.shape) {
            auto mesh=range.shape==LinearStrands?out.addStrands(source.vertices.data()+range.firstVertex,range.count):
                                                out.addPrimitive(range.shape);
            if (auto attr=s.surfaces.meshes.find(id);attr!=s.surfaces.meshes.end())
                data.emplace(mesh,attr->second);
            for (uint i:instances) out.instances[i].mesh=mesh;
            continue;
        }
        auto p=source.vertices.begin()+range.firstVertex;
        auto ix=source.indices.begin()+range.index;
        Mesh base{{p,p+range.count},{ix,ix+3*range.triangles},std::move(s.surfaces.meshes[id])};
        auto r=s.refinements[id];
        auto setup=std::chrono::steady_clock::now();
        // Interpolate cage normals for adaptive displacement. Recomputing
        // them on uneven children would move existing vertices between passes.
        bool generated=r.adaptive && hasDisplacement[id] && base.attr.normals.indices.empty();
        if (generated) base.attr.normals=smooth(base);
        if (r.adaptive) r.levels=adapt(base,r,s,instances,uniqueCopies[id],budget,stats);
        else for (uint i=0;i<r.levels;++i) subdivide(base,r);
        stats.maxLevels=std::max(stats.maxLevels,r.levels);
        stats.tessellateMs+=milliseconds(setup);
        uint shared=~0u;
        for (uint i:instances) {
            auto &a=out.instances[i];
            auto it=s.displacements.find(a.material);
            bool active=it!=s.displacements.end();
            if (!active && shared!=~0u) { a.mesh=shared; continue; }
            Mesh m=instances.size()==1?std::move(base):base;
            float distance=0;
            if (active) {
                auto t=std::chrono::steady_clock::now();
                distance=displace(m,r,s,a,it->second,eval);
                stats.displaceMs+=milliseconds(t);
                peak=std::max(peak,distance);
                ++displaced;
            }
            if (generated || r.normals==Refinement::Flat) m.attr.normals={};
            if (r.normals==Refinement::Smooth || (r.normals==Refinement::Automatic && (distance>0 || (r.loop && r.levels))))
                m.attr.normals=smooth(m);
            a.mesh=out.add(m.p,m.ix);
            if (!active) shared=a.mesh;
            if (!m.attr.uv.empty() || !m.attr.normals.indices.empty()) data.emplace(a.mesh,std::move(m.attr));
        }
    }
    s.geometry=std::move(out);
    s.surfaces.meshes=std::move(data);
    s.refinements.clear();
    s.displacements.clear();
    stats.vertices=0;
    for (auto m:s.geometry.meshes) if (!m.shape) stats.vertices+=m.count;
    stats.triangles=budget.faces;
    stats.instanced=budget.instanced;
    stats.displaced=displaced;
    stats.peak=peak;
    stats.prepareMs=milliseconds(start);
    printf("Mote geometry vertices=%zu triangles=%llu instanced=%llu displaced=%zu peak=%.9g m prepare=%.3f ms maxLevels=%u"
           " adaptive=%llu transitions=%llu capped=%llu probes=%llu tessellate=%.3f ms displace=%.3f ms\n",
           size_t(stats.vertices),budget.faces,budget.instanced,displaced,peak,stats.prepareMs,stats.maxLevels,
           stats.adaptive,stats.transitions,stats.capped,stats.probes,stats.tessellateMs,stats.displaceMs);
}
inline Snapshot prepareCPU(Snapshot s) {
    realizeGeometry(s,cpuOffsets);
    return s;
}
}
