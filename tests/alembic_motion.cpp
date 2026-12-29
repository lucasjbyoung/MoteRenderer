// SPDX-License-Identifier: Apache-2.0
// Two transform samples span three geometry keys. All distances are in cm.
#include <Alembic/AbcCoreOgawa/All.h>
#include <Alembic/AbcGeom/All.h>
#include <filesystem>

namespace A = Alembic::Abc;
namespace G = Alembic::AbcGeom;

static void write(const std::filesystem::path &path, bool changing,bool hide=false) {
    A::OArchive archive(Alembic::AbcCoreOgawa::WriteArchive(),path.string());
    auto xclock=archive.addTimeSampling(A::TimeSampling(.5,-.25));
    auto clock=archive.addTimeSampling(A::TimeSampling(.25,-.25));
    G::OXform rig(archive.getTop(),"Rig",xclock);
    G::OPolyMesh mesh(rig,"Fin",clock);
    if (hide) {
        auto visible=G::CreateVisibilityProperty(mesh,clock);
        visible.set(G::kVisibilityDeferred);
        visible.set(G::kVisibilityHidden);
        visible.set(G::kVisibilityDeferred);
    }
    for (int i=0;i<2;i++) {
        G::XformSample transform;
        transform.setTranslation({100.*i,0,0});
        transform.setRotation({0,0,1},90.*i);
        transform.setScale({1.+i,1,-1});
        rig.getSchema().set(transform);
    }
    for (int i=0;i<3;i++) {
        A::V3f vertices[]={{0,0,0},{100,0,0},{0,100.f+25*i,0}};
        A::V3f velocities[]={{0,0,0},{0,0,0},{0,100,0}};
        int ids[]={0,2,1}, counts[]={3};
        if (changing && i==1) std::swap(ids[1],ids[2]);
        G::OPolyMeshSchema::Sample sample({vertices,3},{ids,3},{counts,1});
        sample.setVelocities({velocities,3});
        mesh.getSchema().set(sample);
    }
}
int main(int argc,char **argv) {
    if (argc!=2) return 1;
    std::filesystem::path dir(argv[1]);
    write(dir/"Fin.abc",false);
    write(dir/"Changing.abc",true);
    write(dir/"Hidden.abc",false,true);
}
