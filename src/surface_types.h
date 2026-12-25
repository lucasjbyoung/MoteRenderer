// Plain buffers shared by the Metal and C++ paths. Table references inside
// SurfaceSlot are one-based. A zero reference means no such map.
struct SurfaceSlot {
    uint flags,first,colorMap,roughnessMap,normalMap;
    float strength;
    uint emissionMap;
};
struct Corner { float3 uv,normal; };
enum AttributeBits : uint { HasUV=1, HasNormal=2, FlipGreen=4, RoughGreen=8, RoughBlue=16 };
enum Address : uint { Repeat=0, Edge=1, Udim=2 };
enum Filtering : uint { Nearest=0, Bilinear=1, Trilinear=2, Anisotropic2, Anisotropic4, Anisotropic8, Anisotropic16 };
enum ColorRole : uint { LinearRGB=0, SRGB=1, Raw=2, HDR=3 };
struct TextureInfo {
    float3 missing;
    uint width,height,levels,start;
    uint address,filter,role;
    float bias;
};
static_assert(sizeof(Corner)==32 && sizeof(SurfaceSlot)==28 && sizeof(TextureInfo)==48);
