// SPDX-License-Identifier: Apache-2.0
// Isolate Ogawa and Imath in a short-lived reader. Only plain arrays leave it.
#import <Foundation/Foundation.h>
#include <Alembic/AbcCoreOgawa/All.h>
#include <Alembic/AbcGeom/All.h>
#include <sys/resource.h>
#include <filesystem>
#include <algorithm>
#include <cmath>
#include <set>

namespace A = Alembic::Abc;
namespace G = Alembic::AbcGeom;
using Mat = Imath::M44d;
using Vec = Imath::V3d;
using Index = Alembic::AbcCoreAbstract::index_t;

static void require(bool ok, const char *reason) {
    if (!ok) throw std::runtime_error(reason);
}
static NSArray *components(Vec v) {
    for (int i=0;i<3;i++) require(std::isfinite(v[i]),"Non-finite Alembic vector");
    return @[@(v.x),@(v.y),@(v.z)];
}
static double number(const char *s) {
    char *end=nullptr;
    double v=strtod(s,&end);
    require(s!=end && !*end && std::isfinite(v),"Invalid Alembic time or scale");
    return v;
}

struct Reader {
    double start=INFINITY,end=-INFINITY,t=0,scale;
    bool zUp,flat;
    int fps=0,denominator=1;
    std::set<double> times;
    size_t vectors=0,velocityCount=0,visits=0;
    double peakSpeed=0;
    // The cache remains in seconds until the final conversion. Preserve
    // fractional keys, snapping only roundoff at integer frame boundaries.
    double frame(double seconds) const {
        double value=1+(seconds-start)*fps/denominator;
        return fabs(value-round(value))<1e-8 ? round(value) : value;
    }
    struct Motion {
        Vec lo=Vec(INFINITY),hi=Vec(-INFINITY);
        NSMutableArray *positions=[NSMutableArray array],*normals=[NSMutableArray array],*poses=[NSMutableArray array];
    };
    std::vector<Motion> motion;
    NSMutableArray *base=nil;
    template<class Property> bool keyed(Property &prop) const {
        auto n=prop.getNumSamples();
        if (n<2) return false;
        return prop.getTimeSampling()->getNearIndex(t,n).second==t;
    }
    size_t nodes=0,vertices=0,triangles=0,hidden=0,omitted=0,attributes=0;
    NSMutableArray *meshes=[NSMutableArray array];
    NSMutableOrderedSet *notes=[NSMutableOrderedSet orderedSet];

    Vec axes(Vec v) const { return zUp?Vec(v.x,v.z,-v.y):v; }
    template<class Property> void range(Property prop) {
        if (!prop.valid()) return;
        auto count=prop.getNumSamples();
        require(count>0 && count<=1000000,"Invalid Alembic sample count");
        if (count==1) return;
        auto clock=prop.getTimeSampling();
        double lo=clock->getSampleTime(0),hi=clock->getSampleTime(count-1);
        require(std::isfinite(lo) && std::isfinite(hi) && lo<hi && lo>=-1e6 && hi<=1e6,
                "Invalid Alembic time range");
        start=std::min(start,lo);end=std::max(end,hi);
        if (fps) {
            double prior=-INFINITY;
            for (size_t i=0;i<count;i++) {
                double s=clock->getSampleTime(i);
                require(s>prior && s<=hi,"Invalid Alembic sample clock");
                prior=s;
                times.insert(s);
                require(times.size()<=512,"Alembic motion exceeds 512 sample times. Import a single pose.");
            }
        }
    }
    // Each property owns its clock. Clamp tracks shorter than the overall shot.
    struct Interval { Index a,b; double weight; };
    template<class Property> Interval bracket(Property prop) const {
        auto clock=prop.getTimeSampling();
        auto n=prop.getNumSamples();
        auto a=clock->getFloorIndex(t,n),b=clock->getCeilIndex(t,n);
        if (a.first==b.first) return {a.first,a.first,0};
        require(a.second<b.second && a.second<=t && t<=b.second,"Invalid sample interval");
        return {a.first,b.first,(t-a.second)/(b.second-a.second)};
    }
    Mat transform(G::IXformSchema &schema,const Mat &parent) {
        auto span=bracket(schema);
        auto x=schema.getValue(A::ISampleSelector(span.a));
        if (fps)
            require(x.getInheritsXforms()==schema.getValue(A::ISampleSelector(Index(0))).getInheritsXforms(),
                    "Animated transform inheritance is unsupported. Import a single pose.");
        Mat m=x.getMatrix();
        if (span.a!=span.b) {
            auto next=schema.getValue(A::ISampleSelector(span.b));
            Mat b=next.getMatrix();
            bool translation=next.getInheritsXforms()==x.getInheritsXforms();
            for(int i=0;i<3;++i) for(int j=0;j<3;++j)
                translation &= m[i][j]==b[i][j];
            if (translation) {
                for (int j=0;j<3;++j) m[3][j]+=(b[3][j]-m[3][j])*span.weight;
            } else if (!fps) [notes addObject:@"Changing rotation, scale or inheritance holds the previous transform between keys."];
        }
        if (x.getInheritsXforms()) m*=parent;
        for(int i=0;i<4;i++) for(int j=0;j<4;j++) require(std::isfinite(m[i][j]),"Invalid Alembic transform");
        require(m[0][3]==0 && m[1][3]==0 && m[2][3]==0 && m[3][3]==1 && m.determinant()!=0,
                "Expected a nonsingular affine transform");
        return m;
    }

