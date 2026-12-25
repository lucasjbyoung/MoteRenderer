#include "translate.h"
#include "../src/renderer.h"
#include <pxr/base/tf/errorMark.h>
#include <pxr/usd/usd/stage.h>
#include <pxr/usd/usd/attribute.h>
#include <pxr/usd/usdGeom/metrics.h>
#include <pxr/usdImaging/usdImaging/sceneIndices.h>
#include <pxr/usdImaging/usdImaging/stageSceneIndex.h>
#include <pxr/imaging/hd/rendererPluginRegistry.h>
#include <pxr/imaging/hd/pluginRenderDelegateUniqueHandle.h>
#include <pxr/imaging/hd/renderIndex.h>
#include <pxr/imaging/hd/renderBuffer.h>
#include <pxr/imaging/hd/renderPassState.h>
#include <pxr/imaging/hd/renderPass.h>
#include <pxr/imaging/hd/rprimCollection.h>
#include <chrono>
#include <cstdio>

PXR_NAMESPACE_USING_DIRECTIVE
using namespace mote;
using Clock=std::chrono::steady_clock;
static double milliseconds(Clock::time_point time) {
    return std::chrono::duration<double,std::milli>(Clock::now()-time).count();
}
void writeUsdFrame(const Pixels &,uint,uint,const char *);
constexpr uint w=160,h=120;

