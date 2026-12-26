#pragma once
#include "model_io.h"
#include <numeric>

namespace mote::exchange::obj {
using Text=std::string;
using Vec2=simd::double2;
struct Corner { int p,uv,n; };
struct Triangle {
    Corner v[3];
    unsigned group;
    double3 normal;
};
struct Paint {
    double3 kd={.65,.65,.65};
    fs::path map;
    bool clamp=false;
};

inline Text trim(Text s) {
    auto start=s.find_first_not_of(" \t\r\n");
    return start==Text::npos?"":s.substr(start,s.find_last_not_of(" \t\r\n")-start+1);
}
inline Text pathText(Text s) {
    if (s.size()>1 && s.front()=='"' && s.back()=='"') s=s.substr(1,s.size()-2);
    return s;
}
template<class T> T number(const Text &s) {
    T value{};
    auto first=s.data(),end=first+s.size();
    if (first!=end && *first=='+') {
        ++first;
        check(first!=end && *first!='-',"Invalid Wavefront sign");
    }
    if constexpr (std::is_same_v<T,double>) {
        check(decimal(first,value),"Invalid Wavefront number");
    } else {
        auto r=std::from_chars(first,end,value);
        check(r.ec==std::errc() && r.ptr==end,"Invalid Wavefront index");
    }
    return value;
}
inline int index(const Text &s,size_t count) {
    int i=number<int>(s);
    check(i && i>=-int(count) && i<=int(count),"Wavefront index out of range");
    return i<0?int(count)+i:i-1;
}
template<class Fn> void lines(NSData *data,Fn consume) {
    Text raw((const char *)data.bytes,data.length);
    check(raw.find('\0')==Text::npos,"Expected Wavefront text");
    if (raw.rfind("\xef\xbb\xbf",0)==0) raw.erase(0,3);
    std::istringstream input(raw);
    Text line,full;
    size_t row=0;
    while (std::getline(input,line)) {
        ++row;
        check(line.size()+full.size()<=65536 && row<=1000000,"Excessive Wavefront text");
        line=trim(line.substr(0,line.find('#')));
        if (!line.empty() && line.back()=='\\') { full+=line.substr(0,line.size()-1)+" "; continue; }
        line=trim(full+line); full.clear();
        if (line.empty()) continue;
        auto end=line.find_first_of(" \t");
        Text key=line.substr(0,end),args=end==Text::npos?"":trim(line.substr(end));
        check(key.size()<=128 && (key=="f" || args.size()<=2048),"Excessive Wavefront field");
        std::istringstream stream(args);
        std::vector<Text> words;
        for (Text w;stream>>w;) words.push_back(w);
        try { consume(key,args,words); }
        catch (const std::exception &e) {
            throw std::runtime_error("Wavefront line "+std::to_string(row)+": "+e.what());
        }
    }
    check(full.empty(),"Incomplete Wavefront continuation");
}

// Ear clipping on the dominant projection. Retain the original corner indices,
// including distinct UV and normal references at a shared position.
inline std::vector<std::array<int,3>> triangulate(const std::vector<Corner> &face,
                                                 const std::vector<double3> &v,size_t &budget) {
    int n=int(face.size());
    check(n>=3 && n<=1024,"Expected 3 to 1024 polygon corners");
    if (n==3) return {{0,1,2}};
    double3 origin=v[face[0].p],normal{};
    for (int i=1;i<n-1;++i) normal+=cross(v[face[i].p]-origin,v[face[i+1].p]-origin);
    int k=std::abs(normal.x)>std::abs(normal.y)?0:1;
    if (std::abs(normal.z)>std::abs(normal[k])) k=2;
    check(std::abs(normal[k])>1e-20,"Degenerate polygon");
    double winding=normal[k]>0?1:-1;
    std::vector<Vec2> p;
    for (auto c:face) {
        auto delta=v[c.p]-origin;
        p.push_back(Vec2{delta[(k+1)%3],delta[(k+2)%3]});
    }
    auto turn=[&](int a,int b,int c) {
        check(budget>0,"Excessive polygon complexity"); --budget;
        auto x=p[b]-p[a],y=p[c]-p[a];
        return winding*(x.x*y.y-x.y*y.x);
    };
    auto intersects=[&](int a,int b,int c,int d) {
        auto inBox=[&](int x,int y,int z) {
            return dot(p[z]-p[x],p[z]-p[y])<=0;
        };
        double u=turn(a,b,c),v=turn(a,b,d),w=turn(c,d,a),t=turn(c,d,b);
        return (u==0 && inBox(a,b,c)) || (v==0 && inBox(a,b,d)) ||
               (w==0 && inBox(c,d,a)) || (t==0 && inBox(c,d,b)) || (u*v<0 && w*t<0);
    };
    for (int i=0;i<n;++i) for (int j=i+2;j<n;++j)
        if ((j+1)%n!=i) check(!intersects(i,i+1,j,(j+1)%n),"Self-intersecting polygon");
    std::vector<int> ring(n);
    std::iota(ring.begin(),ring.end(),0);
    std::vector<std::array<int,3>> result;
    while (ring.size()>3) {
        bool clipped=false;
        size_t count=ring.size();
        for (size_t j=0;j<count;++j) {
            int a=ring[j],b=ring[(j+1)%count],c=ring[(j+2)%count];
            if (turn(a,b,c)<=0) continue;
            bool empty=true;
            for (int i:ring) if (i!=a && i!=b && i!=c &&
                    turn(a,b,i)>=0 && turn(b,c,i)>=0 && turn(c,a,i)>=0) { empty=false; break; }
            if (!empty) continue;
            result.push_back({a,b,c});
            ring.erase(ring.begin()+((j+1)%count)); clipped=true; break;
        }
        check(clipped,"Cannot triangulate polygon");
    }
    check(turn(ring[0],ring[1],ring[2])>0,"Degenerate polygon ear");
    result.push_back({ring[0],ring[1],ring[2]});
    return result;
}

struct Reader {
    Model &model;
    std::vector<double3> positions,normals;
    std::vector<Vec2> uv;
    std::map<Text,Paint> paints;
    std::map<Text,unsigned> ids;
    std::set<Text> skipped,libraries,objects;
    std::map<std::tuple<Text,unsigned,bool>,std::vector<Triangle>> parts;
    std::map<std::pair<int,unsigned>,double3> sums;
    size_t budget=32000000,faces=0,triangles=0;
    unsigned smoothing=0;
    Text object="Mesh",material;
    bool flat,smooth;
    Reader(Model &m):model(m),flat([m.options[@"normals"] isEqual:@"flat"]),
                     smooth([m.options[@"normals"] isEqual:@"smooth"]) {}

