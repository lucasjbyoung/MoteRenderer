#include "../src/renderer.h"
#include "../src/fixture.h"
#include <cstdio>
#include <cstring>

using namespace mote;

// Keep the footprint tiny but sample different rays on either side of the shared edge.
static Snapshot plate() {
    auto s=room(32,32);
    s.settings.camera={vec(0,0,1),vec(0,0,-1),vec(.00001f,0,0),vec(0,.00001f,0),0,0,0,0};
    s.settings.depth=1;
    s.settings.roulette=65;
    s.geometry.instances={identity()};
    s.materials[0].color=vec(.75f);
    s.lights={{vec(0,0,2),vec(1,0,0),vec(0,-1,0),vec(1)}};
    return s;
}

static int failures=0;
static void sharedEdge() {
    auto s=plate();
    CpuWorld world(s.geometry);
    uint misses=0;
    // The receiver fills this footprint. Rays pass within a few ulps of
    // the internal diagonal. A hit on either incident triangle is valid.
    for (uint i=0;i<262144;++i) {
        float x=2*dimension(i,0)-1,y=2*dimension(i,1)-1;
        auto d=normalize(normalize(vec(1,0,-1))+vec(x*1.e-5f,y*2.e-5f,x*1.e-5f));
        auto hit=traceMesh(world,{vec(-.25f,0,.25f),d,0,1,255,0});
        if (hit.t<0 || std::abs(hit.t+.25f/d.z)>1.e-6f) ++misses;
    }
    printf("CPU shared edge misses %u/262144\n",misses);
    check(!misses,"Shared diagonal should have no cracks");
}

static void verify(MetalCache &cache,const char *name,Snapshot s,double truth,double tol,uint spp=64,uint channel=0) {
    auto mean=[&](Renderer &renderer) {
        check(renderer.pass(spp),"Incomplete boundary frame");
        double total=0;
        for (auto rgb:renderer.read()) {
            check(finite3(rgb) && simd_reduce_min(rgb)>=0,"Invalid radiance");
            total+=rgb[channel];
        }
        return total/renderer.size;
    };
    CpuRenderer cpu(s);
    auto gpu=cache.create(s);
    double x=mean(cpu),y=mean(*gpu);
    bool ok=std::abs(x-truth)<=tol && std::abs(y-truth)<=tol;
    printf("%s expected=%.8f CPU=%.8f Metal=%.8f %s\n",name,truth,x,y,ok?"PASS":"FAIL");
    failures+=!ok;
}

// One-dimensional normal-incidence slab reference. Enumerate every allowed
// path, including the reflected trips. Radiance scaling telescopes to n0^2
// at the far emitter (in air). No renderer Fresnel or Beer functions here.
static double slabReference(int cell,int step,int events,int channel,double travel) {
    if (cell==0 || cell==4) return cell==4?1:0;
    if (!events) return 0;
    const double n[]={1,1.5,1.25,1.5,1};
    const double width[]={0,.25,.5,.25,0};
    const double sigma[]={0,channel==0?1.:0.,channel==1?2.:0.,channel==0?1.:0.,0};
    int other=cell+step;
    double r=(n[cell]-n[other])/(n[cell]+n[other]);
    double bounce=slabReference(cell,-step,events-1,channel,width[cell]);
    double through=slabReference(other,step,events-1,channel,width[other]);
    return std::exp(-sigma[cell]*travel)*(r*r*bounce+(1-r*r)*through);
}

static void localFog(MetalCache &cache) {
    auto s=plate();
    auto &fog=s.settings.medium;
    fog={.8f,0,0,1,vec(-2,-2,.25f),vec(2,2,.75f)};
    // Both the primary and the shadow ray cross 0.5 m of the box.
    s.lights[0]={vec(0,0,1),{},{},vec(piM),SunEmitter};
    verify(cache,"Box sun shadow",s,.75*std::exp(-.8),1.e-6,8);
    s.lights[0]={vec(0,0,2),{},{},vec(4*piM),PointEmitter};
    verify(cache,"Box point shadow",s,.75*std::exp(-.8),1.e-6,8);
    s.settings.camera.nearClip=.5f;
    verify(cache,"Box near clip",s,.75*std::exp(-.6),1.e-6,8);
    s.settings.camera.nearClip=0;
    s.geometry.instances[0].p.x=5;
    s.lights.clear();
    s.environment={1,1,1,0,Luminance,{vec(1)}};
    verify(cache,"Box window to sky",s,std::exp(-.4),1.e-6,8);
    s.settings.camera.farClip=.5f;
    verify(cache,"Box far clip",s,std::exp(-.2),1.e-6,8);
    s.settings.camera.farClip=0;
    // Isotropic single scattering in an illuminated slab. A delta sun
    // parallel to the camera beam makes the optical path constant.
    s.environment={};
    s.lights={{vec(0,0,-1),{},{},vec(4*piM),SunEmitter}};
    fog.albedo=.75f;
    for (double g:{0.,.35,-.35}) {
        fog.g=float(g);
        double phase=(1+g)/((1-g)*(1-g)); // 4 pi * HG(1)
        double value=phase*.75*.4*std::exp(-.4);
        // X in [0, .75 * phase]. Five standard errors at 262144 paths.
        verify(cache,"Box directional scattering",s,value,phase*.0037,256);
    }
    auto parallel=fogSpan(fog,vec(2,0,0),vec(-0.f,0,1),0,20);
    auto edge=fogSpan(fog,vec(-2,0,0),vec(0,0,1),0,20);
    check(!parallel.length && edge.start==.25f && edge.length==.5f,"Parallel fog ray");

    // Tetrahedron in [0,1]^3. Start just outside x=0, crossing it at
    // t=.25 and exiting at z=0 at t=.75. A parallel epsilon loses .5 m.
    const auto h=interiors::fogBoundary(fog,vec(.5f),vec(1),0,
        {vec(-.5f),vec(.5f,-.5f,-.5f),vec(-.5f,.5f,-.5f),vec(-.5f,-.5f,.5f)},
        {0,2,1,0,1,3,0,3,2,1,2,3});
    for (int power=12;power<=21;++power) {
        float slope=std::ldexp(1.f,-power);
        auto grazing=hullSpan(h,vec(-.25f*slope,.125f,.75f),vec(slope,0,-1),0,2);
        check(grazing.start==.25f && grazing.length==.5f,"Near-parallel convex entry");
    }
    check(!hullSpan(h,vec(0,.125f,.75f),vec(-0.f,0,-1),0,2).length,"Coplanar fog chord");
    // Compare a directional single-scatter reference on the new path,
    // reusing this Metal cache immediately after the box specialisation.
    s.fogHull=h;
    fog.lower=vec(0); fog.upper=vec(1); fog.g=0;
    s.settings.camera.eye=vec(.25f,.125f,1);
    const double tau=.625*.8;
    verify(cache,"Convex directional scattering",s,.75*tau*std::exp(-tau),.0037,256);
}

