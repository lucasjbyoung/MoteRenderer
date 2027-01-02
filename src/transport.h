// All directions point away from the interface. n faces the incident side.
// eta = transmitted IOR / incident IOR. Values include the outgoing cosine.
enum Surface : uint { Diffuse, Conductor, Dielectric, Hair, OpenPBR };
struct Material {
    float3 color;
    float alpha,ior; // GGX alpha or longitudinal hair roughness
    uint kind,pad; // OpenPBR program offset or dielectric scattering mode (0 single, 1 multiple, 2 nested)
    float3 absorption={}; // RGB inverse metres in glass or a fibre
    float3 emission={};   // two-sided RGB radiance on diffuse meshes
    float azimuthal=0,tilt=0,melanin=0,redness=0; // Hair only. Tilt is in degrees.
};
struct Evaluation { float3 value; float pdf; };
struct Scatter { float3 direction,weight; float pdf,etaScale; };
// Rectangles retain their original four fields. For a point, emission is
// radiant intensity and size is sphere radius. For a sun, center points
// towards the source, emission is normal irradiance and size is angular diameter.
enum EmitterKind : uint { RectangleEmitter, PointEmitter, SunEmitter };
struct AreaLight {
    float3 center,u,v,emission;
    uint kind=RectangleEmitter;
    float size=0;
};
// Exact 24-bit selection intervals shared by traversal and explicit sampling.
struct SkyCell { float3 value; float end,pdf,high,low; };
// Slot 10 also carries immutable glass boundaries. Faces are outward
// half-spaces relative to the instance origin. A zero face count means
// an analytic sphere. Parent links are one-based table indices, zero for air.
enum : uint { GlassLimit=8, GlassFaceLimit=128 };
struct GlassShell {
    uint object,material,parent,first,faces;
    float x,y,z,radius;
};
struct GlassPlane { float x,y,z,w; };
// One generated object. The local origin lies on the free surface.
// Bounds in metres include instance scale. Zero object means no vessel.
struct VesselBounds {
    uint object;
    float x,z,innerX,innerZ,bottom,floor,lip;
};
enum : uint { FreeSurface=26,WetWall=28,VesselFaces=38 };
struct GlassLayers {
    VesselBounds vessel;
    uint count,primary;
    GlassShell shells[GlassLimit];
    GlassPlane planes[GlassFaceLimit];
};
inline uint glassAt(
#ifdef __METAL_VERSION__
    constant
#endif
    const GlassLayers &layers,float3 origin) {
    if (layers.vessel.object) {
        VesselBounds b=layers.vessel;
        float x=fabs(origin.x),z=fabs(origin.z);
        if (x>=b.x || z>=b.z || origin.y<=b.bottom || origin.y>=b.lip) return 0;
        if (x<b.innerX && z<b.innerZ && origin.y>b.floor) return origin.y<0 ? 2u : 0u;
        return 1;
    }
    // Children precede their parents. Strictly separated shells cannot
    // both contain a point unless one is an ancestor of the other.
    for (uint i=0;i<layers.count;++i) {
        GlassShell shell=layers.shells[i];
        float3 delta=origin-vec(shell.x,shell.y,shell.z);
        if (!shell.faces) {
            if (dot(delta,delta)<shell.radius*shell.radius) return i+1;
            continue;
        }
        bool inside=true;
        for (uint j=0;j<shell.faces;++j) {
            GlassPlane p=layers.planes[shell.first+j];
            if (dot(delta,vec(p.x,p.y,p.z))>=p.w) { inside=false; break; }
        }
        if (inside) return i+1;
    }
    return 0;
}
// A fog boundary is invisible to surface traversal. Its normals are in
// world axes, offsets relative to the centre to preserve translated detail.
enum : uint { FogFaceLimit=64 };
struct FogHull {
    uint count;
    float x,y,z;
    GlassPlane planes[FogFaceLimit];
};
struct LightDistribution {
    uint count;
    float end[64],probability[64];
    uint skyWidth,skyHeight,sampleSky;
    float skyRotation;
    uint splitVisibility,hasSun;
    GlassLayers layers;
    FogHull hull;
};
static_assert(sizeof(GlassLayers)==2376 && sizeof(FogHull)==1040 && sizeof(LightDistribution)==3956 && sizeof(SkyCell)==32);
struct Camera { float3 eye,forward,right,up; float radius,focus,shiftX,shiftY; float nearClip=0,farClip=0;
    uint reconstruction=0;
    float support=0; // pixel radius, zero selects the kernel default
};

