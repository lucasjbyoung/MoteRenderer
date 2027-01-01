#pragma once
#include "renderer.h"
#include <functional>

namespace mote {
// Each stratum owns a complete, internally consistent scene. Paths within
// a stratum share one time. Only the active snapshot is resident on device.
struct Shutter {
    double open=0,close=0;
    uint slices=8;
    bool midpoint=false;
    bool active() const { return open!=0 || close!=0; }
    uint strata(uint spp) const { return close==open?1:std::min(spp,slices); }
    double offset(uint seed,uint index,uint first,uint end,uint spp) const {
        // Reserve a separate random stream. Never advance a path's dimensions.
        double u=midpoint?.5:dimension(scramble(seed)^scramble(index),1024);
        return open+(close-open)*(first+u*(end-first))/spp;
    }
};

class ExposureRenderer final : public Renderer {
    using Make=std::function<std::unique_ptr<Renderer>(const Snapshot &,double,uint)>;
    const Shutter shutter;
    const uint budget,steps;
    Make make;
    std::unique_ptr<Renderer> active;
    uint slice=0;
    Pixels committed,display,pending;
    GpuProfile previous{};
    void account(const GpuProfile &p) {
        gpuProfile=previous;
        auto &d=gpuProfile;
        d.shaders.libraries+=p.shaders.libraries;
        d.shaders.pipelines+=p.shaders.pipelines;
        d.shaders.libraryMs+=p.shaders.libraryMs;
        d.shaders.pipelineMs+=p.shaders.pipelineMs;
        d.accelerationMs+=p.accelerationMs;
        d.accelerationWallMs+=p.accelerationWallMs;
        d.displacementMs+=p.displacementMs;
        d.beautyMs+=p.beautyMs;
        d.geometryMs+=p.geometryMs;
        d.accelerationBytes=std::max(d.accelerationBytes,p.accelerationBytes);
        d.scratchBytes=std::max(d.scratchBytes,p.scratchBytes);
        d.textureBytes=std::max(d.textureBytes,p.textureBytes);
        d.accelerationCommands+=p.accelerationCommands;
        d.displacementCommands+=p.displacementCommands;
        d.beautyCommands+=p.beautyCommands;
        d.geometryCommands+=p.geometryCommands;
        d.reused=p.reused && (!slice || previous.reused);
        d.meshesReused=p.meshesReused && (!slice || previous.meshesReused);
        d.specialization=p.specialization;
        d.layered=p.layered;
    }
    bool run(Settings s) override {
        uint at=s.first,stop=at+s.count;
        check(stop<=budget,"Shutter sample budget exceeded");
        while (at<stop) {
            if (cancelled()) return false;
            uint begin=slice*budget/steps,end=(slice+1)*budget/steps;
            if (!active) {
                double delta=shutter.offset(s.seed,slice,begin,end,budget);
                active=make(scene,delta,s.seed^scramble(slice));
            }
            uint next=std::min(end,stop);
            if (!active->pass(next-at) || cancelled()) return false;
            // The active renderer returns its full prefix. Combine that prefix
            // with completed strata exactly once, even across preview passes.
            auto samples=active->read();
            float weight=float(next-begin);
            for (size_t i=0;i<size;i++) pending[i]=committed[i]+samples[i]*weight;
            account(active->gpuStats());
            at=next;
            if (next==end) {
                if (next<budget) committed=pending;
                previous=gpuProfile;
                active.reset();
                ++slice;
            }
        }
        return true;
    }
    void publish() override { display.swap(pending); }
    const float3 *front() const override { return display.data(); }
    const Moment *moments() const override { return nullptr; }
    void geometryPass(GeometryFilm &out) override {
        // Picks always refer to the authored playhead, even for asymmetric shutters.
        auto sharp=make(scene,0,frame.seed);
        out=sharp->readGeometry();
        account(sharp->gpuStats());
    }
public:
    ExposureRenderer(Snapshot s,Shutter window,uint samples,Make build):
        // Retime authored tracks first. Only the child renderer may reorder the evaluated pair.
        Renderer(std::move(s),FogOrder::Authored),shutter(window),budget(samples),steps(shutter.strata(samples)),
        make(std::move(build)),committed(size,vec(0)),display(size),pending(size) {
        check(!scene.policy.ceiling,"Shutter sampling requires a fixed sample budget");
    }
};
}