// Independent reference: clip against every cell in double precision.
// This deliberately has no stepping state or inverse-density lookup.
template<class Vector>
static double cellIntegral(const Snapshot &s,Vector o,Vector d,double start,double end,bool fp32Faces=false) {
    const auto &m=s.settings.medium;
    double sum=0;
    for (uint k=0;k<s.density.size();k++) {
        double a=start,b=end;
        uint index=k;
        for (uint axis=0;axis<3;axis++) {
            uint n=axis==0?m.nx:axis==1?m.ny:m.nz;
            double w=(double(m.upper[axis])-m.lower[axis])/n;
            double lo=m.lower[axis]+(index%n)*w,hi=lo+w;
            if (fp32Faces) {
                float width=(m.upper[axis]-m.lower[axis])/float(n);
                lo=m.lower[axis]+float(index%n)*width;
                hi=index%n+1==n?m.upper[axis]:m.lower[axis]+float(index%n+1)*width;
            }
            index/=n;
            if (d[axis]==0) {
                if (o[axis]<lo || o[axis]>=hi) b=a;
            } else {
                double u=(lo-o[axis])/d[axis],v=(hi-o[axis])/d[axis];
                a=std::max(a,std::min(u,v));
                b=std::min(b,std::max(u,v));
            }
        }
        sum+=std::max(0.,b-a)*s.density[k];
    }
    return sum;
}
static void rotationTests(MetalCache &cache) {
    auto s=plate();
    auto &m=s.settings.medium;
    m={.8f,0,0,1,{},{}};
    // A .25 m slab at 60 degrees gives .5 m along each axial leg.
    orientFog(m,vec(0,0,.5f),vec(2,2,.125f),vec(0,60,0));
    s.lights={{vec(0,0,1),{},{},vec(piM),SunEmitter}};
    verify(cache,"Rotated absorber and sun",s,.75*std::exp(-.8),1.e-6,8);
    m.nx=m.ny=1; m.nz=4;
    s.density={0,1,0,4};
    // The camera starts halfway through. It sees 1/8 density metres,
    // the point-light ray sees 5/8. Check both lookup directions.
    s.settings.camera.nearClip=.5f;
    s.lights={{vec(0,0,2),{},{},vec(4*piM),PointEmitter}};
    verify(cache,"Rotated clipped field",s,.75*std::exp(-.6),1.e-6,8);
    s.densityStorage="sparse";
    verify(cache,"Rotated sparse point shadow",s,.75*std::exp(-.6),1.e-6,8);
    orientFog(m,vec(3,2,1),vec(.5f,1,2),vec(0,0,90));
    auto d=vec(-0.f,0,-1);
    check(fogSpan(m,vec(3,1.5f,5),d,0,8).length==4 &&
          fogSpan(m,vec(3,2.5f,5),d,0,8).length==0,"Turned half-open faces");

    // Invert one fixed-axis turn at a time in double precision. Do not
    // use the production matrix, local ray or stepping code as truth.
    auto centre=vec(.75f,-.25f,.5f),turn=vec(28,-37,19);
    orientFog(m,centre,vec(.75f,1.25f,.625f),turn);
    auto local=[&](float3 p) {
        double3 v={p.x,p.y,p.z};
        for (int i=2;i>=0;--i) {
            int j=(i+1)%3,k=(i+2)%3;
            double a=turn[i]*M_PI/180.,x=v[j],y=v[k];
            v[j]=std::cos(a)*x+std::sin(a)*y;
            v[k]=std::cos(a)*y-std::sin(a)*x;
        }
        return v;
    };
    m.nx=9; m.ny=7; m.nz=11;
    s.density.resize(m.nx*m.ny*m.nz);
    for (uint i=0;i<s.density.size();++i)
        s.density[i]=i%9<4 || i/63>=8 ? 0.f : (1+i%4)*.25f;
    auto packed=DensityLayout(s).pack(s);
    auto sparse=m; sparse.tiled=1;
    double worst=0;
    uint events=0;
    for (uint i=0;i<4096;++i) {
        float3 o=vec(4*dimension(i,0)-2,4*dimension(i,1)-2,4*dimension(i,2)-2)+centre;
        float3 ray=normalize(centre-o+vec(dimension(i,3),dimension(i,4),dimension(i,5))-.5f);
        float start=.3f*dimension(i,6),end=start+4*dimension(i,7);
        auto span=fogSpan(m,o,ray,start,end);
        auto integral=[&](double last) { return cellIntegral(s,local(o-centre),local(ray),start,last); };
        auto walk=[&](float target) {
            float x=walkDensity(m,s.density.data(),span,target);
            check(x==walkDensity(sparse,packed.data(),span,target),"Turned sparse walk differs");
            return x;
        };
        float sum=walk(-1);
        worst=std::max(worst,std::abs(sum-integral(end)));
        if (sum>0) {
            float target=sum*dimension(i,8),t=walk(target);
            worst=std::max(worst,std::abs(target-integral(double(span.start)+t)));
            ++events;
        }
    }
    printf("Rotated field 4096 rays, %u inverse flights, max optical error %.9g\n",events,worst);
    check(events>500 && worst<1.e-5,"Rotated independent intersections");
}
static void densityTests(MetalCache &cache) {
    auto s=plate();
    auto &m=s.settings.medium;
    m={.8f,0,0,1,vec(-2,-2,.25f),vec(2,2,.75f)};
    m.nx=1; m.ny=1; m.nz=4;
    s.lights={{vec(0,0,1),{},{},vec(piM),SunEmitter}};
    s.density={0,0,0,0};
    verify(cache,"Empty field",s,.75,1.e-6,8);
    s.density={1,1,1,1};
    verify(cache,"Uniform field",s,.75*std::exp(-.8),1.e-6,8);
    s.density={0,1,0,4}; // Optical length 5/8 on each leg.
    verify(cache,"Grid double crossing",s,.75*std::exp(-1.),1.e-6,8);
    s.settings.camera.nearClip=.5f; // Keep just 1/8 on the camera leg.
    verify(cache,"Grid clipped crossing",s,.75*std::exp(-.6),1.e-6,8);
    s.settings.camera.nearClip=0;
    s.geometry.instances[0].mask=0; // Clear the receiver from the sun path.
    m.albedo=.75f;
    s.lights={{vec(0,0,-1),{},{},vec(4*piM),SunEmitter}};
    verify(cache,"Grid one scatter",s,.75*.5*std::exp(-.5),.0037,256);
    m.scattering=vec(.16f,0,0);
    // Total extinction .96, scattering .76. As in the RGB slab test,
    // five worst-case standard errors for 1,048,576 paths.
    verify(cache,"Grid RGB scatter",s,.475*std::exp(-.6),.0058,1024);
    s.lights.clear();
    m={0,0,0,1,vec(-1),vec(1)};
    m.emission=vec(1);
    m.nx=4; m.ny=3; m.nz=5;
    s.density.clear();
    for (uint i=0;i<60;i++) s.density.push_back(float((i*13+i/4)%7)/4);
    auto &c=s.settings.camera;
    // Keep the finite beam off the X/Z edge at (-.5,.2). Test ties below.
    c.eye=vec(-1.67f,-.72f,1.8f);
    c.forward=normalize(vec(.75f,.51f,-1));
    c.right=normalize(cross(c.forward,vec(0,1,0)))*1.e-5f;
    c.up=cross(c.right,c.forward);
    verify(cache,"Grid oblique emission",s,cellIntegral(s,c.eye,c.forward,0,10),2.e-5,8);
    // Include signed zero, internal faces, corner ties and a clipped interval.
    double maxError=0;
    for (uint i=0;i<1024;i++) {
        float3 o=vec(4*dimension(i,0)-2,4*dimension(i,1)-2,4*dimension(i,2)-2);
        float3 d=normalize(-o+vec(dimension(i,3),dimension(i,4),dimension(i,5))-.5f);
        if (i==0) { o=vec(0,0,2); d=vec(-0.f,0,-1); }
        if (i==1) { o=vec(-2); d=normalize(vec(1)); }
        if (i==2) { o=vec(2); d=normalize(vec(-1)); }
        float start=.75f*dimension(i,6),end=start+4*dimension(i,7);
        auto span=fogSpan(m,o,d,start,end);
        double expected=cellIntegral(s,o,d,start,end);
        float lengthInFog=walkDensity(m,s.density.data(),span,-1);
        maxError=std::max(maxError,std::abs(lengthInFog-expected));
        if (expected>0) {
            float target=.53f*lengthInFog;
            float t=walkDensity(m,s.density.data(),span,target);
            check(t>=0 && t<=span.length,"Grid flight outside segment");
            maxError=std::max(maxError,std::abs(cellIntegral(s,o,d,start,span.start+t)-target));
        }
    }
    printf("Grid line integrals and inverse flights 1024 rays max error %.9g\n",maxError);
    check(maxError<5.e-6,"Grid compared to independent cell intersections");
}

