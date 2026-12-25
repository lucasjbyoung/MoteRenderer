#pragma once
#include <pxr/imaging/hd/sceneIndex.h>
#include <pxr/base/gf/matrix4d.h>
#include "../src/scene.h"
namespace mote {
// Hydra already converts UsdGeomCamera focal length and gate to world units.
void setLens(Camera &camera,float focalLength,float fStop,float focusDistance);
void setClipping(Camera &camera,float nearPlane,float farPlane);
// Terminal Hydra input is in metres and Y-up. Standalone adapter checks stage metadata.
Snapshot translate(const pxr::HdSceneIndexBaseRefPtr &input,uint w,uint h,
                   const Camera *overrideCamera=nullptr);
}
