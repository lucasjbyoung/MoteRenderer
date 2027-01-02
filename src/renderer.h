#pragma once
#include "refine.h"
#include <atomic>
#include <memory>
#include <mutex>

namespace mote {
using Pixels=std::vector<float3>;
struct Triangle { float3 a,b,c; uint object,primitive,mask,shape=Triangles; };
struct CpuWorld {
    std::vector<Triangle> tris;
    std::vector<Instance> shapes;
    struct Segment { float3 a,b,r; uint primitive; };
    std::vector<Segment> segments;
    // Depth first, stackless. An internal node's escape skips both children.
    // Leaves index the original array so equal float distances retain draw order.
    struct Node {
        float3 low,high;
        uint begin,count,escape;
        bool visible(const Query &q) const {
            double near=std::nextafter(q.nearT,-INFINITY),far=std::nextafter(q.farT,INFINITY);
            for (uint i=0;i<3;++i) {
                if (q.d[i]==0) {
                    if (q.o[i]<low[i] || q.o[i]>high[i]) return false;
                    continue;
                }
                double a=(double(low[i])-q.o[i])/q.d[i],b=(double(high[i])-q.o[i])/q.d[i];
                near=std::max(near,std::min(a,b));
                far=std::min(far,std::max(a,b));
                if (near>far) return false;
            }
            return true;
        }
    };
    std::vector<Node> tree;
    std::vector<uint> order;
    void build(uint begin,uint end) {
        uint id=uint(tree.size());
        Node node{vec(INFINITY),vec(-INFINITY),begin,end-begin,0};
        for (uint i=begin;i<end;++i) {
            const auto &t=tris[order[i]];
            node.low=simd_min(node.low,simd_min(t.a,simd_min(t.b,t.c)));
            node.high=simd_max(node.high,simd_max(t.a,simd_max(t.b,t.c)));
        }
        tree.push_back(node);
        if (end-begin>8) {
            float3 size=node.high-node.low;
            uint axis=size.y>size.x?1:0;
            if (size.z>size[axis]) axis=2;
            auto centroid=[&](uint i) {
                const auto &t=tris[i];
                return double(t.a[axis])+t.b[axis]+t.c[axis];
            };
            uint mid=begin+(end-begin)/2;
            std::nth_element(order.begin()+begin,order.begin()+mid,order.begin()+end,[&](uint a,uint b){
                double x=centroid(a),y=centroid(b);
                return x==y?a<b:x<y;
            });
            tree[id].count=0;
            build(begin,mid);
            build(mid,end);
        }
        tree[id].escape=uint(tree.size());
    }
    explicit CpuWorld(const Geometry &g,bool accelerate=true) {
        std::map<uint,uint> strandOffsets;
        for (uint i=0;i<g.instances.size();i++) {
            auto a=g.instances[i];
            auto m=g.meshes[a.mesh];
            if (m.shape==LinearStrands) {
                auto [base,fresh]=strandOffsets.emplace(a.mesh,uint(segments.size()));
                auto span=Geometry::radialSpan(a);
                uint shape=uint(shapes.size());
                shapes.push_back(a);
                for (uint j=0;j<m.count;j+=3) {
                    auto p=g.vertices.data()+m.firstVertex+j;
                    if (fresh) segments.push_back({p[0],p[1],p[2],j/3});
                    auto x=point(a,p[0]),y=point(a,p[1]);
                    auto lo=simd_min(x-span*p[2].x,y-span*p[2].y);
                    auto hi=simd_max(x+span*p[2].x,y+span*p[2].y);
                    tris.push_back({lo,hi,(lo+hi)*.5f,i,shape,a.mask,LinearStrands+base->second+j/3});
                }
                continue;
            }
            if (m.shape) {
                auto span=simd_abs(a.x)+simd_abs(a.y);
                if (m.shape==UnitSphere) span+=simd_abs(a.z);
                tris.push_back({a.p-span,a.p+span,a.p,i,uint(shapes.size()),a.mask,m.shape});
                shapes.push_back(a);
                continue;
            }
            for (uint j=0;j<m.triangles;j++) {
                auto at=[&](uint k){ return point(a,g.vertices[m.firstVertex+g.indices[m.index+j*3+k]]); };
                tris.push_back({at(0),at(1),at(2),i,j,a.mask});
            }
        }
        if (accelerate && tris.size()>32) {
            check(tris.size()<=UINT_MAX,"Too many CPU triangles");
            order.resize(tris.size());
            std::iota(order.begin(),order.end(),0);
            build(0,uint(order.size()));
        }
    }
};
inline Contact traceMesh(const CpuWorld &world,Query q) {
    Contact hit{-1,0,0,~0u,~0u};
    // Project onto the two axes transverse to the dominant ray component.
    // Shared vertices follow the same arithmetic in either triangle. Reversing
    // an edge negates its signed area exactly with contraction disabled.
    uint k=fabs(q.d.y)>fabs(q.d.x)?1:0;
    if (fabs(q.d.z)>fabs(q.d[k])) k=2;
    if (q.d[k]==0) return hit;
    uint i=(k+1)%3,j=(k+2)%3;
    double inv=1.0/q.d[k],sx=q.d[i]*inv,sy=q.d[j]*inv;
    auto project=[&](float3 p) {
        double z=double(p[k])-q.o[k];
        return double3{double(p[i])-q.o[i]-sx*z,double(p[j])-q.o[j]-sy*z,z};
    };
    auto area=[](double3 a,double3 b) { return a.x*b.y-b.x*a.y; };
    uint winner=~0u;
    auto test=[&](uint index) {
        const auto &tr=world.tris[index];
        if (!(q.mask&tr.mask)) return;
        if (tr.shape) {
            auto a=world.shapes[tr.primitive];
            auto x=cross(a.y,a.z),y=cross(a.z,a.x),z=cross(a.x,a.y);
            float det=dot(a.x,x);
            auto local=[&](float3 v) { return vec(dot(x,v),dot(y,v),dot(z,v))/det; };
            auto o=local(q.o-a.p),d=local(q.d);
            Contact h;
            if (tr.shape>=LinearStrands) {
                const auto &s=world.segments[tr.shape-LinearStrands];
                if (consumed(q,tr.object,s.primitive)) return;
                h=traceStrand(s.a,s.b,s.r,o,d,q.nearT,tr.object,s.primitive);
                if (h.t>=q.nearT && adjacentSpan(q,tr.object,s.primitive)) {
                    uint k=tr.shape-LinearStrands-s.primitive+departureSpan(q);
                    auto &from=world.segments[k];
                    if (internalEntry(h,s.a,s.r,from.a,from.b,from.r)) return;
                }
            } else h=traceAnalytic(tr.shape,o,d,q.nearT,tr.object);
            if (h.t>=q.nearT && (h.t<q.farT || (h.t==q.farT && winner!=~0u && index<winner))) {
                winner=index;
                q.farT=h.t;
                hit=h;
            }
            return;
        }
        auto a=project(tr.a),b=project(tr.b),c=project(tr.c);
        double w=area(b,c),u=area(c,a),v=area(a,b);
        if ((w<0 || u<0 || v<0) && (w>0 || u>0 || v>0)) return;
        double sum=w+u+v;
        if (sum==0) return;
        double scale=1.0/sum;
        float t=float((w*a.z+u*b.z+v*c.z)*scale*inv);
        if (t>=q.nearT && (t<q.farT || (t==q.farT && winner!=~0u && index<winner))) {
            winner=index;
            q.farT=t;
            hit={t,float(u*scale),float(v*scale),tr.object,tr.primitive};
        }
    };
    if (world.tree.empty()) {
        for (uint i=0;i<world.tris.size();++i) test(i);
    } else for (uint i=0;i<world.tree.size();) {
        const auto &node=world.tree[i];
        if (!node.visible(q)) { i=node.escape; continue; }
        for (uint j=0;j<node.count;++j) test(world.order[node.begin+j]);
        ++i;
    }
    return hit;
}
#include "tables.h"
using std::floor;
using std::log2;
using std::atan2;
using std::asin;
using std::tanh;
using std::pow;
using std::ceil;
using std::isfinite;
#include "shading.h"
#include "path.h"
#include "fibre.h"
#include "facets.h"
#include "integrate.h"
#include "moments.h"
using GeometryFilm=std::vector<GeometrySample>;
using MomentFilm=std::vector<Moment>;
struct Stats { uint count; float mean,variance,error; };
static_assert(sizeof(Stats)==16);
inline Stats statistics(Moment s) {
    check(s.count && s.count<=s.target && std::isfinite(s.mean) && std::isfinite(s.m2),"Invalid sample statistics");
    float variance=s.count>1?std::max(s.m2,0.f)/float(s.count-1):0.f;
    return {s.count,s.mean,variance,std::sqrt(variance/s.count)};
}

// Both backends share the exact packing. Tile addresses are relative to each
// field, so the second directory needs no relocation or extra buffer slot.
inline std::vector<float> packFields(const Snapshot &scene,Settings &frame,const DensityLayout &layout) {
    auto &a=frame.medium;
    auto &b=frame.second;
    std::vector<float> result;
    if (layout.sparse || a.hotCells) result=layout.pack(scene);
    if (layout.sparse) a.tiled=layout.active?1:2;
    if (!b.nx) return result;
    DensityLayout other(scene.secondField,b,frame.camera);
    if (result.empty()) result=scene.density;
    b.gridOffset=uint(result.size());
    auto append=[&](const std::vector<float> &v) { result.insert(result.end(),v.begin(),v.end()); };
    if (other.sparse || b.hotCells) append(other.pack(scene.secondField,b));
    else append(scene.secondField.density);
    if (other.sparse) b.tiled=other.active?1:2;
    return result;
}
// Snapshot v1 masks were a global on/off gate. Preserve every legacy
// nonzero value and keep the raw traversal API's eight bits independent.
enum class FogOrder { Authored, Render };
inline Snapshot renderVisibility(Snapshot s,FogOrder order) {
    for (auto &a:s.geometry.instances) {
        check(a.mask<=255,"Invalid instance mask");
        if (a.mask) a.mask=AllRayMask&~a.hidden;
    }
    if (s.vessel.enabled()) {
        const auto &v=s.vessel;
        s.settings.camera=v.camera(s.settings.camera);
        for (auto &light:s.lights) {
            auto p=light.center;
            light.center=light.kind==SunEmitter?v.direction(p):v.pointAt({p.x,p.y,p.z});
            light.u=v.direction(light.u);
            light.v=v.direction(light.v);
        }
        for (auto &a:s.geometry.instances) {
            a.p=v.pointAt({a.p.x,a.p.y,a.p.z});
            a.x=v.direction(a.x); a.y=v.direction(a.y); a.z=v.direction(a.z);
        }
        auto &a=s.geometry.instances.at(v.object);
        a.p=vec(0);
        a.x=vec(a.x.x,0,0); a.y=vec(0,a.y.y,0); a.z=vec(0,0,a.z.z);
        auto mesh=s.geometry.meshes.at(v.mesh);
        for (uint i=0;i<mesh.count;++i) s.geometry.vertices[mesh.firstVertex+i].y-=v.level;
    }
    // Fix shader slot assignment before choosing specializations. Even
    // one rounded multiply-add on the shadow path can break exact replay.
    // The public snapshot and diagnostics retain the artist's order.
    if (order==FogOrder::Render && s.secondFirst) {
        // Put the priority region first. Keep policy on the pair, never
        // on a subordinate record that could later be reused in isolation.
        uint policy=s.settings.medium.overlap;
        std::swap(s.settings.medium,s.settings.second);
        if (s.settings.second.nx) std::swap(static_cast<DensityField&>(s),s.secondField);
        s.settings.medium.overlap=policy==FogSecond?FogFirst:policy;
        s.settings.second.overlap=FogSeparate;
        std::swap(s.fogHull,s.secondHull);
        std::swap(s.fogRotation,s.secondRotation);
        std::swap(s.fogMirror,s.secondMirror);
        s.secondFirst=false;
    }
    return s;
}

// Host wall time for work done on a shader cache miss. A driver may
// return cached code even when the application creates a new object.
struct ShaderSetup {
    double libraryMs=0,pipelineMs=0;
    uint libraries=0,pipelines=0;
};

// Setup and GPU command times are both included in render wall time.
struct GpuProfile {
    ShaderSetup shaders{};
    double accelerationMs=0,accelerationWallMs=0,displacementMs=0,beautyMs=0,geometryMs=0;
    size_t accelerationBytes=0,scratchBytes=0,textureBytes=0;
    uint beautyCommands=0,geometryCommands=0,displacementCommands=0,accelerationCommands=0;
    bool reused=false,meshesReused=false;
    bool layered=false;
    int specialization=-1;
};

// A renderer owns one immutable snapshot and has one submitting thread.
// Cancellation can come from any thread. Completed work publishes atomically.
class Renderer {
    std::mutex publication;
    std::atomic<bool> stopped{false};
protected:
    const Snapshot scene;
    Settings frame;
    LightDistribution distribution{};
    void setGlassOrigin() {
        auto &layers=distribution.layers;
        auto &c=frame.camera;
        if (layers.count) layers.primary=(c.radius || c.nearClip)?~0u:glassAt(layers,c.eye);
    }
    SurfaceBuffers attributes;
    std::vector<SkyCell> sky;
    GpuProfile gpuProfile{};
    uint spp=0;
    bool usesFacets=false,usesNestedFacets=false;
    virtual bool run(Settings config)=0;
    virtual void geometryPass(GeometryFilm &out)=0;
    virtual void publish()=0;
    virtual const float3 *front() const=0;
    virtual const Moment *moments() const=0;
    bool cancelled() const { return stopped.load(); }
public:
    const size_t size;
    explicit Renderer(Snapshot s,FogOrder order=FogOrder::Render):
        scene(renderVisibility(std::move(s),order)),frame(scene.settings),size(size_t(filmWidth(frame))*filmHeight(frame)) {
        GlassAnalysis analysis{};
        scene.validate(&analysis);
        for (auto m:scene.materials) if (m.kind==Dielectric && m.pad) {
            usesFacets=true;
            if (m.pad==2 && m.alpha>0) usesNestedFacets=true;
        }
        distribution=lightDistribution(scene);
        distribution.layers=analysis.layers;
        setGlassOrigin();
        sky=scene.environment.prepare(distribution);
        scene.surfaces.prepare(scene.geometry,scene.materials,&attributes);
    }
    virtual ~Renderer()=default;
    // Like readGeometry, call on the submitting thread only.
    GpuProfile gpuStats() const { return gpuProfile; }
    RefinementStats refinementStats() const { return scene.detail; }
    void cancel() {
        std::lock_guard<std::mutex> lock(publication);
        stopped=true;
    }
    // Submit only between completed passes on the owning thread. Both
    // kernels ignore the previous film and moments at sample zero. Reject
    // geometry that may have been prepared for the previous camera.
    bool restartCamera(const Camera &camera) {
        std::lock_guard<std::mutex> lock(publication);
        if (cancelled() || scene.detail.adaptive || scene.detail.displaced || scene.policy.noise) return false;
        Snapshot::validateCamera(camera);
        if (frame.medium.nx && scene.densityStorage=="auto" &&
            DensityLayout::coherent(frame.medium,camera)!=DensityLayout::coherent(frame.medium,frame.camera))
            return false; // Reconsider Auto on a fresh renderer.
        if (frame.second.nx && scene.secondField.densityStorage=="auto" &&
            DensityLayout::coherent(frame.second,camera)!=DensityLayout::coherent(frame.second,frame.camera))
            return false;
        frame.camera=scene.vessel.enabled()?scene.vessel.camera(camera):camera;
        setGlassOrigin();
        spp=0;
        gpuProfile.shaders={};
        gpuProfile.beautyMs=gpuProfile.geometryMs=0;
        gpuProfile.beautyCommands=gpuProfile.geometryCommands=0;
        gpuProfile.accelerationMs=gpuProfile.accelerationWallMs=gpuProfile.displacementMs=0;
        gpuProfile.displacementCommands=gpuProfile.accelerationCommands=0;
        gpuProfile.scratchBytes=0;
        gpuProfile.reused=gpuProfile.accelerationBytes!=0;
        gpuProfile.meshesReused=gpuProfile.reused;
        return true;
    }
    bool pass(uint count) {
        if (cancelled()) return false;
        auto config=frame;
        config.first=spp;
        config.count=count;
        check(count>0 && count<=UINT_MAX-spp,"Invalid sample range");
        check(!scene.policy.ceiling || spp+count<=scene.policy.ceiling,"Pass exceeds sampling ceiling");
        if (!run(config)) return false;
        std::lock_guard<std::mutex> lock(publication);
        if (cancelled()) return false;
        publish();
        spp+=count;
        return true;
    }
    // Optional independent pass, called by the submitting thread only.
    GeometryFilm readGeometry() {
        check(!cancelled(),"Cancelled geometry pass");
        GeometryFilm out(size);
        geometryPass(out);
        check(!cancelled(),"Cancelled geometry pass");
        if (scene.vessel.enabled()) {
            auto &v=scene.vessel;
            for (auto &pixel:out) {
                double3 n=v.x*double(pixel.nx)+v.y*double(pixel.ny)+v.z*double(pixel.nz);
                pixel.nx=n.x; pixel.ny=n.y; pixel.nz=n.z;
            }
        }
        return out;
    }
    MomentFilm readMoments() {
        std::lock_guard<std::mutex> lock(publication);
        check(spp && scene.policy.ceiling,"No completed sample statistics");
        return MomentFilm(moments(),moments()+size);
    }
    Pixels read() {
        std::lock_guard<std::mutex> lock(publication);
        check(spp>0,"No complete samples");
        Pixels pixels(size);
        auto p=front();
        auto stats=scene.policy.ceiling?moments():nullptr;
        for (size_t i=0;i<size;i++) pixels[i]=p[i]/float(stats?stats[i].count:spp);
        return pixels;
    }
};
class CpuRenderer final:public Renderer {
    CpuWorld world;
    std::vector<float> tiles;
    Pixels previous,next;
    MomentFilm current,updated;
    Tables tables() const {
        const auto &g=scene.geometry;
        return {g.vertices.data(),g.indices.data(),g.meshes.data(),g.instances.data(),scene.materials.data(),
                scene.lights.data(),attributes.slots.data(),attributes.corners.data(),
                scene.surfaces.atlas.images.data(),scene.surfaces.atlas.offsets.data(),
                scene.surfaces.atlas.pixels.data(),sky.data(),tiles.empty()?scene.density.data():tiles.data(),
#ifdef MOTE_PBR
                scene.surfaces.program.empty()?nullptr:scene.surfaces.program.data(),
#endif
                &distribution,&scene.secondHull};
    }
    void geometryPass(GeometryFilm &out) override {
        auto data=tables();
        const auto &s=frame;
        for (uint i=0;i<size && !cancelled();++i) out[i]=geometrySample(world,data,s.camera,s.width,s.height,filmIndex(s,i));
    }
    bool run(Settings s) override {
        auto data=tables();
        for (uint i=0;i<size;++i) {
            if (cancelled()) return false;
            uint pixel=filmIndex(s,i);
            auto sum=s.first?previous[i]:vec(0);
            if (scene.policy.ceiling) {
                auto record=s.first?current[i]:Moment{};
                measuredPath(world,data,s,scene.policy,pixel,record,sum);
                updated[i]=record;
            } else for (uint j=0;j<s.count;++j) sum+=path<true>(world,data,s,pixel,s.first+j);
            if (usesFacets) check(finite3(sum),"Invalid or unfinished rough glass walk");
            next[i]=sum;
        }
        return true;
    }
    const float3 *front() const override { return previous.data(); }
    const Moment *moments() const override { return current.data(); }
    void publish() override { previous.swap(next); current.swap(updated); }
public:
    explicit CpuRenderer(Snapshot s):Renderer(prepareCPU(std::move(s))),world(scene.geometry),previous(size),next(size),
        current(scene.policy.ceiling?size:0),updated(current.size()) {
        DensityLayout layout(scene);
        tiles=packFields(scene,frame,layout);
    }
};
// One submitter per cache. New snapshots may outlive their cache or one another.
class MetalCache {
    friend class MetalRenderer;
    struct Impl;
    std::shared_ptr<Impl> impl;
public:
    explicit MetalCache(const char *dir);
    std::unique_ptr<Renderer> create(Snapshot s);
};
bool supportsMetalRT();
std::unique_ptr<Renderer> metalRenderer(Snapshot s,const char *sourceDir);
}
