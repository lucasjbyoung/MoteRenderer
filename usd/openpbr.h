// Included by the Hydra scene translator. Evaluate neither Python nor XML
// in a USD host. Only the selected terminal and reachable edges are followed.
struct MaterialNetworkReader {
    Snapshot &out;
    ImageCache &cache;
    HdMaterialNetworkSchema network;
    SurfaceNetwork graph;
    std::map<TfToken,std::string> names;
    PortMap ports(HdMaterialNodeSchema node,bool image=false,bool coordinate=false,bool frame=false) {
        PortMap row;
        for (auto key:node.GetInputConnections().GetNames()) {
            auto edges=node.GetInputConnections().Get(key);
            check(edges.GetNumElements()==1,"One edge per MaterialX input");
            auto edge=edges.GetElement(0);
            auto output=sample<TfToken>(edge.GetUpstreamNodeOutputName());
            check(output==TfToken("out"),"Expected a single MaterialX output");
            auto path=sample<TfToken>(edge.GetUpstreamNodePath());
            if (!names.count(path)) {
                check(names.size()<256,"Too many USD MaterialX nodes");
                auto src=network.GetNodes().Get(path);
                auto id=sample<TfToken>(src.GetNodeIdentifier()).GetString();
                std::string name="node"+std::to_string(names.size());
                names[path]=name;
                PatternNode item;
                if (id=="ND_normalmap_float" || id=="ND_normalmap_vector2") {
                    item.op="normalmap"; item.type="vector3";
                } else if (id=="ND_extract_vector2" || id=="ND_extract_color3" || id=="ND_extract_vector3") {
                    item.op="extract"; item.type="float";
                } else {
                    check(id.rfind("ND_",0)==0,"Expected a MaterialX node identifier");
                    auto sep=id.rfind('_');
                    check(sep>3,"Missing MaterialX type suffix");
                    item.op=id.substr(3,sep-3); item.type=id.substr(sep+1);
                    if (item.type=="color3FA" || item.type=="vector3FA" || item.type=="vector2FA")
                        item.type.resize(item.type.size()-2);
                }
                if (item.op=="magnitude" || item.op=="dotproduct") item.type="float";
                if (item.op.rfind("convert_",0)==0) item.op="convert";
                bool geometric=item.op=="viewdirection" || item.op=="normal" || item.op=="position" || item.op=="tangent" || item.op=="bitangent";
                if (geometric) check(stringValue(src,"space")=="world","Only world-space geometry nodes");
                bool coord=item.op=="geompropvalue" || item.op=="texcoord";
                if (coord) {
                    std::string uv=item.op=="geompropvalue"?stringValue(src,"geomprop"):"st";
                    check(!uv.empty() && (graph.uv.empty() || graph.uv==uv),"Expected one MaterialX primvar");
                    graph.uv=uv;
                    item.op="texcoord";
                }
                item.inputs=ports(src,item.op=="image",coord,geometric);
                graph.nodes.emplace(name,std::move(item));
            }
            row[key.GetString()]=names.at(path);
        }
        auto params=node.GetParameters();
        for (auto key:params.GetNames()) {
            std::string field=key.GetString();
            if (row.count(field)) continue; // An edge overrides its authored fallback.
            if (image && (field=="file" || field=="uaddressmode" || field=="vaddressmode")) continue;
            if (coordinate && field=="geomprop") continue;
            if (frame && field=="space") continue;
            if ((coordinate || frame) && field=="index" && param(node,"index",0)==0) continue;
            auto port=params.Get(key);
            auto data=port.GetValue();
            check(bool(data),"Missing MaterialX parameter");
            auto value=data->GetValue(0);
            auto space=port.GetColorSpace();
            check(!space || space->GetTypedValue(0).IsEmpty() || space->GetTypedValue(0)==TfToken("lin_rec709"),
                  "Use linear Rec.709 for MaterialX constants");
            if (value.IsHolding<float>()) row[field]=value.UncheckedGet<float>();
            else if (value.IsHolding<bool>()) row[field]=value.UncheckedGet<bool>();
            else if (value.IsHolding<int>()) row[field]=value.UncheckedGet<int>();
            else if (value.IsHolding<GfVec2f>()) {
                auto v=value.UncheckedGet<GfVec2f>();
                row[field]=std::array<float,2>{v[0],v[1]};
            }
            else if (value.IsHolding<GfVec3f>()) row[field]=rgb(value.UncheckedGet<GfVec3f>());
            else throw std::runtime_error("Unsupported MaterialX input "+field);
        }
        if (image) {
            auto path=param(node,"file",SdfAssetPath()).GetResolvedPath();
            check(!path.empty(),"Unresolved MaterialX image");
            auto us=stringValue(node,"uaddressmode","periodic");
            check(us==stringValue(node,"vaddressmode","periodic") && (us=="periodic" || us=="clamp"),
                  "Unsupported MaterialX wrap");
            auto meta=params.Get(TfToken("file")).GetColorSpace();
            auto role=meta?meta->GetTypedValue(0).GetString():std::string();
            check(role=="raw" || role=="srgb_tx" || role=="lin_rec709","Set an explicit MaterialX image colour role");
            TextureInfo tex{};
            tex.filter=Trilinear;
            tex.role=role=="raw"?Raw:role=="srgb_tx"?SRGB:LinearRGB;
            if (std::filesystem::path(path).extension()==".exr") {
                check(role=="lin_rec709","Surface EXR must be linear Rec.709");
                tex.role=HDR;
            }
            tex.address=us=="periodic"?Repeat:Edge;
            auto key=std::make_tuple(path,tex.address,tex.role);
            if (!cache.count(key)) {
                check(!cache.package || tex.role!=HDR,"USDZ HDR textures are unsupported");
                auto tile=tex.role==HDR?readHDR(path.c_str(),tex):cache.read(path,tex);
                auto &atlas=out.surfaces.atlas;
                atlas.add(tex,{std::move(tile)});
                cache[key]=uint(atlas.images.size());
            }
            row["texture"]=int(cache.at(key)-1);
        }
        return row;
    }
    Material read(HdMaterialNodeSchema node) {
        graph.inputs=ports(node);
        auto terminal=network.GetTerminals().Get(TfToken("displacement"));
        if (auto path=terminal.GetUpstreamNodePath()) {
            check(sample<TfToken>(terminal.GetUpstreamNodeOutputName())==TfToken("out"),
                  "Expected a displacement shader output");
            auto shader=network.GetNodes().Get(path->GetTypedValue(0));
            auto id=sample<TfToken>(shader.GetNodeIdentifier());
            bool tangent=id==TfToken("ND_displacement_vector3");
            check(tangent || id==TfToken("ND_displacement_float"),"Unsupported MaterialX displacement");
            graph.displacementType=tangent?"vector3":"float";
            auto args=ports(shader);
            for (auto &[key,value]:args) {
                check(key=="scale" || key=="displacement","Unexpected displacement input");
                graph.displacement[key=="scale"?"scale":"value"]=value;
            }
            if (!args.count("displacement"))
                graph.displacement["value"]=tangent?PortValue(vec(0)):PortValue(0.f);
        }
        return compileSurface(out,graph);
    }
};
