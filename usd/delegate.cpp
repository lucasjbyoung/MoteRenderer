#include "translate.h"
#include "../src/renderer.h"
#include <pxr/base/plug/registry.h>
#include <pxr/base/plug/plugin.h>
#include <pxr/base/tf/registryManager.h>
#include <pxr/imaging/hd/camera.h>
#include <pxr/imaging/hd/instancer.h>
#include <pxr/imaging/hd/renderBuffer.h>
#include <pxr/imaging/hd/renderIndex.h>
#include <pxr/imaging/hd/renderPass.h>
#include <pxr/imaging/hd/renderPassState.h>
#include <pxr/imaging/hd/rendererCreateArgs.h>
#include <pxr/imaging/hd/rendererPlugin.h>
#include <pxr/imaging/hd/rendererPluginRegistry.h>
#include <pxr/imaging/hd/resourceRegistry.h>
#include <condition_variable>
#include <variant>
#include <set>

PXR_NAMESPACE_USING_DIRECTIVE
namespace {
using mote::check;
enum class Channel { Beauty,Depth,Normal,Instance,Material,Primitive,Light,Samples,Luminance,Variance,Error,Unknown };
bool measured(Channel kind) { return kind>=Channel::Samples && kind<=Channel::Error; }
Channel channel(const TfToken &name) {
    if (name==HdAovTokens->color) return Channel::Beauty;
    if (name==HdAovTokens->cameraDepth) return Channel::Depth;
    if (name==HdAovTokens->normal) return Channel::Normal;
    if (name==TfToken("moteInstance")) return Channel::Instance;
    if (name==TfToken("moteMaterial")) return Channel::Material;
    if (name==TfToken("motePrimitive")) return Channel::Primitive;
    if (name==TfToken("moteLight")) return Channel::Light;
    if (name==TfToken("moteSamples")) return Channel::Samples;
    if (name==TfToken("moteLuminance")) return Channel::Luminance;
    if (name==TfToken("moteVariance")) return Channel::Variance;
    if (name==TfToken("moteStandardError")) return Channel::Error;
    return Channel::Unknown;
}
HdAovDescriptor descriptor(Channel kind) {
    switch (kind) {
        case Channel::Beauty: return {HdFormatFloat32Vec4,false,VtValue(GfVec4f(0))};
        case Channel::Luminance: case Channel::Variance: case Channel::Error:
        case Channel::Depth: return {HdFormatFloat32,false,VtValue(0.f)};
        case Channel::Normal: return {HdFormatFloat32Vec3,false,VtValue(GfVec3f(0))};
        case Channel::Unknown: return {};
        default: return {HdFormatInt32,false,VtValue(0)};
    }
}
class AovBuffer final:public HdRenderBuffer {
    GfVec3i size{0};
    HdFormat type=HdFormatInvalid;
    using Storage=std::variant<std::vector<GfVec4f>,std::vector<GfVec3f>,std::vector<float>,std::vector<int>>;
    Storage data;
    std::atomic<int> readers{0};
public:
    explicit AovBuffer(const SdfPath &id):HdRenderBuffer(id) {}
    std::atomic<bool> done{false};
    bool Allocate(const GfVec3i &dims,HdFormat format,bool multi) override {
        if (IsMapped() || multi || dims[2]!=1 || dims[0]<=0 || dims[1]<=0 ||
            size_t(dims[0])*dims[1]>UINT_MAX) return false;
        size_t n=size_t(dims[0])*dims[1];
        try {
            switch (format) {
                case HdFormatFloat32Vec4: data=std::vector<GfVec4f>(n,GfVec4f(0)); break;
                case HdFormatFloat32Vec3: data=std::vector<GfVec3f>(n,GfVec3f(0)); break;
                case HdFormatFloat32: data=std::vector<float>(n); break;
                case HdFormatInt32: data=std::vector<int>(n); break;
                default: return false;
            }
        } catch (const std::exception &) { return false; }
        size=dims; type=format; done=false;
        return true;
    }
    void _Deallocate() override { data=Storage{}; size=GfVec3i(0); type=HdFormatInvalid; done=false; }
    uint GetWidth() const override { return size[0]; }
    uint GetHeight() const override { return size[1]; }
    uint GetDepth() const override { return size[2]; }
    HdFormat GetFormat() const override { return type; }
    bool IsMultiSampled() const override { return false; }
    bool IsConverged() const override { return done; }
    bool IsMapped() const override { return readers!=0; }
    void *Map() override { ++readers; return std::visit([](auto &v)->void*{ return v.data(); },data); }
    void Unmap() override { --readers; }
    void Resolve() override {}
    void store(Channel kind,const mote::Pixels &film,const mote::GeometryFilm &geom,
               const std::vector<mote::Stats> &stats) {
        check(!IsMapped(),"Mapped render buffer");
        // Hydra has its origin at bottom left. Mote's film starts at the top.
        for (uint y=0;y<GetHeight();++y) for (uint x=0;x<GetWidth();++x) {
            uint src=y*GetWidth()+x,dst=(GetHeight()-1-y)*GetWidth()+x;
            if (kind==Channel::Beauty) {
                auto p=film[src];
                std::get<std::vector<GfVec4f>>(data)[dst]=GfVec4f(p.x,p.y,p.z,1);
                continue;
            }
            if (measured(kind)) {
                auto s=stats[src];
                if (kind==Channel::Samples) std::get<std::vector<int>>(data)[dst]=int(s.count);
                else std::get<std::vector<float>>(data)[dst]=kind==Channel::Luminance?s.mean:
                                                               kind==Channel::Variance?s.variance:s.error;
                continue;
            }
            auto g=geom[src];
            if (kind==Channel::Depth) std::get<std::vector<float>>(data)[dst]=g.z;
            else if (kind==Channel::Normal) std::get<std::vector<GfVec3f>>(data)[dst]=GfVec3f(g.nx,g.ny,g.nz);
            else {
                uint id=kind==Channel::Instance?g.object:kind==Channel::Material?g.material:
                        kind==Channel::Primitive?g.primitive:g.light;
                check(id<=INT_MAX,"Mote ID exceeds Hydra int32");
                std::get<std::vector<int>>(data)[dst]=int(id);
            }
        }
    }
};
struct Sampling {
    uint samples=32,seed=42,depth=10,roulette=3;
    uint minimum=4,pilot=16,noise=0;
    bool independent=false,uniform=false;
};
struct State {
    Sampling sampling;
    uint64_t revision=0;
    std::string resources;
    std::unique_ptr<mote::MetalCache> cache;
    mutable std::mutex mutex;
    std::condition_variable idle;
    bool stopped=false,busy=false;
    std::atomic<int> progress{0};
    std::shared_ptr<mote::Renderer> active;
};
class Pass final:public HdRenderPass {
    State &state;
    std::atomic<bool> complete{false};
public:
    Pass(HdRenderIndex *index,const HdRprimCollection &c,State &s):HdRenderPass(index,c),state(s) {}
    bool IsConverged() const override { return complete; }
    void _Execute(const HdRenderPassStateSharedPtr &pass,const TfTokenVector &) override {
        std::unique_lock<std::mutex> lock(state.mutex);
        if (state.busy) return;
        complete=false;
        state.progress=0;
        std::map<Channel,AovBuffer*> outputs;
        std::set<AovBuffer*> unique;
        uint width=0,height=0;
        for (auto &aov:pass->GetAovBindings()) {
            auto kind=channel(aov.aovName);
            auto buf=dynamic_cast<AovBuffer*>(aov.renderBuffer);
            if (buf) buf->done=false;
            if (kind==Channel::Unknown || !buf || buf->IsMapped() || !buf->GetWidth() || !buf->GetHeight() ||
                buf->GetFormat()!=descriptor(kind).format || !unique.insert(buf).second ||
                !outputs.emplace(kind,buf).second ||
                (width && (buf->GetWidth()!=width || buf->GetHeight()!=height))) {
                TF_RUNTIME_ERROR("Invalid Mote AOV binding %s",aov.aovName.GetText());
                return;
            }
            width=buf->GetWidth(); height=buf->GetHeight();
        }
        if (outputs.empty()) { TF_RUNTIME_ERROR("Missing Mote outputs"); return; }
        bool beauty=outputs.count(Channel::Beauty)!=0;
        size_t statsCount=0;
        for (const auto &entry:outputs) statsCount+=measured(entry.first);
        size_t geometryCount=outputs.size()-size_t(beauty)-statsCount;
        if (state.stopped) return;
        const auto sampling=state.sampling;
        const auto revision=state.revision;
        state.busy=true;
        lock.unlock();
        try {
            Camera camera{};
            if (pass->GetCamera()) {
                auto mat=pass->GetWorldToViewMatrix().GetInverse();
                auto proj=pass->GetProjectionMatrix();
                check(proj[3][3]==0 && proj[0][0]>0 && proj[1][1]>0 &&
                      std::abs(proj[2][3]+1)<1.e-6 && std::abs(proj[0][1])+std::abs(proj[1][0])<1.e-6,
                      "Unsupported viewport projection");
                auto row=[&](int i){ return vec(mat[i][0],mat[i][1],mat[i][2]); };
                camera={row(3),-normalize(row(2)),normalize(row(0))/float(proj[0][0]),
                        normalize(row(1))/float(proj[1][1]),0,0,float(proj[2][0]),float(proj[2][1])};
                auto lens=pass->GetCamera();
                mote::setLens(camera,lens->GetFocalLength(),lens->GetFStop(),lens->GetFocusDistance());
                const auto &range=lens->GetClippingRange();
                mote::setClipping(camera,range.GetMin(),range.GetMax());
                printf("hdMote pass camera shift=(%g,%g) radius=%g m focus=%g m range=(%g,%g) m\n",
                       camera.shiftX,camera.shiftY,camera.radius,camera.focus,camera.nearClip,camera.farClip);
            }
            auto scene=mote::translate(GetRenderIndex()->GetTerminalSceneIndex(),width,height,pass->GetCamera()?&camera:nullptr);
            scene.settings.depth=sampling.depth;
            scene.settings.roulette=sampling.roulette;
            scene.settings.seed=sampling.seed;
            scene.settings.independent=sampling.independent;
            scene.uniformLights=sampling.uniform;
            if (statsCount || (beauty && sampling.noise))
                scene.policy={sampling.samples,sampling.minimum,sampling.pilot,sampling.noise};
            if (!state.cache) state.cache=std::make_unique<mote::MetalCache>(state.resources.c_str());
            std::shared_ptr<mote::Renderer> renderer=state.cache->create(std::move(scene));
            lock.lock();
            state.active=renderer;
            if (!state.stopped && revision==state.revision) {
                lock.unlock();
                bool rendered=true;
                if (beauty || statsCount) for (uint i=0;i<sampling.samples;) {
                    uint count=std::min(8u,sampling.samples-i);
                    if (!renderer->pass(count)) { rendered=false; break; }
                    i+=count;
                    state.progress=i*95/sampling.samples;
                }
                mote::Pixels pixels;
                mote::GeometryFilm geom;
                if (rendered && beauty) pixels=renderer->read();
                if (rendered && geometryCount) geom=renderer->readGeometry();
                std::vector<mote::Stats> stats;
                if (rendered && statsCount) {
                    stats.reserve(renderer->size);
                    for (auto s:renderer->readMoments()) stats.push_back(mote::statistics(s));
                }
                lock.lock();
                if (!state.stopped && revision==state.revision && rendered) {
                    for (auto &[kind,output]:outputs) output->store(kind,pixels,geom,stats);
                    for (auto &[kind,output]:outputs) output->done=true;
                    state.progress=100;
                    complete=true;
                    if (beauty) printf("hdMote published Metal color %ux%u %u spp\n",width,height,sampling.samples);
                    if (geometryCount) printf("hdMote published %zu Metal geometry AOVs %ux%u\n",geometryCount,width,height);
                    if (statsCount) printf("hdMote published %zu Metal sampling AOVs %ux%u\n",statsCount,width,height);
                }
            }
        } catch (const std::exception &e) {
            if (!lock.owns_lock()) lock.lock();
            if (!state.stopped && revision==state.revision) TF_RUNTIME_ERROR("Mote render failed: %s",e.what());
        }
        state.active.reset();
        state.busy=false;
        state.idle.notify_all();
    }
};
class Delegate final:public HdRenderDelegate {
    State state;
    HdResourceRegistrySharedPtr registry=std::make_shared<HdResourceRegistry>();
public:
    Delegate(std::string resources,const HdRenderSettingsMap &values) {
        state.resources=std::move(resources);
        _PopulateDefaultSettings(GetRenderSettingDescriptors());
        for (const auto &[key,value]:values) SetRenderSetting(key,value);
    }
    HdRenderSettingDescriptorList GetRenderSettingDescriptors() const override {
        const Sampling s;
        return {{"Samples per pixel",TfToken("mote:spp"),VtValue(int(s.samples))},
                {"Sampling seed",TfToken("mote:seed"),VtValue(s.seed)},
                {"Maximum scattering events",TfToken("mote:depth"),VtValue(int(s.depth))},
                {"First roulette event",TfToken("mote:roulette"),VtValue(int(s.roulette))},
                {"Noise target (per mille)",TfToken("mote:noisePermille"),VtValue(int(s.noise))},
                {"Minimum samples",TfToken("mote:minSpp"),VtValue(int(s.minimum))},
                {"Pilot samples",TfToken("mote:pilotSpp"),VtValue(int(s.pilot))},
                {"Independent sampling",TfToken("mote:independent"),VtValue(s.independent)},
                {"Uniform light selection",TfToken("mote:uniformLights"),VtValue(s.uniform)}};
    }
    void SetRenderSetting(const TfToken &key,const VtValue &value) override {
        std::lock_guard<std::mutex> lock(state.mutex);
        auto next=state.sampling;
        auto normalized=value;
        auto bounded=[&](uint &out,int maximum,int minimum=1){
            if (!value.IsHolding<int>()) return false;
            int n=value.UncheckedGet<int>();
            if (n<minimum || n>maximum) return false;
            out=uint(n);
            return true;
        };
        auto toggle=[&](bool &out){
            if (!value.IsHolding<bool>()) return false;
            out=value.UncheckedGet<bool>();
            return true;
        };
        bool ok=true;
        if (key==TfToken("mote:spp")) ok=bounded(next.samples,65536);
        else if (key==TfToken("mote:depth")) ok=bounded(next.depth,64);
        else if (key==TfToken("mote:roulette")) ok=bounded(next.roulette,65);
        else if (key==TfToken("mote:noisePermille")) ok=bounded(next.noise,1000,0);
        else if (key==TfToken("mote:minSpp")) ok=bounded(next.minimum,65536);
        else if (key==TfToken("mote:pilotSpp")) ok=bounded(next.pilot,256,4);
        else if (key==TfToken("mote:independent")) ok=toggle(next.independent);
        else if (key==TfToken("mote:uniformLights")) ok=toggle(next.uniform);
        else if (key==TfToken("mote:seed")) {
            if (value.IsHolding<uint>()) next.seed=value.UncheckedGet<uint>();
            else if (value.IsHolding<int>() && value.UncheckedGet<int>()>=0)
                next.seed=uint(value.UncheckedGet<int>());
            else ok=false;
            normalized=VtValue(next.seed);
        } else {
            HdRenderDelegate::SetRenderSetting(key,value);
            return;
        }
        if (!ok) { TF_RUNTIME_ERROR("Invalid value for %s",key.GetText()); return; }
        if (HdRenderDelegate::GetRenderSetting(key)==normalized) return;
        HdRenderDelegate::SetRenderSetting(key,normalized);
        state.sampling=next;
        ++state.revision;
        if (state.active) state.active->cancel();
    }
    ~Delegate() override { Stop(true); }
    // Mesh data, lights and material networks are pulled from the terminal
    // scene index. No legacy per-prim synchronization or duplicate caches.
    const TfTokenVector &GetSupportedRprimTypes() const override {
        static const TfTokenVector none; return none;
    }
    const TfTokenVector &GetSupportedSprimTypes() const override {
        static const TfTokenVector types{HdPrimTypeTokens->camera}; return types;
    }
    const TfTokenVector &GetSupportedBprimTypes() const override {
        static const TfTokenVector types{HdPrimTypeTokens->renderBuffer}; return types;
    }
    HdResourceRegistrySharedPtr GetResourceRegistry() const override { return registry; }
    HdRenderPassSharedPtr CreateRenderPass(HdRenderIndex *i,const HdRprimCollection &c) override {
        return std::make_shared<Pass>(i,c,state);
    }
    // The legacy change tracker needs a real entry even though the render
    // pass reads transforms directly from the terminal scene index.
    HdInstancer *CreateInstancer(HdSceneDelegate *delegate,const SdfPath &id) override {
        return new HdInstancer(delegate,id);
    }
    void DestroyInstancer(HdInstancer *p) override { delete p; }
    HdRprim *CreateRprim(const TfToken &,const SdfPath &) override { return nullptr; }
    void DestroyRprim(HdRprim *) override {}
    HdSprim *CreateSprim(const TfToken &type,const SdfPath &id) override {
        return type==HdPrimTypeTokens->camera?new HdCamera(id):nullptr;
    }
    HdSprim *CreateFallbackSprim(const TfToken &type) override { return CreateSprim(type,SdfPath()); }
    void DestroySprim(HdSprim *p) override { delete p; }
    HdBprim *CreateBprim(const TfToken &type,const SdfPath &id) override {
        return type==HdPrimTypeTokens->renderBuffer?new AovBuffer(id):nullptr;
    }
    HdBprim *CreateFallbackBprim(const TfToken &type) override { return CreateBprim(type,SdfPath()); }
    void DestroyBprim(HdBprim *p) override { delete p; }
    void CommitResources(HdChangeTracker *) override {}
    HdAovDescriptor GetDefaultAovDescriptor(const TfToken &name) const override {
        return descriptor(channel(name));
    }
    VtDictionary GetRenderStats() const override {
        VtDictionary stats;
        stats["percentDone"]=VtValue(double(state.progress));
        return stats;
    }
    bool IsStopSupported() const override { return true; }
    bool IsStopped() const override {
        std::lock_guard<std::mutex> lock(state.mutex);
        return state.stopped;
    }
    bool Stop(bool block) override {
        std::unique_lock<std::mutex> lock(state.mutex);
        state.stopped=true;
        if (state.active) state.active->cancel();
        if (block) state.idle.wait(lock,[&]{ return !state.busy; });
        return true;
    }
    bool Restart() override {
        std::lock_guard<std::mutex> lock(state.mutex);
        if (state.busy) return false;
        state.stopped=false;
        return true;
    }
};
}

class HdMoteRendererPlugin final:public HdRendererPlugin {
public:
    using HdRendererPlugin::IsSupported;
    bool IsSupported(const HdRendererCreateArgs &args,std::string *why) const override {
        if (args.gpuEnabled && mote::supportsMetalRT()) return true;
        if (why) *why="Mote requires Metal ray tracing";
        return false;
    }
    HdRenderDelegate *CreateRenderDelegate() override { return CreateRenderDelegate({}); }
    HdRenderDelegate *CreateRenderDelegate(const HdRenderSettingsMap &settings) override {
        auto plugin=PlugRegistry::GetInstance().GetPluginForType(TfType::Find<HdMoteRendererPlugin>());
        if (!plugin || !mote::supportsMetalRT()) return nullptr;
        return new Delegate(plugin->GetResourcePath(),settings);
    }
    void DeleteRenderDelegate(HdRenderDelegate *d) override { delete d; }
};
TF_REGISTRY_FUNCTION(TfType) {
    HdRendererPluginRegistry::Define<HdMoteRendererPlugin>();
}