static double compare(const Pixels &a,const Pixels &b) {
    check(a.size()==b.size(),"Extent mismatch");
    double norm=0,delta=0;
    for (size_t i=0;i<a.size();i++) {
        check(finite3(a[i]) && finite3(b[i]) && simd_reduce_min(a[i])>=0 && simd_reduce_min(b[i])>=0,"Invalid color");
        norm+=length_squared(a[i]);
        delta+=length_squared(a[i]-b[i]);
    }
    check(norm>0,"Black frame");
    return std::sqrt(delta/norm);
}
static void verifyDelegate(UsdImagingSceneIndices &indices,const UsdStageRefPtr &stage,const Pixels &original) {
    auto start=Clock::now();
    auto delegate=HdRendererPluginRegistry::GetInstance().CreateRenderDelegate(TfToken("HdMoteRendererPlugin"));
    check(bool(delegate),"No hdMote delegate");
    std::unique_ptr<HdRenderIndex> index(HdRenderIndex::New(delegate.Get(),{}));
    check(bool(index),"No render index");
    index->InsertSceneIndex(indices.finalSceneIndex,SdfPath::AbsoluteRootPath(),false);
    auto state=delegate->CreateRenderPassState();
    auto pass=delegate->CreateRenderPass(index.get(),HdRprimCollection());
    auto desc=delegate->GetDefaultAovDescriptor(HdAovTokens->color);
    auto buffer=static_cast<HdRenderBuffer*>(delegate->CreateBprim(HdPrimTypeTokens->renderBuffer,SdfPath("/color")));
    check(buffer && buffer->Allocate(GfVec3i(w,h,1),desc.format,desc.multiSampled),"AOV allocation");
    HdRenderPassAovBinding binding;
    binding.aovName=HdAovTokens->color;
    binding.renderBuffer=buffer;
    binding.clearValue=desc.clearValue;
    check(delegate->GetDefaultAovDescriptor(HdAovTokens->primId).format==HdFormatInvalid,"Unexpected picking support");
    HdRenderPassAovBindingVector aux;
    for (auto &name:TfTokenVector{HdAovTokens->cameraDepth,HdAovTokens->normal,TfToken("moteInstance"),
                                 TfToken("moteMaterial"),TfToken("motePrimitive"),TfToken("moteLight")}) {
        auto a=delegate->GetDefaultAovDescriptor(name);
        auto b=static_cast<HdRenderBuffer*>(delegate->CreateBprim(HdPrimTypeTokens->renderBuffer,SdfPath("/"+name.GetString())));
        auto expected=aux.empty()?HdFormatFloat32:aux.size()==1?HdFormatFloat32Vec3:HdFormatInt32;
        check(b && a.format==expected && !a.multiSampled && !b->Allocate(GfVec3i(w,h,1),a.format,true) &&
              b->Allocate(GfVec3i(w,h,1),a.format,false),"Hydra geometry descriptor");
        HdRenderPassAovBinding item;
        item.aovName=name;
        item.renderBuffer=b;
        item.clearValue=a.clearValue;
        aux.push_back(item);
    }
    auto verifyGeometry=[&](const GeometryFilm &expected) {
        bool hit=false,light=false;
        for (size_t i=0;i<aux.size();++i) {
            auto b=aux[i].renderBuffer;
            check(b->IsConverged(),"Unpublished geometry");
            b->Resolve();
            auto data=b->Map();
            check(data && b->IsMapped() && !b->Allocate(GfVec3i(w,h,1),b->GetFormat(),false),"Mapped storage changed");
            for (uint y=0;y<h;++y) for (uint x=0;x<w;++x) {
                auto g=expected[y*w+x];
                uint j=(h-1-y)*w+x;
                hit|=g.object!=0;
                light|=g.light!=0;
                if (!i) check(static_cast<float*>(data)[j]==g.z,"Depth mismatch");
                else if (i==1) check(static_cast<GfVec3f*>(data)[j]==GfVec3f(g.nx,g.ny,g.nz),"Normal mismatch");
                else {
                    uint id=i==2?g.object:i==3?g.material:i==4?g.primitive:g.light;
                    check(static_cast<int*>(data)[j]==int(id),"ID mismatch");
                }
            }
            b->Unmap();
        }
        check(hit,"Blank geometry");
        return light;
    };
    state->SetAovBindings(aux);
    pass->Execute(state,{});
    double cold=milliseconds(start);
    auto expected=metalRenderer(translate(indices.finalSceneIndex,w,h),"src")->readGeometry();
    verifyGeometry(expected);
    start=Clock::now();
    pass->Execute(state,{});
    double warm=milliseconds(start);
    check(pass->IsConverged() && !buffer->IsConverged(),"Geometry-only render");
    verifyGeometry(expected);
    printf("Hydra geometry only, 6 AOVs cold %.3f ms warm %.3f ms PASS\n",cold,warm);
    auto all=aux;
    all.push_back(binding);
    state->SetAovBindings(all);
    auto draw=[&]() {
        pass->Execute(state,{});
        check(pass->IsConverged() && buffer->IsConverged(),"Hydra did not converge");
        check(delegate->GetRenderStats()["percentDone"].Get<double>()==100,"Bad progress");
        buffer->Resolve();
        auto rgba=static_cast<const GfVec4f*>(buffer->Map());
        Pixels frame;
        for (uint y=0;y<h;y++) for (uint x=0;x<w;x++) {
            auto c=rgba[(h-1-y)*w+x];
            check(c[3]==1,"Bad alpha");
            frame.push_back(vec(c[0],c[1],c[2]));
        }
        buffer->Unmap();
        return frame;
    };
    start=Clock::now();
    auto image=draw();
    printf("Hydra beauty + geometry %.3f ms raw L2 %.8f\n",milliseconds(start),compare(original,image));
    check(compare(original,image)==0,"Hydra and CLI films differ");
    verifyGeometry(expected);
    writeUsdFrame(image,w,h,"build/hydra");
    auto defaults=delegate->GetRenderSettingDescriptors();
    check(defaults.size()==9,"Hydra setting count");
    for (const auto &d:defaults)
        check(delegate->GetRenderSetting(d.key)==d.defaultValue,"Hydra default mismatch");
    auto previous=delegate->GetRenderSettingsVersion();
    for (auto &bad:std::vector<std::pair<TfToken,VtValue>>{{TfToken("mote:depth"),VtValue(0)},{TfToken("mote:seed"),VtValue(-1)},
             {TfToken("mote:spp"),VtValue(65537)},{TfToken("mote:roulette"),VtValue(66)},
             {TfToken("mote:noisePermille"),VtValue(-1)},{TfToken("mote:minSpp"),VtValue(0)},
             {TfToken("mote:pilotSpp"),VtValue(3)},
             {TfToken("mote:independent"),VtValue(1)},{TfToken("mote:uniformLights"),VtValue(1.f)}}) {
        TfErrorMark errors;
        delegate->SetRenderSetting(bad.first,bad.second);
        check(!errors.IsClean() && previous==delegate->GetRenderSettingsVersion(),"Invalid setting accepted");
        errors.Clear();
    }
    delegate->SetRenderSetting(TfToken("mote:spp"),VtValue(13));
    delegate->SetRenderSetting(TfToken("mote:seed"),VtValue(UINT_MAX));
    delegate->SetRenderSetting(TfToken("mote:depth"),VtValue(2));
    delegate->SetRenderSetting(TfToken("mote:roulette"),VtValue(1));
    delegate->SetRenderSetting(TfToken("mote:independent"),VtValue(true));
    delegate->SetRenderSetting(TfToken("mote:uniformLights"),VtValue(true));
    start=Clock::now();
    auto changed=draw();
    printf("Hydra settings 13 spp %.3f ms delta %.8f\n",milliseconds(start),compare(original,changed));
    check(compare(original,changed)>.01,"Settings ignored");
    auto configured=translate(indices.finalSceneIndex,w,h);
    configured.settings.seed=UINT_MAX;
    configured.settings.depth=2;
    configured.settings.roulette=1;
    configured.settings.independent=1;
    configured.uniformLights=true;
    auto reference=metalRenderer(std::move(configured),"src");
    reference->pass(13);
    check(compare(reference->read(),changed)==0,"Hydra settings mismatch");
    verifyGeometry(expected);
    for (const auto &d:defaults) delegate->SetRenderSetting(d.key,d.defaultValue);
    check(compare(draw(),original)==0,"Reset did not restore original film");
    puts("Hydra settings, bounds and reset PASS");
    HdRenderPassAovBindingVector stats;
    for (auto &name:TfTokenVector{TfToken("moteSamples"),TfToken("moteLuminance"),TfToken("moteVariance"),
                                 TfToken("moteStandardError")}) {
        auto d=delegate->GetDefaultAovDescriptor(name);
        HdRenderPassAovBinding a;
        a.aovName=name;
        a.renderBuffer=static_cast<HdRenderBuffer*>(delegate->CreateBprim(HdPrimTypeTokens->renderBuffer,SdfPath("/"+name.GetString())));
        check(d.format==(stats.empty()?HdFormatInt32:HdFormatFloat32) &&
              a.renderBuffer->Allocate(GfVec3i(w,h,1),d.format,false),"Sampling allocation");
        a.clearValue=d.clearValue;
        stats.push_back(a);
    }
    delegate->SetRenderSetting(TfToken("mote:noisePermille"),VtValue(55));
    delegate->SetRenderSetting(TfToken("mote:minSpp"),VtValue(7));
    delegate->SetRenderSetting(TfToken("mote:pilotSpp"),VtValue(12));
    auto scene=translate(indices.finalSceneIndex,w,h);
    scene.policy={32,7,12,55};
    auto measured=metalRenderer(std::move(scene),"src");
    measured->pass(32);
    auto expectedStats=measured->readMoments();
    for (bool combined:{false,true}) {
        auto selected=stats;
        if (combined) selected.insert(selected.end(),all.begin(),all.end());
        state->SetAovBindings(selected);
        start=Clock::now();
        if (combined) check(compare(measured->read(),draw())==0,"Hydra adaptive beauty");
        else pass->Execute(state,{});
        printf("Hydra adaptive %zu outputs %.3f ms\n",selected.size(),milliseconds(start));
        check(pass->IsConverged(),"Unfinished statistics");
        for (uint k=0;k<4;++k) {
            auto b=stats[k].renderBuffer;
            check(b->IsConverged(),"Sampling convergence");
            auto ptr=b->Map();
            for (uint y=0;y<h;++y) for (uint x=0;x<w;++x) {
                auto s=statistics(expectedStats[y*w+x]);
                uint j=(h-1-y)*w+x;
                if (!k) check(static_cast<int*>(ptr)[j]==int(s.count),"Sample count mismatch");
                else check(static_cast<float*>(ptr)[j]==(k==1?s.mean:k==2?s.variance:s.error),"Statistics mismatch");
            }
            b->Unmap();
        }
        if (combined) verifyGeometry(expected);
    }
    state->SetAovBindings(all);
    for (auto &a:stats) delegate->DestroyBprim(a.renderBuffer);
    for (const auto &d:defaults) delegate->SetRenderSetting(d.key,d.defaultValue);
    check(compare(draw(),original)==0,"Adaptive reset failed");
    puts("Hydra adaptive beauty and statistics PASS");
    check(delegate->Stop(true) && delegate->IsStopped(),"Stop failed");
    pass->Execute(state,{});
    check(!pass->IsConverged() && !buffer->IsConverged() && delegate->Restart(),"Cancelled pass published");
    for (auto &a:aux) check(!a.renderBuffer->IsConverged(),"Cancelled geometry published");
    auto edit=[&](const char *path,const char *name,auto value) {
        auto tick=Clock::now();
        auto attr=stage->GetPrimAtPath(SdfPath(path)).GetAttribute(TfToken(name));
        check(attr && attr.Set(value),"Stage edit failed");
        indices.stageSceneIndex->ApplyPendingUpdates();
        if (indices.postInstancingNoticeBatchingSceneIndex) indices.postInstancingNoticeBatchingSceneIndex->Flush();
        auto updated=draw();
        double diff=compare(image,updated);
        printf("Hydra edit %s %.3f ms delta %.6g\n",name,milliseconds(tick),diff);
        check(diff>.01,"Edit did not affect film");
        auto ref=metalRenderer(translate(indices.finalSceneIndex,w,h),"src");
        ref->pass(32);
        check(compare(updated,ref->read())==0,"Stale edit");
        image=std::move(updated);
        return verifyGeometry(ref->readGeometry());
    };
    if (stage->GetPrimAtPath(SdfPath("/Studio/Floor")).GetAttribute(TfToken("normals")).HasAuthoredValue())
        edit("/Studio/Floor","normals",VtVec3fArray(4,GfVec3f(.4,1,.2)));
    if (stage->GetPrimAtPath(SdfPath("/Studio/Rim")))
        edit("/Studio/Rim","inputs:intensity",3.f);
    if (stage->GetPrimAtPath(SdfPath("/Studio/Camera")).GetAttribute(TfToken("fStop")).HasAuthoredValue()) {
        edit("/Studio/Camera","clippingRange",GfVec2f(.25f,4.25f));
        edit("/Studio/Camera","clippingRange",GfVec2f(.25f,12.f));
        edit("/Studio/Camera","focusDistance",2.f);
        edit("/Studio/Camera","fStop",0.f);
        edit("/Studio/Camera","horizontalApertureOffset",0.f);
    }
    if (stage->GetPrimAtPath(SdfPath("/Studio/Stand/Reeds"))) {
        const char *path="/Studio/Stand/Reeds";
        auto widths=stage->GetPrimAtPath(SdfPath(path)).GetAttribute(TfToken("widths"));
        VtFloatArray initial;
        check(widths.Get(&initial),"Missing widths");
        edit(path,"widths",VtFloatArray(initial.size(),.625f));
        edit(path,"widths",initial);
        check(compare(original,image)==0,"Stale curve widths after reset");
        edit(path,"curveVertexCounts",VtIntArray{2,3,4});
        edit(path,"curveVertexCounts",VtIntArray{3,4,2});
        check(compare(original,image)==0,"Stale strand topology after reset");
        puts("Hydra strand widths, topology and resets PASS");
    }
    edit("/Studio/Camera","xformOp:translate",GfVec3d(.4,1.4,5));
    if (stage->GetPrimAtPath(SdfPath("/Studio/Clay/Relief"))) {
        edit("/Studio/Clay/Relief","inputs:scale",1.5f);
        const char *path="/Studio/Stand/Pyramid";
        edit(path,"primvars:mote:levels",1);
        auto prim=stage->GetPrimAtPath(SdfPath(path));
        check(prim.GetAttribute(TfToken("subdivisionScheme")).Set(TfToken("none")) &&
              prim.GetAttribute(TfToken("primvars:mote:strategy")).Set(TfToken("adaptive")) &&
              prim.GetAttribute(TfToken("primvars:mote:levels")).Set(4),"Adaptive setup");
        edit(path,"primvars:mote:target_edge_pixels",22.f);
        auto detailed=prepareCPU(translate(indices.finalSceneIndex,w,h));
        check(detailed.detail.adaptive==1 && detailed.detail.transitions && detailed.detail.triangles<2+6*256,
              "Expected partial adaptive refinement");
        edit(path,"primvars:mote:target_edge_pixels",120.f);
        auto shown=image;
        edit(path,"primvars:mote:visible_camera",false);
        edit(path,"primvars:mote:visible_camera",true);
        check(compare(image,shown)==0,"Ray visibility reset failed");
        edit(path,"primvars:mote:visible_shadow",false);
        edit(path,"primvars:mote:visible_shadow",true);
        check(compare(image,shown)==0,"Shadow reset failed");
    }
    if (stage->GetPrimAtPath(SdfPath("/Studio/Clay/Pigment"))) {
        edit("/Studio/Clay/Pigment","inputs:mix",.2f);
        edit("/Studio/Clay/OpenPBR","inputs:coat_weight",0.f);
    } else edit("/Studio/Clay/Surface","inputs:diffuseColor",GfVec3f(.05,.55,.2));
    writeUsdFrame(image,w,h,"build/edited");
    edit("/Studio/Stand","xformOp:translate",GfVec3d(-.7,.01,-.3));
    GfMatrix4d visible(1);
    visible[0][0]=visible[2][2]=-1;
    visible.SetTranslateOnly(GfVec3d(.6,1.8,1));
    check(edit("/Studio/Key","xformOp:transform",visible),"Missing visible light IDs");
    // Reject invalid topology after a real USD notice. Session-only edit.
    auto faces=stage->GetPrimAtPath(SdfPath("/Studio/Floor")).GetAttribute(TfToken("faceVertexIndices"));
    check(faces.Set(VtIntArray{0,1,-1,0,2,3}),"Invalid index test setup");
    indices.stageSceneIndex->ApplyPendingUpdates();
    bool rejected=false;
    try { translate(indices.finalSceneIndex,w,h); }
    catch (const std::runtime_error &e) { rejected=std::string(e.what())=="Vertex index"; }
    check(rejected,"USD invalid indices accepted");
    puts("USD invalid topology rejected PASS");
    state->SetAovBindings({});
    for (auto &a:aux) delegate->DestroyBprim(a.renderBuffer);
    delegate->DestroyBprim(buffer);
    pass.reset();
    index->RemoveSceneIndex(indices.finalSceneIndex);
    index.reset();
    delegate=nullptr;
    puts("Hydra buffer, edits, stop/restart and teardown PASS");
}

