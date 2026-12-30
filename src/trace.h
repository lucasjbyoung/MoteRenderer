#ifndef __METAL_VERSION__
#pragma once
#endif
// Shared arithmetic, compiled once per backend. All scene distances in metres.
#ifdef __METAL_VERSION__
#include <metal_stdlib>
using namespace metal;
#define vec float3
#define LOCAL thread
#else
#include <simd/simd.h>
#include <cmath>
using simd::float3;
using simd::float4;
using simd::double3;
using simd::length;
using simd::length_squared;
using simd::dot;
using simd::cross;
using simd::normalize;
inline float3 vec(float x,float y,float z) { return {x,y,z}; }
inline float3 vec(float x) { return {x,x,x}; }
using std::sqrt;
using std::sin;
using std::cos;
using std::fmax;
using std::fmin;
using std::fabs;
using uint = unsigned;
#define LOCAL
#endif

struct Sphere { float3 center, color; float radius, alpha; };
struct Scene { Sphere objects[3]; float3 eye, light, radiance; uint width, height, spp, seed; };
#define piM 3.14159265f
inline float random01(LOCAL uint &state) {
    state = state * 1664525u + 1013904223u;
    uint x = state ^ (state >> 16);
    x *= 0x7feb352du;
    return float((x ^ (x >> 15)) >> 8) * 0x1p-24f;
}
inline float intersectSphere(float3 o, float3 d, Sphere s) {
    float3 v = s.center-o;
    float t = dot(v,d);
    float disc = s.radius*s.radius - dot(v-t*d,v-t*d);
    if (disc < 0) return -1;
    float h = sqrt(disc);
    return t-h > 0.0001f ? t-h : t+h;
}
inline int nearest(LOCAL const Scene &sc, float3 o, float3 d, LOCAL float &limit) {
    int id = -1;
    for (int i=0; i<3; ++i) {
        float t = intersectSphere(o,d,sc.objects[i]);
        if (t>0.0001f && t<limit) { id=i; limit=t; }
    }
    return id;
}
inline float smith(float c, float a2) {
    return 2*c/(c+sqrt(a2+(1-a2)*c*c));
}
inline float3 brdf(Sphere s, float3 n, float3 v, float3 l) {
    if (s.alpha==0) return s.color/piM;
    float3 h = normalize(v+l);
    float nh = dot(n,h), nv=fmax(dot(n,v),0.00001f), nl=dot(n,l);
    float a2=s.alpha*s.alpha, denom=1+(a2-1)*nh*nh;
    float u=1-dot(v,h);
    float3 F = s.color+(1-s.color)*(u*u*u*u*u);
    return F*(a2*smith(nv,a2)*smith(nl,a2)/(4*piM*denom*denom*nv*nl));
}
// One-sided horizontal 2 x 2 emitter sampled uniformly in area.
// Stop after direct lighting at conductors, allow one diffuse continuation.
inline float3 samplePath(LOCAL const Scene &sc, float3 d, LOCAL uint &rng) {
    float3 o=sc.eye, weight=vec(1), result=vec(0);
    for (int depth=0; depth<2; ++depth) {
        float t=1e5f;
        int id=nearest(sc,o,d,t);
        if (id<0) break;
        Sphere s=sc.objects[id];
        float3 p=o+t*d, n=normalize(p-s.center);
        o=p+n*0.0003f;
        float x=random01(rng)*2-1;
        float z=random01(rng)*2-1;
        float3 delta=sc.light+vec(x,0,z)-o;
        float r2=dot(delta,delta), dist=sqrt(r2);
        float3 l=delta/dist;
        float nl=dot(n,l);
        if (nl>0 && l.y>0 && nearest(sc,o,l,dist)<0)
            result += weight*sc.radiance*brdf(s,n,-d,l)*(4*nl*l.y/r2);
        if (depth || s.alpha>0) break;
        float3 axis = n.y>0.9f || n.y< -0.9f ? vec(1,0,0) : vec(0,1,0);
        float3 tangent=normalize(cross(n,axis));
        float u=random01(rng), phi=random01(rng)*2*piM;
        d=sqrt(1-u)*n+sqrt(u)*(cos(phi)*tangent+sin(phi)*cross(n,tangent));
        weight*=s.color; // Lambert f*cos/pdf
    }
    return result;
}
inline float3 pixel(LOCAL const Scene &sc, uint i) {
    uint rng=sc.seed+i*2654435761u;
    float3 sum=vec(0);
    for (uint j=0;j<sc.spp;++j) {
        float x=(2*(float(i%sc.width)+random01(rng))-sc.width)/sc.height;
        float y=1-2*(float(i/sc.width)+random01(rng))/sc.height;
        sum+=samplePath(sc,normalize(vec(x,y-0.34f,-2.5f)),rng);
    }
    return sum/float(sc.spp);
}
