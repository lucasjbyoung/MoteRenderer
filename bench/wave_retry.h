// Probe-only compensated arithmetic for signed heights near stationary contacts.
struct PairF {float hi,lo;};
inline PairF sumF(float a,float b) {
    float s=a+b;
    float l=s-a;
    return {s,(a-(s-l))+(b-l)};
}
inline PairF addF(PairF a,PairF b) {
    PairF t=sumF(a.hi,b.hi);
    return sumF(t.hi,t.lo+(a.lo+b.lo));
}
inline PairF mulF(PairF a,PairF b) {
    float p=a.hi*b.hi;
    return sumF(p,waveFma(a.hi,b.hi,-p)+waveFma(a.hi,b.lo,b.hi*a.lo));
}
inline PairF constantF(float x) {return {x,0};}
inline PairF scaleF(PairF a,float b){return mulF(a,constantF(b));}
// Reduce to [-pi/4, pi/4]. Split the Taylor coefficients into their
// nearest float and its residual. The first omitted terms have degree 16/17.
inline PairF trigF(PairF a) {
    float q=round(a.hi*(2.f/piM));
    a=addF(a,scaleF(PairF{1.5707963267948966f,-4.371139000186241e-8f},-q));
    int i=int(q)&3;
    PairF z=mulF(a,a);
    PairF result;
    if (i&1) {
        result=PairF{-1.1470745361e-11f,-2.3722076892e-19f};
        result=addF(PairF{2.0876755880e-09f,1.1082839809e-16f},mulF(z,result));
        result=addF(PairF{-2.7557319981e-07f,7.5751122091e-15f},mulF(z,result));
        result=addF(PairF{2.4801587642e-05f,-3.4069960937e-13f},mulF(z,result));
        result=addF(PairF{-1.3888889225e-03f,3.3631094437e-11f},mulF(z,result));
        result=addF(PairF{4.1666667908e-02f,-1.2417634698e-09f},mulF(z,result));
        result=addF(PairF{-5.0000000000e-01f,0.0000000000e+00f},mulF(z,result));
        result=addF(constantF(1),mulF(z,result));
    } else {
        result=PairF{-7.6471636098e-13f,-1.2200710471e-20f};
        result=addF(PairF{1.6059044372e-10f,-5.3525265116e-18f},mulF(z,result));
        result=addF(PairF{-2.5052107944e-08f,-4.4176230446e-16f},mulF(z,result));
        result=addF(PairF{2.7557318845e-06f,3.7935712243e-14f},mulF(z,result));
        result=addF(PairF{-1.9841270114e-04f,2.7255968749e-12f},mulF(z,result));
        result=addF(PairF{8.3333337680e-03f,-4.3461720334e-10f},mulF(z,result));
        result=addF(PairF{-1.6666667163e-01f,4.9670538793e-09f},mulF(z,result));
        result=addF(constantF(1),mulF(z,result));
        result=mulF(a,result);
    }
    return i>=2 ? scaleF(result,-1) : result;
}

inline PairF waveDot(float3 v,float4 w) {
    return addF(scaleF(constantF(v.x),w.x),scaleF(constantF(v.z),w.y));
}
inline PairF halfPiF() {return {1.5707963267948966f,-4.371139000186241e-8f};}

inline float previousDistance(float end) {
#ifdef __METAL_VERSION__
    return nextafter(end,0.f);
#else
    return std::nextafter(end,0.f);
#endif
}

// [nearT,farT) is decided before rounding the distance for storage.
inline float waveDistance(float t,float end) {
    return t<end?t:previousDistance(end);
}

