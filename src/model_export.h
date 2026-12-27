#pragma once
#include "gltf_export.h"
#include "obj_export.h"

namespace mote::delivery {
inline NSDictionary *exportModel(Request &r,NSDictionary *doc) {
    check(r.format=="glb" || r.format=="gltf" || r.format=="obj","Choose glb, gltf or obj");
    auto scene=r.evaluate(doc);
    if (r.format=="obj") return Wavefront(scene).run(r);
    return GLTF(scene,r.format=="glb").run(r);
}
}
