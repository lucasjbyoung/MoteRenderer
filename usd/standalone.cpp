// Shared by the optional OpenUSD CLI and the isolated app importer.
#include "translate.h"
#include "package.h"
#include <cfloat>
#include <pxr/usd/usd/stage.h>
#include <pxr/usd/usd/primRange.h>
#include <pxr/usd/usd/attribute.h>
#include <pxr/usd/usdGeom/metrics.h>
#include <pxr/usdImaging/usdImaging/sceneIndices.h>
#include <pxr/usdImaging/usdImaging/stageSceneIndex.h>

PXR_NAMESPACE_USING_DIRECTIVE
namespace mote {
static Snapshot readStage(const char *path,UsdTimeCode time) {
    std::unique_ptr<package::Package> archive;
    if (package::folded(std::filesystem::path(path).extension().string())==".usdz")
        archive=std::make_unique<package::Package>(path);
    auto stage=archive?UsdStage::Open(archive->root()):UsdStage::Open(path);
    check(bool(stage),"Cannot open USD");
    check(stage->GetCompositionErrors().empty(),"USD composition failed. Check referenced layers and payloads.");
    const auto axis=UsdGeomGetStageUpAxis(stage);
    const bool zUp=axis==TfToken("Z");
    check(zUp || axis==TfToken("Y"),"Expected Y or Z up");
    const double units=UsdGeomGetStageMetersPerUnit(stage);
    check(std::isfinite(units) && units>0 && units<=FLT_MAX && float(units)>0,
          "Invalid stage metres per unit");
    // UsdImaging can drop a dangling shader output and leave a plausible
    // constant material. Check the composed links while the stage is available.
    for (const auto &prim:stage->Traverse()) {
        auto type=prim.GetTypeName();
        if (type!=TfToken("Shader") && type!=TfToken("Material") && type!=TfToken("NodeGraph")) continue;
        for (const auto &attr:prim.GetAuthoredAttributes()) {
            SdfPathVector links;
            attr.GetConnections(&links);
            for (const auto &link:links)
                if (!stage->GetAttributeAtPath(link))
                    throw std::runtime_error("Missing shader connection target "+link.GetString());
        }
    }
    UsdImagingCreateSceneIndicesInfo info;
    info.stage=stage;
    auto indices=UsdImagingCreateSceneIndices(info);
    if (!time.IsDefault()) indices.stageSceneIndex->SetTime(time);
    // Our interchange files author standard USD render settings. Keep the
    // legacy film for unrelated stages without an explicit render product.
    uint width=160,height=120;
    std::string settingsPath;
    if (stage->GetMetadata(TfToken("renderSettingsPrimPath"),&settingsPath) &&
        settingsPath=="/Mote/Render") {
        auto settings=stage->GetPrimAtPath(SdfPath(settingsPath));
        GfVec2i size;
        if (settings && settings.GetTypeName()==TfToken("RenderSettings") &&
            settings.GetAttribute(TfToken("resolution")).Get(&size)) {
            check(size[0]>0 && size[0]<=16384 && size[1]>0 && size[1]<=16384,"Invalid USD film");
            width=uint(size[0]); height=uint(size[1]);
        }
    }
    auto scene=translate(indices.finalSceneIndex,width,height,nullptr,archive?&archive->images:nullptr);
    check(!zUp || scene.environment.pixels.size()<=1,"Textured domes require Y up");
    if (!zUp && units==1) return scene;
    check(scene.surfaces.program.empty(),"OpenPBR stages require Y up and metres");
    // Convert after composition. Local mesh vertices remain in prototype units.
    // Rotate +Z to +Y with a proper rotation, retaining winding and handedness.
    auto orient=[zUp](float3 v) { return zUp?vec(v.x,v.z,-v.y):v; };
    auto metric=[&](float3 v) { return orient(v)*float(units); };
    for (auto &a:scene.geometry.instances) {
        a.x=metric(a.x); a.y=metric(a.y); a.z=metric(a.z); a.p=metric(a.p);
    }
    for (auto &light:scene.lights) {
        light.center=metric(light.center);
        light.u=metric(light.u); light.v=metric(light.v);
    }
    auto &c=scene.settings.camera;
    c.eye=metric(c.eye);
    c.forward=orient(c.forward); c.right=orient(c.right); c.up=orient(c.up);
    c.radius*=float(units); c.focus*=float(units);
    setClipping(c,c.nearClip*float(units),c.farClip*float(units));
    scene.validate();
    return scene;
}
Snapshot loadStage(const char *path) { return readStage(path,UsdTimeCode::Default()); }
Snapshot loadStageAt(const char *path,double frame) { return readStage(path,UsdTimeCode(frame)); }
}
