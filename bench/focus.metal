// A single, isolated light path class on the ball_focus.py chart.
// The only counted paths transmit twice, with no internal reflection.
constant float ball=.45f,halfLight=.025f,reflectance=.75f,radiance=4.f;

float3 sensor(uint pixel) {
    return float3((float2(pixel%Side,pixel/Side)-16)*.0025f,-1);
}

// Origin is relative to the ball centre. Trace both interfaces by Snell's
// law. The two eta-squared factors cancel. Weight both transmission events.
float throughBall(float3 o,float3 d,thread float2 &landing) {
    float t=-dot(o,d);
    float3 closest=o+t*d;
    float disc=ball*ball-dot(closest,closest);
    if (t<=0 || disc<=0) return 0;
    float3 n=(closest-sqrt(disc)*d)/ball;
    float ci=clamp(-dot(n,d),0.f,1.f);
    float ct=sqrt(1-(1-ci*ci)/2.25f);
    float3 inside=d/1.5f+(ci/1.5f-ct)*n;
    float3 exitN=n+2*ct*inside;
    float3 out=1.5f*inside+(ci-1.5f*ct)*exitN;
    if (out.z*o.z>=0) return 0;
    float height=o.z<0?2.f:-1.f;
    landing=ball*exitN.xy+((height-ball*exitN.z)/out.z)*out.xy;
    float tr=1-fresnel(ci,1.5f);
    return tr*tr;
}

float2 disk(uint key) {
    float phi=2*piM*dimension(key,0);
    return sqrt(dimension(key,1))*float2(cos(phi),sin(phi));
}

// Match the renderer's scrambled two-dimensional blocks. For the guide,
// localId starts at zero in each cell, even if other cells gained samples.
float2 net(uint stream,uint localId,uint dim) {
    uint block=scramble(stream^(localId>>5));
    uint key=scramble((stream+0x517cc1b7u)^localId);
    return float2(stratified(block,localId,dim,key),stratified(block,localId,dim+1,key));
}

float2 polar(float2 u) {
    float phi=2*piM*u.y;
    return sqrt(u.x)*float2(cos(phi),sin(phi));
}

// Uniform area in the projected disk subtended by the ball. The ratio
// converts the local projected area to the horizontal surface measure.
float3 aim(float3 o,float2 p,thread float &weight) {
    float3 axis=normalize(-o);
    float3 x=tangentFor(axis),y=cross(axis,x);
    float limit=ball*ball/dot(o,o);
    float z=sqrt(1-limit*dot(p,p));
    float3 d=z*axis+sqrt(limit)*(p.x*x+p.y*y);
    weight=limit*abs(d.z)/z;
    return d;
}

float towardsLight(float3 o,float2 p,float lightX,bool cosine) {
    if (dot(p,p)>=1) return 0;
    float weight=1;
    float3 d=cosine?float3(p,sqrt(1-dot(p,p))):aim(o,p,weight);
    float2 hit=0;
    float tr=throughBall(o,d,hit);
    return all(abs(hit-float2(lightX,0))<=halfLight)?weight*tr:0;
}

float2 cellPoint(uint cell,uint key) {
    float2 jitter=float2(dimension(key,0),dimension(key,1));
    return (float2(cell%16,cell/16)+jitter)/8-1;
}

// A lossless mirror at x=1. Sample a Lambertian direction from a random
// point in the receiver pixel and count reflected connections only.
float perfectMirror(uint pixel,uint key) {
    float2 p=(float2(pixel%32,pixel/32)+float2(dimension(key,2),dimension(key,3)))/32-.5f;
    float2 uv=disk(key);
    if (uv.x<=0 || dot(uv,uv)>=1) return 0;
    float3 d=float3(uv,sqrt(1-dot(uv,uv)));
    float t=(1-p.x)/d.x;
    if (t*d.z>=2) return 0;
    float2 end=p+t*d.xy+(2/d.z-t)*float2(-d.x,d.y);
    return all(abs(end)<=.75f)?1.f:0.f;
}

