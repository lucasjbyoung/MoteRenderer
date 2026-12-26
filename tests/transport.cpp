#include "../src/renderer.h"
#include "../src/fixture.h"
#include <cstdio>
#include <thread>

using namespace mote;
static constexpr double pi=3.141592653589793;
static void closeTo(double x,double y,double tol,const char *name) {
    if (!(std::abs(x-y)<tol)) {
        fprintf(stderr,"%s got %.10g expected %.10g within %.3g\n",name,x,y,tol);
        std::exit(1);
    }
}

static void furnace(Material m) {
    float3 n=vec(0,0,1);
    const float eta=m.ior;
    double integral=0,energy=0,sampled=0,accepted=0;
    // Axial view has rotational symmetry. Integrate independently of the sampler.
    constexpr uint count=262144;
    for (uint j=0;j<count;++j) {
        float z=(2.f*j+1)/count-1;
        auto e=evaluate(m,n,n,vec(sqrt(1-z*z),0,z),eta);
        integral+=e.pdf;
        energy+=e.value.x*(z<0?eta*eta:1);
        auto a=scatter(m,n,n,eta,dimension(j,0),dimension(j,1),dimension(j,2));
        accepted+=a.pdf>0;
        sampled+=a.weight.x*a.etaScale;
        check(finite3(a.weight) && a.weight.x>=0,"Bad furnace weight");
    }
    energy*=4*pi/count; integral*=4*pi/count;
    sampled/=count; accepted/=count;
    printf("Furnace kind=%u integral=%.7f sampled=%.7f pdf=%.7f accepted=%.7f\n",
           m.kind,energy,sampled,integral,accepted);
    closeTo(energy,sampled,.004,"energy quadrature");
    closeTo(integral,accepted,.004,"proposal normalization including rejection");
    check(energy>0 && energy<=1.0001 && sampled<=1.0001,"Energy gain");
    if (m.kind==Diffuse) closeTo(energy,1,1e-6,"white Lambert");
    if (m.kind==Conductor) closeTo(integral,1/(1+double(m.alpha)*m.alpha),1e-5,"axial GGX acceptance");
}

