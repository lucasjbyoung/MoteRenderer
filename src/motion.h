#pragma once
#include "geometry_output.h"

// Reproject pinhole centre hits through an instance pose and optional
// fixed-topology vertex deformation. Projection
// validity describes the frustum and masks, not occlusion at another time.
namespace mote {
struct MotionPixel {
    float previousX,previousY,nextX,nextY;
    uint valid;
};
static_assert(sizeof(MotionPixel)==20);
using MotionFilm=std::vector<MotionPixel>;
struct MotionProjection {
    struct Mapping { simd_double3x3 basis; simd_double3 offset; bool visible; uint deformation=0; };
    struct Surface {
        std::vector<float3> from,to;
        std::vector<uint> indices;
    };
    struct Deforming { simd_double3x3 inverse; simd_double3 origin; uint mesh; };
    std::map<uint,Surface> meshes;
    std::vector<Deforming> moving;
    std::vector<Mapping> transforms;
    Camera camera;
    static simd_double3 d(float3 v) { return {v.x,v.y,v.z}; }
    static simd_double3x3 axes(const Instance &a) { return {d(a.x),d(a.y),d(a.z)}; }
    void prepare(const Snapshot &source,const Snapshot &target,bool deforms) {
        camera=target.settings.camera;
        auto &from=source.geometry.instances;
        auto &to=target.geometry.instances;
        check(from.size()==to.size(),"Motion needs stable instance correspondence");
        // Convert once per object. A camera-space vector (x,y,z) here
        // projects to film coordinates (x/z,y/z) before lens shift.
        auto project=simd_inverse(simd_double3x3{d(camera.right),d(camera.up),d(camera.forward)});
        const auto &aGeo=source.geometry,&bGeo=target.geometry;
        check(!deforms || (aGeo.meshes.size()==bGeo.meshes.size() && aGeo.indices==bGeo.indices),"Motion requires fixed topology");
        for (uint i=0;deforms && i<aGeo.meshes.size();++i) {
            auto a=aGeo.meshes[i],b=bGeo.meshes[i];
            check(a.count==b.count && a.shape==b.shape && a.triangles==b.triangles,"Motion requires fixed topology");
            if (a.shape) continue;
            auto start=aGeo.vertices.begin()+a.firstVertex,end=start+a.count;
            auto other=bGeo.vertices.begin()+b.firstVertex;
            if (std::equal(start,end,other,[](auto x,auto y){ return simd_equal(x,y); })) continue;
            auto &surface=meshes[i];
            surface.from.assign(start,end);
            surface.to.assign(other,other+b.count);
            auto indices=aGeo.indices.begin()+a.index;
            surface.indices.assign(indices,indices+3ull*a.triangles);
        }
        transforms.reserve(from.size());
        for (size_t i=0;i<from.size();++i) {
            const auto &a=from[i],&b=to[i];
            check(a.mesh==b.mesh,"Motion requires fixed topology");
            if (meshes.count(a.mesh)) {
                moving.push_back({simd_inverse(axes(a)),d(a.p),a.mesh});
                transforms.push_back({simd_mul(project,axes(b)),simd_mul(project,d(b.p)-d(camera.eye)),
                                      b.mask && !(b.hidden&CameraRayMask),uint(moving.size())});
                continue;
            }
            auto basis=simd_mul(project,simd_mul(axes(b),simd_inverse(axes(a))));
            auto offset=simd_mul(project,d(b.p)-d(camera.eye))-simd_mul(basis,d(a.p));
            transforms.push_back({basis,offset,b.mask && !(b.hidden&CameraRayMask)});
        }
    }
    bool apply(uint id,uint primitive,simd_double3 point,double x,double y,uint width,uint height,float &dx,float &dy) const {
        if (transforms.empty()) return false;
        const auto &p=transforms.at(id);
        if (!p.visible) return false;
        if (p.deformation) {
            // Preserve the hit's barycentrics, including for instanced or
            // sheared copies. Use the local face plane to suppress depth noise.
            const auto &binding=moving[p.deformation-1];
            const auto &m=meshes.at(binding.mesh);
            if (!primitive || primitive>m.indices.size()/3) return false;
            const auto *ix=m.indices.data()+3ull*(primitive-1);
            auto a=d(m.from[ix[0]]),e=d(m.from[ix[1]])-a,f=d(m.from[ix[2]])-a;
            auto q=simd_mul(binding.inverse,point-binding.origin)-a;
            auto n=simd_cross(e,f);
            double area=simd_dot(n,n);
            if (!(area>0)) return false;
            double s=simd_dot(simd_cross(q,f),n)/area,t=simd_dot(simd_cross(e,q),n)/area;
            point=(1-s-t)*d(m.to[ix[0]])+s*d(m.to[ix[1]])+t*d(m.to[ix[2]]);
        }
        auto v=simd_mul(p.basis,point)+p.offset;
        if (!(v.z>0 && v.z>=camera.nearClip && (!camera.farClip || v.z<=camera.farClip))) return false;
        double u=(1+v.x/v.z-camera.shiftX)*.5*width;
        double w=(1-v.y/v.z+camera.shiftY)*.5*height;
        if (!(u>=0 && u<width && w>=0 && w<height)) return false;
        dx=float(u-x); dy=float(w-y);
        return true;
    }
};
struct MotionMap {
    MotionProjection earlier,later;
    Camera camera;
    uint width,height,x0,y0,columns,rows;
    explicit MotionMap(const Settings &s):camera(s.camera),width(s.width),height(s.height),
        x0(s.originX),y0(s.originY),columns(filmWidth(s)),rows(filmHeight(s)) {}
    MotionFilm resolve(const GeometrySample *geometry,size_t count) const {
        check(count==size_t(columns)*rows,"Motion input dimensions");
        MotionFilm result(count);
        auto d=MotionProjection::d;
        for (size_t i=0;i<count;i++) {
            const auto &g=geometry[i];
            if (!g.object || g.z<=0) continue;
            double x=x0+i%columns+.5,y=y0+i/columns+.5;
            auto direction=d(camera.forward)+(2*x/width-1+camera.shiftX)*d(camera.right)
                                            +(1-2*y/height+camera.shiftY)*d(camera.up);
            auto hit=d(camera.eye)+direction*(double(g.z)/simd_dot(direction,d(camera.forward)));
            auto &pixel=result[i];
            if (earlier.apply(g.object-1,g.primitive,hit,x,y,width,height,pixel.previousX,pixel.previousY)) pixel.valid|=1;
            if (later.apply(g.object-1,g.primitive,hit,x,y,width,height,pixel.nextX,pixel.nextY)) pixel.valid|=2;
        }
        return result;
    }
};

inline void saveMotion(const std::filesystem::path &dir,MotionFilm &film,uint w,uint h,const std::string &format) {
    check(film.size()==size_t(w)*h,"Motion film size");
    if (format!="images") {
        std::ofstream file(dir/"frame.motion",std::ios::binary);
        file.exceptions(std::ios::badbit|std::ios::failbit);
        file.write(reinterpret_cast<const char *>(film.data()),film.size()*sizeof(MotionPixel));
        file.close();
    }
#ifdef MOTE_EXR
    if (format!="raw") {
        const Channel channels[]={
            {"previous.X",Imf::FLOAT,offsetof(MotionPixel,previousX)},{"previous.Y",Imf::FLOAT,offsetof(MotionPixel,previousY)},
            {"next.X",Imf::FLOAT,offsetof(MotionPixel,nextX)},{"next.Y",Imf::FLOAT,offsetof(MotionPixel,nextY)},
            {"motion.valid",Imf::UINT,offsetof(MotionPixel,valid)}};
        typedExr(dir/"frame.motion.exr",film,w,h,channels);
        printf("Motion EXR %zu pixels, 4 FLOAT + 1 UINT channels PASS\n",film.size());
    }
#endif
}
}
