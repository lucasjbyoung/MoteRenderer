// Optional diagnostic, never a build gate. Read RGB as float before display.
#include "../usd/translate.h"
#include "../src/renderer.h"
#include <pxr/usd/usd/stage.h>
#include <pxr/usdImaging/usdImaging/sceneIndices.h>
#include <ImfInputFile.h>
#include <ImfFrameBuffer.h>
#include <ImfHeader.h>
#include <chrono>

PXR_NAMESPACE_USING_DIRECTIVE
using namespace mote;
using Clock=std::chrono::steady_clock;
static double ms(Clock::time_point t) {return std::chrono::duration<double,std::milli>(Clock::now()-t).count();}
static constexpr uint w=160,h=120;
void writeUsdFrame(const Pixels &,uint,uint,const char *);

static Pixels read(const char *path) {
    Imf::InputFile file(path);
    auto box=file.header().dataWindow();
    check(box.min.x==0 && box.min.y==0 && box.max.x==w-1 && box.max.y==h-1,"Unmatched windows");
    Pixels pixels(w*h);
    Imf::FrameBuffer fb;
    const char *names[]={"R","G","B"};
    for (uint c=0;c<3;c++)
        fb.insert(names[c],Imf::Slice(Imf::FLOAT,(char*)pixels.data()+c*sizeof(float),sizeof(float3),sizeof(float3)*w));
    file.setFrameBuffer(fb);
    file.readPixels(0,h-1);
    return pixels;
}
static void score(const char *label,const Pixels &pixels,const Pixels &reference) {
    double total=0,error=0,norm=0;
    for (size_t i=0;i<pixels.size();i++) {
        auto p=pixels[i];
        check(finite3(p),"Nonfinite color");
        total+=p.x+p.y+p.z;
        error+=length_squared(p-reference[i]);
        norm+=length_squared(reference[i]);
    }
    printf("%s mean=%.8f relativeL2=%.7f\n",label,total/(3*pixels.size()),sqrt(error/norm));
}
int runUsd(int,char **) {
    UsdImagingCreateSceneIndicesInfo info;
    info.stage=UsdStage::Open("fixtures/studio.usda");
    check(bool(info.stage),"Studio missing");
    auto indices=UsdImagingCreateSceneIndices(info);
    auto scene=translate(indices.finalSceneIndex,w,h);
    auto tick=Clock::now();
    MetalCache cache("src");
    Pixels film;
    for (uint count:{1,32,32}) {
        auto r=cache.create(scene);
        r->pass(count);
        film=r->read();
        auto before=ms(tick);
        writeUsdFrame(film,w,h,"build/compare/mote");
        printf("Mote %u spp render ms %.3f incl PNG, EXR + verify ms %.3f\n",count,before,ms(tick));
        tick=Clock::now();
    }
    scene.settings.independent=1;
    auto baseline=cache.create(scene);
    baseline->pass(32);
    scene.settings.independent=0;
    scene.settings.seed=2026;
    auto ref=cache.create(scene);
    for (uint i=0;i<32;i++) ref->pass(128);
    auto target=ref->read();
    score("Reference",target,target);
    score("Mote",film,target);
    score("Independent",baseline->read(),target);
    score("Cycles",read("build/compare/cycles.exr"),target);
    score("Mitsuba",read("build/compare/mitsuba.exr"),target);
    return 0;
}
