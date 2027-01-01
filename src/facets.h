// A Smith microsurface walk for a single dielectric boundary. See DESIGN.md.
// All directions below use a local frame with +z facing the current medium.
// Heights are log cumulative probabilities. Transmission exchanges H and 1-H.
#ifdef __METAL_VERSION__
constant bool enableFacetWalk [[function_constant(16)]];
#endif
inline bool multipleGlass(Material m) {
#ifdef __METAL_VERSION__
    if (!enableFacetWalk) return false;
#endif
    return m.kind==Dielectric && m.alpha>0 && m.pad==1;
}

inline float otherHeight(float h) {
    if (h< -9.f) {
        float x=exp(h);
        return -x*(1+x*(.5f+x/3));
    }
    if (h>-.125f) return log(-h)+h*.5f+h*h*(1.f/24.f-h*h/2880.f);
    return log(1-exp(h));
}
inline float facetLambda(float z,float a2) {
    // Exact tangency stays at the same height. The finite upper bound
    // avoids an infinity times zero for a surface at the top of its side.
    z=fmax(fabs(z),1.e-20f);
    float q=a2*fmax(0.f,1-z*z);
    return q/(2*z*(sqrt(z*z+q)+z));
}

struct FacetVertex {
    float3 v;
    float alpha,eta,height;
};
// Density of leaving in l conditional on the prefix up to this collision.
// The local incident v may be below the horizon after an earlier bounce.
inline float facetDensity(FacetVertex f,float3 l) {
    bool through=l.z<0;
    float3 sum=f.v+(through?f.eta:1.f)*l;
    if (l.z==0 || dot(sum,sum)==0) return 0;
    float3 h=normalize(sum);
    if (h.z<0) h=-h;
    float c=dot(f.v,h),b=dot(l,h);
    if (c<=0 || (through?b>=0:b<=0)) return 0;
    float a2=f.alpha*f.alpha;
    float flat=f.v.x*f.v.x+f.v.y*f.v.y;
    float lengthV=sqrt(f.v.z*f.v.z+a2*flat);
    float projected=.5f*(f.v.z<0?a2*flat/(lengthV-f.v.z):lengthV+f.v.z);
    if (projected<=0) return 0;
    float width=h.x*h.x+h.y*h.y+a2*h.z*h.z;
    float density=a2/(piM*width*width*projected);
    float F=fresnel(c,f.eta);
    float height=f.height;
    if (through) {
        float den=c+f.eta*b;
        if (F>=1 || den==0) return 0;
        density*=c*(1-F)*f.eta*f.eta*(-b)/(den*den);
        height=otherHeight(height);
    } else density*=.25f*F;
    return density*exp(facetLambda(l.z,a2)*height);
}

// pdf=0 disables the query. A delta light has no continuation competitor.
struct FacetLight { float3 direction; float pdf; bool delta; };
inline float facetConnection(FacetVertex f,FacetLight light,bool inside,float ratio) {
    if (light.pdf<=0) return 0;
    float3 l=light.direction;
    if (inside) l.z=-l.z;
    float p=facetDensity(f,l);
    float mis=light.delta?1.f:powerWeight(light.pdf,fmax(1.e-12f,p));
    return p*mis/(light.direction.z<0?ratio*ratio:1.f);
}
struct FacetSample {
    Scatter next;
    float light,sky;
    uint order;
};
inline float3 facetFrame(float3 v,float3 x,float3 y,float3 n) {
    return vec(dot(x,v),dot(y,v),dot(n,v));
}
// Reserve disjoint blocks, independent of the length of previous walks.
// The first facet reuses the surface's usual two normal and Fresnel inputs.
enum : uint { FacetLimit=256 };
#ifdef __METAL_VERSION__
__attribute__((noinline))
#else
inline
#endif
FacetSample facetWalk(float3 n,float3 view,float alpha,float ratio,uint key,uint depth,
                      FacetLight light,FacetLight sky) {
    FacetSample out{};
    float3 x=tangentFor(n),y=cross(n,x);
    float3 d=-facetFrame(view,x,y,n);
    if (d.z>=0) { out.order=1; return out; } // Rejected shading normal.
    light.direction=facetFrame(light.direction,x,y,n);
    sky.direction=facetFrame(sky.direction,x,y,n);
    uint base=1048576u+depth*(4*FacetLimit+1);
    bool inside=false;
    float a2=alpha*alpha;
    float height=log(fmax(0x1p-25f,dimension(key,base)))/(1+facetLambda(d.z,a2));
    for (uint i=0;i<FacetLimit;++i) {
        uint dim=i?base+4*i+1:4+6*depth;
        float eta=inside?1/ratio:ratio;
        FacetVertex facet={-d,alpha,eta,height};
        out.light+=facetConnection(facet,light,inside,ratio);
        out.sky+=facetConnection(facet,sky,inside,ratio);

        // Visible GGX normals via a spherical cap. Avoid cancellation
        // when the stretched view points almost straight down.
        float3 sv=vec(-d.x*alpha,-d.y*alpha,-d.z);
        float3 s=normalize(sv);
        float cap=s.z<0?(s.x*s.x+s.y*s.y)/(1-s.z):1+s.z;
        float u=dimension(key,dim),phi=2*piM*dimension(key,dim+1);
        float q=cap*u,r=sqrt(q*(2-q));
        float3 raw=vec(s.x+r*cos(phi),s.y+r*sin(phi),cap*(1-u));
        float3 stretched=vec(raw.x*alpha,raw.y*alpha,raw.z);
        float3 h=normalize(stretched);
        float c=-dot(d,h);
        // s dot (s+t) = |s+t|^2 / 2 for unit s,t.
        if (c<.0005f) c=.5f*dot(raw,raw)*sqrt(dot(sv,sv)/dot(stretched,stretched));
        if (!(c>0 && c<=1.00001f && height<0)) return out;
        bool through=dimension(key,dim+2)>=fresnel(c,eta);
        if (!through) {
            d=normalize(d+2*c*h);
        } else {
            d=normalize(d+(c-sqrt(fmax(0.f,eta*eta-1+c*c)))*h);
            d.z=-d.z;
            inside=!inside;
            height=otherHeight(height);
        }
        float lambda=facetLambda(d.z,a2);
        float step=log(fmax(0x1p-25f,dimension(key,base+4*(i+1))));
        if (d.z>0 && step<=lambda*height) {
            float3 l=d;
            if (inside) l.z=-l.z;
            float3 outgoing=d;
            if (through) outgoing.z=-outgoing.z;
            float scale=inside?ratio*ratio:1.f;
            float3 direction=normalize(l.x*x+l.y*y+l.z*n);
            out.next={direction,vec(1/scale),fmax(1.e-12f,facetDensity(facet,outgoing)),scale};
            out.order=i+1;
            return out;
        }
        height=d.z>0?(lambda*height-step)/lambda:height+step/(1+lambda);
    }
    return out; // A zero order invalidates the pass, never publish a truncated walk.
}