// Importance sample normalized nonnegative pixel filters. Camera picks are
// evaluated separately and never use these displacements.
inline float tentCoordinate(float u) {
    return u<.5f?sqrt(2*u)-1:1-sqrt(2-2*u);
}
inline void reconstruct(LOCAL const Camera &c,LOCAL float &u,LOCAL float &v) {
    if (c.reconstruction==0 && c.support==0) return;
    if (c.reconstruction==0) {
        u=.5f+c.support*(2*u-1);
        v=.5f+c.support*(2*v-1);
    } else if (c.reconstruction==1) {
        float r=c.support>0?c.support:1;
        u=.5f+r*tentCoordinate(u);
        v=.5f+r*tentCoordinate(v);
    } else {
        // Circular Gaussian truncated at three sigma. Invert its radial CDF.
        float r=(c.support>0?c.support:1.5f)*sqrt(-2*log(1-u*.98889100346f))/3;
        float phi=2*piM*v;
        u=.5f+r*cos(phi);
        v=.5f+r*sin(phi);
    }
}
enum FogOverlap : uint { FogSeparate, FogAdd, FogFirst, FogSecond };
inline uint swappedOverlap(uint rule) {
    return rule==FogFirst?FogSecond:rule==FogSecond?FogFirst:rule;
}
struct Medium {
    float extinction,albedo,g;
    uint bounded;
    float3 lower,upper;
    // Additional per-metre coefficients for bounded fog. Emission is
    // linear radiance per metre, independent of the interaction rate.
    float3 absorption={},scattering={},emission={};
    uint nx=0,ny=0,nz=0; // Zero for uniform density. X varies fastest.
    uint tiled=0; // Runtime layout in the former padding. 0 dense, 1 sparse, 2 all empty.
    // A turned field uses centred local bounds. Otherwise keep the original
    // world-space slab arithmetic, including for explicit identity rotations.
    float4 pivot={}; // xyz world centre, w nonzero for an active inverse.
    float3 axisX={},axisY={},axisZ={}; // Local axes expressed in world space.
    // Interleaved density and thermal RGB. 1 integrates RGB per unit
    // density column, 2 per physical metre. Both use the same stride.
    uint hotCells=0;
    uint overlap=FogSeparate; // Pair policy in the first record.
    uint gridOffset=0; // Second field's word offset in the shared density buffer.
};
static_assert(sizeof(Medium)==192);
inline bool thermalFog(LOCAL const Medium &m) {
#ifdef __METAL_VERSION__
    return dualGrid ? m.hotCells!=0 : thermalGrid;
#else
    return m.hotCells!=0;
#endif
}
inline bool rotatedFog(LOCAL const Medium &m) {
#ifdef __METAL_VERSION__
    return pairedFog ? m.pivot.w!=0 : rotatedDensity;
#else
    return m.pivot.w!=0;
#endif
}
inline float3 fogVector(LOCAL const Medium &m,float3 v) {
    return vec(dot(m.axisX,v),dot(m.axisY,v),dot(m.axisZ,v));
}
inline float3 fogPoint(LOCAL const Medium &m,float3 p) {
    return rotatedFog(m) ? fogVector(m,p-m.pivot.xyz) : p;
}
inline bool tiledFog(LOCAL const Medium &fog) {
#ifdef __METAL_VERSION__
    return dualGrid ? fog.tiled!=0 : sparseDensity;
#else
    return fog.tiled!=0;
#endif
}
inline uint densityTile(LOCAL const Medium &m,uint x,uint y,uint z) {
    return (x>>2)+((m.nx+3)>>2)*((y>>2)+((m.ny+3)>>2)*(z>>2));
}
inline uint densityLane(uint x,uint y,uint z) {
    return (x&3)+4*((y&3)+4*(z&3));
}
inline bool griddedFog(LOCAL const Medium &fog) {
#ifdef __METAL_VERSION__
    return densityGrid;
#else
    return fog.nx!=0;
#endif
}
inline bool colouredFog(LOCAL const Medium &fog) {
#ifdef __METAL_VERSION__
    return rgbFog;
#else
    return thermalFog(fog) || simd_reduce_max(fog.absorption)>0 || simd_reduce_max(fog.scattering)>0 || simd_reduce_max(fog.emission)>0;
#endif
}
inline float3 fogExtinction(LOCAL const Medium &fog) {
    return fog.absorption+fog.scattering+fog.extinction;
}
inline float3 fogScattering(LOCAL const Medium &fog) {
    return fog.scattering+fog.extinction*fog.albedo;
}

