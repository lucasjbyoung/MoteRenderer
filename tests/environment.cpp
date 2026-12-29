#include "../src/renderer.h"
#include <cstdio>
using namespace mote;
static constexpr double pi=3.141592653589793;

int main() {
    Environment env;
    env.width=8; env.height=6;
    for (uint y=0;y<env.height;++y) for (uint x=0;x<env.width;++x)
        env.pixels.push_back(vec(float(1+x+y*env.width),.1f,0));
    env.pixels[0]=vec(0);
    env.pixels.back()=vec(1.e8f);
    for (uint mode:{Luminance,UniformSphere}) for (float angle:{0.f,90.f,-179.f}) {
        LightDistribution d{};
        env.rotation=angle; env.mode=mode;
        auto cells=env.prepare(d);
        Tables t{};
        t.distribution=&d; t.sky=cells.data();
        double integral=0;
        float start=0;
        for (uint i=0;i<cells.size();++i) {
            auto c=cells[i];
            uint row=i/env.width;
            double area=2*pi/env.width*(cos(row*pi/env.height)-cos((row+1)*pi/env.height));
            integral+=c.pdf*area;
            check(c.pdf>0 && c.end>start,"Zero sky probability");
            for (float pick:{start,c.end-0x1p-24f}) {
                float3 l;
                auto sample=skySample(t,pick,.33f,.6f,l);
                check(std::abs(length(l)-1)<1.e-6f && sample.end==c.end,"Incorrect CDF boundary");
                auto lookup=skyLookup(t,l);
                check(lookup.end==c.end && lookup.pdf==sample.pdf,"Environment sample / lookup disagreement");
            }
            start=c.end;
        }
        check(std::abs(integral-1)<1.e-6 && start==1,"Environment normalization");
        // Centre of a known cell, independent of the sampler.
        double phi=(2*2.5/env.width-1)*pi+angle*pi/180;
        auto known=skyLookup(t,vec(sin(phi),.1,-cos(phi)));
        check(known.value.x==19,"Sky orientation");
        check(skyLookup(t,vec(0,1,0)).end<=cells[7].end &&
              skyLookup(t,vec(0,-1,0)).end>cells[39].end,"Pole lookup");
    }
    // An odd width makes the scaled selector mass exceed float precision.
    Environment odd{3,1,1,0,Luminance,{vec(5),vec(1),vec(1)}};
    LightDistribution distribution{};
    const auto first=odd.prepare(distribution).front();
    const double area=4*pi/3;
    check(first.pdf==float(first.end/area),"Sky PDF rounded before division by cell area");
    puts("Sky CDF edge mass, support, normalization, poles, rotation and MIS lookup PASS");
    Snapshot s;
    s.geometry.add({vec(-5,0,-5),vec(-5,0,5),vec(5,0,5),vec(5,0,-5)},{0,1,2,0,2,3});
    s.geometry.instances.push_back({vec(1,0,0),vec(0,1,0),vec(0,0,1),vec(0),0,0,255,0});
    s.settings={{vec(0,1,0),vec(0,-1,0),vec(.5,0,0),vec(0,0,-.5),0,0,0,0},8,8,42,1,3,0,0,0,{}};
    s.materials={{vec(.75,.5,.25),0,1,Diffuse,0}};
    s.environment={1,1,1,0,Luminance,{vec(2,1,.5)}};
    for (uint mode:{Luminance,BsdfOnly}) {
        s.environment.mode=mode;
        CpuRenderer r(s),split(s);
        r.pass(4096); split.pass(7); split.pass(4089);
        auto frame=r.read(),second=split.read();
        float3 mean=vec(0);
        for (size_t i=0;i<frame.size();++i) {
            check(length(frame[i]-second[i])==0,"Environment split film");
            mean+=frame[i]/float(frame.size());
        }
        printf("Sky furnace mode %u mean %.8f %.8f %.8f\n",mode,mean.x,mean.y,mean.z);
        check(length(mean-vec(1.5f,.5f,.125f))<(mode==Luminance?.005f:1.e-6f),"Sky furnace");
    }
    // An opaque, unlit rectangle covers the entire plane from above to
    // near grazing. It must block both explicit and BSDF connections.
    s.environment.mode=Luminance;
    s.lights={{vec(0,2,0),vec(1.e5f,0,0),vec(0,0,1.e5f),vec(0)}};
    CpuRenderer dark(s);
    dark.pass(128);
    for (auto p:dark.read()) check(length(p)==0,"Light leaked through rectangle");
    puts("Sky MIS, split film and rectangle visibility PASS");
}
