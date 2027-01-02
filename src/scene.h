#pragma once
#include "trace.h"
#include "temperature.h"
#include "geometry.h"
#include <vector>
#include <stdexcept>
#include <string>
#include <climits>
#include <algorithm>
#include <cstdint>

namespace mote {
inline void check(bool ok,const char *reason) { if (!ok) throw std::runtime_error(reason); }
inline bool finite3(float3 v) {
    return std::isfinite(v.x) && std::isfinite(v.y) && std::isfinite(v.z);
}
struct Geometry {
    std::vector<float3> vertices;
    std::vector<uint> indices;
    std::vector<MeshRange> meshes;
    std::vector<Instance> instances;

    uint add(const std::vector<float3>& v,const std::vector<uint>& ix) {
        check(v.size() && ix.size() && ix.size()%3==0 && v.size()+vertices.size()<=UINT_MAX &&
              ix.size()+indices.size()<=UINT_MAX,"Invalid mesh size");
        meshes.push_back({uint(vertices.size()),uint(v.size()),uint(indices.size()),uint(ix.size()/3)});
        vertices.insert(vertices.end(),v.begin(),v.end());
        indices.insert(indices.end(),ix.begin(),ix.end());
        return uint(meshes.size()-1);
    }
    uint addPrimitive(uint shape) {
        check(shape==UnitSphere || shape==UnitDisc,"Expected sphere or disc");
        // Retain nonempty GPU buffers even for an entirely analytic scene.
        meshes.push_back({uint(vertices.size()),2,uint(indices.size()),0,shape});
        vertices.push_back(vec(-1,-1,shape==UnitDisc?0:-1));
        vertices.push_back(-vertices.back());
        indices.push_back(0);
        return uint(meshes.size()-1);
    }
    // Each independent box indexes three consecutive float3s: endpoint
    // centres, then their radii and the zero-based source strand number.
    static constexpr size_t strandLimit=PreviousSpan;
    uint addStrands(const float3 *first,size_t count) {
        check(count && count%3==0 && count/3<=strandLimit && vertices.size()+count<UINT_MAX-LinearStrands &&
              indices.size()<UINT_MAX,"Invalid strand table");
        meshes.push_back({uint(vertices.size()),uint(count),uint(indices.size()),0,LinearStrands});
        vertices.insert(vertices.end(),first,first+count);
        indices.push_back(0);
        return uint(meshes.size()-1);
    }
    static uint primitiveCount(MeshRange m) { return m.shape==LinearStrands?m.count/3:m.triangles; }
    static float3 radialSpan(Instance a) {
        auto s=a.x*a.x+a.y*a.y+a.z*a.z;
        return vec(sqrt(s.x),sqrt(s.y),sqrt(s.z));
    }
    // Positive absorption relies on entry/exit pairs. Require a consistently
    // oriented indexed shell. Topology alone cannot establish containment.
    bool closedBoundary(uint mesh) const {
        MeshRange m=meshes[mesh];
        if (m.shape==UnitSphere) return true;
        check(!m.shape,"An open disc cannot enclose a medium");
        std::vector<uint64_t> edges;
        edges.reserve(3ull*m.triangles);
        for (uint i=0;i<m.triangles;i++) {
            auto tri=indices.data()+m.index+3*i;
            for (uint k=0;k<3;k++) {
                uint a=tri[k],b=tri[(k+1)%3];
                edges.push_back((uint64_t(a)<<32)|b);
            }
        }
        std::sort(edges.begin(),edges.end());
        for (size_t i=0;i<edges.size();i++) {
            uint64_t e=edges[i],reverse=(e<<32)|(e>>32);
            if ((i && edges[i-1]==e) || !std::binary_search(edges.begin(),edges.end(),reverse)) return false;
        }
        return true;
    }
    void checkBoundary(uint mesh) const {
        check(closedBoundary(mesh),"Interior media require closed, consistently wound indexed triangles");
    }
    void validate() const {
        check(!instances.empty() && instances.size()<=UINT_MAX && meshes.size()<=UINT_MAX,"Invalid instance count");
        for (auto m:meshes) {
            if (m.shape==LinearStrands) {
                check(!m.triangles && m.count && m.count%3==0 && m.count/3<=strandLimit &&
                      size_t(m.firstVertex)+m.count<=vertices.size(),"Invalid strand bounds");
                for (uint j=0;j<m.count;j+=3) {
                    const auto *p=vertices.data()+m.firstVertex+j;
                    float d2=length_squared(p[1]-p[0]);
                    check(d2>=1.e-14f && std::isfinite(d2) && p[2].x>0 && p[2].y>0,
                          "Strand segments require distinct centres and positive widths");
                }
                continue;
            }
            if (m.shape) {
                check(m.shape<=UnitDisc && m.triangles==0 && m.count==2 && size_t(m.firstVertex)+2<=vertices.size(),
                      "Invalid analytic shape");
                continue;
            }
            check(m.triangles && size_t(m.index)+3ull*m.triangles<=indices.size() &&
                  size_t(m.firstVertex)+m.count<=vertices.size(),"Mesh bounds");
            for (size_t i=0;i<3ull*m.triangles;i++) check(indices[m.index+i]<m.count,"Vertex index");
        }
        for (auto v:vertices) check(finite3(v),"Nonfinite vertex");
        for (auto a:instances) {
            float det=dot(a.x,cross(a.y,a.z));
            check(a.mesh<meshes.size() && std::isfinite(det) && std::abs(det)>1e-12f &&
                  finite3(a.p) && a.mask<=255 && a.hidden<=AllRayMask,"Invalid instance");
            auto m=meshes[a.mesh];
            if (m.shape==LinearStrands) {
                check(finite3(radialSpan(a)),"Invalid strand basis");
                continue;
            }
            for (uint i=0;i<m.triangles;i++) {
                auto at=[&](uint j){return vertices[m.firstVertex+indices[m.index+3*i+j]];};
                float3 p=at(0),q=at(1),r=at(2);
                auto validArea=[](float3 u,float3 v) {
                    float area2=length_squared(cross(u,v));
                    return area2>1e-24f && std::isfinite(area2);
                };
                check(validArea(linearPart(a,q-p),linearPart(a,r-p)) &&
                      validArea(point(a,q)-point(a,p),point(a,r)-point(a,p)),"Degenerate face");
            }
        }
    }
};
inline Instance identity(uint mesh=0,uint material=0) {
    return {vec(1,0,0),vec(0,1,0),vec(0,0,1),vec(0),mesh,material,255,0};
}
}

