#pragma once
#include "gltf_material.h"

namespace mote::exchange::gltf {
using Matrix=simd::double4x4;
inline Matrix local(NSDictionary *node) {
    Matrix m=matrix_identity_double4x4;
    if (node[@"matrix"]) {
        check(!node[@"rotation"] && !node[@"translation"] && !node[@"scale"],"glTF matrix and TRS cannot coexist");
        auto a=list(node[@"matrix"],16);
        for (unsigned c=0;c<4;++c) for (unsigned r=0;r<4;++r) m.columns[c][r]=scalar(a[4*c+r]);
        for (unsigned i=0;i<4;++i) check(m.columns[i].w==(i==3?1:0),"Non-affine glTF matrix");
    } else {
        if (node[@"rotation"]) {
            auto q=list(node[@"rotation"],4);
            simd::double4 v={scalar(q[0]),scalar(q[1]),scalar(q[2]),scalar(q[3])};
            check(std::abs(length(v)-1)<1e-4,"Expected unit glTF quaternion");
            m=simd_matrix4x4(simd_quaternion(normalize(v)));
        }
        if (node[@"scale"]) {
            auto s=xyz(node[@"scale"]);
            for (unsigned i=0;i<3;++i) m.columns[i]*=s[i];
        }
        if (node[@"translation"]) m.columns[3]=simd_make_double4(xyz(node[@"translation"]),1.);
    }
    return m;
}

struct Primitive {
    unsigned mesh,material,count;
    std::vector<double3> points;
};
struct Reader {
    Model &model;
    Document doc;
    Materials materials;
    std::set<unsigned> visited;
    std::map<unsigned,std::vector<Primitive>> built;
    std::vector<Matrix> poses;
    NSMutableArray *cameras=[NSMutableArray array],*views=[NSMutableArray array];
    unsigned cameraCount=0;
    unsigned lights=0;
    explicit Reader(Model &m):model(m),doc(m),materials(doc) {}

