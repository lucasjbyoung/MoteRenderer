#pragma once
#include "gltf_data.h"

namespace mote::exchange::gltf {
struct Materials {
    Document &doc;
    Model &model;
    unsigned fallback=UINT_MAX;
    explicit Materials(Document &d):doc(d),model(d.model) {
        auto materials=list(doc.root[@"materials"]?:@[]);
        check(materials.count<packedOffset,"Too many glTF materials");
        for (id m:materials) append(record(m));
    }
    NSNumber *map(NSDictionary *info,unsigned mat,bool packed) {
        if (!info) return nil;
        check(index(record(info)[@"texCoord"]?:@0)==0,"Only TEXCOORD_0 is supported for glTF maps");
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
        auto color=map(p[@"baseColorTexture"],mat,false);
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
            NSMutableDictionary *inputs=[@{@"base_color":rgb,@"base_metalness":@(metal),
                                          @"specular_roughness":@(rough)} mutableCopy];
            auto nodes=[NSMutableDictionary dictionary];
            auto node=[&](NSString *name,NSString *op,NSString *type,NSDictionary *args) {
                nodes[name]=@{@"op":op,@"type":type,@"inputs":args};
                return @{@"node":name};
            };
            if (color) {
                auto tint=node(@"albedo",@"image",@"color3",@{@"texture":color});
                inputs[@"base_color"]=node(@"tint",@"multiply",@"color3",@{@"in1":tint,@"in2":rgb});
            }
            if (packed) {
                auto tex=node(@"packed",@"image",@"color3",@{@"texture":packed});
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
    unsigned resolve(NSDictionary *primitive,bool hasUV) {
        if (!primitive[@"material"] && fallback==UINT_MAX) {
            fallback=unsigned(model.materials.count);
            append(@{@"name":@"Default"});
        }
        auto mat=primitive[@"material"]?index(primitive[@"material"]):fallback;
        check(mat<model.materials.count && (!primitive[@"material"] || mat!=fallback),"Invalid glTF material reference");
        NSDictionary *entry=model.materials[mat];
        check(hasUV || (!entry[@"maps"] && !entry[@"nodes"]),"Mapped glTF primitive requires TEXCOORD_0");
        return mat;
    }
};
}