using std::fabs;
using std::fmin;
using std::exp;
using std::log;
#include "transport.h"
#include "attributes.h"
#include "environment.h"
namespace mote {
struct Refinement {
    enum Normals : uint { Automatic, Smooth, Flat, Preserve };
    uint levels=0;
    bool loop=false,pin=false,average=false;
    Normals normals=Automatic;
    float bound=0; // Zero means use the actual displaced bounds.
    float target=0; // Approximate longest control edge after uniform splits, in world metres.
    bool adaptive=false;
    uint minimum=0;
    float pixels=0,error=0;
    static constexpr uint probeLimit=32000000;
    void validate() const {
        check(levels<=7 && minimum<=levels && bound>=0 && bound<=1.e6f && target>=0 && target<=1.e6f &&
              pixels>=0 && pixels<=65536 && error>=0 && error<=1.e6f,"Invalid refinement range");
        if (adaptive) {
            check(!loop && levels,"Adaptive refinement needs linear subdivision and positive levels");
            check(target || pixels || error,"Adaptive refinement needs a positive target");
        } else check(!minimum && !pixels && !error,"Select adaptive refinement for minimum levels, pixels or displacement error");
    }
    // Static repeated triangle meshes may share storage. Keep the original
    // budget for unique faces, refinement, strands and animated point expansion.
    static constexpr uint sharedTriangleLimit=32000000;
    static constexpr uint faceLimit=1048576,instanceLimit=16000000,vertexLimit=4194304,attributeLimit=4194304;
};
struct Displacement {
    std::vector<Instruction> code;
    bool tangent=false;
};
struct RefinementStats {
    uint64_t vertices=0,triangles=0,instanced=0,displaced=0;
    float peak=0;
    double prepareMs=0;
    uint maxLevels=0;
    uint64_t adaptive=0,transitions=0,capped=0,probes=0;
    double tessellateMs=0,displaceMs=0;
};
struct GlassAnalysis {
    GlassLayers layers;
    const char *fallback;
};
inline float3 fogExtent(const Medium &m) {
    return simd_abs(m.axisX)*m.upper.x+simd_abs(m.axisY)*m.upper.y+simd_abs(m.axisZ)*m.upper.z;
}
// Compute the rigid frame once on the host. Exact quarter turns keep
// parallel rays parallel at the half-open boundaries.
inline void orientFog(Medium &m,float3 center,float3 radius,float3 degrees) {
    auto sine=[](double a) {
        if (std::remainder(a,180.)==0) return 0.;
        return std::sin(a*M_PI/180.);
    };
    double sx=sine(degrees.x),sy=sine(degrees.y),sz=sine(degrees.z);
    double cx=sine(90.+degrees.x),cy=sine(90.+degrees.y),cz=sine(90.+degrees.z);
    if (cx*cy==1 && cy*cz==1 && sx==0 && sy==0 && sz==0) {
        m.pivot={};
        m.lower=center-radius;
        m.upper=center+radius;
        return;
    }
    m.pivot={center.x,center.y,center.z,1};
    // Columns of Rz Ry Rx. Dot products apply the transpose.
    m.axisX=vec(cz*cy,sz*cy,-sy);
    m.axisY=vec(cz*sy*sx-sz*cx,sz*sy*sx+cz*cx,cy*sx);
    m.axisZ=vec(cz*sy*cx+sz*sx,sz*sy*cx-cz*sx,cy*cx);
    m.lower=-radius;
    m.upper=radius;
}
struct Snapshot;
namespace interiors { inline GlassAnalysis analyse(const Snapshot &); }
struct DensityField {
    FogTemperature temperature;
    std::vector<float> density;
    std::string densityProfile="uniform";
    std::string densityStorage="auto";
    float densityScale=1;
    struct DensityTime {
        double frame=0,lower=0,upper=0,mix=0;
        size_t keys=0;
        bool hold=false;
    } densityTime;
    struct DensityFlow {
        bool enabled=false;
        simd_double3 velocity={},lowerShift={},upperShift={};
        double scale=1,lowerSeconds=0,upperSeconds=0,sourceSum=0,escapedSum=0;
        size_t vectors=0;
    } densityFlow;
};
// Generated vessel coordinates are measured from the bottom centre.
// Retain an orthonormal waterline frame until the renderer owns a copy.
struct Vessel {
    uint mesh=UINT_MAX,object=UINT_MAX,liquid=0;
    float width=0,height=0,depth=0,wall=0,base=0,level=0;
    double3 x={},y={},z={},origin={},eye={};
    float3 rawEye={};
    VesselBounds bounds{};
    bool enabled() const { return mesh!=UINT_MAX; }
    float3 project(double3 v) const { return vec(dot(x,v),dot(y,v),dot(z,v)); }
    float3 direction(float3 v) const { return project({v.x,v.y,v.z}); }
    float3 pointAt(double3 p) const { return project(p-origin); }
    Camera camera(Camera c) const {
        auto p=c.eye;
        c.eye=pointAt(simd_all(p==rawEye)?eye:double3{p.x,p.y,p.z});
        c.forward=direction(c.forward);
        c.right=direction(c.right);
        c.up=direction(c.up);
        return c;
    }
};

struct Snapshot : DensityField {
    Vessel vessel;
    RefinementStats detail;
    std::map<uint,Refinement> refinements; // mesh
    std::map<uint,Displacement> displacements; // material
    Geometry geometry;
    std::vector<Material> materials;
    std::vector<AreaLight> lights;
    Settings settings{};
    FogHull fogHull{},secondHull{};
    uint secondMirror=0;
    bool secondFirst=false;
    bool gridAuthoredSecond=false; // Single grid promoted from the nested record.
    float3 secondRotation={};
    uint fogMirror=0;
    DensityField secondField;
    float3 fogRotation={}; // Fixed-axis X, Y, Z degrees, for inspection.
    bool orderByDensity=false; // Add, identical optics, placement and dimensions.
    void orderFogPose() {
        if (orderByDensity) secondFirst=secondField.density<density;
    }
    bool uniformLights=false;
    bool stableHits=false;
    bool refinedGlass=false;
    SurfaceData surfaces;
    Environment environment;
    SamplingPolicy policy{};
    static bool orthogonal(float3 a,float3 b) {
        return finite3(a) && finite3(b) && length(a)>1e-6f && length(b)>1e-6f &&
               std::abs(dot(normalize(a),normalize(b)))<1e-5f;
    }
    static void validateCamera(const Camera &c) {
        check(std::isfinite(c.radius) && c.radius>=0 && std::isfinite(c.focus) &&
              (c.radius==0 || c.focus>0),"Invalid lens");
        check(c.nearClip>=0 && c.nearClip<=1.e6f,"Invalid near clip distance");
        check(!c.farClip || (c.farClip>c.nearClip && c.farClip<=1.e6f),"Far clip must exceed near clip or be zero");
        check(std::isfinite(c.shiftX) && std::isfinite(c.shiftY),"Invalid film shift");
        check(finite3(c.eye) && orthogonal(c.forward,c.up) && orthogonal(c.forward,c.right) &&
              orthogonal(c.up,c.right) && std::abs(length(c.forward)-1)<1e-5f,"Invalid camera");
    }
    void validate(GlassAnalysis *analysis=nullptr) const {
        geometry.validate();
        std::vector<bool> checked(geometry.meshes.size());
        for (auto a:geometry.instances) {
            check(a.material<materials.size(),"Material index");
            const auto &m=materials[a.material];
            check(geometry.meshes[a.mesh].shape!=UnitDisc || m.kind!=Dielectric,"Use a closed surface for solid glass");
            check(m.kind!=Hair || geometry.meshes[a.mesh].shape==LinearStrands,"Hair requires a strand mesh");
            bool interior=m.kind==OpenPBR && m.pad<surfaces.program.size() && surfaces.program[m.pad].b;
            if (geometry.meshes[a.mesh].shape==LinearStrands)
                check(m.kind!=Dielectric && !interior && !(m.kind==OpenPBR && (m.pad>=surfaces.program.size() || surfaces.program[m.pad].c)),
                      "Strands do not support solid glass, interior media or opacity inputs");
#ifdef MOTE_PBR
            // A constant root coordinate cannot define a tangent basis.
            if (m.kind==OpenPBR && geometry.meshes[a.mesh].shape==LinearStrands)
                check(!surfaces.program[m.pad].extra,"Strands do not support tangent-space material nodes");
#endif
            check(!a.mask || !(a.hidden&SecondaryRayMask) || (a.hidden&CameraRayMask) ||
                  (!interior && m.kind!=Dielectric),"A camera-visible solid dielectric needs secondary visibility for exit rays");
            if (!checked[a.mesh] && (interior || (m.kind==Dielectric && simd_reduce_max(m.absorption)>0))) {
                // A generated vessel checks both oriented closures separately.
                if (a.mesh!=vessel.mesh) geometry.checkBoundary(a.mesh);
                checked[a.mesh]=true;
            }
        }
        surfaces.prepare(geometry,materials);
        auto validateFog=[](const Medium &fog) {
            check(std::isfinite(fog.extinction) && fog.extinction>=0 && fog.albedo>=0 && fog.albedo<=1 &&
                  std::abs(fog.g)<=.95f,"Invalid medium");
            if (fog.bounded)
                check(finite3(fog.lower) && finite3(fog.upper) && finite3(fog.upper-fog.lower) &&
                      simd_reduce_min(fog.upper-fog.lower)>0,"Fog size must be positive and representable at its centre");
            if (fog.pivot.w) {
                float3 radius=fogExtent(fog),center=fog.pivot.xyz;
                check(fog.bounded && finite3(center-radius) && finite3(center+radius) &&
                      simd_reduce_min((center+radius)-(center-radius))>0,
                      "Rotated fog bounds must be representable");
            }
            for (auto rgb:{fog.absorption,fog.scattering,fog.emission})
                check(finite3(rgb) && simd_reduce_min(rgb)>=0 && simd_reduce_max(rgb)<=1.e6f,
                      "Fog RGB coefficients must be between 0 and 1000000");
            check(fog.bounded || !colouredFog(fog),"RGB fog needs a local box");
        };
        auto fog=settings.medium;
        auto &second=settings.second;
        validateFog(fog);
        check(fog.overlap<=FogSecond && (!fog.overlap || second.bounded) && !second.overlap,
              "Invalid fog overlap policy");
        if (second.bounded) {
            validateFog(second);
            check(fog.bounded && (!second.nx || fog.nx) && (!secondFirst || !fog.nx || second.nx),
                  "Both regions need local fog and the first render slot must own a lone grid");
        }
        auto validateField=[](const DensityField &field,const Medium &fog,const FogHull &fogHull) {
            const auto &density=field.density;
            const auto &densityStorage=field.densityStorage;
            const auto &temperature=field.temperature;
            check(!fogHull.count || (fogHull.count>=4 && fogHull.count<=FogFaceLimit && fog.bounded &&
                  !fog.nx && !fog.ny && !fog.nz && density.empty()),"Convex fog requires a uniform local medium");
            check(!fog.tiled && !fog.gridOffset,"Expected unpacked scene density");
            if (fog.nx || fog.ny || fog.nz || !density.empty()) {
                check(densityStorage=="auto" || densityStorage=="dense" || densityStorage=="sparse","Unknown density storage");
                check(fog.bounded && fog.nx && fog.ny && fog.nz && fog.nx<=64 && fog.ny<=64 && fog.nz<=64 &&
                      density.size()==size_t(fog.nx)*fog.ny*fog.nz,"Expected a local 1 to 64 cell grid on each axis");
                const uint count[]={fog.nx,fog.ny,fog.nz};
                for (uint axis=0;axis<3;axis++) {
                    float lo=fog.lower[axis],hi=fog.upper[axis],cell=(hi-lo)/count[axis],last=lo;
                    for (uint k=1;k<=count[axis];k++) {
                        float face=k==count[axis]?hi:lo+cell*k;
                        check(face>last && std::isnormal(cell),"Fog cell too small at this position");
                        last=face;
                    }
                }
                for (float value:density)
                    check(std::isfinite(value) && value>=0 && value<=256,"Invalid scaled fog density");
            }
            check(!fog.hotCells || (fog.nx && (temperature.values.empty() || temperature.values.size()==density.size())),
                  "Temperature grid requires matching density");
        };
        validateField(*this,fog,fogHull);
        validateField(secondField,second,secondHull);
        bool activeFog=fog.extinction>0 || colouredFog(fog) || second.extinction>0 || colouredFog(second);
        bool emissive=fog.hotCells || second.hotCells || simd_reduce_max(fog.emission)>0 || simd_reduce_max(second.emission)>0;
        for (auto m:materials) {
            check(finite3(m.emission) && simd_reduce_min(m.emission)>=0 && simd_reduce_max(m.emission)<=1.e20f &&
                  (m.kind==Diffuse || simd_reduce_max(m.emission)==0),"Invalid mesh radiance");
            emissive|=simd_reduce_max(m.emission)>0;
            if (m.kind==OpenPBR) {
                check(m.pad<surfaces.program.size() && surfaces.program[m.pad].a<surfaces.program.size()-m.pad,
                      "Invalid surface program");
                check(!activeFog || !surfaces.program[m.pad].b,"Fog with an OpenPBR solid interior is unsupported");
            }
            check(finite3(m.absorption) && simd_reduce_min(m.absorption)>=0 &&
                  (m.kind==Dielectric || m.kind==Hair || simd_reduce_max(m.absorption)==0),"Invalid material absorption");
            if (m.kind==Hair) {
                check(m.alpha>=.08f && m.alpha<=1 && m.azimuthal>=.05f && m.azimuthal<=1 &&
                      m.tilt>=-10 && m.tilt<=10 && m.melanin>=0 && m.melanin<=10 &&
                      m.redness>=0 && m.redness<=1 && m.ior>=1.01f,"Invalid hair material");
            }
            check(finite3(m.color) && simd_reduce_min(m.color)>=0 && simd_reduce_max(m.color)<=1 &&
                  m.kind<=OpenPBR && m.ior>=1 && m.ior<=3 &&
                  (m.kind!=Dielectric || (m.ior>=1.01f && m.pad<=2)) &&
                  ((m.kind!=Conductor && m.alpha==0) || (m.alpha>=0.02f && m.alpha<=1)),"Invalid material");
        }
        auto s=settings;
        check(s.width && s.height && size_t(s.width)*s.height<=UINT_MAX && s.depth>0 && s.depth<=64 &&
              s.roulette>0,"Invalid film or depth");
        check((!s.windowWidth && !s.windowHeight && !s.originX && !s.originY) ||
              (s.windowWidth && s.windowHeight && s.originX<s.width && s.originY<s.height &&
               s.windowWidth<=s.width-s.originX && s.windowHeight<=s.height-s.originY),"Invalid film window");
        validateCamera(s.camera);
        check(policy.ceiling<=65536 && policy.noise<=1000 &&
              (!policy.noise || (policy.minimum>0 && policy.minimum<=policy.ceiling &&
                policy.pilot>=4 && policy.pilot<=256)),"Invalid adaptive sampling settings");
        environment.validate();
        check((emissive || !lights.empty() || environment.width || !surfaces.program.empty()) && lights.size()<=64,"Expected up to 64 emitters or an environment");
        for (auto r:lights) {
            check(finite3(r.center) && finite3(r.emission) && simd_reduce_min(r.emission)>=0,"Invalid light");
            if (r.kind==RectangleEmitter) {
                float area=4*length(cross(r.u,r.v));
                check(orthogonal(r.u,r.v) && std::isfinite(area) && area>0,"Invalid rectangle");
            } else {
                check(r.kind==PointEmitter || r.kind==SunEmitter,"Unknown emitter");
                if (r.kind==SunEmitter) check(std::abs(length(r.center)-1)<1e-5f,"Expected a unit direction towards the sun");
                check(r.size==0 || (r.size>=1.e-6f && r.size<=(r.kind==SunEmitter?piM:1.e6f)),
                      "Light size must be zero or at least 1e-6, up to pi radians or 1e6 metres");
                check(simd_reduce_max(r.emission)<=1.e20f,"Excessive light strength");
            }
        }
        if (vessel.enabled()) {
            check(!activeFog && !environment.width && refinements.empty() && displacements.empty(),
                  "Use a static vessel without fog, an environment map, refinement or displacement");
            check(vessel.object<geometry.instances.size() && vessel.liquid<materials.size(),"Invalid vessel references");
            auto &tank=geometry.instances[vessel.object];
            check(tank.mask && !tank.hidden && tank.material!=vessel.liquid,
                  "Use a fully visible vessel with separate glass and liquid materials");
            for (uint i:{tank.material,vessel.liquid}) {
                auto &m=materials[i];
                check(m.kind==Dielectric && !m.alpha && !surfaces.mappings.count(i),
                      "The vessel and liquid need polished, unmapped dielectric materials");
            }
            for (auto &a:geometry.instances) {
                auto kind=materials[a.material].kind;
                if (&a!=&tank) check(a.mesh!=vessel.mesh && kind!=Dielectric && kind!=OpenPBR,
                                     "A vessel requires one instance and no other glass or OpenPBR objects");
            }
        }
        auto glass=interiors::analyse(*this);
        // An explicitly nested surface must never silently switch to an air boundary.
        for (auto &a:geometry.instances) {
            if (!a.mask || a.hidden==AllRayMask) continue;
            auto &m=materials[a.material];
            if (m.kind!=Dielectric || m.pad!=2) continue;
            check(!surfaces.mappings.count(a.material),"Nested scattering requires glass without maps.");
            if (m.alpha==0) continue;
            if (glass.fallback) throw std::runtime_error(glass.fallback);
            check(!activeFog,"Turn fog off before using rough nested glass.");
        }
        if (activeFog && glass.fallback) throw std::runtime_error(glass.fallback);
        if (analysis) *analysis=glass;
    }
};

// The scene remains in authored order for edits, validation and camera probes.
// A single FP32 buffer holds a directory followed by zero-padded 4³ tiles.
// Positive word offsets (at most 4096 + 4 × 64³) and 24-bit skip codes are exact.
struct DensityLayout {
    uint cells=0,active=0,tiles=0,stride=1,lightOnly=0;
    bool sparse=false;
    std::vector<float> offsets;
    // Occupancy alone overestimates the benefit for scattered or oblique rays.
    // Favour long, coherent runs. Estimate transverse cell crossings over
    // the full axial extent from the pinhole frustum's four corner slopes.
    static bool coherent(const Medium &m,const Camera &c) {
        if (c.radius>0 || simd_reduce_max(fogScattering(m))>0) return false;
        float3 forward=m.pivot.w ? fogVector(m,c.forward) : c.forward;
        uint axis=0;
        for (uint i=1;i<3;++i) if (fabs(forward[i])>fabs(forward[axis])) axis=i;
        uint n[]={m.nx,m.ny,m.nz};
        if (n[axis]<32) return false;
        float3 size=m.upper-m.lower;
        for (int y:{-1,1}) for (int x:{-1,1}) {
            auto d=c.forward+(x+c.shiftX)*c.right+(y+c.shiftY)*c.up;
            if (m.pivot.w) d=fogVector(m,d);
            if (d[axis]*forward[axis]<=0) return false;
            for (uint i=0;i<3;++i)
                if (i!=axis && fabs(d[i])*size[axis]*n[i]>fabs(d[axis])*size[i]) return false;
        }
        return true;
    }
    explicit DensityLayout(const Snapshot &s):DensityLayout(s,s.settings.medium,s.settings.camera) {}
    DensityLayout(const DensityField &s,const Medium &m,const Camera &camera) {
        if (s.density.empty()) return;
        stride=m.hotCells?4:1;
        cells=uint(s.density.size());
        tiles=((m.nx+3)>>2)*((m.ny+3)>>2)*((m.nz+3)>>2);
        offsets.resize(tiles);
        uint i=0;
        for (uint z=0;z<m.nz;++z) for (uint y=0;y<m.ny;++y) for (uint x=0;x<m.nx;++x,++i) {
            if (s.density[i]==0) {
                if (m.hotCells!=2 || simd_reduce_max(s.temperature.cellSource(i,0))==0) continue;
                ++lightOnly;
            }
            auto &entry=offsets[densityTile(m,x,y,z)];
            if (!entry) entry=float(tiles+64*stride*active++);
        }
        sparse=s.densityStorage=="sparse" || (s.densityStorage=="auto" && cells>=4096 &&
            4*active<=tiles && tiles+64*active*stride<cells*stride && (!active || coherent(m,camera)));
    }
    uint words() const { return sparse?tiles+64*active*stride:cells*stride; }
    std::vector<float> pack(const DensityField &s,const Medium &m) const {
        check(sparse || stride==4,"Expected tiled or thermal density");
        std::vector<float> packed(words());
        if (sparse) std::copy(offsets.begin(),offsets.end(),packed.begin());
        // An empty tile stores the number of additional consecutive empty
        // tiles along +X,-X,+Y,-Y,+Z,-Z. At most 15 per direction.
        uint nx=(m.nx+3)>>2,ny=(m.ny+3)>>2,nz=(m.nz+3)>>2;
        for (uint tile=0;sparse && tile<tiles;++tile) if (!offsets[tile]) {
            uint code=0;
            auto runs=[&](uint c,uint n,uint stride,uint shift) {
                uint plus=0,minus=0;
                while (c+plus+1<n && !offsets[tile+(plus+1)*stride]) ++plus;
                while (minus<c && !offsets[tile-(minus+1)*stride]) ++minus;
                code|=(plus|(minus<<4))<<shift;
            };
            runs(tile%nx,nx,1,0);
            runs(tile/nx%ny,ny,nx,8);
            runs(tile/(nx*ny),nz,nx*ny,16);
            packed[tile]=-float(code);
        }
        uint i=0;
        for (uint z=0;z<m.nz;++z) for (uint y=0;y<m.ny;++y) for (uint x=0;x<m.nx;++x,++i) {
            float rho=s.density[i];
            if (!rho && m.hotCells!=2) continue;
            // In a sparse grid an empty directory entry contains a skip
            // code. Never treat that word as a payload address.
            if (sparse && !offsets[densityTile(m,x,y,z)]) continue;
            uint address=sparse?uint(offsets[densityTile(m,x,y,z)])+stride*densityLane(x,y,z):stride*i;
            packed[address]=rho;
            if (m.hotCells) {
                auto source=s.temperature.cellSource(i,rho);
                for (int c=0;c<3;++c) packed[address+1+c]=source[c];
            }
        }
        return packed;
    }
    std::vector<float> pack(const Snapshot &s) const { return pack(s,s.settings.medium); }
};

#ifdef MOTE_PBR
Material compileSurface(Snapshot &,const SurfaceNetwork &);
#endif
// Prepare once per validated snapshot. Keep a uniform component so tiny,
// nearby or deeply saturated lights retain support. Quantize the CDF, then
// derive the actual MIS mass from the integer interval used by dimension().
inline LightDistribution lightDistribution(const Snapshot &scene) {
    LightDistribution out{};
    out.hull=scene.fogHull;
    for (auto a:scene.geometry.instances) if (a.mask && bool(a.hidden&ShadowRayMask)!=bool(a.hidden&SecondaryRayMask))
        out.splitVisibility=1;
    out.count=uint(scene.lights.size());
    check(out.count<=64,"Invalid light table");
    double weights[64],total=0;
    for (uint i=0;i<out.count;++i) {
        auto r=scene.lights[i];
        auto c=r.emission;
        // Total flux divided by 4 pi for finite emitters. For an infinite
        // source use irradiance over a unit-radius sphere as a power proxy.
        if (r.kind==SunEmitter && r.size>0) out.hasSun=1;
        double factor=r.kind==PointEmitter?1.0:r.kind==SunEmitter?.25:length(cross(r.u,r.v));
        weights[i]=factor*(.2126*c.x+.7152*c.y+.0722*c.z);
        total+=weights[i];
    }
    double sum=0;
    for (uint i=0;i<out.count;++i) {
        double uniform=1./out.count;
        sum+=scene.uniformLights || total==0?uniform:(.125*uniform+.875*weights[i]/total);
        out.end[i]=i+1==out.count?1.f:float(std::round(sum*0x1p24)*0x1p-24);
        out.probability[i]=out.end[i]-(i?out.end[i-1]:0);
        check(out.probability[i]>0,"Empty light interval");
    }
    return out;
}
}

#include "interiors.h"