    struct Corner { size_t face,offset,vertex; };
    template<class Param,class Encode> NSDictionary *attribute(Param property,
            const std::vector<Corner> &corners,size_t faces,size_t points,size_t indices,Encode encode) {
        auto sample=property.getIndexedValue(A::ISampleSelector(t));
        auto data=sample.getVals();
        auto ids=sample.getIndices();
        require(data && data->size() && data->size()<=750000,"Invalid Alembic attribute size");
        attributes+=data->size();
        require(attributes<=1500000,"Oversized Alembic attributes");
        auto scope=property.getScope();
        size_t count=scope==G::kConstantScope?1:scope==G::kUniformScope?faces:
            scope==G::kVertexScope || scope==G::kVaryingScope?points:
            scope==G::kFacevaryingScope?indices:0;
        require(count && (ids?ids->size():data->size())==count,"Invalid Alembic attribute scope");
        auto values=[NSMutableArray arrayWithCapacity:data->size()];
        auto order=[NSMutableArray arrayWithCapacity:corners.size()];
        for (size_t i=0;i<data->size();++i) [values addObject:encode((*data)[i])];
        for (auto c:corners) {
            size_t k=scope==G::kConstantScope?0:scope==G::kUniformScope?c.face:
                scope==G::kFacevaryingScope?c.offset:c.vertex;
            size_t index=ids?(*ids)[k]:k;
            require(index<data->size(),"Alembic attribute index out of bounds");
            [order addObject:@(index)];
        }
        if (!fps && property.getNumSamples()>1) [notes addObject:@"Animated normals and UVs use the nearest sample."];
        return @{@"values":values,@"indices":order};
    }

