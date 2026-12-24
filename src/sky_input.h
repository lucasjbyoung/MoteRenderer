#pragma once
#include "scene.h"
#include <filesystem>
#ifdef MOTE_EXR
#include <ImfTestFile.h>
#include <ImfInputFile.h>
#include <ImfHeader.h>
#include <ImfChannelList.h>
#include <ImfFrameBuffer.h>
#include <ImfStandardAttributes.h>
#endif

namespace mote {
// Preserve linear samples. Maps with an explicit OpenEXR latlong tag and
// USD dome textures face +Z at image centre. Untagged native maps face -Z.
inline Environment readEnvironment(const char *path) {
#ifdef MOTE_EXR
    bool tiled=false,deep=false,multipart=false;
    check(std::filesystem::is_regular_file(path) && Imf::isOpenExrFile(path,tiled,deep,multipart) &&
          !tiled && !deep && !multipart,"Expected a single flat scanline EXR");
    Imf::InputFile input(path);
    auto win=input.header().dataWindow();
    check(input.isComplete() && win.min.x==0 && win.min.y==0 && win==input.header().displayWindow() &&
          win.max.x>=0 && win.max.y>=0 && win.max.x<4096 && win.max.y<2048,"Environment EXR window");
    uint w=win.max.x+1,h=win.max.y+1;
    check(w*h<=1048576,"Environment EXR exceeds one megapixel");
    std::vector<float3> frame(w*h);
    Imf::FrameBuffer fb;
    const char *names[]={"R","G","B"};
    for (uint c=0;c<3;++c) {
        auto ch=input.header().channels().findChannel(names[c]);
        check(ch && (ch->type==Imf::FLOAT || ch->type==Imf::HALF) &&
              ch->xSampling==1 && ch->ySampling==1,"Expected RGB half or float");
        fb.insert(names[c],Imf::Slice(Imf::FLOAT,(char*)frame.data()+c*sizeof(float),
                                    sizeof(float3),sizeof(float3)*w));
    }
    input.setFrameBuffer(fb);
    input.readPixels(0,h-1);
    Environment env;
    if (Imf::hasEnvmap(input.header())) {
        check(Imf::envmap(input.header())==Imf::ENVMAP_LATLONG,"Expected latitude-longitude map");
        env.rotation=180;
    }
    env.width=w; env.height=h;
    env.pixels=std::move(frame);
    env.validate();
    return env;
#else
    (void)path;
    throw std::runtime_error("Environment EXR import requires OpenEXR");
#endif
}
// Environment rows start at the top. Surface UVs start at the bottom.
inline Tile readHDR(const char *path,TextureInfo &info) {
    auto map=readEnvironment(path);
    info.width=map.width; info.height=map.height;
    Tile tile{1001,{}};
    tile.pixels.reserve(map.pixels.size());
    for (uint y=map.height;y>0;--y) for (uint x=0;x<map.width;++x) {
        auto v=map.pixels[(y-1)*map.width+x];
        check(simd_reduce_max(v)<=65504.f,"HDR texture exceeds 65504");
        tile.pixels.push_back(v);
    }
    return tile;
}
}
