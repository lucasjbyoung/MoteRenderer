#ifdef __METAL_VERSION__
#define WORLD instance_acceleration_structure
#define READ device const
#else
#define WORLD const CpuWorld &
#define READ const
#endif
struct Tables {
    READ float3 *positions;
    READ uint *indices;
    READ MeshRange *meshes;
    READ Instance *objects;
    READ Material *materials;
    READ AreaLight *lights;
    READ SurfaceSlot *slots;
    READ Corner *corners;
    READ TextureInfo *images;
    READ uint *offsets;
    READ float3 *texels;
    READ SkyCell *sky;
    READ float *density;
#ifdef MOTE_PBR
    READ Instruction *program;
#endif
#ifdef __METAL_VERSION__
    constant LightDistribution *distribution;
    constant FogHull *secondHull;
#else
    const LightDistribution *distribution;
    const FogHull *secondHull=nullptr;
#endif
};
inline Contact traceScene(WORLD world,Tables data,Query q) {
#ifdef __METAL_VERSION__
    return traceMesh(world,q,data.positions);
#else
    (void)data;
    return traceMesh(world,q);
#endif
}
