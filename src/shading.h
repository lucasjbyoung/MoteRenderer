// Shared C++ and Metal. UV origin at the lower left, integer UDIM cells.
inline float3 texel(Tables data,TextureInfo tex,int col,int row,uint level,int x,int y,int w,int h) {
    uint entry=tex.start+level;
    if (tex.address==Udim) {
        int u=col+(x<0?-1:x>=w?1:0),v=row+(y<0?-1:y>=h?1:0);
        if (u>=0 && u<10 && v>=0 && u+10*v<999) {
            uint adjacent=entry+uint(u+10*v)*tex.levels;
            if (data.offsets[adjacent]!=~0u) {
                entry=adjacent;
                x=(x+w)%w; y=(y+h)%h;
            } else entry+=uint(col+10*row)*tex.levels;
        } else entry+=uint(col+10*row)*tex.levels;
    } else if (tex.address==Repeat) {
        x=(x+w)%w; y=(y+h)%h;
    }
    x=x<0?0:x>=w?w-1:x;
    y=y<0?0:y>=h?h-1:y;
    return data.texels[data.offsets[entry]+uint(y*w+x)];
}
inline float3 filteredLevel(Tables data,TextureInfo tex,float3 uv,uint level,int col,int row) {
    int w=int(tex.width>>level),h=int(tex.height>>level);
    if (!w) w=1;
    if (!h) h=1;
    float x=uv.x*w,y=uv.y*h;
    if (tex.filter==Nearest)
        return texel(data,tex,col,row,level,int(floor(x)),int(floor(y)),w,h);
    x-=.5f; y-=.5f;
    int ix=int(floor(x)),iy=int(floor(y));
    float u=x-ix,v=y-iy;
    auto a=texel(data,tex,col,row,level,ix,iy,w,h);
    auto b=texel(data,tex,col,row,level,ix+1,iy,w,h);
    auto c=texel(data,tex,col,row,level,ix,iy+1,w,h);
    auto d=texel(data,tex,col,row,level,ix+1,iy+1,w,h);
    return (1-v)*((1-u)*a+u*b)+v*((1-u)*c+u*d);
}
struct Footprint { float3 uv,dx,dy; };
inline float3 isotropic(Tables data,uint id,Footprint fp) {
    TextureInfo tex=data.images[id-1];
    auto uv=fp.uv;
    int col=0,row=0;
    if (tex.address==Edge) {
        uv.x=fmin(1.f,fmax(0.f,uv.x)); uv.y=fmin(1.f,fmax(0.f,uv.y));
    } else {
        col=int(floor(uv.x)); row=int(floor(uv.y));
        if (tex.address==Udim && (col<0 || col>=10 || row<0 || col+row*10>=999 ||
            data.offsets[tex.start+uint(col+row*10)*tex.levels]==~0u)) return tex.missing;
        uv.x-=col; uv.y-=row;
    }
    if (tex.levels==1) return filteredLevel(data,tex,uv,0,col,row);
    float3 dim=vec(float(tex.width),float(tex.height),0);
    float rho=fmax(length_squared(fp.dx*dim),length_squared(fp.dy*dim));
    float lod=fmin(float(tex.levels-1),fmax(0.f,.5f*log2(fmax(1.e-20f,rho))+tex.bias));
    uint k=uint(lod);
    auto p=filteredLevel(data,tex,uv,k,col,row);
    if (lod==float(k)) return p;
    return p+(lod-float(k))*(filteredLevel(data,tex,uv,k+1,col,row)-p);
}
#ifdef __METAL_VERSION__
constant bool enableProceduralNoise [[function_constant(0)]];
constant bool enableAnisotropicFiltering [[function_constant(1)]];
constant bool enableGlassFootprints [[function_constant(2)]];
#endif
// Decompose the texel-space footprint J J^T. Sample along its long axis
// and filter each tap for the remaining width. Preserve the old trilinear
// path exactly for existing scenes. A rank-one footprint is well-defined.
inline float3 lookup(Tables data,uint id,Footprint fp) {
    TextureInfo tex=data.images[id-1];
#ifdef __METAL_VERSION__
    if (!enableAnisotropicFiltering) return isotropic(data,id,fp);
#endif
    if (tex.filter<Anisotropic2 || tex.levels==1) return isotropic(data,id,fp);
    float3 size=vec(float(tex.width),float(tex.height),1);
    float3 u=fp.dx*size,v=fp.dy*size;
    float a=u.x*u.x+v.x*v.x,b=u.x*u.y+v.x*v.y,c=u.y*u.y+v.y*v.y;
    float trace=a+c;
    if (!(trace>1 && trace<1.e16f)) return isotropic(data,id,fp);
    float lambda=.5f*(trace+sqrt((a-c)*(a-c)+4*b*b));
    float major=sqrt(lambda);
    float minor=fabs(u.x*v.y-u.y*v.x)/major;
    uint limit=2u<<(tex.filter-Anisotropic2);
    uint taps=uint(fmin(float(limit),ceil(major/fmax(1.f,minor))));
    float width=fmax(minor,major/float(taps));
    fp.dx=vec(width/size.x,0,0); fp.dy=vec(0);
    if (taps<2) return isotropic(data,id,fp);
    float3 axis=a>=c?vec(lambda-c,b,0):vec(b,lambda-a,0);
    if (!(length_squared(axis)>1.e-16f)) return isotropic(data,id,fp);
    float3 span=(major*normalize(axis))/size;
    float3 sum=vec(0),centre=fp.uv;
    for (uint j=0;j<taps;j++) {
        fp.uv=centre+span*((float(j)+.5f)/float(taps)-.5f);
        sum+=isotropic(data,id,fp);
    }
    return sum/float(taps);
}
inline float3 safeUnit(float3 v,float3 fallback) {
    float s=length_squared(v);
    return s>1.e-24f && s<1.e38f?normalize(v):fallback;
}
inline float3 uvSlope(float3 step,float3 ray,float3 n,float3 du,float3 dv,float3 gu,float3 gv) {
    float3 dp=step-ray*(dot(n,step)/dot(n,ray));
    return du*dot(dp,gu)+dv*dot(dp,gv);
}
// Ray origin and unit direction derivatives, in world units per pixel.
// Carried across ideal dielectric interfaces with flat or interpolated normals.
struct RaySpread { float3 ox,oy,dx,dy; };
inline float spreadMagnitudeSquared(LOCAL const RaySpread &spread) {
    return length_squared(spread.ox)+length_squared(spread.oy)+
           length_squared(spread.dx)+length_squared(spread.dy);
}
inline bool glassFootprints() {
#ifdef __METAL_VERSION__
    return enableGlassFootprints;
#else
    return true;
#endif
}
// Face-space dual vectors and changes of the unit shading normal per
// barycentric coordinate. The zero gradient is also the flat-face case.
struct NormalGradient { float3 gu,gv,du,dv; };
inline float3 cofactorNormal(Instance a,float3 v) {
    return v.x*cross(a.y,a.z)+v.y*cross(a.z,a.x)+v.z*cross(a.x,a.y);
}
inline bool glassGradient(Tables data,SurfaceSlot slot,Contact hit,float3 face,float3 n,
                          LOCAL NormalGradient &gradient) {
    if (slot.normalMap && slot.strength>0) return false;
    Instance a=data.objects[hit.object];
    if (data.meshes[a.mesh].shape==UnitSphere) {
        // The affine image of the local tangent plane spans the ellipsoid
        // tangent plane. Differentiate its normalized inverse-transpose normal.
        float3 local=vec(hit.u,hit.v,hit.w);
        float3 u=tangentFor(local),v=cross(local,u);
        float3 e=linearPart(a,u),f=linearPart(a,v);
        float area=dot(cross(e,f),face);
        float scale=dot(n,cofactorNormal(a,local));
        if (area==0 || !(fabs(scale)>1.e-12f)) return false;
        gradient.gu=cross(f,face)/area;
        gradient.gv=cross(face,e)/area;
        float3 du=cofactorNormal(a,u),dv=cofactorNormal(a,v);
        gradient.du=(du-n*dot(n,du))/scale;
        gradient.dv=(dv-n*dot(n,dv))/scale;
        return true;
    }
    if (!(slot.flags&HasNormal)) return true;
    uint i=slot.first+3*hit.primitive;
    float3 base=data.corners[i].normal;
    float3 du=data.corners[i+1].normal-base,dv=data.corners[i+2].normal-base;
    // Recover the signed normalization factor against the already oriented
    // normal. This handles mirrored instances and rays leaving the material.
    float3 raw=cofactorNormal(a,base+hit.u*du+hit.v*dv);
    float scale=dot(n,raw);
    if (!(fabs(scale)>1.e-12f && length_squared(raw)<1.e38f)) return false;
    du=cofactorNormal(a,du);
    dv=cofactorNormal(a,dv);
    gradient.du=(du-n*dot(n,du))/scale;
    gradient.dv=(dv-n*dot(n,dv))/scale;
    MeshRange mesh=data.meshes[a.mesh];
    uint j=mesh.index+3*hit.primitive;
    float3 p=data.positions[mesh.firstVertex+data.indices[j]];
    float3 e=linearPart(a,data.positions[mesh.firstVertex+data.indices[j+1]]-p);
    float3 f=linearPart(a,data.positions[mesh.firstVertex+data.indices[j+2]]-p);
    float area=dot(cross(e,f),face);
    if (area==0) return false;
    gradient.gu=cross(f,face)/area;
    gradient.gv=cross(face,e)/area;
    return true;
}
inline void advanceAxis(LOCAL float3 &origin,LOCAL float3 &direction,float distance,
                        float3 ray,float3 face,float3 n,float3 outgoing,float eta,
                        LOCAL const NormalGradient &gradient) {
    // Hit position changes on the actual triangle plane, even if the
    // interpolated normal steers the outgoing ray in a different direction.
    float3 step=origin+distance*direction;
    origin=step-ray*(dot(step,face)/dot(ray,face));
    float3 dn=gradient.du*dot(origin,gradient.gu)+gradient.dv*dot(origin,gradient.gv);
    float side=dot(outgoing,n);
    if (side>0) {
        direction-=2*((dot(direction,n)+dot(ray,dn))*n+dot(ray,n)*dn);
    } else {
        // eta*outgoing = ray + c*n. The unit-length constraint fixes dc.
        float3 change=direction+(eta*side-dot(ray,n))*dn;
        direction=(change-n*(dot(change,outgoing)/side))/eta;
    }
}
inline void throughGlass(LOCAL RaySpread &spread,LOCAL const Settings &s,uint depth,float distance,
                         float3 ray,float3 face,float3 n,float3 outgoing,float eta,
                         LOCAL const NormalGradient &gradient) {
    if (fabs(dot(ray,face))<1.e-6f || fabs(dot(ray,n))<1.e-6f || fabs(dot(outgoing,n))<1.e-6f) {
        spread=RaySpread{};
        return;
    }
    if (!depth) {
        // Differentiate a normalized lens ray at fixed pupil position.
        float span=2*dot(ray,s.camera.forward);
        float3 right=s.camera.right,up=s.camera.up;
        spread.dx=(right-ray*dot(right,ray))*(span/s.width);
        spread.dy=(up-ray*dot(up,ray))*(span/s.height);
    }
    advanceAxis(spread.ox,spread.dx,distance,ray,face,n,outgoing,eta,gradient);
    advanceAxis(spread.oy,spread.dy,distance,ray,face,n,outgoing,eta,gradient);
    float magnitude=spreadMagnitudeSquared(spread);
    if (!(magnitude<1.e30f)) spread=RaySpread{};
}
inline void applySurfaceMaps(Tables data,SurfaceSlot slot,Footprint fp,LOCAL Material &mat) {
    if (slot.colorMap) mat.color*=lookup(data,slot.colorMap,fp);
    if (slot.emissionMap) mat.emission*=lookup(data,slot.emissionMap,fp);
    if (slot.roughnessMap) {
        auto channels=lookup(data,slot.roughnessMap,fp);
        float rough=(slot.flags&RoughBlue)?channels.z:(slot.flags&RoughGreen)?channels.y:channels.x;
        mat.alpha=mat.kind==Dielectric && rough==0?0:fmax(.02f,rough*rough);
    }
}
struct SurfaceFrame { Footprint fp; float3 t,b; };
inline float3 surfaceFrame(Tables data,SurfaceSlot slot,Contact hit,float3 gn,float3 ray,
                            LOCAL const Settings &s,uint depth,LOCAL Material &mat,LOCAL SurfaceFrame &frame,
                            LOCAL const RaySpread &spread) {
    Instance a=data.objects[hit.object];
    // One texture lookup coordinate per strand. A strand has no triangle
    // indices or UV gradients and shares its root sample along the sweep.
#ifdef __METAL_VERSION__
    if (strandShapes && data.meshes[a.mesh].shape==LinearStrands) {
#else
    if (data.meshes[a.mesh].shape==LinearStrands) {
#endif
        uint record=data.meshes[a.mesh].firstVertex+3*hit.primitive+2;
        uint strand=uint(data.positions[record].z);
        frame.fp=Footprint{data.corners[slot.first+strand].uv,vec(0),vec(0)};
        frame.t=tangentFor(gn);
        frame.b=cross(gn,frame.t);
        applySurfaceMaps(data,slot,frame.fp,mat);
        return gn;
    }
    uint i=slot.first+3*hit.primitive;
    Corner b=data.corners[i],c=data.corners[i+1],d=data.corners[i+2];
    float3 n=gn;
    if (slot.flags&HasNormal) {
        float3 local=b.normal+hit.u*(c.normal-b.normal)+hit.v*(d.normal-b.normal);
        float3 transformed=cofactorNormal(a,local);
        n=safeUnit(dot(a.x,cross(a.y,a.z))<0?-transformed:transformed,gn);
        if (dot(n,gn)<0) n=-n;
    }
    frame.t=tangentFor(n);
    frame.b=cross(n,frame.t);
    if (!(slot.flags&HasUV)) return n;
    MeshRange m=data.meshes[a.mesh];
    uint j=m.index+hit.primitive*3;
    float3 p=data.positions[m.firstVertex+data.indices[j]];
    float3 e=linearPart(a,data.positions[m.firstVertex+data.indices[j+1]]-p);
    float3 f=linearPart(a,data.positions[m.firstVertex+data.indices[j+2]]-p);
    float3 du=c.uv-b.uv,dv=d.uv-b.uv;
    Footprint fp={b.uv+hit.u*du+hit.v*dv,vec(0),vec(0)};
    if (!depth || (glassFootprints() && fabs(dot(gn,ray))>1.e-6f &&
                   spreadMagnitudeSquared(spread)>0)) {
        float area=dot(cross(e,f),gn);
        float3 gu=cross(f,gn)/area,gv=cross(gn,e)/area;
        float span=2*hit.t*dot(ray,s.camera.forward);
        float3 sx=depth?spread.ox+hit.t*spread.dx:s.camera.right*(span/s.width);
        float3 sy=depth?spread.oy+hit.t*spread.dy:s.camera.up*(span/s.height);
        fp.dx=uvSlope(sx,ray,gn,du,dv,gu,gv);
        fp.dy=uvSlope(sy,ray,gn,du,dv,gu,gv);
    }
    frame.fp=fp;
    applySurfaceMaps(data,slot,fp,mat);
    if ((slot.normalMap && slot.strength>0) || mat.kind==OpenPBR) {
        float det=du.x*dv.y-du.y*dv.x;
        if (fabs(det)>1.e-15f) {
            float3 t=(e*dv.y-f*du.y)/det,bv=(f*du.x-e*dv.x)/det;
            t=safeUnit(t-dot(n,t)*n,tangentFor(n));
            float3 bit=cross(n,t);
            if (dot(bit,bv)<0) bit=-bit;
            frame.t=t; frame.b=bit;
            if (!slot.normalMap) return n;
            float3 delta=2*lookup(data,slot.normalMap,fp)-1;
            if (slot.flags&FlipGreen) delta.y=-delta.y;
            float3 mapped=safeUnit(n*delta.z+slot.strength*(t*delta.x+bit*delta.y),n);
            if (dot(mapped,gn)>0) n=mapped;
        }
    }
    return n;
}
inline float3 mappedSurface(Tables data,SurfaceSlot slot,Contact hit,float3 gn,float3 ray,
                            LOCAL const Settings &s,uint depth,LOCAL Material &mat,LOCAL const RaySpread &spread) {
    SurfaceFrame frame{};
    return surfaceFrame(data,slot,hit,gn,ray,s,depth,mat,frame,spread);
}
// Respect both geometric hemispheres. In the geometric projected measure
// multiply the BSDF by min(1, Ns.W / Ng.W) for each direction. Re-express
// relative to the sampled shading cosine. Bounded, conservative, can lose energy.
inline float shadingWeight(float3 ng,float3 ns,float3 v,float3 l) {
    float gv=dot(ng,v),sv=dot(ns,v),gl=dot(ng,l),sl=dot(ns,l);
    if (gv<=0 || sv<=0 || gl*sl<=0) return 0;
    return fmin(1.f,sv/gv)*fmin(1.f,gl/sl);
}