    Primitive build(NSDictionary *p) {
        check(!p[@"targets"],"glTF morph targets require deformation support");
        auto mode=index(p[@"mode"]?:@4);
        check(mode>=4 && mode<=6,"Expected glTF triangles, strip or fan");
        auto attributes=record(p[@"attributes"]);
        auto pos=doc.accessor(attributes[@"POSITION"],3);
        auto ids=p[@"indices"]?doc.accessor(p[@"indices"],1):Accessor{};
        auto mat=materials.resolve(p);
        const auto &placement=materials.charts.at(mat);
        NSString *coord=[NSString stringWithFormat:@"TEXCOORD_%u",placement.set];
        auto uv=attributes[coord]?doc.accessor(attributes[coord],2):Accessor{};
        NSDictionary *surface=model.materials[mat];
        check(uv.count || (!surface[@"maps"] && !surface[@"nodes"]),"Missing selected glTF texture coordinates");
        auto norm=attributes[@"NORMAL"]?doc.accessor(attributes[@"NORMAL"],3):Accessor{};
        check((!uv.count || uv.count==pos.count) && (!norm.count || norm.count==pos.count),"Mismatched glTF attribute counts");
        for (NSString *key in attributes)
            if (![@[@"POSITION",@"NORMAL",coord] containsObject:key])
                [model.warnings addObject:@"Only position, normal and the selected UV set are imported."];
        size_t count=ids.count?:pos.count;
        check(count>=3 && (mode!=4 || count%3==0),"Incomplete glTF triangle list");
        model.reserveGeometry(pos.count,mode==4?count/3:count-2);
        auto vertices=[NSMutableArray array],normals=[NSMutableArray array],coords=[NSMutableArray array],ix=[NSMutableArray array];
        std::vector<double3> positions;
        for (size_t i=0;i<pos.count;++i) {
            auto v=pos.vector(i);
            [vertices addObject:components3(v)]; positions.push_back(v);
            if (norm.count) {
                auto n=norm.vector(i);
                check(length(n)>1e-10,"Zero glTF normal");
                [normals addObject:components3(normalize(n))];
            }
            if (uv.count) [coords addObject:placement.coordinates(uv.get(i),uv.get(i,1))];
        }
        auto vertex=[&](size_t i) {
            unsigned n=ids.count?unsigned(ids.get(i)):unsigned(i);
            check(n<positions.size(),"glTF index outside position accessor");
            return n;
        };
        std::vector<bool> referenced(pos.count);
        for (size_t i=2;i<count;i+=mode==4?3:1) {
            auto a=vertex(mode==6?0:i-2),b=vertex(i-1),c=vertex(i);
            if (mode==5 && (i&1)) std::swap(a,b);
            if (a==b || a==c || b==c) {
                [model.warnings addObject:@"Repeated-index degenerate triangles were removed."];
                --model.triangles; continue;
            }
            check(length_squared(cross(positions[b]-positions[a],positions[c]-positions[a]))>0,"Degenerate glTF triangle");
            for (auto j:{a,b,c}) { [ix addObject:@(j)]; referenced[j]=true; }
        }
        check(ix.count,"Empty glTF primitive");
        NSMutableDictionary *mesh=[@{@"vertices":vertices,@"indices":ix} mutableCopy];
        if (norm.count) mesh[@"normals"]=@{@"values":normals,@"indices":ix};
        if (uv.count) mesh[@"uv_sets"]=@[@{@"name":@"st",@"values":coords,@"indices":ix}];
        Primitive prim{unsigned(model.meshes.count),mat,unsigned(ix.count/3),{}};
        for (unsigned i=0;i<pos.count;++i) if (referenced[i]) prim.points.push_back(positions[i]);
        [model.meshes addObject:mesh];
        return prim;
    }
    void visit(unsigned ix,Matrix parent,unsigned depth) {
        check(depth<128 && visited.size()<32768 && visited.insert(ix).second,"Invalid, shared or cyclic glTF scene node");
        auto node=doc.entry(@"nodes",ix);
        check(!node[@"skin"] && !node[@"weights"],"Skinned or morphed glTF nodes are unsupported");
        auto world=simd_mul(parent,local(node));
        for (auto &column:world.columns)
            check(simd_reduce_max(simd_abs(column))<=FLT_MAX,"glTF transform out of range");
        if (node[@"mesh"]) {
            unsigned mesh=index(node[@"mesh"]);
            auto src=doc.entry(@"meshes",mesh);
            if (!built.count(mesh)) {
                auto primitives=list(src[@"primitives"]);
                check(primitives.count && primitives.count<=16384,"Invalid glTF primitive count");
                for (id p:primitives) built[mesh].push_back(build(record(p)));
            }
            auto name=label(node,label(src,[NSString stringWithFormat:@"Node %u",ix+1]));
            auto tr=[NSMutableArray array];
            for (auto &column:world.columns) [tr addObject:components3(column.xyz)];
            auto &parts=built.at(mesh);
            for (const auto &part:parts) {
                check((model.instanced+=part.count)<=4000000,"Excessive glTF instancing");
                for (auto p:part.points) model.bounds.include(simd_mul(world,simd_make_double4(p,1.)).xyz);
                model.instance(parts.size()==1?name:[NSString stringWithFormat:@"%@ · %@",name,model.names[part.material]],
                               part.mesh,part.material,tr);
            }
        }
        if (node[@"camera"]) {
            unsigned lens=index(node[@"camera"]);
            auto c=doc.entry(@"cameras",lens);
            ++cameraCount;
            if ([str(c[@"type"]) isEqual:@"perspective"]) {
                check(views.count<4096,"Too many glTF perspective cameras");
                [cameras addObject:c];
                poses.push_back(world);
                [views addObject:@{@"index":@(cameras.count),@"node":@(ix),@"lens":@(lens),
                                   @"name":label(node,label(c,@"Perspective"))}];
            }
        }
        if (node[@"extensions"] && record(node[@"extensions"])[@"KHR_lights_punctual"]) ++lights;
        for (id child:list(node[@"children"]?:@[])) visit(index(child),world,depth+1);
    }
    NSDictionary *camera() {
        unsigned requested=[model.options[@"camera"] unsignedIntValue];
        model.extra[@"cameras"]=views;
        model.extra[@"selected"]=@0;
        if (![model.options[@"view"] isEqual:@"camera"]) {
            check(!requested,"Select the camera view to use a numbered glTF camera");
            return nil;
        }
        check(cameras.count,"No perspective camera in this scene. Choose a fitted view.");
        unsigned i=requested?requested-1:0;
        check(i<cameras.count,"No such glTF perspective camera");
        auto lens=record(cameras[i][@"perspective"]);
        double fov=scalar(lens[@"yfov"]),aspect=scalar(lens[@"aspectRatio"]?:@1.6);
        double front=scalar(lens[@"znear"])*model.scale;
        check(fov>0 && fov<M_PI && aspect>0 && float(front)>0,"Invalid glTF camera");
        auto &m=poses[i];
        auto x=normalize(m.columns[0].xyz),y=normalize(m.columns[1].xyz),f=-normalize(m.columns[2].xyz);
        auto eye=m.columns[3].xyz;
        double focus=std::max(.01,dot(model.bounds.centre()-eye,f));
        double h=tan(fov*.5);
        NSMutableDictionary *result=[@{@"eye":components3(eye),@"forward":components3(f),@"right":components3(x*h*aspect),
                       @"up":components3(y*h),@"focus":@(focus),@"near_clip":@(front)} mutableCopy];
        if (lens[@"zfar"]) {
            double back=scalar(lens[@"zfar"])*model.scale;
            check(float(back)>float(front),"Invalid glTF far clip distance");
            result[@"far_clip"]=@(back);
        }
        model.extra[@"camera"]=views[i][@"name"];
        model.extra[@"selected"]=@(i+1);
        return result;
    }
    NSDictionary *read() {
        NSArray *roots;
        if (doc.root[@"scenes"]) {
            unsigned scene=index(doc.root[@"scene"]?:@0);
            roots=list(doc.entry(@"scenes",scene)[@"nodes"]);
            model.extra[@"scene"]=@(scene);
            if (list(doc.root[@"scenes"]).count>1) [model.warnings addObject:@"Only the default scene is imported."];
        } else {
            auto nodes=list(doc.root[@"nodes"]);
            check(nodes.count<=32768,"Excessive glTF nodes");
            std::set<unsigned> children;
            for (id node:nodes) for (id c:list(record(node)[@"children"]?:@[])) children.insert(index(c));
            auto inferred=[NSMutableArray array];
            for (unsigned i=0;i<nodes.count;++i) if (!children.count(i)) [inferred addObject:@(i)];
            roots=inferred;
        }
        Matrix base=matrix_identity_double4x4;
        for (unsigned i=0;i<3;++i) base.columns[i]=simd_make_double4(model.point(base.columns[i].xyz),0.);
        for (id ref:roots) visit(index(ref),base,0);
        if (!doc.root[@"scenes"]) check(visited.size()==list(doc.root[@"nodes"]).count,"Invalid glTF node forest");
        auto selected=camera();
        auto animation=list(doc.root[@"animations"]?:@[]).count;
        model.skipped[@"animations"]=@(animation);
        model.skipped[@"lights"]=@(lights);
        model.skipped[@"cameras"]=@(cameraCount-(selected?1:0));
        model.extra[@"nodes"]=@(visited.size());
        if (animation) [model.warnings addObject:@"Animation was skipped. Only the initial node transforms are shown."];
        [model.warnings addObject:selected?@"Two studio lights replace scene lighting.":@"A fitted camera and two studio lights replace the source rig."];
        return model.finish(unsigned(built.size()),selected);
    }
};
}