    void library(Text file) {
        if (!libraries.insert(file).second) return;
        check(libraries.size()<=64,"Too many MTL libraries");
        auto path=localName(studio::label(file));
        auto entry=[NSMutableDictionary dictionary];
        NSData *data=model.resource(path,@[@".mtl"],entry);
        if (!data) {
            [model.warnings addObject:@"An MTL library is missing or outside the model folder."];
            return;
        }
        Paint *paint=nullptr;
        lines(data,[&](const Text &key,Text args,const std::vector<Text> &words) {
            if (key=="newmtl") {
                check(!args.empty() && paints.size()<4096,"Missing or excessive MTL materials");
                check(paints.count(args)==0,"Duplicate MTL definition");
                paint=&paints[args];
            } else if (key=="Kd" && paint) {
                check(words.size()==1 || words.size()==3,"Expected one or three Kd components");
                for (int i=0;i<3;++i) {
                    double c=number<double>(words[i%words.size()]);
                    check(c>=0 && c<=1,"Kd outside [0,1]");
                    paint->kd[i]=[model.options[@"colour_space"] isEqual:@"srgb"]?decodeSrgb(float(c)):c;
                }
            } else if (key=="map_Kd" && paint) {
                if (words.size()>2 && words[0]=="-clamp") {
                    check(words[1]=="on" || words[1]=="off","Invalid map clamp");
                    paint->clamp=words[1]=="on";
                    args=trim(args.substr(args.find(words[1],6)+words[1].size()));
                }
                if (args.rfind("-",0)==0) { skipped.insert("map_Kd options"); return; }
                auto relative=localName(studio::label(pathText(args)));
                paint->map=path.parent_path()/relative;
            } else skipped.insert("MTL "+key);
        });
    }
    unsigned paint(const Text &key) {
        if (ids.count(key)) return ids[key];
        check(ids.size()<4096,"Too many OBJ materials");
        unsigned id=unsigned(ids.size());
        ids[key]=id;
        if (!key.empty() && !paints.count(key)) [model.warnings addObject:@"Undefined materials use a neutral diffuse colour."];
        Paint paint=paints.count(key)?paints.at(key):Paint{};
        NSMutableDictionary *m=[@{@"kind":@"diffuse",@"color":components3(paint.kd)} mutableCopy];
        if (!paint.map.empty()) {
            auto t=model.image(id,studio::label(paint.map.string()),paint.map,nil,false,paint.clamp?@"clamp":@"repeat");
            if (t) m[@"maps"]=@{@"color":t};
        }
        [model.names addObject:key.empty()?@"Default":studio::label(key)];
        [model.materials addObject:m];
        return id;
    }
    void polygon(const std::vector<Text> &words) {
        std::vector<Corner> face;
        for (const auto &word:words) {
            size_t a=word.find('/'),b=a==Text::npos?a:word.find('/',a+1);
            Corner c{index(word.substr(0,a),positions.size()),-1,-1};
            if (a!=Text::npos) {
                if (b!=a+1) c.uv=index(word.substr(a+1,b-a-1),uv.size());
                if (b!=Text::npos) c.n=index(word.substr(b+1),normals.size());
            }
            check(face.empty() || ((c.uv<0)==(face.front().uv<0) && (c.n<0)==(face.front().n<0)),
                  "Inconsistent OBJ face corners");
            face.push_back(c);
        }
        appendFace(face);
    }
    // Native polygon readers share winding, UVs and area-weighted smoothing
    // without writing intermediate OBJ text or loading a material library.
    void appendFace(const std::vector<Corner> &face) {
        auto ears=triangulate(face,positions,budget);
        check((triangles+=ears.size())<=250000,"Too many mesh triangles");
        ++faces;
        objects.insert(object);
        unsigned mat=paint(material);
        auto &group=parts[{object,mat,face[0].uv>=0}];
        check(parts.size()<=16384,"Too many OBJ parts");
        for (auto ix:ears) {
            auto a=face[ix[0]],b=face[ix[1]],c=face[ix[2]];
            double3 n=cross(positions[b.p]-positions[a.p],positions[c.p]-positions[a.p]);
            check(std::isfinite(length_squared(n)) && length_squared(n)>1e-24,"Invalid or degenerate mesh triangle");
            unsigned sg=flat?0:smooth?1:smoothing;
            if (sg) for (auto i:{a,b,c}) sums[{i.p,sg}]+=n;
            group.push_back({{a,b,c},sg,n});
        }
    }
    // A reader with one normal per point may reuse the first normal index.
    // OBJ keeps independent corner normals and smoothing groups.
    void emit(bool pointNormals=false) {
        std::map<unsigned,unsigned> untextured;
        for (const auto &[key,faces]:parts) {
            auto [label,mat,hasUV]=key;
            if (!hasUV && model.materials[mat][@"maps"]) {
                if (!untextured.count(mat)) {
                    NSMutableDictionary *copy=[model.materials[mat] mutableCopy];
                    [copy removeObjectForKey:@"maps"];
                    untextured[mat]=unsigned(model.materials.count);
                    [model.materials addObject:copy];
                    [model.names addObject:[model.names[mat] stringByAppendingString:@" (no UV)"]];
                    [model.warnings addObject:@"Unmapped faces use untextured colour."];
                }
                mat=untextured[mat];
            }
            auto v=[NSMutableArray array],ix=[NSMutableArray array],t=[NSMutableArray array],ti=[NSMutableArray array];
            auto n=[NSMutableArray array],ni=[NSMutableArray array];
            std::map<int,unsigned> vertices,coords;
            std::vector<int> normalSlot;
            if (pointNormals) normalSlot.assign(positions.size(),-1);
            for (auto &tri:faces) for (auto c:tri.v) {
                if (!vertices.count(c.p)) {
                    vertices[c.p]=unsigned(v.count);
                    [v addObject:components3(positions[c.p])];
                    model.bounds.include(positions[c.p]);
                }
                [ix addObject:@(vertices[c.p])];
                if (hasUV) {
                    if (!coords.count(c.uv)) {
                        coords[c.uv]=unsigned(t.count);
                        [t addObject:@[@(uv[c.uv].x),@(uv[c.uv].y)]];
                    }
                    [ti addObject:@(coords[c.uv])];
                }
                if (!flat) {
                    if (pointNormals && normalSlot[c.p]>=0) {
                        [ni addObject:@(normalSlot[c.p])];
                        continue;
                    }
                    auto value=tri.group?sums.at({c.p,tri.group}):tri.normal;
                    if (!smooth && c.n>=0) value=normals[c.n];
                    if (length_squared(value)<1e-24) value=tri.normal;
                    else if (pointNormals) normalSlot[c.p]=int(n.count);
                    [ni addObject:@(n.count)]; [n addObject:components3(normalize(value))];
                }
            }
            model.reserveGeometry(v.count,faces.size());
            NSMutableDictionary *mesh=[@{@"vertices":v,@"indices":ix} mutableCopy];
            if (hasUV) mesh[@"uv_sets"]=@[@{@"name":@"st",@"values":t,@"indices":ti}];
            if (n.count) mesh[@"normals"]=@{@"values":n,@"indices":ni};
            NSString *name=[NSString stringWithFormat:@"%@ · %@",studio::label(label),model.names[mat]];
            model.instance(name,unsigned(model.meshes.count),mat);
            [model.meshes addObject:mesh];
        }
    }
    NSDictionary *read() {
        lines(model.input,[&](const Text &key,Text args,const std::vector<Text> &w) {
            if (key=="v" || key=="vn") {
                check(w.size()>=3 && positions.size()+normals.size()<900000,"Invalid or excessive OBJ vertex data");
                double3 p={number<double>(w[0]),number<double>(w[1]),number<double>(w[2])};
                if (key=="v") {
                    check(positions.size()<300000,"Too many OBJ positions");
                    if (w.size()>3) skipped.insert("vertex weights or colours");
                    positions.push_back(model.point(p));
                } else {
                    check(w.size()==3 && length_squared(p)>0 && std::isfinite(length_squared(p)),"Invalid OBJ normal");
                    normals.push_back(studio::axes(normalize(p),model.zUp));
                }
            } else if (key=="vt") {
                check(!w.empty() && w.size()<=3 && uv.size()<750000,"Invalid OBJ texture coordinates");
                uv.push_back(Vec2{number<double>(w[0]),w.size()>1?number<double>(w[1]):0});
            } else if (key=="mtllib") {
                check(!w.empty(),"Missing material library");
                if (args.front()=='"' || (w.size()>1 && w[0].find(".mtl")==Text::npos)) library(pathText(args));
                else for (auto &file:w) library(file);
            } else if (key=="o" || key=="g") object=args.empty()?"Mesh":args;
            else if (key=="usemtl") material=args;
            else if (key=="s") smoothing=args=="off"?0:args=="on"?1:number<unsigned>(args);
            else if (key=="f") polygon(w);
            else skipped.insert(key);
            check(skipped.size()<=1024,"Too many unknown Wavefront statements");
        });
        emit();
        auto keys=[NSMutableArray array];
        for (auto &key:skipped) [keys addObject:studio::label(key)];
        model.skipped[@"statements"]=keys;
        model.extra[@"polygons"]=@(faces);
        [model.warnings addObject:@"MTL colours and maps use diffuse shading. A fitted camera and two studio lights are provided."];
        if (keys.count) [model.warnings addObject:@"Unsupported OBJ or MTL statements were skipped."];
        return model.finish(unsigned(objects.size()));
    }
};
}
