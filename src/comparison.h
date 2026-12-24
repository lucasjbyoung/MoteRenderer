#pragma once
#include <cmath>
#include <filesystem>
#include <fstream>
#include <vector>
#import <Foundation/Foundation.h>

namespace mote {
// Read one span per row. Keep CPU reduction order fixed, avoid loading two
// entire films, and take dimensions from the native result metadata.
struct FilmReader {
    std::ifstream input;
    uint width,height;
    explicit FilmReader(const std::filesystem::path &dir) {
        auto file=dir/"result.json";
        check(std::filesystem::is_regular_file(file) && std::filesystem::file_size(file)<=1048576,
              "Expected native result.json");
        NSData *bytes=[NSData dataWithContentsOfFile:[NSString stringWithUTF8String:file.c_str()]];
        id info=bytes?[NSJSONSerialization JSONObjectWithData:bytes options:0 error:nullptr]:nil;
        check([info isKindOfClass:[NSDictionary class]],"Invalid render metadata");
        auto size=[&](NSString *key) {
            id n=info[key];
            check([n isKindOfClass:[NSNumber class]] && CFGetTypeID((__bridge CFTypeRef)n)!=CFBooleanGetTypeID() &&
                  [n doubleValue]>=1 && [n doubleValue]<=16384 && [n doubleValue]==[n unsignedIntValue],
                  "Invalid film dimension");
            return [n unsignedIntValue];
        };
        width=size(@"width"); height=size(@"height");
        check(size_t(width)*height<=[controls()[@"max_pixels"] unsignedIntValue],"Film too large");
        auto frame=dir/"frame.rgba";
        check(std::filesystem::is_regular_file(frame) &&
              std::filesystem::file_size(frame)==size_t(width)*height*4*sizeof(float),
              "Need a full raw Mote frame. Render with format raw or all");
        input.open(frame,std::ios::binary);
        check(input.good(),"Cannot open raw frame");
    }
    void read(uint x,uint y,std::vector<float> &row) {
        std::streamoff offset=std::streamoff(size_t(y)*width+x)*4*sizeof(float);
        if (x || row.size()!=size_t(width)*4 || input.tellg()!=offset) input.seekg(offset);
        input.read(reinterpret_cast<char *>(row.data()),row.size()*sizeof(float));
        check(input.good(),"Failed to read raw film row");
    }
};

inline NSDictionary *compareFilms(const std::filesystem::path &reference,const std::filesystem::path &candidate,
                                   bool crop,uint x,uint y,uint width,uint height) {
    FilmReader a(reference),b(candidate);
    check(a.width==b.width && a.height==b.height,"Comparison requires equal film dimensions");
    if (!crop) { width=a.width; height=a.height; }
    check(width && height && x<a.width && y<a.height && width<=a.width-x && height<=a.height-y,
          "Comparison region outside film");
    std::vector<float> left(4*width),right(4*width);
    double norm=0,error=0,peak=0,bias[3]{},square[3]{};
    uint px=x,py=y,channel=0,changed=0;
    for (uint j=y;j<y+height;j++) {
        a.read(x,j,left);
        b.read(x,j,right);
        for (uint i=0;i<width;i++) {
            bool different=false;
            check(left[4*i+3]==1 && right[4*i+3]==1,"Expected opaque raw film");
            for (uint c=0;c<3;c++) {
                double l=left[4*i+c],r=right[4*i+c],d=r-l;
                check(std::isfinite(d),"Nonfinite linear sample");
                norm+=l*l;
                error+=d*d;
                bias[c]+=d;
                square[c]+=d*d;
                if (std::abs(d)>peak) { peak=std::abs(d); px=x+i; py=j; channel=c; }
                different|=d!=0;
            }
            changed+=different;
        }
    }
    double count=double(width)*height;
    id relative=norm?@(std::sqrt(error/norm)):(error?(id)[NSNull null]:@0);
    id location=peak?(id)@{@"x":@(px),@"y":@(py),@"channel":@[@"R",@"G",@"B"][channel]}:[NSNull null];
    return @{@"region":@[@(x),@(y),@(width),@(height)],@"pixels":@(width*height),
             @"different_pixels":@(changed),@"max_absolute":@(peak),@"peak":location,
             @"relative_l2":relative,@"rmse":@(std::sqrt(error/(3*count))),
             @"bias_rgb":@[@(bias[0]/count),@(bias[1]/count),@(bias[2]/count)],
             @"rmse_rgb":@[@(sqrt(square[0]/count)),@(sqrt(square[1]/count)),@(sqrt(square[2]/count))]};
}
}