static void sparseTests(MetalCache &cache) {
    auto s=plate();
    auto &m=s.settings.medium;
    m={.8f,0,0,1,vec(-2,-2,.25f),vec(2,2,.75f)};
    s.densityStorage="sparse";
    m.nx=5; m.ny=5; m.nz=64;
    s.lights={{vec(0,0,1),{},{},vec(piM),SunEmitter}};
    s.density.resize(25*64);
    verify(cache,"Sparse vacuum",s,.75,1.e-6,8);
    for (auto &rho:s.density) rho=1;
    verify(cache,"Sparse uniform",s,.75*std::exp(-.8),1.e-6,8);
    // Two separated layers and a 56-cell void. Both camera and sun cross it.
    for (uint i=0;i<s.density.size();++i) s.density[i]=(i/25<4 || i/25>=60)?8:0;
    verify(cache,"Sparse double crossing",s,.75*std::exp(-.8),1.e-6,8);
    // A narrow view can use the tiled pipeline. A new camera that changes
    // the automatic choice needs a new renderer, even with static geometry.
    m.nx=m.ny=12;
    s.density.assign(12*12*64,0);
    s.density.back()=1;
    s.densityStorage="auto";
    auto wide=s.settings.camera;
    wide.right=vec(1,0,0);
    wide.up=vec(0,1,0);
    check(DensityLayout(s).sparse,"Expected sparse pinhole");
    auto sideways=s;
    orientFog(sideways.settings.medium,vec(0,0,.5f),vec(2,2,.25f),vec(0,90,0));
    check(!DensityLayout(sideways).sparse,"Auto must consider the local ray direction");
    auto gpu=cache.create(s);
    check(gpu->restartCamera(s.settings.camera) && !gpu->restartCamera(wide),"Auto layout camera change");
    s.densityStorage="dense";
    check(cache.create(s)->restartCamera(wide),"Explicit layout should retain camera reuse");
    s.densityStorage="sparse";
    m={0,0,0,1,vec(-1),vec(1)};
    double maxError=0,idealError=0;
    uint flights=0;
    for (uint n:{17u,64u}) {
        m.nx=n; m.ny=n==17?11:64; m.nz=n==17?25:64;
        s.density.assign(m.nx*m.ny*m.nz,0);
        for (uint i=0;i<s.density.size();++i)
            if ((scramble(i)%((n==17)?41:251))==0) s.density[i]=.25f*(1+i%7);
        s.density.front()=1; s.density.back()=1;
        DensityLayout layout(s);
        auto data=layout.pack(s);
        auto tiled=m; tiled.tiled=1;
        check(data.size()==layout.words() && data.size()<s.density.size(),"Sparse field bytes");
        for (uint i=0;i<32768;++i) {
            float3 o=vec(4*dimension(i,0)-2,4*dimension(i,1)-2,4*dimension(i,2)-2);
            float3 d=normalize(-o+vec(dimension(i,3),dimension(i,4),dimension(i,5))-.5f);
            if (i%4==0) { d=vec(-0.f); d[(i/4)%3]=i%8==0?1:-1; }
            if (i%13==0) d=normalize(vec(i%2?1:-1,.001f,-.0001f));
            if (i<2) { o=vec(i?2:-2); d=normalize(-o); }
            float start=i<2?0:.75f*dimension(i,6),end=i<2?8:start+4*dimension(i,7);
            auto span=fogSpan(m,o,d,start,end);
            auto compare=[&](float target) {
                auto a=walkDensity(m,s.density.data(),span,target);
                auto b=walkDensity(tiled,data.data(),span,target);
                check(a==b,"Sparse walk changed the integral or flight");
                return b;
            };
            float sum=compare(-1);
            check(compare(sum)==span.length,"Sparse exit target");
            float target=sum*dimension(i,8);
            float t=compare(target);
            if (sum>0) ++flights;
            if (n==17 && i<1024) {
                auto reference=[&](double b,float result) {
                    maxError=std::max(maxError,std::abs(cellIntegral(s,o,d,start,b,true)-result));
                    idealError=std::max(idealError,std::abs(cellIntegral(s,o,d,start,b)-result));
                };
                reference(end,sum);
                if (sum>0) reference(span.start+t,target);
            }
        }
    }
    printf("Sparse 65536 rays, %u inverse flights, FP32 faces %.9g ideal faces %.9g\n",flights,maxError,idealError);
    // A grazing ray amplifies face rounding by 1/|d|. Check transport at
    // representable boundaries separately from the ideal, unrounded box.
    check(flights>1000 && maxError<5.e-6 && idealError<1.e-5,"Sparse independent intersections");
}

