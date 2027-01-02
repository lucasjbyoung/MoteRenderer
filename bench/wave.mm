// Isolated water intersection experiment. No renderer or host dependencies.
#include "../src/metal.h"
#include "wave.h"
#include "wave_retry.h"
#include "wave_reference.h"
#include <cstring>

using namespace mote;
using reference::Profile;

static WaveField lake(double frame) {
    // Alpenglow coordinates use d = -z. Phase speed is in signed turns per loop.
    WaveField f={{{1.6f,-11,.0016f,7},{-3.8f,-8.9f,.0016f,6},
                  {4.35f,-14,.0011f,8},{6.8f,-16,.00087f,8},
                  {.93f,-5,.0027f,4},{-5,-5.4f,.0013f,5},
                  {-.41f,-2.1f,.004f,3},{1.1f,2,.0021f,-3}},8};
    double time=std::fmod(frame,96.);
    if (time<0) time+=96.;
    for (auto &k:f.terms) k.w=float(2*M_PI*std::remainder(k.w*time/96.,1.));
    return f;
}

static WaveRay camera(uint x,uint y,uint field) {
    double u=(x+.5)/384-1,v=1-(y+.5)/216;
    double cy=std::cos(.053),sy=std::sin(.053);
    return {{0,1.15f,0},vec(.672*u,sy+.378*cy*v,-cy+.378*sy*v),0,120,field};
}

struct Experiment {
    std::vector<WaveField> fields;
    std::vector<WaveRay> rays;
    std::vector<reference::WaveHitPoint> truth;
    std::vector<WaveResult> cpu,gpu;
    double medianMs=0;
    uint add(WaveField f) {
        check(f.count>0 && f.count<=8,"Invalid probe field");
        for (uint i=0;i<f.count;i++) {
            auto w=f.terms[i];
            check(std::abs(w.x)<=32 && std::abs(w.y)<=32 && w.z>=0 && w.z<=1 &&
                  std::abs(w.w)<=2*M_PI,"Out of range probe harmonic");
        }
        fields.push_back(f);
        return uint(fields.size()-1);
    }
    void run(Device &dev,Pipeline pipe,bool reference=true) {
        // Keep phase reduction and the Metal constant buffer within the
        // tested range. This experiment has no scene input.
        check(fields.size()*sizeof(WaveField)<=65536,"Too many probe fields");
        for (auto r:rays)
            check(r.field<fields.size() && length(r.origin)<256 && length(r.direction)<16 &&
                  r.nearT>=0 && r.farT>=r.nearT && r.farT<=1024,"Out of range probe ray");
        auto input=dev.upload(rays),surfaces=dev.upload(fields);
        auto output=dev.allocate(rays.size()*sizeof(WaveResult));
        auto draw=[&]() {
            auto cmd=[dev.queue commandBuffer];
            auto enc=[cmd computeCommandEncoder];
            [enc setBuffer:input offset:0 atIndex:0];
            [enc setBuffer:surfaces offset:0 atIndex:1];
            [enc setBuffer:output offset:0 atIndex:2];
            dispatch(enc,pipe,rays.size());
            return finish(cmd);
        };
        gpu.resize(rays.size());
        draw();
        std::memcpy(gpu.data(),output.contents,output.length);
        std::vector<double> timing;
        for (int i=0;i<9;i++) {
            timing.push_back(draw());
            check(!std::memcmp(gpu.data(),output.contents,output.length),"Unstable Metal wave result");
        }
        std::sort(timing.begin(),timing.end());
        medianMs=timing[4];
        cpu.resize(rays.size());
        auto start=Time::now();
        for (size_t i=0;i<rays.size();i++) cpu[i]=firstWave(rays[i],fields[rays[i].field]);
        printf("%zu rays, CPU %.3f ms, Metal median %.4f ms, exact Metal replay\n",rays.size(),ms(start),timing[4]);
        if (reference) for (auto r:rays) truth.push_back(Profile(r,fields[r.field]).first());
    }
    void report(const char *name,const std::vector<WaveResult> &out,double maxMm,double maxNormal) const {
        uint unresolved=0,wrong=0,maxSteps=0,retried=0,longest=0;
        double slopeError=0,totalSteps=0;
        std::vector<double> delta;
        size_t worst=0;
        double peak=-1;
        for (size_t i=0;i<out.size();i++) {
            auto hit=out[i];
            auto correct=truth[i];
            totalSteps+=hit.steps;
            maxSteps=std::max(maxSteps,hit.steps);
            retried+=hit.retries!=0;
            longest=std::max(longest,hit.retries);
            check(hit.retries<=224 && hit.steps-hit.retries<=96,"Wave step budget exceeded");
            if (hit.status==WaveUnresolved) { unresolved++; continue; }
            if ((correct.t>=0)!=(hit.status==WaveHit)) { wrong++; continue; }
            if (hit.status!=WaveHit) continue;
            check(std::isfinite(hit.t) && finite3(vec(hit.nx,hit.ny,hit.nz)) &&
                  hit.t>=rays[i].nearT && hit.t<rays[i].farT,"Invalid wave hit");
            double diff=std::abs(hit.t-correct.t);
            if (diff>peak) { peak=diff; worst=i; }
            delta.push_back(diff*1000);
            slopeError=std::max(slopeError,length(double3{hit.nx,hit.ny,hit.nz}-correct.normal));
        }
        std::sort(delta.begin(),delta.end());
        check(!delta.empty(),"Expected hits");
        printf("%s unresolved=%u wrong=%u retries=%u longest=%u steps=%.2f max=%u normal error=%.8g depth mm median=%.6f p95=%.6f max=%.6f ray=%zu\n",
               name,unresolved,wrong,retried,longest,totalSteps/out.size(),maxSteps,slopeError,delta[delta.size()/2],
               delta[delta.size()*95/100],delta.back(),worst);
        check(!wrong && !unresolved && delta.back()<maxMm && slopeError<maxNormal,
              "First wave intersection exceeded reference bounds");
    }
};