kernel void cameraPaths(constant Trial &q [[buffer(0)]], device float *film [[buffer(1)]],
                        uint pixel [[threadgroup_position_in_grid]],
                        uint lane [[thread_index_in_threadgroup]]) {
    threadgroup uint cdf[Lanes];
    threadgroup float sums[Lanes];
    float3 o=sensor(pixel);
    uint stream=scramble(q.seed)^(pixel<<20);
    // Each lane trains a cell with a separate stream. The CDF mixes
    // 7/8 of that empirical distribution with 1/8 uniform square area.
    if (q.mode==Guided || q.mode==CellNet) {
        uint hits=0;
        for (uint i=0;i<Pilot;++i) {
            uint key=scramble(stream^0x80000000u^(i*Lanes+lane));
            hits+=towardsLight(o,cellPoint(lane,key),q.lightX,false)>0;
        }
        cdf[lane]=hits;
        threadgroup_barrier(mem_flags::mem_threadgroup);
        for (uint start=1;start<Lanes;start*=2) {
            uint add=lane<start?0:cdf[lane-start];
            threadgroup_barrier(mem_flags::mem_threadgroup);
            cdf[lane]+=add;
            threadgroup_barrier(mem_flags::mem_threadgroup);
        }
        uint total=cdf[Lanes-1];
        threadgroup_barrier(mem_flags::mem_threadgroup);
        if (q.mode==CellNet) {
            // Integer allocations. At least 16 blocks guarantee at least
            // two draws in every cell. Normalise by the actual cell count.
            float p=total?float(cdf[lane])/total:float(lane+1)/Lanes;
            cdf[lane]=uint(round(q.blocks*((lane+1)*.125f+(.875f*Lanes)*p)));
        } else cdf[lane]=7*Lanes*cdf[lane]+max(total,1u)*(lane+1);
        threadgroup_barrier(mem_flags::mem_threadgroup);
    }
    float sum=0;
    for (uint block=0;block<q.blocks;++block) {
        uint index=block*Lanes+lane;
        uint key=scramble(stream^index);
        if (q.mode==Guided || q.mode==CellNet) {
            // Stratify the CDF without using the pilot draws in the estimate.
            uint total=cdf[Lanes-1]; // at most 8 * 256 * 2048
            uint jitter=mulhi(scramble(key+2*0x9e3779b9u),total);
            uint target=q.mode==CellNet?index:(lane*total+jitter)/Lanes;
            uint cell=0;
            for (uint stride=Lanes/2;stride;stride/=2)
                if (cdf[cell+stride-1]<=target) cell+=stride;
            uint base=cell?cdf[cell-1]:0;
            uint width=cdf[cell]-base;
            float2 p;
            if (q.mode==CellNet) {
                uint cellKey=scramble(stream^(cell<<12)^0x40000000u);
                p=(float2(cell%16,cell/16)+net(cellKey,index-base,0))/8-1;
            } else p=cellPoint(cell,key);
            float value=towardsLight(o,p,q.lightX,false);
            sum+=value*(4.f/(piM*Lanes))*float(cdf[Lanes-1])/width;
        } else if (q.mode==Mirror) {
            sum+=perfectMirror(pixel,key);
        } else if (q.mode==ConeNet) {
            sum+=towardsLight(o,polar(net(stream,index,0)),q.lightX,false);
        } else {
            sum+=towardsLight(o,disk(key),q.lightX,q.mode==CosinePath);
        }
    }
    sums[lane]=sum;
    for (uint i=Lanes/2;i;i/=2) {
        threadgroup_barrier(mem_flags::mem_threadgroup);
        if (lane<i) sums[lane]+=sums[lane+i];
    }
    if (!lane) film[pixel]=radiance*reflectance*sums[0]/(q.blocks*Lanes);
}

// The largest disk fits in the padded 128 mm square. Reject misses before
// conversion to integers, including near-horizontal outgoing directions.
int2 binOf(float2 p) { return int2(floor(p*250.f))+int(Bins/2); }
uint binKey(Photon p) {
    if (!p.power || !all(abs(float2(p.x,p.y))<.064f)) return Outside;
    int2 xy=binOf(float2(p.x,p.y));
    return uint(xy.y)*Bins+uint(xy.x);
}

kernel void clearBins(device atomic_uint *counts [[buffer(2)]],uint i [[thread_position_in_grid]]) {
    atomic_store_explicit(counts+i,0,memory_order_relaxed);
    if (!i) atomic_store_explicit(counts+Outside,0,memory_order_relaxed);
}

// The two pairs otherwise share direction numbers. Rotate the five index
// bits and mix bit 3 into bit 1 so every four-bit dyadic projection has
// two points in each cell. Preserve block boundaries and both 2D nets.
float4 emissionSample(uint stream,uint index) {
    uint rotated=((index&15u)<<1)|((index>>4)&1u);
    uint j=(index&~31u)|(rotated^((index&8u)>>2));
    return float4(net(stream,index,0),net(stream,j,2));
}

