#include "translate.h"
#include "../src/image.h"
#include "../src/sky_input.h"
#include <pxr/usd/sdf/assetPath.h>
#include <pxr/imaging/hd/materialNodeSchema.h>
#include <pxr/imaging/hd/materialNodeParameterSchema.h>
#include <pxr/imaging/hd/materialConnectionSchema.h>
#include <pxr/imaging/hd/cameraSchema.h>
#include <pxr/imaging/hd/flattenedDataSourceProviders.h>
#include <pxr/imaging/hd/flatteningSceneIndex.h>
#include <pxr/imaging/hd/materialBindingsSchema.h>
#include <pxr/imaging/hd/materialSchema.h>
#include <pxr/imaging/hd/meshSchema.h>
#include <pxr/imaging/hd/basisCurvesSchema.h>
#include <pxr/imaging/hd/instancerTopologySchema.h>
#include <pxr/imaging/hd/instancedBySchema.h>
#include <pxr/base/gf/quath.h>
#include <pxr/base/gf/quatf.h>
#include <pxr/base/gf/quatd.h>
#include <pxr/imaging/hd/primvarsSchema.h>
#include <pxr/imaging/hd/primOriginSchema.h>
#include <pxr/imaging/hd/sceneIndexPrimView.h>
#include <pxr/imaging/hd/visibilitySchema.h>
#include <pxr/imaging/hd/xformSchema.h>
#include <pxr/imaging/hd/tokens.h>
#include <algorithm>

