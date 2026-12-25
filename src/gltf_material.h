#pragma once
#include "gltf_data.h"

namespace mote::exchange::gltf {
// glTF coordinates start at the top. Transform in that chart before
// converting to the renderer's bottom-origin UVs.
struct Placement {
    unsigned set=0;
    double x=0,y=0,sx=1,sy=1,angle=0;
    bool active=false;
    void read(NSDictionary *info,bool apply) {
        if (!info) return;
        auto base=index(record(info)[@"texCoord"]?:@0);
        id ext=record(info[@"extensions"]?:@{})[@"KHR_texture_transform"];
        set=base;
        if (ext) {
            auto t=record(ext);
            if (t[@"texCoord"]) set=index(t[@"texCoord"]);
            auto offset=list(t[@"offset"]?:@[@0,@0],2),scale=list(t[@"scale"]?:@[@1,@1],2);
            x=scalar(offset[0]); y=scalar(offset[1]);
            sx=scalar(scale[0]); sy=scalar(scale[1]);
            angle=scalar(t[@"rotation"]?:@0);
            active=apply && (x || y || sx!=1 || sy!=1 || angle);
        }
        check(set<8,"Expected TEXCOORD_0 through TEXCOORD_7");
    }
    NSDictionary *report() const {
        return @{@"texCoord":@(set),@"offset":@[@(x),@(y)],@"scale":@[@(sx),@(sy)],
                 @"rotation":@(angle),@"applied":@(active)};
    }
    NSArray *coordinates(double u,double v) const {
        if (!active) return @[@(u),@(1-v)];
        double c=std::cos(angle),s=std::sin(angle);
        double a=x+c*sx*u-s*sy*v,b=1-(y+s*sx*u+c*sy*v);
        check(std::abs(a)<=FLT_MAX && std::abs(b)<=FLT_MAX,"glTF UV transform overflow");
        return @[@(a),@(b)];
    }
};

struct Materials {
    Document &doc;
    Model &model;
    unsigned fallback=UINT_MAX;
    std::vector<Placement> charts;
    explicit Materials(Document &d):doc(d),model(d.model) {
        auto materials=list(doc.root[@"materials"]?:@[]);
        check(materials.count<packedOffset,"Too many glTF materials");
        for (id m:materials) append(record(m));
    }
    NSNumber *map(NSDictionary *info,unsigned mat,bool packed) {
        if (!info) return nil;
        record(info);
        auto texture=doc.entry(@"textures",index(info[@"index"]));
        unsigned source=index(texture[@"source"]);
        auto image=doc.entry(@"images",source);
        NSString *wrap=@"repeat",*filter=@"trilinear";
        if (texture[@"sampler"]) {
            auto sampler=doc.entry(@"samplers",index(texture[@"sampler"]));
            auto s=index(sampler[@"wrapS"]?:@10497),t=index(sampler[@"wrapT"]?:@10497);
            if (s==33071 && t==s) wrap=@"clamp";
            else if (s!=10497 || t!=10497)
                [model.warnings addObject:@"Mixed or mirrored glTF wrapping uses repeat."];
            unsigned min=index(sampler[@"minFilter"]?:@9987),mag=index(sampler[@"magFilter"]?:@9729);
            if (min==9728 && mag==9728) filter=@"nearest";
            else if (min==9729 && mag==9729) filter=@"linear";
            else if (min!=9987 || mag!=9729)
                [model.warnings addObject:@"The sampler uses trilinear filtering."];
        }
        check(bool(image[@"uri"])!=bool(image[@"bufferView"]),"Invalid glTF image source");
        NSString *uri=str(image[@"uri"]?:@"");
        if (image[@"uri"] && ![uri hasPrefix:@"data:"]) {
            auto path=relative(uri);
            return model.image(mat,studio::label(path.string()),path,nil,packed,wrap,filter);
        }
        auto slot=@(source);
        if (!doc.embeddedImages[slot] && model.mapsEnabled && !model.links[@(mat+(packed?packedOffset:0))]) {
            if (image[@"uri"]) doc.embeddedImages[slot]=embedded(uri,true);
            else {
                NSString *mime=str(image[@"mimeType"]);
                check([mime isEqual:@"image/png"] || [mime isEqual:@"image/jpeg"],"Unsupported glTF image type");
                auto span=doc.view(image[@"bufferView"]);
                check(!span.stride,"Unexpected glTF image stride");
                check(span.length<=doc.imageBudget,"Embedded glTF image budget exceeded");
                doc.embeddedImages[slot]=[NSData dataWithBytes:span.data length:span.length];
            }
            auto size=[doc.embeddedImages[slot] length];
            check(size<=doc.imageBudget,"Embedded glTF image budget exceeded");
            doc.imageBudget-=size;
        }
        NSString *name=[NSString stringWithFormat:@"Embedded image %u",source+1];
        return model.image(mat,name,{},doc.embeddedImages[slot],packed,wrap,filter);
    }
    void append(NSDictionary *m) {
        unsigned mat=unsigned(model.materials.count);
        auto p=record(m[@"pbrMetallicRoughness"]?:@{});
        auto base=list(p[@"baseColorFactor"]?:@[@1,@1,@1,@1],4);
        NSArray *rgb=@[@(factor(base[0])),@(factor(base[1])),@(factor(base[2]))];
        double metal=factor(p[@"metallicFactor"]?:@1),rough=factor(p[@"roughnessFactor"]?:@1);
        factor(base[3]);
        Placement albedo,finish;
        bool apply=[model.options[@"uv_transform"] isEqual:@"source"];
        albedo.read(p[@"baseColorTexture"],apply);
        finish.read(p[@"metallicRoughnessTexture"],apply);
        auto color=map(p[@"baseColorTexture"],mat,false);
        if (p[@"baseColorTexture"]) model.maps.lastObject[@"placement"]=albedo.report();
        charts.push_back(color?albedo:Placement{});
        NSString *mode=model.options[@"shading"];
        bool layered=[mode isEqual:@"openpbr"];
        bool metallic=[mode isEqual:@"native"] && metal>=.5;
        if (![str(m[@"alphaMode"]?:@"OPAQUE") isEqual:@"OPAQUE"] || m[@"normalTexture"] ||
            m[@"occlusionTexture"] || m[@"emissiveTexture"] || (m[@"emissiveFactor"] && length(xyz(m[@"emissiveFactor"]))>0))
            [model.warnings addObject:@"Transparency, normal, occlusion and emission inputs are ignored."];
        if (p[@"metallicRoughnessTexture"] && !layered)
            [model.warnings addObject:@"Packed metalness and roughness need OpenPBR. Using constant factors."];
        NSMutableDictionary *out=[NSMutableDictionary dictionary];
        if (layered) {
            out[@"kind"]=@"open_pbr_surface";
            auto packed=map(p[@"metallicRoughnessTexture"],mat,true);
            if (p[@"metallicRoughnessTexture"]) model.maps.lastObject[@"placement"]=finish.report();
            check(!color || !packed || albedo.set==finish.set,"glTF colour and packed maps must share one UV set");
            // Graph nodes handle each map's placement independently. Only
            // select the source set on the mesh, leaving its values intact.
            charts.back()=Placement{};
            charts.back().set=color?albedo.set:packed?finish.set:0;
            NSMutableDictionary *inputs=[@{@"base_color":rgb,@"base_metalness":@(metal),
                                          @"specular_roughness":@(rough)} mutableCopy];
            auto nodes=[NSMutableDictionary dictionary];
            auto node=[&](NSString *name,NSString *op,NSString *type,NSDictionary *args) {
                nodes[name]=@{@"op":op,@"type":type,@"inputs":args};
                return @{@"node":name};
            };
            auto image=[&](NSString *key,NSNumber *texture,const Placement &t) {
                NSMutableDictionary *ports=[@{@"texture":texture} mutableCopy];
                if (t.active) {
                    // Reflect V around the top edge. MaterialX rotate2d uses
                    // clockwise degrees, glTF uses radians in its own chart.
                    auto name=[&](NSString *suffix){return [key stringByAppendingString:suffix];};
                    auto uv=node(@"st",@"texcoord",@"vector2",@{});
                    auto local=node(@"top",@"subtract",@"vector2",@{@"in1":uv,@"in2":@[@0,@1]});
                    auto scaled=node(name(@"_scale"),@"multiply",@"vector2",@{@"in1":local,@"in2":@[@(t.sx),@(t.sy)]});
                    double degrees=std::remainder(t.angle,2*M_PI)*180/M_PI;
                    auto turn=node(name(@"_rotate"),@"rotate2d",@"vector2",@{@"in":scaled,@"amount":@(degrees)});
                    ports[@"texcoord"]=node(name(@"_offset"),@"add",@"vector2",@{@"in1":turn,@"in2":@[@(t.x),@(1-t.y)]});
                }
                return node(key,@"image",@"color3",ports);
            };
            if (color) {
                auto tint=image(@"albedo",color,albedo);
                inputs[@"base_color"]=node(@"tint",@"multiply",@"color3",@{@"in1":tint,@"in2":rgb});
            }
            if (packed) {
                auto tex=image(@"packed",packed,finish);
                for (NSString *field in @[@"specular_roughness",@"base_metalness"]) {
                    NSNumber *channel=[field isEqual:@"base_metalness"]?@2:@1;
                    auto x=node([field stringByAppendingString:@"_channel"],@"extract",@"float",@{@"in":tex,@"index":channel});
                    inputs[field]=node(field,@"multiply",@"float",@{@"in1":x,@"in2":inputs[field]});
                }
            }
            if (nodes.count) out[@"nodes"]=nodes;
            out[@"inputs"]=inputs;
        } else {
            out[@"color"]=rgb;
            out[@"kind"]=metallic?@"conductor":@"diffuse";
            if (metallic) out[@"alpha"]=@(std::max(.02,rough*rough));
            if (color) out[@"maps"]=@{@"color":color};
            [model.warnings addObject:[mode isEqual:@"diffuse"]?@"All surfaces use diffuse shading.":
                @"Native shading selects metal at metalness ≥ 0.5. Other surfaces use diffuse shading."];
        }
        [model.materials addObject:out];
        [model.names addObject:label(m,[NSString stringWithFormat:@"Material %u",mat+1])];
    }
    unsigned resolve(NSDictionary *primitive) {
        if (!primitive[@"material"] && fallback==UINT_MAX) {
            fallback=unsigned(model.materials.count);
            append(@{@"name":@"Default"});
        }
        auto mat=primitive[@"material"]?index(primitive[@"material"]):fallback;
        check(mat<model.materials.count && (!primitive[@"material"] || mat!=fallback),"Invalid glTF material reference");
        return mat;
    }
};
}
