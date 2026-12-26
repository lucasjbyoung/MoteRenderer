#pragma once
#include "model_io.h"
#include <numeric>
#include <fstream>
#include <deque>
#include <unordered_map>

namespace mote::exchange::obj {
using Text=std::string;
using Vec2=simd::double2;
struct Corner { int p,uv,n; };
struct Triangle {
    Corner v[3];
    unsigned group;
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
template<class T> T number(const std::conditional_t<std::is_same_v<T,double>,Text,std::string_view> &s) {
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
inline int index(std::string_view s,size_t count) {
    int i=number<int>(s);
    check(i && i>=-int(count) && i<=int(count),"Wavefront index out of range");
    return i<0?int(count)+i:i-1;
}
// Share the tokenizer with small in-memory MTL files. Bound both physical and
// continued lines before allocating, including a newline-free input.
template<class Fn> struct Lines {
    Fn &consume;
    size_t limit,row=0;
    Text line,full;
    std::vector<Text> words;

    Lines(Fn &function,size_t maxRows):consume(function),limit(maxRows) {}
    void flush() {
        check(++row<=limit,"Too many Wavefront lines");
        size_t start=row==1 && line.rfind("\xef\xbb\xbf",0)==0?3:0;
        size_t end=line.find('#',start);
        if (end!=Text::npos) line.resize(end);
        start=line.find_first_not_of(" \t\r",start);
        if (start!=Text::npos) {
            end=line.find_last_not_of(" \t\r");
            bool more=line[end]=='\\';
            full.append(line,start,end+1-start-more);
            if (more) { full+=' '; return; }
        }
        if (full.empty()) return;
        end=full.find_first_of(" \t");
        Text key=full.substr(0,end);
        start=full.find_first_not_of(" \t",end);
        Text args=start==Text::npos?"":full.substr(start,full.find_last_not_of(" \t")-start+1);
        full.clear();
        check(key.size()<=128 && (key=="f" || args.size()<=2048),"Excessive Wavefront field");
        words.clear();
        for (size_t i=0;i<args.size();) {
            size_t j=args.find_first_of(" \t\r\v\f",i);
            words.emplace_back(args,i,j-i);
            i=args.find_first_not_of(" \t\r\v\f",j);
        }
        try { consume(key,args,words); }
        catch (const std::exception &e) {
            throw std::runtime_error("Wavefront line "+std::to_string(row)+": "+e.what());
        }
    }
    void feed(const char *p,size_t n) {
        check(!memchr(p,0,n),"Expected Wavefront text");
        while (n) {
            auto e=static_cast<const char *>(memchr(p,'\n',n));
            size_t count=e?size_t(e-p):n;
            check(line.size()+full.size()+count<=65536,"Excessive Wavefront text");
            line.append(p,count);
            if (!e) break;
            flush(); line.clear();
            n-=count+1; p=e+1;
        }
    }
    void finish() {
        if (!line.empty()) flush();
        check(full.empty(),"Incomplete Wavefront continuation");
    }
};
template<class Fn> void lines(NSData *data,Fn consume) {
    Lines<Fn> reader(consume,1000000);
    reader.feed(static_cast<const char *>(data.bytes),data.length);
    reader.finish();
}

inline void active(bool (^cancelled)()) {
    check(!cancelled || !cancelled(),"Operation cancelled");
}
template<class Fn> size_t stream(const fs::path &path,bool (^cancelled)(),Fn consume) {
    check(fs::is_regular_file(path),"Expected a local OBJ file");
    size_t size=fs::file_size(path);
    check(size && size<=1024*MiB,"Expected an OBJ file up to 1 GiB");
    std::ifstream input(path,std::ios::binary);
    std::vector<char> buffer(256*1024);
    Lines<Fn> reader(consume,32000000);
    for (size_t offset=0;offset<size;) {
        active(cancelled);
        size_t count=std::min(buffer.size(),size-offset);
        check(bool(input.read(buffer.data(),count)),"Could not read OBJ file");
        reader.feed(buffer.data(),count);
        offset+=count;
    }
    check(input.peek()==EOF && !input.bad(),"OBJ file changed during import");
    reader.finish();
    return size;
}

struct InvalidPolygon : std::runtime_error { using std::runtime_error::runtime_error; };

// Ear clipping on the dominant projection. Retain the original corner indices,
// including distinct UV and normal references at a shared position.
inline std::vector<std::array<int,3>> triangulate(const std::vector<Corner> &face,
                                                 const std::vector<double3> &v,size_t &budget,size_t *warped=nullptr) {
    int n=int(face.size());
    check(n>=3 && n<=1024,"Expected 3 to 1024 polygon corners");
    if (n==3) return {{0,1,2}};
    double3 origin=v[face[0].p],normal{};
    for (int i=1;i<n-1;++i) normal+=cross(v[face[i].p]-origin,v[face[i+1].p]-origin);
    int k=std::abs(normal.x)>std::abs(normal.y)?0:1;
    if (std::abs(normal.z)>std::abs(normal[k])) k=2;
    if (std::abs(normal[k])<=1e-20) throw InvalidPolygon("Degenerate polygon");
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
        if ((j+1)%n!=i && intersects(i,i+1,j,(j+1)%n)) {
            // Opposite edges of a twisted quad can cross in projection only.
            // Require measurable 3D volume. Never split a planar bow tie.
            if (warped && n==4) {
                auto b=v[face[1].p]-origin,c=v[face[2].p]-origin,d=v[face[3].p]-origin;
                double scale=std::max({length(b),length(c),length(d)});
                if (std::abs(dot(cross(b,c),d))>1e-12*scale*scale*scale) {
                    ++*warped;
                    if (length_squared(c)<length_squared(b-d)) return {{0,1,2},{0,2,3}};
                    return {{1,2,3},{1,3,0}};
                }
            }
            throw InvalidPolygon("Self-intersecting polygon");
        }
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
        if (!clipped) throw InvalidPolygon("Cannot triangulate polygon");
    }
    if (turn(ring[0],ring[1],ring[2])<=0) throw InvalidPolygon("Degenerate polygon ear");
    result.push_back({ring[0],ring[1],ring[2]});
    return result;
}

// Reuse remap tables across parts. Only clear the entries actually touched by
// the last part, even for models with thousands of small material groups.
struct Remap {
    std::vector<uint> slots,touched;
    explicit Remap(size_t n):slots(n,UINT_MAX) {}
    uint &operator[](uint k) {
        if (slots[k]==UINT_MAX) touched.push_back(k);
        return slots[k];
    }
    void clear() {
        for (auto i:touched) slots[i]=UINT_MAX;
        touched.clear();
    }
};

struct Attribute {
    std::vector<uint> indices;
    std::vector<float> values;
    uint previous=0;
    void add(uint &slot,double3 v,uint width=3) {
        if (slot==UINT_MAX) {
            slot=uint(values.size()/width);
            for (uint i=0;i<width;++i) values.push_back(float(v[i]));
        }
        indices.push_back(slot-previous);
        previous=slot;
    }
    NSDictionary *pack(PackedArrays &storage,uint width) const {
        return @{@"values":storage.pack(values,width),@"indices":storage.pack(indices,1,true)};
    }
};

// Most smoothed points belong to just one group. Keep a sparse lookup for
// creases and accumulate across object/UV/material splits in file order.
struct Sums {
    struct Entry { uint group=0,index=0; };
    std::vector<Entry> first;
    std::unordered_map<uint64_t,uint> other;
    std::vector<double3> values;
    uint slot(int p,uint group) {
        if (size_t(p)>=first.size()) first.resize(p+1);
        auto &entry=first[p];
        if (entry.group==group) return entry.index;
        uint index=uint(values.size());
        if (!entry.group) entry={group,index};
        else {
            auto result=other.emplace((uint64_t(group)<<32)|uint(p),index);
            if (!result.second) return result.first->second;
        }
        check(index<8000000,"Too many smoothing group entries");
        values.push_back(double3{});
        return index;
    }
};

struct Reader {
    Model &model;
    std::vector<double3> positions,normals;
    std::vector<Vec2> uv;
    std::map<Text,Paint> paints;
    std::map<Text,unsigned> ids;
    std::set<Text> skipped,libraries,objects;
    std::map<std::tuple<Text,unsigned,bool>,std::deque<Triangle>> parts;
    Sums sums;
    size_t discarded=0,warped=0,rejected=0;
    bool wavefront=false;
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
        for (std::string_view word:words) {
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
        try { appendFace(face); }
        catch (const InvalidPolygon &) {
            // Never guess the interior of a crossing or collapsed boundary.
            // Syntax, index, resource and complexity failures are still fatal.
            ++faces;
            ++rejected;
        }
    }
    // Native polygon readers share winding, UVs and area-weighted smoothing
    // without writing intermediate OBJ text or loading a material library.
    void appendFace(const std::vector<Corner> &face) {
        auto ears=triangulate(face,positions,budget,wavefront?&warped:nullptr);
        check((triangles+=ears.size())<=(wavefront?8000000u:250000u),"Too many mesh triangles");
        ++faces;
        unsigned mat=paint(material);
        std::deque<Triangle> *group=nullptr;
        for (auto ix:ears) {
            auto a=face[ix[0]],b=face[ix[1]],c=face[ix[2]];
            double3 n=cross(positions[b.p]-positions[a.p],positions[c.p]-positions[a.p]);
            if (wavefront) {
                auto point=[&](int i) {
                    auto p=positions[i];
                    return vec(float(p.x),float(p.y),float(p.z));
                };
                auto p=point(a.p);
                float area2=length_squared(cross(point(b.p)-p,point(c.p)-p));
                check(std::isfinite(area2),"Nonfinite triangle");
                if (area2<=1e-24f || length_squared(n)<=1e-24) { ++discarded; continue; }
            }
            check(std::isfinite(length_squared(n)) && length_squared(n)>1e-24,"Invalid or degenerate mesh triangle");
            if (!group) {
                objects.insert(object);
                group=&parts[{object,mat,face[0].uv>=0}];
                check(parts.size()<=16384,"Too many OBJ parts");
            }
            unsigned sg=flat?0:smooth?1:smoothing;
            if (sg) for (auto i:{a,b,c}) {
                uint slot=sums.slot(i.p,sg);
                sums.values[slot]+=n;
            }
            group->push_back({{a,b,c},sg});
        }
    }
    double3 faceNormal(const Triangle &tri) const {
        double3 a=positions[tri.v[0].p];
        return cross(positions[tri.v[1].p]-a,positions[tri.v[2].p]-a);
    }
    NSMutableDictionary *packedMesh(const std::deque<Triangle> &part,bool hasUV,Remap &points,
                                    Remap &coords,Remap &normalSlots,PackedArrays &storage,bool (^stop)()) {
        Attribute v,t,n;
        for (const auto &tri:part) {
            if ((v.indices.size()&16383)==0) active(stop);
            uint faceSlot=UINT_MAX;
            for (auto c:tri.v) {
                auto &slot=points[c.p];
                if (slot==UINT_MAX) model.bounds.include(positions[c.p]);
                v.add(slot,positions[c.p]);
                if (hasUV) t.add(coords[c.uv],double3{uv[c.uv].x,uv[c.uv].y,0},2);
                if (flat) continue;
                if (!smooth && c.n>=0) {
                    n.add(normalSlots[c.n],normals[c.n]);
                } else {
                    if (tri.group) {
                        uint index=sums.slot(c.p,tri.group);
                        auto value=sums.values[index];
                        if (length_squared(value)>=1e-24) {
                            n.add(normalSlots[uint(normals.size())+index],normalize(value));
                            continue;
                        }
                    }
                    n.add(faceSlot,normalize(faceNormal(tri)));
                }
            }
        }
        points.clear(); coords.clear(); normalSlots.clear();
        active(stop);
        auto position=v.pack(storage,3);
        NSMutableDictionary *mesh=[@{@"vertices":position[@"values"],@"indices":position[@"indices"]} mutableCopy];
        if (hasUV) {
            NSMutableDictionary *st=[t.pack(storage,2) mutableCopy];
            st[@"name"]=@"st";
            mesh[@"uv_sets"]=@[st];
        }
        if (!flat) mesh[@"normals"]=n.pack(storage,3);
        model.vertices+=v.values.size()/3;
        model.triangles+=part.size();
        return mesh;
    }
    NSMutableDictionary *plainMesh(const std::deque<Triangle> &faces,bool hasUV,bool pointNormals) {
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
                auto value=tri.group?sums.values[sums.slot(c.p,tri.group)]:faceNormal(tri);
                if (!smooth && c.n>=0) value=normals[c.n];
                if (length_squared(value)<1e-24) value=faceNormal(tri);
                else if (pointNormals) normalSlot[c.p]=int(n.count);
                [ni addObject:@(n.count)]; [n addObject:components3(normalize(value))];
            }
        }
        model.reserveGeometry(v.count,faces.size());
        NSMutableDictionary *mesh=[@{@"vertices":v,@"indices":ix} mutableCopy];
        if (hasUV) mesh[@"uv_sets"]=@[@{@"name":@"st",@"values":t,@"indices":ti}];
        if (n.count) mesh[@"normals"]=@{@"values":n,@"indices":ni};
        return mesh;
    }
    // A reader with one normal per point may reuse the first normal index.
    // OBJ keeps independent corner normals and smoothing groups.
    void emit(bool pointNormals=false,bool (^stop)()=nil) {
        bool packed=wavefront && triangles-discarded>65536;
        PackedArrays storage;
        Remap points(packed?positions.size():0),coords(packed?uv.size():0);
        Remap normalSlots(packed && !flat?normals.size()+sums.values.size():0);
        if (wavefront) model.extra[@"packed"]=@(packed);
        std::map<unsigned,unsigned> untextured;
        for (auto &[key,faces]:parts) {
            active(stop);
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
            auto mesh=packed?packedMesh(faces,hasUV,points,coords,normalSlots,storage,stop)
                            :plainMesh(faces,hasUV,pointNormals);
            NSString *name=[NSString stringWithFormat:@"%@ · %@",studio::label(label),model.names[mat]];
            model.instance(name,unsigned(model.meshes.count),mat);
            [model.meshes addObject:mesh];
            faces.clear();
        }
    }
    NSDictionary *read(bool (^stop)()) {
        wavefront=true;
        budget=256000000;
        size_t bytes=stream(model.source,stop,[&](const Text &key,Text args,const std::vector<Text> &w) {
            if (key=="v" || key=="vn") {
                check(w.size()>=3 && positions.size()+normals.size()<12000000,"Invalid or excessive OBJ vertex data");
                double3 p={number<double>(w[0]),number<double>(w[1]),number<double>(w[2])};
                if (key=="v") {
                    check(positions.size()<8000000,"Too many OBJ positions");
                    if (w.size()>3) skipped.insert("vertex weights or colours");
                    positions.push_back(model.point(p));
                } else {
                    check(w.size()==3 && length_squared(p)>0 && std::isfinite(length_squared(p)),"Invalid OBJ normal");
                    normals.push_back(studio::axes(normalize(p),model.zUp));
                }
            } else if (key=="vt") {
                check(!w.empty() && w.size()<=3 && uv.size()<8000000,"Invalid OBJ texture coordinates");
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
        emit(false,stop);
        active(stop);
        model.extra[@"source_bytes"]=@(bytes);
        model.extra[@"discarded_triangles"]=@(discarded);
        model.extra[@"reader"]=@"OBJ";
        model.extra[@"skipped_polygons"]=@(rejected);
        if (rejected) [model.warnings addObject:[NSString stringWithFormat:@"Omitted %zu invalid polygon boundaries. Check for holes.",rejected]];
        model.extra[@"warped_quads"]=@(warped);
        if (warped) [model.warnings addObject:[NSString stringWithFormat:@"Split %zu twisted quads on the shorter diagonal.",warped]];
        if (discarded) [model.warnings addObject:[NSString stringWithFormat:@"Discarded %zu collapsed triangles.",discarded]];
        // Release parser storage before expanding the snapshot for validation.
        parts.clear(); sums=Sums{};
        std::vector<double3>().swap(positions); std::vector<double3>().swap(normals); std::vector<Vec2>().swap(uv);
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
