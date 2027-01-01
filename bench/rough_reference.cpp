// Independent scalar integral over surface slopes for a single interface or a two-sided slab.
// Standalone, double precision, no renderer or sampling headers.
#include <algorithm>
#include <array>
#include <cstring>
#include <cmath>
#include <cstdio>
#include <vector>

namespace {
constexpr double pi = 3.141592653589793;
using Values = std::array<double, 5>;

double smith(double cosine, double width) {
    if (cosine <= 0.) return 0.;
    double t2 = (1.-cosine*cosine)/(cosine*cosine);
    return 2./(1.+std::sqrt(1.+width*width*t2));
}

// Projected GGX slope density in polar coordinates. Substitute slope
// radius = width tan(beta). Its radial density becomes sin(2 beta).
template<class F>
double visit(double angle, double width, double eta, int steps, F add) {
    double vx = -std::sin(angle), vz = std::cos(angle);
    double incident = smith(vz,width)/vz;
    double step = .5*pi/steps;
    double total=0;
    std::vector<double> cs(2*steps), sn(2*steps);
    // Reflection in the plane of incidence preserves all three masks.
    for (int j=0; j<2*steps; ++j) {
        cs[j] = std::cos(step*(j+.5));
        sn[j] = std::sin(step*(j+.5));
    }
    for (int i=0; i<steps; ++i) {
        double beta = step*(i+.5), slope = width*std::tan(beta);
        double hz = 1/std::sqrt(1+slope*slope), radial = slope*hz;
        double mass = std::sin(2*beta)*step/(2*steps)*incident/hz;
        for (int j=0; j<2*steps; ++j) {
            double hx = radial*cs[j], hy = radial*sn[j];
            double c = vx*hx+vz*hz;
            if (c<=0) continue;
            double m = mass*c;
            total += m;
            double t2 = 1-(1-c*c)/(eta*eta);
            double ct = std::sqrt(std::fmax(t2,0.));
            double rs = (c-eta*ct)/(c+eta*ct), rp = (eta*c-ct)/(eta*c+ct);
            double R = t2<=0 ? 1. : .5*(rs*rs+rp*rp);
            // Apply the macroscopic exit mask only on the correct side.
            double z = 2*c*hz-vz;
            if (z>0) {
                double weight = m*R*smith(z,width);
                add(false,2*c*hx-vx,2*c*hy,z,weight);
            }
            if (t2<=0) continue;
            double bend = c/eta-ct;
            z = vz/eta-bend*hz;
            if (z<=0) continue;
            double weight = m*(1-R)*smith(z,width);
            add(true,bend*hx-vx/eta,bend*hy,z,weight);
        }
    }
    return total;
}

Values integrate(double angle, double width, double eta, double bound, double split, int steps, bool correlated) {
    Values sum{};
    sum[4] = visit(angle,width,eta,steps,[&](bool through,double x,double y,double z,double weight) {
        if (correlated) {
            // Average escape at the first collision. Its height CDF is H^A.
            // Cancel the independent Smith exit factor already in weight.
            double a=1/smith(std::cos(angle),width),b=1/smith(z,width);
            weight*=b*(through?a*std::exp(std::lgamma(a)+std::lgamma(b)-std::lgamma(a+b)):a/(a+b-1));
        }
        sum[3] += weight;
        if (std::abs(x)<bound*z && std::abs(y)<bound*z)
            sum[through ? (x<split*z ? 0 : 1) : 2] += weight;
    });
    return sum;
}

using Row = std::vector<double>;

// Interpolate responses linearly in the exit cosine. Deposit each
// weight into the same pair of nodes once, then reuse for every bounce.
void deposit(Row &row, double cosine, double weight) {
    int n=int(row.size())-1;
    double u=std::min(1.,cosine)*n;
    int i=std::min(n-1,int(u));
    row[i]+=(i+1-u)*weight;
    row[i+1]+=(u-i)*weight;
}

void slab(int n, double width) {
    // With uniform illumination and parallel planes the incoming
    // azimuth drops out. Each row starts at the inside of an interface.
    std::vector<Row> reflection(n+1,Row(n+1));
    Row escape(n+1);
    for (int i=1;i<=n;++i) {
        visit(std::acos(double(i)/n),width,1./1.5,n,[&](bool through,double,double,double z,double w) {
            if (through) escape[i]+=w;
            else deposit(reflection[i],z,w);
        });
    }
    for (double angle : {0.,60.}) {
        Row entry(n+1);
        double front=0;
        visit(angle*pi/180.,width,1.5,2*n,[&](bool through,double,double,double z,double w) {
            if (through) deposit(entry,z,w);
            else front+=w;
        });
        // Each escape crosses both boundaries. The two radiance
        // factors cancel, also for paths with internal reflections.
        for (double tau : {.2,.8,2.5}) {
            Row previous(n+1),next(n+1);
            std::printf("%d %.2f %.0f %.2f %.12g",n,width,angle,tau,front);
            for (int depth=2;depth<=8;++depth) {
                double value=front;
                for (int i=1;i<=n;++i) {
                    double power=escape[i];
                    for (int j=1;j<=n;++j) power+=reflection[i][j]*previous[j];
                    next[i]=std::exp(-tau*n/i)*power;
                    value+=entry[i]*next[i];
                }
                previous.swap(next);
                std::printf(" %.12g",value);
            }
            std::puts("");
        }
    }
}
}

int main(int argc,char **argv) {
    if (argc==2 && !std::strcmp(argv[1],"--slab")) {
        for (double width : {.2,.6})
            for (int n : {256,512}) slab(n,width);
        return 0;
    }
    bool correlated=argc==2 && !std::strcmp(argv[1],"--correlated");
    if (argc!=1 && !correlated) return 1;
    int count;
    double degrees, width, eta, bound, split;
    int fields;
    while ((fields=std::scanf("%lf%lf%lf%lf%lf%d",&degrees,&width,&eta,&bound,&split,&count))!=EOF) {
        if (fields!=6) return 1;
        if (!(degrees>=0 && degrees<90 && width>0 && width<=1 && eta>0 &&
              bound>0 && std::abs(split)<bound && count>=32 && count<=8192)) return 1;
        auto result = integrate(degrees*pi/180.,width,eta,bound,split,count,correlated);
        for (double x : result) std::printf(" %.15g",x);
        std::puts("");
    }
    return 0;
}