int runUsd(int argc,char **argv) {
    auto start=Clock::now();
    std::string mode=argc>=2?argv[1]:"--check";
    bool pair=mode=="--check-pair";
    bool lens=mode=="--check-lens";
    bool primvars=mode=="--check-primvars";
    bool reeds=mode=="--check-reeds";
    bool relief=mode=="--check-relief";
    bool enamel=relief || mode=="--check-enamel";
    bool test=enamel || mode=="--check" || pair || lens || primvars || reeds;
    check((test && argc<=2) || (argc==3 && (mode=="--cpu" || mode=="--metal")),
          "usage: build/mote-usd [--check | --check-relief | --check-enamel | --check-primvars | --check-reeds | --check-pair | --check-lens | --cpu file.usda | --metal file.usda]");
    auto stage=UsdStage::Open(relief?"fixtures/relief.usda":enamel?"fixtures/enamel.usda":reeds?"fixtures/reeds.usda":primvars?"fixtures/primvars.usda":lens?"fixtures/lens.usda":pair?"fixtures/two-lights.usda":test?"fixtures/studio.usda":argv[2]);
    check(bool(stage),"Cannot open USD");
    check(UsdGeomGetStageUpAxis(stage)==TfToken("Y") && UsdGeomGetStageMetersPerUnit(stage)==1,
          "Expected metres, Y up");
    if (test) stage->SetEditTarget(UsdEditTarget(stage->GetSessionLayer()));
    UsdImagingCreateSceneIndicesInfo info;
    info.stage=stage;
    auto indices=UsdImagingCreateSceneIndices(info);
    auto scene=translate(indices.finalSceneIndex,w,h);
    printf("OpenUSD %d stage + translation %.3f ms, %zu meshes\n",PXR_VERSION,milliseconds(start),scene.geometry.meshes.size());
    if (test) {
        check(scene.lights.size()==(pair?2u:1u),"Studio light count");
        if (relief) check(scene.displacements.count(1) && scene.refinements.at(1).levels==3 &&
                          scene.refinements.at(1).loop,"Missing USD displacement or subdivision");
        auto c=scene.settings.camera;
        check(length(c.right-vec(.56f,0,0))<1.e-6f &&
              std::abs(c.shiftX-(lens?.25f:0.f))<1.e-6f && std::abs(c.shiftY+(lens?.125f:0.f))<1.e-6f &&
              std::abs(c.radius-(lens?.05f:0.f))<1.e-6f && c.focus==(lens?3.f:0.f),"Camera optics mismatch");
        if (lens) check(c.nearClip==.25f && c.farClip==12.f,"Camera clipping range mismatch");
        auto &a=scene.geometry.instances.at(1);
        if (reeds) check(scene.geometry.meshes.at(a.mesh).shape==LinearStrands &&
                         scene.geometry.meshes.at(a.mesh).count==18 && a.x.x==-1,"Reeds geometry");
        check(scene.geometry.instances.size()==2 && length(a.p-vec(-.3f,.01f,-.3f))<1.e-6f &&
              length(a.y-vec(0,1.2f,0))<1.e-6f &&
              (enamel?scene.materials[a.material].kind==OpenPBR:length(scene.materials[a.material].color-vec(.7f,.16f,.04f))<1.e-6f) &&
              length(scene.settings.camera.up-vec(0,.42f,0))<1.e-6f &&
              length(scene.lights.at(0).emission-vec(12,11.4f,10.8f))<1.e-5f,"Studio conversion");
    }
    Pixels cpu,gpu;
    if (mode!="--metal") {
        start=Clock::now();
        CpuRenderer renderer(scene);
        renderer.pass(32);
        cpu=renderer.read();
        printf("USD CPU %.3f ms\n",milliseconds(start));
    }
    if (mode!="--cpu") {
        start=Clock::now();
        auto renderer=metalRenderer(scene,"src");
        renderer->pass(32);
        gpu=renderer->read();
        printf("USD Metal incl setup %.3f ms\n",milliseconds(start));
    }
    if (test) {
        double error=compare(cpu,gpu);
        printf("USD CPU/Metal relative linear L2 %.8f\n",error);
        check(error<.01,"USD reference disagreement");
    }
    writeUsdFrame(gpu.empty()?cpu:gpu,w,h,relief?"build/usd-relief":enamel?"build/usd-enamel":lens?"build/usd-lens":"build/usd");
    if (test) verifyDelegate(indices,stage,gpu);
    return 0;
}
