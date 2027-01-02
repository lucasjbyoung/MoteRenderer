// Experimental finite ray intervals on an unbounded travelling height field.
// Shared by the CPU and Metal probes. No changes to the scene or traversal ABI.
struct WaveField {
    float4 terms[8]; // x and z frequencies in rad/m, amplitude in m, phase in rad
    uint count;
};
struct WaveRay {
    float3 origin,direction;
    float nearT,farT;
    uint field;
};
enum WaveStatus : uint { WaveMiss, WaveHit, WaveUnresolved };
struct WaveResult {
    float t,nx,ny,nz;
    uint status,steps,retries;
};
static_assert(sizeof(WaveField)==144 && sizeof(WaveRay)==48 && sizeof(WaveResult)==28);

inline float waveFma(float a,float b,float c) {
#ifdef __METAL_VERSION__
    return fma(a,b,c);
#else
    return std::fma(a,b,c);
#endif
}

// Keep the time origin near the intersection. In particular, a vertical
// error of one ulp at the camera can change which side of a crest is hit.
inline WaveResult marchWave(WaveRay ray,LOCAL const WaveField &field) {
    WaveResult answer={-1,0,0,0,WaveMiss,0,0};
    if (!(ray.nearT<ray.farT)) return answer;
    float3 d=ray.direction;
    float amplitude=0,curvature=0;
    float rate[8],phase[8];
    for (uint i=0;i<field.count;i++) {
        float4 w=field.terms[i];
        amplitude+=fabs(w.z);
        rate[i]=waveFma(w.x,d.x,w.y*d.z);
        curvature+=fabs(w.z)*rate[i]*rate[i];
    }
    float begin=ray.nearT,end=ray.farT;
    float bound=amplitude+1.e-6f;
    if (d.y!=0) {
        float a=(-bound-ray.origin.y)/d.y,b=(bound-ray.origin.y)/d.y;
        begin=fmax(begin,fmin(a,b));
        end=fmin(end,fmax(a,b));
    } else if (fabs(ray.origin.y)>bound) return answer;
    if (!(begin<end)) return answer;
    float x=waveFma(begin,d.x,ray.origin.x);
    float y=waveFma(begin,d.y,ray.origin.y);
    float z=waveFma(begin,d.z,ray.origin.z);
    float lowX=waveFma(begin,d.x,ray.origin.x-x);
    float lowZ=waveFma(begin,d.z,ray.origin.z-z);
    // Reduce the initial phase before adding the small local changes.
    // Use the low part of 2*pi when subtracting whole turns.
    for (uint i=0;i<field.count;i++) {
        float4 w=field.terms[i];
        float turns=round((x*w.x+z*w.y+w.w)*(0.5f/piM));
        float a=waveFma(z,w.y,-turns*(2*piM));
        a+=turns*1.74845553e-7f-waveFma(turns,2*piM,-turns*(2*piM));
        phase[i]=waveFma(x,w.x,a)+w.w+(lowX*w.x+lowZ*w.y);
    }
    float side=1,u=0;
    answer.status=WaveUnresolved;
    for (uint step=1;step<=96;step++) {
        answer.steps=step;
        float gap=waveFma(d.y,u,y),slope=d.y,dx=0,dz=0;
        for (uint i=0;i<field.count;i++) {
            float4 w=field.terms[i];
            float a=waveFma(u,rate[i],phase[i]);
            float c=w.z*cos(a);
            gap-=w.z*sin(a);
            slope-=c*rate[i];
            dx+=c*w.x;
            dz+=c*w.y;
        }
        if (step==1 && gap<0) side=-1;
        gap*=side;
        slope*=side;
        // Accept only a transverse crossing. Grazing contacts and
        // exhausted marches must remain distinguishable from a miss.
        float tolerance=fmax(2.e-9f,amplitude*1.e-6f);
        if (fabs(gap)<=tolerance) {
            if (fabs(slope)<1.e-5f || slope*slope<=8*curvature*tolerance ||
                (step>1 && slope>=0)) return answer;
            float t=begin+(u-gap/slope);
            if (!(t>=ray.nearT && t<ray.farT)) return answer;
            float3 n=normalize(vec(-dx,1,-dz));
            return {t,n.x,n.y,n.z,WaveHit,step,0};
        }
        if (gap<0) return answer;
        // gap + slope*s - curvature*s*s/2 is a lower bound until
        // the first positive root. Avoid cancellation for either sign.
        float delta;
        if (curvature==0) {
            if (slope>=0) { answer.status=WaveMiss; return answer; }
            delta=gap/(-slope);
        } else {
            float root=sqrt(slope*slope+2*curvature*gap);
            delta=slope<0?2*gap/(root-slope):(root+slope)/curvature;
        }
        if (u+delta>=end-begin) {
            // A rounded gap can put the lower root just beyond a short
            // shadow segment. Only accept a miss with room to spare.
            float left=(end-begin)-u;
            if (end==ray.farT && gap+left*(slope-.5f*curvature*left)<=4*tolerance)
                return answer;
            answer.status=WaveMiss;
            return answer;
        }
        if (!(u+delta>u)) return answer;
        u+=delta;
    }
    return answer;
}