// Launch from the independent primary hit, not from either measured result.
// The 20 micrometre offset is part of this test, not a general ray bias.
static void secondary(Device &dev,Pipeline pipe,const Experiment &crop) {
    Experiment reflected,refracted,shadow;
    reflected.fields=refracted.fields=shadow.fields=crop.fields;
    auto narrow=[](double3 p) { return vec(p.x,p.y,p.z); };
    auto wide=[](float3 p) { return double3{p.x,p.y,p.z}; };
    auto sun=simd_normalize(double3{.35,.003,-1});
    constexpr double eta=1/1.333;
    for (size_t i=0;i<crop.rays.size();i+=2) {
        if ((i/192)%2) continue;
        auto eye=crop.rays[i];
        auto hit=crop.truth[i];
        check(hit.t>=0,"Expected a primary water contact");
        auto point=wide(eye.origin)+hit.t*wide(eye.direction);
        auto n=hit.normal,d=simd_normalize(wide(eye.direction));
        double c=-simd_dot(d,n);
        auto bounce=d+2*c*n;
        auto wet=eta*d+(eta*c-std::sqrt(1-eta*eta*(1-c*c)))*n;
        auto air=narrow(point+2e-5*n);
        reflected.rays.push_back({air,narrow(bounce),0,40,eye.field});
        refracted.rays.push_back({narrow(point-2e-5*n),narrow(wet),0,40,eye.field});
        shadow.rays.push_back({air,narrow(sun),0,5,eye.field});
    }
    reflected.run(dev,pipe);
    reflected.report("CPU reflected",reflected.cpu,.02,3e-5);
    reflected.report("Metal reflected",reflected.gpu,.02,3e-5);
    refracted.run(dev,pipe);
    for (size_t i=0;i<refracted.rays.size();i++)
        check(refracted.truth[i].t<0 && refracted.cpu[i].status==WaveMiss &&
              refracted.gpu[i].status==WaveMiss,"Unexpected water recrossing");
    shadow.run(dev,pipe);
    shadow.report("CPU finite shadow",shadow.cpu,.025,3e-5);
    shadow.report("Metal finite shadow",shadow.gpu,.025,3e-5);
}