    // Imath uses row vectors. Change basis on both sides, scaling only
    // translation here because local vertex positions are already in metres.
    NSArray *pose(const Mat &world) const {
        auto axis=[&](int i){return axes(Vec(world[i][0],world[i][1],world[i][2]));};
        return @[components(axis(0)),components(zUp?axis(2):axis(1)),
                 components(zUp?-axis(1):axis(2)),components(axis(3)*scale)];
    }
    void mesh(G::IPolyMeshSchema &shape,NSString *name,const Mat &world,bool poseKey) {
        require(shape.getTopologyVariance()!=G::kHeterogenousTopology,"Changing Alembic topology requires a baked pose");
        auto positions=shape.getPositionsProperty();
        auto span=bracket(positions);
        auto sample=shape.getValue(A::ISampleSelector(t,A::ISampleSelector::kFloorIndex));
        auto a=positions.getValue(A::ISampleSelector(span.a));
        auto b=positions.getValue(A::ISampleSelector(span.b));
        auto counts=sample.getFaceCounts(),ids=sample.getFaceIndices();
        require(a && b && a->size() && a->size()<=300000-vertices && b->size()==a->size() &&
                counts && ids && counts->size() && counts->size()<=250000-triangles && ids->size()<=750000,
                "Invalid or oversized Alembic mesh");
        vertices+=a->size();
        size_t index=meshes.count;
        if (fps) {
            require(!base || (index<base.count && [base[index][@"name"] isEqual:name]),
                    "Changing Alembic visibility is unsupported. Import a single pose.");
            if (!base) motion.emplace_back();
            // Alembic supplies local distance units per second, independent
            // of the output rate. Never add velocity to sampled deformation.
            if (auto v=sample.getVelocities()) {
                require(v->size()==a->size(),"Alembic velocity count differs from vertex count");
                velocityCount+=v->size();
                for (size_t i=0;i<v->size();++i) {
                    double speed=Vec((*v)[i]).length()*scale;
                    require(std::isfinite(speed),"Invalid Alembic velocity");
                    peakSpeed=std::max(peakSpeed,speed);
                }
            }
        }
        auto points=[NSMutableArray arrayWithCapacity:a->size()];
        std::vector<Vec> positionsWorld;
        for (size_t i=0;i<a->size();++i) {
            Vec v((*a)[i]),next((*b)[i]);
            v+=(next-v)*span.weight;
            Vec p=axes(v*world)*scale;
            if (fps) for (int j=0;j<3;j++) {
                motion[index].lo[j]=std::min(motion[index].lo[j],p[j]);
                motion[index].hi[j]=std::max(motion[index].hi[j],p[j]);
            }
            [points addObject:components(fps ? axes(v)*scale : p)];
            positionsWorld.push_back(p);
        }
        std::vector<Corner> corners;
        auto order=[NSMutableArray array];
        size_t offset=0;
        bool flip=world.determinant()>0;
        for(size_t face=0;face<counts->size();++face) {
            int n=(*counts)[face];
            require((n==3 || n==4) && offset+n<=ids->size(),"Use triangle or convex quad Alembic meshes");
            require((triangles+=n-2)<=250000,"Alembic exceeds 250,000 triangles");
            Corner polygon[4];
            for(int j=0;j<n;++j) {
                auto k=offset+j;
                auto id=(*ids)[k];
                require(id>=0 && size_t(id)<a->size(),"Alembic vertex index out of bounds");
                polygon[j]={face,k,size_t(id)};
            }
            auto at=[&](int j){return positionsWorld[polygon[j%n].vertex];};
            Vec cross=(at(1)-at(0)).cross(at(2)-at(0));
            for(int j=0;j<n;j++)
                require(cross.dot((at(j+1)-at(j)).cross(at(j+2)-at(j)))>0,
                        "Degenerate or concave Alembic face");
            for(int j=1;j<n-1;++j) for(int index:{0,flip?j+1:j,flip?j:j+1}) {
                auto corner=polygon[index];
                [order addObject:@(corner.vertex)];
                corners.push_back(corner);
            }
            offset+=n;
        }
        require(offset==ids->size(),"Inconsistent Alembic face sizes");
        NSMutableDictionary *row=[@{@"vertices":points,@"indices":order} mutableCopy];
        auto normals=shape.getNormalsParam();
        if (!flat && normals.valid()) {
            auto normalMatrix=fps?Mat():world.inverse().transposed();
            row[@"normals"]=attribute(normals,corners,counts->size(),a->size(),ids->size(),[&](auto n){
                Vec mapped;
                normalMatrix.multDirMatrix(Vec(n),mapped);
                require(mapped.length2()>0,"Invalid Alembic normal. Try Flat normals.");
                return components(axes(mapped.normalized()));
            });
        }
        auto uv=shape.getUVsParam();
        if (uv.valid()) {
            NSMutableDictionary *set=[attribute(uv,corners,counts->size(),a->size(),ids->size(),[](auto v){
                require(std::isfinite(v.x) && std::isfinite(v.y),"Non-finite Alembic UV");
                return @[@(v.x),@(v.y)];
            }) mutableCopy];
            set[@"name"]=@"st";row[@"uv_sets"]=@[set];
        }
        NSMutableDictionary *item=[@{@"name":name,@"mesh":row} mutableCopy];
        if (fps) {
            item[@"transform"]=pose(world);
            auto &track=motion[index];
            if (base) {
                NSDictionary *first=base[index][@"mesh"];
                require([first[@"vertices"] count]==points.count && [first[@"indices"] isEqual:order],
                        "Changing Alembic topology or handedness. Import a single pose.");
                require(!uv.valid() || [first[@"uv_sets"] isEqual:row[@"uv_sets"]],
                        "Changing Alembic UVs are unsupported. Import a single pose.");
                if (row[@"normals"])
                    require([first[@"normals"][@"indices"] isEqual:row[@"normals"][@"indices"]] &&
                            [first[@"normals"][@"values"] count]==[row[@"normals"][@"values"] count],
                            "Changing normal layout. Choose Flat normals.");
            }
            auto append=[&](NSMutableArray *keys,NSArray *value){
                vectors+=value.count;
                require(vectors<=1000000,"Alembic motion exceeds one million keyed vectors. Import a single pose.");
                [keys addObject:@{@"time":@(frame(t)),@"value":value}];
            };
            if (keyed(positions)) append(track.positions,points);
            if (row[@"normals"] && keyed(normals)) append(track.normals,row[@"normals"][@"values"]);
            if (poseKey) append(track.poses,item[@"transform"]);
        }
        [meshes addObject:item];
    }

