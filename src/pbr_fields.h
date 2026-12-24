enum Socket : uint {
#define PBR_FLOAT(name,...) Socket_##name,
#define PBR_COLOR PBR_FLOAT
#define PBR_AXIS PBR_FLOAT
#define PBR_BOOL PBR_FLOAT
#include "pbr_fields.def"
#undef PBR_COLOR
#undef PBR_AXIS
#undef PBR_BOOL
#undef PBR_FLOAT
    SocketCount
};