PXR_NAMESPACE_USING_DIRECTIVE
namespace mote {
namespace {
template<class V> float3 rgb(const V &v) {return vec(v[0],v[1],v[2]);}
template<class T> T sample(HdSampledDataSourceHandle data) {
    check(bool(data),"Missing data source");
    auto value=data->GetValue(0);
    check(value.IsHolding<T>(),"Unsupported data source type");
    return value.UncheckedGet<T>();
}
// Preserve each polyline in local space. Stage units, handedness and
// nonuniform scale all belong to the instance, including its cross-section.
uint curves(Snapshot &out,const HdContainerDataSourceHandle &data,uint64_t &total) {
    auto topology=HdBasisCurvesSchema::GetFromParent(data).GetTopology();
    check(sample<TfToken>(topology.GetType())==TfToken("linear") &&
          sample<TfToken>(topology.GetWrap())==TfToken("nonperiodic"),
          "Expected linear nonperiodic BasisCurves");
    auto indices=topology.GetCurveIndices();
    check(!indices || indices->GetTypedValue(0).empty(),"Indexed curve topology is unsupported");
    auto owners=HdInstancedBySchema::GetFromParent(data).GetPaths();
    check(!owners || owners->GetTypedValue(0).empty(),"Instanced BasisCurves are unsupported");
    auto vars=HdPrimvarsSchema::GetFromParent(data);
    for (auto name:vars.GetPrimvarNames()) {
        auto var=vars.GetPrimvar(name);
        if (!var.GetPrimvarValue()) continue;
        check(!var.IsIndexed(),"Indexed curve primvars are unsupported");
        if (name!=HdTokens->points && name!=TfToken("widths") && name!=TfToken("displayColor") &&
            name!=TfToken("st") && name!=TfToken("id") && name!=TfToken("mote:visible_shadow") &&
            name!=TfToken("mote:visible_camera") && name!=TfToken("mote:visible_secondary"))
            throw std::runtime_error("Unsupported BasisCurves primvar "+name.GetString());
    }
    auto counts=sample<VtIntArray>(topology.GetCurveVertexCounts());
    auto points=sample<VtVec3fArray>(vars.GetPrimvar(HdTokens->points).GetPrimvarValue());
    check(!counts.empty() && counts.size()<=Geometry::strandLimit && points.size()>counts.size() &&
          points.size()-counts.size()<=Geometry::strandLimit,"Invalid BasisCurves sizes");
    auto width=vars.GetPrimvar(TfToken("widths"));
    check(bool(width.GetPrimvarValue()),"BasisCurves require explicit positive diameters");
    auto widths=sample<VtFloatArray>(width.GetPrimvarValue());
    auto mode=sample<TfToken>(width.GetInterpolation());
    bool shared=mode==TfToken("constant"),uniform=mode==TfToken("uniform");
    check((shared && widths.size()==1) || (uniform && widths.size()==counts.size()) ||
          ((mode==TfToken("vertex") || mode==TfToken("varying")) && widths.size()==points.size()),
          "Invalid BasisCurves width interpolation or count");
    total+=points.size()-counts.size();
    check(total<=Refinement::instanceLimit,"Too many instanced triangles or strand segments");
    std::vector<float3> spans;
    spans.reserve(3*(points.size()-counts.size()));
    size_t cursor=0;
    for (size_t i=0;i<counts.size();++i) {
        check(counts[i]>=2 && size_t(counts[i])<=points.size()-cursor,"Invalid strand point count");
        float3 last=vec(0);
        float radius=0;
        for (int j=0;j<counts[i];++j,++cursor) {
            auto p=rgb(points[cursor]);
            float d=widths[shared?0:uniform?i:cursor];
            check(finite3(p) && simd_reduce_max(simd_abs(p))<=1.e6f && d>=1.e-7f && d<=1.e5f,
                  "Invalid BasisCurves width or position");
            if (j) {
                spans.push_back(last); spans.push_back(p);
                spans.push_back(vec(radius,d*.5f,float(i)));
            }
            last=p;
            radius=d*.5f;
        }
    }
    check(cursor==points.size(),"Unassigned strand control points");
    uint mesh=out.geometry.addStrands(spans.data(),spans.size());
    auto id=vars.GetPrimvar(TfToken("id")),st=vars.GetPrimvar(TfToken("st"));
    if (id.GetPrimvarValue()) {
        auto values=sample<VtIntArray>(id.GetPrimvarValue());
        check(sample<TfToken>(id.GetInterpolation())==TfToken("uniform") && values.size()==counts.size(),
              "Expected one uniform ID per strand");
        out.surfaces.meshes[mesh].strandIds.assign(values.begin(),values.end());
    }
    if (st.GetPrimvarValue()) {
        auto uv=sample<VtVec2fArray>(st.GetPrimvarValue());
        check(sample<TfToken>(st.GetInterpolation())==TfToken("uniform") && uv.size()==counts.size(),
              "Expected one uniform st pair per strand");
        for (auto v:uv) out.surfaces.meshes[mesh].rootUV.push_back(vec(v[0],v[1],0));
    }
    return mesh;
}
struct Placements {
    SdfPath owner;
    std::vector<std::pair<GfMatrix4d,bool>> instances;
};
using PlacementTable=std::map<SdfPath,Placements>;

// Support one level of mesh prototypes from a point instancer. Hydra
// supplies prototype-local xforms separately from the instancer's world
// xform. Gf uses row vectors, so these multiply in application order.
PlacementTable pointInstances(const HdSceneIndexBaseRefPtr &scene) {
    PlacementTable table;
    uint64_t total=0;
    for (const auto &path:HdSceneIndexPrimView(scene,SdfPath::AbsoluteRootPath())) {
        auto prim=scene->GetPrim(path);
        if (prim.primType!=HdPrimTypeTokens->instancer) continue;
        auto data=prim.dataSource;
        auto topology=HdInstancerTopologySchema::GetFromParent(data);
        auto nested=HdInstancedBySchema::GetFromParent(data).GetPaths();
        auto locations=topology.GetInstanceLocations();
        check((!nested || nested->GetTypedValue(0).empty()) && (!locations || locations->GetTypedValue(0).empty()),
              "Nested and native USD instances are unsupported");
        auto vars=HdPrimvarsSchema::GetFromParent(data);
        auto translate=HdInstancerTokens->instanceTranslations;
        auto scale=HdInstancerTokens->instanceScales;
        auto rotate=HdInstancerTokens->instanceRotations;
        for (auto name:vars.GetPrimvarNames()) {
            if (name!=translate && name!=scale && name!=rotate && vars.GetPrimvar(name).GetPrimvarValue())
                throw std::runtime_error("Unsupported point instancer primvar "+name.GetString());
        }
        auto positions=sample<VtVec3fArray>(vars.GetPrimvar(translate).GetPrimvarValue());
        total+=positions.size();
        check(!positions.empty() && total<=1000000,"Invalid point instancer size");
        auto vis=HdVisibilitySchema::GetFromParent(data).GetVisibility();
        bool visible=!vis || vis->GetTypedValue(0);
        auto mask=topology.GetMask();
        VtBoolArray active=mask?mask->GetTypedValue(0):VtBoolArray();
        check(active.empty() || active.size()==positions.size(),"Point mask length");
        VtVec3fArray scales;
        if (auto src=vars.GetPrimvar(scale).GetPrimvarValue()) {
            scales=sample<VtVec3fArray>(src);
            check(scales.size()==positions.size(),"Point scale length");
        }
        std::vector<GfQuatd> rotations;
        if (auto src=vars.GetPrimvar(rotate).GetPrimvarValue()) {
            auto v=src->GetValue(0);
            auto add=[&](const auto &array) {
                check(array.size()==positions.size(),"Point rotation length");
                for (const auto &a:array) {
                    GfQuatd q(a);
                    check(std::abs(q.GetLength()-1)<.002,"Point orientation is not unit length");
                    rotations.push_back(q.GetNormalized());
                }
            };
            if (v.IsHolding<VtQuathArray>()) add(v.UncheckedGet<VtQuathArray>());
            else if (v.IsHolding<VtQuatfArray>()) add(v.UncheckedGet<VtQuatfArray>());
            else throw std::runtime_error("Unsupported point orientation type "+v.GetTypeName());
        }
        auto matrix=HdXformSchema::GetFromParent(data).GetMatrix();
        auto world=matrix?matrix->GetTypedValue(0):GfMatrix4d(1);
        auto prototypes=sample<VtArray<SdfPath>>(topology.GetPrototypes());
        auto groups=topology.GetInstanceIndices();
        check(prototypes.size()==groups.GetNumElements(),"Point instancer groups");
        std::vector<bool> used(positions.size());
        for (size_t k=0;k<prototypes.size();++k) {
            auto target=prototypes[k];
            check(scene->GetPrim(target).primType==HdPrimTypeTokens->mesh && !table.count(target),
                  "Expected distinct direct mesh prototypes");
            auto &placement=table[target];
            placement.owner=path;
            auto indices=sample<VtIntArray>(groups.GetElement(k));
            for (int i:indices) {
                check(i>=0 && size_t(i)<positions.size() && !used[i],"Invalid point prototype index");
                used[i]=true;
                GfMatrix4d m(1);
                if (!scales.empty()) m.SetScale(GfVec3d(scales[i]));
                if (!rotations.empty()) m*=GfMatrix4d(1).SetRotate(rotations[i]);
                m*=GfMatrix4d(1).SetTranslate(GfVec3d(positions[i]));
                placement.instances.emplace_back(m*world,visible && (active.empty() || active[i]));
            }
        }
        check(std::find(used.begin(),used.end(),false)==used.end(),"Unassigned points in instancer");
    }
    return table;
}

HdMaterialNodeSchema terminal(const HdContainerDataSourceHandle &data,const char *name) {
    auto network=HdMaterialSchema::GetFromParent(data).GetMaterialNetwork();
    auto link=network.GetTerminals().Get(TfToken(name)).GetUpstreamNodePath();
    check(bool(link),"Missing material terminal");
    auto node=network.GetNodes().Get(link->GetTypedValue(0));
    if (std::string(name)!="surface") check(node.GetInputConnections().GetNames().empty(),"Light graph unsupported");
    return node;
}
template<class T> T param(HdMaterialNodeSchema node,const char *name,T fallback) {
    auto value=node.GetParameters().Get(TfToken(name)).GetValue();
    return value?sample<T>(value):fallback;
}
// Convert interpolation domains to one index per corner without welding seams.
// Preserve the value table even when a mesh has left-handed topology.
void attributes(Snapshot &out,uint mesh,HdPrimvarsSchema vars,bool flip) {
    auto m=out.geometry.meshes[mesh];
    for (auto &key:vars.GetPrimvarNames()) {
        auto pv=vars.GetPrimvar(key);
        auto role=pv.GetRole();
        bool normal=key==HdTokens->normals;
        if (!normal && key!=TfToken("st") && key!=TfToken("UVMap") &&
            (!role || role->GetTypedValue(0)!=TfToken("textureCoordinate"))) continue;
        auto values=pv.GetIndexedPrimvarValue();
        // UsdImaging can advertise the built-in normals field without a value.
        if (normal && !values) continue;
        auto interp=sample<TfToken>(pv.GetInterpolation());
        Primvar p;
        if (normal) {
            for (auto v:sample<VtVec3fArray>(values)) p.values.push_back(rgb(v));
        } else {
            for (auto v:sample<VtVec2fArray>(values)) p.values.push_back(vec(v[0],v[1],0));
        }
        VtIntArray ids;
        if (pv.IsIndexed()) ids=sample<VtIntArray>(pv.GetIndices());
        size_t count=0;
        if (interp==TfToken("faceVarying")) count=3ull*m.triangles;
        else if (interp==TfToken("vertex") || interp==TfToken("varying")) count=m.count;
        else if (interp==TfToken("uniform")) count=m.triangles;
        else if (interp==TfToken("constant")) count=1;
        else throw std::runtime_error("Unsupported UV or normal interpolation");
        check((pv.IsIndexed()?ids.size():p.values.size())==count,"Primvar size mismatch");
        for (uint i=0;i<m.triangles*3;++i) {
            uint k;
            if (interp==TfToken("faceVarying")) k=(flip && i%3)?(i/3)*3+3-i%3:i;
            else if (interp==TfToken("uniform")) k=i/3;
            else if (interp==TfToken("constant")) k=0;
            else k=out.geometry.indices[m.index+i];
            check(k<count,"Invalid primvar element");
            p.indices.push_back(ids.empty()?k:uint(ids[k]));
        }
        auto &dst=out.surfaces.meshes[mesh];
        if (normal) dst.normals=std::move(p);
        else dst.uv.emplace(key.GetString(),std::move(p));
    }
}
HdMaterialNodeSchema upstream(HdMaterialNetworkSchema network,HdMaterialNodeSchema node,TfToken port,
                                const char *output,SurfaceSlot *rough=nullptr) {
    auto links=node.GetInputConnections().Get(port);
    check(links.GetNumElements()==1,"Expected one upstream connection");
    auto edge=links.GetElement(0);
    auto channel=sample<TfToken>(edge.GetUpstreamNodeOutputName());
    if (rough && channel==TfToken("g")) rough->flags|=RoughGreen;
    else if (rough && channel==TfToken("b")) rough->flags|=RoughBlue;
    else check(channel==TfToken(output),"Unsupported texture output channel");
    return network.GetNodes().Get(sample<TfToken>(edge.GetUpstreamNodePath()));
}
std::string stringValue(HdMaterialNodeSchema node,const char *name,const std::string &fallback="") {
    auto p=node.GetParameters().Get(TfToken(name)).GetValue();
    if (!p) return fallback;
    auto v=p->GetValue(0);
    if (v.IsHolding<TfToken>()) return v.UncheckedGet<TfToken>().GetString();
    check(v.IsHolding<std::string>(),"Expected a string or token parameter");
    return v.UncheckedGet<std::string>();
}
struct ImageCache : std::map<std::tuple<std::string,uint,uint>,uint> {
    const PackageImages *package=nullptr;
    size_t remaining=4194304;
    Tile read(const std::string &path,TextureInfo &tex) {
        if (!package) return readPNG(path,tex);
        auto entry=package->find(path);
        check(entry!=package->end(),"Expected a packaged USDZ texture");
        auto data=entry->second;
        ImageObject bytes(CFDataCreateWithBytesNoCopy(nullptr,reinterpret_cast<const UInt8 *>(data.data()),
                                                      data.size(),kCFAllocatorNull));
        ImageObject source(CGImageSourceCreateWithData(bytes,nullptr));
        auto tile=decodeRaster(source,tex,1001,true,remaining);
        remaining-=tile.pixels.size();
        return tile;
    }
};
bool connectMaps(Snapshot &out,ImageCache &cache,HdMaterialNetworkSchema graph,HdMaterialNodeSchema node) {
    auto ports=node.GetInputConnections().GetNames();
    if (ports.empty()) return false;
    Mapping bind;
    bind.uv.clear();
    for (const auto &port:ports) {
        bool color=port==TfToken("diffuseColor"),rough=port==TfToken("roughness"),normal=port==TfToken("normal");
        check(color || rough || normal,"Unsupported Preview Surface connection");
        auto image=upstream(graph,node,port,rough?"r":"rgb",rough?&bind.slot:nullptr);
        check(sample<TfToken>(image.GetNodeIdentifier())==TfToken("UsdUVTexture") &&
              image.GetInputConnections().GetNames()==TfTokenVector{TfToken("st")},"Expected an image with st input");
        auto uv=upstream(graph,image,TfToken("st"),"result");
        check(sample<TfToken>(uv.GetNodeIdentifier())==TfToken("UsdPrimvarReader_float2") &&
              uv.GetInputConnections().GetNames().empty(),"Expected a named float2 primvar");
        auto name=stringValue(uv,"varname");
        check(!name.empty() && (bind.uv.empty() || name==bind.uv),"Expected one shared UV set");
        bind.uv=name;
        auto path=param(image,"file",SdfAssetPath()).GetResolvedPath();
        check(!path.empty(),"Image requires a resolved local asset");
        auto wrap=stringValue(image,"wrapS");
        check((wrap=="repeat" || wrap=="clamp") && stringValue(image,"wrapT")==wrap,
              "Set both texture wrap axes to repeat or both to clamp");
        // UsdImaging 26.05 exposes the texture role on the file parameter.
        auto meta=image.GetParameters().Get(TfToken("file")).GetColorSpace();
        auto role=meta?meta->GetTypedValue(0).GetString():std::string();
        if (role.empty()) role=stringValue(image,"sourceColorSpace","auto");
        if (role!="raw" && !(color && (role=="sRGB" || role=="auto")))
            throw std::runtime_error("Unsupported "+port.GetString()+" colour role "+role);
        auto scale=param(image,"scale",GfVec4f(1)),bias=param(image,"bias",GfVec4f(0));
        for (int i=0;i<3;++i) {
            if (normal && i==1 && scale[i]==-2 && bias[i]==1) bind.slot.flags|=FlipGreen;
            else check(scale[i]==(normal?2:1) && bias[i]==(normal?-1:0),"Unsupported UV texture scale or bias");
        }
        TextureInfo tex{};
        tex.filter=Trilinear;
        tex.role=role=="raw"?Raw:SRGB;
        tex.address=wrap=="repeat"?Repeat:Edge;
        auto key=std::make_tuple(path,tex.address,tex.role);
        if (!cache.count(key)) {
            auto tile=cache.read(path,tex);
            std::vector<Tile> tiles;
            tiles.push_back(std::move(tile));
            auto &atlas=out.surfaces.atlas;
            atlas.add(tex,std::move(tiles));
            cache[key]=uint(atlas.images.size());
        }
        (color?bind.slot.colorMap:rough?bind.slot.roughnessMap:bind.slot.normalMap)=cache.at(key);
    }
    out.surfaces.mappings.emplace(uint(out.materials.size()),bind);
    return bind.slot.colorMap!=0;
}
#ifdef MOTE_PBR
#include "openpbr.h"
#endif
Material surface(const HdSceneIndexBaseRefPtr &scene,const HdContainerDataSourceHandle &data,
                 Snapshot &out,ImageCache &cache) {
    auto binding=HdMaterialBindingsSchema::GetFromParent(data).GetMaterialBinding().GetPath();
    if (binding && !binding->GetTypedValue(0).IsEmpty()) {
        auto mat=scene->GetPrim(binding->GetTypedValue(0));
#ifdef MOTE_PBR
        auto graphs=HdMaterialSchema::GetFromParent(mat.dataSource);
        auto mx=graphs.GetMaterialNetwork(TfTokenVector{TfToken("mtlx")});
        auto edge=mx.GetTerminals().Get(TfToken("surface")).GetUpstreamNodePath();
        if (edge) {
            auto shader=mx.GetNodes().Get(edge->GetTypedValue(0));
            if (sample<TfToken>(shader.GetNodeIdentifier())==TfToken("ND_open_pbr_surface_surfaceshader"))
                return MaterialNetworkReader{out,cache,mx,{},{}}.read(shader);
            check(!graphs.GetMaterialNetwork(TfToken("mtlx")),"Unsupported MaterialX surface");
        }
#endif
        auto node=terminal(mat.dataSource,"surface");
        check(sample<TfToken>(node.GetNodeIdentifier())==TfToken("UsdPreviewSurface"),"Unsupported surface");
        auto network=HdMaterialSchema::GetFromParent(mat.dataSource).GetMaterialNetwork();
        check(!network.GetTerminals().Get(TfToken("displacement")).GetUpstreamNodePath(),
              "Displacement requires a MaterialX OpenPBR surface");
        bool mapped=connectMaps(out,cache,network,node);
        auto color=mapped?vec(1):rgb(param(node,"diffuseColor",GfVec3f(.18f)));
        float metal=param(node,"metallic",0.f);
        check((metal==0 || metal==1) && param(node,"opacity",1.f)==1,"Only opaque endpoints supported");
        if (metal==1) {
            float rough=param(node,"roughness",.5f);
            check(rough>=0 && rough<=1,"Bad roughness");
            return {color,std::max(.02f,rough*rough),1,Conductor,0};
        }
        return {color,0,1,Diffuse,0};
    }
    auto pv=HdPrimvarsSchema::GetFromParent(data).GetPrimvar(TfToken("displayColor")).GetPrimvarValue();
    auto colors=sample<VtVec3fArray>(pv);
    check(colors.size()==1,"Expected constant displayColor");
    return {rgb(colors[0]),0,1,Diffuse,0};
}
}
void setClipping(Camera &camera,float nearPlane,float farPlane) {
    check(nearPlane>=0 && farPlane>nearPlane && std::isfinite(farPlane),"Invalid USD camera clipping range");
    camera.nearClip=nearPlane;
    camera.farClip=farPlane;
}
void setLens(Camera &camera,float focalLength,float fStop,float focusDistance) {
    check(std::isfinite(fStop) && fStop>=0,"Invalid f-stop");
    camera.radius=camera.focus=0;
    if (fStop==0) return;
    check(std::isfinite(focalLength) && focalLength>0 && std::isfinite(focusDistance) &&
          focusDistance>0,"Depth of field needs positive focal length and focus distance");
    camera.radius=.5f*focalLength/fStop;
    camera.focus=focusDistance;
    check(std::isfinite(camera.radius) && camera.radius>0,"Invalid pupil radius");
}
Snapshot translate(const HdSceneIndexBaseRefPtr &input,uint w,uint h,const Camera *overrideCamera,
                   const PackageImages *packageImages) {
    check(bool(input),"Terminal Hydra scene index required");
    auto scene=HdFlatteningSceneIndex::New(input,HdFlattenedDataSourceProviders());
    auto placements=pointInstances(scene);
    uint64_t faceCount=0,outPointCount=0;
    uint sphere=~0u;
    Snapshot out;
    out.settings={{},w,h,42,10,3,0,0,0,{}};
    ImageCache cache;
    cache.package=packageImages;
    int cameras=0;
    if (overrideCamera) { out.settings.camera=*overrideCamera; cameras=1; }
    for (auto const &path:HdSceneIndexPrimView(scene,SdfPath::AbsoluteRootPath())) {
        auto prim=scene->GetPrim(path);
        auto data=prim.dataSource;
        // usdview contributes a synthetic camera headlight. Use authored lighting.
        if (!data || prim.primType==HdPrimTypeTokens->instancer) continue;
        if (prim.primType==HdPrimTypeTokens->distantLight &&
            HdPrimOriginSchema::GetFromParent(data).GetOriginPath(HdPrimOriginSchemaTokens->scenePath).IsEmpty() &&
            path.GetString().rfind("/_UsdImaging_",0)==0 &&
            path.GetParentPath().GetName()=="lights") continue;
        auto vis=HdVisibilitySchema::GetFromParent(data).GetVisibility();
        if (vis && !vis->GetTypedValue(0)) continue;
        auto matrix=HdXformSchema::GetFromParent(data).GetMatrix();
        auto m=matrix?matrix->GetTypedValue(0):GfMatrix4d(1);
        auto x=rgb(m[0]),y=rgb(m[1]),z=rgb(m[2]),p=rgb(m[3]);
        auto vars=HdPrimvarsSchema::GetFromParent(data);
        auto constant=[&](const char *name,auto fallback) {
            auto field=vars.GetPrimvar(TfToken(name));
            auto value=field.GetPrimvarValue();
            if (!value) return fallback;
            check(sample<TfToken>(field.GetInterpolation())==TfToken("constant"),"Expected a constant geometry primvar");
            return sample<decltype(fallback)>(value);
        };
        auto visibility=[&](Instance &instance) {
            if (!constant("mote:visible_camera",true)) instance.hidden|=CameraRayMask;
            if (!constant("mote:visible_shadow",true)) instance.hidden|=ShadowRayMask;
            if (!constant("mote:visible_secondary",true)) instance.hidden|=SecondaryRayMask;
        };
        if (prim.primType==HdPrimTypeTokens->basisCurves) {
            auto mesh=curves(out,data,faceCount);
            Instance instance{x,y,z,p,mesh,uint(out.materials.size()),255,0};
            visibility(instance);
            out.geometry.instances.push_back(instance);
            out.materials.push_back(surface(scene,data,out,cache));
        } else if (prim.primType==HdPrimTypeTokens->points) {
            auto owners=HdInstancedBySchema::GetFromParent(data).GetPaths();
            check(!owners || owners->GetTypedValue(0).empty(),"Instanced Points are unsupported");
            auto points=sample<VtVec3fArray>(vars.GetPrimvar(TfToken("points")).GetPrimvarValue());
            auto widthsVar=vars.GetPrimvar(TfToken("widths"));
            auto widths=sample<VtFloatArray>(widthsVar.GetPrimvarValue());
            auto mode=sample<TfToken>(widthsVar.GetInterpolation());
            bool uniform=mode==TfToken("constant");
            check(!points.empty() && points.size()<=1000000-outPointCount,"Invalid USD Points count");
            outPointCount+=points.size();
            check((uniform && widths.size()==1) ||
                  ((mode==TfToken("vertex") || mode==TfToken("varying")) && widths.size()==points.size()),
                  "Expected constant or per-point widths");
            for (auto name:vars.GetPrimvarNames()) {
                if (name!=TfToken("points") && name!=TfToken("widths") && name!=TfToken("displayColor") &&
                    vars.GetPrimvar(name).GetPrimvarValue())
                    throw std::runtime_error("Unsupported Points primvar "+name.GetString());
            }
            if (sphere==~0u) sphere=out.geometry.addPrimitive(UnitSphere);
            uint material=uint(out.materials.size());
            out.materials.push_back(surface(scene,data,out,cache));
            for (size_t i=0;i<points.size();++i) {
                float r=.5f*widths[uniform?0:i];
                check(std::isfinite(r) && r>0,"Expected positive USD point diameters");
                out.geometry.instances.push_back({r*x,r*y,r*z,rgb(m.Transform(GfVec3d(points[i]))),sphere,material,255,0});
            }
        } else if (prim.primType==HdPrimTypeTokens->mesh) {
            auto schema=HdMeshSchema::GetFromParent(data);
            auto scheme=schema.GetSubdivisionScheme();
            bool loop=scheme && scheme->GetTypedValue(0)==TfToken("loop");
            check(scheme && (loop || scheme->GetTypedValue(0)==TfToken("none")),"Unsupported subdivision scheme");
            int levels=constant("mote:levels",0);
            check(levels>=int(loop) && levels<=7,"Set mote:levels to 1 through 7 for Loop or 0 through 7 for linear splits");
            Refinement refinement{uint(levels),loop};
            auto strategy=constant("mote:strategy",TfToken("uniform"));
            check(strategy==TfToken("uniform") || strategy==TfToken("adaptive"),"Invalid mote:strategy");
            refinement.adaptive=strategy==TfToken("adaptive");
            refinement.minimum=uint(constant("mote:min_levels",0));
            refinement.target=constant("mote:target_edge_length",0.f);
            refinement.pixels=constant("mote:target_edge_pixels",0.f);
            refinement.error=constant("mote:target_displacement_error",0.f);
            refinement.bound=constant("mote:max_displacement",0.f);
            refinement.validate();
            if (loop) {
                auto tags=schema.GetSubdivisionTags();
                auto creases=tags.GetCreaseIndices(),corners=tags.GetCornerIndices();
                check((!creases || creases->GetTypedValue(0).empty()) && (!corners || corners->GetTypedValue(0).empty()),
                      "Loop creases and sharp corners unsupported");
            }
            auto topo=schema.GetTopology();
            auto counts=sample<VtIntArray>(topo.GetFaceVertexCounts());
            auto indices=sample<VtIntArray>(topo.GetFaceVertexIndices());
            auto holes=topo.GetHoleIndices();
            check(!holes || holes->GetTypedValue(0).empty(),"Mesh holes unsupported");
            check(indices.size()==3*counts.size(),"Only triangulated meshes supported");
            bool flip=topo.GetOrientation() && topo.GetOrientation()->GetTypedValue(0)==TfToken("leftHanded");
            std::vector<uint> ix;
            for (size_t i=0;i<counts.size();++i) {
                check(counts[i]==3,"Only triangles supported");
                for (int j:{0,flip?2:1,flip?1:2}) ix.push_back(uint(indices[3*i+j]));
            }
            auto points=HdPrimvarsSchema::GetFromParent(data).GetPrimvar(HdTokens->points).GetPrimvarValue();
            std::vector<float3> v;
            for (auto a:sample<VtVec3fArray>(points)) v.push_back(rgb(a));
            for (auto j:ix) check(j<v.size(),"Vertex index");
            uint mesh=out.geometry.add(v,ix);
            if (levels || refinement.bound || refinement.target) out.refinements[mesh]=refinement;
            attributes(out,mesh,vars,flip);
            Instance instance{x,y,z,p,mesh,uint(out.materials.size()),255,0};
            visibility(instance);
            auto placed=placements.find(path);
            auto owners=HdInstancedBySchema::GetFromParent(data).GetPaths();
            auto paths=owners?owners->GetTypedValue(0):VtArray<SdfPath>();
            if (placed==placements.end()) {
                check(paths.empty(),"Only direct mesh prototypes are supported");
                out.geometry.instances.push_back(instance);
                faceCount+=counts.size();
                check(faceCount<=Refinement::instanceLimit,"Too many instanced triangles or strand segments");
            } else {
                check(paths.size()==1 && paths[0]==placed->second.owner,"Invalid point instancer owner");
                faceCount+=uint64_t(counts.size())*placed->second.instances.size();
                check(faceCount<=Refinement::instanceLimit,"Point instancing exceeds triangle limit");
                for (const auto &entry:placed->second.instances) {
                    GfMatrix4d world=m*entry.first;
                    out.geometry.instances.push_back({rgb(world[0]),rgb(world[1]),rgb(world[2]),rgb(world[3]),
                        mesh,instance.material,entry.second?255u:0u,instance.hidden});
                }
            }
            out.materials.push_back(surface(scene,data,out,cache));
        } else if (prim.primType==HdPrimTypeTokens->domeLight) {
            auto node=terminal(data,"light");
            auto &map=out.environment;
            check(!map.width && !param(node,"normalize",false) && !param(node,"enableColorTemperature",false),
                  "Expected one unnormalized dome without colour temperature");
            auto asset=param(node,"texture:file",SdfAssetPath());
            if (!asset.GetAssetPath().empty()) {
                check(!asset.GetResolvedPath().empty() && stringValue(node,"texture:format")=="latlong",
                      "Expected a resolved latlong dome");
                check(length(normalize(y)-vec(0,1,0))<1.e-5f && length(normalize(x)-cross(normalize(y),normalize(z)))<1.e-5f,
                      "Textured dome requires a Y-axis rotation");
                check(!packageImages,"USDZ environment images are unsupported");
                map=readEnvironment(asset.GetResolvedPath().c_str());
                // Centre +Z, quarter width +X per UsdLuxDomeLight.
                map.rotation=float(std::atan2(double(z.x),-double(z.z))*180/std::acos(-1.));
            } else {
                map.width=map.height=1;
                map.pixels={vec(1)};
            }
            auto color=rgb(param(node,"color",GfVec3f(1)));
            check(finite3(color) && simd_reduce_min(color)>=0,"Invalid dome colour");
            for (auto &value:map.pixels) value*=color;
            map.intensity=param(node,"intensity",1.f)*std::exp2(param(node,"exposure",0.f));
        } else if (prim.primType==HdPrimTypeTokens->rectLight) {
            auto node=terminal(data,"light");
            check(!param(node,"normalize",false) && !param(node,"enableColorTemperature",false),
                  "Normalized or temperature lights unsupported");
            float I=param(node,"intensity",1.f)*std::exp2(param(node,"exposure",0.f));
            auto color=rgb(param(node,"color",GfVec3f(1)));
            float width=param(node,"width",1.f),height=param(node,"height",1.f);
            check(width>0 && height>0 && dot(cross(x,y),z)>0,"Bad light geometry");
            // USD rect emits along local -Z. Reverse the second half edge.
            out.lights.push_back({p,x*(width*.5f),-y*(height*.5f),color*I});
        } else if (prim.primType==HdPrimTypeTokens->camera && !overrideCamera) {
            auto cam=HdCameraSchema::GetFromParent(data);
            check(sample<TfToken>(cam.GetProjection())==TfToken("perspective"),"Expected perspective camera");
            float f=sample<float>(cam.GetFocalLength());
            float width=sample<float>(cam.GetHorizontalAperture()),height=sample<float>(cam.GetVerticalAperture());
            check(f>0 && width>0 && height>0,"Invalid perspective camera gate");
            auto &camera=out.settings.camera;
            camera={p,-normalize(z),normalize(x)*(width/(2*f)),normalize(y)*(height/(2*f)),0,0,
                    2*sample<float>(cam.GetHorizontalApertureOffset())/width,
                    2*sample<float>(cam.GetVerticalApertureOffset())/height};
            auto range=sample<GfVec2f>(cam.GetClippingRange());
            setClipping(camera,range[0],range[1]);
            auto stop=cam.GetFStop(),focus=cam.GetFocusDistance();
            setLens(camera,f,stop?stop->GetTypedValue(0):0,focus?focus->GetTypedValue(0):0);
            ++cameras;
        } else if (HdPrimTypeIsGprim(prim.primType) ||
                   HdPrimTypeIsLight(prim.primType)) {
            throw std::runtime_error("Unsupported "+prim.primType.GetString()+" at "+path.GetString());
        }
    }
    check(cameras==1,"Expected one camera");
    out.validate();
    return out;
}
}