// Unlike chord subdivision, the inverse sine reference includes even
// multiplicity roots and distinguishes an excluded upper endpoint.
static void stationary(Device &dev,Pipeline pipe) {
    Experiment chart;
    for (float4 w:{float4{1,0,1,0},float4{-1.25f,.75f,.375f,.25f}}) {
        uint field=chart.add({{w},1});
        for (int sign:{-1,1}) for (int j=-256;j<=256;++j) {
            float h=w.z;
            for (int k=0;k<std::abs(j);k++) h=std::nextafter(h,j<0?0.f:2.f);
            float3 o=field?vec(.75f,sign*h,.25f):vec(0,sign*h,0);
            float3 d=field?vec(-sign,0,sign):vec(sign,0,0);
            double start=double(w.x)*o.x+double(w.y)*o.z+w.w;
            double rate=double(w.x)*d.x+double(w.y)*d.z;
            std::vector<double> roots;
            if (h<=w.z) {
                double theta=std::asin(double(o.y)/w.z);
                for (int k=-3;k<=3;++k) for (double phase:{theta,M_PI-theta}) {
                    double t=(phase+2*M_PI*k-start)/rate;
                    if (t>=0 && t<5) roots.push_back(t);
                }
                std::sort(roots.begin(),roots.end());
            }
            auto add=[&](float nearT,float farT) {
                chart.rays.push_back({o,d,nearT,farT,field});
                reference::WaveHitPoint expected;
                for (double t:roots) if (t>=nearT && t<farT) {
                    expected.t=t;
                    double c=w.z*std::cos(start+t*rate);
                    expected.normal=simd_normalize(double3{-c*w.x,1,-c*w.y});
                    break;
                }
                chart.truth.push_back(expected);
            };
            add(0,5);
            if (roots.empty()) continue;
            float r=float(roots.front());
            for (float cut:{std::nextafter(r,0.f),r,std::nextafter(r,5.f)}) {
                add(0,cut);
                add(cut,5);
            }
        }
    }
    chart.run(dev,pipe,false);
    chart.report("CPU stationary",chart.cpu,.0006,1e-6);
    chart.report("Metal stationary",chart.gpu,.0006,1e-6);
}

#include "wave_film.h"

