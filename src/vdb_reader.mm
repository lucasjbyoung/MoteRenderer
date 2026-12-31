// SPDX-License-Identifier: Apache-2.0
// Separate process. No OpenVDB types or third-party runtime in the renderers.
#import <Foundation/Foundation.h>
#include <openvdb/openvdb.h>
#include <openvdb/io/File.h>
#include <tbb/global_control.h>
#include <sys/resource.h>
#include <bit>
#include <cmath>
#include <memory>
#include <stdexcept>
#include "temperature.h"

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

struct Sample {
    GridBase::Ptr density,heat,flame,velocity;
    size_t tiles=0;
    CoordBBox heatBounds,flameBounds;
};

// A tagged MAC grid stores the negative face at the cell index. At a
// cell centre, OpenVDB's staggered box sample reduces to these four reads.
template<class Grid>
Vec3d centeredVelocity(const Grid &grid,Coord c,bool staggered) {
    Vec3d result(grid.tree().getValue(c));
    if (staggered) for (int axis=0;axis<3;++axis) {
        Coord next=c;
        ++next[axis];
        double outgoing=grid.tree().getValue(next)[axis];
        result[axis]=.5*result[axis]+.5*outgoing;
    }
    return result;
}
struct Budget {
    CoordBBox bounds;
    size_t visits=0,leaves=0;
    template<class Grid,class Validate>
    void inspect(const Grid &g,Validate validate,Sample *density=nullptr,CoordBBox *support=nullptr) {
        using T=typename Grid::ValueType;
        require(g.background()==T(0),"OpenVDB grids need zero background");
        leaves+=g.tree().leafCount();
        require(leaves<=65536,"OpenVDB exceeds 65536 leaves");
        for (auto it=g.cbeginValueAll();it;++it) {
            require(++visits<=64000000,"OpenVDB exceeds the stored value budget");
            validate(*it);
            if (!it.isValueOn()) {
                require(*it==T(0),"Nonzero inactive OpenVDB values are unsupported");
                continue;
            }
            auto box=it.getBoundingBox();
            for (int a=0;a<3;++a)
                require(box.min()[a]>=-10000000 && box.max()[a]<=10000000,"OpenVDB index outside supported range");
            if (density) {
                bounds.expand(box);
                if (it.isTileValue()) ++density->tiles;
            }
            if (support) support->expand(box);
        }
    }
};

// For independent light expand only active scalar regions, once per source
// coordinate even when the same tile is active in all three input grids.
// The 256 per axis bound limits the transient bit set to 2 MiB.
template<class Grid,class Integrate>
void visitSupport(const Grid &density,const Sample &frame,CoordBBox bounds,size_t &visits,Integrate integrate) {
    const Coord n=bounds.dim(),origin=bounds.min();
    size_t plane=size_t(n.x())*n.y();
    std::vector<uint64_t> bits((plane*n.z()+63)/64);
    auto add=[&](const auto &g) {
        for (auto it=g.cbeginValueOn();it;++it) {
            auto box=it.getBoundingBox();
            for (int z=box.min().z();z<=box.max().z();++z)
                for (int y=box.min().y();y<=box.max().y();++y) {
                    size_t row=(z-origin.z())*plane+(y-origin.y())*n.x();
                    size_t first=row+(box.min().x()-origin.x()),end=row+(box.max().x()-origin.x())+1;
                    while (first<end) {
                        size_t len=std::min(end-first,64-first%64);
                        auto mask=(UINT64_MAX>>(64-len))<<(first%64);
                        auto &word=bits[first/64];
                        visits+=std::popcount(mask & ~word);
                        require(visits<=16777216,"OpenVDB channel sampling exceeds 16777216 active voxels");
                        word|=mask;
                        first+=len;
                    }
                }
        }
    };
    add(density);
    for (const auto &p:{frame.heat,frame.flame}) if (p) {
        if (auto g=gridPtrCast<FloatGrid>(p)) add(*g);
        else add(*gridPtrCast<DoubleGrid>(p));
    }
    for (size_t i=0;i<bits.size();++i) for (auto word=bits[i];word;word&=word-1) {
        size_t j=i*64+std::countr_zero(word);
        Coord c=origin+Coord(int(j%n.x()),int(j%plane/n.x()),int(j/plane));
        integrate(CoordBBox(c,c),density.tree().getValue(c));
    }
}

