// SPDX-License-Identifier: Apache-2.0
// Original OpenVDB inputs. Generate under build/, never from artist caches.
#include <openvdb/openvdb.h>
#include <openvdb/io/File.h>
#include <cmath>
#include <filesystem>
#include <iostream>
using namespace openvdb;

namespace {
double noise(Vec3d p) {
    Coord base=Coord::floor(p);
    Vec3d v=p-base.asVec3d();
    for (int i=0;i<3;++i) v[i]=v[i]*v[i]*(3-2*v[i]);
    double sum=0;
    for (int k=0;k<8;++k) {
        auto c=base.offsetBy(k&1,(k>>1)&1,k>>2);
        uint32_t h=uint32_t(c.x())*73856093u^uint32_t(c.y())*19349663u^uint32_t(c.z())*83492791u;
        h=(h^(h>>16))*0x7feb352du;
        h=(h^(h>>15))*0x846ca68bu;
        double w=(k&1?v.x():1-v.x())*(k&2?v.y():1-v.y())*(k&4?v.z():1-v.z());
        sum+=w*(double(h^(h>>16))/2147483648.-1.);
    }
    return sum;
}

FloatGrid::Ptr nimbus() {
    auto g=FloatGrid::create();
    g->setGridClass(GRID_FOG_VOLUME);
    g->setTransform(math::Transform::createLinearTransform(.055));
    auto acc=g->getAccessor();
    struct Puff { Vec3d center; double radius; };
    Puff puffs[]={{{-.55,-.14,.23},.32},{{-.24,-.03,.04},.46},{{.15,.12,-.03},.41},
                  {{.09,.39,.03},.24},{{.52,-.04,-.28},.34},{{.78,-.22,-.39},.19},
                  {{.17,-.17,.23},.23},{{-.84,-.23,.35},.15},{{.43,-.24,.09},.16}};
    for (int z=-48;z<48;++z) for (int y=-32;y<36;++y) for (int x=-56;x<56;++x) {
        Vec3d p=Vec3d(x,y,z)/48.;
        Vec3d q=p+.12*Vec3d(noise(p*4.),noise(p*5.+Vec3d(9)),noise(p*4.+Vec3d(20)));
        double d=-2;
        for (auto &ball:puffs) d=std::max(d,ball.radius-(q-ball.center).length());
        if (d<-.17) continue;
        double f=0,amp=.115;
        for (double i=7;i<=64;i*=2) { f+=noise(q*i)*amp; amp*=.58; }
        double rho=std::clamp((d+f)*8.,0.,1.)*std::clamp((p.y()+.41+f*.36)*12.,0.,1.);
        if (rho>.001) acc.setValue(Coord(x,y,z),float(rho*(1.3+f*4.)));
    }
    return g;
}
}