int main(int argc,char **argv) { @autoreleasepool { try {
    Device dev(@[@"src/trace.h",@"bench/wave.h",@"bench/wave_retry.h",@"bench/wave.metal"],@".");
    auto pipe=dev.pipeline(@"waveProbe");
    if (argc==2 && !std::strcmp(argv[1],"--film")) {
        film::compare(dev,pipe);
        film::shutter(dev,pipe);
        return 0;
    }
    check(argc==1,"Usage: build/wave-probe [--film]");
    Experiment crop;
    for (int f:{0,1,2,45,46,47}) {
        uint field=crop.add(lake(f));
        for (uint y=252;y<336;++y) for (uint x=400;x<592;++x) crop.rays.push_back(camera(x,y,field));
    }
    crop.run(dev,pipe);
    crop.report("CPU",crop.cpu,.02,2e-5);
    crop.report("Metal",crop.gpu,.02,2e-5);
    constexpr uint i=(4*84+14)*192+54;
    printf("Crest %.10f %.10f %.10f\n",crop.truth[i].t,crop.cpu[i].t,crop.gpu[i].t);
    check(std::abs(crop.truth[i].t-32.504302482)<.00002,"Missing first ripple at frame 46");
    secondary(dev,pipe,crop);
    Experiment bounds;
    uint lakeID=bounds.add(lake(46));
    auto ray=camera(454,266,lakeID);
    for (float t:{0.f,32.507f,32.55f,32.8f}) {
        ray.nearT=t;
        bounds.rays.push_back(ray);
    }
    ray.nearT=0;
    ray.farT=32.503f;
    bounds.rays.push_back(ray);
    uint sine=bounds.add({{{2,0,.1f,0}},1});
    // Clipped intervals, travel below the sheet and a horizontal ray.
    for (int sign:{-1,1}) for (int j=-80;j<=80;j++) {
        bounds.rays.push_back({vec(.017f*j,sign*.3f,0),vec(.1f*j,-sign*.63f,0),0,1,sine});
    }
    bounds.rays.push_back({vec(.2f,0,0),vec(1,0,0),0,2,sine});
    bounds.rays.push_back({vec(.2f,.12f,0),vec(1,0,0),0,2,sine});
    bounds.rays.push_back({vec(0,.25f,0),vec(0,-2,0),0,1,sine});
    // The full loop exposes a shallow contact and a rounded advance
    // beyond the first root that the six-frame crop alone does not see.
    bounds.rays.push_back(camera(555,253,bounds.add(lake(37))));
    bounds.rays.push_back(camera(419,258,bounds.add(lake(79))));
    // Rays through a full period, reversed time and midpoint shutter poses.
    for (double t:{0.,96.,-96.,46.,-50.,45.625,45.875,46.125,46.375}) {
        uint field=bounds.add(lake(t));
        for (uint x=400;x<592;++x) bounds.rays.push_back(camera(x,267,field));
    }
    bounds.run(dev,pipe);
    for (auto output:{&bounds.cpu,&bounds.gpu}) {
        bounds.report(output==&bounds.cpu?"CPU controls":"Metal controls",*output,.025,3.e-5);
        auto p=output->data();
        check(p[0].t>32.504f && p[0].t<32.505f && p[1].t>32.511f && p[1].t<32.512f &&
              p[2].t>32.712f && p[2].t<32.714f && p[3].status==WaveMiss && p[4].status==WaveMiss,
              "Clipped crest lost a crossing");
        size_t start=output->size()-9*192;
        for (uint k:{1u,2u,4u}) {
            uint ref=k==4?3:0;
            check(!memcmp(p+start+k*192,p+start+ref*192,192*sizeof(*p)),"Wave phase wrapping changed");
        }
    }
    // Move both endpoints across all three contacts one float at a time.
    Experiment clipped;
    clipped.fields=bounds.fields;
    auto clip=[&](WaveRay eye,float offset) {
        eye.nearT=offset;
        double depth=Profile(eye,clipped.fields[eye.field]).first().t;
        check(depth>offset && depth<eye.farT,"Expected crest crossing");
        float spacing=std::nextafter(float(depth),eye.farT)-float(depth);
        for (int j=-4;j<=4;++j) {
            float t=float(depth)+j*spacing;
            clipped.rays.push_back({eye.origin,eye.direction,offset,t,eye.field});
            clipped.rays.push_back({eye.origin,eye.direction,t,eye.farT,eye.field});
        }
    };
    for (float offset:{0.f,32.507f,32.55f}) clip(camera(454,266,lakeID),offset);
    clip(camera(555,253,clipped.add(lake(37))),0);
    clip(camera(419,258,clipped.add(lake(79))),0);
    clipped.run(dev,pipe);
    clipped.report("CPU clipped",clipped.cpu,.025,3e-5);
    clipped.report("Metal clipped",clipped.gpu,.025,3e-5);
    stationary(dev,pipe);
    // An exact tangency and a cancelling field with a long horizontal path.
    // Never return the last iterate as a valid hit or an unverified miss.
    Experiment difficult;
    uint tangent=difficult.add({{{1,0,1,0}},1});
    uint cancelling=difficult.add({{{2,0,1,0},{-2,0,1,0}},2});
    uint flat=difficult.add({{{1,0,0,0}},1});
    difficult.rays.push_back({vec(0,1,0),vec(1,0,0),0,2,tangent});
    difficult.rays.push_back({vec(0,.01f,0),vec(1,0,0),0,10,cancelling});
    difficult.rays.push_back({vec(0,.01f,0),vec(1,0,0),0,1000,cancelling});
    difficult.rays.push_back({vec(0,.5f,0),vec(0,-1,0),0,.5f,flat});
    difficult.rays.push_back({vec(0,-.5f,0),vec(0,1,0),.5f,1,flat});
    difficult.rays.push_back({vec(0,0,0),vec(1,0,0),0,1,flat});
    for (int i=0;i<2;i++) {
        auto r=difficult.rays[i];
        check(marchWave(r,difficult.fields[r.field]).status==WaveUnresolved,"Expected ambiguous march");
    }
    difficult.run(dev,pipe,false);
    for (auto p:{&difficult.cpu,&difficult.gpu}) {
        check((*p)[0].status==WaveHit && std::abs((*p)[0].t-M_PI_2)<1e-7 &&
              (*p)[1].status==WaveMiss,"Stationary contact or cancelling field");
        auto limit=(*p)[2];
        check(limit.status==WaveUnresolved && limit.t==-1 && limit.retries==224 &&
              limit.steps==320,"Exhausted search must remain unresolved");
        check((*p)[3].status==WaveMiss && (*p)[4].status==WaveHit && (*p)[4].t==.5f &&
              (*p)[4].ny==1 && (*p)[5].status==WaveUnresolved,"Flat water endpoints");
    }
    puts("First crest, submerged exits, clipping, loop, shutter and explicit unresolved status PASS");
    return 0;
} catch (const std::exception &e) { fprintf(stderr,"%s\n",e.what()); return 1; } } }
