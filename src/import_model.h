#pragma once
#include "wavefront.h"
#include "gltf_scene.h"

namespace mote::exchange {
inline NSDictionary *convert(NSString *file,NSDictionary *settings,NSDictionary *links) {
    auto section=nameFor(file);
    check(section!=nil,"Unknown model type");
    if ([section isEqual:@"import_3ds"]) return studio::convert(file,settings,links);
    Model model(file,settings,links);
    if ([section isEqual:@"import_obj"]) return obj::Reader(model).read();
    return gltf::Reader(model).read();
}
}
