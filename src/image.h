#pragma once
#include "scene.h"
#include <CoreGraphics/CoreGraphics.h>
#include <ImageIO/ImageIO.h>
#include <filesystem>

namespace mote {
// Scoped CF ownership. The explicit role in the material controls conversion,
// so first assign device RGB without altering the stored channel samples.
template<class T> struct ImageObject {
    T value;
    explicit ImageObject(T v):value(v) { check(v!=nullptr,"ImageIO object creation failed"); }
    ImageObject(const ImageObject&)=delete;
    ~ImageObject() { CFRelease(value); }
    operator T() const { return value; }
};
inline Tile decodeRaster(CGImageSourceRef source,TextureInfo &texture,uint number,bool allowJPEG,size_t maxPixels) {
    auto type=CGImageSourceGetType(source);
    check(type && (CFEqual(type,CFSTR("public.png")) || (allowJPEG && CFEqual(type,CFSTR("public.jpeg")))) && CGImageSourceGetCount(source)==1,
          allowJPEG?"Expected a single PNG or JPEG":"Expected a single PNG");
    ImageObject image(CGImageSourceCreateImageAtIndex(source,0,nullptr));
    auto w=CGImageGetWidth(image),h=CGImageGetHeight(image);
    check(w && h && w<=16384 && h<=16384 && w*h<=maxPixels && CGImageGetBitsPerComponent(image)==8,
          "Expected an 8-bit PNG up to 16 megapixels");
    check(CGColorSpaceGetModel(CGImageGetColorSpace(image))==kCGColorSpaceModelRGB,
          "Expected RGB texture");
    ImageObject rgb(CGColorSpaceCreateDeviceRGB());
    ImageObject raw(CGImageCreateCopyWithColorSpace(image,rgb));
    std::vector<unsigned char> bytes(w*h*4);
    ImageObject context(CGBitmapContextCreate(bytes.data(),w,h,8,4*w,rgb,
        uint32_t(kCGImageAlphaPremultipliedLast)|uint32_t(kCGBitmapByteOrder32Big)));
    CGContextSetBlendMode(context,kCGBlendModeCopy);
    CGContextSetInterpolationQuality(context,kCGInterpolationNone);
    CGContextDrawImage(context,CGRectMake(0,0,w,h),raw);
    check(CGImageSourceGetStatusAtIndex(source,0)==kCGImageStatusComplete,"Incomplete PNG");
    check((!texture.width && !texture.height) || (texture.width==w && texture.height==h),
          "All tiles need matching dimensions");
    texture.width=uint(w); texture.height=uint(h);
    Tile out{number,{}};
    out.pixels.reserve(w*h);
    for (size_t y=0;y<h;++y) for (size_t x=0;x<w;++x) {
        auto p=bytes.data()+4*((h-1-y)*w+x);
        check(p[3]==255,"Texture alpha unsupported");
        out.pixels.push_back(vec(p[0],p[1],p[2])/255.f);
    }
    return out;
}
inline Tile readPNG(const std::string &file,TextureInfo &texture,uint number=1001) {
    check(std::filesystem::is_regular_file(file),"Missing local texture");
    ImageObject url(CFURLCreateFromFileSystemRepresentation(nullptr,
        reinterpret_cast<const UInt8 *>(file.data()),file.size(),false));
    ImageObject source(CGImageSourceCreateWithURL(url,nullptr));
    return decodeRaster(source,texture,number,false,16777216);
}
}
