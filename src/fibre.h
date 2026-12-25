// Near-field scattering in a circular fibre. See docs/DESIGN.md for
// conventions and the d'Eon and Chiang papers. Evaluation includes the
// projected measure, so both the response and PDF are per solid angle.
inline bool hasFibre(Material m) {
#ifdef __METAL_VERSION__
    return fibreTransport && m.kind==Hair;
#else
    return m.kind==Hair;
#endif
}
inline float fibreUnit(float x) { return fmin(1.f,fmax(-1.f,x)); }
inline float fibreCos(float s) { return sqrt(fmax(0.f,(1-s)*(1+s))); }

// I0(x) exp(-x). Sum the power series near zero, then use the large-x
// expansion so even a very narrow transmission peak stays finite.
inline float scaledBessel(float x) {
    if (x<8) {
        float sum=1,q=.25f*x*x;
        for (int i=15;i>=1;--i) sum=1+sum*(q/float(i*i));
        return sum*exp(-x);
    }
    float r=1/(8*x);
    return sqrt(1/(2*piM*x))*(1+r*(1+r*(4.5f+r*(37.5f+r*(459.375f+r*7441.875f)))));
}
struct FibreLobe {
    float3 energy;
    float probability;
    float axial,radial,variance,norm,angle;
};
struct FibreState {
    float3 axis,front,side;
    float scale,range;
    FibreLobe lobes[4];
};
inline float fibreAxial(LOCAL const FibreLobe &l,float z,float r) {
    float dz=z-l.axial,dr=r-l.radial;
    float peak=exp(-.5f*(dz*dz+dr*dr)/l.variance);
    return peak*scaledBessel(l.radial*r/l.variance)/(l.variance*l.norm);
}
inline float fibreAzimuth(LOCAL const FibreState &f,float delta) {
    float x=fabs(delta-2*piM*floor(delta/(2*piM)+.5f));
    float t=exp(-x/f.scale);
    return t/(f.scale*f.range*(1+t)*(1+t));
}
inline float fibreDye(float tint,float path) {
    return tint<=0?0.f:exp(log(fmin(1.f,tint))*path);
}
inline FibreState fibreCylinder(Material m,float3 axis,float3 v,float3 n,float diameter) {
    FibreState f;
    f.axis=axis;
    float sinV=fibreUnit(dot(axis,v));
    float3 projected=cross(cross(axis,v),axis);
    float cosV=length(projected);
    f.front=cosV>1.e-6f?projected/cosV:tangentFor(axis);
    f.side=cross(axis,f.front);
    // The azimuth is positive from the projected view towards the
    // radial normal, measured around the root-to-tip tangent.
    float nx=dot(f.front,n),ny=dot(f.side,n);
    float radius=sqrt(nx*nx+ny*ny);
    float h=radius>1.e-6f?fibreUnit(ny/radius):0.f;
    float cosT=fibreCos(sinV/m.ior);
    float transmitted=fibreUnit(h*cosV/(m.ior*cosT));
    float path=fibreCos(transmitted)/cosT;
    float F=fresnel(fmin(1.f,cosV*fibreCos(h)),m.ior);
    // Pigment coefficients are per radius. Additional Beer absorption
    // uses true metres. The dye is transmittance through one diameter.
    float3 pigment=m.melanin*((1-m.redness)*vec(.419f,.697f,1.37f)+m.redness*vec(.187f,.4f,1.05f));
    float3 dye=vec(fibreDye(m.color.x,path),fibreDye(m.color.y,path),fibreDye(m.color.z,path));
    float3 T=dye*beer(2*pigment+m.absorption*diameter,path);
    float3 ratio=T*F;
    f.lobes[0].energy=vec(F);
    f.lobes[1].energy=T*((1-F)*(1-F));
    f.lobes[2].energy=f.lobes[1].energy*ratio;
    f.lobes[3].energy=F<1?f.lobes[2].energy*ratio/(vec(1)-ratio):vec(0);

    float a=m.alpha,b=m.azimuthal;
    float width=.726f*a+.812f*a*a+3.7f*pow(a,20.f);
    float variance=width*width;
    f.scale=.265f*b+1.194f*b*b+5.372f*pow(b,22.f);
    f.range=tanh(.5f*piM/f.scale);
    float tilt=m.tilt*(piM/180.f);
    float angle=2*asin(h),turn=piM-2*asin(transmitted);
    float sum=0;
    for (uint i=0;i<4;++i) {
        LOCAL FibreLobe &l=f.lobes[i];
        float shift=i==0?-2*tilt:i==1?tilt:i==2?4*tilt:0.f;
        l.axial=fibreUnit(sin(shift)*cosV-cos(shift)*sinV);
        l.radial=fibreCos(l.axial);
        l.variance=variance*(i==0?1.f:i==1?.25f:4.f);
        l.norm=1-exp(-2/l.variance);
        l.angle=angle+float(i)*turn;
        l.probability=l.energy.x+l.energy.y+l.energy.z;
        sum+=l.probability;
    }
    for (uint i=0;i<4;++i) f.lobes[i].probability/=sum;
    return f;
}
// Rounded segments of one polyline can share the same boundary point.
// Mark adjacent spans that already contain this point. The traversal
// also handles overlap reached further along the departing ray.
inline FibreOrigin leavingFibre(Tables data,Contact hit) {
    MeshRange mesh=data.meshes[data.objects[hit.object].mesh];
    uint tag=hit.primitive,j=mesh.firstVertex+3*tag;
    float3 p=vec(hit.u,hit.v,hit.w),r=data.positions[j+2];
    if (hit.primitive && data.positions[j-1].z==r.z &&
        sharedJoint(p,data.positions[j-3]-data.positions[j],r.x,data.positions[j-1].x-r.x))
        tag|=PreviousSpan;
    if (j+5<mesh.firstVertex+mesh.count && data.positions[j+5].z==r.z &&
        sharedJoint(p-(data.positions[j+1]-data.positions[j]),data.positions[j+4]-data.positions[j+1],
                    r.y,data.positions[j+5].y-r.y))
        tag|=NextSpan;
    return {hit.object+1,tag};
}
// At a bend, meet the next span on the world-space bisector. Return
// smoothly to the span direction by its midpoint. Keep cusps one-sided.
inline float3 bendTangent(float3 t,float3 neighbour,float u) {
    float3 other=normalize(neighbour),sum=t+other;
    if (dot(sum,sum)<1.e-6f) return t;
    float3 mid=normalize(sum);
    u*=2;
    float w=u*u*(3-2*u);
    return normalize((1-w)*mid+w*t);
}
inline FibreState prepareFibre(Tables data,Material m,Contact hit,float3 v,float3 n) {
    Instance a=data.objects[hit.object];
    uint j=data.meshes[a.mesh].firstVertex+3*hit.primitive;
    float3 e=data.positions[j+1]-data.positions[j],r=data.positions[j+2];
    float dr=r.y-r.x,den=dot(e,e)-dr*dr;
    float along=den>0?fmin(1.f,fmax(0.f,(dot(vec(hit.u,hit.v,hit.w),e)+r.x*dr)/den)):(dr>0?1.f:0.f);
    float3 axis=linearPart(a,normalize(e));
    // Equal-area circular section under an affine instance transform.
    float scale=sqrt(fabs(dot(a.x,cross(a.y,a.z)))/length(axis));
    float3 t=normalize(axis);
    MeshRange mesh=data.meshes[a.mesh];
    bool first=along<.5f;
    if (first && hit.primitive && data.positions[j-1].z==r.z) {
        float3 prev=linearPart(a,data.positions[j]-data.positions[j-3]);
        t=bendTangent(t,prev,along);
    } else if (!first && j+5<mesh.firstVertex+mesh.count && data.positions[j+5].z==r.z) {
        float3 next=linearPart(a,data.positions[j+4]-data.positions[j+1]);
        t=bendTangent(t,next,1-along);
    }
    return fibreCylinder(m,t,v,n,2*(r.x+along*dr)*scale);
}
inline Evaluation evaluateFibre(LOCAL const FibreState &f,float3 l) {
    float x=dot(l,f.front),y=dot(l,f.side);
    float phi=(x==0 && y==0)?0.f:atan2(y,x);
    float z=fibreUnit(dot(l,f.axis)),r=fibreCos(z);
    Evaluation result={vec(0),0};
    for (uint i=0;i<4;++i) {
        LOCAL const FibreLobe &mode=f.lobes[i];
        float density=fibreAxial(mode,z,r)*(i==3?1/(2*piM):fibreAzimuth(f,phi-mode.angle));
        result.value+=mode.energy*density;
        result.pdf+=mode.probability*density;
    }
    return result;
}
inline Scatter sampleFibre(LOCAL const FibreState &f,float u,float spin,float choose,float around) {
    uint index=0;
    while (index<3 && choose>=f.lobes[index].probability) {
        choose-=f.lobes[index].probability;
        ++index;
    }
    LOCAL const FibreLobe &l=f.lobes[index];
    // Project a spherical exponential draw onto the fibre axis, then
    // sample the independently normalised azimuth about that axis.
    float t=fibreUnit(1+l.variance*log(1-u*l.norm));
    float z=fibreUnit(t*l.axial+fibreCos(t)*l.radial*cos(2*piM*spin));
    float q=fmin(1-0x1p-24f,fmax(0x1p-24f,.5f+(around-.5f)*f.range));
    float phi=index==3?2*piM*around:l.angle+f.scale*log(q/(1-q));
    float3 d=normalize(z*f.axis+fibreCos(z)*(cos(phi)*f.front+sin(phi)*f.side));
    auto e=evaluateFibre(f,d);
    return {d,e.pdf>0?e.value/e.pdf:vec(0),e.pdf,1};
}