    // An animated chain must share a clock. Never bake a held rotation
    // just because an unrelated mesh or normal property has an extra key.
    using Clock=std::vector<double>;
    void visit(A::IObject parent,Mat world,int depth,bool scan,const Clock &inherited={}) {
        require(depth<=64 && parent.getNumChildren()<=16384,"Alembic hierarchy limit");
        for (size_t i=0;i<parent.getNumChildren();i++) {
            require(++nodes<=16384,"Too many Alembic objects");
            auto object=parent.getChild(i);
            auto header=object.getHeader();
            Mat local=world;
            Clock varying;
            const Clock *clock=&inherited;
            if (scan) range(G::GetVisibilityProperty(object));
            else if(G::IsAncestorInvisible(object,A::ISampleSelector(t,A::ISampleSelector::kFloorIndex))) {
                ++hidden; continue;
            }
            if (G::IXform::matches(header)) {
                G::IXform x(object,A::kWrapExisting);
                // Identity grouping nodes need not carry sampled operations.
                if (!x.getSchema().getNumSamples()) { visit(object,local,depth+1,scan,inherited); continue; }
                if (scan) range(x.getSchema());
                else {
                    auto &schema=x.getSchema();
                    local=transform(schema,world);
                    if (fps && !schema.isConstant()) {
                        auto sampling=schema.getTimeSampling();
                        for (size_t k=0;k<schema.getNumSamples();++k) varying.push_back(sampling->getSampleTime(k));
                        require(inherited.empty() || varying==inherited,
                                "Animated parent and child transforms need matching sample times.");
                        clock=&varying;
                    }
                }
            } else if (G::IPolyMesh::matches(header)) {
                G::IPolyMesh node(object,A::kWrapExisting);
                auto &shape=node.getSchema();
                if (scan) {
                    range(shape.getPositionsProperty());
                    range(shape.getNormalsParam());
                    range(shape.getUVsParam());
                } else {
                    NSString *label=[NSString stringWithUTF8String:object.getFullName().c_str()];
                    require(label && label.length<=2048,"Invalid Alembic object path");
                    mesh(shape,label,world,std::binary_search(clock->begin(),clock->end(),t));
                }
            } else if (!scan) ++omitted;
            visit(object,local,depth+1,scan,*clock);
        }
    }
    NSDictionary *read(const char *path,const char *time) {
        require(std::filesystem::is_regular_file(path) && std::filesystem::file_size(path)<=32*1024*1024,
                "Expected an Ogawa file up to 32 MiB");
        A::IArchive cache(Alembic::AbcCoreOgawa::ReadArchive(),path);
        visit(cache.getTop(),Mat(),0,true);
        if (!std::isfinite(start)) start=end=0;
        t=std::string(time)=="first"?start:number(time);
        require(t>=start-1e-7 && t<=end+1e-7,"Time is outside the Alembic sample range");
        t=std::clamp(t,start,end);
        double selected=t;
        if (fps) {
            require(times.size()>=2,"No animated samples. Choose a single pose.");
            require(frame(end)<=1000000,"Alembic animation exceeds the frame limit");
        } else times.insert(t);
        for (double seconds:times) { @autoreleasepool {
            t=seconds;
            nodes=vertices=triangles=hidden=omitted=attributes=0;
            meshes=[NSMutableArray array];
            visit(cache.getTop(),Mat(),0,false);
            require(!base || meshes.count==base.count,"Changing Alembic visibility. Import a single pose.");
            require(meshes.count>0,"No visible Alembic polygon meshes at this time");
            require((visits+=nodes)<=262144,"Alembic hierarchy exceeds the animation budget");
            if (!base) base=meshes;
        }}
        t=selected;
        if (omitted) [notes addObject:@"Non-mesh objects are skipped, including cameras, curves and particles."];
        if (hidden) [notes addObject:@"Hidden Alembic objects are skipped."];
        NSMutableDictionary *result=[@{@"items":base,@"seconds":@(t),@"start":@(start),@"end":@(end),
                                      @"skipped":@(omitted),@"hidden":@(hidden)} mutableCopy];
        if (fps) {
            NSMutableArray *tracks=[NSMutableArray array];
            for (size_t i=0;i<motion.size();i++) {
                auto &m=motion[i];
                NSMutableDictionary *item=base[i];
                item[@"bounds"]=@[components(m.lo),components(m.hi)];
                auto emit=[&](NSString *path,NSArray *keys){
                    for (NSDictionary *key in keys) if (![key[@"value"] isEqual:keys[0][@"value"]]) {
                        [tracks addObject:@{@"path":path,@"keys":keys}];
                        return;
                    }
                };
                emit([NSString stringWithFormat:@"/meshes/%zu/vertices",i],m.positions);
                emit([NSString stringWithFormat:@"/meshes/%zu/normals/values",i],m.normals);
                emit([NSString stringWithFormat:@"/instances/%zu/transform",i],m.poses);
            }
            require(tracks.count,"No changing polygon poses. Choose a single pose.");
            if (velocityCount) [notes addObject:@"Velocities are reported in local metres per second. Only sample keys drive motion."];
            if (frame(end)!=ceil(frame(end))) [notes addObject:@"The final fractional sample holds to the next whole frame."];
            NSArray *rate=@[@(fps),@(denominator)];
            result[@"animation"]=@{@"start":@1,@"end":@(int(ceil(frame(end)))),@"frame":@(frame(t)),
                                  @"fps":rate,@"tracks":tracks};
            result[@"motion"]=@{@"sample_times":@(times.size()),@"tracks":@(tracks.count),@"fps":rate,
                               @"last_sample_frame":@(frame(end)),@"frame":@(frame(t)),
                               @"peak_local_speed_m_s":velocityCount?@(peakSpeed):NSNull.null};
        }
        result[@"warnings"]=notes.array;
        return result;
    }
};