static void directLighting() {
    // Unit radiance, albedo 0.75, square half edge 1 at height 2.
    double truth=0;
    constexpr uint res=1024;
    for (uint i=0;i<res;i++) for (uint j=0;j<res;j++) {
        double x=(2.*i+1)/res-1,z=(2.*j+1)/res-1;
        double r2=4+x*x+z*z;
        truth+=.75*4/(pi*r2*r2)*4/(res*res);
    }
    auto s=room(1,1);
    s.geometry.instances={s.geometry.instances[1]};
    s.materials[0].color=vec(.75f);
    s.lights[0]={vec(0,2,0),vec(1,0,0),vec(0,0,1),vec(1)};
    s.settings.camera={vec(0,1,0),vec(0,-1,0),vec(.00001f,0,0),vec(0,0,-.00001f),0,0,0,0};
    s.settings.depth=1;
    for (uint start:{3u,1u}) {
        double early=0,late=0,mean=0;
        for (uint seed=0;seed<8;seed++) {
            s.settings.seed=seed*7919+7;
            s.settings.roulette=start;
            CpuRenderer r(s);
            r.pass(128);
            early+=std::pow(r.read()[0].x-truth,2);
            r.pass(16384-128);
            double value=r.read()[0].x;
            late+=std::pow(value-truth,2);
            mean+=value/8;
        }
        printf("MIS roulette=%u quadrature=%.8f mean=%.8f RMS 128=%.7f 16384=%.7f\n",
               start,truth,mean,sqrt(early/8),sqrt(late/8));
        closeTo(mean,truth,.0006,"MIS vs independent quadrature");
        check(late<early,"Mean did not converge");
    }
    // Split the square without changing projected area or green radiance.
    // Red and blue come from symmetric halves. Their integrals are each half.
    s.settings.roulette=3;
    s.settings.seed=42;
    s.lights={{vec(-.5f,2,0),vec(.5f,0,0),vec(0,0,1),vec(1,1,0)},
              {vec(.5f,2,0),vec(.5f,0,0),vec(0,0,1),vec(0,1,1)}};
    CpuRenderer split(s);
    split.pass(262144);
    auto rgb=split.read()[0];
    closeTo(rgb.x,truth/2,.001,"Left emitter");
    closeTo(rgb.y,truth,.0006,"Split emitter MIS");
    closeTo(rgb.z,truth/2,.001,"Right emitter");
    // A dark opaque rectangle covers all paths from the receiver to either light.
    s.lights.push_back({vec(0,1.5f,0),vec(1,0,0),vec(0,0,1),vec(0)});
    CpuRenderer blocked(s);
    blocked.pass(16384);
    check(length_squared(blocked.read()[0])==0,"Light leaked through dark emitter");
    s.settings.camera.forward=vec(0,1,0);
    s.settings.camera.up=-s.settings.camera.up;
    s.lights.back().emission=vec(3,4,5);
    CpuRenderer nearest(s);
    nearest.pass(32);
    check(length_squared(nearest.read()[0]-vec(3,4,5))==0,"Primary nearest light");
    s.lights.back().v=-s.lights.back().v;
    CpuRenderer back(s);
    back.pass(32);
    check(length_squared(back.read()[0])==0,"Light backface leak");
    printf("Split emitter RGB %.8f %.8f %.8f, occlusion and nearest front/back PASS\n",rgb.x,rgb.y,rgb.z);
}
static void validateInputs() {
    for (int i=0;i<9;i++) {
        auto s=room();
        if (!i) s.geometry.indices[0]=1000;
        if (i==1) s.geometry.instances[0].x=vec(0);
        if (i==2) s.geometry.vertices[0].z=NAN;
        if (i==3) s.materials[0].color.x=1.1f;
        if (i==4) s.settings.camera.up=s.settings.camera.right;
        if (i==5) s.settings.width=0;
        if (i==6) s.lights.clear();
        if (i==7) s.lights.resize(65,s.lights[0]);
        if (i==8) s.lights[0].emission.x=-1;
        bool failed=false;
        try {s.validate();} catch (const std::runtime_error &) {failed=true;}
        check(failed,"Invalid scene accepted");
    }
    // Synchronize cancellation between finishing work and attempting publication.
    struct Mock final:Renderer {
        using Renderer::Renderer;
        bool published=false;
        bool run(Settings) override { std::thread t([this]{cancel();}); t.join(); return true; }
        void geometryPass(GeometryFilm &) override {}
        void publish() override {published=true;}
        const float3 *front() const override {return nullptr;}
        const Moment *moments() const override {return nullptr;}
    } test(room());
    check(!test.pass(1) && !test.published,"Stale completion");
}
static void projections() {
    for (uint seed=0;seed<8;seed++) for (uint dim:{0u,2u}) {
        for (uint n=1;n<=32;n*=2) for (uint width=1;width<=n;width*=2) {
            uint occupied=0;
            for (uint i=0;i<n;i++) {
                float u=stratified(seed,i,dim,scramble(i)),v=stratified(seed,i,dim+1,scramble(i));
                check(u>=0 && u<1 && v>=0 && v<1,"Unit square");
                uint cell=uint(u*width)+width*uint(v*(n/width));
                check(!(occupied&(1u<<cell)),"Duplicate dyadic sample cell");
                occupied|=1u<<cell;
            }
        }
    }
}
static void lightSelection() {
    // The first light selector and its two UV dimensions form a (1,m,3)
    // net. Every dyadic box of volume 2/N must contain exactly two points.
    for (uint seed=0;seed<8;seed++) for (uint n=2;n<=32;n*=2) {
        uint mask=0;
        for (uint i=0;i<n;++i) {
            uint k=uint(n*stratified(seed,i,453,scramble(i)));
            check(k<n && !(mask&(1u<<k)),"Repeated light selection stratum");
            mask|=1u<<k;
        }
        for (uint x=1;x<=n/2;x*=2) for (uint y=1;y<=n/(2*x);y*=2) {
            uint z=n/(2*x*y),counts[16]={};
            for (uint i=0;i<n;++i) {
                auto cell=[&](uint width,uint d){return uint(width*stratified(seed,i,d,scramble(i)));};
                uint index=cell(x,2)+x*(cell(y,3)+y*cell(z,453));
                check(index<n/2 && ++counts[index]<=2,"Unbalanced light selection and UV");
            }
        }
    }
    auto s=room();
    auto light=s.lights.front();
    s.lights.resize(64,light);
    for (auto &l:s.lights) l.emission=vec(0);
    auto verify=[&]() {
        auto distribution=lightDistribution(s);
        Tables data{};
        data.distribution=&distribution;
        double total=0;
        for (uint i=0;i<distribution.count;++i) {
            float end=distribution.end[i],mass=distribution.probability[i];
            check(selectLight(data,end-mass)==i && selectLight(data,end-0x1p-24f)==i,"CDF endpoints");
            total+=mass;
        }
        check(total==1,"Light mass");
        return distribution.probability[0];
    };
    check(verify()==1.f/64,"Dark light fallback");
    s.lights[0].emission=vec(1.e30f);
    check(verify()==.875f+.125f/64,"Uniform light support");
    s.uniformLights=true;
    check(verify()==1.f/64,"Uniform choice");
    s.uniformLights=false;
    s.lights={light,light};
    s.lights[0].u*=3;
    closeTo(verify(),.875*.75+.125*.5,1.e-6,"Area contribution to power");
    puts("Light net, selection masses and endpoints PASS");
}
static void lens() {
    auto c=room().settings.camera;
    c.shiftX=.25f;
    c.shiftY=-.125f;
    auto shifted=primary(c,.15f,-.125f,0,0);
    check(length(shifted.d-normalize(c.forward+.4f*c.right-.25f*c.up))<1.e-6f,"Shifted principal point");
    c.radius=.125f;
    c.focus=3.5f;
    float3 ideal=c.eye+c.focus*(c.forward+.4f*c.right-.25f*c.up);
    double second=0;
    for (uint i=0;i<4096;i++) {
        auto ray=primary(c,.15f,-.125f,(float(i)+.5f)/4096,dimension(i,3));
        float3 focus=ray.o+c.focus/dot(ray.d,c.forward)*ray.d;
        check(length(focus-ideal)<2e-6f && length(ray.o-c.eye)<=c.radius,"Lens focus or pupil");
        second+=length_squared(ray.o-c.eye);
    }
    closeTo(second/4096,c.radius*c.radius/2,1e-8,"uniform disk");
}
static void medium() {
    constexpr int steps=65536;
    for (float g:{-.85f,0.f,.00001f,.65f,.9f}) {
        double integral=0,moment=0,sampled=0;
        for (int i=0;i<steps;i++) {
            double u=(i+.5)/steps,c=2*u-1,density=phaseHG(c,g);
            integral+=density;
            moment+=c*density;
            sampled+=phaseCosine(u,g);
        }
        closeTo(integral*4*pi/steps,1,2.e-5,"Phase integral");
        closeTo(moment*4*pi/steps,g,2.e-5,"Phase first moment");
        closeTo(sampled/steps,g,2.e-5,"Phase sample mean");
    }
    // A 2 m segment viewed straight through pure absorption.
    auto s=fogRoom(1,1);
    s.lights[0]={vec(0,3,0),vec(1,0,0),vec(0,0,1),vec(1)};
    s.settings.camera={vec(0,1,0),vec(0,1,0),vec(.00001f,0,0),vec(0,0,.00001f),0,0,0,0};
    s.geometry.instances={s.geometry.instances[1]};
    s.settings.medium={.5f,0,0,0,{},{}};
    CpuRenderer r(s);
    r.pass(262144);
    float observed=r.read()[0].x;
    closeTo(observed,std::exp(-1.),.005,"Beer survival");
    printf("HG moments and Beer expected=%.8f measured=%.8f PASS\n",std::exp(-1.),observed);
}

