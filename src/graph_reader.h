// Included inside the snapshot decoder. Resolve and type-check named links
// before producing a bounded, immutable stream. No XML or file names on device.
struct GraphReader {
    Snapshot &scene;
    std::vector<Instruction> &code;
    NSDictionary *material,*nodes,*inputs,*patterns,*sockets;
    NSMutableDictionary *done=[NSMutableDictionary dictionary];
    NSMutableSet *visiting=[NSMutableSet set];
    uint next=1;
    bool uv=false,needsTangent=false;

    GraphReader(Snapshot &s,NSDictionary *m,std::vector<Instruction> *output=nullptr):
        scene(s),code(output?*output:s.surfaces.program),material(m),nodes(m[@"nodes"] ?: @{}),inputs(m[@"inputs"] ?: @{}),
        patterns(controls()[@"openpbr"][@"patterns"]),sockets(controls()[@"openpbr"][@"sockets"]) {
        check([nodes isKindOfClass:[NSDictionary class]] && nodes.count<=256 &&
              [inputs isKindOfClass:[NSDictionary class]],"Expected OpenPBR inputs and up to 256 named nodes");
        for (NSString *key in nodes) {
            auto name=attributeName(key);
            check(name.find_first_not_of("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_")==std::string::npos,
                  "Graph names require letters, digits or underscore");
        }
    }
    static bool link(id x) { return [x isKindOfClass:[NSDictionary class]]; }
    static float3 value(id x,NSString *type) {
        if ([type isEqual:@"boolean"]) {
            check(x && CFGetTypeID((__bridge CFTypeRef)x)==CFBooleanGetTypeID(),"Expected a boolean socket");
            return vec([x boolValue]?1.f:0.f);
        }
        if ([type isEqual:@"float"]) return vec(float(scalar(x)));
        if ([type isEqual:@"vector2"]) {
            auto a=array(x,2);
            return vec(scalar(a[0]),scalar(a[1]),0);
        }
        return vector3(x);
    }
    // Differentiate affine coordinate chains once per snapshot. Store two
    // extra operands only on image reads whose footprint actually changes.
    struct Affine {
        float3 offset{},du{},dv{};
        bool known=false;
        bool uniform() const { return known && !simd_any(du!=0) && !simd_any(dv!=0); }
    };
    std::vector<Affine> derivatives{Affine{}};
    Affine gradient(Instruction inst) const {
        Affine result=rawGradient(inst);
        if (!result.known || inst.op==Literal) return result;
        // Match patternValue's scalar splat and vector2 padding even on
        // conversions and on broadcasts from a scalar into a vector.
        for (float3 *v:{&result.offset,&result.du,&result.dv}) {
            if (inst.value.x==1) *v=vec(v->x);
            if (inst.value.x==2) v->z=0;
        }
        return result;
    }
    Affine rawGradient(Instruction inst) const {
        auto a=derivatives[inst.a],b=derivatives[inst.b];
        switch (inst.op) {
        case Literal: return {inst.value,{},{},true};
        case Coordinates: return {{},vec(1,0,0),vec(0,1,0),true};
        case Convert: return a;
        case DotProduct: {
            if (!b.uniform()) std::swap(a,b);
            if (!b.uniform()) return {};
            return {vec(dot(a.offset,b.offset)),vec(dot(a.du,b.offset)),vec(dot(a.dv,b.offset)),a.known};
        }
        case IfGreater: case IfGreaterEqual: case IfEqual: {
            if (!a.uniform() || !b.uniform()) return {};
            bool select=inst.op==IfGreater ? a.offset.x>b.offset.x :
                        inst.op==IfGreaterEqual ? a.offset.x>=b.offset.x : a.offset.x==b.offset.x;
            return derivatives[select?inst.c:inst.d];
        }
        case Add: return {a.offset+b.offset,a.du+b.du,a.dv+b.dv,a.known && b.known};
        case Subtract: return {a.offset-b.offset,a.du-b.du,a.dv-b.dv,a.known && b.known};
        case Multiply:
            if (!b.uniform()) std::swap(a,b);
            if (!b.uniform()) return {};
            return {a.offset*b.offset,a.du*b.offset,a.dv*b.offset,a.known};
        case Divide: {
            if (!b.uniform()) return {};
            float3 scale{};
            for (uint i=0;i<3;i++) scale[i]=fabs(b.offset[i])<1.e-16f?0:1.f/b.offset[i];
            return {a.offset*scale,a.du*scale,a.dv*scale,a.known};
        }
        case Rotate: {
            if (!b.uniform()) return {};
            float r=-b.offset.x*piM/180;
            auto rotate=[&](float3 v){return vec(v.x*cos(r)-v.y*sin(r),v.y*cos(r)+v.x*sin(r),0);};
            return {rotate(a.offset),rotate(a.du),rotate(a.dv),a.known};
        }
        case Extract: return {vec(a.offset[inst.extra]),vec(a.du[inst.extra]),vec(a.dv[inst.extra]),a.known};
        case Pair: return {vec(a.offset.x,b.offset.x,0),vec(a.du.x,b.du.x,0),
                           vec(a.dv.x,b.dv.x,0),a.known && b.known};
        default: return {};
        }
    }
    // Only differentiate the subgraph used as a mipmapped coordinate.
    // Lower both columns into ordinary virtual registers before allocation,
    // keeping the interpreter, device layout and live register limit unchanged.
    std::vector<uint> definition{0};
    std::map<uint,bool> supported;
    std::map<std::pair<uint,uint>,uint> columns;
    // Share literal slopes and common factors between U and V for one
    // lookup. Keeping temporaries across unrelated reads extends live ranges.
    std::map<std::array<float,3>,uint> constants;
    std::map<std::array<uint,5>,uint> operations;
    bool differentiable(uint id) {
        if (derivatives[id].known) return true;
        auto found=supported.find(id);
        if (found!=supported.end()) return found->second;
        auto x=code[definition[id]];
        bool ok=false;
        switch (x.op) {
        case Convert: case Extract: case Sine: case Cosine: case Fraction: case Absolute:
        case SquareRoot: case ExpOp: case Magnitude: case Normalize:
        case TanOp: case AsinOp: case AcosOp: case LogOp:
        case FloorOp: case Ceiling: case RoundOp: case SignOp:
            ok=differentiable(x.a); break;
        case Add: case Subtract: case Invert: case Multiply: case Divide: case DotProduct:
        case CrossProduct: case Pair: case Atan2Op: case Rotate:
        case Minimum: case Maximum: case Modulo: case StepOp: case Gamma: case Power:
        case InsideMask: case OutsideMask: case Luma:
            ok=differentiable(x.a) && differentiable(x.b); break;
        case Combine: case Mix: case Contrast: case Clamp: case Smooth:
        case BlendDifference: case BlendScreen: case RampX: case RampY:
            ok=differentiable(x.a) && differentiable(x.b) && (!x.c || differentiable(x.c)); break;
        case IfGreater: case IfGreaterEqual: case IfEqual: case Remap: case Ramp:
            ok=differentiable(x.a) && differentiable(x.b) && differentiable(x.c) &&
               differentiable(x.d) && (!x.e || differentiable(x.e)); break;
        default: break;
        }
        return supported[id]=ok;
    }
    uint column(uint id,uint axis) {
        auto key=std::make_pair(id,axis);
        auto found=columns.find(key);
        if (found!=columns.end()) return found->second;
        // Register zero is a constant zero in both interpreters. Skip
        // products with a zero tangent and don't emit their expensive factors.
        auto constant=[&](float3 value) -> uint {
            if (!simd_any(value!=0)) return 0;
            check(finite3(value),"Nonfinite texture derivative");
            std::array<float,3> key{value.x,value.y,value.z};
            auto &reg=constants[key];
            if (!reg) reg=emit({value,Literal,0,0,0,0,0,0,0});
            return reg;
        };
        auto op=[&](uint kind,uint a,uint b=0,uint c=0,uint extra=0) -> uint {
            if (!b && (kind==Add || kind==Subtract)) return a;
            if (!a && kind==Add) return b;
            if ((kind==Multiply || kind==CrossProduct || kind==DotProduct) && (!a || !b)) return 0;
            if (kind==Divide && !a) return 0;
            if (kind==Subtract && a==b) return 0;
            if (kind==Mix && a==b) return a;
            if (kind==Extract && derivatives[a].uniform())
                return constant(vec(derivatives[a].offset[extra]));
            if ((kind==Pair || kind==Combine || kind==Mix || kind==Extract) && !a && !b &&
                (kind==Mix || !c)) return 0;
            if (kind==Multiply) {
                if (derivatives[a].uniform() && !simd_any(derivatives[a].offset!=1)) return b;
                if (derivatives[b].uniform() && !simd_any(derivatives[b].offset!=1)) return a;
            }
            auto &reg=operations[{kind,a,b,c,extra}];
            if (!reg) reg=emit({vec(3),kind,a,b,c,0,0,extra,0});
            return reg;
        };
        auto affine=derivatives[id];
        if (affine.known) return columns[key]=constant(axis?affine.dv:affine.du);
        // Copy the instruction before recursion. Emitting an instruction may
        // reallocate the stream. The two inputs to binary ops are not assumed uniform.
        auto x=code[definition[id]];
        // Work on the sampled branch. No delta impulse is approximated at
        // a discontinuity. Avoid emitting unused derivatives of selectors.
        switch (x.op) {
        case FloorOp: case Ceiling: case RoundOp: case SignOp: case StepOp:
            return columns[key]=0;
        case IfGreater: case IfGreaterEqual: case IfEqual: {
            uint yes=column(x.c,axis),no=column(x.d,axis);
            return columns[key]=yes==no?yes:emit({x.value,x.op,x.a,x.b,yes,no,0,0,0});
        }
        default: break;
        }
        uint a=x.a,b=x.b,da=column(a,axis);
        auto db=[&]() { return column(b,axis); };
        auto mul=[&](uint l,uint r) { return op(Multiply,l,r); };
        auto difference=[&](uint l,uint r) { return op(Subtract,l,r); };
        // min and max operate per component. At equality prefer the
        // first input, including the nested min(max()) used for clamp.
        auto choose=[&](uint left,uint right,uint dl,uint dr) {
            if (dl==dr) return dl;
            // Multiplying by complementary masks avoids cancellation
            // when one slope is much larger than the selected one.
            uint mask=op(StepOp,left,right);
            return op(Add,mul(mask,dl),dr?mul(difference(constant(vec(1)),mask),dr):0);
        };
        auto derivative=[&]() -> uint {
            if (!da && !b && !x.c) return 0;
            switch (x.op) {
            case Convert: case Fraction: return da;
            case Extract: return op(Extract,da,0,0,x.extra);
            case Pair: case Add: case Subtract: return op(x.op,da,db());
            case Combine: {
                uint dy=db(),dz=column(x.c,axis);
                return op(Combine,da,dy,dz);
            }
            case Invert: return difference(db(),da);
            case Multiply: case DotProduct: case CrossProduct: case Luma: case InsideMask: {
                uint kind=x.op==Luma?DotProduct:x.op==InsideMask?Multiply:x.op;
                uint left=op(kind,da,b);
                return op(Add,left,op(kind,a,db()));
            }
            case OutsideMask: {
                uint left=da?mul(da,difference(constant(vec(1)),b)):0;
                return difference(left,mul(a,db()));
            }
            case Minimum: return choose(b,a,da,db());
            case Maximum: return choose(a,b,da,db());
            case Clamp: {
                uint low=choose(a,b,da,db()),high=column(x.c,axis);
                return low==high?low:choose(x.c,op(Maximum,a,b),low,high);
            }
            case Modulo: {
                uint step=db();
                return step?difference(da,mul(step,op(FloorOp,op(Divide,a,b)))):da;
            }
            case Gamma: case Power: {
                if (x.op==Power && derivatives[b].uniform()) {
                    if (!da || !simd_any(derivatives[b].offset!=1)) return da;
                    uint exponent=constant(derivatives[b].offset-vec(1));
                    return mul(mul(b,op(Power,a,exponent)),da);
                }
                // On the positive domain, dy = y (b da/a + log(a) db).
                // Match the reciprocal in the MaterialX lowering of gamma.
                uint dy=db();
                if (!da && !dy) return 0;
                uint base=a,exponent=b;
                if (x.op==Gamma) {
                    base=op(Maximum,a,0);
                    exponent=op(Divide,constant(vec(1)),b);
                    if (dy) dy=op(Divide,difference(0,mul(exponent,dy)),b);
                }
                uint change=mul(exponent,op(Divide,da,base));
                if (dy) change=op(Add,change,mul(op(LogOp,base),dy));
                return mul(id,change);
            }
            case Divide: return op(Divide,difference(da,mul(id,db())),b);
            case Contrast: {
                uint dy=db(),dz=column(x.c,axis);
                uint base=op(Add,mul(difference(da,dz),b),dz);
                return dy?op(Add,base,mul(difference(a,x.c),dy)):base;
            }
            case Smooth: case Remap: {
                if (x.op==Remap && derivatives[b].uniform() && derivatives[x.c].uniform() &&
                    derivatives[x.d].uniform() && derivatives[x.e].uniform()) {
                    float3 span=derivatives[x.c].offset-derivatives[b].offset;
                    float3 scale=derivatives[x.e].offset-derivatives[x.d].offset;
                    for (uint i=0;i<3;++i) scale[i]=fabs(span[i])<1.e-16f?0:scale[i]/span[i];
                    return da?mul(da,constant(scale)):0;
                }
                // Differentiate the normalized coordinate, including
                // movement of the lower and upper bounds.
                uint dl=db(),dh=column(x.c,axis);
                uint lo=x.d?column(x.d,axis):0,hi=x.e?column(x.e,axis):0;
                if (!da && !dl && !dh && !lo && !hi) return 0;
                uint span=difference(x.c,b),t=op(Divide,difference(a,b),span);
                uint dt=op(Divide,difference(difference(da,dl),mul(t,difference(dh,dl))),span);
                if (x.op==Remap) return op(Add,op(Mix,lo,hi,t),mul(dt,difference(x.e,x.d)));
                uint one=constant(vec(1)),s=op(Clamp,t,0,one);
                return mul(mul(constant(vec(6)),mul(s,difference(one,s))),dt);
            }
            case BlendScreen: case BlendDifference: {
                uint dy=db(),weight=column(x.c,axis);
                if (!da && !dy && !weight) return 0;
                uint delta,change;
                if (x.op==BlendScreen) {
                    uint inverse=difference(constant(vec(1)),b);
                    delta=weight?mul(a,inverse):0;
                    change=difference(mul(da,inverse),mul(a,dy));
                } else {
                    uint gap=difference(a,b);
                    delta=weight?difference(op(Absolute,gap),b):0;
                    change=difference(mul(op(SignOp,gap),difference(da,dy)),dy);
                }
                return op(Add,dy,op(Add,mul(x.c,change),mul(weight,delta)));
            }
            case RampX: case RampY: case Ramp: {
                // Interpolate the corner tangents and add the coordinate
                // terms. With no texcoord input the ramp uses the mesh UV.
                uint coord=x.op==Ramp?x.e:x.c;
                uint dt=coord?column(coord,axis):0;
                uint dy=db(),dc=x.op==Ramp?column(x.c,axis):0,dd=x.op==Ramp?column(x.d,axis):0;
                uint base=0;
                if (da || dy || dc || dd)
                    base=emit({x.value,x.op,da,dy,x.op==Ramp?dc:coord,dd,x.e,0,0});
                bool horizontal=x.op!=RampY && (coord || !axis);
                bool vertical=x.op!=RampX && (coord || axis);
                if ((coord && !dt) || (!horizontal && !vertical)) return base;
                uint uv=coord?coord:op(Coordinates,0);
                uint inside=mul(op(StepOp,uv,0),op(StepOp,constant(vec(1)),uv));
                uint velocity=coord?mul(dt,inside):inside;
                if (horizontal) {
                    uint dx=x.op==RampX?difference(b,a):op(RampY,difference(b,a),difference(x.d,x.c),coord);
                    base=op(Add,base,mul(dx,op(Extract,velocity,0,0,0)));
                }
                if (vertical) {
                    uint dySlope=x.op==RampY?difference(a,b):op(RampX,difference(a,x.c),difference(b,x.d),coord);
                    base=op(Add,base,mul(dySlope,op(Extract,velocity,0,0,1)));
                }
                return base;
            }
            case Mix: {
                uint base=op(Mix,da,db(),x.c);
                uint weight=column(x.c,axis);
                return weight?op(Add,base,mul(weight,difference(b,a))):base;
            }
            case Rotate: {
                // Positive MaterialX angles turn clockwise in UV space.
                uint angle=db(),base=da?op(Rotate,da,b):0;
                if (!angle) return base;
                uint tangent=op(Rotate,id,constant(vec(90)));
                return op(Add,base,mul(tangent,mul(angle,constant(vec(piM/180)))));
            }
            case Sine: return mul(op(Cosine,a),da);
            case Cosine: return op(Subtract,0,mul(op(Sine,a),da));
            case ExpOp: return mul(id,da);
            case LogOp: return op(Divide,da,op(Maximum,a,0));
            case TanOp: {
                uint square=mul(id,id);
                return mul(da,op(Add,square,constant(vec(1))));
            }
            case AsinOp: case AcosOp: {
                uint square=mul(a,a);
                uint denominator=op(SquareRoot,difference(constant(vec(1)),square));
                return op(Divide,x.op==AsinOp?da:difference(0,da),denominator);
            }
            case Absolute: return mul(op(SignOp,a),da);
            case SquareRoot: return op(Divide,da,op(Add,id,id));
            case Magnitude: return op(Divide,op(DotProduct,a,da),id);
            case Normalize: {
                uint projection=mul(id,op(DotProduct,id,da));
                uint tangent=difference(da,projection);
                return op(Divide,tangent,op(Magnitude,a));
            }
            case Atan2Op: {
                uint left=mul(b,da),right=mul(a,db());
                uint numerator=difference(left,right);
                if (!numerator) return 0;
                uint aa=mul(a,a),bb=mul(b,b);
                return op(Divide,numerator,op(Add,aa,bb));
            }
            default: throw std::runtime_error("Unsupported derivative operation");
            }
        };
        uint r=derivative();
        if (r && (x.op==Convert || (x.value.x==2 && x.op!=Pair && x.op!=Rotate)))
            r=emit({x.value,Convert,r,0,0,0,0,0,0});
        return columns[key]=r;
    }
    uint emit(Instruction inst) {
        uint coord=inst.op==Image?inst.b:inst.op==Height?inst.a:0;
        if ((inst.op==Image || inst.op==Height) && &code==&scene.surfaces.program &&
            scene.surfaces.atlas.images.at(inst.extra-1).levels>1) {
            auto &stats=scene.surfaces.footprints;
            if (!coord) ++stats.mesh;
            else {
                auto transform=derivatives[coord];
                if (transform.known && !simd_any(transform.du!=vec(1,0,0)) && !simd_any(transform.dv!=vec(0,1,0)))
                    ++stats.mesh;
                else if (differentiable(coord)) {
                    uint start=next;
                    constants.clear();
                    operations.clear();
                    inst.d=column(coord,0);
                    inst.e=column(coord,1);
                    // A zero first operand is reserved for untransformed
                    // footprints. Keep an explicit zero for constant U maps.
                    if (!inst.d) inst.d=emit({vec(0),Literal,0,0,0,0,0,0,0});
                    stats.instructions+=next-start;
                    if (transform.known) ++stats.affine;
                    else ++stats.dynamic;
                } else ++stats.fallback;
            }
        }
        definition.push_back(uint(code.size()));
        derivatives.push_back(gradient(inst));
        check(next<=2048,"Too many graph values");
        inst.result=next++;
        code.push_back(inst);
        return inst.result;
    }
    // Allocate physical registers only for live values. Long chains and
    // standard-library graphs can generate many more values than are live at once.
    void allocate(uint start) {
        std::vector<uint> last(next),slot(next);
        std::vector<uint> freeSlots;
        for (uint i=63;i;i--) freeSlots.push_back(i);
        for (uint i=start+1;i<code.size();++i) {
            auto &x=code[i];
            for (uint r:{x.a,x.b,x.c,x.d,x.e}) last[r]=i;
        }
        for (uint i=start+1;i<code.size();++i) {
            auto &x=code[i];
            for (auto arg:{&x.a,&x.b,&x.c,&x.d,&x.e}) {
                uint r=*arg;
                *arg=slot[r];
                if (r && last[r]==i) {
                    freeSlots.push_back(slot[r]);
                    last[r]=0;
                }
            }
            if (x.result) {
                check(!freeSlots.empty(),"More than 63 simultaneously live values");
                bool live=last[x.result]!=0;
                slot[x.result]=freeSlots.back();
                x.result=freeSlots.back();
                if (live) freeSlots.pop_back();
            }
        }
    }
    uint operand(id x,NSString *type,bool broadcast=false) {
        if (link(x)) {
            NSString *key=x[@"node"];
            check([x count]==1 && [key isKindOfClass:[NSString class]] && nodes[key],"Missing or malformed graph link");
            uint reg=node(key);
            NSString *src=nodes[key][@"type"];
            check([src isEqual:type] || (broadcast && [src isEqual:@"float"]) ||
                  ([type isEqual:@"triple"] && ([src isEqual:@"color3"] || [src isEqual:@"vector3"])) ||
                  [type isEqual:@"any"],"Graph socket type mismatch");
            return reg;
        }
        if (broadcast && [x isKindOfClass:[NSNumber class]]) type=@"float";
        if ([type isEqual:@"any"]) type=[x isKindOfClass:[NSArray class]]?([x count]==2?@"vector2":@"vector3"):@"float";
        auto v=value(x,type);
        check(simd_reduce_max(simd_abs(v))<=1.e8f,"Graph literal magnitude");
        return emit({v,Literal,0,0,0,0,0,0,0});
    }
    uint node(NSString *key) {
        if (done[key]) return [done[key] unsignedIntValue];
        check(![visiting containsObject:key],"Material graph cycle");
        [visiting addObject:key];
        NSDictionary *n=nodes[key];
        check(link(n) && n.count==3 && [n[@"op"] isKindOfClass:[NSString class]] &&
              [n[@"type"] isKindOfClass:[NSString class]] && link(n[@"inputs"]),"Expected op, type and inputs on node");
        NSString *type=n[@"type"];
        NSDictionary *args=n[@"inputs"],*spec=patterns[n[@"op"]];
        check(spec && [spec[@"types"] containsObject:type],"Unknown pattern or output type");
        NSArray *names=spec[@"inputs"];
        for (NSString *name in args) check([names containsObject:name],"Unknown node parameter");
        Instruction ins{};
        uint op=ins.op=[spec[@"opcode"] unsignedIntValue];
        uint *refs[]={&ins.a,&ins.b,&ins.c,&ins.d,&ins.e};
        if (op==NormalMap || op==WorldT || op==WorldB) needsTangent=true;
        if (op==Coordinates || needsTangent) uv=true;
        for (uint i=0;i<names.count;i++) {
            NSString *name=names[i],*want=type;
            id arg=args[name];
            if ([name isEqual:@"texcoord"]) {
                want=@"vector2";
                if (!arg) { uv=true; continue; }
            }
            if (op>=Noise2D && op<=Worley3D && ![name isEqual:@"texcoord"]) {
                if ([name isEqual:@"position"]) {
                    if (!arg) continue;
                    want=@"vector3";
                } else if ([name isEqual:@"amplitude"]) {
                    want=[type isEqual:@"float"]?@"float":@"vector3";
                    *refs[i]=operand(arg,want,true);
                    continue;
                } else {
                    want=@"float";
                    NSArray *limits=spec[@"limits"][name];
                    if (limits && !link(arg)) {
                        double val=scalar(arg);
                        check(val>=[limits[0] doubleValue] && val<=[limits[1] doubleValue],"Noise control out of range");
                    }
                    if ([name isEqual:@"style"] || [name isEqual:@"octaves"]) {
                        ins.extra=indexValue(arg);
                        continue;
                    }
                }
            }
            if (op==Image && !i) {
                uint ix=indexValue(arg);
                const auto &images=scene.surfaces.atlas.images;
                check(ix<images.size(),"Missing image texture");
                check([type isEqual:@"color3"] || images[ix].role==Raw,"Data image requires raw texture");
                ins.extra=ix+1;
                continue;
            }
            if (op==Height) {
                if (!i) {
                    check(link(arg),"Height requires a scalar image");
                    uint reg=operand(arg,@"float");
                    auto it=std::find_if(code.rbegin(),code.rend(),[reg](const Instruction &x){return x.result==reg;});
                    check(it!=code.rend() && it->op==Image,"Height requires a direct image");
                    ins.extra=it->extra; ins.a=it->b;
                    continue;
                }
                want=@"float";
                if (!arg) arg=@1;
            }
            auto pair=[&](id value) {
                return ([value isKindOfClass:[NSArray class]] && [value count]==2) ||
                    (link(value) && [value[@"node"] isKindOfClass:[NSString class]] && link(nodes[value[@"node"]]) &&
                     [nodes[value[@"node"]][@"type"] isEqual:@"vector2"]);
            };
            if (op==Extract) {
                if (i) {
                    ins.extra=indexValue(arg ?: @0);
                    check(ins.extra<(pair(args[@"in"])?2u:3u),"Extract index outside vector");
                    continue;
                }
                want=pair(arg)?@"vector2":@"triple";
            }
            if (op==Combine || op==Pair || ((op==Rotate || op==Rotate3) && i==1) ||
                ((op==IfGreater || op==IfGreaterEqual || op==IfEqual) && i<2) ||
                ((op==InsideMask || op==OutsideMask) && i==1) ||
                ((op==BlendScreen || op==BlendDifference) && i==2)) want=@"float";
            if (op==NormalMap && i) {
                if (!arg) arg=@1;
                want=@"float";
                if ((link(arg) && [arg[@"node"] isKindOfClass:[NSString class]] && link(nodes[arg[@"node"]]) &&
                     [nodes[arg[@"node"]][@"type"] isEqual:@"vector2"]) || [arg isKindOfClass:[NSArray class]]) want=@"vector2";
            }
            if (op==DotProduct || op==Magnitude) want=pair(args[names[0]])?@"vector2":@"vector3";
            if (op==Convert) want=@"any";
            if (op==Invert && i && !arg) arg=@1;
            check(arg!=nil,"Missing node input");
            bool scale=(i && (op==Invert || op==Add || op==Multiply || op==Subtract || op==Divide ||
                    op==Minimum || op==Maximum || op==Power || op==Remap || op==Contrast || op==Gamma ||
                    op==Clamp || op==Smooth || op==Modulo || op==StepOp || (op==Mix && i==2)));
            *refs[i]=operand(arg,want,scale);
            if (op==Literal) ins.op=Convert;
        }
        ins.value.x=[type isEqual:@"float"]?1:([type isEqual:@"vector2"]?2:3);
        uint r=emit(ins);
        [visiting removeObject:key];
        done[key]=@(r);
        return r;
    }
    Material compile() {
        uint start=uint(code.size());
        code.emplace_back();
        for (NSString *key in [inputs.allKeys sortedArrayUsingSelector:@selector(compare:)]) {
            NSDictionary *field=sockets[key];
            if (!field) throw std::runtime_error(std::string("Unsupported OpenPBR socket ")+key.UTF8String);
            NSString *type=field[@"type"];
            id input=inputs[key];
            Instruction ins{};
            ins.op=Store;
            ins.extra=[field[@"socket"] unsignedIntValue];
            try {
                if (link(input)) ins.a=operand(input,type);
                else {
                    ins.value=value(input,type);
                    if (field[@"minimum"]) {
                        check(simd_reduce_min(ins.value)>=[field[@"minimum"] floatValue] &&
                              simd_reduce_max(ins.value)<=[field[@"maximum"] floatValue],"Outside socket range");
                    } else if ([type isEqual:@"vector3"])
                        check(length_squared(ins.value)>1.e-16f && length_squared(ins.value)<1.e16f,"Invalid shading axis");
                }
            } catch (const std::exception &e) {
                throw std::runtime_error(std::string("OpenPBR ")+key.UTF8String+" - "+e.what());
            }
            code.push_back(ins);
        }
        if (material[@"displacement"]) {
            auto d=object(material[@"displacement"],@"materials.displacement");
            NSString *type=d[@"type"] ?: @"float";
            check([type isEqual:@"float"] || [type isEqual:@"vector3"],"Invalid displacement type");
            auto &disp=scene.displacements[uint(scene.materials.size())];
            disp.tangent=[type isEqual:@"vector3"];
            GraphReader offset(scene,material,&disp.code);
            disp.code.emplace_back();
            Instruction end{};
            end.op=Store;
            end.a=offset.operand(d[@"value"],type);
            end.b=offset.operand(d[@"scale"] ?: @1,@"float");
            end.extra=disp.tangent;
            disp.code.push_back(end);
            for (const auto &inst:disp.code)
                check(inst.op!=ViewDirection,"Displacement cannot depend on the view direction");
            offset.allocate(0);
            disp.code[0].a=uint(disp.code.size()-1);
            [done addEntriesFromDictionary:offset.done];
            uv|=offset.uv || disp.tangent;
        }
        check(done.count==nodes.count,"Unreachable nodes in material graph");
        auto active=[&](NSString *key){ return link(inputs[key]) || [inputs[key] floatValue]>0; };
        bool solid=![inputs[@"geometry_thin_walled"] boolValue] &&
                   (active(@"subsurface_weight") || active(@"transmission_weight"));
        // Depth-zero transmission uses a surface tint, with no interior
        // extinction to strand on the path when a cutout skips an exit.
        bool medium=solid && (active(@"subsurface_weight") || active(@"transmission_depth"));
        check(!medium || !inputs[@"geometry_opacity"] ||
              (!link(inputs[@"geometry_opacity"]) && [inputs[@"geometry_opacity"] floatValue]==1),
              "Closed interiors require full coverage");
        allocate(start);
        code[start].a=uint(code.size()-start-1);
        code[start].b=solid;
        code[start].c=inputs[@"geometry_opacity"]!=nil;
        code[start].extra=needsTangent;
        if (uv || material[@"uv_set"]) {
            auto &mapping=scene.surfaces.mappings[uint(scene.materials.size())];
            if (material[@"uv_set"]) mapping.uv=attributeName(material[@"uv_set"]);
        }
        return {vec(1),0,1,OpenPBR,start};
    }
};
