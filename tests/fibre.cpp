// Independent spherical quadrature and sampling moments at a fixed hair hit.
#include "../src/renderer.h"
#include <cstdio>
#include <array>
using namespace mote;
constexpr double pi=3.14159265358979323846;
static double3 wide(float3 v) { return {v.x,v.y,v.z}; }
static void requireNear(double actual,double target,double tolerance,const char *name) {
    if (!(std::abs(actual-target)<=tolerance)) {
        fprintf(stderr,"%s %.10g expected %.10g +/- %.3g\n",name,actual,target,tolerance);
        std::exit(1);
    }
}

static void probe(Material m,float view,float offset,const char *label) {
    float3 t=vec(0,1,0),v=vec(0,view,fibreCos(view)),n=vec(offset,0,fibreCos(offset));
    auto f=fibreCylinder(m,t,v,n,.002f);
    // The angular marginal and the azimuth density must each integrate
    // to one even when the polar angle is too narrow for a coarse grid.
    constexpr int steps=65536;
    for (int i=0;i<4;i++) {
        double mass=0,angle=0;
        for (int j=0;j<steps;j++) {
            double a=(j+.5)*pi/steps;
            mass+=fibreAxial(f.lobes[i],cos(a),sin(a))*sin(a);
            if (i<3) angle+=fibreAzimuth(f,2*a-f.lobes[i].angle);
        }
        requireNear(mass*pi/steps,1,3e-5,"Longitudinal density");
        if (i<3) requireNear(angle*2*pi/steps,1,1e-5,"Azimuth density");
    }
    // Numerical 2D integral in elevation and azimuth, independent of sampleFibre.
    constexpr int rows=512,cols=512;
    double3 flux={},first={},squared={},sampled={},mean={},second={};
    double mass=0;
    for (int j=0;j<rows;++j) {
        double polar=(j+.5)*pi/rows;
        double area=sin(polar)*2*pi*pi/(rows*cols);
        for (int i=0;i<cols;++i) {
            double a=(i+.5)*2*pi/cols;
            auto d=vec(sin(polar)*sin(a),cos(polar),sin(polar)*cos(a));
            auto e=evaluateFibre(f,d);
            flux+=area*wide(e.value);
            first+=area*e.pdf*wide(d);
            squared+=area*e.pdf*wide(d*d);
            mass+=area*e.pdf;
        }
    }
    constexpr int count=262144;
    for (uint i=0;i<count;++i) {
        auto s=sampleFibre(f,dimension(i,0),dimension(i,1),dimension(i,2),dimension(i,3));
        check(s.pdf>0 && std::isfinite(s.pdf) && finite3(s.weight) && simd_reduce_min(s.weight)>=0,
              "Invalid hair sample");
        requireNear(length(s.direction),1,2e-6,"Unit direction");
        sampled+=wide(s.weight);
        mean+=wide(s.direction);
        second+=wide(s.direction*s.direction);
    }
    requireNear(mass,1,1e-4,"Mixture PDF");
    for (int c=0;c<3;c++) {
        double energy=0;
        for (auto &l:f.lobes) energy+=l.energy[c];
        requireNear(flux[c],energy,1e-4,"Scattering integral");
        requireNear(sampled[c]/count,energy,.004,"Sample energy");
        requireNear(mean[c]/count,first[c],.005,"Directional first moment");
        requireNear(second[c]/count,squared[c],.005,"Directional second moment");
        check(energy>=0 && energy<=1.000001,"Energy gain");
        if (!m.melanin && !m.absorption[c] && m.color[c]==1) requireNear(energy,1,2e-6,"White furnace");
    }
    printf("%s mass %.9f RGB %.7f %.7f %.7f max moment error %.7f\n",label,mass,flux.x,flux.y,flux.z,
           simd_reduce_max(simd_abs(mean/count-first)));
}

int main() {
    Material m={vec(1),.3f,1.55f,Hair,0,vec(0),vec(0),.3f,2,0,0};
    // At normal incidence on the centre line R and TRT are on the
    // camera side. TT is on the far side. Reverse the tangent to check
    // that the physical shift follows root order on every tilted lobe.
    for (float sign:{-1.f,1.f}) {
        auto f=fibreCylinder(m,vec(0,sign,0),vec(0,0,1),vec(0,0,1),.002f);
        double shifts[]={-4,2,8,0};
        for (int p=0;p<4;p++) {
            auto l=f.lobes[p];
            double z=sign*std::sin(shifts[p]*pi/180);
            requireNear(l.axial*f.axis.y,z,1.e-6,"Root-to-tip shift");
            if (p<3) requireNear(std::cos(l.angle),p==1?-1:1,1e-6,"Reflection or transmission");
        }
    }
    // Both sides evaluate the same bend even with unequal segment
    // lengths. A reversal has no unique bisector and must stay finite.
    float3 x=vec(1,0,0),y=vec(0,1,0);
    requireNear(length(bendTangent(x,3*y,0)-normalize(x+y)),0,1.e-6,"Bend bisector");
    requireNear(length(bendTangent(x,3*y,0)-bendTangent(y,2*x,0)),0,1.e-6,"Bend continuity");
    requireNear(length(bendTangent(x,3*y,.5f)-x),0,1.e-6,"Midspan");
    requireNear(length(bendTangent(x,-x,0)-x),0,1.e-6,"Reversal");
    probe(m,0,0,"White");
    probe(m,.73f,-.92f,"Grazing");
    m.alpha=m.azimuthal=1;
    probe(m,1,0,"Axial");
    m.alpha=.08f; m.azimuthal=.05f;
    probe(m,.31f,.21f,"Narrow");
    m.alpha=.21f; m.azimuthal=.38f; m.tilt=-7; m.melanin=.75f; m.redness=.44f;
    m.color=vec(.9f,.84f,.62f); m.absorption=vec(1,750,12);
    probe(m,-.54f,.4f,"Dyed");
    // Normal incidence. Independently sum the first 100 specular orders
    // using the exact Fresnel reflectance and Beer transmission per chord.
    auto f=fibreCylinder(m,vec(0,1,0),vec(0,0,1),vec(0,0,1),.002f);
    double F=std::pow((m.ior-1.)/(m.ior+1.),2.);
    for (int c=0;c<3;++c) {
        double pigment=.75*(.56*std::array<double,3>{.419,.697,1.37}[c]+.44*std::array<double,3>{.187,.4,1.05}[c]);
        double T=m.color[c]*std::exp(-2*pigment-.002*m.absorption[c]);
        double orders[4]={F,0,0,0};
        for (int p=1;p<=100;p++)
            orders[std::min(p,3)]+=(1-F)*(1-F)*T*std::pow(T*F,p-1);
        for (int i=0;i<4;i++) requireNear(f.lobes[i].energy[c],orders[i],1e-6,"Path energy");
    }
    puts("Fibre furnace, path energy and angular sampling PASS");
}
