#pragma once
// Host-only classification. Called on validated snapshots, never per ray.
namespace mote {
namespace interiors {
inline double3 precise(float3 v) { return {v.x,v.y,v.z}; }
struct Face { double3 normal,point; };
struct Edge { double3 start,vector; };
struct Body {
    uint object;
    double radius=0,scale=0;
    std::vector<double3> vertices;
    std::vector<Face> faces;
    std::vector<Edge> edges;

    bool contains(const Body &b,double gap) const {
        if (radius) {
            for (auto v:b.vertices) if (length(v-vertices[0])+b.radius+gap>=radius) return false;
        } else {
            for (auto f:faces) for (auto v:b.vertices)
                if (dot(f.normal,v-f.point)+b.radius+gap>=0) return false;
        }
        return true;
    }
    // Convex polyhedra separate along a face normal or a cross product
    // of edges. For a sphere include axes through closest mesh features.
    bool separated(const Body &b,double gap) const {
        auto apart=[&](double3 axis) {
            double size=length(axis);
            if (!(size>0)) return false;
            axis/=size;
            double3 base=vertices[0];
            double lo=0,hi=0,low=INFINITY,high=-INFINITY;
            for (auto v:vertices) {
                double d=dot(v-base,axis);
                lo=std::min(lo,d); hi=std::max(hi,d);
            }
            for (auto v:b.vertices) {
                double d=dot(v-base,axis);
                low=std::min(low,d); high=std::max(high,d);
            }
            return std::max(low-hi,lo-high)>radius+b.radius+gap;
        };
        if (apart(vertices[0]-b.vertices[0])) return true;
        for (auto f:faces) if (apart(f.normal)) return true;
        for (auto f:b.faces) if (apart(f.normal)) return true;
        if (radius || b.radius) {
            const Body &mesh=radius?b:*this;
            double3 center=radius?vertices[0]:b.vertices[0];
            for (auto v:mesh.vertices) if (apart(v-center)) return true;
            for (auto e:mesh.edges) {
                double3 d=center-e.start;
                if (apart(d-e.vector*(dot(d,e.vector)/dot(e.vector,e.vector)))) return true;
            }
        } else {
            for (auto e:edges) for (auto t:b.edges) if (apart(cross(e.vector,t.vector))) return true;
        }
        return false;
    }
};

inline bool convex(const Geometry &g,const Instance &a,Body &body) {
    auto m=g.meshes[a.mesh];
    if (!g.closedBoundary(a.mesh)) return false;
    auto indices=g.indices.data()+m.index;
    auto position=[&](uint index) {
        auto v=g.vertices[m.firstVertex+index];
        return precise(a.p)+precise(a.x)*v.x+precise(a.y)*v.y+precise(a.z)*v.z;
    };
    std::vector<uint> used(indices,indices+3*m.triangles);
    std::sort(used.begin(),used.end());
    used.erase(std::unique(used.begin(),used.end()),used.end());
    if (used.size()!=2+m.triangles/2) return false;
    for (auto index:used) {
        auto v=position(index);
        for (auto other:body.vertices) if (length_squared(other-v)==0) return false;
        body.vertices.push_back(v);
        body.scale=std::max(body.scale,simd_reduce_max(simd_abs(v)));
    }
    bool mirrored=dot(a.x,cross(a.y,a.z))<0;
    for (uint j=0;j<3*m.triangles;j+=3) {
        auto p=position(indices[j]),q=position(indices[j+1]),r=position(indices[j+2]);
        auto n=normalize(cross(q-p,r-p));
        if (mirrored) n=-n;
        // Check supporting planes, not just consistent edge winding.
        // Reject a flat or inward-facing shell, even if all edges pair.
        double depth=0;
        for (auto v:body.vertices) {
            double d=dot(n,v-p);
            if (!(d<=body.scale*1.e-12)) return false;
            depth=std::max(depth,-d);
        }
        if (depth<=body.scale*0x1p-17) return false;
        body.faces.push_back({n,p});
        for (uint k=0;k<3;++k) {
            uint u=indices[j+k],v=indices[j+(k+1)%3];
            if (u<v) body.edges.push_back({position(u),position(v)-position(u)});
        }
    }
    return true;
}

// Build a single triangle table. The wetted patch is used once for
// tracing, twice with opposite orientations for the closure proof.
inline uint makeVessel(Geometry &g,const Vessel &v) {
    std::vector<float3> points;
    std::vector<uint> faces;
    float x=v.width*.5f,z=v.depth*.5f;
    auto ring=[&](float y,float w,float d) {
        uint start=uint(points.size());
        points.insert(points.end(),{vec(-w,y,d),vec(w,y,d),vec(w,y,-d),vec(-w,y,-d)});
        return start;
    };
    auto bottom=ring(0,x,z),top=ring(v.height,x,z);
    x-=v.wall; z-=v.wall;
    auto lip=ring(v.height,x,z),surface=ring(v.level,x,z),floor=ring(v.base,x,z);
    auto quad=[&](uint a,uint b,uint c,uint d) { faces.insert(faces.end(),{a,b,c,a,c,d}); };
    auto side=[&](uint a,uint b) {
        for (uint i=0;i<4;i++) {
            uint j=(i+1)%4;
            quad(a+i,a+j,b+j,b+i);
        }
    };
    quad(bottom+3,bottom+2,bottom+1,bottom);
    side(bottom,top); side(top,lip); side(lip,surface);
    quad(surface,surface+1,surface+2,surface+3);
    quad(floor,floor+1,floor+2,floor+3);
    side(surface,floor);
    check(faces.size()==3*VesselFaces,"Invalid vessel patch sizes");
    for (bool liquid:{false,true}) {
        std::vector<uint> shell(faces.begin()+(liquid?3*FreeSurface:0),
                                faces.begin()+3*(liquid?WetWall:FreeSurface));
        for (size_t i=3*WetWall;i<faces.size();i+=3)
            shell.insert(shell.end(),{faces[i],faces[i+(liquid?2:1)],faces[i+(liquid?1:2)]});
        Geometry proof;
        proof.add(points,shell);
        proof.checkBoundary(0);
    }
    return g.add(points,faces);
}

inline void placeVessel(Vessel &v,double3 x,double3 y,double3 z) {
    v.x=normalize(x);
    v.z=normalize(cross(v.x,y));
    v.y=cross(v.z,v.x);
    check(std::abs(dot(normalize(y),v.x))<1e-7 && std::abs(dot(normalize(z),v.x))<1e-7 &&
          std::abs(dot(normalize(z),v.y))<1e-7,"Use orthogonal axes for the vessel");
    float sx=length(x),sy=length(y),sz=length(z);
    v.bounds={v.object+1,sx*v.width*.5f,sz*v.depth*.5f,
              sx*(v.width*.5f-v.wall),sz*(v.depth*.5f-v.wall),
              -sy*v.level,sy*(v.base-v.level),sy*(v.height-v.level)};
    auto b=v.bounds;
    double scale=std::max({simd_reduce_max(simd_abs(v.origin)),double(b.x),double(b.z),double(b.lip-b.bottom)});
    double gap=scale*0x1p-17;
    check(std::isfinite(scale) && std::min({b.innerX,b.innerZ,b.x-b.innerX,b.z-b.innerZ,
                                           b.floor-b.bottom,-b.floor,b.lip})>gap,
          "Vessel dimensions or fill are too thin for this placement");
}

inline GlassAnalysis analyse(const Snapshot &s) {
    const auto &g=s.geometry;
    if (s.vessel.enabled()) {
        GlassAnalysis result{};
        auto &v=s.vessel;
        auto &layers=result.layers;
        layers.vessel=v.bounds;
        layers.count=2;
        // Both media occupy the same object. The shared wall is traced
        // only once, with glass on its inside and liquid on its outside.
        layers.shells[0].object=layers.shells[1].object=v.object;
        layers.shells[0].material=g.instances[v.object].material;
        layers.shells[1].material=v.liquid;
        return result;
    }
    std::vector<Body> bodies;
    uint total=0;
    bool solid=false;
    for (uint i=0;i<g.instances.size();++i) {
        auto &a=g.instances[i];
        if (!a.mask || a.hidden==AllRayMask) continue;
        auto &m=s.materials[a.material];
        if (m.kind==OpenPBR && s.surfaces.program[m.pad].b) solid=true;
        if (m.kind!=Dielectric) continue;
        if ((m.alpha!=0 && m.pad!=2) || a.hidden || (m.pad && s.surfaces.mappings.count(a.material) &&
            s.surfaces.mappings.at(a.material).slot.roughnessMap))
            return {{}, "Nesting requires smooth glass or Nested scattering with all ray visibility enabled."};
        if (bodies.size()==GlassLimit) return {{}, "Nesting supports at most eight glass objects."};
        bodies.emplace_back();
        auto &b=bodies.back();
        b.object=i;
        b.scale=simd_reduce_max(simd_abs(precise(a.p)));
        auto mesh=g.meshes[a.mesh];
        if (mesh.shape==UnitSphere) {
            b.radius=std::abs(a.x.x);
            if (a.x.y || a.x.z || a.y.x || a.y.z || a.z.x || a.z.y ||
                std::abs(a.y.y)!=b.radius || std::abs(a.z.z)!=b.radius)
                return {{}, "Glass spheres need uniform scale and no rotation for nesting."};
            b.vertices.push_back(precise(a.p));
            b.scale=std::max(b.scale,b.radius);
        } else {
            if (mesh.triangles>GlassFaceLimit-total)
                return {{}, "Nesting supports up to 128 glass triangles across all instances."};
            total+=mesh.triangles;
            auto attr=s.surfaces.meshes.find(a.mesh);
            if (s.refinedGlass || (attr!=s.surfaces.meshes.end() && !attr->second.normals.values.empty()) ||
                s.surfaces.mappings.count(a.material) || s.refinements.count(a.mesh) ||
                s.displacements.count(a.material))
                return {{}, "Use flat faces without maps, refinement or displacement on nested glass."};
            if (!convex(g,a,b))
                return {{}, "Nested glass needs a closed convex mesh with outward winding and shared vertices."};
        }
    }
    if (bodies.empty()) return {};
    if (solid) return {{}, "OpenPBR interiors cannot share a nested glass scene."};

    // Count strict ancestors instead of using instance order or comparing
    // approximate bounding volumes. The deepest ancestor is the parent.
    bool contains[GlassLimit][GlassLimit]={};
    uint depth[GlassLimit]={},order[GlassLimit]={};
    uint count=uint(bodies.size());
    for (uint i=0;i<count;++i) {
        order[i]=i;
        for (uint j=0;j<i;++j) {
            auto &a=bodies[i],&b=bodies[j];
            double gap=std::max(a.scale,b.scale)*0x1p-17;
            if (a.contains(b,gap)) { contains[i][j]=true; ++depth[j]; }
            else if (b.contains(a,gap)) { contains[j][i]=true; ++depth[i]; }
            else check(a.separated(b,gap),
                       "Glass boundaries must be strictly nested or separated. Move touching or overlapping surfaces apart.");
        }
    }
    std::stable_sort(order,order+count,[&](uint i,uint j){ return depth[i]>depth[j]; });
    GlassAnalysis result{};
    auto &layers=result.layers;
    layers.count=count;
    uint first=0;
    for (uint i=0;i<count;++i) {
        auto &b=bodies[order[i]];
        auto &a=g.instances[b.object];
        uint parent=0;
        for (uint j=i+1;j<count;++j) if (contains[order[j]][order[i]]) { parent=j+1; break; }
        layers.shells[i]={b.object,a.material,parent,first,uint(b.faces.size()),a.p.x,a.p.y,a.p.z,float(b.radius)};
        for (auto f:b.faces) {
            auto n=f.normal;
            layers.planes[first++]={float(n.x),float(n.y),float(n.z),float(dot(n,f.point-precise(a.p)))};
        }
    }
    return result;
}
// Reuse the solid classifier without adding a surface, ID or material.
// The author supplies unit-cube vertices. Translate only after classification
// so its thickness and support tolerances are independent of world position.
inline FogHull fogBoundary(const Medium &m,float3 center,float3 size,uint mirror,
                           const std::vector<float3> &vertices,const std::vector<uint> &indices,Body *placed=nullptr) {
    check(m.bounded && finite3(size) && simd_reduce_min(size)>0 && mirror<=3,
          "Convex fog requires positive local dimensions");
    Geometry g;
    g.add(vertices,indices);
    if (mirror) size[mirror-1]*=-1;
    Instance a{vec(size.x,0,0),vec(0,size.y,0),vec(0,0,size.z),{},0,0,255,0};
    if (m.pivot.w) {
        a.x=size.x*m.axisX;
        a.y=size.y*m.axisY;
        a.z=size.z*m.axisZ;
    }
    g.instances.push_back(a);
    g.validate();
    Body body{};
    check(indices.size()<=3*FogFaceLimit && convex(g,a,body) && body.vertices.size()==vertices.size(),
          "Use one closed convex fog mesh with outward triangles and shared vertices");
    FogHull h{0,center.x,center.y,center.z,{}};
    for (auto face:body.faces) {
        auto n=face.normal;
        h.planes[h.count++]={float(n.x),float(n.y),float(n.z),float(dot(n,face.point))};
    }
    if (placed) {
        // Separation uses world vertices and edge directions. Keep the
        // renderer planes relative to the local centre for precision.
        for (auto &v:body.vertices) v+=precise(center);
        *placed=std::move(body);
    }
    return h;
}

inline Body fogBox(const Medium &m) {
    Body body{};
    double3 x={1,0,0},y={0,1,0},z={0,0,1},p={};
    if (m.pivot.w) {
        p=precise(m.pivot.xyz);
        x=precise(m.axisX); y=precise(m.axisY); z=precise(m.axisZ);
    }
    for (auto axis:{x,y,z}) {
        body.faces.push_back({axis,p});
        body.edges.push_back({p,axis});
    }
    for (uint i=0;i<8;i++)
        body.vertices.push_back(p+x*(i&1?m.upper.x:m.lower.x)+y*(i&2?m.upper.y:m.lower.y)+
                                z*(i&4?m.upper.z:m.lower.z));
    return body;
}
inline bool secondFogFirst(const Body &a,const Body &b) {
    double scale=0;
    for (const Body *body:{&a,&b}) for (auto p:body->vertices)
        scale=std::max(scale,simd_reduce_max(simd_abs(p)));
    check(a.separated(b,scale*0x1p-17),"Leave a clear gap between fog regions or choose Add, First or Second under Overlap.");
    // A vertex of one strictly separated region cannot coincide with
    // a vertex of the other, even when the two box centres coincide.
    auto first=[](const Body &body) {
        return *std::min_element(body.vertices.begin(),body.vertices.end(),[](double3 p,double3 q) {
            return p.x!=q.x?p.x<q.x:p.y!=q.y?p.y<q.y:p.z<q.z;
        });
    };
    auto p=first(b),q=first(a);
    return p.x!=q.x?p.x<q.x:p.y!=q.y?p.y<q.y:p.z<q.z;
}
} // namespace interiors
} // namespace mote
