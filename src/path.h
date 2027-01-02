inline uint selectLight(Tables data,float u) {
    uint lo=0,hi=data.distribution->count-1;
    while (lo<hi) {
        uint mid=(lo+hi)/2;
        if (u<data.distribution->end[mid]) hi=mid;
        else lo=mid+1;
    }
    return lo;
}
// Keep the physical vertex separate from the rounded origin used by traversal.
// The margin is a scale estimate for FP32, not a certified hardware error bound.
struct SurfacePoint { float3 p,n; float margin; };
inline float3 magnitude3(float3 x) { return vec(fabs(x.x),fabs(x.y),fabs(x.z)); }
inline SurfacePoint surfacePoint(Tables data,Contact hit) {
    Instance a=data.objects[hit.object];
    MeshRange m=data.meshes[a.mesh];
    if (m.shape) {
        float3 local=vec(hit.u,hit.v,hit.w);
        float3 normal=m.shape==UnitSphere?local:vec(0,0,1);
        float3 scale=vec(1);
#ifdef __METAL_VERSION__
        if (strandShapes && m.shape==LinearStrands) {
#else
        if (m.shape==LinearStrands) {
#endif
            uint j=m.firstVertex+3*hit.primitive;
            float3 p=data.positions[j],q=data.positions[j+1],r=data.positions[j+2];
            normal=strandNormal(p,q,r,local);
            local+=p;
            scale=magnitude3(p)+magnitude3(q-p)+fmax(r.x,r.y);
        }
        float3 n=normalize(cofactorNormal(a,normal));
        if (dot(a.x,cross(a.y,a.z))<0) n=-n;
        float3 bound=magnitude3(a.p)+scale.x*magnitude3(a.x)+scale.y*magnitude3(a.y)+scale.z*magnitude3(a.z);
        return {point(a,local),n,0x1p-20f*dot(magnitude3(n),bound)};
    }
    uint j=m.index+hit.primitive*3;
    float3 b=data.positions[m.firstVertex+data.indices[j]];
    float3 e=data.positions[m.firstVertex+data.indices[j+1]]-b;
    float3 f=data.positions[m.firstVertex+data.indices[j+2]]-b;
    float3 p=point(a,b+(hit.u*e+hit.v*f));
    float3 u=linearPart(a,e),v=linearPart(a,f);
    float3 n=normalize(cross(u,v));
    if (dot(a.x,cross(a.y,a.z))<0) n=-n;
    // Project componentwise transform/reconstruction scales onto the normal.
    // Allow cross-axis roundoff in triangle traversal even for planar coordinates.
    float3 scale=magnitude3(b)+magnitude3(e)+magnitude3(f);
    float3 bound=magnitude3(a.p)+scale.x*magnitude3(a.x)+scale.y*magnitude3(a.y)+scale.z*magnitude3(a.z);
    float3 span=magnitude3(u)+magnitude3(v);
    float extent=fmax(span.x,fmax(span.y,span.z));
    float margin=0x1p-23f*(4*dot(magnitude3(n),bound)+2*extent);
    return {p,n,margin};
}
inline float3 spawn(float3 p,float3 n,float margin,float3 direction) {
    return p+(dot(n,direction)<0?-margin:margin)*n;
}
// Rectangles are opaque on both faces and emit only on their front side.
// The emitter selected for NEE is excluded from its own shadow segment.
inline bool blockedByLight(Tables data,uint exclude,float3 p,float3 l,float nearT,float farT) {
    if (data.distribution->count==1 && !exclude) return false;
    for (uint i=0;i<data.distribution->count;++i) {
        if (i==exclude) continue;
        float t=emitterHit(data.lights[i],p,l);
        if (t>nearT && t<farT) return true;
    }
    return false;
}
// A point or directional delta has probability mass only. A finite
// emitter has solid-angle density and competes with BSDF/phase sampling.
struct LightSample { float3 delta,radiance; float pdf; };
inline LightSample sampleEmitter(AreaLight a,float3 p,float u,float w) {
    if (a.kind==RectangleEmitter) {
        float3 delta=a.center-p+(2*u-1)*a.u+(2*w-1)*a.v;
        return {delta,a.emission,areaPdf(a,delta)};
    }
    bool sun=a.kind==SunEmitter;
    float3 delta=sun?a.center:a.center-p;
    float d2=sun?1.f:dot(delta,delta);
    if (!(d2>0)) return {vec(0),vec(0),0};
    if (a.size==0) return {delta,a.emission/d2,1};
    float r=sun?sin(.5f*a.size):a.size;
    if (!sun && d2<=r*r) return {vec(0),vec(0),0};
    float sin2=r*r/d2;
    float height=capHeight(sin2);
    if (height<=0) return {vec(0),vec(0),0};
    float3 axis=sun?delta:normalize(delta);
    float3 dir=capDirection(axis,height,u,w);
    if (!sun) {
        // Distance to the sampled point on the near hemisphere.
        float z=u*height;
        float reach=(d2-r*r)/(sqrt(d2)*(1-z)+sqrt(fmax(0.f,r*r-d2*z*(2-z))));
        dir*=reach;
    }
    return {dir,a.emission/(piM*r*r),1/(2*piM*height)};
}
inline float3 finiteEndpoint(AreaLight a,float3 delta,float mass,float previousPdf) {
    float pdf;
    float3 radiance=a.emission;
    if (a.kind==PointEmitter) {
        float r2=a.size*a.size;
        // The sampled direction ends at the near surface, so its length
        // alone does not give the distance to the sphere centre.
        pdf=1/(2*piM*capHeight(r2/dot(delta,delta)));
        radiance/=piM*r2;
    } else pdf=areaPdf(a,delta);
    if (pdf<=0) return vec(0);
    return radiance*(previousPdf>0?powerWeight(previousPdf,pdf*mass):1.f);
}
inline float3 sunlight(Tables data,float3 d,float previousPdf) {
    float3 sum=vec(0);
    for (uint i=0;i<data.distribution->count;i++) {
        AreaLight a=data.lights[i];
        if (a.kind!=SunEmitter || a.size==0 || dot(a.center,d)<=0) continue;
        float r=sin(.5f*a.size);
        float3 perpendicular=cross(a.center,d);
        if (dot(perpendicular,perpendicular)>r*r) continue;
        float pdf=data.distribution->probability[i]/(2*piM*capHeight(r*r));
        sum+=(a.emission/(piM*r*r))*(previousPdf>0?powerWeight(previousPdf,pdf):1.f);
    }
    return sum;
}
// Lens rays share an axial plane, not a spherical distance. Keep origins at
// the pupil for depths, texture footprints and participating media.
inline float cameraMinimum(Camera c,float3 direction) {
    return c.nearClip>0 ? c.nearClip/fmax(dot(direction,c.forward),1.e-12f) : 0x1p-126f;
}
inline float cameraMaximum(Camera c,float3 direction) {
    return c.farClip>0 ? c.farClip/fmax(dot(direction,c.forward),1.e-12f) : 1.e20f;
}
// Bound both finite light tests and mesh traversal by the same interval.
inline Contact closest(WORLD world,Tables data,float3 o,float3 d,uint mask,float nearT,float farT,LOCAL float &t,LOCAL uint &emitter,FibreOrigin source) {
    t=farT;
    emitter=data.distribution->count;
    for (uint i=0;i<data.distribution->count;++i) {
        float candidate=emitterHit(data.lights[i],o,d);
        if (candidate>=nearT && candidate<t) { t=candidate; emitter=i; }
    }
    return traceScene(world,data,leaving(Query{o,d,nearT,t,mask,0},source));
}
// One pinhole sample at pixel center, top row first. Keep integer IDs
// lossless even in scenes exceeding exact FP32 integer precision.
struct GeometrySample {
    float z,nx,ny,nz;
    uint object,material,primitive,light;
};
static_assert(sizeof(GeometrySample)==32);
#ifdef __METAL_VERSION__
// On a beam miss, use nearby rays only to locate candidate triangles.
// Test the original ray against their actual vertices. Accepting a
// neighbour's hit directly would fill narrow gaps and expand silhouettes.
// When a light is visible, a very narrow probe can also miss both
// triangles on an oblique seam. Widen only the candidate search.
constant float lightProbe=0x1p-14f;
__attribute__((noinline)) Contact retryGeometry(WORLD world,Tables data,CameraRay r,float nearT,float farT,float offset,uint mask) {
    uint k=fabs(r.d.y)>fabs(r.d.x)?1:0;
    if (fabs(r.d.z)>fabs(r.d[k])) k=2;
    uint i=(k+1)%3,j=(k+2)%3;
    float inv=1.f/r.d[k];
    float2 shear=float2(r.d[i],r.d[j])*inv;
    Contact best={-1,0,0,~0u,~0u};
    for (uint n=0;n<4;++n) {
        float3 direction=r.d;
        direction[n<2?i:j]+=(n&1)?offset:-offset;
        Contact h=traceScene(world,data,Query{r.o,direction,nearT,farT,mask,0});
        if (h.t<0) continue;
        Instance a=data.objects[h.object];
        MeshRange m=data.meshes[a.mesh];
        if (m.shape) continue;
        float3 p[3];
        for (uint v=0;v<3;++v) {
            uint id=data.indices[m.index+3*h.primitive+v];
            float3 x=point(a,data.positions[m.firstVertex+id])-r.o;
            p[v]=float3(float2(x[i],x[j])-shear*x[k],x[k]);
        }
        // Recover both product residuals. Reversing a shared edge must
        // reverse its sign even when the rounded products coincide.
        float3 u=float3(p[0].x,p[1].x,p[2].x);
        float3 v=float3(p[0].y,p[1].y,p[2].y);
        float3 left=u.yzx*v.zxy,right=u.zxy*v.yzx;
        float3 area=(left-right)+(fma(u.yzx,v.zxy,-left)-fma(u.zxy,v.yzx,-right));
        if (any(area<0.f) && any(area>0.f)) continue;
        float sum=area.x+area.y+area.z;
        if (sum==0.f) continue;
        float3 b=area/sum;
        float t=dot(b,float3(p[0].z,p[1].z,p[2].z))*inv;
        if (t>=nearT && t<farT && (best.t<0 || t<best.t))
            best=Contact{t,b.y,b.z,h.object,h.primitive};
    }
    return best;
}
// When pixel pitch approaches FP32 angular resolution, a beam can slip
// through a shared edge and hit the back wall. Keep the original owner
// for ties and nearly coplanar faces. Neighbours never supply coverage.
inline Contact beamCoverage(WORLD world,Tables data,Camera c,uint width,uint height,
                            CameraRay ray,float nearT,float farT,Contact hit,bool light,bool picking,uint mask) {
    float dx=float(width)*0x1p-21f,dy=float(height)*0x1p-21f;
    bool narrow=dot(c.right,c.right)<=dx*dx && dot(c.up,c.up)<=dy*dy;
    // Even a wider view can include rays whose dominant component
    // rounds to within a float epsilon of a coordinate axis.
    float3 a=abs(ray.d);
    bool axial=max(max(a.x,a.y),a.z)>=1-0x1p-23f;
    narrow=narrow || (data.distribution->layers.count && axial);
    if (mask==SecondaryRayMask && !narrow) return hit;
    if (hit.t<0) {
        if (light || narrow || picking)
            return retryGeometry(world,data,ray,nearT,farT,(light || narrow)?lightProbe:0x1p-20f,mask);
    } else if (narrow) {
        float limit=hit.t*(1-0x1p-18f);
        if (limit>nearT) {
            auto front=retryGeometry(world,data,ray,nearT,limit,lightProbe,mask);
            if (front.t>=0) return front;
        }
    }
    return hit;
}
#endif
inline uint hitMaterial(Tables data,Contact h) {
    if (h.object+1==data.distribution->layers.vessel.object &&
        h.primitive>=FreeSurface && h.primitive<WetWall)
        return data.distribution->layers.shells[1].material;
    return data.objects[h.object].material;
}
inline GeometrySample geometrySample(WORLD world,Tables data,Camera c,uint width,uint height,uint i) {
    c.radius=0;
    float x=2*(float(i%width)+.5f)/width-1;
    float y=1-2*(float(i/width)+.5f)/height;
    CameraRay ray0=primary(c,x,y,0,0);
    float t;
    uint emitter;
    float nearT=cameraMinimum(c,ray0.d);
    Contact hit=closest(world,data,ray0.o,ray0.d,CameraRayMask,nearT,cameraMaximum(c,ray0.d),t,emitter,FibreOrigin{});
#ifdef __METAL_VERSION__
    hit=beamCoverage(world,data,c,width,height,ray0,nearT,t,hit,emitter<data.distribution->count,true,CameraRayMask);
#endif
    float axial=dot(ray0.d,c.forward);
    if (hit.t>=0) {
        auto n=surfacePoint(data,hit).n;
        return {hit.t*axial,n.x,n.y,n.z,hit.object+1,hitMaterial(data,hit)+1,hit.primitive+1,0};
    }
    if (emitter<data.distribution->count) {
        AreaLight light=data.lights[emitter];
        float3 n=light.kind==PointEmitter?normalize(ray0.o+t*ray0.d-light.center):normalize(cross(light.u,light.v));
        return {t*axial,n.x,n.y,n.z,0,0,0,emitter+1};
    }
    return {};
}
// A fixed pinhole is classified once per camera. Aperture and clip
// origins can span interfaces, so test the actual first visible point.
inline float3 initialAbsorption(Tables data,float3 origin,LOCAL bool &inGlass) {
    uint i=data.distribution->layers.primary;
    if (i==~0u) i=glassAt(data.distribution->layers,origin);
    inGlass=i!=0;
    return i?data.materials[data.distribution->layers.shells[i-1].material].absorption:vec(0);
}
inline uint enclosingMaterial(Tables data,Contact hit) {
    uint object=hit.object;
    if (object+1==data.distribution->layers.vessel.object)
        return hit.primitive>=WetWall ? data.distribution->layers.shells[1].material+1 : 0;
    for (uint i=0;i<data.distribution->layers.count;++i) {
        GlassShell shell=data.distribution->layers.shells[i];
        if (shell.object==object)
            return shell.parent?data.distribution->layers.shells[shell.parent-1].material+1:0;
    }
    return 0;
}
// Reflection (including TIR) stays on the incident side. Transmission
// can enter a lower-index material, so eta cannot identify the medium.
inline float3 outgoingAbsorption(Material m,float3 incident,float3 transmitted,float3 n,float3 d) {
    if (m.kind!=Dielectric || dot(n,d)>=0) return incident;
    return transmitted;
}
inline float3 beer(float3 sigma,float distance) {
    float3 tau=-distance*sigma;
    return vec(exp(tau.x),exp(tau.y),exp(tau.z));
}
struct Interior { float3 sigma,albedo; float g; };
// Equal mixture over three independent exponential densities. A zero rate
// contributes the whole survival mass and never schedules a collision.
inline float freeFlight(Interior medium,float distance,float pick,float u,LOCAL float3 &weight) {
    if (dot(medium.albedo,medium.albedo)==0) {
        weight*=beer(medium.sigma,distance);
        return distance;
    }
    float rate=medium.sigma[pick<1.f/3?0:pick<2.f/3?1:2];
    float t=rate>0?-log(1-u)/rate:distance;
    float3 tr=beer(medium.sigma,fmin(t,distance));
    float3 mass=t<distance?tr*medium.sigma:tr;
    float total=mass.x+mass.y+mass.z;
    weight*=total>0?3*mass/total:vec(0);
    if (t<distance) weight*=medium.albedo;
    return fmin(t,distance);
}
// Integrate the constant source over the entire uninterrupted segment.
// At small optical depth use the series for (1-exp(-x))/x, including x=0.
inline float emissionLength(float sigma,float distance) {
    float x=sigma*distance;
    if (x<.02f) return distance*(1+x*(-.5f+x*(1.f/6-x/24)));
    return (1-exp(-x))/sigma;
}
inline float fogAlbedo(float scatterRate,float sigma) {
    return sigma>0 ? scatterRate/sigma : 0.f;
}
// Preserve both existing dimension pairs. The third interval and the
// lobe draw sit above all 65 levels of the opacity dimensions.
inline uint fogChannel(uint i) { return i==0?710u:i==1?840u:14000u; }
inline uint fogDistance(uint i) { return i==0?388u:i==1?905u:14065u; }
inline float fogFlight(LOCAL const Medium &fog,float distance,uint key,uint depth,
                       LOCAL float3 &weight,LOCAL float3 &result,uint interval=0) {
    float3 t=fogExtinction(fog),s=fogScattering(fog);
    result+=weight*fog.emission*vec(emissionLength(t.x,distance),emissionLength(t.y,distance),
                                    emissionLength(t.z,distance));
    float3 a=vec(fogAlbedo(s.x,t.x),fogAlbedo(s.y,t.y),fogAlbedo(s.z,t.z));
    return freeFlight(Interior{t,a,fog.g},distance,dimension(key,fogChannel(interval)+depth),
                      dimension(key,fogDistance(interval)+depth),weight);
}
// A ray steps over cell faces in increasing distance. Work relative to
// the clipped entry, with no epsilon offsets even at shared edges.
struct DensityAxis { int cell,step,count; float next,delta; };
inline DensityAxis densityAxis(float lo,float hi,uint count,float entry,float direction,float limit) {
    float width=(hi-lo)/float(count);
    int cell=int(fmin(float(count-1),fmax(0.f,floor((entry-lo)/width))));
    int step=direction<0?-1:1;
    DensityAxis a={cell,step,int(count),limit,0};
    if (direction!=0 && cell+step>=0 && cell+step<int(count)) {
        float face=lo+float(cell+(step>0?1:0))*width;
        a.next=fmax(0.f,(face-entry)/direction);
        a.delta=width/fabs(direction);
    }
    return a;
}
inline void advanceDensity(LOCAL DensityAxis &a,float limit) {
    a.cell+=a.step;
    int after=a.cell+a.step;
    a.next=(after>=0 && after<a.count)?a.next+a.delta:limit;
}
// Skip to the first occupied tile or transverse crossing, whichever comes
// first. Repeated additions keep the same face times as the dense walk.
inline float skipVacuum(LOCAL DensityAxis &a,uint runs,float other,float limit) {
    int extra=int((runs>>(a.step<0?4:0))&15);
    int edge=((a.cell>>2)+(a.step>0?1:0)+extra*a.step)*4;
    int count=a.step>0?edge-a.cell:a.cell-edge+1;
    float stop=fmin(other,limit);
    if (stop==limit && (a.step>0?edge>=a.count:edge<=0)) return limit;
    float t=a.next;
    while (count>4) {
        float fourth=a.next+a.delta+a.delta+a.delta;
        if (fourth>=stop) break;
        t=fourth;
        a.next=fourth+a.delta;
        a.cell+=4*a.step;
        if (a.cell+a.step>=a.count || a.cell+a.step<0) a.next=limit;
        if (a.next>=stop) return t;
        count-=4;
    }
    for (int i=0;i<4 && i<count && (i==0 || a.next<stop);++i) {
        t=a.next;
        advanceDensity(a,limit);
    }
    return t;
}
// Within an additive grid/box chord the two spectra need not be proportional.
// Follow one exponential optical depth, keeping all three survival masses.
// Even after locating a collision, integrate emission to the end of the chord.
struct GridMixture {
    float3 bank,source,tau,hitTau;
    float end,target,step,rho;
    uint channel;
    bool emitting;
};
inline void mixedSegment(LOCAL GridMixture &line,LOCAL const Medium &m,float rho,
                         float end,float3 heat,LOCAL float3 &glow) {
    float distance=end-line.end;
    if (distance<=0) return;
    float3 t=rho*fogExtinction(m)+line.bank;
    float3 next=line.tau+distance*t;
    if (line.emitting) {
        float3 source=rho*m.emission+line.source+heat;
        glow+=beer(line.tau,1)*source*vec(emissionLength(t.x,distance),
            emissionLength(t.y,distance),emissionLength(t.z,distance));
    }
    uint k=line.channel;
    if (line.step<0 && line.target<next[k] && t[k]>0) {
        float ds=fmax(0.f,(line.target-line.tau[k])/t[k]);
        line.step=line.end+ds;
        line.hitTau=line.tau+ds*t;
        line.rho=rho;
    }
    line.tau=next;
    line.end=end;
}
// A negative target requests the entire line integral of relative density.
// Otherwise invert that integral, returning a geometric distance or the exit.
template<bool Emitting,bool Mixed>
inline float traceCells(LOCAL const Medium &m,READ float *grid,FogSpan span,float target,
                        LOCAL float3 &glow,LOCAL GridMixture &line) {
    uint stride=thermalFog(m)?4:1;
    if (span.length<=0) return 0;
    if (tiledFog(m) && m.tiled==2) return target<0?0:span.length;
    float3 d=span.direction;
    float3 p=span.origin+span.start*d;
    DensityAxis x=densityAxis(m.lower.x,m.upper.x,m.nx,p.x,d.x,span.length);
    DensityAxis y=densityAxis(m.lower.y,m.upper.y,m.ny,p.y,d.y,span.length);
    DensityAxis z=densityAxis(m.lower.z,m.upper.z,m.nz,p.z,d.z,span.length);
    float t=0,sum=0;
    // Tied crossings advance one axis at a time with zero intervening length.
    for (uint i=0;i<m.nx+m.ny+m.nz;++i) {
        float end=fmin(span.length,fmin(x.next,fmin(y.next,z.next)));
        uint ix=uint(x.cell),iy=uint(y.cell),iz=uint(z.cell);
        uint address=stride*(ix+m.nx*(iy+m.ny*iz));
        if (tiledFog(m)) {
            float entry=grid[densityTile(m,ix,iy,iz)];
            if (entry<=0) {
                if (end>=span.length) break;
                uint code=uint(-entry);
                if (end==x.next) t=skipVacuum(x,code,fmin(y.next,z.next),span.length);
                else if (end==y.next) t=skipVacuum(y,code>>8,fmin(x.next,z.next),span.length);
                else t=skipVacuum(z,code>>16,fmin(x.next,y.next),span.length);
                if (t>=span.length) break;
                continue;
            }
            address=uint(entry)+stride*densityLane(ix,iy,iz);
        }
        float rho=grid[address];
        // Match the single-grid convention. Heat is per unit density or
        // per metre for independent light, even when the cell has no smoke.
        float3 heat=vec(0);
        if (Mixed && thermalFog(m) && (rho>0 || m.hotCells==2)) {
            heat=vec(grid[address+1],grid[address+2],grid[address+3]);
            if (m.hotCells!=2) heat*=rho;
        }
        if (Mixed && end>t && (rho>0 || heat.x+heat.y+heat.z>0)) {
            // Process one uninterrupted uniform gap even across skipped tiles.
            // Dense and sparse thus take exactly the same floating-point steps.
            if (t>line.end) mixedSegment(line,m,0,t,vec(0),glow);
            mixedSegment(line,m,rho,end,heat,glow);
            if (!line.emitting && line.step>=0) break;
        }
        if (Emitting && (rho>0 || m.hotCells==2) && end>t) {
            // Attenuate each local source by the column in front of it.
            // The ordinary RGB source still integrates once in fogFlight.
            float3 source=vec(grid[address+1],grid[address+2],grid[address+3]);
            float3 sigma=fogExtinction(m);
            // The entry transmittance always uses the preceding column.
            // In independent mode integrate by physical length with the
            // cell's local extinction. At zero density this gives j * ds.
            float ds=m.hotCells==2 ? end-t : rho*(end-t);
            float3 localSigma=m.hotCells==2 ? sigma*rho : sigma;
            glow+=beer(sigma,sum)*source*vec(emissionLength(localSigma.x,ds),
                emissionLength(localSigma.y,ds),emissionLength(localSigma.z,ds));
        }
        if (!Mixed) {
            float cumulative=sum+rho*(end-t);
            if (target>=0 && target<cumulative) return t+(target-sum)/rho;
            sum=cumulative;
        }
        if (end>=span.length) break;
        if (end==x.next) advanceDensity(x,span.length);
        else if (end==y.next) advanceDensity(y,span.length);
        else advanceDensity(z,span.length);
        t=end;
    }
    return target<0?sum:span.length;
}
template<bool Emitting>
inline float traceDensity(LOCAL const Medium &m,READ float *grid,FogSpan span,float target,LOCAL float3 &glow) {
    GridMixture unused={};
    return traceCells<Emitting,false>(m,grid,span,target,glow,unused);
}
inline float walkDensity(LOCAL const Medium &m,READ float *grid,FogSpan span,float target) {
    float3 unused=vec(0);
    return traceDensity<false>(m,grid,span,target,unused);
}
inline float densityLength(LOCAL const Medium &m,READ float *grid,FogSpan span) {
    return griddedFog(m)?walkDensity(m,grid,span,-1):span.length;
}
inline FogSpan mediumSpan(LOCAL const Medium &m,Tables data,float3 o,float3 d,float start,float end) {
#ifdef __METAL_VERSION__
    if (convexFog)
#else
    if (data.distribution->hull.count)
#endif
        return hullSpan(data.distribution->hull,o,d,start,end);
    return fogSpan(m,o,d,start,end);
}
inline bool hasPair(LOCAL const Medium &second) {
#ifdef __METAL_VERSION__
    return pairedFog;
#else
    return second.bounded!=0;
#endif
}
inline FogSpan secondSpan(LOCAL const Medium &m,Tables data,float3 o,float3 d,float start,float end) {
    if (data.secondHull->count) return hullSpan(*data.secondHull,o,d,start,end);
    return fogSpan(m,o,d,start,end);
}
// Sample one of the original HG lobes at a mixed collision. The RGB
// likelihood correction applies to both direct and continuation techniques.
// This keeps the phase PDF used by MIS conditional on the very same lobe.
inline float lobeProbability(float x,float y) {
    return x==0?0.f:y==0?1.f:fmax(.0625f,fmin(.9375f,x/(x+y)));
}
inline void mixedLobe(LOCAL Medium &fog,LOCAL const Medium &second,float3 t,float3 a,float3 b,
                      uint key,uint depth,LOCAL float3 &weight) {
    float x=a.x+a.y+a.z,y=b.x+b.y+b.z;
    if (x+y==0) { weight=vec(0); return; }
    // Bound nonzero selection probabilities away from FP32 endpoints.
    float p=lobeProbability(x,y);
    bool other=dimension(key,14130+depth)>=p;
    float3 s=other?b:a;
    weight*=vec(fogAlbedo(s.x,t.x),fogAlbedo(s.y,t.y),fogAlbedo(s.z,t.z))/(other?1-p:p);
    if (other) fog.g=second.g;
}
inline float jointFlight(LOCAL Medium &fog,LOCAL const Medium &second,float distance,
                         uint key,uint depth,uint interval,LOCAL float3 &weight,LOCAL float3 &result) {
    float3 t=fogExtinction(fog)+fogExtinction(second);
    float3 a=fogScattering(fog),b=fogScattering(second);
    result+=weight*(fog.emission+second.emission)*vec(emissionLength(t.x,distance),
            emissionLength(t.y,distance),emissionLength(t.z,distance));
    float x=a.x+a.y+a.z,y=b.x+b.y+b.z;
    if (x+y==0) {
        weight*=beer(t,distance);
        return distance;
    }
    float step=freeFlight(Interior{t,vec(1),0},distance,dimension(key,fogChannel(interval)+depth),
                          dimension(key,fogDistance(interval)+depth),weight);
    if (step<distance) mixedLobe(fog,second,t,a,b,key,depth,weight);
    return step;
}
inline float mixedGridFlight(LOCAL Medium &fog,LOCAL const Medium &second,READ float *grid,FogSpan span,
                             uint key,uint depth,uint interval,LOCAL float3 &weight,LOCAL float3 &result) {
    float3 a=fogScattering(fog),b=fogScattering(second);
    bool scatter=a.x+a.y+a.z+b.x+b.y+b.z>0;
    float3 source=fog.emission+second.emission;
    bool emit=thermalFog(fog) || source.x+source.y+source.z>0;
    if (!scatter && !emit) {
        weight*=beer(fogExtinction(fog)*densityLength(fog,grid,span)+fogExtinction(second)*span.length,1);
        return span.length;
    }
    float pick=dimension(key,fogChannel(interval)+depth);
    GridMixture line={};
    line.channel=pick<1.f/3?0:pick<2.f/3?1:2;
    line.bank=fogExtinction(second);
    line.source=second.emission;
    line.emitting=emit;
    line.step=-1;
    line.target=scatter?-log(1-dimension(key,fogDistance(interval)+depth)):0;
    float3 glow=vec(0);
    traceCells<false,true>(fog,grid,span,-1,glow,line);
    if (emit || line.step<0) mixedSegment(line,fog,0,span.length,vec(0),glow);
    result+=weight*glow;
    if (!scatter) {
        weight*=beer(line.tau,1);
        return span.length;
    }
    bool hit=line.step>=0 && line.step<span.length;
    float3 t=line.rho*fogExtinction(fog)+line.bank;
    float3 mass=hit?beer(line.hitTau,1)*t:beer(line.tau,1);
    float total=mass.x+mass.y+mass.z;
    weight*=total>0?3*mass/total:vec(0);
    if (hit) mixedLobe(fog,second,t,line.rho*a,b,key,depth,weight);
    return hit?line.step:span.length;
}
inline bool twoFields(LOCAL const Medium &second) {
#ifdef __METAL_VERSION__
    return dualGrid;
#else
    return second.nx!=0;
#endif
}
// Two independent lattices share a geometric chord. Keep only their next
// faces. Sparse holes still advance the other cursor and can contain light.
struct FieldCursor { DensityAxis x,y,z; };
inline FieldCursor enterField(LOCAL const Medium &m,FogSpan span,float start,float limit) {
    float3 d=span.direction,p=span.origin+start*d;
    return {densityAxis(m.lower.x,m.upper.x,m.nx,p.x,d.x,limit),
            densityAxis(m.lower.y,m.upper.y,m.ny,p.y,d.y,limit),
            densityAxis(m.lower.z,m.upper.z,m.nz,p.z,d.z,limit)};
}
inline float fieldEnd(LOCAL const FieldCursor &c) {
    return fmin(c.x.next,fmin(c.y.next,c.z.next));
}
inline void stepField(LOCAL FieldCursor &c,float end,float limit) {
    if (end==c.x.next) advanceDensity(c.x,limit);
    if (end==c.y.next) advanceDensity(c.y,limit);
    if (end==c.z.next) advanceDensity(c.z,limit);
}
inline float fieldValue(LOCAL const FieldCursor &c,LOCAL const Medium &m,READ float *grid,
                        LOCAL float3 &heat) {
    uint x=uint(c.x.cell),y=uint(c.y.cell),z=uint(c.z.cell),stride=m.hotCells?4:1;
    uint i=stride*(x+m.nx*(y+m.ny*z));
    if (m.tiled) {
        float tile=grid[densityTile(m,x,y,z)];
        if (tile<=0) return 0;
        i=uint(tile)+stride*densityLane(x,y,z);
    }
    float rho=grid[i];
    if (m.hotCells) heat=vec(grid[i+1],grid[i+2],grid[i+3])*(m.hotCells==2?1.f:rho);
    return rho;
}
// A mixed collision samples one direction but evaluates both lobes. Keep
// RGB scattering fractions separate from the scalar directional PDF.
struct PhasePair {
    float3 a,b;
    float p,ga,gb;
};
inline Evaluation phaseValue(LOCAL const PhasePair &pair,float g,float cosine) {
    if (pair.p>0) {
        float pa=phaseHG(cosine,pair.ga),pb=phaseHG(cosine,pair.gb);
        return {pa*pair.a+pb*pair.b,pa*pair.p+pb*(1-pair.p)};
    }
    float phase=phaseHG(cosine,g);
    return {vec(phase),phase};
}
inline float dualFlight(LOCAL Medium &fog,LOCAL const Medium &second,READ float *grid,
                        FogSpan a,FogSpan b,float start,float limit,uint key,uint depth,uint interval,
                        LOCAL float3 &weight,LOCAL float3 &result,
                        LOCAL PhasePair &pair) {
    FieldCursor left=enterField(fog,a,start,limit),right=enterField(second,b,start,limit);
    float3 sa=fogScattering(fog),sb=fogScattering(second);
    bool scatter=sa.x+sa.y+sa.z+sb.x+sb.y+sb.z>0;
    float3 source=fog.emission+second.emission;
    GridMixture line={};
    line.emitting=fog.hotCells || second.hotCells || source.x+source.y+source.z>0;
    float pick=dimension(key,fogChannel(interval)+depth);
    line.channel=pick<1.f/3?0:pick<2.f/3?1:2;
    line.target=scatter?-log(1-dimension(key,fogDistance(interval)+depth)):0;
    line.step=-1;
    float rhoB=0;
    float3 glow=vec(0);
    // Each nonterminal step consumes at least one internal face, including
    // exact ties and zero-length entries on a negative-going ray.
    uint budget=fog.nx+fog.ny+fog.nz+second.nx+second.ny+second.nz;
    for (uint i=0;i<budget;++i) {
        float end=fmin(limit,fmin(fieldEnd(left),fieldEnd(right)));
        if (end>line.end) {
            float3 heatA=vec(0),heatB=vec(0);
            float x=fieldValue(left,fog,grid,heatA);
            float y=fieldValue(right,second,grid+second.gridOffset,heatB);
            line.bank=y*fogExtinction(second);
            line.source=y*second.emission;
            if (line.step<0) rhoB=y;
            mixedSegment(line,fog,x,end,heatA+heatB,glow);
            if (scatter && !line.emitting && line.step>=0) break;
        }
        if (end>=limit) break;
        stepField(left,end,limit);
        stepField(right,end,limit);
    }
    result+=weight*glow;
    if (!scatter) {
        weight*=beer(line.tau,1);
        return limit;
    }
    bool hit=line.step>=0 && line.step<limit;
    float3 t=line.rho*fogExtinction(fog)+rhoB*fogExtinction(second);
    float3 mass=hit?beer(line.hitTau,1)*t:beer(line.tau,1);
    float total=mass.x+mass.y+mass.z;
    weight*=total>0?3*mass/total:vec(0);
    if (hit) {
        float3 x=line.rho*sa,y=rhoB*sb;
        float p=lobeProbability(x.x+x.y+x.z,y.x+y.y+y.z);
        if (p>0 && p<1 && fog.g!=second.g) {
            pair.a=vec(fogAlbedo(x.x,t.x),fogAlbedo(x.y,t.y),fogAlbedo(x.z,t.z));
            pair.b=vec(fogAlbedo(y.x,t.x),fogAlbedo(y.y,t.y),fogAlbedo(y.z,t.z));
            pair.p=p;
            pair.ga=fog.g;
            pair.gb=second.g;
            if (dimension(key,14130+depth)>=p) fog.g=second.g;
        } else {
            // A single phase suffices even for spectrally distinct media
            // when their angular distributions are identical.
            float3 sum=x+y;
            weight*=vec(fogAlbedo(sum.x,t.x),fogAlbedo(sum.y,t.y),fogAlbedo(sum.z,t.z));
            if (p==0) fog.g=second.g;
        }
    }
    return hit?line.step:limit;
}
inline float singleFieldFlight(LOCAL const Medium &m,READ float *grid,FogSpan span,
                               uint key,uint depth,uint interval,LOCAL float3 &weight,LOCAL float3 &result) {
    float column;
    if (thermalFog(m)) {
        float3 glow=vec(0);
        column=traceDensity<true>(m,grid,span,-1,glow);
        result+=weight*glow;
    } else column=densityLength(m,grid,span);
    float flight=fogFlight(m,column,key,depth,weight,result,interval);
    return flight<column?walkDensity(m,grid,span,flight):span.length;
}
// Form a common nearby origin before clipping either member of a distant
// pair. Subtracting two world ray parameters can erase a thin exposed layer.
// Keep ordinary paths untouched when the pair spans much of the distance.
inline float pairAnchor(LOCAL const Medium &a,LOCAL const Medium &b,float3 o,float3 d,float end) {
    float3 da=a.upper-a.lower,db=b.upper-b.lower;
    float3 ca=rotatedFog(a)?float3(a.pivot.xyz):a.lower+.5f*da;
    float3 cb=rotatedFog(b)?float3(b.pivot.xyz):b.lower+.5f*db;
    float pa=dot(ca-o,d),pb=dot(cb-o,d);
    float nearT=fmin(pa,pb);
    float spread=fabs(pa-pb)+da.x+da.y+da.z+db.x+db.y+db.z;
    return nearT>8.f*spread && nearT-spread<end ? nearT : 0.f;
}
struct FogInterval { float start,length; uint bank; };
// Two convex chords have at most three occupied intervals. Keep the winning
// chord whole. Only a grid in slot zero can leave the winner in slot one.
inline float pairFlight(LOCAL Medium &fog,LOCAL const Medium &second,Tables data,
                        float3 o,float3 d,float start,float end,uint key,uint depth,
                        LOCAL float3 &weight,LOCAL float3 &result,
                        LOCAL PhasePair &pair) {
    FogSpan a=mediumSpan(fog,data,o,d,start,end),b=secondSpan(second,data,o,d,start,end);
    float ae=a.start+a.length,be=b.start+b.length;
    float lo=fmax(a.start,b.start),hi=fmin(ae,be);
    FogInterval first={a.start,a.length,0},last={b.start,b.length,1},middle={};
    if (fog.overlap && hi>lo && a.length>0 && b.length>0) {
        if (fog.overlap==FogAdd) {
            first={fmin(a.start,b.start),fabs(a.start-b.start),uint(b.start<a.start)};
            middle={lo,hi-lo,2};
            last={hi,fabs(ae-be),uint(be>ae)};
        } else if (fog.overlap==FogSecond) {
            first={a.start,fmax(0.f,b.start-a.start),0};
            middle={b.start,b.length,1};
            last={be,fmax(0.f,ae-be),0};
        } else {
            first={b.start,fmax(0.f,a.start-b.start),1};
            middle={a.start,a.length,0};
            last={ae,fmax(0.f,be-ae),1};
        }
    } else if (b.start<a.start) {
        first={b.start,b.length,1};
        last={a.start,a.length,0};
    }
    uint interval=0;
    for (uint i=0;i<3;++i) {
        FogInterval span=i==0?first:i==1?middle:last;
        if (span.length<=0) continue;
        float step;
        if (twoFields(second) && span.bank==2) {
            step=dualFlight(fog,second,data.density,a,b,span.start,span.length,key,depth,interval,weight,result,pair);
        } else if (twoFields(second) && span.bank==1) {
            FogSpan cells={span.start,span.length,b.origin,b.direction};
            step=singleFieldFlight(second,data.density+second.gridOffset,cells,key,depth,interval,weight,result);
        } else if (griddedFog(fog) && span.bank!=1) {
            FogSpan cells={span.start,span.length,a.origin,a.direction};
            if (span.bank==2)
                step=mixedGridFlight(fog,second,data.density,cells,key,depth,interval,weight,result);
            else step=singleFieldFlight(fog,data.density,cells,key,depth,interval,weight,result);
        } else if (span.bank==2)
            step=jointFlight(fog,second,span.length,key,depth,interval,weight,result);
        else
            step=fogFlight(span.bank?second:fog,span.length,key,depth,weight,result,interval);
        if (step<span.length) {
            // Retain the original extinction fields for shadow connections.
            if (span.bank==1) fog.g=second.g;
            fog.albedo=1;
            return span.start+step;
        }
        ++interval;
    }
    return end;
}
// Explicit light connections account for survival analytically. A local
// medium only contributes on the part of the shadow segment inside it.
inline float3 shadowBeer(LOCAL const Medium &fog,LOCAL const Medium &second,Tables data,
                         float3 sigma,float3 p,float3 l,float distance) {
    if (fog.bounded && hasPair(second)) {
        float base=pairAnchor(fog,second,p,l,distance);
        float3 localP=base>0?rayResidual(p,base,l):p;
        FogSpan a=mediumSpan(fog,data,localP,l,-base,distance-base);
        FogSpan b=secondSpan(second,data,localP,l,-base,distance-base);
        if (twoFields(second)) {
            // A static pair is canonicalised with a priority winner first.
            // Shadow attenuation needs only the two visible columns.
            READ float *other=data.density+second.gridOffset;
            float visible;
            if (fog.overlap==FogFirst && a.length>0 && b.length>0 &&
                fmin(a.start+a.length,b.start+b.length)>fmax(a.start,b.start)) {
                float ae=a.start+a.length;
                FogSpan left={b.start,fmax(0.f,a.start-b.start),b.origin,b.direction};
                FogSpan right={ae,fmax(0.f,b.start+b.length-ae),b.origin,b.direction};
                visible=densityLength(second,other,left)+densityLength(second,other,right);
            } else visible=densityLength(second,other,b);
            float column=densityLength(fog,data.density,a);
            return beer(sigma,distance)*beer(column*fogExtinction(fog)+visible*fogExtinction(second),1);
        }
        float visible=b.length;
        if (fog.overlap==FogFirst && a.length>0 && b.length>0) {
            float ae=a.start+a.length,be=b.start+b.length;
            if (fmin(ae,be)>fmax(a.start,b.start))
                visible=fmax(0.f,a.start-b.start)+fmax(0.f,be-ae);
        }
        float column;
        if (fog.overlap==FogSecond && b.length>0 && a.start<b.start+b.length && b.start<a.start+a.length) {
            float be=b.start+b.length;
            FogSpan left={a.start,fmax(0.f,b.start-a.start),a.origin,a.direction};
            FogSpan right={be,fmax(0.f,a.start+a.length-be),a.origin,a.direction};
            column=densityLength(fog,data.density,left)+densityLength(fog,data.density,right);
        } else column=densityLength(fog,data.density,a);
        return beer(sigma,distance)*beer(column*fogExtinction(fog)+visible*fogExtinction(second),1);
    }
    if (!fog.bounded || (!fog.extinction && !colouredFog(fog))) return beer(sigma+fog.extinction,distance);
    float lengthInFog=densityLength(fog,data.density,mediumSpan(fog,data,p,l,0,distance));
    if (colouredFog(fog)) return beer(sigma,distance)*beer(fogExtinction(fog),lengthInFog);
    return beer(sigma,distance)*exp(-fog.extinction*lengthInFog);
}
// Azimuth zero looks down -Z. Positive rotation moves the central
// meridian toward +X. Environment images start at the north pole (+Y).
inline SkyCell skyLookup(Tables data,float3 d) {
    uint width=data.distribution->skyWidth,height=data.distribution->skyHeight;
    float phi=(d.x==0 && d.z==0)?0.f:atan2(d.x,-d.z);
    float u=.5f+(phi-data.distribution->skyRotation)/(2*piM);
    float v=atan2(sqrt(d.x*d.x+d.z*d.z),d.y)/piM;
    uint x=uint((u-floor(u))*width),y=uint(v*height);
    return data.sky[(y<height?y:height-1)*width+(x<width?x:0)];
}
inline SkyCell skySample(Tables data,float pick,float a,float b,LOCAL float3 &direction) {
    uint width=data.distribution->skyWidth,lo=0,hi=width*data.distribution->skyHeight-1;
    while (lo<hi) {
        uint mid=(lo+hi)/2;
        if (pick<data.sky[mid].end) hi=mid;
        else lo=mid+1;
    }
    SkyCell cell=data.sky[lo];
    float phi=(2*((lo%width)+a)/width-1)*piM+data.distribution->skyRotation;
    float y=cell.low+b*(cell.high-cell.low);
    float r=sqrt(fmax(0.f,(1-y)*(1+y)));
    direction=vec(r*sin(phi),y,-r*cos(phi));
    return cell;
}
#ifdef MOTE_PBR
float3 layeredPath(WORLD,Tables,LOCAL const Settings &,uint,uint);
#endif
