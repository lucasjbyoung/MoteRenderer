#pragma once
#include "scene.h"
#include <simd/simd.h>

namespace mote {
// Distances in metres, linear and angular velocities per second. A dormant
// particle keeps its slot so geometry and motion IDs survive birth and death.
struct Particle {
    simd_double3 position,velocity{},spin{};
    simd_quatd orientation=simd_quaternion(0.,0.,0.,1.);
    double radius,birth=-INFINITY,death=INFINITY;
    uint id,prototype;
    Instance pose(Instance object,double frame,double elapsed) const {
        auto q=orientation;
        double speed=simd_length(spin);
        if (speed>0) q=simd_mul(simd_quaternion(elapsed*speed,spin/speed),q);
        auto rotation=simd_matrix3x3(q);
        auto narrow=[](simd_double3 v) { return vec(float(v.x),float(v.y),float(v.z)); };
        auto column=[&](float3 basis) {
            simd_double3 axis={basis.x,basis.y,basis.z};
            // Avoid losing authored signed zeroes through an identity dot product.
            if (q.vector.x || q.vector.y || q.vector.z) axis=simd_mul(rotation,axis);
            return narrow(axis*radius);
        };
        object.x=column(object.x); object.y=column(object.y); object.z=column(object.z);
        object.p=narrow(position+velocity*elapsed);
        if (frame<birth || frame>=death) object.mask=0;
        return object;
    }
};
struct Points {
    double origin=0,secondsPerFrame=0;
    std::vector<Instance> prototypes;
    std::vector<Particle> particles;
    size_t size() const { return particles.size(); }
    Instance sample(const Particle &point,double frame) const {
        return point.pose(prototypes.at(point.prototype),frame,(frame-origin)*secondsPerFrame);
    }
    void apply(Geometry &geometry,size_t offset,double frame) const {
        if (particles.empty()) return;
        check(offset<=geometry.instances.size(),"Missing point base instances");
        geometry.instances.resize(offset+size());
        for (size_t i=0;i<size();++i) geometry.instances[offset+i]=sample(particles[i],frame);
    }
};
}
