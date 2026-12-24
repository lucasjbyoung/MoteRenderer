#pragma once
#include "renderer.h"
#include <filesystem>
#include <cstring>
#include <fstream>
#ifdef MOTE_EXR
#include <ImfChannelList.h>
#include <ImfFrameBuffer.h>
#include <ImfHeader.h>
#include <ImfInputFile.h>
#include <ImfOutputFile.h>
#endif

namespace mote {
#ifdef MOTE_EXR
struct Channel { const char *name; Imf::PixelType type; size_t offset; };
template<typename Pixel,size_t N>
inline void typedExr(const std::filesystem::path &,std::vector<Pixel> &,uint,uint,const Channel (&)[N]);
inline void geometryExr(const std::filesystem::path &path,GeometryFilm &film,uint w,uint h) {
    using Pixel=GeometrySample;
    const Channel channels[]={
        {"Z",Imf::FLOAT,offsetof(Pixel,z)}, {"N.X",Imf::FLOAT,offsetof(Pixel,nx)},
        {"N.Y",Imf::FLOAT,offsetof(Pixel,ny)}, {"N.Z",Imf::FLOAT,offsetof(Pixel,nz)},
        {"id.instance",Imf::UINT,offsetof(Pixel,object)}, {"id.material",Imf::UINT,offsetof(Pixel,material)},
        {"id.primitive",Imf::UINT,offsetof(Pixel,primitive)}, {"id.light",Imf::UINT,offsetof(Pixel,light)}};
    typedExr(path,film,w,h,channels);
    printf("Geometry EXR %zu pixels, 4 FLOAT + 4 UINT channels PASS\n",film.size());
}
template<typename Pixel,size_t N>
inline void typedExr(const std::filesystem::path &path,std::vector<Pixel> &film,uint w,uint h,const Channel (&channels)[N]) {
    auto frame=[&](Pixel *base) {
        Imf::FrameBuffer fb;
        for (const auto &c:channels)
            fb.insert(c.name,Imf::Slice(c.type,reinterpret_cast<char*>(base)+c.offset,sizeof(Pixel),sizeof(Pixel)*w));
        return fb;
    };
    {
        Imf::Header header(w,h);
        for (const auto &c:channels) header.channels().insert(c.name,Imf::Channel(c.type));
        Imf::OutputFile out(path.c_str(),header);
        out.setFrameBuffer(frame(film.data()));
        out.writePixels(h);
    }
    Imf::InputFile input(path.c_str());
    auto window=input.header().dataWindow();
    check(window.min.x==0 && window.min.y==0 && window.max.x==int(w)-1 && window.max.y==int(h)-1 &&
          window==input.header().displayWindow(),"Typed EXR window");
    for (const auto &c:channels) {
        auto ch=input.header().channels().findChannel(c.name);
        check(ch && ch->type==c.type && ch->xSampling==1 && ch->ySampling==1,"Typed EXR channel");
    }
    std::vector<Pixel> decoded(film.size());
    input.setFrameBuffer(frame(decoded.data()));
    input.readPixels(0,h-1);
    check(!std::memcmp(decoded.data(),film.data(),film.size()*sizeof(Pixel)),"Typed EXR readback");
}
#endif
// The IID standard error is a diagnostic proxy for stratified samples.
inline void saveSampling(const std::filesystem::path &dir,const MomentFilm &moments,uint w,uint h,const std::string &format) {
    check(moments.size()==size_t(w)*h,"Sampling film size");
    std::vector<Stats> film;
    film.reserve(moments.size());
    for (auto s:moments) film.push_back(statistics(s));
    if (format!="images") {
        std::ofstream file(dir/"frame.stats",std::ios::binary);
        file.exceptions(std::ios::badbit|std::ios::failbit);
        file.write(reinterpret_cast<const char *>(film.data()),film.size()*sizeof(Stats));
        file.close();
    }
#ifdef MOTE_EXR
    if (format!="raw") {
        const Channel channels[]={
            {"samples",Imf::UINT,offsetof(Stats,count)},{"luminance",Imf::FLOAT,offsetof(Stats,mean)},
            {"variance",Imf::FLOAT,offsetof(Stats,variance)},{"standardError",Imf::FLOAT,offsetof(Stats,error)}};
        typedExr(dir/"frame.sampling.exr",film,w,h,channels);
        printf("Sampling EXR %zu pixels, 3 FLOAT + 1 UINT channels PASS\n",film.size());
    }
#endif
}
inline void saveGeometry(const std::filesystem::path &dir,GeometryFilm &film,uint w,uint h,const std::string &format) {
    check(film.size()==size_t(w)*h,"Geometry film size");
    for (auto s:film) {
        float n2=s.nx*s.nx+s.ny*s.ny+s.nz*s.nz;
        check(std::isfinite(s.z) && s.z>=0 && (s.z==0?n2==0:std::abs(n2-1)<1e-4f),"Invalid geometry sample");
    }
    if (format!="images") {
        std::ofstream file(dir/"frame.geom",std::ios::binary);
        file.exceptions(std::ios::badbit|std::ios::failbit);
        file.write(reinterpret_cast<const char *>(film.data()),film.size()*sizeof(GeometrySample));
        file.close();
    }
#ifdef MOTE_EXR
    if (format!="raw") geometryExr(dir/"frame.geometry.exr",film,w,h);
#endif
}
}