int main() {
    medium();
    lens();
    projections();
    lightSelection();
    closeTo(fresnel(1,1.5f),.04,1e-7,"normal Fresnel");
    closeTo(fresnel(.5f,1/1.5f),1,1e-7,"TIR");
    float3 n=vec(0,0,1),v=vec(.6f,0,.8f);
    Material glass={vec(1),0,1.5f,Dielectric,0};
    auto t=scatter(glass,n,v,1.5f,.4,.6,.9);
    closeTo(t.direction.x,-.4,1e-6,"Snell");
    closeTo(t.weight.x,1/2.25,1e-6,"radiance eta");
    closeTo(scatter(glass,n,-t.direction,1/1.5f,.4,.6,.9).weight.x*t.weight.x,1,1e-6,"slab");
    for (uint kind:{Diffuse,Conductor,Dielectric}) {
        Material m{vec(1),.36f,kind==Dielectric?1.5f:1.f,kind,0};
        furnace(m);
        float3 a=normalize(vec(1,0,.00001f)),b=normalize(vec(-1,.2f,.3f));
        auto p=evaluate(m,n,a,b,m.ior),q=evaluate(m,n,b,a,m.ior);
        closeTo(p.value.x/b.z,q.value.x/a.z,1e-4,"grazing reciprocity");
    }
    directLighting();
    validateInputs();
    puts("Transport and publication PASS");
}
