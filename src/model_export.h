#pragma once
#include "gltf_export.h"
#include "obj_export.h"
#include "polygon_export.h"

namespace mote::delivery {
inline NSDictionary *exportModel(Request &r,NSDictionary *doc) {
    bool polygon=r.format=="ply" || r.format=="stl";
    check(polygon || r.format=="glb" || r.format=="gltf" || r.format=="obj","Choose glb, gltf, obj, ply or stl");
    auto scene=r.evaluate(doc);
    if (polygon) return PolygonExport(scene,r).run();
    if (r.format=="obj") return Wavefront(scene).run(r);
    return GLTF(scene,r.format=="glb").run(r);
}
}
