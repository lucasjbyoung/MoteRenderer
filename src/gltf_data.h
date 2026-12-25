#pragma once
#include "model_io.h"

// glTF 2.0 storage and typed JSON access. Buffer ranges are relative to the
// declared view, never to spare GLB padding or the rest of the containing file.
namespace mote::exchange::gltf {
inline NSDictionary *record(id v) {
    check([v isKindOfClass:NSDictionary.class],"Expected glTF object");
    return v;
}
inline NSArray *list(id v,size_t size=0) {
    check([v isKindOfClass:NSArray.class] && (!size || [v count]==size),"Invalid glTF array");
    return v;
}
inline NSString *str(id v) {
    check([v isKindOfClass:NSString.class],"Expected glTF string");
    return v;
}
inline double scalar(id v) {
    check([v isKindOfClass:NSNumber.class] && CFGetTypeID((__bridge CFTypeRef)v)!=CFBooleanGetTypeID(),"Expected glTF number");
    double x=[v doubleValue];
    check(std::isfinite(x) && std::abs(x)<=FLT_MAX,"Invalid glTF number");
    return x;
}
inline unsigned index(id v) {
    double x=scalar(v);
    check(x>=0 && x<=UINT_MAX && x==floor(x),"Invalid glTF integer");
    return unsigned(x);
}
inline bool flag(id v) {
    check([v isKindOfClass:NSNumber.class] && CFGetTypeID((__bridge CFTypeRef)v)==CFBooleanGetTypeID(),"Expected glTF boolean");
    return [v boolValue];
}
inline double factor(id v) {
    double x=scalar(v);
    check(x>=0 && x<=1,"Invalid glTF material factor");
    return x;
}
inline NSDictionary *at(NSArray *items,unsigned i) {
    check(i<items.count,"glTF index out of bounds");
    return record(items[i]);
}
inline NSString *label(NSDictionary *d,NSString *fallback) {
    NSString *name=str(d[@"name"]?:fallback);
    check(name.length<=512,"Long glTF name");
    return name.length?name:fallback;
}
inline double3 xyz(id value) {
    auto v=list(value,3);
    return {scalar(v[0]),scalar(v[1]),scalar(v[2])};
}
inline unsigned little(const uint8_t *p,size_t size=4) {
    unsigned n=0;
    for (size_t i=0;i<size;++i) n|=unsigned(p[i])<<(i*8);
    return n;
}
inline NSData *embedded(NSString *uri,bool image) {
    NSRange split=[uri rangeOfString:@","];
    check(split.location!=NSNotFound && split.location<100,"Invalid glTF data URI");
    auto head=[uri substringToIndex:split.location];
    NSArray *headers=image?@[@"data:image/png;base64",@"data:image/jpeg;base64"]:
                            @[@"data:application/octet-stream;base64",@"data:application/gltf-buffer;base64"];
    check([headers containsObject:head],"Unsupported glTF data URI");
    NSData *bytes=[[NSData alloc] initWithBase64EncodedString:[uri substringFromIndex:split.location+1] options:0];
    check(bytes.length,"Invalid embedded glTF data");
    return bytes;
}
inline fs::path relative(NSString *uri) {
    check(uri.length<=4096 && ![uri containsString:@"?"] && ![uri containsString:@"#"],"Unsupported glTF URI");
    return localName(uri.stringByRemovingPercentEncoding);
}
struct Span { const uint8_t *data; size_t length,offset,stride; };
struct Accessor {
    const uint8_t *data;
    size_t count,width,step;
    unsigned type;
    bool normalized;
    double get(size_t i,size_t component=0) const {
        auto p=data+step*i+width*component;
        auto bits=little(p,width);
        if (type==5126) {
            float f;
            std::memcpy(&f,&bits,4);
            check(std::isfinite(f),"Non-finite glTF vertex data");
            return f;
        }
        return normalized?double(bits)/(width==1?255.:65535.):bits;
    }
    double3 vector(size_t i) const { return {get(i),get(i,1),get(i,2)}; }
};

struct Document {
    Model &model;
    NSDictionary *root;
    NSMutableArray *buffers=[NSMutableArray array];
    size_t imageBudget=64*MiB;
    NSMutableDictionary *embeddedImages=[NSMutableDictionary dictionary];
    explicit Document(Model &m):model(m) {
        NSData *json=m.input,*binary=nil;
        if ([studio::label(m.source.extension().string()).lowercaseString isEqual:@".glb"]) {
            auto p=(const uint8_t *)json.bytes;
            size_t end=json.length;
            check(end>=20 && little(p)==0x46546c67 && little(p+4)==2 && little(p+8)==end,"Bad GLB 2.0 header");
            size_t chunk=0;
            for (size_t offset=12;offset<end;++chunk) {
                check(end-offset>=8 && chunk<4096,"Invalid GLB chunk header");
                unsigned length=little(p+offset),tag=little(p+offset+4);
                offset+=8;
                check(length%4==0 && length<=end-offset,"Invalid GLB chunk length");
                if (chunk==0) {
                    check(tag==0x4e4f534a && length,"Expected JSON as first GLB chunk");
                    json=[m.input subdataWithRange:NSMakeRange(offset,length)];
                } else if (tag==0x004e4942) {
                    check(chunk==1 && length,"Unexpected GLB binary chunk");
                    binary=[m.input subdataWithRange:NSMakeRange(offset,length)];
                } else {
                    check(tag!=0x4e4f534a,"Duplicate GLB JSON chunk");
                    [m.warnings addObject:@"An unknown GLB chunk was skipped."];
                }
                offset+=length;
            }
        }
        root=record([NSJSONSerialization JSONObjectWithData:json options:0 error:nullptr]);
        auto asset=record(root[@"asset"]);
        check([str(asset[@"version"]) isEqual:@"2.0"] && [str(asset[@"minVersion"]?:@"2.0") isEqual:@"2.0"],
              "Expected glTF 2.0");
        auto required=list(root[@"extensionsRequired"]?:@[]);
        auto used=list(root[@"extensionsUsed"]?:@[]);
        check(used.count<=256 && required.count<=256,"Excessive glTF extensions");
        for (id name:required)
            check([str(name) isEqual:@"KHR_texture_transform"] && [used containsObject:name],
                  "Unsupported or undeclared required glTF extension");
        auto ignored=[NSMutableArray array];
        for (id name:used) {
            check(str(name).length<256,"Invalid glTF extension name");
            if (![name isEqual:@"KHR_texture_transform"]) [ignored addObject:name];
        }
        if (ignored.count) {
            m.skipped[@"extensions"]=ignored;
            [m.warnings addObject:@"Unrecognised optional extensions use core glTF fallback data."];
        }
        auto specs=list(root[@"buffers"]);
        check(specs.count && specs.count<=512,"Missing or excessive glTF buffers");
        size_t total=0;
        for (id item:specs) {
            auto d=record(item);
            size_t count=index(d[@"byteLength"]);
            check(count && count<=64*MiB-total,"glTF buffer budget exceeded"); total+=count;
            NSData *data;
            if (d[@"uri"]) {
                NSString *uri=str(d[@"uri"]);
                if ([uri hasPrefix:@"data:"]) data=embedded(uri,false);
                else data=m.resource(relative(uri),@[@".bin"],[NSMutableDictionary dictionary]);
            } else {
                check(buffers.count==0 && binary && binary.length>=count && binary.length-count<=3,"Invalid GLB buffer");
                data=[binary subdataWithRange:NSMakeRange(0,count)];
                binary=nil;
            }
            check(data.length>=count,"Missing, outside or truncated glTF buffer");
            [buffers addObject:data.length==count?data:[data subdataWithRange:NSMakeRange(0,count)]];
        }
        check(!binary,"Unreferenced GLB binary chunk");
    }
    NSDictionary *entry(NSString *key,unsigned i) const { return at(list(root[key]),i); }
    Span view(id reference) const {
        auto spec=entry(@"bufferViews",index(reference));
        unsigned n=index(spec[@"buffer"]);
        check(n<buffers.count,"Invalid glTF buffer reference");
        NSData *data=buffers[n];
        size_t length=index(spec[@"byteLength"]),offset=index(spec[@"byteOffset"]?:@0);
        unsigned step=index(spec[@"byteStride"]?:@0);
        check(length && offset<=data.length && length<=data.length-offset &&
              (!step || (step>=4 && step<=252 && step%4==0)),"Invalid glTF buffer view");
        return {(const uint8_t *)data.bytes+offset,length,offset,step};
    }
    Accessor accessor(id ref,unsigned arity) const {
        auto a=entry(@"accessors",index(ref));
        check(!a[@"sparse"],"Sparse accessors are unsupported");
        check([str(a[@"type"]) isEqual:(arity==1?@"SCALAR":arity==2?@"VEC2":@"VEC3")],"Unexpected glTF accessor shape");
        auto span=view(a[@"bufferView"]);
        size_t count=index(a[@"count"]),offset=index(a[@"byteOffset"]?:@0);
        unsigned t=index(a[@"componentType"]);
        bool norm=flag(a[@"normalized"]?:@NO),small=t==5121 || t==5123;
        if (arity==1) check((small || t==5125) && !norm && !span.stride,"Invalid glTF triangle index format");
        else check((t==5126 && !norm) || (arity==2 && small && norm),"Unsupported glTF vertex format");
        size_t width=t==5121?1:t==5123?2:4;
        size_t bytes=width*arity,step=span.stride?:bytes;
        check(count && count<=(arity==1?750000:300000) && offset%width==0 &&
              (span.offset+offset)%width==0 && step>=bytes && step%width==0 &&
              offset<=span.length && bytes<=span.length-offset && count-1<=(span.length-offset-bytes)/step,
              "Invalid glTF accessor range or alignment");
        return {span.data+offset,count,width,step,t,norm};
    }
};
}
