// Mote v1 interchange. Decode to plain scene data before constructing a device.
#import <Foundation/Foundation.h>
#include "scene.h"
#include "controls.h"
#include "animation.h"
#include <array>
#include <filesystem>
#include "packed_arrays.h"

namespace mote {
namespace {
NSArray *array(id value,NSUInteger count=0) {
    check([value isKindOfClass:[NSArray class]] && (!count || [value count]==count),"Invalid array or vector length");
    return value;
}
NSDictionary *object(id value,NSString *section) {
    check([value isKindOfClass:[NSDictionary class]],"Expected JSON object");
    NSDictionary *spec=controls()[@"snapshot"];
    for (NSString *key in [section componentsSeparatedByString:@"."]) {
        spec=spec[@"properties"][key];
        if (spec[@"items"]) spec=spec[@"items"];
    }
    check(spec[@"properties"]!=nil,"Missing snapshot schema");
    for (NSString *key in value) {
        if (!spec[@"properties"][key]) throw std::runtime_error(std::string("Unknown field ")+key.UTF8String);
    }
    for (NSString *key in spec[@"required"]) {
        if (!value[key]) throw std::runtime_error(std::string("Missing field ")+key.UTF8String);
    }
    return value;
}
// Keep display metadata with authored records, outside renderer data and IDs.
NSDictionary *namedItem(id value,NSString *section) {
    auto item=object(value,section);
    if (!item[@"label"] && !item[@"group"]) return item;
    auto checkName=[](NSString *s,NSUInteger limit) {
        check([s isKindOfClass:NSString.class] && s.length && s.length<=limit &&
              [s rangeOfCharacterFromSet:NSCharacterSet.controlCharacterSet].location==NSNotFound &&
              [s isEqualToString:[s stringByTrimmingCharactersInSet:NSCharacterSet.whitespaceAndNewlineCharacterSet]],
              "Invalid display name or group component");
    };
    if (NSString *label=item[@"label"]) checkName(label,128);
    if (NSString *group=item[@"group"]) {
        checkName(group,256);
        NSArray *parts=[group componentsSeparatedByString:@"/"];
        check(parts.count<=8,"At most eight nested outline groups");
        for (NSString *part in parts) checkName(part,64);
    }
    return item;
}
double scalar(id value) {
    check([value isKindOfClass:[NSNumber class]] &&
          CFGetTypeID((__bridge CFTypeRef)value)!=CFBooleanGetTypeID(),"Expected number");
    double n=[value doubleValue];
    check(std::isfinite(n) && std::abs(n)<=FLT_MAX,"Number outside float range");
    return n;
}
uint indexValue(id value) {
    double n=scalar(value);
    check(n>=0 && n<=UINT_MAX && n==std::floor(n),"Expected unsigned integer");
    return uint(n);
}
float3 vector3(id value) {
    NSArray *a=array(value,3);
    return vec(scalar(a[0]),scalar(a[1]),scalar(a[2]));
}
void readFogBoundary(const Medium &medium,NSDictionary *m,FogHull &hull,uint &mirrorIndex,
                     interiors::Body *placed) {
    check(medium.bounded && !m[@"density"],"Convex fog requires a local box without a density grid");
    auto b=object(m[@"boundary"],@"medium.boundary");
    NSArray *positions=array(b[@"vertices"]),*corners=array(b[@"indices"]);
    check(positions.count>=4 && positions.count<=2+FogFaceLimit/2 && corners.count>=12 &&
          corners.count<=3*FogFaceLimit && corners.count%3==0,"Expected 4 to 64 fog triangles");
    std::vector<float3> vertices;
    for (id v in positions) {
        for (id channel in array(v,3)) {
            double x=scalar(channel);
            check(x>=0 && x<=1,"Fog vertex outside unit box");
        }
        vertices.push_back(vector3(v)-.5f);
    }
    std::vector<uint> indices;
    for (id index in corners) indices.push_back(indexValue(index));
    NSArray *axes=controls()[@"snapshot"][@"properties"][@"medium"][@"properties"][@"boundary"][@"properties"][@"mirror"][@"enum"];
    auto mirror=[axes indexOfObject:b[@"mirror"] ?: axes.firstObject];
    check(mirror!=NSNotFound,"Invalid fog mirror axis");
    mirrorIndex=uint(mirror);
    hull=interiors::fogBoundary(medium,vector3(m[@"center"]),vector3(m[@"size"]),mirrorIndex,vertices,indices,placed);
}
void readTemperature(DensityField &s,Medium &m,id value) {
    check(m.bounded,"Temperature requires a local box");
    auto spec=object(value,@"medium.temperature");
    auto &heat=s.temperature;
    heat.manual=m.emission;
    id weighting=spec[@"weighting"] ?: @"density";
    heat.independent=[weighting isEqual:@"independent"];
    check(heat.independent || [weighting isEqual:@"density"],"Expected density or independent thermal weighting");
    auto kelvin=[](id k) {
        double n=scalar(k);
        check(n>=1000 && n<=12000,"Expected temperature from 1000 to 12000 K");
        return float(n);
    };
    double scale=scalar(spec[@"strength"] ?: @0.25);
    check(scale>=0 && scale<=256,"Expected thermal strength from 0 to 256");
    heat.strength=float(scale);
    if (spec[@"colour_ramp"]) {
        NSArray *stops=array(spec[@"colour_ramp"]);
        check(stops.count>=2 && stops.count<=16,"Expected 2 to 16 fire colour stops");
        for (id row in stops) {
            auto stop=object(row,@"medium.temperature.colour_ramp");
            float k=kelvin(stop[@"kelvin"]);
            check(heat.ramp.empty() || heat.ramp.back().kelvin<k,"Fire colour stops must increase in kelvin");
            auto rgb=shot::xyz(stop[@"rgb"],0,1e6);
            heat.ramp.push_back({k,vec(rgb.x,rgb.y,rgb.z)});
        }
    }
    if (spec[@"radiance"]) {
        check(heat.ramp.empty(),"Baked radiance cannot be recoloured from averaged temperatures");
        heat.baked=true;
        check(spec[@"values"]!=nil,"Mixed radiance requires temperature values");
        for (id v in array(spec[@"radiance"],s.density.size())) {
            auto rgb=shot::xyz(v,0,1e6);
            heat.radiance.push_back(vec(rgb.x,rgb.y,rgb.z));
        }
    }
    if (spec[@"values"]) {
        check(!spec[@"kelvin"] && !spec[@"base_kelvin"] && !spec[@"density_range"] && m.nx,
              "Temperature values require density and cannot use uniform or density temperature controls");
        heat.values.reserve(s.density.size());
        for (id k in array(spec[@"values"],s.density.size()))
            heat.values.push_back(scalar(k)==0 ? 0 : kelvin(k));
    } else {
        heat.kelvin=kelvin(spec[@"kelvin"] ?: @2200);
        if (spec[@"base_kelvin"]) {
            check(m.nx,"Temperature ramp needs density");
            heat.base=kelvin(spec[@"base_kelvin"]);
            auto range=array(spec[@"density_range"] ?: @[@0,@1],2);
            double low=scalar(range[0]),high=scalar(range[1]);
            check(low>=0 && high<=256 && float(low)<float(high),"Expected increasing density range within 0 to 256");
            heat.low=float(low);
            heat.high=float(high);
        } else check(!spec[@"density_range"],"density_range requires base_kelvin");
    }
    if (!heat.strength) return;
    // A spatially constant independent source also needs an ordered
    // walk when extinction varies. Without a grid the density is one.
    if (heat.independent && m.nx) m.hotCells=2;
    else if (heat.base || !heat.values.empty()) m.hotCells=1;
    else m.emission+=heat.source(heat.kelvin);
}
// Bake deterministic dimensionless multipliers once per snapshot. Transport
// sees the same flat field for presets and artist-authored data.
void readDensity(DensityField &s,Medium &m,id value) {
    check(m.bounded,"Density needs a local fog box");
    auto d=object(value,@"medium.density");
    NSString *storage=d[@"storage"] ?: @"auto";
    check([storage isKindOfClass:NSString.class] && [@[@"auto",@"dense",@"sparse"] containsObject:storage],
          "Expected auto, dense or sparse density storage");
    s.densityStorage=storage.UTF8String;
    NSString *profile=d[@"profile"];
    check([profile isKindOfClass:NSString.class] &&
          [@[@"bank",@"billows",@"wisps",@"custom"] containsObject:profile],"Unknown fog density profile");
    double scale=scalar(d[@"scale"] ?: @1);
    check(scale>=0 && scale<=16,"Density scale outside 0 to 16");
    s.densityProfile=profile.UTF8String;
    s.densityScale=float(scale);
    if ([profile isEqual:@"custom"]) {
        NSArray *shape=array(d[@"resolution"],3);
        m.nx=indexValue(shape[0]); m.ny=indexValue(shape[1]); m.nz=indexValue(shape[2]);
        check(m.nx && m.ny && m.nz && m.nx<=64 && m.ny<=64 && m.nz<=64,"Invalid density resolution");
        for (id sample in array(d[@"values"],m.nx*m.ny*m.nz)) {
            double rho=scalar(sample);
            check(rho>=0 && rho<=16,"Cell density outside 0 to 16");
            s.density.push_back(float(rho)*s.densityScale);
        }
        return;
    }
    check(!d[@"resolution"] && !d[@"values"],"Only custom density accepts explicit cells");
    bool bank=[profile isEqual:@"bank"];
    bool wisps=[profile isEqual:@"wisps"];
    m.nx=bank?1:64; m.ny=bank?64:48; m.nz=bank?1:24;
    if (wisps) m.ny=m.nz=64;
    s.density.reserve(m.nx*m.ny*m.nz);
    for (uint z=0;z<m.nz;z++) for (uint y=0;y<m.ny;y++) for (uint x=0;x<m.nx;x++) {
        float u=(x+.5f)/m.nx,v=(y+.5f)/m.ny,w=(z+.5f)/m.nz;
        float rho=3*(1-v)*(1-v);
        if (wisps) {
            // Three compact, undulating ribbons. Softly taper to exact vacuum.
            rho=0;
            for (int i=0;i<3;++i) {
                float phase=6*u+2*i;
                float y0=.21f+.13f*i+.082f*std::sin(phase)+.026f*std::sin(2.5f*phase);
                float z0=.21f+.27f*i+.11f*std::cos(phase);
                float dy=(v-y0)/.066f,dz=(w-z0)/.124f;
                float r=std::max(0.f,1-dy*dy-dz*dz);
                rho+=(9+4*std::cos(phase*1.7f))*r*r;
            }
        } else if (!bank) {
            auto lobe=[&](float cx,float cy,float cz,float rx,float ry,float rz) {
                float a=(u-cx)/rx,b=(v-cy)/ry,c=(w-cz)/rz;
                float r=std::max(0.f,1-a*a-b*b-c*c);
                return r*r;
            };
            rho=4*lobe(.26f,.34f,.5f,.4f,.45f,.66f)
               +3*lobe(.44f,.54f,.32f,.24f,.41f,.5f)
               +5*lobe(.77f,.24f,.55f,.35f,.36f,.72f)
               +3*lobe(.9f,.5f,.7f,.26f,.41f,.47f);
        }
        s.density.push_back(rho*s.densityScale);
    }
}
std::string attributeName(id value) {
    check([value isKindOfClass:[NSString class]] && [value length]>0,"Expected UV name");
    std::string text=[value UTF8String];
    check(text.size()==[value lengthOfBytesUsingEncoding:NSUTF8StringEncoding] && text.size()<=128,"Invalid UV name");
    return text;
}
// Packed v1 arrays expand into the same vectors as JSON arrays. Bound the
// aggregate expansion before allocating, even for a tiny compressed stream.
struct MeshReader {
    size_t remaining=512ull*1024*1024;
    template<class T> std::vector<T> unpack(NSDictionary *d,unsigned width,bool tile=false) {
        uint n=indexValue(d[@"count"]);
        id encoded=d[@"zlib"];
        id delta=d[@"delta"];
        check(!delta || (width==1 && CFGetTypeID((__bridge CFTypeRef)delta)==CFBooleanGetTypeID()),"Invalid index encoding");
        // Charge the expanded float32 size even for byte and half textures.
        size_t stride=sizeof(float)*width;
        check(d.count==2u+bool(delta)+bool(tile && d[@"encoding"]) && n && n<=remaining/stride && [encoded isKindOfClass:NSString.class],
              "Invalid or oversized packed mesh");
        std::vector<T> raw(size_t(n)*width);
        uLongf bytes=raw.size()*sizeof(T);
        remaining-=size_t(n)*stride;
        NSData *data=[[NSData alloc] initWithBase64EncodedString:encoded options:0];
        uLong used=data.length;
        check(data && uncompress2(reinterpret_cast<Bytef *>(raw.data()),&bytes,
              static_cast<const Bytef *>(data.bytes),&used)==Z_OK &&
              bytes==raw.size()*sizeof(T) && used==data.length,"Bad compressed mesh stream");
        return raw;
    }
    std::vector<uint> indices(id values) {
        if ([values isKindOfClass:NSDictionary.class]) {
            auto ix=unpack<uint>(values,1);
            if ([values[@"delta"] boolValue])
                for (size_t j=1;j<ix.size();++j) ix[j]+=ix[j-1];
            return ix;
        }
        std::vector<uint> ix;
        for (id x in array(values)) ix.push_back(indexValue(x));
        return ix;
    }
    std::vector<float3> vectors(id values,unsigned width) {
        std::vector<float3> v;
        if ([values isKindOfClass:NSDictionary.class]) {
            auto flat=unpack<float>(values,width);
            v.reserve(flat.size()/width);
            for (size_t i=0;i<flat.size();i+=width)
                v.push_back(vec(flat[i],flat[i+1],width==3?flat[i+2]:0));
        } else for (id x in array(values)) {
            if (width==3) v.push_back(vector3(x));
            else {
                auto xy=array(x,2);
                v.push_back(vec(scalar(xy[0]),scalar(xy[1]),0));
            }
        }
        return v;
    }
    std::vector<float3> pixels(id value,size_t count) {
        if (![value isKindOfClass:NSDictionary.class]) return vectors(array(value,count),3);
        NSDictionary *d=value;
        check(indexValue(d[@"count"])==count,"Texture texel count");
        NSString *encoding=d[@"encoding"];
        if (!encoding) return vectors(value,3);
        check([encoding isKindOfClass:NSString.class],"Expected a texture encoding");
        std::vector<float3> out;
        if ([encoding isEqual:@"rgb8"]) {
            auto bytes=unpack<uint8_t>(d,3,true);
            out.reserve(count);
            for (size_t i=0;i<bytes.size();i+=3)
                out.push_back(vec(bytes[i]/255.f,bytes[i+1]/255.f,bytes[i+2]/255.f));
        } else if ([encoding isEqual:@"rgb16f"]) {
            auto half=unpack<_Float16>(d,3,true);
            out.reserve(count);
            for (size_t i=0;i<half.size();i+=3) out.push_back(vec(half[i],half[i+1],half[i+2]));
        } else check(false,"Unsupported texture encoding");
        return out;
    }
    Primvar primvar(NSDictionary *d,bool normal) {
        auto p=Primvar{vectors(d[@"values"],normal?3:2),indices(d[@"indices"])};
        check(!p.values.empty(),"Missing attribute values");
        return p;
    }
};
#ifdef MOTE_PBR
#include "graph_reader.h"
#endif
void readTextures(Snapshot &s,id textures,MeshReader &reader) {
    if (!textures) return;
    check(array(textures).count>0,"Empty texture list");
    NSDictionary *spec=controls()[@"snapshot"][@"properties"][@"textures"][@"items"][@"properties"];
    for (id item in textures) {
        auto d=object(item,@"textures");
        auto choice=[&](NSString *key) {
            NSArray *values=spec[key][@"enum"];
            NSUInteger pos=[values indexOfObject:(d[key] ?: spec[key][@"default"])];
            check(pos!=NSNotFound,"Unknown texture option");
            return uint(pos);
        };
        TextureInfo tex{};
        tex.width=indexValue(d[@"width"]); tex.height=indexValue(d[@"height"]);
        constexpr uint filters[]={Trilinear,Bilinear,Nearest,Anisotropic2,Anisotropic4,Anisotropic8,Anisotropic16};
        tex.role=choice(@"space"); tex.filter=filters[choice(@"filter")]; tex.address=choice(@"wrap");
        tex.bias=scalar(d[@"bias"] ?: @0);
        if (d[@"missing"]) tex.missing=vector3(d[@"missing"]);
        std::vector<Tile> tiles;
        for (id input in array(d[@"tiles"])) {
            auto tile=object(input,@"textures.tiles");
            Tile t{indexValue(tile[@"number"]),{}};
            t.pixels=reader.pixels(tile[@"pixels"],size_t(tex.width)*tex.height);
            tiles.push_back(std::move(t));
        }
        s.surfaces.atlas.add(tex,std::move(tiles));
    }
}
}
void shot::WaveTrack::compile(NSDictionary *spec,NSDictionary *scene,int first) {
    fields(spec,@[@"mesh",@"period",@"terms"],@[@"scale",@"reverse"]);
    start=first;
    mesh=integer(spec[@"mesh"],0,1000000);
    period=integer(spec[@"period"],1,1000000);
    scale=real(spec[@"scale"] ?: @1,0,10);
    id flag=spec[@"reverse"] ?: @NO;
    check(CFGetTypeID((__bridge CFTypeRef)flag)==CFBooleanGetTypeID(),"Expected a boolean wave direction");
    reverse=[flag boolValue];
    NSArray *bands=array(spec[@"terms"]);
    check(bands.count>=1 && bands.count<=8,"Use one to eight wave terms");
    for (NSDictionary *row in bands) {
        fields(row,@[@"kx",@"kz",@"amplitude",@"cycles"],@[@"phase"]);
        Term t={real(row[@"kx"],-1000,1000),real(row[@"kz"],-1000,1000),
                real(row[@"amplitude"],0,10),real(row[@"phase"] ?: @0,-1000,1000),
                integer(row[@"cycles"],-1024,1024)};
        check(t.kx || t.kz,"A wave needs a nonzero spatial frequency");
        terms.push_back(t);
    }
    NSArray *meshes=array(scene[@"meshes"]);
    check(mesh<meshes.count,"Unknown wave mesh");
    NSDictionary *m=object(meshes[mesh],@"meshes");
    check(m[@"vertices"] && m[@"indices"] && !m[@"normals"] && !m[@"refinement"] &&
          !m[@"primitive"] && !m[@"strands"] && !m[@"vessel"],
          "Waves need a flat XZ triangle mesh without authored normals or refinement");
    auto count=[](id values) -> size_t {
        if ([values isKindOfClass:NSDictionary.class]) return indexValue(values[@"count"]);
        return array(values).count;
    };
    check(count(m[@"vertices"])<=262144 && count(m[@"indices"])<=1572864,
          "Wave mesh limit is 262144 vertices and 524288 triangles");
    MeshReader reader;
    auto v=reader.vectors(m[@"vertices"],3);
    auto ix=reader.indices(m[@"indices"]);
    check(!v.empty() && !ix.empty() && ix.size()%3==0,"Invalid wave mesh");
    level=v.front().y;
    for (auto p:v) check(finite3(p) && p.y==level && simd_reduce_max(simd_abs(p))<=10000,
                         "Waves need a flat XZ grid within 10000 local metres");
    for (size_t i=0;i<ix.size();i+=3) {
        uint a=ix[i],b=ix[i+1],c=ix[i+2];
        check(a<v.size() && b<v.size() && c<v.size(),"Wave index outside mesh");
        check(cross(v[b]-v[a],v[c]-v[a]).y>0,"Wave triangles must face local +Y");
    }
}

void shot::WaveTrack::apply(Snapshot &s,double frame) const {
    const auto &m=s.geometry.meshes.at(mesh);
    check(m.shape==Triangles && m.count && m.triangles,"Invalid wave topology");
    auto &attr=s.surfaces.meshes[mesh].normals;
    auto begin=s.geometry.indices.begin()+m.index;
    attr.indices.assign(begin,begin+3ull*m.triangles);
    attr.values.resize(m.count);
    double time=fraction(frame);
    double offsets[8];
    for (size_t k=0;k<terms.size();k++)
        offsets[k]=terms[k].phase+2*M_PI*std::remainder(terms[k].cycles*time,1.);
    for (uint i=0;i<m.count;i++) {
        auto &p=s.geometry.vertices[m.firstVertex+i];
        double h=level,dx=0,dz=0;
        for (size_t k=0;k<terms.size();k++) {
            auto &a=terms[k];
            double angle=a.kx*p.x+a.kz*p.z+offsets[k];
            double w=a.amplitude*scale;
            h+=w*std::sin(angle);
            double slope=w*std::cos(angle);
            dx+=slope*a.kx;
            dz+=slope*a.kz;
        }
        p.y=float(h);
        attr.values[i]=normalize(vec(-dx,1,-dz));
    }
}

NSDictionary *shot::WaveTrack::stats(const Snapshot &s,double frame) const {
    const auto &m=s.geometry.meshes.at(mesh);
    auto rows=[NSMutableArray array];
    for (auto &a:terms) [rows addObject:@{@"kx":@(a.kx),@"kz":@(a.kz),@"amplitude":@(a.amplitude),
                                         @"cycles":@(a.cycles),@"phase":@(a.phase)}];
    float lo=INFINITY,hi=-INFINITY;
    for (uint i=0;i<m.count;i++) {
        float y=s.geometry.vertices[m.firstVertex+i].y;
        lo=std::min(lo,y); hi=std::max(hi,y);
    }
    return @{@"mesh":@(mesh),@"vertices":@(m.count),@"triangles":@(m.triangles),
             @"period":@(period),@"scale":@(scale),@"reverse":@(reverse),@"terms":rows,
             @"fraction":@(fraction(frame)),@"min_y":@(lo),@"max_y":@(hi)};
}

void shot::WaveTrack::bake(NSMutableDictionary *doc,double frame) const {
    auto s=decodeSnapshot(doc);
    apply(s,frame);
    auto &m=s.geometry.meshes.at(mesh);
    auto &normals=s.surfaces.meshes.at(mesh).normals;
    exchange::PackedArrays storage;
    auto pack=[&](const float3 *source) {
        std::vector<float> data;
        data.reserve(m.count*3);
        for (uint i=0;i<m.count;i++) {
            float3 v=source[i];
            data.insert(data.end(),{v.x,v.y,v.z});
        }
        return storage.pack(data,3);
    };
    NSMutableArray *meshes=[doc[@"meshes"] mutableCopy];
    NSMutableDictionary *item=[meshes[mesh] mutableCopy];
    item[@"vertices"]=pack(s.geometry.vertices.data()+m.firstVertex);
    item[@"normals"]=@{@"values":pack(normals.values.data()),@"indices":item[@"indices"]};
    meshes[mesh]=item;
    doc[@"meshes"]=meshes;
}

void shot::DensityTrack::compile(NSDictionary *curve,NSDictionary *medium,NSArray *fps,size_t &remaining) {
    fields(curve,@[@"keys"],@[@"interpolation",@"velocity",@"temperature_transport"]);
    id mapping=curve[@"temperature_transport"] ?: @"fixed";
    follow=[mapping isEqual:@"follow"];
    check(follow || [mapping isEqual:@"fixed"],"Temperature transport must be fixed or follow");
    id mode=curve[@"interpolation"] ?: @"linear";
    hold=[mode isEqual:@"hold"];
    check(hold || [mode isEqual:@"linear"],"Density interpolation must be linear or hold");
    NSArray *rows=curve[@"keys"];
    check([rows isKindOfClass:NSArray.class] && rows.count && rows.count<=256,
          "Density needs 1 to 256 keys");
    check([medium isKindOfClass:NSDictionary.class],"Density keys require a local fog grid");
    check(medium[@"center"] && medium[@"size"] && [medium[@"density"] isKindOfClass:NSDictionary.class],
          "Density keys require a local fog grid");
    // Keep the global scale outside the keys, including when it is zero.
    Snapshot field;
    auto &m=field.settings.medium;
    m.bounded=1;
    NSMutableDictionary *unscaled=[medium[@"density"] mutableCopy];
    unscaled[@"scale"]=@1;
    readDensity(field,m,unscaled);
    size_t n=field.density.size();
    check(n*rows.count<=remaining,"Combined density keys exceed 4194304 cells (16 MiB)");
    remaining-=n*rows.count;
    if (follow) {
        readTemperature(field,m,medium[@"temperature"]);
        check(!field.temperature.values.empty(),"Follow needs per-cell temperatures");
        independent=field.temperature.independent;
        boxSize=xyz(medium[@"size"],0,1e20);
        check(simd_reduce_min(boxSize)>0,"Follow needs positive fog size");
    }
    if (NSDictionary *flow=curve[@"velocity"]) {
        fields(flow,@[],@[@"vector",@"scale",@"vectors"]);
        moving=true;
        rateNum=[fps[0] intValue];
        rateDen=[fps[1] intValue];
        boxSize=xyz(medium[@"size"],0,1e20);
        check(simd_reduce_min(boxSize)>0,"Velocity needs a positive fog size");
        wind=xyz(flow[@"vector"] ?: @[@0,@0,@0],-1e6,1e6);
        velocityScale=real(flow[@"scale"] ?: @1,-100,100);
        if (NSArray *vectors=flow[@"vectors"]) {
            items(vectors,n);
            velocities.reserve(n);
            for (id v in vectors) velocities.push_back(xyz(v,-1e6,1e6));
        }
    }
    keys.reserve(rows.count);
    for (NSDictionary *row in rows) {
        fields(row,@[@"time"],@[@"offset",@"weight",@"values",@"temperatures",@"radiance",@"vectors"]);
        double t=real(row[@"time"]);
        check(keys.empty() || t>keys.back().time,"Density key times must increase");
        float weight=float(real(row[@"weight"] ?: @1,0,1));
        NSArray *offset=items(row[@"offset"] ?: @[@0,@0,@0],3);
        int dx=integer(offset[0],-64,64),dy=integer(offset[1],-64,64),dz=integer(offset[2],-64,64);
        NSArray *values=row[@"values"];
        if (values) {
            check(field.densityProfile=="custom","Only custom density keys accept values");
            items(values,n);
        }
        Key key{};
        key.time=t;
        key.cells.resize(n);
        if (row[@"radiance"]) bakedRadiance=true;
        check(!row[@"radiance"] || field.temperature.ramp.empty(),
              "Baked key radiance cannot be recoloured from averaged temperatures");
        check(!row[@"radiance"] || row[@"temperatures"],"Key radiance requires temperatures");
        check(!row[@"temperatures"] || follow,"Key temperatures require follow");
        check(!row[@"vectors"] || moving,"Key vectors require velocity");
        FogTemperature custom;
        if (row[@"temperatures"]) {
            Snapshot source;
            source.settings.medium=m;
            source.density.resize(n);
            NSMutableDictionary *spec=[@{@"values":row[@"temperatures"]} mutableCopy];
            if (row[@"radiance"]) spec[@"radiance"]=row[@"radiance"];
            readTemperature(source,source.settings.medium,spec);
            custom=std::move(source.temperature);
        }
        auto &heat=row[@"temperatures"]?custom:field.temperature;
        if (follow) {
            key.temperatures.resize(n);
            key.radiance.resize(n);
        }
        NSArray *vectors=row[@"vectors"];
        if (vectors) items(vectors,n);
        // Velocity lives on the destination lattice after an artist's key
        // offset. Preserve this convention for both base and per-key fields.
        if (vectors) {
            key.vectors.reserve(n);
            for (id v in vectors) key.vectors.push_back(xyz(v,-1e6,1e6));
        }
        // Validate even the cells shifted out of the box or at zero weight.
        size_t i=0;
        for (uint z=0;z<m.nz;++z) for (uint y=0;y<m.ny;++y) for (uint x=0;x<m.nx;++x,++i) {
            float rho=values?float(real(values[i],0,16)):field.density[i];
            uint a=uint(int(x)+dx),b=uint(int(y)+dy),c=uint(int(z)+dz);
            if (a>=m.nx || b>=m.ny || c>=m.nz) continue;
            size_t dest=a+m.nx*(b+m.ny*c);
            key.cells[dest]=rho*weight;
            if (follow) {
                key.temperatures[dest]=heat.values[i];
                key.radiance[dest]=heat.radiance.empty()?field.temperature.unitSource(heat.values[i]):heat.radiance[i];
            }
        }
        keys.push_back(std::move(key));
    }
}

// Remap each constant-density cell by its translated overlap with up to
// eight destination cells. A fixed source order makes collisions repeatable.
// Always start from keys, including on seeks and subframe shutter samples.
void shot::DensityTrack::transport(DensityField &s,const Medium &m,const Key &a,const Key &b,double mix,double frame) const {
    const int nx=int(m.nx),ny=int(m.ny),nz=int(m.nz);
    auto &flow=s.densityFlow;
    flow={};
    flow.enabled=moving;
    flow.scale=velocityScale;
    flow.velocity=wind;
    flow.vectors=std::max({velocities.size(),a.vectors.size(),b.vectors.size()});
    const simd_double3 dimensions={double(nx),double(ny),double(nz)};
    auto seconds=[&](const Key &k) { return (frame-k.time)*rateDen/rateNum; };
    flow.lowerSeconds=seconds(a);
    flow.upperSeconds=seconds(b);
    auto shift=[&](simd_double3 v,double dt) { return v*(dt*velocityScale)*dimensions/boxSize; };
    flow.lowerShift=shift(wind,flow.lowerSeconds);
    flow.upperShift=shift(wind,flow.upperSeconds);
    if (!follow && (velocityScale==0 || (!flow.vectors && simd_reduce_max(simd_abs(wind))==0) ||
        (flow.lowerSeconds==0 && mix==0))) {
        for (size_t i=0;i<a.cells.size();++i) {
            double x=a.cells[i],y=b.cells[i],rho=x+(y-x)*mix;
            flow.sourceSum+=rho;
            s.density[i]=float(rho)*s.densityScale;
        }
        return;
    }
    std::vector<double> accumulated(s.density.size(),0.);
    struct Mixture { simd_double3 light={}; double hot=0,kelvin=0; };
    std::vector<Mixture> mixed(follow?s.density.size():0);
    if (follow) {
        // The whole edit is locked if any source key has already mixed RGB.
        s.temperature.baked |= bakedRadiance;
        s.temperature.values.resize(s.density.size());
        s.temperature.radiance.resize(s.density.size());
    }
    auto deposit=[&](const Key &key,double dt,double weight,simd_double3 uniform) {
        if (weight==0) return;
        size_t i=0;
        for (int z=0;z<nz;++z) for (int y=0;y<ny;++y) for (int x=0;x<nx;++x,++i) {
            double mass=key.cells[i]*weight;
            // Key weight and profile scale only affect smoke. A light can
            // move through empty cells, including a whole zero-density key.
            if (mass==0 && (!independent || (key.temperatures[i]==0 &&
                simd_reduce_max(key.radiance[i])==0))) continue;
            flow.sourceSum+=mass;
            auto &vectors=key.vectors.empty()?velocities:key.vectors;
            auto delta=vectors.empty()?uniform:shift(wind+vectors[i],dt);
            auto p=simd_make_double3(x,y,z)+delta;
            // Reject off-grid positions before converting to integer indices.
            if (simd_reduce_min(p)<=-1 || simd_reduce_max(p-dimensions)>=0) {
                flow.escapedSum+=mass;
                continue;
            }
            int ix=int(std::floor(p.x)),iy=int(std::floor(p.y)),iz=int(std::floor(p.z));
            double fx=p.x-ix,fy=p.y-iy,fz=p.z-iz;
            for (int dz=0;dz<=int(fz>0);++dz)
            for (int dy=0;dy<=int(fy>0);++dy)
            for (int dx=0;dx<=int(fx>0);++dx) {
                auto overlap=[&](double v) { return v*(dx?fx:1-fx)*(dy?fy:1-fy)*(dz?fz:1-fz); };
                double part=overlap(mass);
                int u=ix+dx,v=iy+dy,w=iz+dz;
                if (u<0 || u>=nx || v<0 || v>=ny || w<0 || w>=nz) flow.escapedSum+=part;
                else {
                    size_t j=u+nx*(v+ny*w);
                    accumulated[j]+=part;
                    if (follow) {
                        auto rgb=key.radiance[i];
                        double fraction=independent?overlap(weight):part;
                        mixed[j].light+=simd_double3{rgb.x,rgb.y,rgb.z}*fraction;
                        if (key.temperatures[i]>0) {
                            mixed[j].hot+=fraction;
                            mixed[j].kelvin+=fraction*key.temperatures[i];
                        }
                    }
                }
            }
        }
    };
    deposit(a,flow.lowerSeconds,1-mix,flow.lowerShift);
    deposit(b,flow.upperSeconds,mix,flow.upperShift);
    for (size_t i=0;i<accumulated.size();++i) {
        float rho=float(accumulated[i]);
        check(rho<=16,"Velocity concentrates density above 16. Reduce key weights or velocity.");
        s.density[i]=rho*s.densityScale;
        if (follow) {
            auto &mix=mixed[i];
            // A flow collision adds independent light, even in vacuum.
            // Keep each result representable in a baked scene.
            auto rgb=independent?mix.light:(rho>0?mix.light/accumulated[i]:simd_double3{});
            s.temperature.radiance[i]=vec(rgb.x,rgb.y,rgb.z);
            // Check the FP32 value actually written by bake. Dividing a
            // weighted endpoint by its mass can round up in double.
            check(simd_reduce_max(s.temperature.radiance[i])<=1e6f,
                  "Transported cell radiance exceeds 1000000");
            s.temperature.values[i]=mix.hot?float(mix.kelvin/mix.hot):0;
        }
    }
}

void shot::DensityTrack::bake(NSMutableDictionary *scene,double frame,bool nested) const {
    NSMutableDictionary *outer=[scene[@"medium"] mutableCopy];
    NSMutableDictionary *medium=(!nested && outer[@"density"]) ? outer : [outer[@"second"] mutableCopy];
    NSMutableDictionary *grid=[medium[@"density"] mutableCopy];
    Snapshot field;
    auto &m=field.settings.medium;
    m.bounded=1;
    readDensity(field,m,grid);
    field.densityScale=1;
    apply(field,m,frame);
    NSMutableArray *values=[NSMutableArray arrayWithCapacity:field.density.size()];
    for (float v:field.density) [values addObject:@(double(v))];
    grid[@"profile"]=@"custom";
    grid[@"resolution"]=@[@(m.nx),@(m.ny),@(m.nz)];
    grid[@"values"]=values;
    medium[@"density"]=grid;
    if (follow) {
        auto temperatures=[NSMutableArray array],radiance=[NSMutableArray array];
        for (float k:field.temperature.values) [temperatures addObject:@(k)];
        for (auto v:field.temperature.radiance) [radiance addObject:@[@(v.x),@(v.y),@(v.z)]];
        NSMutableDictionary *heat=[@{@"values":temperatures,@"radiance":radiance,
            @"strength":medium[@"temperature"][@"strength"] ?: @.25} mutableCopy];
        if (independent) heat[@"weighting"]=@"independent";
        medium[@"temperature"]=heat;
    }
    if (medium!=outer) outer[@"second"]=medium;
    scene[@"medium"]=outer;
}

#ifdef MOTE_PBR
static NSDictionary *networkRecord(const SurfaceNetwork &network) {
    auto encode=[](const PortMap &values) {
        NSMutableDictionary *ports=[NSMutableDictionary dictionary];
        for (const auto &[name,v]:values) {
            NSString *key=[NSString stringWithUTF8String:name.c_str()];
            if (auto x=std::get_if<float3>(&v)) ports[key]=@[@(double(x->x)),@(double(x->y)),@(double(x->z))];
            else if (auto x=std::get_if<std::array<float,2>>(&v)) ports[key]=@[@(double((*x)[0])),@(double((*x)[1]))];
            else if (auto x=std::get_if<std::string>(&v)) ports[key]=@{@"node":[NSString stringWithUTF8String:x->c_str()]};
            else if (auto x=std::get_if<float>(&v)) ports[key]=@(double(*x));
            else if (auto x=std::get_if<int>(&v)) ports[key]=@(*x);
            else ports[key]=@(std::get<bool>(v));
        }
        return ports;
    };
    NSMutableDictionary *nodes=[NSMutableDictionary dictionary];
    for (const auto &[key,n]:network.nodes)
        nodes[[NSString stringWithUTF8String:key.c_str()]]=@{@"op":[NSString stringWithUTF8String:n.op.c_str()],
                @"type":[NSString stringWithUTF8String:n.type.c_str()],@"inputs":encode(n.inputs)};
    NSMutableDictionary *d=[@{@"kind":@"open_pbr_surface",@"inputs":encode(network.inputs),@"nodes":nodes} mutableCopy];
    if (!network.displacementType.empty()) {
        auto offset=encode(network.displacement);
        offset[@"type"]=[NSString stringWithUTF8String:network.displacementType.c_str()];
        d[@"displacement"]=offset;
    }
    if (!network.uv.empty()) d[@"uv_set"]=[NSString stringWithUTF8String:network.uv.c_str()];
    return d;
}
Material compileSurface(Snapshot &scene,const SurfaceNetwork &network) { @autoreleasepool {
    auto result=GraphReader(scene,networkRecord(network)).compile();
    scene.surfaces.networks.emplace(uint(scene.materials.size()),network);
    return result;
}}
#endif
Snapshot decodeSnapshot(id root);
Snapshot loadSnapshot(const char *path) { @autoreleasepool {
    namespace fs=std::filesystem;
    check(fs::is_regular_file(path) && fs::file_size(path)<=snapshotBytes,"Expected scene file up to 256 MiB");
    NSData *bytes=[NSData dataWithContentsOfFile:[NSString stringWithUTF8String:path]];
    check(bytes!=nil,"Cannot read scene");
    NSError *error=nil;
    id root=[NSJSONSerialization JSONObjectWithData:bytes options:0 error:&error];
    check(root!=nil,error ? error.localizedDescription.UTF8String:"Bad JSON");
    return decodeSnapshot(root);
}}
Snapshot decodeSnapshot(id root) { @autoreleasepool {
    auto d=object(root,nil);
    if (d[@"animation"]) {
        shot::Clip clip(d);
        return clip.pose(clip.time);
    }
    check(indexValue(d[@"version"])==1,"Unsupported snapshot version");
    Snapshot s;
    auto &r=s.settings;
    r.width=indexValue(d[@"width"]);
    r.height=indexValue(d[@"height"]);
    check(r.width && r.height &&
          r.width<=[controls()[@"snapshot"][@"properties"][@"width"][@"maximum"] unsignedIntValue] &&
          r.height<=[controls()[@"snapshot"][@"properties"][@"height"][@"maximum"] unsignedIntValue],
          "Invalid snapshot dimensions");
    auto c=object(d[@"camera"],@"camera");
    NSArray *offset=array(c[@"shift"] ?: @[@0,@0],2);
    auto plane=[&](NSString *name) {
        double v=scalar(c[name] ?: @0);
        check(v==0 || (v>=FLT_MIN && v<=1.e6),"Invalid clip distance");
        return float(v);
    };
    r.camera={vector3(c[@"eye"]),vector3(c[@"forward"]),vector3(c[@"right"]),vector3(c[@"up"]),
              float(scalar(c[@"radius"] ?: @0)),float(scalar(c[@"focus"] ?: @0)),
              float(scalar(offset[0])),float(scalar(offset[1])),plane(@"near_clip"),plane(@"far_clip")};
    if (d[@"environment"]) {
        auto e=object(d[@"environment"],@"environment");
        auto &env=s.environment;
        env.width=indexValue(e[@"width"]); env.height=indexValue(e[@"height"]);
        env.intensity=scalar(e[@"intensity"] ?: @1);
        env.rotation=scalar(e[@"rotation"] ?: @0);
        NSArray *modes=controls()[@"snapshot"][@"properties"][@"environment"][@"properties"][@"sampling"][@"enum"];
        auto mode=[modes indexOfObject:e[@"sampling"] ?: modes.firstObject];
        check(mode!=NSNotFound,"Invalid environment sampling mode");
        env.mode=uint(mode);
        for (id p in array(e[@"pixels"])) env.pixels.push_back(vector3(p));
        check(!env.pixels.empty(),"Empty environment");
    }
    check(!d[@"light"] || !d[@"lights"],"Specify only one of light or lights");
    NSArray *lights=d[@"light"] ? @[d[@"light"]] : array(d[@"lights"] ?: @[]);
    check(!d[@"lights"] || lights.count,"Empty light list");
    for (id item in lights) {
        auto l=namedItem(item,@"light");
        id kind=l[@"kind"] ?: @"rectangle";
        NSArray *shapes=controls()[@"snapshot"][@"properties"][@"light"][@"oneOf"];
        auto shape=[shapes indexOfObjectPassingTest:^BOOL(NSDictionary *item,NSUInteger,BOOL *) {
            return [item[@"properties"][@"kind"][@"const"] isEqual:kind];
        }];
        check(shape!=NSNotFound,"Unknown light kind");
        for (NSString *name in l) check(shapes[shape][@"properties"][name]!=nil,"Unexpected field for light kind");
        AreaLight a{};
        if ([kind isEqual:@"rectangle"]) {
            a={vector3(l[@"center"]),vector3(l[@"u"]),vector3(l[@"v"]),vector3(l[@"emission"])};
        } else {
            bool sun=[kind isEqual:@"sun"];
            a.kind=sun?SunEmitter:PointEmitter;
            a.center=vector3(l[sun?@"direction":@"center"]);
            a.emission=vector3(l[sun?@"irradiance":@"intensity"]);
            double size=scalar(l[sun?@"angle":@"radius"] ?: @0);
            check(size==0 || (size>=1e-6 && size<=(sun?M_PI:1.e6)),"Invalid light size");
            a.size=float(size);
        }
        s.lights.push_back(a);
    }
    if (d[@"medium"]) {
        auto m=object(d[@"medium"],@"medium");
        auto region=[](NSDictionary *m,Medium &fog,float3 &rotation,FogHull &hull,uint &mirror,
                       interiors::Body *body) {
            fog={float(scalar(m[@"extinction"])),float(scalar(m[@"albedo"])),float(scalar(m[@"g"])),0,{},{}};
            if (m[@"center"] || m[@"size"]) {
                check(m[@"center"] && m[@"size"],"Local fog requires both center and size");
                float3 center=vector3(m[@"center"]),radius=vector3(m[@"size"])*.5f;
                fog.bounded=1;
                if (m[@"rotation"]) {
                    NSArray *angles=array(m[@"rotation"],3);
                    for (id angle in angles) check(std::abs(scalar(angle))<=360,"Fog rotation outside -360 to 360 degrees");
                    rotation=vector3(angles);
                }
                orientFog(fog,center,radius,rotation);
            } else check(!m[@"rotation"],"Fog rotation requires center and size");
            auto coefficient=[&](NSString *key) {
                if (!m[key]) return vec(0);
                check(fog.bounded,"RGB fog requires center and size");
                NSArray *v=array(m[key],3);
                for (id channel in v) {
                    double value=scalar(channel);
                    check(value>=0 && value<=1.e6,"Fog coefficient outside 0 to 1000000");
                }
                return vector3(v);
            };
            fog.absorption=coefficient(@"absorption");
            fog.scattering=coefficient(@"scattering");
            fog.emission=coefficient(@"emission");
            if (m[@"boundary"]) readFogBoundary(fog,m,hull,mirror,body);
            else if (body) *body=interiors::fogBox(fog);
        };
        interiors::Body first{},second{};
        region(m,r.medium,s.fogRotation,s.fogHull,s.fogMirror,m[@"second"]?&first:nullptr);
        if (m[@"overlap"]) {
            check(m[@"second"]!=nil,"Fog overlap requires a second region");
            NSUInteger mode=[fogOverlapNames() indexOfObject:m[@"overlap"]];
            check(mode!=NSNotFound,"Unknown fog overlap mode");
            r.medium.overlap=uint(mode);
        }
        if (m[@"second"]) {
            check(r.medium.bounded,"Two regions require local fog");
            auto other=object(m[@"second"],@"medium.second");
            check((!m[@"temperature"] || m[@"density"]) && (!other[@"temperature"] || other[@"density"]),
                  "In a fog pair only the gridded box can have temperature");
            region(other,r.second,s.secondRotation,s.secondHull,s.secondMirror,&second);
            if (r.medium.overlap==FogSeparate) s.secondFirst=interiors::secondFogFirst(first,second);
            bool dual=m[@"density"] && other[@"density"];
            if (dual) {
                readDensity(s.secondField,r.second,other[@"density"]);
                if (other[@"temperature"]) readTemperature(s.secondField,r.second,other[@"temperature"]);
                readDensity(s,r.medium,m[@"density"]);
                if (m[@"temperature"]) readTemperature(s,r.medium,m[@"temperature"]);
            }
            if (!dual && (m[@"density"] || other[@"density"])) {
                // Pin the grid to the existing density buffer and its local transform.
                // The snapshot document, editor, and reports retain authored order.
                s.secondFirst=false;
                if (other[@"density"]) {
                    s.gridAuthoredSecond=true;
                    uint rule=r.medium.overlap;
                    std::swap(r.medium,r.second);
                    std::swap(s.fogHull,s.secondHull);
                    std::swap(s.fogRotation,s.secondRotation);
                    std::swap(s.fogMirror,s.secondMirror);
                    r.medium.overlap=swappedOverlap(rule);
                    r.second.overlap=FogSeparate;
                    m=other;
                }
            } else if (r.medium.overlap==FogAdd) {
                // Coincident geometry is legal. Compare the actual shader inputs
                // (never struct padding) to keep lobe selection stable on swap.
                auto key=[](const Medium &m,const FogHull &h) {
                    std::vector<float> k={m.extinction,m.albedo,m.g,m.pivot.w};
                    for (auto v:{m.absorption,m.scattering,m.emission,m.lower,m.upper,
                                 float3(m.pivot.xyz),m.axisX,m.axisY,m.axisZ})
                        k.insert(k.end(),{v.x,v.y,v.z});
                    k.insert(k.end(),{float(h.count),h.x,h.y,h.z});
                    for (uint i=0;i<h.count;i++) {
                        auto p=h.planes[i];
                        k.insert(k.end(),{p.x,p.y,p.z,p.w});
                    }
                    return k;
                };
                auto left=key(r.medium,s.fogHull),right=key(r.second,s.secondHull);
                s.secondFirst=right<left;
                if (dual && left==right) {
                    auto dimensions=[](const Medium &v) { return std::make_tuple(v.nx,v.ny,v.nz); };
                    auto a=dimensions(r.medium),b=dimensions(r.second);
                    s.secondFirst=b<a;
                    s.orderByDensity=a==b;
                    s.orderFogPose();
                }
            } else if (r.medium.overlap!=FogSeparate) s.secondFirst=r.medium.overlap==FogSecond;
        }
        if (!r.second.nx) {
            if (m[@"density"]) readDensity(s,r.medium,m[@"density"]);
            if (m[@"temperature"]) readTemperature(s,r.medium,m[@"temperature"]);
        }
    }
    MeshReader reader;
    readTextures(s,d[@"textures"],reader);
    for (id item in array(d[@"materials"])) {
        auto m=namedItem(item,@"materials");
        NSArray *kinds=controls()[@"snapshot"][@"properties"][@"materials"][@"items"][@"properties"][@"kind"][@"enum"];
        NSUInteger kind=[kinds indexOfObject:m[@"kind"]];
        check(kind!=NSNotFound,"Unknown material kind");
#ifdef MOTE_PBR
        if (kind==OpenPBR) {
            check(m.count==1u+!!m[@"label"]+!!m[@"group"]+!!m[@"inputs"]+!!m[@"nodes"]+!!m[@"uv_set"]+!!m[@"displacement"],"Unexpected OpenPBR parameter");
            s.materials.push_back(GraphReader(s,m).compile());
            continue;
        }
        check(!m[@"inputs"] && !m[@"nodes"] && !m[@"uv_set"] && !m[@"displacement"],"Graph fields require open_pbr_surface");
#endif
        check(((kind!=Diffuse && kind!=Hair) || !m[@"alpha"]) &&
              (kind==Dielectric || kind==Hair || (!m[@"ior"] && !m[@"absorption"])),"Unexpected material parameter");
        uint mode=0;
        if (m[@"glass_scattering"]) {
            NSArray *choices=controls()[@"snapshot"][@"properties"][@"materials"][@"items"][@"properties"][@"glass_scattering"][@"enum"];
            auto choice=[choices indexOfObject:m[@"glass_scattering"]];
            check(kind==Dielectric && choice!=NSNotFound,"Expected single or multiple scattering on dielectric glass");
            mode=uint(choice);
        }
        bool hair=kind==Hair;
        if (!hair) check(!m[@"longitudinal_roughness"] && !m[@"azimuthal_roughness"] &&
                         !m[@"cuticle_tilt"] && !m[@"melanin"] && !m[@"redness"],"Hair control on a different material");
        if (m[@"maps"]) {
            auto maps=object(m[@"maps"],@"materials.maps");
            if (hair) check(maps[@"color"] && !maps[@"normal"] && !maps[@"emission"] && !maps[@"roughness"] &&
                            (!maps[@"uv_set"] || [maps[@"uv_set"] isEqual:@"st"]),"Hair supports only a root st colour map");
            auto ref=[&](NSString *name) {
                if (!maps[name]) return 0u;
                uint index=indexValue(maps[name]);
                check(index<s.surfaces.atlas.images.size(),"Unknown texture index");
                return index+1;
            };
            auto &binding=s.surfaces.mappings[uint(s.materials.size())];
            if (maps[@"uv_set"]) binding.uv=attributeName(maps[@"uv_set"]);
            binding.slot.colorMap=ref(@"color");
            binding.slot.emissionMap=ref(@"emission");
            check(!binding.slot.emissionMap || m[@"emission"],"Emission texture requires mesh radiance");
            binding.slot.roughnessMap=ref(@"roughness");
            binding.slot.normalMap=ref(@"normal");
            auto selection=[&](NSString *name){
                NSArray *choices=controls()[@"snapshot"][@"properties"][@"materials"][@"items"][@"properties"]
                                         [@"maps"][@"properties"][name][@"enum"];
                auto selected=[choices indexOfObject:maps[name]];
                check(selected!=NSNotFound,"Unknown channel selector");
                return selected;
            };
            if (maps[@"normal_y"]) {
                check(binding.slot.normalMap,"Normal convention requires normal map");
                if (selection(@"normal_y")==1) binding.slot.flags|=FlipGreen;
            }
            if (maps[@"roughness_channel"]) {
                check(binding.slot.roughnessMap,"Channel requires roughness map");
                constexpr uint flags[]={0,RoughGreen,RoughBlue};
                binding.slot.flags|=flags[selection(@"roughness_channel")];
            }
            if (maps[@"strength"]) {
                check(binding.slot.normalMap,"Normal strength requires normal map");
                binding.slot.strength=scalar(maps[@"strength"]);
            }
        }
        check(kind==Diffuse || !m[@"emission"],"Only diffuse surfaces take mesh radiance");
        if (hair) {
            NSDictionary *fields=hairControls();
            auto parameter=[&](NSString *key) {
                NSDictionary *spec=fields[key];
                double x=scalar(m[key] ?: spec[@"default"]);
                check(x>=[spec[@"minimum"] doubleValue] && x<=[spec[@"maximum"] doubleValue],"Hair parameter out of range");
                return float(x);
            };
            s.materials.push_back({vector3(m[@"color"]),parameter(@"longitudinal_roughness"),
                                   parameter(@"ior"),Hair,0,
                                   m[@"absorption"]?vector3(m[@"absorption"]):vec(0),vec(0),
                                   parameter(@"azimuthal_roughness"),parameter(@"cuticle_tilt"),
                                   parameter(@"melanin"),parameter(@"redness")});
            continue;
        }
        s.materials.push_back({vector3(m[@"color"]),float(scalar(m[@"alpha"] ?: @0)),
                               float(scalar(m[@"ior"] ?: @1)),uint(kind),mode,
                               m[@"absorption"]?vector3(m[@"absorption"]):vec(0),
                               m[@"emission"]?vector3(m[@"emission"]):vec(0)});
    }
    for (id item in array(d[@"meshes"])) {
        auto mesh=object(item,@"meshes");
        if (mesh[@"vessel"]) {
            check(mesh.count==1 && !s.vessel.enabled(),"Use one procedural vessel without other mesh fields");
            auto tank=object(mesh[@"vessel"],@"meshes.vessel");
            auto dims=array(tank[@"size"],3);
            for (id dim:dims) check(scalar(dim)>=.001 && scalar(dim)<=10000,"Vessel dimensions must be 0.001 to 10000 m");
            auto &v=s.vessel;
            v.width=scalar(dims[0]); v.height=scalar(dims[1]); v.depth=scalar(dims[2]);
            double wall=scalar(tank[@"wall"]),base=scalar(tank[@"base"]),fill=scalar(tank[@"fill"]);
            check(wall>=.0001 && 2*wall<std::min(v.width,v.depth) && base>=.0001 && base<v.height,
                  "Vessel walls and base need at least 0.0001 m and a clear opening");
            check(fill>=.01 && fill<=.99,"Use a vessel fill from 0.01 to 0.99");
            v.wall=wall; v.base=base; v.liquid=indexValue(tank[@"liquid"]);
            v.level=base+(scalar(dims[1])-base)*fill;
            v.mesh=interiors::makeVessel(s.geometry,v);
            continue;
        }
        if (mesh[@"strands"]) {
            check(mesh.count==1,"Use strands without triangle or other primitive fields");
            auto group=object(mesh[@"strands"],@"meshes.strands");
            auto counts=array(group[@"counts"]),points=array(group[@"points"]),widths=array(group[@"widths"]);
            check(counts.count && counts.count<=Geometry::strandLimit && points.count>counts.count &&
                  points.count-counts.count<=Geometry::strandLimit && (widths.count==1 || widths.count==points.count),
                  "Expected a strand group with one diameter or one per point");
            double scale=scalar(group[@"width_scale"] ?: @1);
            check(scale>=.01 && scale<=10,"Strand width scale must be between 0.01 and 10");
            std::vector<float3> segments;
            segments.reserve(3*(points.count-counts.count));
            size_t cursor=0;
            for (uint i=0;i<counts.count;++i) {
                uint n=indexValue(counts[i]);
                check(n>=2 && cursor+n<=points.count,"Invalid strand point count");
                float3 last=vec(0);
                float radius=0;
                for (uint j=0;j<n;++j,++cursor) {
                    float3 p=vector3(points[cursor]);
                    double width=scalar(widths[widths.count==1?0:cursor]);
                    check(width>=1.e-7 && width<=1.e5 && simd_reduce_max(simd_abs(p))<=1.e6f,
                          "Invalid strand width or position");
                    float r=float(.5*width*scale);
                    if (j) {
                        segments.push_back(last); segments.push_back(p);
                        segments.push_back(vec(radius,r,float(i)));
                    }
                    last=p; radius=r;
                }
            }
            check(cursor==points.count,"Strand counts must consume all points");
            uint meshIndex=s.geometry.addStrands(segments.data(),segments.size());
            if (group[@"ids"]) {
                auto &ids=s.surfaces.meshes[meshIndex].strandIds;
                for (id item in array(group[@"ids"],counts.count)) {
                    double key=scalar(item);
                    check(key>=INT32_MIN && key<=INT32_MAX && key==std::floor(key),"Invalid strand ID");
                    ids.push_back(int32_t(key));
                }
            }
            if (group[@"root_uvs"]) {
                auto &uv=s.surfaces.meshes[meshIndex].rootUV;
                for (id item in array(group[@"root_uvs"],counts.count)) {
                    auto pair=array(item,2);
                    uv.push_back(vec(scalar(pair[0]),scalar(pair[1]),0));
                }
            }
            continue;
        }
        if (NSString *primitive=mesh[@"primitive"]) {
            check(mesh.count==1 && ([primitive isEqual:@"sphere"] || [primitive isEqual:@"disc"]),
                  "Use a sphere or disc without mesh fields");
            s.geometry.addPrimitive([primitive isEqual:@"sphere"]?UnitSphere:UnitDisc);
            continue;
        }
        check(mesh[@"vertices"] && mesh[@"indices"],"Expected vertices and indices or an analytic primitive");
        auto v=reader.vectors(mesh[@"vertices"],3);
        auto ix=reader.indices(mesh[@"indices"]);
        uint meshID=s.geometry.add(v,ix);
        if (mesh[@"refinement"]) {
            auto fields=object(mesh[@"refinement"],@"meshes.refinement");
            NSDictionary *spec=controls()[@"snapshot"][@"properties"][@"meshes"][@"items"][@"properties"][@"refinement"][@"properties"];
            auto option=[&](NSString *name) {
                auto index=[spec[name][@"enum"] indexOfObject:fields[name] ?: spec[name][@"default"]];
                check(index!=NSNotFound,"Invalid refinement option");
                return uint(index);
            };
            auto &r=s.refinements[meshID];
            r.levels=indexValue(fields[@"levels"] ?: @0);
            r.loop=option(@"scheme");
            r.pin=option(@"boundary");
            r.average=option(@"seams");
            r.normals=Refinement::Normals(option(@"normals"));
            r.adaptive=option(@"strategy");
            r.minimum=indexValue(fields[@"min_levels"] ?: @0);
            auto distance=[&](NSString *key) {
                double v=scalar(fields[key] ?: @0);
                check(v>=0 && v<=[spec[key][@"maximum"] doubleValue] && (!v || float(v)>0),
                      "Invalid refinement distance");
                return float(v);
            };
            r.bound=distance(@"max_displacement");
            r.target=distance(@"target_edge_length");
            r.pixels=distance(@"target_edge_pixels");
            r.error=distance(@"target_displacement_error");
            r.validate();
        }
        if (mesh[@"normals"]) s.surfaces.meshes[meshID].normals=reader.primvar(object(mesh[@"normals"],@"meshes.normals"),true);
        if (mesh[@"uv_sets"]) {
            auto sets=array(mesh[@"uv_sets"]);
            check(sets.count>0,"Empty UV set list");
            auto &uv=s.surfaces.meshes[meshID].uv;
            for (id entry in sets) {
                auto set=object(entry,@"meshes.uv_sets");
                auto name=attributeName(set[@"name"]);
                check(uv.emplace(name,reader.primvar(set,false)).second,"Duplicate UV name");
            }
        }
    }
    size_t faces=0,stored=0;
    bool shareable=s.refinements.empty();
    for (auto mesh:s.geometry.meshes) {
        stored+=Geometry::primitiveCount(mesh);
        if (mesh.shape==LinearStrands) shareable=false;
    }
    const size_t faceLimit=shareable && stored<=Refinement::instanceLimit ?
        Refinement::sharedTriangleLimit : Refinement::instanceLimit;
    NSMutableSet *ids=[NSMutableSet set];
    for (id item in array(d[@"instances"])) {
        auto a=namedItem(item,@"instances");
        shot::addID(a[@"id"],ids);
        Instance tr=identity(indexValue(a[@"mesh"]),indexValue(a[@"material"]));
        if (a[@"mask"]) tr.mask=indexValue(a[@"mask"]);
        if (a[@"visibility"]) {
            auto visibility=object(a[@"visibility"],@"instances.visibility");
            auto hidden=[&](NSString *key) {
                id value=visibility[key] ?: @YES;
                check(CFGetTypeID((__bridge CFTypeRef)value)==CFBooleanGetTypeID(),"Expected boolean visibility");
                return ![value boolValue];
            };
            if (hidden(@"camera")) tr.hidden|=CameraRayMask;
            if (hidden(@"shadow")) tr.hidden|=ShadowRayMask;
            if (hidden(@"secondary")) tr.hidden|=SecondaryRayMask;
        }
        if (a[@"transform"]) {
            auto t=array(a[@"transform"],4);
            tr.x=vector3(t[0]); tr.y=vector3(t[1]); tr.z=vector3(t[2]); tr.p=vector3(t[3]);
        }
        check(tr.mesh<s.geometry.meshes.size(),"Unknown mesh");
        faces+=Geometry::primitiveCount(s.geometry.meshes[tr.mesh]);
        check(faces<=faceLimit,"Too many instanced triangles or strand segments");
        if (tr.mesh==s.vessel.mesh) {
            auto &v=s.vessel;
            check(v.object==UINT_MAX,"A vessel mesh needs exactly one instance");
            v.object=uint(s.geometry.instances.size());
            auto precise=[](id values) {
                auto p=array(values,3);
                return double3{scalar(p[0]),scalar(p[1]),scalar(p[2])};
            };
            auto t=a[@"transform"]?array(a[@"transform"],4):nil;
            auto x=t?precise(t[0]):double3{1,0,0}, y=t?precise(t[1]):double3{0,1,0};
            auto z=t?precise(t[2]):double3{0,0,1}, p=t?precise(t[3]):double3{};
            auto tank=array(d[@"meshes"])[tr.mesh][@"vessel"];
            double base=scalar(tank[@"base"]),height=scalar(array(tank[@"size"],3)[1]);
            v.origin=p+y*(base+(height-base)*scalar(tank[@"fill"]));
            v.eye=precise(c[@"eye"]); v.rawEye=r.camera.eye;
            interiors::placeVessel(v,x,y,z);
        }
        s.geometry.instances.push_back(tr);
    }
    check(!s.vessel.enabled() || s.vessel.object!=UINT_MAX,"Missing vessel instance");
    return s;
}}

#ifdef MOTE_USD
// Publish the evaluated USD subset as plain data. No host, asset or file
// references survive conversion. Keep the FP32 round trip exact in JSON.
void writeSnapshot(const Snapshot &s) { @autoreleasepool {
    auto xyz=[](float3 v) { return @[@(double(v.x)),@(double(v.y)),@(double(v.z))]; };
    auto &r=s.settings;
    auto &c=r.camera;
    NSDictionary *camera=@{@"eye":xyz(c.eye),@"forward":xyz(c.forward),
        @"right":xyz(c.right),@"up":xyz(c.up),@"radius":@(double(c.radius)),@"focus":@(double(c.focus)),
        @"shift":@[@(double(c.shiftX)),@(double(c.shiftY))],
        @"near_clip":@(double(c.nearClip)),@"far_clip":@(double(c.farClip))};
    auto lights=[NSMutableArray array],materials=[NSMutableArray array];
    auto meshes=[NSMutableArray array],instances=[NSMutableArray array];
    for (auto &l:s.lights) {
        if (l.kind==PointEmitter)
            [lights addObject:@{@"kind":@"point",@"center":xyz(l.center),@"intensity":xyz(l.emission),@"radius":@(l.size?std::max(1.e-6,double(l.size)):0)}];
        else if (l.kind==SunEmitter)
            [lights addObject:@{@"kind":@"sun",@"direction":xyz(l.center),@"irradiance":xyz(l.emission),@"angle":@(l.size?std::clamp(double(l.size),1.e-6,M_PI):0)}];
        else [lights addObject:@{@"center":xyz(l.center),@"u":xyz(l.u),@"v":xyz(l.v),@"emission":xyz(l.emission)}];
    }
    for (auto &m:s.materials) {
#ifdef MOTE_PBR
        if (m.kind==OpenPBR) {
            [materials addObject:networkRecord(s.surfaces.networks.at(uint(materials.count)))];
            continue;
        }
#endif
        check(m.kind==Diffuse || m.kind==Conductor,"Cannot export this USD material");
        NSMutableDictionary *item=[@{@"kind":m.kind==Diffuse?@"diffuse":@"conductor",
                                      @"color":xyz(m.color)} mutableCopy];
        if (simd_reduce_max(m.emission)>0) item[@"emission"]=xyz(m.emission);
        if (m.kind==Conductor) item[@"alpha"]=@(double(m.alpha));
        auto maps=s.surfaces.mappings.find(uint(materials.count));
        if (maps!=s.surfaces.mappings.end()) {
            auto &b=maps->second;
            NSMutableDictionary *inputs=[@{@"uv_set":[NSString stringWithUTF8String:b.uv.c_str()]} mutableCopy];
            if (b.slot.colorMap) inputs[@"color"]=@(b.slot.colorMap-1);
            if (b.slot.emissionMap) {
                item[@"emission"]=xyz(m.emission);
                inputs[@"emission"]=@(b.slot.emissionMap-1);
            }
            if (b.slot.roughnessMap) inputs[@"roughness"]=@(b.slot.roughnessMap-1);
            if (b.slot.flags&RoughGreen) inputs[@"roughness_channel"]=@"green";
            if (b.slot.flags&RoughBlue) inputs[@"roughness_channel"]=@"blue";
            if (b.slot.flags&FlipGreen) inputs[@"normal_y"]=@"negative";
            if (b.slot.normalMap) {
                inputs[@"normal"]=@(b.slot.normalMap-1);
                inputs[@"strength"]=@(double(b.slot.strength));
            }
            item[@"maps"]=inputs;
        }
        [materials addObject:item];
    }
    check(!r.medium.bounded && r.medium.extinction==0,"Cannot export USD volumes");
    for (auto &m:s.geometry.meshes) {
        if (m.shape==LinearStrands) {
            auto counts=[NSMutableArray array],points=[NSMutableArray array],widths=[NSMutableArray array];
            uint n=0;
            for (uint j=0;j<m.count;j+=3) {
                const auto *p=s.geometry.vertices.data()+m.firstVertex+j;
                if (!j || uint(p[2].z)!=counts.count) {
                    if (n) [counts addObject:@(n)];
                    [points addObject:xyz(p[0])]; [widths addObject:@(double(p[2].x)*2)];
                    n=1;
                }
                [points addObject:xyz(p[1])]; [widths addObject:@(double(p[2].y)*2)];
                ++n;
            }
            [counts addObject:@(n)];
            NSMutableDictionary *group=[@{@"counts":counts,@"points":points,@"widths":widths} mutableCopy];
            if (auto it=s.surfaces.meshes.find(uint(meshes.count));it!=s.surfaces.meshes.end()) {
                auto ids=[NSMutableArray array],uv=[NSMutableArray array];
                for (auto key:it->second.strandIds) [ids addObject:@(key)];
                for (auto v:it->second.rootUV) [uv addObject:@[@(double(v.x)),@(double(v.y))]];
                if (ids.count) group[@"ids"]=ids;
                if (uv.count) group[@"root_uvs"]=uv;
            }
            [meshes addObject:@{@"strands":group}];
            continue;
        }
        if (m.shape) {
            [meshes addObject:@{@"primitive":m.shape==UnitSphere?@"sphere":@"disc"}];
            continue;
        }
        auto vertices=[NSMutableArray array],indices=[NSMutableArray array];
        for (uint i=0;i<m.count;++i) [vertices addObject:xyz(s.geometry.vertices[m.firstVertex+i])];
        for (uint i=0;i<3*m.triangles;++i) [indices addObject:@(s.geometry.indices[m.index+i])];
        NSMutableDictionary *row=[@{@"vertices":vertices,@"indices":indices} mutableCopy];
        auto entry=s.surfaces.meshes.find(uint(meshes.count));
        if (entry!=s.surfaces.meshes.end()) {
            const auto &attr=entry->second;
            auto encode=[&](const Primvar &p,NSString *name) {
                auto values=[NSMutableArray array],refs=[NSMutableArray array];
                for (auto v:p.values) [values addObject:name?@[@(double(v.x)),@(double(v.y))]:xyz(v)];
                for (auto i:p.indices) [refs addObject:@(i)];
                NSMutableDictionary *record=[@{@"values":values,@"indices":refs} mutableCopy];
                if (name) record[@"name"]=name;
                return record;
            };
            if (!attr.normals.values.empty()) row[@"normals"]=encode(attr.normals,nil);
            if (!attr.uv.empty()) {
                auto sets=[NSMutableArray array];
                for (const auto &[name,uv]:attr.uv)
                    [sets addObject:encode(uv,[NSString stringWithUTF8String:name.c_str()])];
                row[@"uv_sets"]=sets;
            }
        }
        auto refinement=s.refinements.find(uint(meshes.count));
        if (refinement!=s.refinements.end()) {
            auto r=refinement->second;
            row[@"refinement"]=@{@"levels":@(r.levels),@"scheme":r.loop?@"loop":@"linear",
                @"boundary":r.pin?@"pin":@"smooth",@"seams":r.average?@"average":@"reject",
                @"normals":@[@"auto",@"smooth",@"flat",@"preserve"][r.normals],@"max_displacement":@(r.bound),
                @"target_edge_length":@(r.target),@"strategy":r.adaptive?@"adaptive":@"uniform",
                @"min_levels":@(r.minimum),@"target_edge_pixels":@(r.pixels),@"target_displacement_error":@(r.error)};
        }
        [meshes addObject:row];
    }
    for (auto &a:s.geometry.instances) {
        NSMutableDictionary *row=[@{@"mesh":@(a.mesh),@"material":@(a.material),@"mask":@(a.mask),
                    @"transform":@[xyz(a.x),xyz(a.y),xyz(a.z),xyz(a.p)]} mutableCopy];
        if (a.hidden) row[@"visibility"]=@{@"camera":@(!(a.hidden&CameraRayMask)),
            @"shadow":@(!(a.hidden&ShadowRayMask)),@"secondary":@(!(a.hidden&SecondaryRayMask))};
        [instances addObject:row];
    }
    NSMutableDictionary *root=[@{@"version":@1,@"width":@(r.width),@"height":@(r.height),@"camera":camera,
                         @"lights":lights,@"materials":materials,@"meshes":meshes,@"instances":instances} mutableCopy];
    if (!lights.count) [root removeObjectForKey:@"lights"];
    const auto &env=s.environment;
    if (env.width) {
        auto pixels=[NSMutableArray arrayWithCapacity:env.pixels.size()];
        for (auto p:env.pixels) [pixels addObject:xyz(p)];
        root[@"environment"]=@{@"width":@(env.width),@"height":@(env.height),@"pixels":pixels,
                                @"intensity":@(env.intensity),@"rotation":@(env.rotation)};
    }
    auto &atlas=s.surfaces.atlas;
    if (!atlas.images.empty()) {
        auto images=[NSMutableArray array];
        size_t count=0;
        for (auto &tex:atlas.images) {
            count+=size_t(tex.width)*tex.height;
            check(count<=1048576 && tex.address!=Udim,"USD snapshot export supports up to one megapixel of single-tile textures");
            auto pixels=[NSMutableArray array];
            uint base=atlas.offsets[tex.start];
            for (uint i=0;i<tex.width*tex.height;++i) [pixels addObject:xyz(atlas.pixels[base+i])];
            [images addObject:@{@"width":@(tex.width),@"height":@(tex.height),
                @"wrap":tex.address==Edge?@"clamp":@"repeat",@"space":tex.role==Raw?@"raw":tex.role==HDR?@"hdr":@"linear",
                @"tiles":@[@{@"number":@1001,@"pixels":pixels}]}];
        }
        root[@"textures"]=images;
    }
    NSData *data=[NSJSONSerialization dataWithJSONObject:root options:NSJSONWritingSortedKeys error:nullptr];
    check(data!=nil && data.length<=snapshotBytes,"Snapshot encoding failed or above 256 MiB");
    check(fwrite(data.bytes,1,data.length,stdout)==data.length,"Snapshot output failed");
}}
#endif
}