// Clip in box coordinates. Rotation preserves distance, so never normalise
// the transformed direction or rescale the ray parameter. Parallel rays
// use a half-open interval and never form a reciprocal of signed zero.
struct FogSpan { float start,length; float3 origin={},direction={}; };
inline FogSpan fogSpan(LOCAL const Medium &m,float3 o,float3 d,float start,float end) {
    if (rotatedFog(m)) {
        o=fogPoint(m,o);
        d=fogVector(m,d);
    }
    for (uint k=0;k<3;++k) {
        if (d[k]==0) {
            if (o[k]<m.lower[k] || o[k]>=m.upper[k]) return {};
        } else {
            float a=(m.lower[k]-o[k])/d[k],b=(m.upper[k]-o[k])/d[k];
            start=fmax(start,fmin(a,b));
            end=fmin(end,fmax(a,b));
        }
    }
    return {start,fmax(0.f,end-start),o,d};
}
// Clip the actual segment, including a primary near plane or a finite light.
// Keep the ray parameter in metres. An exactly coplanar ray has no interior.
// Do not snap small nonzero slopes to parallel, even on grazing paths.
inline FogSpan hullSpan(
#ifdef __METAL_VERSION__
    constant
#endif
    const FogHull &h,float3 o,float3 d,float start,float end) {
    if (!h.count || end<=start) return {};
    o-=vec(h.x,h.y,h.z);
    for (uint i=0;i<h.count;++i) {
        GlassPlane p=h.planes[i];
        float3 n=vec(p.x,p.y,p.z);
        float slope=dot(n,d),gap=p.w-dot(n,o);
        if (slope==0) {
            if (gap<=0) return {};
        } else {
            float t=gap/slope;
            if (slope<0) start=fmax(start,t);
            else end=fmin(end,t);
            if (end<=start) return {};
        }
    }
    return {start,end-start};
}
// A zero ceiling leaves the default fixed-budget pipeline untouched.
// With a nonzero ceiling and zero noise, measure all samples without adaptation.
struct SamplingPolicy { uint ceiling,minimum,pilot,noise; };
// Small jobs get no measured benefit from an extra Metal dispatch.
// Keep the host and shader decision identical, including the pilot bypass.
inline bool compactPolicy(SamplingPolicy p,uint w,uint h) {
    return p.noise && p.ceiling>p.minimum && w*h>=512u*512u;
}
struct Moment { uint count,target; float mean,m2; };
static_assert(sizeof(SamplingPolicy)==16 && sizeof(Moment)==16);
struct Settings {
    Camera camera;
    uint width,height,seed,depth,roulette,first,count,independent;
    Medium medium;
    // width and height are the full projection. Zero extent selects all of it.
    uint originX=0,originY=0,windowWidth=0,windowHeight=0;
    Medium second={}; // Bounded only for a pair of uniform regions.
};
inline uint filmWidth(LOCAL const Settings &s) { return s.windowWidth?s.windowWidth:s.width; }
inline uint filmHeight(LOCAL const Settings &s) { return s.windowHeight?s.windowHeight:s.height; }
inline uint filmIndex(LOCAL const Settings &s,uint i) {
    if (!s.windowWidth) return i;
    return (s.originY+i/s.windowWidth)*s.width+s.originX+i%s.windowWidth;
}
static_assert(sizeof(Material)==80 && sizeof(Camera)==96 && sizeof(Settings)==528 && sizeof(AreaLight)==80);

// Uniform pupil, constant exposure. Focus is measured along the optical axis.
struct CameraRay { float3 o,d; };
inline CameraRay primary(Camera c,float x,float y,float u,float v) {
    float3 center=c.forward+(x+c.shiftX)*c.right+(y+c.shiftY)*c.up;
    if (c.radius==0) return {c.eye,normalize(center)};
    float phi=2*piM*v;
    float3 shift=c.radius*sqrt(u)*(cos(phi)*normalize(c.right)+sin(phi)*normalize(c.up));
    return {c.eye+shift,normalize(c.focus*center-shift)};
}