template<class Grid>
NSDictionary *convert(const Grid &grid,const Sample &frame,CoordBBox bounds,double metres,
                      bool zUp,bool exact,NSDictionary *options,size_t count,size_t &visits) {
    require(!bounds.empty(),"OpenVDB grid is empty");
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

    size_t cells=size_t(dst.x())*dst.y()*dst.z();
    require(cells*count<=524288,"OpenVDB frames exceed 524288 output cells in total");
    bool normalized=[options[@"temperature_mode"] isEqual:@"normalized"];
    double low=[options[@"kelvin_min"] doubleValue],high=[options[@"kelvin_max"] doubleValue];
    bool index=[options[@"velocity_units"] isEqual:@"index"];
    auto heatF=gridPtrCast<FloatGrid>(frame.heat);
    auto heatD=gridPtrCast<DoubleGrid>(frame.heat);
    auto flameF=gridPtrCast<FloatGrid>(frame.flame);
    auto flameD=gridPtrCast<DoubleGrid>(frame.flame);
    auto velF=gridPtrCast<Vec3SGrid>(frame.velocity);
    auto velD=gridPtrCast<Vec3DGrid>(frame.velocity);
    bool tagged=frame.velocity && frame.velocity->getGridClass()==GRID_STAGGERED;
    NSString *layout=options[@"velocity_layout"] ?: @"auto";
    bool staggered=[layout isEqual:@"auto"]?tagged:[layout isEqual:@"staggered"];
    bool thermal=frame.heat || frame.flame;
    bool independent=[options[@"weighting"] isEqual:@"independent"];
    bool storeRGB=thermal && (n!=dst || frame.flame);
    double flameK=[options[@"flame_kelvin"] ?: @3000 doubleValue],peakFlame=0;
    struct Mix {
        double hot=0,kelvin=0;
        Vec3d radiant=Vec3d(0),velocity=Vec3d(0);
    };
    std::vector<Mix> field(thermal || frame.velocity?cells:0);
    struct Flow { Vec3d first=Vec3d(0); bool set=false,mixed=false; };
    std::vector<Flow> flows(independent && frame.velocity?cells:0);
    std::vector<double> sum(cells,0.);
    auto integrate=[&](const CoordBBox &box,double rho) {
        Coord c=box.min();
        double heat=0;
        Vec3d velocity(0),source(0);
        if (thermal) {
            double mask=1;
            if (frame.flame) {
                mask=flameF?double(flameF->tree().getValue(c)):flameD->tree().getValue(c);
                peakFlame=std::max(peakFlame,mask);
            }
            if (frame.heat) {
                heat=heatF?double(heatF->tree().getValue(c)):heatD->tree().getValue(c);
                if (normalized && heat>0) heat=low+(high-low)*heat;
            } else heat=mask>0?flameK:0;
            if (independent && mask==0) heat=0;
            auto rgb=mote::blackbodyRGB(float(heat));
            source=Vec3d(rgb.x,rgb.y,rgb.z)*mask;
        }
        if (independent && rho==0 && heat==0) return;
        if (frame.velocity) {
            auto v=velF?centeredVelocity(*velF,c,staggered):centeredVelocity(*velD,c,staggered);
            auto world=axes(index?tr.baseMap()->applyJacobian(v):v);
            for (int i=0;i<3;++i) {
                velocity[i]=basis[i].dot(world);
                require(std::abs(velocity[i])<=1e6,"OpenVDB velocity exceeds 1000000 m/s on a local axis");
            }
        }
        Span s[3];
        for (int i=0;i<3;++i) s[i]={(c[i]-bounds.min()[i])*dst[i],
                                    (box.max()[i]-bounds.min()[i]+1)*dst[i],n[i]};
        for (int k=s[2].first();k<=s[2].last();++k)
            for (int j=s[1].first();j<=s[1].last();++j) {
                double weight=rho*s[2].overlap(k)*s[1].overlap(j);
                for (int i=s[0].first();i<=s[0].last();++i) {
                    size_t slot=(k*dst.y()+j)*dst.x()+(flip?dst.x()-1-i:i);
                    double mass=weight*s[0].overlap(i);
                    sum[slot]+=mass;
                    if (field.empty()) continue;
                    auto &m=field[slot];
                    if (heat>0) {
                        double part=independent?s[2].overlap(k)*s[1].overlap(j)*s[0].overlap(i):mass;
                        m.hot+=part;
                        m.kelvin+=heat*part;
                        m.radiant+=source*part;
                    }
                    if (!flows.empty()) {
                        auto &flow=flows[slot];
                        if (!flow.set) { flow.first=velocity; flow.set=true; }
                        else flow.mixed|=flow.first!=velocity;
                    }
                    m.velocity+=velocity*mass;
                }
            }
    };
    if (independent) visitSupport(grid,frame,bounds,visits,integrate);
    else for (auto it=grid.cbeginValueOn();it;++it) {
        if (*it==0) continue;
        auto box=it.getBoundingBox();
        // A density tile may contain different temperatures and velocities.
        if (!it.isTileValue() || field.empty()) integrate(box,*it);
        else for (Coord c:box) integrate(CoordBBox(c,c),*it);
    }
    // Only the bundled importer requests this representation. Keep the
    // standalone response dense, and avoid index overhead on filled grids.
    // An index costs up to seven JSON bytes. Empty scalar fields cost two
    // each and a vector eight. Pack only when that saves space.
    size_t occupied=0,lightOnly=0;
    for (size_t i=0;i<cells;++i) {
        if (sum[i]) ++occupied;
        else if (independent && field[i].hot) { ++occupied; ++lightOnly; }
    }
    size_t stride=2+(thermal?2:0)+(storeRGB?8:0)+(frame.velocity?8:0);
    bool sparse=[options[@"sparse_transfer"] boolValue] && occupied*2<cells &&
                7*occupied+16<stride*(cells-occupied);
    auto offsets=sparse?[NSMutableArray arrayWithCapacity:occupied]:nil;
    auto values=[NSMutableArray arrayWithCapacity:sparse?occupied:cells];
    auto temperatures=[NSMutableArray array],radiance=[NSMutableArray array],vectors=[NSMutableArray array];
    float peak=0;
    double maxK=0,maxSpeed=0;
    for (size_t i=0;i<cells;++i) {
        if (sparse && sum[i]==0 && !(independent && field[i].hot)) continue;
        if (sparse) [offsets addObject:@(i)];
        float sample=float(sum[i]);
        require(sum[i]==0 || sample>0,"OpenVDB density underflows float precision");
        peak=std::max(peak,sample);
        [values addObject:@(sample)];
        if (field.empty()) continue;
        auto &m=field[i];
        if (thermal) {
            double k=m.hot?std::clamp(m.kelvin/m.hot,1000.,12000.):0;
            maxK=std::max(maxK,k);
            [temperatures addObject:@(float(k))];
            if (storeRGB) [radiance addObject:xyz(independent?m.radiant:(sum[i]?m.radiant/sum[i]:Vec3d(0)))];
        }
        if (frame.velocity) {
            auto v=sum[i]?m.velocity/sum[i]:Vec3d(0);
            if (independent && m.hot) {
                require(!flows[i].mixed,"Fit merges different velocities in an emitting cell. Use a smaller cache or omit velocity.");
                v=flows[i].first;
            }
            maxSpeed=std::max(maxSpeed,v.length());
            [vectors addObject:xyz(v)];
        }
    }
    NSMutableDictionary *result=[@{@"center":xyz(center),@"size":xyz(size),@"rotation":xyz(rotation),
        @"bounds":@[xyz(center-half),xyz(center+half)],@"reflected":@(flip),
        @"index_bounds":@[indices(bounds.min()),indices(bounds.max())],
        @"source_resolution":indices(n),@"resolution":indices(dst),@"reduced":@(n!=dst),
        @"active_voxels":@(grid.activeVoxelCount()),@"active_tiles":@(frame.tiles),
        @"peak":@(peak),@"values":values} mutableCopy];
    if (sparse) result[@"occupied"]=offsets;
    if (independent) result[@"light_only_cells"]=@(lightOnly);
    if (thermal) {
        result[@"temperatures"]=temperatures;
        if (storeRGB) result[@"radiance"]=radiance;
        if (frame.flame) result[@"peak_flame"]=@(peakFlame);
        result[@"peak_kelvin"]=@(maxK);
    }
    if (frame.velocity) {
        result[@"vectors"]=vectors;
        result[@"velocity_tag"]=tagged?@"staggered":@"centered";
        result[@"velocity_layout"]=staggered?@"staggered":@"centered";
        result[@"peak_speed"]=@(maxSpeed);
    }
    return result;
}

