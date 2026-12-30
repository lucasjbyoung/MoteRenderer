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
}
