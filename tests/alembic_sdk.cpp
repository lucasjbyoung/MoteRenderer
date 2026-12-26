// SDK qualification only. This reads the known Flag fixture, never an artist cache.
#include <Alembic/AbcCoreOgawa/All.h>
#include <Alembic/AbcGeom/All.h>
#include <cmath>
#include <iostream>
#include <stdexcept>

namespace Abc = Alembic::Abc;
namespace Geom = Alembic::AbcGeom;

static void require(bool ok, const char *message) {
    if (!ok) throw std::runtime_error(message);
}

int main(int argc, char **argv) {
    try {
        require(argc == 2, "Expected Flag.abc");
        Abc::IArchive cache(Alembic::AbcCoreOgawa::ReadArchive(), argv[1]);
        Geom::IXform node(cache.getTop(), "Flag");
        Geom::IPolyMesh mesh(node, "FlagMesh");
        auto &xform = node.getSchema();
        auto &shape = mesh.getSchema();
        require(xform.getNumSamples() == 3 && shape.getNumSamples() == 3, "Sample count");
        auto clock = shape.getTimeSampling();
        for (int i = 0; i < 3; ++i) {
            double seconds = (i + 1) / 24.0;
            require(std::abs(clock->getSampleTime(i) - seconds) < 1e-7, "Shape time");
            require(std::abs(xform.getTimeSampling()->getSampleTime(i) - seconds) < 1e-7, "Transform time");
            Abc::ISampleSelector at(seconds);
            auto pose = xform.getValue(at).getMatrix();
            auto sample = shape.getValue(at);
            auto points = sample.getPositions();
            auto counts = sample.getFaceCounts();
            auto indices = sample.getFaceIndices();
            require(points && points->size() == 3 && counts && counts->size() == 1 &&
                    (*counts)[0] == 3 && indices && indices->size() == 3, "Triangle");
            require((*indices)[0] == 2 && (*indices)[1] == 1 && (*indices)[2] == 0, "Winding");
            require(pose[3][0] == .5 * i && (*points)[2].y == 2 + .5 * i, "Position");
            std::cout << i + 1 << "  " << seconds << " s  offset " << pose[3][0]
                      << "  height " << (*points)[2].y << '\n';
        }
        double t = 1.5 / 24;
        auto lo = clock->getFloorIndex(t, 3);
        auto hi = clock->getCeilIndex(t, 3);
        require(lo.first == 0 && hi.first == 1 && lo.second < t && t < hi.second, "Frame 1.5 interval");
        std::cout << "Ogawa transform, deformation, winding and time lookup PASS\n";
        return 0;
    } catch (const std::exception &e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