kernel void emissionCells(device uint4 *cells [[buffer(0)]],uint i [[thread_position_in_grid]]) {
    cells[i]=uint4(emissionSample(scramble(42u),i)*16);
}

kernel void emitPaths(constant Trial &q [[buffer(0)]], device atomic_uint *counts [[buffer(2)]],
                      device Photon *paths [[buffer(3)]],uint i [[thread_position_in_grid]]) {
    uint stream=scramble(q.seed),index=q.pass*q.batch+i;
    float4 sample=emissionSample(stream,index);
    float2 p=halfLight*(2*sample.zw-1);
    float3 o=float3(p+float2(q.lightX,0),2);
    float weight;
    float3 d=aim(o,polar(sample.xy),weight);
    float2 hit=0;
    float tr=throughBall(o,d,hit);
    // Factor out the on-axis incident power. The residual is bounded
    // by 1/sqrt(1-(.45/2)^2). Sum 65,536 terms exactly in unsigned 32 bits.
    uint power=uint(round(PowerScale*tr*weight*(4/(ball*ball))));
    Photon item={hit.x,hit.y,power,0};
    item.ticket=atomic_fetch_add_explicit(counts+binKey(item),1,memory_order_relaxed);
    paths[i]=item;
}

kernel void prefixBins(device uint *counts [[buffer(2)]],uint lane [[thread_index_in_threadgroup]]) {
    // A single threadgroup scans 256 independent four-bin runs.
    threadgroup uint ends[Lanes];
    uint4 sizes=uint4(counts[4*lane],counts[4*lane+1],counts[4*lane+2],counts[4*lane+3]);
    uint sum=sizes.x+sizes.y+sizes.z+sizes.w;
    ends[lane]=sum;
    threadgroup_barrier(mem_flags::mem_threadgroup);
    for (uint step=1;step<Lanes;step*=2) {
        uint add=lane<step?0:ends[lane-step];
        threadgroup_barrier(mem_flags::mem_threadgroup);
        ends[lane]+=add;
        threadgroup_barrier(mem_flags::mem_threadgroup);
    }
    uint offset=ends[lane]-sum;
    for (uint k=0;k<4;++k) {
        counts[4*lane+k]=offset;
        offset+=sizes[k];
    }
    if (lane==Lanes-1) counts[Outside]=offset;
}

kernel void sortBins(device const uint *starts [[buffer(2)]],device const Photon *paths [[buffer(3)]],
                     device Photon *sorted [[buffer(4)]],uint i [[thread_position_in_grid]]) {
    Photon p=paths[i];
    sorted[starts[binKey(p)]+p.ticket]=p;
}

kernel void mergeDisk(constant Trial &q [[buffer(0)]],device float *film [[buffer(1)]],
                      device const uint *starts [[buffer(2)]],device const Photon *sorted [[buffer(4)]],
                      uint pixel [[threadgroup_position_in_grid]],uint lane [[thread_index_in_threadgroup]]) {
    float2 x=sensor(pixel).xy;
    int2 lo=binOf(x-q.radius),hi=binOf(x+q.radius);
    uint power=0;
    for (int y=lo.y;y<=hi.y;++y) {
        uint stop=starts[y*Bins+hi.x+1];
        for (uint i=starts[y*Bins+lo.x]+lane;i<stop;i+=Lanes) {
            Photon p=sorted[i];
            float2 diff=x-float2(p.x,p.y);
            if (dot(diff,diff)<q.radius*q.radius) power+=p.power;
        }
    }
    threadgroup uint sums[Lanes];
    sums[lane]=power;
    for (uint i=Lanes/2;i;i/=2) {
        threadgroup_barrier(mem_flags::mem_threadgroup);
        if (lane<i) sums[lane]+=sums[lane+i];
    }
    if (!lane) {
        float flux=radiance*4*halfLight*halfLight*piM*ball*ball*.25f;
        float scale=(flux/q.batch/PowerScale)*(reflectance/piM)/(piM*q.radius*q.radius);
        float estimate=float(sums[0])*scale;
        film[pixel]=q.pass?film[pixel]+(estimate-film[pixel])/(q.pass+1):estimate;
    }
}
