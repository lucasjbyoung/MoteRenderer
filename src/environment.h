#pragma once
// Host-side preparation. A cell is a longitude interval times a cosine
// interval. Its area is measured on the unit sphere, including the poles.
namespace mote {
enum SkyMode : uint { Luminance, UniformSphere, BsdfOnly };
struct Environment {
    uint width=0,height=0;
    float intensity=1,rotation=0;
    uint mode=Luminance;
    std::vector<float3> pixels;
    void validate() const {
        if (!width && !height && pixels.empty()) return;
        check(width && height && width<=4096 && height<=2048 &&
              pixels.size()==size_t(width)*height && pixels.size()<=1048576,"Environment dimensions");
        check(std::isfinite(intensity) && intensity>=0 && std::abs(rotation)<=360 && mode<=BsdfOnly,
              "Environment settings");
        for (auto color:pixels)
            check(finite3(color) && simd_reduce_min(color)>=0 && finite3(color*intensity),"Invalid environment radiance");
    }
    std::vector<SkyCell> prepare(LightDistribution &d) const {
        validate();
        if (pixels.empty() || !intensity) return {};
        d.skyWidth=width; d.skyHeight=height;
        d.skyRotation=rotation*(piM/180.f);
        d.sampleSky=mode!=BsdfOnly;
        std::vector<SkyCell> cells(pixels.size());
        const double pi=std::acos(-1.);
        double total=0;
        for (uint y=0;y<height;++y) {
            float high=float(std::cos(pi*y/height)),low=float(std::cos(pi*(y+1)/height));
            for (uint x=0;x<width;++x) {
                uint i=x+y*width;
                auto p=pixels[i]*intensity;
                cells[i]={p,0,0,high,low};
                total+=(.2126*p.x+.7152*p.y+.0722*p.z)*(high-low);
            }
        }
        // Reserve one selector step per cell, then quantise the weighted
        // remainder. Use the actual resulting mass for both MIS directions.
        double sum=0;
        float previous=0;
        for (size_t i=0;i<cells.size();++i) {
            auto &cell=cells[i];
            auto p=cell.value;
            double dy=double(cell.high)-cell.low;
            double uniform=dy/(2*width);
            double mass=(mode==Luminance && total>0)?
                (.2126*p.x+.7152*p.y+.0722*p.z)*dy/total:uniform;
            sum+=mass;
            cell.end=i+1==cells.size()?1.f:float((i+1+std::round(sum*(0x1p24-cells.size())))*0x1p-24);
            check(cell.end>previous && cell.end<=1,"Invalid environment distribution");
            cell.pdf=d.sampleSky?float((double(cell.end)-previous)*width/(2*pi*dy)):0;
            previous=cell.end;
        }
        return cells;
    }
};
}
