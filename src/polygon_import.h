// SPDX-License-Identifier: Apache-2.0
#pragma once
#include "wavefront.h"
#include <string_view>

namespace mote::exchange::polygon {
using Text=std::string;
using View=std::string_view;
using Cancel=bool (^)();

inline void active(Cancel stop) {
    check(!stop || !stop(),"Mesh import cancelled");
}

// A single cursor over the already bounded model. No unaligned casts or
// dependence on machine byte order. Text numbers use the CLI decimal grammar.
struct Cursor {
    View data;
    bool binary=false,big=false;
    explicit Cursor(NSData *input):data((const char *)input.bytes,input.length) {}
    static bool space(char c) { return c==' ' || c=='\t' || c=='\r' || c=='\n'; }
    void skip() { while (!data.empty() && space(data.front())) data.remove_prefix(1); }
    Text line() {
        size_t n=data.find_first_of("\r\n");
        if (n==View::npos) n=data.size();
        check(n<=4096,"Mesh header line too long");
        Text s(data.substr(0,n));
        check(s.find('\0')==Text::npos,"Invalid mesh text");
        data.remove_prefix(n);
        if (!data.empty()) {
            bool cr=data.front()=='\r';
            data.remove_prefix(1);
            if (cr && !data.empty() && data.front()=='\n') data.remove_prefix(1);
        }
        return obj::trim(s);
    }
    View token() {
        skip();
        size_t n=0;
        while (n<data.size() && !space(data[n])) {
            check(n<128 && data[n]!='\0',"Invalid mesh token");
            ++n;
        }
        check(n>0,"Missing mesh data");
        auto result=data.substr(0,n);
        data.remove_prefix(n);
        return result;
    }
    static View magnitude(View s) {
        if (s.front()=='+') {
            s.remove_prefix(1);
            check(!s.empty() && s.front()!='-',"Invalid numeric sign");
        }
        return s;
    }
    static int64_t integer(View s) {
        check(!s.empty(),"Missing mesh integer");
        s=magnitude(s);
        int64_t v;
        auto end=s.data()+s.size();
        auto r=std::from_chars(s.data(),end,v);
        check(r.ec==std::errc() && r.ptr==end,"Invalid mesh integer");
        return v;
    }
    uint64_t bits(unsigned count) {
        check(data.size()>=count,"Truncated binary mesh");
        uint64_t n=0;
        for (unsigned i=0;i<count;++i)
            n=(n<<8)|static_cast<unsigned char>(data[big?i:count-1-i]);
        data.remove_prefix(count);
        return n;
    }
    double real(unsigned bytes=4) {
        double v;
        if (binary) {
            if (bytes==4) {
                uint32_t word=uint32_t(bits(4));
                float f;
                std::memcpy(&f,&word,4);
                v=f;
            } else {
                uint64_t word=bits(8);
                std::memcpy(&v,&word,8);
            }
        } else {
            Text s(magnitude(token()));
            check(decimal(s.c_str(),v),"Invalid mesh number");
            if (bytes==4) v=float(v);
        }
        check(std::isfinite(v),"Non-finite mesh number");
        return v;
    }
    double3 vector() { return {real(),real(),real()}; }
};

inline NSDictionary *finish(obj::Reader &mesh,NSString *reader,NSString *encoding) {
    auto &m=mesh.model;
    check(mesh.faces,"Expected a polygon mesh with faces");
    if (!mesh.smooth && mesh.normals.empty()) mesh.flat=true;
    mesh.emit(!mesh.flat);
    m.extra[@"reader"]=reader;
    m.extra[@"encoding"]=encoding;
    m.extra[@"polygons"]=@(mesh.faces);
    m.extra[@"points"]=@(m.vertices);
    [m.warnings addObject:@"Neutral diffuse shading with a fitted camera and two studio lights. Check the units and up axis."];
    return m.finish(1);
}

inline NSDictionary *readSTL(Model &m,Cancel stop) {
    Cursor in(m.input);
    obj::Reader mesh(m);
    mesh.object="STL";
    // STL does not index vertices. Weld exact coordinates only. Preserve the
    // file's winding, even for stale or zero facet normal records.
    std::map<std::array<double,3>,int> points;
    unsigned attributes=0,opposed=0;
    auto facet=[&](double3 normal,bool ascii) {
        if ((mesh.faces&1023)==0) active(stop);
        std::vector<obj::Corner> face;
        for (int j=0;j<3;++j) {
            if (ascii) check(in.token()=="vertex","Expected STL vertex");
            double3 v=in.vector();
            auto [it,created]=points.emplace(std::array<double,3>{v.x,v.y,v.z},int(points.size()));
            if (created) {
                check(points.size()<=300000,"Too many STL positions");
                mesh.positions.push_back(m.point(v));
            }
            face.push_back({it->second,-1,-1});
        }
        auto a=mesh.positions[face[0].p],b=mesh.positions[face[1].p],c=mesh.positions[face[2].p];
        if (dot(cross(b-a,c-a),studio::axes(normal,m.zUp))<0) ++opposed;
        mesh.appendFace(face);
    };
    // Some binary headers start with "solid". The exact record length wins.
    uint64_t n=0;
    if (in.data.size()>=84) {
        Cursor probe=in;
        probe.data.remove_prefix(80);
        n=probe.bits(4);
        in.binary=84+50*n==in.data.size();
    }
    if (in.binary) {
        check(n && n<=250000,"Invalid STL triangle count");
        in.data.remove_prefix(84);
        for (uint64_t i=0;i<n;++i) {
            facet(in.vector(),false);
            if (in.bits(2)) ++attributes;
        }
    } else {
        in.skip();
        unsigned solids=0;
        while (!in.data.empty()) {
            check(++solids<=16384 && in.token()=="solid","Expected ASCII STL solid or a complete binary STL");
            in.line();
            while (true) {
                auto word=in.token();
                if (word=="endsolid") { in.line(); break; }
                check(word=="facet" && in.token()=="normal","Expected STL facet normal");
                auto normal=in.vector();
                check(in.token()=="outer" && in.token()=="loop","Expected STL outer loop");
                facet(normal,true);
                check(in.token()=="endloop" && in.token()=="endfacet","Incomplete STL facet");
            }
            in.skip();
        }
        if (solids>1) [m.warnings addObject:@"Multiple STL solids were combined into one mesh."];
    }
    if (attributes) [m.warnings addObject:@"STL facet attributes and nonstandard colours were skipped."];
    if (opposed) [m.warnings addObject:@"Some STL normals oppose their triangles. Mote uses the vertex winding."];
    m.skipped[@"facet_attributes"]=@(attributes);
    m.extra[@"opposed_normals"]=@(opposed);
    return finish(mesh,@"STL",in.binary?@"binary_little_endian":@"ascii");
}

struct Scalar {
    unsigned bytes;
    bool floating,negative;
    static Scalar type(const Text &s) {
        if (s=="char" || s=="int8") return {1,false,true};
        if (s=="uchar" || s=="uint8") return {1,false,false};
        if (s=="short" || s=="int16") return {2,false,true};
        if (s=="ushort" || s=="uint16") return {2,false,false};
        if (s=="int" || s=="int32") return {4,false,true};
        if (s=="uint" || s=="uint32") return {4,false,false};
        if (s=="float" || s=="float32") return {4,true,true};
        if (s=="double" || s=="float64") return {8,true,true};
        throw std::runtime_error("Unsupported PLY property type");
    }
    double read(Cursor &in) const {
        if (floating) return in.real(bytes);
        int64_t range=int64_t(1)<<(8*bytes);
        int64_t v=in.binary?int64_t(in.bits(bytes)):Cursor::integer(in.token());
        if (in.binary && negative && v>=range/2) v-=range;
        int64_t low=negative?-range/2:0;
        check(v>=low && v<low+range,"PLY integer outside its declared type");
        return double(v);
    }
};

struct Property {
    Text name;
    Scalar size{},value{};
    int slot=-1;
};
struct Element {
    Text name;
    size_t count;
    std::vector<Property> fields;
};

inline NSDictionary *readPLY(Model &m,Cancel stop) {
    Cursor in(m.input);
    obj::Reader mesh(m);
    mesh.object="PLY";
    auto words=[](const Text &line) {
        std::istringstream src(line);
        std::vector<Text> result;
        for (Text s;src>>s;) result.push_back(s);
        return result;
    };
    check(in.line()=="ply","Missing PLY signature");
    auto format=words(in.line());
    check(format.size()==3 && format[0]=="format" && format[2]=="1.0","Expected PLY 1.0");
    in.big=format[1]=="binary_big_endian";
    in.binary=in.big || format[1]=="binary_little_endian";
    check(in.binary || format[1]=="ascii","Unsupported PLY encoding");
    std::vector<Element> elements;
    std::set<Text> names;
    std::set<int> slots;
    size_t rows=0,points=0,polygons=0,skipped=0;
    bool indices=false,colours=false;
    const std::map<Text,int> channels={{"x",0},{"y",1},{"z",2},{"nx",3},{"ny",4},{"nz",5},
        {"u",6},{"s",6},{"texture_u",6},{"v",7},{"t",7},{"texture_v",7}};
    for (unsigned line=0;;++line) {
        check(line<2048 && !in.data.empty() && m.input.length-in.data.size()<=65536,"Invalid or excessive PLY header");
        auto w=words(in.line());
        if (w.empty() || w[0]=="comment" || w[0]=="obj_info") continue;
        if (w[0]=="end_header" && w.size()==1) break;
        if (w[0]=="element" && w.size()==3) {
            auto count=Cursor::integer(w[2]);
            check(count>=0 && count<=1000000 && (rows+=count)<=1000000 && elements.size()<64 &&
                  names.insert(w[1]).second,"Invalid or repeated PLY element");
            if (w[1]=="vertex") points=size_t(count);
            if (w[1]=="face") polygons=size_t(count);
            elements.push_back({w[1],size_t(count),{}});
            continue;
        }
        check(!elements.empty() && w[0]=="property" && (w.size()==3 || (w.size()==5 && w[1]=="list")),
              "Invalid PLY property declaration");
        auto &e=elements.back();
        Property p{w.back()};
        check(e.fields.size()<128 && std::none_of(e.fields.begin(),e.fields.end(),
              [&](const Property &prior){ return prior.name==p.name; }),"Repeated or excessive PLY properties");
        p.value=Scalar::type(w[w.size()-2]);
        if (w.size()==5) {
            p.size=Scalar::type(w[2]);
            check(!p.size.floating,"Expected integer PLY list count");
        }
        if (e.name=="vertex" && channels.count(p.name)) {
            p.slot=channels.at(p.name);
            check(!p.size.bytes && slots.insert(p.slot).second,"Repeated or non-scalar PLY vertex field");
        } else if (e.name=="face" && (p.name=="vertex_indices" || p.name=="vertex_index")) {
            check(!indices && p.size.bytes && !p.value.floating,"Expected one integer PLY face list");
            indices=true;
            p.slot=8;
        } else {
            ++skipped;
            colours|=p.name=="red" || p.name=="green" || p.name=="blue" || p.name=="alpha";
        }
        e.fields.push_back(p);
    }
    check(points>0 && points<=300000 && slots.count(0) && slots.count(1) && slots.count(2),
          "Expected up to 300,000 PLY vertices with X, Y and Z");
    check(indices && polygons,"Expected PLY polygon faces. Point clouds are unsupported.");
    check(polygons<=250000,"Too many PLY faces");
    bool normals=slots.count(3),uv=slots.count(6);
    check(normals==bool(slots.count(4)) && normals==bool(slots.count(5)) &&
          uv==bool(slots.count(7)),"Incomplete PLY normal or UV set");
    std::vector<std::vector<obj::Corner>> faces;
    size_t values=0,triangles=0;
    for (auto &e:elements) {
        check(!e.fields.empty() || !e.count,"Missing PLY property definitions");
        for (size_t row=0;row<e.count;++row) {
            if ((row&1023)==0) active(stop);
            double value[8]={};
            for (auto &p:e.fields) {
                if (p.size.bytes) {
                    auto length=p.size.read(in);
                    check(length>=0 && length<=65536,"Excessive PLY property list");
                    if (p.slot==8) {
                        check(length>=3 && length<=1024 && (triangles+=size_t(length)-2)<=250000,
                              "Expected 3–1,024 PLY corners and up to 250,000 triangles");
                        faces.emplace_back();
                        faces.back().reserve(size_t(length));
                    }
                    check((values+=size_t(length))<=16000000,"Too many PLY values");
                    for (size_t i=0;i<size_t(length);++i) {
                        double index=p.value.read(in);
                        if (p.slot!=8) continue;
                        check(index>=0 && index<double(points),"PLY point index out of range");
                        int k=int(index);
                        faces.back().push_back({k,uv?k:-1,normals?k:-1});
                    }
                } else {
                    check(++values<=16000000,"Too many PLY values");
                    double v=p.value.read(in);
                    if (p.slot>=0) value[p.slot]=v;
                }
            }
            if (e.name=="vertex") {
                mesh.positions.push_back(m.point({value[0],value[1],value[2]}));
                if (uv) mesh.uv.push_back(obj::Vec2{value[6],value[7]});
                if (normals && !mesh.flat && !mesh.smooth) {
                    double3 n={value[3],value[4],value[5]};
                    check(length_squared(n)>0 && std::isfinite(length_squared(n)),"Invalid PLY normal. Try Flat normals.");
                    mesh.normals.push_back(studio::axes(normalize(n),m.zUp));
                }
            }
        }
    }
    if (!in.binary) in.skip();
    check(in.data.empty(),"Trailing PLY data");
    for (const auto &face:faces) {
        if ((mesh.faces&1023)==0) active(stop);
        mesh.appendFace(face);
    }
    if (skipped) [m.warnings addObject:colours?@"PLY colours and other extra properties were skipped.":@"Extra PLY properties were skipped."];
    if (!normals && !mesh.smooth && !mesh.flat) [m.warnings addObject:@"No vertex normals. Using flat faces."];
    m.skipped[@"properties"]=@(skipped);
    m.extra[@"source_points"]=@(points);
    m.extra[@"vertex_normals"]=@(normals);
    m.extra[@"vertex_uvs"]=@(uv);
    return finish(mesh,@"PLY",studio::label(format[1]));
}
}