int main(int argc,char **argv) {
    @autoreleasepool {
        try {
            require(argc==8 || argc==6,"Expected cache, seconds, scale, up axis, normal policy and optional rate");
            struct rlimit cpu={20,22},file={64*1024*1024,64*1024*1024};
            require(!setrlimit(RLIMIT_CPU,&cpu) && !setrlimit(RLIMIT_FSIZE,&file),"Cannot limit Alembic worker");
            Reader reader;
            reader.scale=number(argv[3]);
            reader.zUp=std::string(argv[4])=="z";
            reader.flat=std::string(argv[5])=="flat";
            if (argc==8) {
                double n=number(argv[6]),d=number(argv[7]);
                require(n>=0 && n<=60000 && d>=1 && d<=1001 && floor(n)==n && floor(d)==d,"Invalid frame rate");
                reader.fps=int(n);reader.denominator=int(d);
            }
            auto doc=reader.read(argv[1],argv[2]);
            NSData *data=[NSJSONSerialization dataWithJSONObject:doc options:0 error:nullptr];
            require(data && data.length<=file.rlim_cur && fwrite(data.bytes,1,data.length,stdout)==data.length,
                    "Alembic conversion exceeds 64 MiB");
            return 0;
        } catch (const std::exception &e) {
            fprintf(stderr,"Cannot read Alembic Ogawa. %.400s\n",e.what());
            return 1;
        }
    }
}