// A horizontal chord through one harmonic has two root families per turn.
// Select in phase space before rounding t. At a crest the two roots coincide.
// Increasing the step limit on a sign-change search cannot find this contact.
inline WaveResult harmonicContact(WaveRay ray,float4 w) {
    WaveResult miss={-1,0,0,0,WaveMiss,1,0};
    WaveResult unknown={-1,0,0,0,WaveUnresolved,1,0};
    float h=ray.origin.y,a=w.z;
    if (fabs(h)>a) return miss;
    PairF rate=waveDot(ray.direction,w);
    if (a<=0 || rate.hi==0) return unknown;
    PairF initial=addF(waveDot(ray.origin,w),constantF(w.w));
    PairF start=addF(initial,scaleF(rate,ray.nearT));
    float direction=rate.hi<0 ? -1.f : 1.f;
    float rootCos=sqrt((a-fabs(h))*(a+fabs(h)));
    PairF theta;
    if (rootCos==0) theta=scaleF(halfPiF(),h<0?-1.f:1.f);
    else {
        theta=constantF(atan2(h,rootCos));
        // Correct the rounded inverse near an interval endpoint.
        PairF residual=addF(constantF(h),scaleF(trigF(theta),-a));
        theta=addF(theta,constantF(residual.hi/rootCos));
    }
    WaveResult result=miss;
    for (int branch=0;branch<2;branch++) {
        PairF base=branch?addF(scaleF(halfPiF(),2),scaleF(theta,-1)):theta;
        PairF span=addF(scaleF(start,-1),base);
        float k=round(-span.hi/(2*piM));
        PairF delta=addF(span,scaleF(halfPiF(),4*k));
        if (direction*delta.hi<0) delta=addF(delta,scaleF(halfPiF(),4*direction));
        PairF remain=addF(addF(scaleF(rate,ray.farT),scaleF(rate,-ray.nearT)),scaleF(delta,-1));
        if (direction*remain.hi<=0) continue;
        float t=waveDistance(ray.nearT+delta.hi/rate.hi,ray.farT);
        if (!(t>=ray.nearT && t<ray.farT)) return unknown;
        if (result.status==WaveHit && t>=result.t) continue;
        float c=branch?-rootCos:rootCos;
        float3 n=normalize(vec(-c*w.x,1,-c*w.y));
        result={t,n.x,n.y,n.z,WaveHit,1,0};
    }
    return result;
}

struct WaveBand {
    PairF phase,rate;
    float4 w;
};

// Positive root of the lower quadratic. A zero curvature and increasing
// gap excludes the entire remaining interval.
inline float clearDistance(float gap,float slope,float bend,float remaining) {
    if (gap<=0) return 0;
    if (bend==0) return slope<0 ? gap/(-slope) : remaining;
    float r=sqrt(slope*slope+2*bend*gap);
    return slope<0 ? (2*gap)/(r-slope) : (slope+r)/bend;
}