inline uint scramble(uint x) {
    x^=x>>16; x*=0x7feb352du; x^=x>>15; x*=0x846ca68bu; return x^(x>>16);
}
inline float dimension(uint key,uint k) {
    return float(scramble(key+k*0x9e3779b9u)>>8)*0x1p-24f;
}
// First five columns of the base-two Sobol net. Each dimension has
// an independent prefix scramble. Lower 19 bits jitter inside the cell.
inline float stratified(uint blockKey,uint sampleId,uint dim,uint jitterKey) {
    uint cell=0;
    if (dim==453) {
        // Third coordinate for the first light choice. Polynomial x²+x+1,
        // initial numerators 1,3. v[j] = v[j-1] XOR v[j-2] XOR (v[j-2]>>2).
        cell=(sampleId&1?16u:0u)^(sampleId&2?24u:0u)^(sampleId&4?12u:0u)^
             (sampleId&8?18u:0u)^(sampleId&16?29u:0u);
    } else {
        uint column=16;
        for (uint b=0;b<5;++b) {
            if (sampleId & (1u<<b)) cell^=column;
            column=(dim&1u)?column^(column>>1):column>>1;
        }
    }
    uint salt=scramble(blockKey+dim*0x9e3779b9u);
    uint prefix=1;
    for (int b=4;b>=0;--b) {
        uint flip=(salt>>prefix)&1u;
        prefix=prefix*2+(((cell>>b)&1u)^flip);
    }
    uint bits=((prefix&31u)<<19)|(scramble(jitterKey+dim*0x9e3779b9u)>>13);
    return float(bits)*0x1p-24f;
}
inline float powerWeight(float a,float b) {
    if (a<=0) return 0;
    float r=b/a;
    return 1/(1+r*r);
}
inline float fresnel(float c,float eta) {
    float t2=eta*eta-(1-c*c);
    if (t2<=0) return 1;
    float t=sqrt(t2);
    float rs=(c-t)/(c+t),rp=(eta*eta*c-t)/(eta*eta*c+t);
    return 0.5f*(rs*rs+rp*rp);
}
inline float3 tangentFor(float3 n) {
    return normalize(cross(n,fabs(n.y)<0.9f?vec(0,1,0):vec(1,0,0)));
}
inline float3 azimuth(float3 n,float phase) {
    float3 t=tangentFor(n);
    return t*cos(phase)+cross(n,t)*sin(phase);
}
// Homogeneous grey extinction. Propagation directions, positive g is forward.
inline float phaseHG(float c,float g) {
    float den=1+g*g-2*g*fmin(1.f,fmax(-1.f,c));
    return (1-g*g)/(4*piM*den*sqrt(den));
}
inline float phaseCosine(float u,float g) {
    // Expanded inverse CDF removes the removable singularity at g = 0.
    float z=2*u-1,h=1+g*z;
    float num=2*z+g*(3+z*z+g*(2*z+g*(z*z-1)));
    return fmin(1.f,fmax(-1.f,num/(2*h*h)));
}
inline Scatter phaseSample(float3 d,float g,float u,float v) {
    float c=phaseCosine(u,g);
    float3 l=c*d+sqrt(fmax(0.f,1-c*c))*azimuth(d,2*piM*v);
    return {normalize(l),vec(1),phaseHG(c,g),1};
}
// Sample the spherical cap reflected by the stretched hemisphere.
inline float3 visibleNormal(float3 n,float3 v,float alpha,float x,float y) {
    float3 stretched=normalize(alpha*v+(1-alpha)*dot(n,v)*n);
    float z=1-x*(1+dot(n,stretched));
    float3 sum=stretched+z*n+sqrt(fmax(0.f,1-z*z))*azimuth(n,2*piM*y);
    return normalize(alpha*sum+(1-alpha)*dot(n,sum)*n);
}
inline Evaluation evaluate(Material m,float3 n,float3 v,float3 l,float eta) {
    float nv=dot(n,v),nl=dot(n,l);
    Evaluation zero={vec(0),0};
    if (nv<=0 || nl==0) return zero;
    if (m.kind==Diffuse) {
        float p=fmax(0.f,nl)/piM;
        return {m.color*p,p};
    }
    bool transmit=nl<0;
    if (m.alpha==0 || (transmit && m.kind!=Dielectric)) return zero;
    float3 h=normalize(v+(transmit?eta:1.f)*l);
    float nh=dot(n,h);
    if (nh<0) { h=-h; nh=-nh; }
    float vh=dot(v,h),lh=dot(l,h);
    if (vh<=0 || (transmit?lh>=0:lh<=0)) return zero;
    float a2=m.alpha*m.alpha;
    float denom=fmax(0.f,1-nh*nh)+a2*nh*nh;
    float normalPdf=a2*smith(nv,a2)*vh/(piM*denom*denom*nv);
    float exitMask=smith(fabs(nl),a2);
    if (m.kind==Conductor) {
        float u=fmax(0.f,1-vh),p=normalPdf/(4*vh);
        float3 F=m.color+(1-m.color)*(u*u*u*u*u);
        return {F*(exitMask*p),p};
    }
    float F=fresnel(vh,eta);
    if (!transmit) {
        float p=normalPdf*F/(4*vh);
        return {vec(exitMask*p),p};
    }
    float den=vh+eta*lh;
    if (F>=1 || den==0) return zero;
    float p=normalPdf*(1-F)*eta*eta*(-lh)/(den*den);
    return {vec(exitMask*p/(eta*eta)),p};
}
inline Scatter scatter(Material m,float3 n,float3 v,float eta,float x,float y,float branch) {
    Scatter reject={vec(0),vec(0),0,1};
    if (dot(n,v)<=0) return reject;
    if (m.kind==Diffuse) {
        float3 l=sqrt(1-x)*n+sqrt(x)*azimuth(n,2*piM*y);
        return {l,m.color,fmax(0.f,dot(n,l))/piM,1};
    }
    // No optical discontinuity at a matched index. Avoid a spurious
    // grazing reflection and cancellation in Snell's square root.
    if (m.kind==Dielectric && m.alpha==0 && eta==1) return {-v,vec(1),0,1};
    float3 h=m.alpha==0?n:visibleNormal(n,v,m.alpha,x,y);
    float c=dot(v,h);
    if (c<=0) return reject;
    bool through=m.kind==Dielectric && branch>=fresnel(c,eta);
    float3 l=through?(-v+(c-sqrt(fmax(0.f,eta*eta-1+c*c)))*h)/eta:2*c*h-v;
    l=normalize(l);
    if (through?dot(n,l)>=0:dot(n,l)<=0) return reject;
    float scale=through?eta*eta:1.f;
    if (m.alpha==0) return {l,vec(1/scale),0,scale}; // ideal glass, discrete mass
    Evaluation e=evaluate(m,n,v,l,eta);
    if (e.pdf<=0) return reject;
    return {l,e.value/e.pdf,e.pdf,scale};
}
inline float areaPdf(AreaLight light,float3 delta) {
    float3 area=4*cross(light.u,light.v);
    float dist2=dot(delta,delta),proj=-dot(area,delta);
    return proj>0?dist2*sqrt(dist2)/proj:0.f;
}
// Stable solid angle for a small cap. Subtracting cos(theta) from one
// directly loses narrow sun disks and distant spherical lights in FP32.
inline float capHeight(float sin2) { return sin2/(1+sqrt(fmax(0.f,1-sin2))); }
inline float3 capDirection(float3 axis,float height,float u,float w) {
    float z=u*height;
    return normalize(axis*(1-z)+sqrt(z*(2-z))*azimuth(axis,2*piM*w));
}
inline float emitterHit(AreaLight light,float3 o,float3 d) {
    if (light.kind!=RectangleEmitter) {
        if (light.kind!=PointEmitter || light.size==0) return -1;
        float3 delta=light.center-o;
        float b=dot(delta,d),r2=light.size*light.size;
        float disc=r2-length_squared(delta-b*d);
        if (disc<0 || b<=0) return -1;
        // Outside-facing sphere. Only its near, emitting face is visible.
        return (dot(delta,delta)-r2)/(b+sqrt(disc));
    }
    float3 n=cross(light.u,light.v);
    float den=dot(n,d);
    if (den==0) return -1;
    float t=dot(n,light.center-o)/den;
    float3 p=o+t*d-light.center;
    if (fabs(dot(light.u,p))>dot(light.u,light.u) || fabs(dot(light.v,p))>dot(light.v,light.v)) return -1;
    return t;
}