static void rgbFogTests(MetalCache &cache) {
    auto s=plate();
    auto &fog=s.settings.medium;
    fog={0,0,0,1,vec(-2,-2,.25f),vec(2,2,.75f)};
    fog.absorption=vec(0,1.e-5f,.8f);
    s.lights={{vec(0,0,1),{},{},vec(piM),SunEmitter}};
    verify(cache,"Blue double crossing",s,.75*std::exp(-.8),1.e-6,8,2);
    // Empty space behind a half-metre source. Zero and almost zero optical
    // depth check the removable singularity independently of the shader.
    s.geometry.instances[0].p.x=5;
    s.lights.clear();
    fog.emission=vec(2,.6f,1);
    verify(cache,"Emission only red",s,1,1.e-6,8);
    verify(cache,"Thin emission green",s,-.6*std::expm1(-.5e-5)/1.e-5,1.e-6,8,1);
    verify(cache,"Emission blue",s,-std::expm1(-.4)/.8,1.e-6,8,2);
    s.settings.camera.eye.z=.5f;
    verify(cache,"Eye in glowing box",s,-std::expm1(-.2)/.8,1.e-6,8,2);
    s.settings.camera.eye.z=1;
    s.settings.camera.nearClip=.375f;
    s.settings.camera.farClip=.625f;
    verify(cache,"Clipped emission",s,.5,1.e-6,8);
    s.settings.camera.nearClip=s.settings.camera.farClip=0;
    // One sun event. Direct source and shadow lengths sum to L. The
    // differential integrand is constant along z, sigma_s * exp(-sigma_t L).
    fog.absorption=vec(0,.2f,.6f);
    fog.scattering=vec(0,.6f,.3f);
    fog.emission=vec(0);
    s.lights={{vec(0,0,-1),{},{},vec(4*piM),SunEmitter}};
    verify(cache,"No red collisions",s,0,0,8);
    // A sample lies in [0,3 * albedo] for an equal RGB mixture.
    // Five worst-case standard errors at 1,048,576 paths.
    verify(cache,"Green scattering",s,.3*std::exp(-.4),.0055,1024,1);
    verify(cache,"Blue scattering",s,.15*std::exp(-.45),.00245,1024,2);
    fog.extinction=.2f;
    fog.albedo=.5f;
    verify(cache,"Base plus RGB",s,.35*std::exp(-.5),.0052,1024,1);
}

