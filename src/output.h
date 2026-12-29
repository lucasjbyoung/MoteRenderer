#pragma once
#include <string>
#include <stdexcept>
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <ImageIO/ImageIO.h>
#import <CoreGraphics/CoreGraphics.h>
#include <chrono>
#include <cstdio>
#include <vector>
#ifdef MOTE_EXR
#include <ImfRgbaFile.h>
#include <ImfInputFile.h>
#include <ImfChannelList.h>
#include <ImfFrameBuffer.h>
#endif
#include "trace.h"

using Frame = std::vector<float3>;
using Clock = std::chrono::steady_clock;
inline double elapsed(Clock::time_point start) {
    return std::chrono::duration<double>(Clock::now()-start).count();
}
static void requireOutput(bool ok,const char *why) {
    if (!ok) throw std::runtime_error(why);
}
inline unsigned char previewByte(float radiance) {
    float x=radiance/(1+radiance); // Reinhard per channel, preview only
    float y=x<=0.0031308f ? 12.92f*x : 1.055f*std::pow(x,1/2.4f)-0.055f;
    return std::lround(255*y);
}
static void save(const Frame &frame, uint w, uint h, const char *base="build/mote") {
    requireOutput(w && h && frame.size()==size_t(w)*h,"Frame size mismatch");
    std::string stem(base);
    std::vector<unsigned char> bytes;
#ifdef MOTE_EXR
    std::vector<Imf::Rgba> hdr;
#endif
    for (auto p:frame) {
#ifdef MOTE_EXR
        hdr.push_back(Imf::Rgba(p.x,p.y,p.z,1));
#endif
        for (int c=0;c<3;c++) bytes.push_back(previewByte(p[c]));
    }
    auto data=CGDataProviderCreateWithData(nullptr,bytes.data(),bytes.size(),nullptr);
    auto space=CGColorSpaceCreateWithName(kCGColorSpaceSRGB);
    auto img=CGImageCreate(w,h,8,24,w*3,space,kCGImageAlphaNone,data,nullptr,false,kCGRenderingIntentDefault);
    auto url=[NSURL fileURLWithPath:[NSString stringWithUTF8String:(stem+".png").c_str()]];
    auto dst=CGImageDestinationCreateWithURL((__bridge CFURLRef)url,CFSTR("public.png"),1,nullptr);
    requireOutput(img && dst,"PNG initialization failed");
    CGImageDestinationAddImage(dst,img,nullptr);
    bool saved=CGImageDestinationFinalize(dst);
    CFRelease(dst);
    CGImageRelease(img);
    CGColorSpaceRelease(space);
    CGDataProviderRelease(data);
    requireOutput(saved,"PNG write failed");
    puts((stem+".png").c_str());
#ifdef MOTE_EXR
    const auto path=stem+".exr";
    {
        Imf::RgbaOutputFile file(path.c_str(),w,h,Imf::WRITE_RGB);
        file.setFrameBuffer(hdr.data(),1,w);
        file.writePixels(h);
    }
    // Independent channel-based reader. Compare to native binary16 rounding
    // from the original float film, never the packed writer input or preview.
    Imf::InputFile file(path.c_str());
    auto win=file.header().dataWindow();
    requireOutput(win.min.x==0 && win.min.y==0 && win.max.x==int(w)-1 && win.max.y==int(h)-1
            && file.header().displayWindow()==win, "EXR windows");
    Frame decoded(frame.size());
    Imf::FrameBuffer fb;
    const char *names[]={"R","G","B"};
    for (uint c=0;c<3;++c) {
        auto ch=file.header().channels().findChannel(names[c]);
        requireOutput(ch && ch->type==Imf::HALF && ch->xSampling==1 && ch->ySampling==1,"EXR channels");
        fb.insert(names[c],Imf::Slice(Imf::FLOAT,(char*)decoded.data()+c*sizeof(float),
                                      sizeof(float3),sizeof(float3)*w));
    }
    file.setFrameBuffer(fb);
    file.readPixels(0,h-1);
    double peak=0, maxError=0;
    for (size_t i=0;i<frame.size();++i) for (uint c=0;c<3;++c) {
        double x=decoded[i][c];
        requireOutput(std::isfinite(x) && x==float((_Float16)frame[i][c]),"EXR pixel mismatch");
        peak=std::max(peak,x);
        maxError=std::max(maxError,std::abs(x-frame[i][c]));
    }
    printf("%s %zu RGB half pixels PASS peak=%.6g maxQuantization=%.6g\n",
           path.c_str(),frame.size(),peak,maxError);
#else
    puts("OpenEXR disabled, EXR check skipped");
#endif
}
