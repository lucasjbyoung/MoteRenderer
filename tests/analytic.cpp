#include "../src/trace.h"
#include <cstdio>
#include <cstdlib>

static void expect(bool ok, const char *why) {
    if (!ok) { fprintf(stderr,"Analytic check failed: %s\n",why); std::exit(1); }
}
int main() {
    const double pi=std::acos(-1.0);
    Sphere s{vec(0),vec(0.85f,0.4f,0.1f),2,0};
    float3 n=vec(0,0,1);
    expect(intersectSphere(5*n,-n,s)==3 && intersectSphere(vec(0),n,s)==2,"entry and exit");
    expect(intersectSphere(vec(2,0,5),-n,s)==5 && intersectSphere(vec(3,0,5),-n,s)<0,"tangent and miss");
    expect(intersectSphere(5*n,n,s)<0,"behind eye");
    for (int c=0;c<3;c++)
        expect(std::abs(brdf(s,n,n,n)[c]*pi-s.color[c])<1e-7,"Lambert integral");
    s.alpha=0.5f;
    for (int c=0;c<3;c++)
        expect(std::abs(brdf(s,n,n,n)[c]-s.color[c]/(4*pi*0.25))<1e-7,"GGX axial");
    for (int i=1;i<=256;i++) {
        double mu=i/256.;
        double tan2=1/(mu*mu)-1;
        expect(std::abs(smith(mu,0.25f)-2/(1+std::sqrt(1+0.25*tan2)))<2e-7,"Smith angular sweep");
    }
    // Solid angle of a square [-1,1]^2 at z=2, versus the area Jacobian.
    double omega=0;
    constexpr int steps=512;
    for (int i=0;i<steps;i++) for (int j=0;j<steps;j++) {
        double x=(2.*i+1)/steps-1, y=(2.*j+1)/steps-1;
        omega+=8./std::pow(4+x*x+y*y,1.5)/(steps*steps);
    }
    expect(std::abs(omega-4*std::atan(1/std::sqrt(24.)))<5e-7,"square solid angle");
    printf("Analytic spheres, Lambert, GGX, Smith, square omega=%.9f PASS\n",omega);
}
