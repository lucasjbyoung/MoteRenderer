#pragma once
#include <pxr/imaging/hd/sceneIndex.h>
#include <pxr/base/gf/matrix4d.h>
#include "../src/scene.h"
#include <map>
#include <string_view>
namespace mote {
// Hydra already converts UsdGeomCamera focal length and gate to world units.
void setLens(Camera &camera,float focalLength,float fStop,float focusDistance);
void setClipping(Camera &camera,float nearPlane,float farPlane);
using PackageImages=std::map<std::string,std::string_view>;
// Terminal Hydra input is in metres and Y-up. Standalone adapter checks stage metadata.
Snapshot translate(const pxr::HdSceneIndexBaseRefPtr &input,uint w,uint h,
                   const Camera *overrideCamera=nullptr,const PackageImages *packageImages=nullptr);
}
