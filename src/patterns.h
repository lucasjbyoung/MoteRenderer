// Register zero is the implicit UV or a literal store. Material and device
// never interpret paths, source text or arbitrary code.
inline float bound(float x,float low,float high) { return fmin(high,fmax(low,x)); }
inline float3 bounded(float3 x,float low,float high) {
    return vec(bound(x.x,low,high),bound(x.y,low,high),bound(x.z,low,high));
}
inline float3 min3(float3 x,float3 y) { return vec(fmin(x.x,y.x),fmin(x.y,y.y),fmin(x.z,y.z)); }
inline float3 max3(float3 x,float3 y) { return vec(fmax(x.x,y.x),fmax(x.y,y.y),fmax(x.z,y.z)); }
inline float rcpOrZero(float x) { return fabs(x)<1.e-16f?0:1/x; }
inline float3 reciprocal3(float3 x) { return vec(rcpOrZero(x.x),rcpOrZero(x.y),rcpOrZero(x.z)); }
inline float3 floor3(float3 x) { return vec(floor(x.x),floor(x.y),floor(x.z)); }
inline float powerScalar(float x,float y) {
    if (x==0 && y<=0) return 0;
    return x<0 && y!=floor(y)?0:pow(x,y);
}
inline float3 rgbToHsv(float3 rgb) {
    float hi=fmax(rgb.x,fmax(rgb.y,rgb.z)),lo=fmin(rgb.x,fmin(rgb.y,rgb.z));
    float delta=hi-lo;
    if (delta<=0 || hi<=0) return vec(0,0,hi);
    float h=hi==rgb.x?(rgb.y-rgb.z)/delta:hi==rgb.y?2+(rgb.z-rgb.x)/delta:4+(rgb.x-rgb.y)/delta;
    return vec((h<0?h+6:h)/6,delta/hi,hi);
}
inline float3 hsvToRgb(float3 hsv) {
    float3 wheel=hsv.x+vec(0,2.f/3,1.f/3);
    float3 pure=bounded(magnitude3(6*(wheel-floor3(wheel))-3)-1,0,1);
    return hsv.z*(1+hsv.y*(pure-1));
}
inline float signedUnit(float x) { return float(x>0)-float(x<0); }
inline float logOrZero(float x) { return x>0?log(x):0; }
inline Footprint patternFootprint(Footprint fp,Instruction ins,LOCAL const float3 *regs,uint uv) {
    if (uv) fp.uv=bounded(regs[uv],-1.e6f,1.e6f);
    if (ins.d) {
        float3 du=regs[ins.d],dv=regs[ins.e];
        fp.dx=du*fp.dx.x+dv*fp.dx.y;
        fp.dy=du*fp.dy.x+dv*fp.dy.y;
    }
    return fp;
}
inline float3 localPosition(Tables data,Contact hit) {
    MeshRange mesh=data.meshes[data.objects[hit.object].mesh];
    if (mesh.shape) return vec(hit.u,hit.v,hit.w);
    uint first=mesh.index+3*hit.primitive;
    float3 a=data.positions[mesh.firstVertex+data.indices[first]];
    float3 b=data.positions[mesh.firstVertex+data.indices[first+1]];
    float3 c=data.positions[mesh.firstVertex+data.indices[first+2]];
    return a+hit.u*(b-a)+hit.v*(c-a);
}
template<bool atVertex>
inline float3 pattern(Tables data,Instruction ins,LOCAL const float3 *regs,LOCAL const SurfaceFrame &f,
                      float3 n,float3 position,Contact hit,float3 ray,float3 objectP) {
    float3 a=regs[ins.a],b=regs[ins.b],c=regs[ins.c];
    switch (ins.op) {
    case ViewDirection: return ray;
    case Rotate3: {
        float3 axis=safeUnit(c,vec(0,1,0));
        float angle=b.x*piM/180;
        float value=cos(angle);
        return value*a+sin(angle)*cross(a,axis)+(1-value)*dot(axis,a)*axis;
    }
    case ObjectP: return (atVertex?objectP:localPosition(data,hit));
    case Noise2D: case Noise3D: case Cell2D: case Cell3D:
    case Fractal2D: case Fractal3D: case Worley2D: case Worley3D: {
#ifdef __METAL_VERSION__
        if (!enableProceduralNoise) return vec(0);
#endif
        using namespace mote_noise;
        bool flat=ins.op==Noise2D || ins.op==Cell2D || ins.op==Fractal2D || ins.op==Worley2D;
        bool fractal=ins.op==Fractal2D || ins.op==Fractal3D;
        bool perlin=ins.op==Noise2D || ins.op==Noise3D;
        uint coord=fractal?ins.e:perlin?ins.c:ins.a;
        // Cell noise only floors one position. Allow the consecutive integer
        // range of float for MaterialX IDs and seeds. Fractals need headroom
        // for seven more octave steps at maximum lacunarity.
        bool cell=ins.op==Cell2D || ins.op==Cell3D;
        float limit=cell?16777216.f:1.e4f;
        auto p=bounded(coord?regs[coord]:flat?f.fp.uv:(atVertex?objectP:localPosition(data,hit)),-limit,limit);
        mote_noise::vec2 uv(p.x,p.y);
        auto xyz=toBSDF(p);
        if (fractal) {
            int octaves=int(ins.extra);
            float frequency=bound(c.x,0,4),decay=bound(regs[ins.d].x,0,1);
            if (ins.value.x==1)
                return a*vec(flat?mx_fractal2d_noise_float(uv,octaves,frequency,decay)
                                 :mx_fractal3d_noise_float(xyz,octaves,frequency,decay));
            return a*fromBSDF(flat?mx_fractal2d_noise_vec3(uv,octaves,frequency,decay)
                                 :mx_fractal3d_noise_vec3(xyz,octaves,frequency,decay));
        }
        if (perlin) {
            if (ins.value.x==1) return a*vec(flat?mx_perlin_noise_float(uv):mx_perlin_noise_float(xyz))+b;
            return a*fromBSDF(flat?mx_perlin_noise_vec3(uv):mx_perlin_noise_vec3(xyz))+b;
        }
        if (cell)
            return vec(flat?mx_cell_noise_float(uv):mx_cell_noise_float(xyz));
        float jitter=bound(b.x,0,1);
        return vec(flat?mx_worley_noise_float(uv,jitter,int(ins.extra),0)
                       :mx_worley_noise_float(xyz,jitter,int(ins.extra),0));
    }
    case WorldP: return position;
    case WorldN: return n;
    case WorldT: return f.t;
    case WorldB: return f.b;
    case Literal: return ins.value;
    case Coordinates: return f.fp.uv;
    case Image: return lookup(data,ins.extra,patternFootprint(f.fp,ins,regs,ins.b));
    case Height: {
        auto fp=patternFootprint(f.fp,ins,regs,ins.a);
        auto tex=data.images[ins.extra-1];
        float3 u=vec(1.f/tex.width,0,0),v=vec(0,1.f/tex.height,0);
        auto q=fp; q.uv=fp.uv-u;
        float x=lookup(data,ins.extra,q).x;
        q.uv=fp.uv+u; x-=lookup(data,ins.extra,q).x;
        q.uv=fp.uv-v; float y=lookup(data,ins.extra,q).x;
        q.uv=fp.uv+v; y-=lookup(data,ins.extra,q).x;
        return .5f+.5f*normalize(vec(b.x*x,b.x*y,2));
    }
    case Extract: return vec(a[ins.extra]);
    case Combine: return vec(a.x,b.x,c.x);
    case NormalMap: {
        float3 v=2*a-1;
        return safeUnit(v.z*n+b.x*v.x*f.t+b.y*v.y*f.b,n);
    }
    case Invert: return b-a;
    case Add: return a+b;
    case Subtract: return a-b;
    case Multiply: return a*b;
    case Divide: return a*reciprocal3(b);
    case Mix: return a+c*(b-a);
    case Clamp: return min3(c,max3(a,b));
    case Gamma: b=reciprocal3(b); a=max3(a,vec(0)); // fall through
    case Power: return vec(powerScalar(a.x,b.x),powerScalar(a.y,b.y),powerScalar(a.z,b.z));
    case Minimum: return min3(a,b);
    case Maximum: return max3(a,b);
    case Absolute: return magnitude3(a);
    case DotProduct: return vec(dot(a,b));
    case Normalize: return safeUnit(a,vec(0));
    case CrossProduct: return cross(a,b);
    case Magnitude: return vec(length(a));
    case Convert: return a;
    case Ramp: {
        auto uv=bounded(ins.e?regs[ins.e]:f.fp.uv,0,1);
        return uv.y*(a+uv.x*(b-a))+(1-uv.y)*(c+uv.x*(regs[ins.d]-c));
    }
    case Remap: return regs[ins.d]+(a-b)*reciprocal3(c-b)*(regs[ins.e]-regs[ins.d]);
    case Contrast: return (a-c)*b+c;
    case Sine: return vec(sin(a.x),sin(a.y),sin(a.z));
    case Cosine: return vec(cos(a.x),cos(a.y),cos(a.z));
    case FloorOp: return floor3(a);
    case Fraction: return a-floor3(a);
    case SquareRoot: return vec(sqrt(fmax(a.x,0.f)),sqrt(fmax(a.y,0.f)),sqrt(fmax(a.z,0.f)));
    case Modulo: return a-b*floor3(a*reciprocal3(b));
    case Smooth: {
        float3 t=bounded((a-b)*reciprocal3(c-b),0,1);
        return t*t*(3-2*t);
    }
    case StepOp: return vec(float(a.x>=b.x),float(a.y>=b.y),float(a.z>=b.z));
    case Pair: return vec(a.x,b.x,0);
    case Ceiling: return -floor3(-a);
    case RoundOp: return vec(round(a.x),round(a.y),round(a.z));
    case TanOp: return vec(tan(a.x),tan(a.y),tan(a.z));
    case AsinOp: a=bounded(a,-1,1); return vec(asin(a.x),asin(a.y),asin(a.z));
    case AcosOp: a=bounded(a,-1,1); return vec(acos(a.x),acos(a.y),acos(a.z));
    case Atan2Op: return vec(atan2(a.x,b.x),atan2(a.y,b.y),atan2(a.z,b.z));
    case LogOp: return vec(logOrZero(a.x),logOrZero(a.y),logOrZero(a.z));
    case ExpOp: return vec(exp(a.x),exp(a.y),exp(a.z));
    case SignOp: return vec(signedUnit(a.x),signedUnit(a.y),signedUnit(a.z));
    case IfGreater: return a.x>b.x?c:regs[ins.d];
    case IfGreaterEqual: return a.x>=b.x?c:regs[ins.d];
    case IfEqual: return a.x==b.x?c:regs[ins.d];
    case RampX: return a+bound((ins.c?c:f.fp.uv).x,0,1)*(b-a);
    case RampY: return b+bound((ins.c?c:f.fp.uv).y,0,1)*(a-b);
    case Luma: return vec(dot(a,b));
    case RGBtoHSV: return rgbToHsv(a);
    case HSVtoRGB: return hsvToRgb(a);
    case InsideMask: return a*b;
    case OutsideMask: return a*(1-b);
    case BlendScreen: return b+c*a*(1-b);
    case BlendDifference: return b+c*(magnitude3(a-b)-b);
    case Rotate: {
        float r=-b.x*piM/180; // MaterialX positive rotation is clockwise in UV space.
        return vec(a.x*cos(r)-a.y*sin(r),a.y*cos(r)+a.x*sin(r),0);
    }
    default: return vec(0);
    }
}
struct Axes { float3 geometry_normal,geometry_coat_normal,geometry_tangent,geometry_coat_tangent; };
inline OpenPBR_Basis makeFrame(float3 n,float3 t,float3 bit,float3 gn) {
    n=safeUnit(n,gn);
    if (dot(n,gn)<=0) n=gn;
    t=safeUnit(t-dot(t,n)*n,tangentFor(n));
    float3 b=cross(n,t);
    return {toBSDF(t),toBSDF(dot(b,bit)<0?-b:b),toBSDF(n)};
}
inline float3 patternValue(Instruction ins,float3 value) {
    auto v=bounded(value,-1.e12f,1.e12f);
    if (ins.op!=Literal) {
        if (ins.value.x==1) v=vec(v.x);
        else if (ins.value.x==2) v.z=0;
    }
    return v;
}
// Only the dependency slice feeding displacement runs at vertex frequency.
// A vertex has no ray footprint, view vector or intersection.
inline float3 detailOffset(Tables data,DetailPoint p) {
    SurfaceFrame frame{};
    frame.fp.uv=p.uv;
    frame.t=p.t;
    frame.b=p.b;
    float3 regs[64];
    regs[0]=vec(0);
    uint count=data.program[0].a;
    for (uint i=1;i<=count;++i) {
        Instruction ins=data.program[i];
        if (ins.op==Store) {
            float3 v=regs[ins.a];
            return regs[ins.b].x*(ins.extra?v.x*p.t+v.y*p.b+v.z*p.n:v.x*p.n);
        }
        regs[ins.result]=patternValue(ins,pattern<true>(data,ins,regs,frame,p.n,p.position,Contact{},vec(0),p.objectP));
    }
    return vec(0);
}
inline OpenPBR_ResolvedInputs resolveSurface(Tables data,Material m,Contact hit,float3 position,float3 gn,float3 ray,
                                            LOCAL const Settings &s,uint depth,LOCAL const RaySpread &spread) {
    auto inputs=openpbr_make_default_resolved_inputs();
    SurfaceFrame frame{};
    SurfaceSlot slot=data.slots[hit.object];
    float3 n=gn;
    if (slot.flags) n=surfaceFrame(data,slot,hit,gn,ray,s,depth,m,frame,spread);
    else { frame.t=tangentFor(n); frame.b=cross(n,frame.t); }
    Axes axes{n,n,frame.t,frame.t};
    float3 regs[64];
    regs[0]=vec(0);
    uint count=data.program[m.pad].a;
    for (uint i=1;i<=count;++i) {
        Instruction ins=data.program[m.pad+i];
        if (ins.op!=Store) {
            regs[ins.result]=patternValue(ins,pattern<false>(data,ins,regs,frame,n,position,hit,ray,vec(0)));
            continue;
        }
        float3 v=ins.a?regs[ins.a]:ins.value;
        switch (ins.extra) {
#define PBR_FLOAT(name,initial,lo,hi,doc) case Socket_##name: inputs.name=bound(v.x,float(lo),float(hi)); break;
#define PBR_COLOR(name,r,g,b,doc) case Socket_##name: inputs.name=toBSDF(bounded(v,0,1)); break;
#define PBR_AXIS(name,doc) case Socket_##name: axes.name=v; break;
#define PBR_BOOL(name,doc) case Socket_##name: inputs.name=bool(v.x); break;
#include "pbr_fields.def"
#undef PBR_COLOR
#undef PBR_FLOAT
#undef PBR_AXIS
#undef PBR_BOOL
        }
    }
    inputs.geometry_basis=makeFrame(axes.geometry_normal,axes.geometry_tangent,frame.b,gn);
    inputs.geometry_coat_basis=makeFrame(axes.geometry_coat_normal,axes.geometry_coat_tangent,frame.b,gn);
    return inputs;
}
