// Project a ring of incident directions onto the light plane, independently
// of the Metal ray intersections. Units are metres. See docs/DESIGN.md.
#pragma once
#include <algorithm>
#include <cmath>

namespace reference {
struct Edge { double along, across, bound; };

// Clip azimuth against the four edges of a translated, axis-aligned square.
// The projected intercept has denominator c + d cos(phi) and horizontal
// numerators a cos(phi) + b and k sin(phi) in the local meridian frame.
inline double fraction(const Edge *edges,double a,double b,double k,double c,double d,double tilt) {
    double cut[10]={0,2*M_PI};
    int n=2;
    struct Limit { double u,v,w; };
    Limit active[4];
    int count=0;
    for (int i=0;i<4;++i) {
        auto [along,across,bound]=edges[i];
        double u=a*along-bound*d,v=k*across,w=c*bound-b*along;
        double length=std::hypot(u,v);
        if (w>=length) continue;
        if (w<=-length) return 0;
        active[count++]={u,v,w};
        double phase=std::atan2(v,u),span=std::acos(w/length);
        for (double root:{phase-span,phase+span})
            cut[n++]=root<0?root+2*M_PI:root;
    }
    if (!count) return 1;
    std::sort(cut,cut+n);
    double total=0;
    for (int j=1;j<n;++j) {
        double lo=cut[j-1],hi=cut[j],mid=(lo+hi)*.5;
        bool ok=true;
        for (int i=0;i<count;++i) {
            auto [u,v,w]=active[i];
            if (u*std::cos(mid)+v*std::sin(mid)>w) { ok=false; break; }
        }
        if (ok) total+=hi-lo+tilt*(std::sin(hi)-std::sin(lo));
    }
    return total/(2*M_PI);
}

inline double focus(double x,double y,double lightX,int steps) {
    constexpr double radius=.45,ior=1.5,halfWidth=.025;
    double r=std::hypot(x,y),distance=std::hypot(1.,r);
    double ex=r?x/r:1,ey=r?y/r:0;
    Edge edges[4]={{ex,-ey,halfWidth+lightX},{-ex,ey,halfWidth-lightX},
                   {ey,ex,halfWidth},{-ey,-ex,halfWidth}};
    double step=radius*radius/((1+r*r)*steps),total=0;
    for (int i=0;i<steps;++i) {
        double s=std::sqrt((i+.5)*step);
        double incident=std::asin(distance*s/radius);
        double transmitted=std::asin(distance*s/(radius*ior));
        double beta=std::asin(s)-2*(incident-transmitted);
        double v=std::sin(beta),c=std::cos(beta);
        if (c+std::abs(r*v)<=0) continue;
        double part=fraction(edges,2*v+(1+r*r)*s,-2*r*c,distance*(2*v+s),
                             c,r*v,r*s/std::sqrt(1-s*s));
        if (!part) continue;
        double ci=std::cos(incident),ct=std::cos(transmitted);
        double rs=(ci-ior*ct)/(ci+ior*ct),rp=(ior*ci-ct)/(ior*ci+ct);
        double t=1-(rs*rs+rp*rp)*.5;
        total+=part*t*t;
    }
    return .75*4*step*total/distance;
}
}
