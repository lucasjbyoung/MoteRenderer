#pragma once
#include "sequence.h"
#include "image.h"
#include <CoreText/CoreText.h>

namespace mote::shot {
// A bounded preview of published output. No scene evaluation, GPU or host required.
inline void drawTile(CGContextRef dst,CGRect rect,const fs::path &folder,NSDictionary *files,
                     int w,int h,CGColorSpaceRef space) {
    bool png=files[@"frame.png"]!=nil;
    NSString *key=png?@"frame.png":@"frame.rgba";
    auto file=folder/key.UTF8String;
    check(fs::is_regular_file(fs::symlink_status(file)) &&
          (png?fs::file_size(file)<=256ull*1024*1024:fs::file_size(file)==size_t(w)*h*16),
          "Invalid contact sheet source size");
    auto bytes=[NSData dataWithContentsOfFile:name(file) options:NSDataReadingMappedIfSafe error:nullptr];
    check((png || bytes.length==size_t(w)*h*16) && [digest(bytes) isEqual:files[key]],"Frame changed during review");
    if (png) {
        ImageObject source(CGImageSourceCreateWithData((__bridge CFDataRef)bytes,nullptr));
        auto type=CGImageSourceGetType(source);
        check(type && CFEqual(type,CFSTR("public.png")) && CGImageSourceGetCount(source)==1,"Expected one PNG");
        NSDictionary *props=CFBridgingRelease(CGImageSourceCopyPropertiesAtIndex(source,0,nullptr));
        check([props[(__bridge NSString *)kCGImagePropertyPixelWidth] intValue]==w &&
              [props[(__bridge NSString *)kCGImagePropertyPixelHeight] intValue]==h,"Preview dimensions changed");
        ImageObject image(CGImageSourceCreateImageAtIndex(source,0,nullptr));
        check(CGImageGetBitsPerComponent(image)==8,"Expected 8-bit preview");
        CGContextDrawImage(dst,rect,image);
        check(CGImageSourceGetStatusAtIndex(source,0)==kCGImageStatusComplete,"Incomplete frame PNG");
    } else {
        // Use the same transfer and resampler as the authored PNG, leaving the linear film untouched.
        std::vector<unsigned char> rgb(size_t(w)*h*3);
        const float *data=static_cast<const float *>(bytes.bytes);
        for (size_t i=0;i<size_t(w)*h;++i) for (int c=0;c<3;c++) {
            float x=data[4*i+c];
            check(std::isfinite(x) && x>=0,"Invalid frame radiance");
            rgb[i*3+c]=previewByte(x);
        }
        ImageObject provider(CGDataProviderCreateWithData(nullptr,rgb.data(),rgb.size(),nullptr));
        ImageObject image(CGImageCreate(w,h,8,24,w*3,space,kCGImageAlphaNone,provider,nullptr,false,kCGRenderingIntentDefault));
        CGContextDrawImage(dst,rect,image);
    }
}

inline NSData *contactSheet(const fs::path &target,int page) {
    auto path=target/"sequence.json";
    check(fs::is_directory(fs::symlink_status(target)) && fs::is_regular_file(fs::symlink_status(path)) &&
          fs::file_size(path)<=1024*1024,"Expected a Mote sequence directory");
    NSData *bytes=[NSData dataWithContentsOfFile:name(path)];
    check(bytes!=nil,"Cannot read sequence");
    NSDictionary *doc=[NSJSONSerialization JSONObjectWithData:bytes options:0 error:nullptr];
    fields(doc,@[@"version",@"build",@"scene",@"range"]);
    check([doc[@"version"] isEqual:@1] && [doc[@"range"] isKindOfClass:NSDictionary.class],"Unknown sequence");
    NSDictionary *range=doc[@"range"],*settings=range[@"settings"];
    check([settings isKindOfClass:NSDictionary.class],"Invalid sequence settings");
    int w=integer(settings[@"width"],1,16384), h=integer(settings[@"height"],1,16384);
    int first=integer(range[@"start"]),end=integer(range[@"end"],first),step=integer(range[@"step"],1,2000000);
    int count=integer(range[@"count"],1,100000),pages=(count+sheetFrames-1)/sheetFrames;
    check(int64_t(w)*h<=33554432 && count==(end-first)/step+1,"Invalid sequence bounds");
    check(page>=1 && page<=pages,"Contact sheet page outside the range");
    auto identity=digest(bytes);
    int start=(page-1)*sheetFrames,n=std::min(sheetFrames,count-start);
    constexpr int gap=16,tw=288,th=184,strip=34;
    int cols=std::min(4,n),rows=(n+cols-1)/cols;
    int width=cols*(tw+gap)+gap,height=rows*(th+strip+gap)+gap+42;
    ImageObject space(CGColorSpaceCreateWithName(kCGColorSpaceSRGB));
    ImageObject ctx(CGBitmapContextCreate(nullptr,width,height,8,0,space,kCGImageAlphaPremultipliedLast));
    CGContextSetInterpolationQuality(ctx,kCGInterpolationHigh);
    auto box=[&](CGRect r,double a,double b,double c) {
        CGContextSetRGBFillColor(ctx,a,b,c,1);
        CGContextFillRect(ctx,r);
    };
    ImageObject font(CTFontCreateWithName(CFSTR("Menlo-Bold"),14,nullptr));
    auto label=[&](int x,int y,NSString *s,bool muted=false) {
        NSDictionary *attributes=@{(__bridge id)kCTFontAttributeName:(__bridge id)font.value,
            (__bridge id)kCTForegroundColorFromContextAttributeName:@YES};
        NSAttributedString *text=[[NSAttributedString alloc] initWithString:s attributes:attributes];
        ImageObject line(CTLineCreateWithAttributedString((__bridge CFAttributedStringRef)text));
        CGContextSetRGBFillColor(ctx,muted?.70:.90,muted?.66:.88,muted?.98:.96,1);
        CGContextSetTextPosition(ctx,x,y);
        CTLineDraw(line,ctx);
    };
    box(CGRectMake(0,0,width,height),.066,.066,.09);
    label(gap,height-35,@"MOTE  /  FRAMES",true);
    label(width-gap-114,height-35,[NSString stringWithFormat:@"%5d / %-5d",page,pages]);
    for (int i=0;i<n;++i) { @autoreleasepool {
        int frame=first+(start+i)*step,x=gap+(i%cols)*(tw+gap),y=gap+(rows-1-i/cols)*(th+strip+gap);
        auto folder=target/("frame-"+std::to_string(frame));
        auto state=fs::symlink_status(folder);
        box(CGRectMake(x,y,tw,strip),.15,.15,.20);
        box(CGRectMake(x,y+strip,tw,th),.035,.035,.048);
        label(x+12,y+12,[NSString stringWithFormat:@"Frame %d",frame]);
        if (!fs::exists(state)) {
            label(x+tw/2-50,y+strip+th/2-5,@"Not rendered",true);
            continue;
        }
        check(fs::is_directory(state),"Invalid sequence frame");
        auto expected=contents(folder,frame,identity);
        check(matches(folder/"manifest.json",expected),"Frame verification failed during review");
        double scale=std::min(double(tw)/w,double(th)/h);
        int dx=std::max(1,int(round(w*scale))),dy=std::max(1,int(round(h*scale)));
        drawTile(ctx,CGRectMake(x+(tw-dx)/2,y+strip+(th-dy)/2,dx,dy),folder,expected[@"files"],w,h,space);
    }}
    ImageObject sheet(CGBitmapContextCreateImage(ctx));
    auto output=[NSMutableData data];
    ImageObject writer(CGImageDestinationCreateWithData((__bridge CFMutableDataRef)output,CFSTR("public.png"),1,nullptr));
    CGImageDestinationAddImage(writer,sheet,nullptr);
    check(CGImageDestinationFinalize(writer),"Cannot encode contact sheet");
    return output;
}
}