static void nestedGlass(MetalCache &cache,bool boxes=false) {
    puts(boxes?"Closed mesh pair":"Sphere pair");
    // The axial 10 microradian footprint is the slab limit of two spheres.
    auto s=plate();
    s.settings.depth=4;
    auto sphere=s.geometry.addPrimitive(UnitSphere);
    s.geometry.instances={identity(sphere,4),identity(sphere,5)};
    auto &outer=s.geometry.instances[0],&inner=s.geometry.instances[1];
    outer.x.x=outer.y.y=outer.z.z=.5f;
    inner.x.x=inner.y.y=inner.z.z=.25f;
    s.materials[4].alpha=0;
    if (boxes) {
        outer.mesh=inner.mesh=1;
        outer.x.x=-2; outer.y.y=2;
        inner.x.x=inner.y.y=1.5f;
    }
    s.materials[4].absorption=vec(1,0,0);
    auto core=s.materials[4];
    core.ior=1.25f;
    core.absorption=vec(0,2,0);
    s.materials.push_back(core);
    s.lights[0]={vec(0,0,-1),vec(1,0,0),vec(0,1,0),vec(1)};
    auto outside=[](int depth,int c) { return .96*slabReference(1,1,depth-1,c,.25); };
    // 262144 paths. Bound five standard errors of the Bernoulli
    // transmission estimator with P >= .90, and scale for an inside eye.
    verify(cache,"Nested outer red",s,outside(4,0),.003,256);
    verify(cache,"Nested core green",s,outside(4,1),.003,256,1);
    verify(cache,"Nested interfaces",s,outside(4,2),.003,256,2);
    // The outermost surface excludes the fog over exactly one metre,
    // including the part occupied by the child. Extra internal trips
    // would exceed the four-event budget.
    // The two external half metres meet the glass exactly on cell faces.
    // The four internal cells are deliberately almost opaque. Counting
    // them even once would remove the beam. The blue ray has no glass loss.
    auto stratified=s;
    auto &field=stratified.settings.medium;
    field={.6f,0,0,1,vec(-1),vec(1)};
    field.nx=field.ny=1;
    field.nz=8;
    stratified.density={1,2,80,80,80,80,3,4};
    // 0.25 * (1 + 2 + 3 + 4) = 2.5 density-metres. The slab reference
    // includes the two different Fresnel pairs. Keep the outside tolerance
    // scaled by Beer transmission, allowing 2e-6 for displaced endpoints.
    double transmission=std::exp(-.6*2.5);
    for (auto storage:{"dense","sparse"}) {
        stratified.densityStorage=storage;
        verify(cache,storage[0]=='d'?"Dense immersed pair":"Sparse immersed pair",
               stratified,transmission*outside(4,2),.003*transmission+2e-6,256,2);
    }
    // Clip into the core, leaving only the two low-density cells behind
    // the rear interface. Starting the camera there must give the same mean.
    stratified.settings.depth=2;
    stratified.settings.camera.nearClip=.875f;
    double behind=std::exp(-.6*.75);
    double coreExit=1.25*1.25*slabReference(2,1,2,2,.125);
    verify(cache,"Sparse clipped core exit",stratified,behind*coreExit,.0047*behind+2e-6,256,2);
    stratified.settings.camera.nearClip=0;
    stratified.settings.camera.eye.z=.125f;
    verify(cache,"Sparse internal eye",stratified,behind*coreExit,.0047*behind+2e-6,256,2);
    // A separate representation of a homogeneous exterior. The whole
    // source-to-eye segment is covered, including reflected trips. No
    // path in this transmission problem can collect light past its ends.
    auto immersed=s;
    immersed.settings.depth=10;
    immersed.settings.medium={.6f,0,0,1,vec(-2),vec(2)};
    verify(cache,"Immersed reflected trips",immersed,std::exp(-.6)*outside(10,2),.0017,256,2);
    immersed.settings.medium.bounded=0;
    // Global fog samples survival. For 524288 paths the blue-channel
    // Bernoulli mean has five standard errors <= .00346 (times n^2
    // for an origin in the core). The clipped air in front contributes
    // neither collisions nor attenuation.
    verify(cache,"Global reflected trips",immersed,std::exp(-.6)*outside(10,2),.0035,512,2);
    immersed.settings.depth=4;
    verify(cache,"Global transmission",immersed,std::exp(-.6)*outside(4,2),.0035,512,2);
    immersed.settings.camera.nearClip=.25f;
    verify(cache,"Global before shell",immersed,std::exp(-.45)*outside(4,2),.0035,512,2);
    immersed.settings.camera.nearClip=.875f;
    verify(cache,"Global inside core",immersed,std::exp(-.3)*1.25*1.25*slabReference(2,1,4,2,.125),.0055,512,2);
    immersed.settings.camera.nearClip=1.625f;
    verify(cache,"Global behind shell",immersed,std::exp(-.6*.375),.0035,512,2);
    auto invalid=immersed;
    invalid.materials[4].alpha=.1f;
    bool rejected=false;
    try { invalid.validate(); }
    catch (const std::runtime_error &e) { rejected=std::strstr(e.what(),"smooth glass")!=nullptr; }
    check(rejected,"Global rough glass guard");

    // One isotropic scatter before the first interface, lit by a point
    // one metre behind the camera. Integrate attenuated inverse square
    // falloff on both legs independently. A delta light has zero solid
    // angle. Beyond the first interaction there is no remaining bounce.
    auto scatter=immersed;
    scatter.settings.camera.nearClip=.125f;
    scatter.settings.depth=1;
    scatter.settings.medium.albedo=.75f;
    scatter.lights[0]={vec(0,0,2),{},{},vec(4*piM),PointEmitter};
    double integral=0,dt=.375/8192;
    for (int i=0;i<8192;++i) {
        double t=.125+(i+.5)*dt;
        integral+=dt*.75*.6*std::exp(-.6*(t-.125+1+t))/((1+t)*(1+t));
    }
    verify(cache,"Global single scattering",scatter,integral,.0015,512);
    auto sky=immersed;
    sky.settings.camera.eye.z=0;
    sky.settings.camera.nearClip=0;
    sky.settings.camera.farClip=.1f;
    sky.lights.clear();
    sky.environment={1,1,1,0,Luminance,{vec(1)}};
    verify(cache,"Global sky clipped inside",sky,0,0,8);
    if (boxes) {
        // Half the pupil is in the shell, half in air. Parallel rays
        // travel 0.1 m to an emitter which straddles the same boundary.
        auto split=immersed;
        split.settings.camera.eye=vec(2,0,0);
        split.settings.camera.nearClip=0;
        split.settings.camera.radius=.05f;
        split.settings.camera.focus=100000;
        split.lights[0].center=vec(2,0,-.1f);
        verify(cache,"Global split pupil",split,.5*(std::exp(-.1)+std::exp(-.06)),.0035,512);
        // Both legs lie in the red-absorbing shell. Neither should
        // sample the atmosphere, even when absorption is zero in blue.
        split.settings.depth=1;
        split.settings.camera.radius=0;
        split.settings.camera.eye.x=1.75f;
        auto receiver=identity();
        receiver.p=vec(1.75f,0,-.1f);
        split.geometry.instances.push_back(receiver);
        split.lights[0]={vec(1.75f,0,.1f),{},{},vec(.04f*piM),PointEmitter};
        verify(cache,"Global inner point red",split,.75*std::exp(-.3),2.e-6,16);
        verify(cache,"Global inner point blue",split,.75,2.e-6,16,2);
    } else {
        // The primary misses this off-axis sphere. The finite shadow
        // connection is straight and must stop at a refractive boundary.
        auto block=plate();
        block.settings.medium={.6f,0,0};
        block.materials[4].alpha=0;
        block.lights[0]={vec(1,0,1),{},{},vec(2*std::sqrt(2.)*piM),PointEmitter};
        auto ball=identity(block.geometry.addPrimitive(UnitSphere),4);
        ball.x.x=ball.y.y=ball.z.z=.15f;
        ball.p=vec(.5f,0,.5f);
        block.geometry.instances.push_back(ball);
        verify(cache,"Global blocked point",block,0,0,16);
        block.geometry.instances.back().p.x=3;
        verify(cache,"Global clear point",block,.75*std::exp(-.6*(1+std::sqrt(2.))),.002,512);
        block.geometry.instances.pop_back();
        block.settings.camera.nearClip=.5f;
        verify(cache,"Global clipped plate",block,.75*std::exp(-.6*(.5+std::sqrt(2.))),.002,512);
    }
    auto mist=s;
    mist.settings.medium={.6f,0,0,1,vec(-3),vec(3)};
    verify(cache,"Fog outside glass",mist,std::exp(-.6)*outside(4,0),.0017,256);
    mist.materials[4].absorption=mist.materials[5].absorption=vec(0);
    verify(cache,"Clear glass displaces fog",mist,std::exp(-.6)*outside(4,2),.0017,256,2);
    mist.settings.camera.eye.z=0;
    mist.settings.depth=2;
    verify(cache,"Fog after core exit",mist,std::exp(-.3)*1.25*1.25*slabReference(2,1,2,2,.25),.0036,256,2);
    // The transmitted path has half a metre of exterior fog. The same
    // two-interface forward probability and radiance ratio as above apply
    // to the integrated fog source and to the attenuated unit emitter.
    mist.settings.medium.extinction=0;
    mist.settings.medium.absorption=vec(.8f,0,0);
    mist.settings.medium.emission=vec(.2f,0,0);
    double throughput=1.25*1.25*slabReference(2,1,2,2,.25);
    verify(cache,"RGB after glass exit",mist,(.25+.75*std::exp(-.4))*throughput,.0036,256);
    std::swap(outer,inner);
    verify(cache,"Nested reversed",s,outside(4,0),.003,256);
    s.settings.depth=10;
    verify(cache,"Nested reflected trips",s,outside(10,2),.003,256,2);
    auto trapped=s;
    // Impact parameter .4 in the outer shell, sin(theta) = .8 > 1/1.5.
    // Every bounce misses the core and totally reflects at the outer wall.
    trapped.settings.camera.eye=vec(.4f,0,0);
    if (!boxes) verify(cache,"Nested trapped shell",trapped,0,0,16);
    if (boxes) {
        // Direct transmitted beam through two nested slabs at sin(theta)=0.6.
        // n sin(theta) is conserved. A 2 mm target rejects an air/core ratio.
        auto oblique=s;
        auto axial=[](double n) { return std::sqrt(n*n-.36); };
        auto transmit=[&](double a,double b) {
            double x=axial(a),y=axial(b);
            double rs=(x-y)/(x+y),rp=(b*b*x-a*a*y)/(b*b*x+a*a*y);
            return 1-.5*(rs*rs+rp*rp);
        };
        double T=transmit(1,1.5)*transmit(1.5,1.25);
        double x=.75+.3/axial(1.5)+.3/axial(1.25);
        oblique.settings.depth=4;
        auto &c=oblique.settings.camera;
        c.forward=vec(.6f,0,-.8f); c.right=vec(8.e-6f,0,6.e-6f);
        oblique.lights[0]={vec(x,0,-1),vec(.001f,0,0),vec(0,.001f,0),vec(1)};
        verify(cache,"Oblique mesh red",oblique,T*T*std::exp(-.75/axial(1.5)),.0032,256);
        verify(cache,"Oblique mesh green",oblique,T*T*std::exp(-1.25/axial(1.25)),.0032,256,1);
    }
    s.settings.depth=2;
    s.settings.camera.eye.z=0;
    verify(cache,"Nested inside core",s,1.25*1.25*slabReference(2,1,2,1,.25),.0047,256,1);
    s.settings.depth=1;
    s.settings.camera.eye.z=-.375f;
    verify(cache,"Nested inside shell",s,2.25*slabReference(3,1,1,0,.125),.0068,256);
    s.settings.camera.eye.z=0;
    s.lights[0].center.z=-.1f;
    verify(cache,"Nested internal emitter",s,std::exp(-.2),1.e-6,8,1);
    if (boxes) {
        // A uniform pupil centred on the side wall has half its area
        // in the core. A distant focus keeps the rays parallel to it.
        auto lens=s;
        lens.settings.camera.eye.x=1.5f;
        lens.settings.camera.radius=.05f;
        lens.settings.camera.focus=100000;
        lens.lights[0].center.x=1.5f;
        // Five standard errors of a half/half mixture at 262144 samples.
        verify(cache,"Split pupil mesh",lens,.5*(1+std::exp(-.2)),.0009,256,1);
    }
    s.settings.camera.eye.z=1;
    s.settings.camera.nearClip=.9375f;
    verify(cache,"Nested clipped origin",s,std::exp(-.325),1.e-6,8,1);
    // Move the camera through two boundaries while retaining acceleration
    // structures. A new lens origin must not inherit the old medium.
    auto restarted=[&](Renderer &renderer) {
        check(renderer.pass(8),"Initial nested exposure");
        auto eye=s.settings.camera;
        eye.nearClip=0;
        eye.eye.z=0;
        check(renderer.restartCamera(eye) && renderer.pass(8),"Restart in glass");
        for (auto color:renderer.read())
            check(std::abs(color.y-std::exp(-.2))<1.e-6,"Stale camera medium");
    };
    CpuRenderer cpu(s);
    restarted(cpu);
    restarted(*cache.create(s));
    puts("Nested camera restart PASS");
}


