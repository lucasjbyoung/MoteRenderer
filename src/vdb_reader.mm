// SPDX-License-Identifier: Apache-2.0
// Separate process. No OpenVDB types or third-party runtime in the renderers.
#import <Foundation/Foundation.h>
#include <openvdb/openvdb.h>
#include <openvdb/io/File.h>
#include <tbb/global_control.h>
#include <sys/resource.h>
#include <cmath>
#include <stdexcept>

using namespace openvdb;
namespace {
void require(bool ok, const char *message) {
    if (!ok) throw std::runtime_error(message);
}
NSArray *xyz(Vec3d v) { return @[@(v.x()),@(v.y()),@(v.z())]; }
NSArray *indices(Coord v) { return @[@(v.x()),@(v.y()),@(v.z())]; }

// Integrate each constant voxel or active tile into the destination cells.
// Endpoints are integers in units of 1/dst source voxels. Empty space keeps
// its share of each denominator, even for non-divisible dimensions.
struct Span {
    int lo, end, width;
    int first() const { return lo/width; }
    int last() const { return (end-1)/width; }
    double overlap(int i) const {
        return double(std::min(end,(i+1)*width)-std::max(lo,i*width))/width;
    }
};

template<class Grid>
NSDictionary *convert(const Grid &grid, double metres, bool zUp, bool exact) {
    require(grid.background()==0,"OpenVDB density needs zero background");
    require(!grid.empty(),"OpenVDB grid is empty");
    require(grid.tree().leafCount()<=65536,"OpenVDB exceeds 65536 leaves");
    // Validate coordinates before taking differences or computing products.
    CoordBBox bounds;
    size_t visits=0,tiles=0;
    for (auto it=grid.cbeginValueAll();it;++it) {
        require(++visits<=64000000,"OpenVDB exceeds the stored value budget");
        double value=*it;
        require(value>=0 && value<=16,"OpenVDB density must be finite and within 0 to 16");
        if (!it.isValueOn()) {
            require(value==0,"Nonzero inactive OpenVDB values are unsupported");
            continue;
        }
        auto box=it.getBoundingBox();
        for (int a=0;a<3;++a)
            require(box.min()[a]>=-10000000 && box.max()[a]<=10000000,"OpenVDB index outside supported range");
        bounds.expand(box);
        if (it.isTileValue()) ++tiles;
    }
    require(!bounds.empty(),"OpenVDB grid has no active cells");
    Coord n=bounds.dim(),dst=n;
    for (int i=0;i<3;++i) {
        require(n[i]<=256,"OpenVDB active bounds exceed 256 cells on an axis");
        require(!exact || n[i]<=64,"Exact requires at most 64 cells per axis. Choose Fit to reduce this grid.");
        dst[i]=std::min(n[i],64);
    }
    const auto &tr=grid.transform();
    auto axes=[&](Vec3d v) { return (zUp?Vec3d(v.x(),v.z(),-v.y()):v)*metres; };
    Vec3d mid=(bounds.min().asVec3d()+bounds.max().asVec3d())*.5;
    Vec3d center=axes(tr.indexToWorld(mid)),size,half(0);
    Vec3d basis[3];
    for (int i=0;i<3;++i) {
        Vec3d unit(0); unit[i]=1;
        auto v=axes(tr.baseMap()->applyJacobian(unit));
        double step=v.length();
        require(std::isfinite(step) && step>=1e-6 && step*n[i]<=1e6,"Invalid or unsupported OpenVDB voxel size");
        size[i]=step*n[i];
        basis[i]=v/step;
        for (int a=0;a<3;++a) half[a]+=std::abs(v[a])*.5*n[i];
        for (int j=0;j<i;++j)
            require(std::abs(basis[i].dot(basis[j]))<1e-8,"Sheared OpenVDB transforms are unsupported");
    }
    for (int i=0;i<3;++i)
        require(std::abs(center[i])+half[i]<=1e6,"OpenVDB bounds outside the supported world");
    auto &[x,y,z]=basis;
    bool flip=x.cross(y).dot(z)<0;
    if (flip) x=-x; // Restore a proper rotation and reverse the local X samples.
    double cy=std::hypot(x.x(),x.y());
    Vec3d rotation(cy<1e-10?std::atan2(-z.y(),y.y()):std::atan2(y.z(),z.z()),
                   std::atan2(-x.z(),cy),cy<1e-10?0:std::atan2(x.y(),x.x()));
    rotation*=180./M_PI;

    std::vector<double> sum(dst.x()*dst.y()*dst.z(),0.);
    for (auto it=grid.cbeginValueOn();it;++it) {
        if (*it==0) continue;
        auto box=it.getBoundingBox();
        Span s[3];
        for (int i=0;i<3;++i) s[i]={(box.min()[i]-bounds.min()[i])*dst[i],
                                    (box.max()[i]-bounds.min()[i]+1)*dst[i],n[i]};
        for (int k=s[2].first();k<=s[2].last();++k)
            for (int j=s[1].first();j<=s[1].last();++j) {
                double weight=*it*s[2].overlap(k)*s[1].overlap(j);
                for (int i=s[0].first();i<=s[0].last();++i)
                    sum[(k*dst.y()+j)*dst.x()+(flip?dst.x()-1-i:i)]+=weight*s[0].overlap(i);
            }
    }
    auto values=[NSMutableArray arrayWithCapacity:sum.size()];
    float peak=0;
    for (double v:sum) {
        float sample=float(v);
        require(v==0 || sample>0,"OpenVDB density underflows float precision");
        peak=std::max(peak,sample);
        [values addObject:@(sample)];
    }
    require(peak>0,"OpenVDB density contains only zeroes");
    return @{@"center":xyz(center),@"size":xyz(size),@"rotation":xyz(rotation),
        @"bounds":@[xyz(center-half),xyz(center+half)],@"reflected":@(flip),
        @"index_bounds":@[indices(bounds.min()),indices(bounds.max())],
        @"source_resolution":indices(n),@"resolution":indices(dst),@"reduced":@(n!=dst),
        @"active_voxels":@(grid.activeVoxelCount()),@"active_tiles":@(tiles),
        @"peak":@(peak),@"values":values};
}

NSDictionary *readVolume(char **argv) {
    io::File file(argv[1]);
    file.open();
    auto names=[NSMutableArray array];
    for (auto it=file.beginName();it!=file.endName();++it) {
        require(names.count<128,"OpenVDB file exceeds 128 grids");
        auto key=it.gridName();
        NSString *name=[[NSString alloc] initWithBytes:key.data() length:key.size() encoding:NSUTF8StringEncoding];
        require(name && name.length<=128 && [name rangeOfCharacterFromSet:NSCharacterSet.controlCharacterSet].location==NSNotFound,
                "Invalid OpenVDB grid name");
        [names addObject:name];
    }
    NSString *selected=[NSString stringWithUTF8String:argv[2]];
    if (![names containsObject:selected]) throw std::runtime_error(
        std::string("Grid not found. Available grids: ")+[names componentsJoinedByString:@", "].UTF8String);
    auto meta=file.readGridMetadata(argv[2]);
    require(meta->isType<FloatGrid>() || meta->isType<DoubleGrid>(),"Choose a float or double scalar density grid");
    require(meta->getGridClass()==GRID_FOG_VOLUME || meta->getGridClass()==GRID_UNKNOWN,
            "Expected a fog or unclassified density grid, not a level set or staggered field");
    require(meta->transform().isLinear(),"Nonlinear OpenVDB transforms are unsupported");
    auto grid=file.readGrid(argv[2]);
    double scale=std::stod(argv[3]);
    bool zUp=std::string(argv[4])=="z",exact=std::string(argv[5])=="exact";
    bool single=grid->isType<FloatGrid>();
    auto data=single ? convert(*gridPtrCast<FloatGrid>(grid),scale,zUp,exact)
                     : convert(*gridPtrCast<DoubleGrid>(grid),scale,zUp,exact);
    NSMutableDictionary *result=[data mutableCopy];
    result[@"grids"]=names;
    result[@"grid"]=selected;
    result[@"value_type"]=single?@"float":@"double";
    return result;
}
}

int main(int argc,char **argv) {
    if (argc!=6) return 2;
    @autoreleasepool {
        try {
            rlimit cap{8*1024*1024,8*1024*1024};
            require(setrlimit(RLIMIT_FSIZE,&cap)==0,"Cannot set reader output limit");
            tbb::global_control limit(tbb::global_control::max_allowed_parallelism,4);
            openvdb::initialize();
            auto result=readVolume(argv);
            NSData *data=[NSJSONSerialization dataWithJSONObject:result options:0 error:nullptr];
            require(data && data.length<=cap.rlim_cur && fwrite(data.bytes,1,data.length,stdout)==data.length,
                    "OpenVDB result exceeds the output budget");
        } catch (const std::exception &e) {
            fprintf(stderr,"%.500s",e.what());
            return 1;
        }
    }
}