NSDictionary *readVolume(int argc,char **argv) {
    NSDictionary *options=@{};
    if (argc>6) {
        NSData *json=[NSData dataWithBytes:argv[6] length:strlen(argv[6])];
        options=[NSJSONSerialization JSONObjectWithData:json options:0 error:nullptr];
        require([options isKindOfClass:NSDictionary.class],"Invalid OpenVDB options");
    }
    NSString *selected=[NSString stringWithUTF8String:argv[2]];
    double scale=std::stod(argv[3]);
    bool zUp=std::string(argv[4])=="z",exact=std::string(argv[5])=="exact";
    bool independent=[options[@"weighting"] isEqual:@"independent"];
    require(!options[@"weighting"] || independent || [options[@"weighting"] isEqual:@"density"],"Unknown OpenVDB weighting");
    require(!independent || options[@"temperature_grid"] || options[@"flame_grid"],
            "Independent weighting requires a temperature or flame grid");
    bool normalized=[options[@"temperature_mode"] isEqual:@"normalized"];
    auto scalar=[](double v){ require(v>=0 && v<=16,"OpenVDB density must be finite and within 0 to 16"); };
    auto kelvin=[&](double v) {
        require(v==0 || (normalized?(v>0 && v<=1):(v>=1000 && v<=12000)),
                normalized?"Normalized temperatures must be in 0 to 1":"Expected zero or 1000 to 12000 K. Check the temperature mapping.");
    };
    auto velocity=[](auto v){
        for (int a=0;a<3;++a) require(std::isfinite(v[a]),"Nonfinite OpenVDB velocity");
    };
    Budget budget;
    auto mask=[](double v){require(v>=0 && v<=1,"Flame values must be finite and within 0 to 1");};
    // Check bounds on the actual trees instead of trusting file metadata.
    // A sequence preflight retains only the two scalar bounds per sample.
    auto channels=[&](io::File &file,Sample &f,Budget &limits,bool preflight) {
        auto load=[&](NSString *name,auto validate,CoordBBox &previous) -> GridBase::Ptr {
            if (!name) return {};
            auto field=file.readGrid(name.UTF8String);
            CoordBBox support;
            if (auto g=gridPtrCast<FloatGrid>(field)) limits.inspect(*g,validate,nullptr,&support);
            else limits.inspect(*gridPtrCast<DoubleGrid>(field),validate,nullptr,&support);
            if (preflight) {
                previous=support;
                if (!support.empty()) limits.bounds.expand(support);
            } else if (independent) require(previous==support,"OpenVDB active bounds changed during import");
            return field;
        };
        f.heat=load(options[@"temperature_grid"],kelvin,f.heatBounds);
        f.flame=load(options[@"flame_grid"],mask,f.flameBounds);
    };
    // Keep the same opened, privately staged inputs across passes.
    std::vector<std::unique_ptr<io::File>> inputs;
    std::vector<Sample> frames;
    NSMutableArray *available=nil;
    auto scalarNames=[NSMutableArray array],vectorNames=[NSMutableArray array];
    size_t count=1+std::max(0,argc-7);
    for (size_t i=0;i<count;++i) {
        auto &file=*inputs.emplace_back(std::make_unique<io::File>(argv[i?6+i:1]));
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
        if (!available) available=names;
        else for (NSString *name in [available copy]) if (![names containsObject:name]) [available removeObject:name];
        // Describe channel choices without reading unselected voxel trees.
        // An unsupported optional grid must not prevent a valid import.
        for (NSString *name in available) {
            bool scalarType=false,vectorType=false;
            try {
                auto meta=file.readGridMetadata(name.UTF8String);
                auto type=meta->getGridClass();
                bool ordinary=type==GRID_FOG_VOLUME || type==GRID_UNKNOWN;
                scalarType=ordinary && (meta->isType<FloatGrid>() || meta->isType<DoubleGrid>());
                vectorType=(ordinary || type==GRID_STAGGERED) && (meta->isType<Vec3SGrid>() || meta->isType<Vec3DGrid>());
            } catch (const openvdb::Exception &) {}
            if (!i && scalarType) [scalarNames addObject:name];
            if (!i && vectorType) [vectorNames addObject:name];
            if (!scalarType) [scalarNames removeObject:name];
            if (!vectorType) [vectorNames removeObject:name];
        }
        auto checkGrid=[&](NSString *name,bool vector) {
            if (![names containsObject:name]) throw std::runtime_error(
                std::string("Grid not found. Available grids: ")+[names componentsJoinedByString:@", "].UTF8String);
            auto meta=file.readGridMetadata(name.UTF8String);
            if (vector) require(meta->isType<Vec3SGrid>() || meta->isType<Vec3DGrid>(),"Choose a float or double XYZ velocity grid");
            else require(meta->isType<FloatGrid>() || meta->isType<DoubleGrid>(),"Choose a float or double scalar grid");
            auto type=meta->getGridClass();
            require(type==GRID_FOG_VOLUME || type==GRID_UNKNOWN || (vector && type==GRID_STAGGERED),
                    "Expected fog or unclassified grids. Only velocity can be staggered.");
            const auto &tr=meta->transform();
            require(tr.isLinear(),"Nonlinear OpenVDB transforms are unsupported");
            if (!frames.empty() && frames.front().density) {
                const auto &base=frames.front().density->transform();
                for (auto v:{Vec3d(0),Vec3d(1,0,0),Vec3d(0,1,0),Vec3d(0,0,1)})
                    require((base.indexToWorld(v)-tr.indexToWorld(v)).length()<=1e-10,
                            "All OpenVDB channels and frames need the same index transform");
            }
        };
        auto &f=frames.emplace_back();
        checkGrid(selected,false);
        f.density=file.readGrid(selected.UTF8String);
        if (auto g=gridPtrCast<FloatGrid>(f.density)) budget.inspect(*g,scalar,&f);
        else budget.inspect(*gridPtrCast<DoubleGrid>(f.density),scalar,&f);
        if (NSString *name=options[@"temperature_grid"]) checkGrid(name,false);
        if (NSString *name=options[@"flame_grid"]) checkGrid(name,false);
        if (NSString *name=options[@"velocity_grid"]) checkGrid(name,true);
        if (independent) {
            channels(file,f,budget,true);
            if (count>1) { f.heat.reset(); f.flame.reset(); }
        }
    }
    auto samples=[NSMutableArray array];
    bool nonzero=false;
    size_t visits=0;
    Budget replay;
    bool floatGrid=frames.front().density->isType<FloatGrid>();
    // Materialise auxiliary trees for one sample only. Cumulative
    // validation limits still apply to the entire sequence.
    for (size_t i=0;i<count;++i) @autoreleasepool {
        auto &f=frames[i];
        auto &file=*inputs[i];
        if (!independent) channels(file,f,budget,false);
        else if (count>1) channels(file,f,replay,false);
        if (NSString *name=options[@"velocity_grid"]) {
            f.velocity=file.readGrid(name.UTF8String);
            if (auto g=gridPtrCast<Vec3SGrid>(f.velocity)) budget.inspect(*g,velocity);
            else budget.inspect(*gridPtrCast<Vec3DGrid>(f.velocity),velocity);
        }
        if (!independent && (f.heat || f.flame || f.velocity)) {
            visits+=f.density->activeVoxelCount();
            require(visits<=16777216,"OpenVDB channel sampling exceeds 16777216 active voxels");
        }
        auto sample=[&](const auto &grid){ return convert(grid,f,budget.bounds,scale,zUp,exact,options,count,visits); };
        auto data=f.density->isType<FloatGrid>()?sample(*gridPtrCast<FloatGrid>(f.density))
                                                :sample(*gridPtrCast<DoubleGrid>(f.density));
        nonzero|=[data[@"peak"] doubleValue]>0 || [data[@"light_only_cells"] unsignedIntegerValue]>0;
        [samples addObject:data];
        f=Sample{};
        inputs[i].reset();
    }
    require(nonzero,independent?"OpenVDB contains neither smoke nor a light source":"OpenVDB density contains only zeroes");
    NSMutableDictionary *result=[samples.firstObject mutableCopy];
    result[@"grids"]=available;
    for (NSMutableArray *names in @[scalarNames,vectorNames])
        for (NSString *name in [names copy]) if (![available containsObject:name]) [names removeObject:name];
    result[@"scalar_grids"]=scalarNames;
    result[@"vector_grids"]=vectorNames;
    result[@"grid"]=selected;
    result[@"value_type"]=floatGrid?@"float":@"double";
    if (count>1) result[@"additional"]=[samples subarrayWithRange:NSMakeRange(1,count-1)];
    return result;
}
}

int main(int argc,char **argv) {
    if (argc<6 || argc>22) return 2;
    @autoreleasepool {
        try {
            rlimit cap{48*1024*1024,48*1024*1024};
            require(setrlimit(RLIMIT_FSIZE,&cap)==0,"Cannot set reader output limit");
            tbb::global_control limit(tbb::global_control::max_allowed_parallelism,4);
            openvdb::initialize();
            auto result=readVolume(argc,argv);
            NSData *data=[NSJSONSerialization dataWithJSONObject:result options:0 error:nullptr];
            require(data && data.length<=cap.rlim_cur && fwrite(data.bytes,1,data.length,stdout)==data.length,
                    "OpenVDB result exceeds the output budget");
        } catch (const std::exception &e) {
            fprintf(stderr,"%.500s",e.what());
            return 1;
        }
    }
}