static void subdivision() {
    auto s=plate();
    auto &settings=s.refinements[0];
    settings.levels=1;
    settings.loop=true;
    auto &uv=s.surfaces.meshes[0].uv["st"];
    uv.values={vec(0,0,0),vec(1,0,0),vec(1,1,0),vec(2,2,0),vec(3,3,0),vec(2,3,0)};
    uv.indices={0,1,2,3,4,5};
    s.geometry.instances.push_back(identity());
    s.geometry.instances.back().p=vec(0,0,-1);
    auto result=prepareCPU(s);
    result.validate();
    auto &g=result.geometry;
    check(g.meshes.size()==1 && g.vertices.size()==9 && g.indices.size()==24 &&
          result.detail.instanced==16 && g.instances.back().mesh==0,"Expected a shared refined prototype");
    check(length(g.vertices[0]-vec(-.75f,-.75f,0))==0 && length(g.vertices[6])==0,
          "Loop boundary or odd midpoint");
    auto &chart=result.surfaces.meshes.at(0).uv.at("st");
    check(g.indices[2]==g.indices[13] && chart.values[chart.indices[2]].x==.5f &&
          chart.values[chart.indices[13]].x==2.5f,"Lost UV seam");
    settings.pin=true;
    check(length(prepareCPU(s).geometry.vertices[0]-vec(-1,-1,0))==0,"Pinned boundary moved");
    s.refinements[0].target=1.5f;
    s.refinements[0].levels=7;
    s.geometry.instances.back().x=vec(4,0,0);
    auto scaled=prepareCPU(s);
    check(scaled.detail.maxLevels==3 && scaled.detail.instanced==256,"World edge target ignored instance scale");
    // Valence three even weights and asymmetric odd stencil on a tetrahedron.
    refinement::Mesh tet{{vec(0),vec(1,0,0),vec(0,1,0),vec(0,0,1)},
                         {0,2,1,0,1,3,0,3,2,1,2,3},{}};
    refinement::subdivide(tet,settings);
    check(length(tet.p[0]-vec(3.f/16))==0 && length(tet.p[4]-vec(.125f,.375f,.125f))==0,
          "Loop interior weights");
    for (auto bad:std::vector<std::vector<uint>>{{0,1,2,0,1,3},{0,1,2,0,3,4},{0,1,2,1,0,3,1,0,4}}) {
        bool rejected=false;
        try {
            refinement::Mesh m{tet.p,bad,{}};
            refinement::subdivide(m,settings);
        } catch (const std::runtime_error &) { rejected=true; }
        check(rejected,"Invalid topology accepted");
    }
    s=room(16,16);
    s.refinements[1]={3,true};
    auto detailed=prepareCPU(s);
    detailed.validate();
    auto &geometry=detailed.geometry;
    geometry.instances[1].mask=1;
    geometry.instances.push_back(geometry.instances[5]);
    CpuWorld linear(geometry,false),tree(geometry);
    check(!tree.tree.empty(),"Missing CPU hierarchy");
    for (uint i=0;i<8192;++i) {
        auto d=normalize(vec(2*dimension(i,0)-1,2*dimension(i,1)-1,-1));
        if (!(i%7)) d.x=0;
        if (!(i%13)) d.y=0;
        Query q{vec(0,1.5f,4),d,i%2?0.f:.1f,i%3?100.f:4.f,i%5?255u:2u,0};
        auto a=traceMesh(linear,q),b=traceMesh(tree,q);
        check(a.t==b.t && a.u==b.u && a.v==b.v && a.object==b.object && a.primitive==b.primitive,
              "CPU hierarchy changed intersection");
    }
    puts("Loop stencils, UV seams, instancing, invalid topology and 8192 CPU BVH rays PASS");
}

