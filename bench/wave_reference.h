// Independent double precision root isolation by left-first subdivision.
// The maximum deviation from an endpoint chord over length h is M*h*h/8
// if the magnitude of the second derivative is at most M.
namespace reference {
struct WaveHitPoint { double t=-1; double3 normal{}; };

struct Profile {
    WaveRay ray;
    const WaveField &field;
    double curvature=0;
    explicit Profile(WaveRay r,const WaveField &s):ray(r),field(s) {
        for (uint j=0;j<s.count;j++) {
            auto k=s.terms[j];
            double f=double(r.direction.x)*k.x+double(r.direction.z)*k.y;
            curvature+=std::abs(k.z)*f*f;
        }
    }
    double gap(double t,double3 *normal=nullptr) const {
        double x=ray.origin.x+t*ray.direction.x,z=ray.origin.z+t*ray.direction.z;
        double g=ray.origin.y+t*ray.direction.y;
        double3 n={0,1,0};
        for (uint j=0;j<field.count;j++) {
            auto k=field.terms[j];
            double phase=x*k.x+z*k.y+k.w;
            g-=k.z*std::sin(phase);
            if (normal) {
                double slope=k.z*std::cos(phase);
                n.x-=slope*k.x;
                n.z-=slope*k.y;
            }
        }
        if (normal) *normal=normalize(n);
        return g;
    }
    double search(double l,double a,double r,double b) const {
        if (a==0) return l;
        double h=r-l;
        if (a*b>0 && std::min(std::abs(a),std::abs(b))>curvature*h*h/8) return -1;
        if (h<1e-10) return a*b<=0?(l+r)/2:-1;
        double t=.5*(l+r),g=gap(t);
        double left=search(l,a,t,g);
        return left>=0?left:search(t,g,r,b);
    }
    WaveHitPoint first() const {
        double a=ray.nearT,b=ray.farT;
        WaveHitPoint hit;
        if (a>=b) return hit;
        double t=search(a,gap(a),b,gap(b));
        if (t>=a && t<b) {
            hit.t=t;
            gap(t,&hit.normal);
        }
        return hit;
    }
};
}
