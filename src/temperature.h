#pragma once
#include "trace.h"
#include <algorithm>
#include <array>
#include <vector>

namespace mote {
// Relative spectral radiance. The common Planck prefactor and wavelength
// step cancel when dividing Y by the 3000 K reference luminance.
inline float3 blackbodyRGB(float kelvin) {
    if (kelvin==0) return vec(0);
    static const auto rgb=[] {
        // Piecewise Gaussian observer, Wyman et al. (2013), eq. 4, table 1.
        // See docs/DEPENDENCIES.md for sources and the independent CIE test.
        std::array<double,95> observer{};
        for (int i=0;i<95;++i) {
            double nm=360+5*i;
            auto lobe=[&](double peak,double left,double right) {
                double x=(nm-peak)*(nm<peak?left:right);
                return std::exp(-.5*x*x);
            };
            observer[i]=.821*lobe(568.8,.0213,.0247)+.286*lobe(530.9,.0613,.0322);
            observer[i]*=std::pow(560./nm,5);
        }
        auto luminance=[&](double k) {
            double sum=0;
            for (int i=0;i<95;++i) sum+=observer[i]/std::expm1(14387768.77503934/((360+5*i)*k));
            return sum;
        };
        double reference=luminance(3000);
        std::array<float3,5501> table{};
        for (int i=0;i<=5500;++i) {
            double k=1000+2*i;
            // Krystek (1985), rational Planckian locus in CIE 1960 UCS.
            double u=(.860117757+k*(.000154118254+k*1.28641212e-7))/
                     (1+k*(.000842420235+k*7.08145163e-7));
            double v60=(.317398726+k*(.0000422806245+k*4.20481691e-8))/
                       (1+k*(-.0000289741816+k*1.61456053e-7));
            double y=luminance(k)/reference;
            simd_double3 c={1.5*y*u/v60,y,y*((2-.5*u)/v60-5)};
            // Linear Rec.709. Clip negative channels, then preserve luminance.
            simd_double3 raw={3.24096994*c.x-1.53738318*c.y-.49861076*c.z,
                              -.96924364*c.x+1.87596750*c.y+.04155506*c.z,
                               .05563008*c.x-.20397696*c.y+1.05697151*c.z};
            auto v=simd_max(raw,simd_double3{});
            v*=c.y/(.21263901*v.x+.71516868*v.y+.07219232*v.z);
            table[i]=vec(v.x,v.y,v.z);
        }
        return table;
    }();
    float index=(kelvin-1000)*.5f;
    int i=std::min(5499,int(index));
    return rgb[i]+(rgb[i+1]-rgb[i])*(index-i);
}

struct FogTemperature {
    float kelvin=0,strength=0,base=0,low=0,high=1;
    float3 manual={};
    struct Stop { float kelvin; float3 rgb; };
    std::vector<Stop> ramp;
    bool baked=false,independent=false;
    // Map before resampling. A cold cell contributes no light even when
    // the first stop is bright. Payloads on Metal remain linear RGB.
    float3 unitSource(float k) const {
        if (ramp.empty()) return blackbodyRGB(k);
        if (k==0) return vec(0);
        if (k<=ramp.front().kelvin) return ramp.front().rgb;
        if (k>=ramp.back().kelvin) return ramp.back().rgb;
        auto upper=std::lower_bound(ramp.begin(),ramp.end(),k,
            [](const Stop &stop,float key) { return stop.kelvin<key; });
        const auto &a=*(upper-1),&b=*upper;
        if (k==b.kelvin) return b.rgb;
        float t=(k-a.kelvin)/(b.kelvin-a.kelvin);
        return (1-t)*a.rgb+t*b.rgb;
    }
    std::vector<float> values;
    std::vector<float3> radiance;
    float3 cellSource(size_t i,float rho) const {
        return radiance.empty()?source(at(i,rho)):radiance[i]*strength;
    }
    float at(size_t i,float rho) const {
        if (!values.empty()) return values[i];
        if (!base) return kelvin;
        return base+(kelvin-base)*std::clamp((rho-low)/(high-low),0.f,1.f);
    }
    float3 source(float k) const { return strength>0?unitSource(k)*strength:vec(0); }
};
}
