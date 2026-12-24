#include "output.h"
#include "renderer.h"
#include "fixture.h"
#include <cstring>

using namespace mote;
static double mean(const Pixels &p) {
    double sum=0;
    for (auto v:p) {
        check(finite3(v) && simd_reduce_min(v)>=0,"Bad film");
        sum+=v.x+v.y+v.z;
    }
    return sum/(p.size()*3);
}
static double error(const Pixels &a,const Pixels &b) {
    check(a.size()==b.size(),"Frame extent");
    double norm=0,delta=0;
    for (size_t i=0;i<a.size();i++) {
        norm+=length_squared(a[i]);
        delta+=length_squared(a[i]-b[i]);
    }
    return sqrt(delta/norm);
}
static Pixels render(const Snapshot& scene,bool gpu,uint count,bool test) {
    auto make=[&]()->std::unique_ptr<Renderer> {
        if (gpu) return metalRenderer(scene,"src");
        return std::make_unique<CpuRenderer>(scene);
    };
    auto start=Clock::now();
    auto r=make();
    auto ready=Clock::now();
    check(r->pass(1),"First sample");
    double first=elapsed(start);
    for (uint done=1;done<count;done+=32)
        check(r->pass(std::min(32u,count-done)),"Progressive pass");
    auto film=r->read();
    double time=elapsed(ready),value=mean(film);
    printf("%s first=%.3f ms integration+read=%.3f ms spp=%u mean=%.8f\n",gpu?"Metal":"CPU",1000*first,1000*time,count,value);
    if (test) {
        check(std::abs(value-.33303767)<.0005,"Room energy drift");
        r->cancel();
        check(!r->pass(1) && error(film,r->read())==0,"Cancelled frame changed");
        auto repeat=make();
        check(repeat->pass(count) && error(film,repeat->read())==0,"Sample scheduling mismatch");
        puts("Split vs single and cancellation PASS");
    }
    return film;
}
int main(int argc,char **argv) { @autoreleasepool { try {
    std::string mode=argc>1?argv[1]:"--check";
    check(argc<=2 && (mode=="--cpu" || mode=="--metal" || mode=="--check" || mode=="--preview" || mode=="--lens" || mode=="--fog"),
          "usage: build/mesh [--cpu|--metal|--check|--preview|--lens|--fog]");
    bool lens=mode=="--lens",fog=mode=="--fog",preview=mode=="--preview" || lens || fog,both=mode=="--check";
    Snapshot s=preview?room(640,480):room();
    if (fog) s=fogRoom(640,480);
    if (lens) { s.settings.camera.radius=.16f; s.settings.camera.focus=4.0f; }
    Pixels cpu,gpu;
    if (both || mode=="--cpu") cpu=render(s,false,32,both);
    if (mode!="--cpu") gpu=render(s,true,preview?256:32,both);
    if (both) {
        double rel=error(cpu,gpu);
        printf("Room relative linear L2 %.8f\n",rel);
        check(rel<0.01,"Room CPU/Metal disagreement");
        Snapshot aperture=room(80,60);
        aperture.settings.camera.radius=.16f;
        aperture.settings.camera.focus=4;
        auto lensCpu=render(aperture,false,32,false);
        auto lensGpu=render(aperture,true,32,false);
        double lensError=error(lensCpu,lensGpu);
        printf("Thin lens relative linear L2 %.8f\n",lensError);
        check(lensError<.01,"Lens CPU/Metal disagreement");
        auto mist=fogRoom(80,60);
        auto fogCpu=render(mist,false,32,false);
        auto fogGpu=render(mist,true,32,false);
        double fogError=error(fogCpu,fogGpu);
        printf("Fog relative linear L2 %.8f\n",fogError);
        check(fogError<.01,"Fog CPU/Metal disagreement");
    }
    save(gpu.empty()?cpu:gpu,s.settings.width,s.settings.height,fog?"build/fog":lens?"build/lens":preview?"build/preview":"build/room");
    return 0;
} catch (const std::exception &e) { fprintf(stderr,"%s\n",e.what()); return 1; } } }