static void adaptive(MetalCache &cache) {
    using namespace refinement;
    // All eight edge masks, both quadrilateral diagonals. Each child must
    // retain winding and affine face-varying data, with no lost area.
    for (uint mask=0;mask<8;++mask) for (float skew:{-.6f,.8f}) {
        Mesh m{{vec(0),vec(1,0,0),vec(skew,1,0)},{0,1,2},{}};
        m.attr.uv["chart"]={m.p,m.ix};
        m.attr.normals={{vec(0,0,1)},{0,0,0}};
        auto t=topology(m);
        std::vector<uint> marked={mask&1,(mask>>1)&1,mask>>2};
        uint extra=marked[0]+marked[1]+marked[2];
        RefinementStats stats;
        splitMarked(m,t,marked,extra,stats);
        check(m.ix.size()==3*(1+extra) && m.p.size()==3+extra,"Adaptive mask count");
        auto &uv=m.attr.uv.at("chart");
        float area=0;
        for (uint i=0;i<m.ix.size();++i) {
            check(length(uv.values[uv.indices[i]]-m.p[m.ix[i]])==0 &&
                  m.attr.normals.values[m.attr.normals.indices[i]].z==1,"Incorrect child primvar");
            if (i%3) continue;
            auto a=m.p[m.ix[i]],b=m.p[m.ix[i+1]],c=m.p[m.ix[i+2]];
            float value=cross(b-a,c-a).z;
            check(value>0,"Inverted child");
            area+=value;
        }
        check(std::abs(area-1)<1.e-6f,"Lost triangle area");
    }
    auto s=plate();
    auto &r=s.refinements[0];
    r.adaptive=true; r.levels=7; r.target=2.1f;
    auto &uv=s.surfaces.meshes[0].uv["st"];
    uv.values={vec(0),vec(1,0,0),vec(1,1,0),vec(2,2,0),vec(3,3,0),vec(2,3,0)};
    uv.indices={0,1,2,3,4,5};
    auto refined=prepareCPU(s);
    refined.validate();
    auto &g=refined.geometry;
    check(g.vertices.size()==5 && g.indices.size()==12 && length(g.vertices[4])==0 &&
          refined.detail.transitions==2 && refined.detail.maxLevels==1,"Shared adaptive diagonal");
    auto &chart=refined.surfaces.meshes.at(0).uv.at("st");
    uint count=0;
    for (uint i=0;i<12;++i) if (g.indices[i]==4) {
        ++count;
        check(chart.values[chart.indices[i]].x==(i<6?.5f:2.5f),"Merged chart midpoint");
    }
    check(count==4,"Unshared position on seam");
    s.geometry.instances.push_back(identity());
    s.geometry.instances.back().x=vec(2,0,0);
    s.geometry.instances.back().p.z=-1;
    auto both=prepareCPU(s);
    both.validate();
    check(both.geometry.meshes.size()==1 && both.detail.triangles>4 &&
          both.detail.instanced==2*both.detail.triangles && !both.detail.capped,"Adaptive instance sharing");
    s.geometry.instances.pop_back();
    s.settings.camera.right=vec(1,0,0);
    s.settings.camera.up=vec(0,1,0);
    r.target=0; r.pixels=36;
    check(prepareCPU(s).detail.triangles==4,"Screen-space length");
    check(!CpuRenderer(s).restartCamera(s.settings.camera) &&
          !cache.create(s)->restartCamera(s.settings.camera),"Reused camera-dependent refinement");
    s.settings.camera.eye.z=2;
    check(prepareCPU(s).detail.triangles==2,"Camera move");
    s.settings.width=s.settings.height=64;
    check(prepareCPU(s).detail.triangles==4,"Film resize");
    s.settings.camera.eye.z=-1;
    check(prepareCPU(s).detail.triangles==2,"Behind-camera projection");
    r.target=1.8f;
    check(prepareCPU(s).detail.triangles==8,"Missing off-camera world target");
    r.target=0; r.levels=1;
    s.geometry.vertices[0].z=-2;
    check(prepareCPU(s).detail.capped>0,"Eye-plane crossing");
    // Demand growth after the base charge with only one face left.
    Budget budget;
    budget.charge(Refinement::faceLimit-1,1,1,0);
    bool failed=false;
    try { budget.charge(2,1,1,0); } catch (const std::runtime_error &) { failed=true; }
    check(failed,"Adaptive budget not enforced");

    // Adjacent rays find geometry either side of this subpixel opening.
    // The exact central ray must continue to see a gap.
    auto slit=plate();
    slit.settings.width=3; slit.settings.height=1;
    slit.geometry={};
    constexpr float half=0x1p-22f;
    for (auto bounds:{std::pair{-1.f,-half},std::pair{half,1.f}}) {
        auto [a,b]=bounds;
        uint mesh=slit.geometry.add({vec(a,-1,0),vec(b,-1,0),vec(b,1,0),vec(a,1,0)},{0,1,2,0,2,3});
        slit.geometry.instances.push_back(identity(mesh));
    }
    for (auto hits:{CpuRenderer(slit).readGeometry(),cache.create(slit)->readGeometry()})
        check(hits[0].object==1 && !hits[1].object && hits[2].object==2,"Filled a real gap");
    puts("Adaptive masks, area, seam, instance scale, film, camera, cap, budget and subpixel slit PASS");
}