int main(int argc,char **argv) {
    if (argc!=2) return 2;
    openvdb::initialize();
    std::filesystem::create_directories(argv[1]);
    auto save=[&](const char *name,GridBase::Ptr grid,GridBase::Ptr second=nullptr) {
        grid->setName("density");
        GridPtrVec grids{grid};
        if (second) grids.push_back(second);
        io::File file((std::filesystem::path(argv[1])/(std::string(name)+".vdb")).string());
        file.write(grids);
    };
    auto fog=FloatGrid::create();
    fog->setGridClass(GRID_FOG_VOLUME);
    auto tr=math::Transform::createLinearTransform(1.);
    tr->postScale(Vec3d(2.,3.,4.));
    tr->postRotate(M_PI/2,math::Z_AXIS);
    tr->postTranslate(Vec3d(6.,-2.,10.));
    fog->setTransform(tr);
    fog->tree().setValue(Coord(-2,-1,2),.25);
    fog->tree().setValue(Coord(0,0,3),1.5);
    fog->tree().setValue(Coord(-1,0,2),.75);
    auto veil=DoubleGrid::create();
    veil->setName("thin smoke");
    veil->transform().postScale(Vec3d(-1,2,1));
    veil->tree().setValue(Coord(0,0,0),.125);
    veil->tree().setValue(Coord(1,0,0),.5);
    save("Plume",fog,veil);
    auto tiles=FloatGrid::create();
    tiles->tree().addTile(1,Coord(-8,0,0),1.f,true);
    tiles->tree().addTile(1,Coord(8,0,0),.5f,true);
    save("Tiles",tiles);
    auto slab=FloatGrid::create();
    slab->tree().addTile(1,Coord(0),.75f,true);
    slab->tree().setValue(Coord(66,68,70),2);
    slab->transform().postRotate(M_PI/2,math::Y_AXIS);
    save("Oblique",slab);
    auto flow=Vec3SGrid::create();
    flow->setName("vel");
    save("Mixed",fog,flow);
    io::File named((std::filesystem::path(argv[1])/"Named.vdb").string());
    named.write(GridPtrVec{veil});
    auto line=FloatGrid::create();
    line->tree().setValue(Coord(0),1);
    line->tree().setValue(Coord(32,0,0),2);
    line->tree().setValue(Coord(64,0,0),3);
    save("Line",line);
    line->tree().setValue(Coord(256,0,0),1);
    save("Oversize",line);
    save("Empty",FloatGrid::create());
    save("Background",FloatGrid::create(1));
    save("Vector",Vec3SGrid::create());
    auto bad=FloatGrid::create();
    bad->tree().setValue(Coord(),-1); save("Negative",bad);
    bad->tree().setValue(Coord(),17); save("High",bad);
    bad->tree().setValue(Coord(),NAN); save("Nan",bad);
    bad->tree().setValue(Coord(),0); save("Zero",bad);
    bad->tree().setValue(Coord(),1);
    bad->tree().setValueOff(Coord(1),.25); save("Inactive",bad);
    bad->tree().setValueOff(Coord(1),0);
    bad->setGridClass(GRID_LEVEL_SET); save("Level",bad);
    bad->setGridClass(GRID_UNKNOWN);
    bad->transform().postShear(.4,math::X_AXIS,math::Y_AXIS); save("Shear",bad);
    bad->setTransform(math::Transform::createFrustumTransform(BBoxd(Vec3d(0),Vec3d(10)),.7,10));
    save("Frustum",bad);
    save("Nimbus",nimbus());

    auto channels=[&](std::string name,GridBase::Ptr smoke,GridBase::Ptr heat,GridBase::Ptr velocity,GridBase::Ptr flame=nullptr) {
        smoke->setName("density");
        heat->setName("temperature");
        velocity->setName("vel");
        io::File file((std::filesystem::path(argv[1])/(name+".vdb")).string());
        GridPtrVec fields{smoke,heat,velocity};
        if (flame) { flame->setName("flame"); fields.push_back(flame); }
        file.write(fields);
    };
    // Two lights on either side of a smoke voxel. Preserve this topology
    // separately from the temperature and velocity examples inside smoke.
    {
        auto smoke=FloatGrid::create(),heat=FloatGrid::create(),mask=FloatGrid::create();
        auto still=Vec3SGrid::create();
        for (int z:{-1,1}) {
            heat->tree().setValue(Coord(0,0,z),3000.f);
            mask->tree().setValue(Coord(0,0,z),z<0?.25f:.75f);
        }
        channels("HaloClear",smoke,heat,still,mask);
        smoke->tree().setValue(Coord(),1.f);
        channels("Halo",smoke,heat,still,mask);
        // Exactly two source voxels per reduced cell. The first light
        // shares a footprint with the smoke but occupies its other half.
        heat->clear(); mask->clear();
        smoke->tree().setValue(Coord(0,0,127),1.f);
        for (int z:{1,127}) {
            heat->tree().setValue(Coord(0,0,z),3000.f);
            mask->tree().setValue(Coord(0,0,z),z==1?1.f:.5f);
        }
        channels("HaloWide",smoke,heat,still,mask);
        still->tree().setValue(Coord(0,0,1),Vec3s(1,0,0));
        channels("HaloConflict",smoke,heat,still,mask);
        smoke->clear(); heat->clear(); still->clear();
        still->tree().setValue(Coord(700,0,0),Vec3s(1,0,0));
        heat->tree().setValue(Coord(),3000.f);
        still->tree().setValue(Coord(),Vec3s(2,0,0));
        channels("GlideA",smoke,heat,still);
        heat->clear();
        heat->tree().setValue(Coord(2,0,0),3000.f);
        still->tree().setValue(Coord(2,0,0),Vec3s(2,0,0));
        channels("GlideB",smoke,heat,still);
        heat->clear();
        heat->tree().addTile(1,Coord(),3000.f,true);
        smoke->tree().setValue(Coord(64,0,0),1.f);
        channels("HaloTile",smoke,heat,still);
        heat->tree().setValue(Coord(256,0,0),3000.f);
        channels("HaloSpan",smoke,heat,still);
    }
    // Corona. Two braided solar prominences and a cool, displaced smoke plume.
    {
        auto smoke=FloatGrid::create(),heat=FloatGrid::create(),mask=FloatGrid::create();
        auto still=Vec3SGrid::create();
        auto transform=math::Transform::createLinearTransform(.065);
        for (GridBase::Ptr grid:GridPtrVec{smoke,heat,mask,still}) grid->setTransform(transform);
        for (int z=-15;z<=15;++z) for (int y=-27;y<=27;++y) for (int x=-31;x<=31;++x) {
            Coord c(x,y,z);
            Vec3d p(x/21.,y/18.,z/17.);
            double a=atan2(p.y(),p.x()), r=hypot(p.x(),p.y());
            double f=noise(p*3.)+.55*noise(p*7.)+.28*noise(p*15.);
            double wave=3*a+.8*sin(5*a)+1.2*f;
            double edge=r-1+.1*f+.06*cos(4*a),depth=p.z()-.12*sin(2*a);
            double mist=.43-hypot(edge+.31,depth+.18)+.35*f;
            if (mist>.2) smoke->tree().setValue(c,float(.045*(mist-.2)));
            double glow=0;
            for (int i:{-1,1}) {
                double d=hypot(edge-.13*i*cos(wave),depth-.17*i*sin(wave));
                glow+=.72*exp(-95*d*d)+.2*exp(-17*d*d);
            }
            glow*=std::clamp(.68+.55*f+.24*cos(a*5),.04,1.);
            if (glow<.008) continue;
            heat->tree().setValue(c,float(std::clamp(1350+2200*glow+390*f,1050.,5500.)));
            mask->tree().setValue(c,float(std::min(glow,1.)));
        }
        channels("Corona",smoke,heat,still,mask);
    }
    auto temp=DoubleGrid::create();
    auto wind=Vec3DGrid::create();
    auto ash=FloatGrid::create();
    ash->transform().postScale(Vec3d(-2,3,4));
    temp->setTransform(ash->transform().copy());
    wind->setTransform(ash->transform().copy());
    ash->tree().setValue(Coord(),1);
    ash->tree().setValue(Coord(1,0,0),.5f);
    wind->tree().setValue(Coord(),Vec3d(-2,0,0));
    temp->tree().setValue(Coord(),3000.);
    channels("Ash",ash,temp,wind);
    ash->clear(); temp->clear(); wind->clear();
    channels("Pause",ash,temp,wind);
    ash->tree().setValue(Coord(2,0,0),1);
    temp->tree().setValue(Coord(2,0,0),2000.);
    wind->tree().setValue(Coord(2,0,0),Vec3d(-2,0,0));
    channels("Wake",ash,temp,wind);
    temp->tree().setValue(Coord(2,0,0),INFINITY);
    channels("BadHeat",ash,temp,wind);
    temp->clear();
    wind->tree().setValue(Coord(2,0,0),Vec3d(NAN));
    channels("BadFlow",ash,temp,wind);
    wind->clear();
    wind->setGridClass(GRID_STAGGERED);
    channels("Staggered",ash,temp,wind);
    auto wide=FloatGrid::create();
    wide->tree().addTile(1,Coord(),1.f,true);
    wide->tree().setValue(Coord(127,0,0),1);
    auto warm=FloatGrid::create();
    auto jet=Vec3SGrid::create();
    warm->tree().setValue(Coord(),3000.f);
    jet->tree().setValue(Coord(),Vec3s(2,0,0));
    channels("Ember",wide,warm,jet);
    channels("Cold",FloatGrid::create(),FloatGrid::create(),Vec3SGrid::create());

    // Empty active endpoints pin the camera while a unit slab travels +X.
    auto slabFog=FloatGrid::create();
    auto slabHeat=DoubleGrid::create();
    auto mask=DoubleGrid::create();
    auto faces=Vec3DGrid::create();
    for (int x:{-2,0,2}) slabFog->tree().setValue(Coord(x,0,0),x==0?1.f:0.f);
    slabHeat->tree().setValue(Coord(),3000.);
    mask->tree().setValue(Coord(),.25);
    faces->tree().setValue(Coord(1,0,0),Vec3d(2,77,-33));
    channels("Untagged",slabFog,slabHeat,faces,mask);
    faces->setGridClass(GRID_STAGGERED);
    channels("FaceSlab",slabFog,slabHeat,faces,mask);
    mask->tree().setValue(Coord(),1.01);
    channels("BadMask",slabFog,slabHeat,faces,mask);
    mask->tree().setValue(Coord(),.25);
    slabFog->setGridClass(GRID_STAGGERED);
    channels("StaggeredScalar",slabFog,slabHeat,faces,mask);
    slabFog->setGridClass(GRID_FOG_VOLUME);
    for (GridBase::Ptr g:GridPtrVec{slabFog,slabHeat,faces,mask}) g->transform().postScale(Vec3d(-2,3,4));
    faces->tree().setValue(Coord(),Vec3d(2,-3,4));
    faces->tree().setValue(Coord(0,1,0),Vec3d(41,1,56));
    faces->tree().setValue(Coord(0,0,1),Vec3d(25,-9,2));
    channels("ReflectedFaces",slabFog,slabHeat,faces,mask);

    auto pair=FloatGrid::create(),pairHeat=FloatGrid::create(),pairMask=FloatGrid::create();
    auto edge=Vec3SGrid::create();
    edge->setGridClass(GRID_STAGGERED);
    for (int x:{0,1,127}) {
        Coord c(x,0,0);
        pair->tree().setValue(c,x==1?3.f:1.f);
        pairHeat->tree().setValue(c,3000.f);
        if (x!=127) pairMask->tree().setValue(c,x==0?.25f:.75f);
        edge->tree().setValue(c,Vec3s(x==0?2:x==1?4:1,0,0));
    }
    edge->tree().setValue(Coord(2,0,0),Vec3s(8,0,0));
    channels("FaceFit",pair,pairHeat,edge,pairMask);

    // Original rolling flame study. Growing active bounds and changing velocity.
    for (int frame=0;frame<5;++frame) {
        auto smoke=FloatGrid::create(),heat=FloatGrid::create();
        auto vel=Vec3SGrid::create();
        auto transform=math::Transform::createLinearTransform(.065);
        for (GridBase::Ptr grid:GridPtrVec{smoke,heat,vel}) grid->setTransform(transform);
        for (int z=-14;z<=14;++z) for (int y=0;y<42;++y) for (int x=-20;x<=20;++x) {
            Vec3d p(x/16.,y/16.,z/16.);
            double t=frame*.14;
            Vec3d q=p-Vec3d(.16*sin(5*p.y()-t*6)+.18*t,t,0);
            double f=.23*noise(q*3.)+.15*noise(q*6.)+.07*noise(q*13.)+.04*noise(q*28.);
            double r=hypot(q.x(),q.z());
            double a=.66-r-.26*p.y()+f;
            double b=.48-(q-Vec3d(-.49,1.18,-.14)).length()+f;
            double d=std::max(a,b);
            if (d<=0) continue;
            Coord c(x,y,z);
            smoke->tree().setValue(c,float(std::min(1.,d*5)));
            heat->tree().setValue(c,float(std::clamp(.12+1.45*d+f*.7-.12*p.y(),0.,1.)));
            vel->tree().setValue(c,Vec3s(.26*cos(p.y()*5-t),.92+.17*f,-.12*p.x()));
        }
        channels("Cinder-0"+std::to_string(frame+1),smoke,heat,vel);
        auto flame=FloatGrid::create();
        auto mac=Vec3SGrid::create();
        flame->setTransform(transform);
        mac->setTransform(transform);
        mac->setGridClass(GRID_STAGGERED);
        for (int z=-14;z<=15;++z) for (int y=0;y<=42;++y) for (int x=-20;x<=21;++x) {
            Coord c(x,y,z);
            Vec3d p(x/16.,y/16.,z/16.);
            double t=.14*frame;
            mac->tree().setValue(c,Vec3s(.32*cos(p.y()*5-t)-.23*p.z(),
                .82+.63*sin((y-.5)*.21-t*4)+.2*p.x(),.23*p.x()));
            if (smoke->tree().isValueOn(c)) {
                double f=noise(p*6.-Vec3d(0,t*4,0))+.3*noise(p*12.)+.66-.51*p.y();
                if (f>0) flame->tree().setValue(c,float(std::min(1.,f)));
            }
        }
        channels("Beacon-0"+std::to_string(frame+1),smoke,heat,mac,flame);
    }
}