// Retry only ambiguous rays. Sort slow components first. Any prefix can
// supply a lower bound by subtracting all remaining peak amplitudes.
// This permits long jumps over short ripples well below a reflected ray.
inline WaveResult retryWave(WaveRay ray,LOCAL const WaveField &field) {
    WaveResult result={-1,0,0,0,WaveUnresolved,0,0};
    WaveBand bands[8];
    float amplitude=0;
    for (uint i=0;i<field.count;i++) {
        float4 w=field.terms[i];
        PairF rate=waveDot(ray.direction,w);
        PairF phase=addF(waveDot(ray.origin,w),constantF(w.w));
        float turns=round(phase.hi/(2*piM));
        phase=addF(phase,scaleF(halfPiF(),-4*turns));
        amplitude+=w.z;
        uint j=i;
        while (j && fabs(rate.hi)<fabs(bands[j-1].rate.hi)) {
            bands[j]=bands[j-1];
            --j;
        }
        bands[j]={phase,rate,w};
    }
    float t=ray.nearT,side=1;
    for (uint step=1;step<=224;step++) {
        result.steps=step;
        float y=waveFma(ray.direction.y,t,ray.origin.y);
        float g=y,slope=ray.direction.y,bend=0,tail=amplitude;
        float margin=4e-6f*(amplitude+fabs(y));
        float slopeMargin=4e-6f*fabs(slope);
        float jump=0,remaining=ray.farT-t;
        for (uint j=0;j<field.count;j++) {
            WaveBand b=bands[j];
            float r=b.rate.hi,h=b.w.z;
            float angle=waveFma(t,r,b.phase.hi);
            float error=4e-6f+4e-7f*fabs(t*r);
            margin+=h*error;
            slopeMargin+=h*fabs(r)*error;
            g-=h*sin(angle);
            slope-=h*r*cos(angle);
            bend+=h*r*r;
            tail-=h;
            // The side is only known after evaluating the first full sum.
            if (step>1 && j+1<field.count)
                jump=fmax(jump,clearDistance(side*g-tail-margin,side*slope-slopeMargin,
                                             bend*1.000004f,remaining));
        }
        bend*=1.000004f;
        if (fabs(g)<4*margin) {
            PairF value=addF(constantF(ray.origin.y),scaleF(constantF(ray.direction.y),t));
            PairF derivative=constantF(ray.direction.y);
            // Account for cancellation in the camera height separately
            // from phase reduction. A small ray slope can amplify even a
            // sub-nanometre gap uncertainty beyond one float step in t.
            float scale=fabs(ray.origin.y)+fabs(t*ray.direction.y);
            float speed=fabs(ray.direction.y);
            for (uint j=0;j<field.count;j++) {
                WaveBand b=bands[j];
                PairF angle=addF(b.phase,scaleF(b.rate,t));
                value=addF(value,scaleF(trigF(angle),-b.w.z));
                PairF c=trigF(addF(angle,halfPiF()));
                derivative=addF(derivative,scaleF(mulF(b.rate,c),-b.w.z));
                float weight=b.w.z*(1+fabs(angle.hi)+fabs(ray.origin.x*b.w.x)+
                                    fabs(ray.origin.z*b.w.y)+fabs(b.w.w));
                scale+=weight;
                speed+=weight*fabs(b.rate.hi);
            }
            g=value.hi;
            margin=1.e-12f*scale;
            slope=derivative.hi;
            slopeMargin=2.e-7f*fabs(slope)+1.e-12f*speed;
        }
        if (step==1 && g<0) side=-1;
        g*=side;
        slope*=side;
        if (g<=margin) return result;
        float lower=clearDistance(g-margin,slope-slopeMargin,bend,remaining);
        jump=fmax(jump,lower);
        if (jump>=remaining) { result.status=WaveMiss; return result; }
        // A descending upper quadratic with a positive discriminant must
        // cross. The lower and upper roots then enclose the first contact.
        float v=-slope-slopeMargin;
        float disc=v*v-2*bend*(g+margin);
        if (v>0 && disc>0) {
            float upper=2*(g+margin)/(v+sqrt(disc));
            if (upper>=lower && upper-lower<1e-6f && upper<remaining) {
                float root=waveDistance(t+.5f*(lower+upper),ray.farT);
                if (!(root>=ray.nearT && root<ray.farT)) return result;
                float3 n=vec(0,1,0);
                for (uint j=0;j<field.count;j++) {
                    WaveBand b=bands[j];
                    float c=b.w.z*cos(addF(b.phase,scaleF(b.rate,root)).hi);
                    n.x-=b.w.x*c;
                    n.z-=b.w.y*c;
                }
                n=normalize(n);
                return {root,n.x,n.y,n.z,WaveHit,step,0};
            }
        }
        PairF next=sumF(t,jump*.99999f);
        // Rounding a lower bound up can step over the closest contact.
        float advance=next.lo<0 ? previousDistance(next.hi) : next.hi;
        if (!(advance>t && advance<ray.farT)) return result;
        t=advance;
    }
    return result;
}

inline WaveResult firstWave(WaveRay ray,LOCAL const WaveField &field) {
    if (field.count==1 && ray.nearT<ray.farT) {
        if (field.terms[0].z==0) {
            float h=ray.origin.y,d=ray.direction.y;
            if (d==0 && h==0) return {-1,0,0,0,WaveUnresolved,1,0};
            if (d!=0 && d*waveFma(ray.nearT,d,h)<=0 && d*waveFma(ray.farT,d,h)>0)
                return {waveDistance(-h/d,ray.farT),0,1,0,WaveHit,1,0};
            return {-1,0,0,0,WaveMiss,1,0};
        }
        if (ray.direction.y==0) return harmonicContact(ray,field.terms[0]);
    }
    WaveResult result=marchWave(ray,field);
    // A root behind the clipped start can round back onto nearT.
    // At grazing incidence a 40 nm gap error can move the contact by
    // 20 micrometres or more along the probe ray.
    if (result.status==WaveUnresolved || (result.status==WaveHit &&
        (result.t==ray.nearT || fabs(dot(ray.direction,vec(result.nx,result.ny,result.nz)))<.002f)))
    {
        WaveResult retry=retryWave(ray,field);
        retry.retries=retry.steps;
        retry.steps+=result.steps;
        return retry;
    }
    return result;
}
