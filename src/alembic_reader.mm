// SPDX-License-Identifier: Apache-2.0
// Isolate Ogawa and Imath in a short-lived reader. Only plain arrays leave it.
#import <Foundation/Foundation.h>
#include <Alembic/AbcCoreOgawa/All.h>
#include <Alembic/AbcGeom/All.h>
#include <sys/resource.h>
#include <filesystem>
#include <algorithm>
#include <cmath>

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
        Mat m=x.getMatrix();
        if (span.a!=span.b) {
            auto next=schema.getValue(A::ISampleSelector(span.b));
            Mat b=next.getMatrix();
            bool translation=next.getInheritsXforms()==x.getInheritsXforms();
            for(int i=0;i<3;++i) for(int j=0;j<3;++j)
                translation &= m[i][j]==b[i][j];
            if (translation) {
                for (int j=0;j<3;++j) m[3][j]+=(b[3][j]-m[3][j])*span.weight;
            } else [notes addObject:@"Changing rotation, scale or inheritance holds the previous transform between keys."];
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
        if (property.getNumSamples()>1) [notes addObject:@"Animated normals and UVs use the nearest sample."];
        return @{@"values":values,@"indices":order};
    }

    void mesh(G::IPolyMeshSchema &shape,NSString *name,const Mat &world) {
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
        auto points=[NSMutableArray arrayWithCapacity:a->size()];
        std::vector<Vec> positionsWorld;
        for (size_t i=0;i<a->size();++i) {
            Vec v((*a)[i]),next((*b)[i]);
            v+=(next-v)*span.weight;
            Vec p=axes(v*world)*scale;
            [points addObject:components(p)];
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
            auto normalMatrix=world.inverse().transposed();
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
        [meshes addObject:@{@"name":name,@"mesh":row}];
    }

    void visit(A::IObject parent,Mat world,int depth,bool scan) {
        require(depth<=64 && parent.getNumChildren()<=16384,"Alembic hierarchy limit");
        for (size_t i=0;i<parent.getNumChildren();i++) {
            require(++nodes<=16384,"Too many Alembic objects");
            auto object=parent.getChild(i);
            auto header=object.getHeader();
            Mat local=world;
            if (scan) range(G::GetVisibilityProperty(object));
            else if(G::IsAncestorInvisible(object,A::ISampleSelector(t,A::ISampleSelector::kFloorIndex))) {
                ++hidden; continue;
            }
            if (G::IXform::matches(header)) {
                G::IXform x(object,A::kWrapExisting);
                // Identity grouping nodes need not carry sampled operations.
                if (!x.getSchema().getNumSamples()) { visit(object,local,depth+1,scan); continue; }
                if (scan) range(x.getSchema());
                else local=transform(x.getSchema(),world);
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
                    mesh(shape,label,world);
                }
            } else if (!scan) ++omitted;
            visit(object,local,depth+1,scan);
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
        nodes=0;
        visit(cache.getTop(),Mat(),0,false);
        require(meshes.count>0,"No visible Alembic polygon meshes at this time");
        if (omitted) [notes addObject:@"Non-mesh objects are skipped, including cameras, curves and particles."];
        if (hidden) [notes addObject:@"Hidden Alembic objects are skipped."];
        return @{@"items":meshes,@"seconds":@(t),@"start":@(start),@"end":@(end),
                 @"skipped":@(omitted),@"hidden":@(hidden),@"warnings":notes.array};
    }
};

int main(int argc,char **argv) {
    @autoreleasepool {
        try {
            require(argc==6,"Expected cache, seconds, scale, up axis and normal policy");
            struct rlimit cpu={20,22},file={64*1024*1024,64*1024*1024};
            require(!setrlimit(RLIMIT_CPU,&cpu) && !setrlimit(RLIMIT_FSIZE,&file),"Cannot limit Alembic worker");
            Reader reader;
            reader.scale=number(argv[3]);
            reader.zUp=std::string(argv[4])=="z";
            reader.flat=std::string(argv[5])=="flat";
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