int main() { @autoreleasepool { try {
    MetalCache cache("src");
    {
        auto scene=plate();
        auto first=cache.create(scene);
        auto before=first->readGeometry();
        scene.geometry.instances[0].p.z=-1;
        auto second=cache.create(scene);
        check(second->gpuStats().meshesReused && !second->gpuStats().reused &&
              second->gpuStats().accelerationCommands==1,"Expected instance-only build");
        auto moved=second->readGeometry();
        // Replacing the cache must leave both live renderers intact.
        auto other=room(8,8);
        other.geometry.vertices[0].x-=.1f;
        auto replacement=cache.create(other);
        check(!replacement->gpuStats().meshesReused,"Stale vertex data");
        auto after=first->readGeometry();
        auto stillMoved=second->readGeometry();
        for (size_t i=0;i<before.size();i++)
            check(std::abs(before[i].z-1)<1.e-6f && before[i].z==after[i].z &&
                  std::abs(moved[i].z-2)<1.e-6f && moved[i].z==stillMoved[i].z,
                  "Instance update changed a live renderer");
        puts("Independent live instance structures PASS");
    }
    sharedEdge();
    subdivision();
    localFog(cache);
    rotationTests(cache);
    rgbFogTests(cache);
    densityTests(cache);
    sparseTests(cache);
    nestedGlass(cache);
    nestedGlass(cache,true);
    adaptive(cache);
    // Square of half-width 1 at height 2. Exact Lambertian projected solid angle.
    double k=1/std::sqrt(5.);
    double square=.75*4*k*std::atan(k)/std::acos(-1.);
    auto s=plate();
    s.settings.camera.eye.z=4.e-6f;
    verify(cache,"Primary 4 um",s,square,.001);
    s.lights[0].center.z=8.e-6f;
    s.settings.camera.forward.z=1;
    verify(cache,"Emitter 4 um",s,1,0);
    // Light and camera on opposite sides of the z axis. At z=6 um all
    // camera rays have x<0 and all shadow rays have x>0.
    s=plate();
    s.settings.camera={vec(-.25f,0,.25f),normalize(vec(1,0,-1)),vec(1.e-6f,0,1.e-6f),
                       vec(0,2.e-6f,0),0,0,0,0};
    s.lights[0]={vec(1,0,1),vec(.25f,0,0),vec(0,-.25f,0),vec(5)};
    auto blocker=identity();
    blocker.p=vec(1,0,6.e-6f);
    s.geometry.instances.push_back(blocker);
    verify(cache,"Shadow gap 6 um",s,0,0);
    // Rotate the complete scene and mirror the plate. The normal and camera
    // are oblique to the world axes. Translation must not darken the result.
    for (float offset:{0.f,4096.f}) {
        s=plate();
        float3 p=vec(offset),n=vec(.8f,0,.6f),u=vec(.6f,0,-.8f),v=vec(0,1,0);
        s.geometry.instances[0]={-2*u,v,n,p,0,0,255,0};
        s.settings.camera={p+1.25f*n,-n,.00001f*u,.00001f*v,0,0,0,0};
        s.lights[0]={p+2*n,u,-v,vec(1)};
        verify(cache,offset?"Translated 4096 m":"Origin",s,square,.001);
    }
    s=plate();
    s.settings.depth=10;
    s.lights[0]={vec(0,0,-1),vec(1,0,0),vec(0,1,0),vec(1)};
    s.materials[4].alpha=0;
    s.geometry.instances={identity(1,4)};
    s.geometry.instances[0].x.x=-1;
    s.geometry.instances[0].z.z=4.e-6f;
    // Normal-incidence slab, sum transmitted paths with 0,2,...,8 internal reflections.
    double R=.04,T=1-R;
    verify(cache,"Glass slab 8 um",s,T*T*(1-std::pow(R,10))/(1-R*R),.003,128);
    // Beer attenuation for each traverse, including every reflected trip.
    auto slab=[&](double tau) {
        double a=std::exp(-tau);
        return T*T*a*(1-std::pow(R*a,10))/(1-R*R*a*a);
    };
    s.materials[4].absorption=vec(125000,0,0);
    verify(cache,"Absorbing 8 um",s,slab(1),.002,128);
    s.geometry.instances[0].z.z=.125f;
    s.materials[4].absorption=vec(4,2,0);
    verify(cache,"Red 25 cm",s,slab(1),.002,128);
    verify(cache,"Green 25 cm",s,slab(.5),.002,128,1);
    verify(cache,"Blue 25 cm",s,slab(0),.003,128,2);
    s.geometry.instances[0].z.z=.25f;
    verify(cache,"Red 50 cm",s,slab(2),.001,128);
    // An emitter inside the slab reached on the last permitted segment.
    s.settings.depth=1;
    s.lights[0].center.z=0;
    verify(cache,"Interior emitter",s,T*std::exp(-1.)/2.25,.001,128);
    // With a rough interface the connection can also be made explicitly.
    // A narrow emitter limits the maximum path length to sqrt(.25^2+2*.01^2).
    s.materials[4].alpha=.16f;
    s.lights[0].u.x=.01f;
    s.lights[0].v.y=.01f;
    CpuRenderer cpu(s);
    auto gpu=cache.create(s);
    for (Renderer *r:{static_cast<Renderer*>(&cpu),gpu.get()}) {
        check(r->pass(128),"Rough glass pass");
        double red=0,blue=0;
        for (auto rgb:r->read()) { red+=rgb.x; blue+=rgb.z; }
        printf("Rough interior red/blue=%.8f\n",red/blue);
        check(blue>0 && red/blue>=std::exp(-4*std::sqrt(.25*.25+.0002))-1e-5 &&
              red/blue<=std::exp(-1.)+1e-5,"Rough interior Beer bounds");
    }
    // A camera-only restart keeps immutable buffers and resets sample indices,
    // linear radiance, moments and the separate pinhole pass.
    for (bool metal:{false,true}) for (bool stats:{false,true}) {
        auto scene=room(40,30);
        scene.stableHits=true;
        if (stats) scene.policy={32,1,0,0};
        auto create=[&]()->std::unique_ptr<Renderer> {
            if (metal) return cache.create(scene);
            return std::make_unique<CpuRenderer>(scene);
        };
        auto kept=create();
        check(kept->pass(7),"Initial viewport pass");
        auto old=kept->readGeometry();
        Camera initial=scene.settings.camera;
        for (float shift:{.25f,-.1f,0.f}) {
            Camera &lens=scene.settings.camera;
            lens.shiftX=shift;
            lens.eye.x=initial.eye.x+shift;
            auto fresh=create();
            check(kept->restartCamera(lens) && !kept->gpuStats().beautyCommands,"Restart failed");
            auto reset=kept->gpuStats();
            check(!reset.shaders.libraries && !reset.shaders.pipelines && !reset.shaders.pipelineMs &&
                  !reset.shaders.libraryMs && !reset.accelerationWallMs && !reset.accelerationCommands,
                  "Stale setup times after restart");
            bool empty=false;
            try { kept->read(); } catch (const std::runtime_error &) { empty=true; }
            check(empty && fresh->pass(6) && kept->pass(2) && kept->pass(4),"Invalid viewport publication");
            auto expected=fresh->read(),actual=kept->read();
            auto g=fresh->readGeometry(),h=kept->readGeometry();
            check(!memcmp(g.data(),h.data(),h.size()*sizeof(GeometrySample)),"Stale viewport picking");
            check(bool(memcmp(old.data(),h.data(),h.size()*sizeof(GeometrySample)))==(shift!=0),"Pose had wrong effect");
            for (size_t i=0;i<actual.size();++i)
                check(length(actual[i]-expected[i])==0,"Stale viewport colours");
            if (stats) {
                auto a=fresh->readMoments(),b=kept->readMoments();
                check(!memcmp(a.data(),b.data(),a.size()*sizeof(Moment)),"Stale viewport moments");
            }
        }
        Camera bad=initial;
        bad.forward=vec(0);
        bool invalid=false;
        try { kept->restartCamera(bad); } catch (const std::runtime_error &) { invalid=true; }
        check(invalid,"Invalid camera accepted");
        kept->cancel();
        check(!kept->restartCamera(initial),"Revived a cancelled film");
        printf("%s camera restart, moments=%u and picking match fresh renders PASS\n",metal?"Metal":"CPU",unsigned(stats));
    }
    // A partial sample range never changes the chosen per-pixel budget.
    // Stopping a later submission must retain the published film and moments.
    auto measured=room(16,12);
    measured.policy={41,5,8,180};
    for (bool metal:{false,true}) {
        auto create=[&]()->std::unique_ptr<Renderer> {
            if (metal) return cache.create(measured);
            return std::make_unique<CpuRenderer>(measured);
        };
        auto all=create(),split=create();
        check(all->pass(41) && split->pass(3),"Sampling first pass");
        auto early=split->readMoments();
        check(split->pass(14) && split->pass(24),"Sampling partition");
        auto a=all->readMoments(),b=split->readMoments();
        auto rgb=all->read(),rgb2=split->read();
        for (size_t i=0;i<a.size();++i)
            check(early[i].count==3 && early[i].target==a[i].count && a[i].count==b[i].count &&
                  a[i].mean==b[i].mean && a[i].m2==b[i].m2 && length(rgb[i]-rgb2[i])==0,
                  "Adaptive pass split changed film or variance");
        bool rejected=false;
        try { all->pass(1); } catch (const std::runtime_error &) { rejected=true; }
        check(rejected,"Adaptive ceiling not enforced");
        check(!split->restartCamera(measured.settings.camera),"Reused adaptive sampling plan");
        split->cancel();
        check(!split->pass(1) && split->readMoments()[0].mean==b[0].mean,"Adaptive cancellation");
        printf("%s adaptive 3 + 14 + 24, variance, ceiling and cancellation PASS\n",metal?"Metal":"CPU");
    }
    return failures?1:0;
} catch (const std::exception &e) { fprintf(stderr,"%s\n",e.what()); return 1; } } }
