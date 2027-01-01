// Independent double precision reference for a lossless, isolated interface.
// Sample the projected visible disk instead of the renderer's spherical cap.
// Work directly in height quantiles. No renderer code, light sampling or MIS.
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <random>
#include <stdexcept>

namespace {
constexpr double pi=3.141592653589793;
struct Vector {
    double x,y,z;
    Vector operator*(double k) const { return {x*k,y*k,z*k}; }
    Vector operator+(Vector b) const { return {x+b.x,y+b.y,z+b.z}; }
};
double dot(Vector a,Vector b) { return a.x*b.x+a.y*b.y+a.z*b.z; }
Vector unit(Vector a) { return a*(1/std::sqrt(dot(a,a))); }
struct Oracle {
    std::mt19937_64 rng{713195};
    double width,ratio;
    double random() { return ((rng()>>12)+.5)*0x1p-52; }

    Vector normal(Vector view) {
        Vector s=unit({view.x*width,view.y*width,view.z});
        double t=std::hypot(s.x,s.y);
        Vector x=t>0 ? Vector{-s.y/t,s.x/t,0} : Vector{1,0,0};
        Vector y={-s.z*x.y,s.z*x.x,t};
        double r=std::sqrt(random()),phi=2*pi*random();
        double u=r*std::cos(phi),v=r*std::sin(phi);
        // Each disk chord loses the portion hidden below the surface.
        double fraction=.5*(1+s.z);
        v=v*fraction+(1-fraction)*std::sqrt(1-u*u);
        Vector h=x*u+y*v+s*std::sqrt(std::max(0.,1-u*u-v*v));
        return unit({width*h.x,width*h.y,std::max(0.,h.z)});
    }

    void run(double angle,int count,bool orders) {
        double theta=angle*pi/180;
        double tangent=std::sin(theta)/ratio;
        double split=tangent<1?tangent/std::sqrt(1-tangent*tangent):1.5;
        std::array<int,8> bins{};
        int highest=0;
        double steps=0,steps2=0,cosine=0,cosine2=0;
        int reflected=0;
        for (int i=0;i<count;++i) {
            Vector d{std::sin(theta),0,-std::cos(theta)};
            double height=1;
            bool glass=false;
            int order=0;
            for (;;) {
                double z=std::abs(d.z);
                double lambda=.5*(std::hypot(z,width*std::hypot(d.x,d.y))/z-1);
                double u=random();
                if (d.z>0) {
                    if (u<=std::pow(height,lambda)) break;
                    height/=std::pow(u,1/lambda);
                } else height*=std::pow(u,1/(1+lambda));
                if (++order>(orders?32768:4096) || !(height>=0 && height<=1))
                    throw std::runtime_error("Invalid reference path");
                Vector m=normal(d*(-1));
                double c=-dot(m,d),eta=glass?1/ratio:ratio;
                if (!(c>0)) throw std::runtime_error("Invisible reference normal");
                double sin2=(1-c*c)/(eta*eta);
                double ct=std::sqrt(std::max(0.,1-sin2));
                double rs=(c-eta*ct)/(c+eta*ct),rp=(eta*c-ct)/(eta*c+ct);
                if (sin2>=1 || random()<.5*(rs*rs+rp*rp)) {
                    d=unit(d+m*(2*c));
                } else {
                    d=unit(d*(1/eta)+m*(c/eta-ct));
                    d.z=-d.z;
                    height=1-height;
                    glass=!glass;
                }
            }
            if (!(d.z>0 && order>0)) throw std::runtime_error("Invalid exit");
            highest=std::max(highest,order);
            if (orders) {
                steps+=order;
                steps2+=double(order)*order;
                reflected+=!glass;
                cosine+=glass?-d.z:d.z;
                cosine2+=d.z*d.z;
                continue;
            }
            bool miss=std::max(std::abs(d.x),std::abs(d.y))>=16*d.z;
            int bin=miss?3:!glass?2:d.x<split*d.z?0:1;
            ++bins[bin];
            if (order==1) ++bins[4+bin];
        }
        if (orders) {
            std::printf("%.17g %.17g %d %.17g %.17g %d\n",steps,steps2,reflected,cosine,cosine2,highest);
            return;
        }
        for (int n:bins) std::printf("%d ",n);
        std::printf("%d\n",highest);
    }
};
}

int main(int argc,char **argv) {
    bool orders=argc==2 && !std::strcmp(argv[1],"--orders");
    if (argc!=1 && !orders) return 1;
    double angle;
    int count,fields;
    Oracle run;
    while ((fields=std::scanf("%lf%lf%lf%d",&angle,&run.width,&run.ratio,&count))!=EOF) {
        if (fields!=4 || !(angle>=0 && angle<=(orders?89.9999:89.99) && run.width>=.02 && run.width<=1 &&
            run.ratio>=1./3 && run.ratio<=3 && count>=1 && count<=(orders?32768:4194304))) return 1;
        run.run(angle,count,orders);
    }
}
