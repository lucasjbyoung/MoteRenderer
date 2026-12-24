// Exercise the renderer's CPU bridge in one translation unit. Integrate f*cos
// over a hemisphere independently of the BSDF proposal and its reported PDF.
#include "../src/pbr.cpp"
#include <cstdio>
using namespace mote;

static double3 integrate(const OpenPBR_PreparedBsdf &bsdf,int n) {
    double3 sum{};
    for (int j=0;j<n;j++) {
        float z=(j+.5f)/n,r=sqrt(1-z*z);
        for (int i=0;i<2*n;i++) {
            float phi=piM*(i+.5f)/n;
            auto l=vec(r*cos(phi),r*sin(phi),z);
            auto f=fromBSDF(openpbr_get_sum_of_diffuse_specular(openpbr_eval(bsdf,toBSDF(l))));
            check(finite3(f) && simd_reduce_min(f)>=0,"Undefined or negative BSDF");
            sum+=__builtin_convertvector(f,double3);
        }
    }
    return sum*(double(piM)/(n*n));
}
static void furnace(const char *label,OpenPBR_ResolvedInputs inputs,float cosView) {
    auto basis=makeFrame(vec(0,0,1),vec(1,0,0),vec(0,1,0),vec(0,0,1));
    inputs.geometry_basis=inputs.geometry_coat_basis=basis;
    auto v=vec(sqrt(1-cosView*cosView),0,cosView);
    auto bsdf=openpbr_prepare(inputs,toBSDF(vec(1)),OpenPBR_BaseRgbWavelengths_nm,1.f,toBSDF(v));
    auto coarse=integrate(bsdf,256),fine=integrate(bsdf,512);
    double3 sum{},squares{};
    constexpr uint count=262144;
    for (uint i=0;i<count;i++) {
        uint k=scramble(i+42);
        auto w=pbrScatter(bsdf,dimension(k,0),dimension(k,1),dimension(k,2));
        check(finite3(w.weight) && simd_reduce_min(w.weight)>=0,"Invalid sample");
        double3 sample=__builtin_convertvector(w.weight,double3);
        sum+=sample;
        squares+=sample*sample;
    }
    double3 mean=sum/double(count);
    auto se=simd_max((squares/double(count)-mean*mean)/(count-1),simd_make_double3(0.));
    for (int k=0;k<3;k++) se[k]=sqrt(se[k]);
    double error=simd_reduce_max(simd_abs(mean-fine));
    double refinement=simd_reduce_max(simd_abs(coarse-fine));
    printf("OpenPBR furnace %s cos=%.2f integral %.7f %.7f %.7f proposal-error %.8f SE %.8f refinement %.8f\n",
           label,cosView,fine.x,fine.y,fine.z,error,simd_reduce_max(se),refinement);
    check(refinement<.002,"Resolve the highlight before testing energy");
    check(simd_reduce_max(fine)<=1.001,"White furnace energy gain");
    for (int k=0;k<3;k++)
        check(fabs(mean[k]-fine[k])<6*se[k]+refinement+.0001,"Sample proposal disagrees with integrated BSDF");
}
// Compare the two pieces of the spectral mixture against the analytic
// integrals for one segment, including a fully transparent channel.
static void survival() {
    Interior medium{vec(0,.5f,3),vec(.6f,.7f,.8f),0};
    double3 collisions{},exits{};
    constexpr uint steps=32768;
    for (uint channel=0;channel<3;channel++) for (uint j=0;j<steps;j++) {
        float3 w=vec(1);
        float t=freeFlight(medium,1.f,(channel+.5f)/3,(j+.5f)/steps,w);
        (t<1?collisions:exits)+=__builtin_convertvector(w,double3)/(3.*steps);
    }
    double worst=0;
    for (int k=0;k<3;k++) {
        double tr=std::exp(-double(medium.sigma[k]));
        worst=std::max({worst,fabs(exits[k]-tr),fabs(collisions[k]-medium.albedo[k]*(1-tr))});
    }
    printf("OpenPBR free flight max analytic absolute difference %.9f\n",worst);
    // Each stratified channel has at most one interval straddling the boundary.
    check(worst<3./steps,"Extinction or scatter mixture mass mismatch");
}
int main() {
    survival();
    for (float c:{.85f,.3f}) {
        auto p=openpbr_make_default_resolved_inputs();
        p.base_color=toBSDF(vec(.82f,.57f,.21f));
        p.specular_roughness=.6f;
        furnace("base",p,c);
        p.base_metalness=1;
        p.specular_roughness_anisotropy=.35f;
        furnace("metal",p,c);
        p.coat_weight=.8f; p.coat_roughness=.55f;
        furnace("coat",p,c);
        p.base_metalness=0; p.coat_weight=0; p.fuzz_weight=.65f; p.fuzz_roughness=.5f;
        furnace("fuzz",p,c);
    }
}
