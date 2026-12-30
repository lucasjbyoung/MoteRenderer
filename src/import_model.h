#pragma once
#include "polygon_import.h"
#include "alembic_import.h"
#include "gltf_scene.h"
#include "vdb_import.h"

namespace mote::exchange {
inline NSDictionary *convert(NSString *file,NSDictionary *settings,NSDictionary *links,bool (^cancelled)()=nil,NSArray *files=nil) {
    auto section=nameFor(file);
    check(section!=nil,"Unknown model type");
    if ([section isEqual:@"import_3ds"]) return studio::convert(file,settings,links);
    Model model(file,settings,links);
    if ([section isEqual:@"import_ply"]) return polygon::readPLY(model,cancelled);
    if ([section isEqual:@"import_stl"]) return polygon::readSTL(model,cancelled);
    if ([section isEqual:@"import_vdb"]) return vdb::read(model,cancelled,files);
    if ([section isEqual:@"import_abc"]) return abc::read(model,cancelled);
    if ([section isEqual:@"import_obj"]) return obj::Reader(model).read(cancelled);
    return gltf::Reader(model).read();
}
}
