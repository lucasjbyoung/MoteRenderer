#pragma once
#include "pbr_fields.h"
// Included by controls.h. Keep JSON interchange objects out of the renderer.
namespace mote {
inline NSDictionary *pbrSockets() {
    auto fields=[NSMutableDictionary dictionary];
    auto socket=[&](NSString *key,Socket index,NSString *type,NSString *description,id initial,NSNumber *lo,NSNumber *hi) {
        NSMutableDictionary *spec=[@{@"socket":@(index),@"type":type,@"description":description} mutableCopy];
        if (initial) spec[@"default"]=initial;
        if (lo) { spec[@"minimum"]=lo; spec[@"maximum"]=hi; }
        fields[key]=spec;
    };
#define PBR_FLOAT(name,x,lo,hi,doc) socket(@#name,Socket_##name,@"float",@doc,@(x),@(lo),@(hi));
#define PBR_COLOR(name,r,g,b,doc) socket(@#name,Socket_##name,@"color3",@doc,@[@(r),@(g),@(b)],@0,@1);
#define PBR_AXIS(name,doc) socket(@#name,Socket_##name,@"vector3",@doc,nil,nil,nil);
#define PBR_BOOL(name,doc) socket(@#name,Socket_##name,@"boolean",@doc,@NO,nil,nil);
#include "pbr_fields.def"
#undef PBR_COLOR
#undef PBR_FLOAT
#undef PBR_AXIS
#undef PBR_BOOL
    return fields;
}
inline NSDictionary *pbrPatterns() {
    // Positional order is also the shared register operand order.
    auto ops=[NSMutableDictionary dictionary];
    auto op=[&](NSString *name,uint code,NSString *args,NSString *types=@"float color3 vector3 vector2") {
        ops[name]=@{@"opcode":@(code),@"inputs":args.length?[args componentsSeparatedByString:@" "]:@[],
                    @"types":[types componentsSeparatedByString:@" "]};
    };
    op(@"constant",Literal,@"value");
    op(@"texcoord",Coordinates,@"",@"vector2");
    op(@"image",Image,@"texture texcoord",@"color3 vector3 float");
    op(@"extract",Extract,@"in index",@"float");
    op(@"combine3",Combine,@"in1 in2 in3",@"color3 vector3");
    op(@"heighttonormal",Height,@"in scale",@"vector3");
    op(@"normalmap",NormalMap,@"in scale",@"vector3");
    op(@"invert",Invert,@"in amount");
    op(@"add",Add,@"in1 in2");
    op(@"subtract",Subtract,@"in1 in2");
    op(@"multiply",Multiply,@"in1 in2");
    op(@"divide",Divide,@"in1 in2");
    op(@"mix",Mix,@"bg fg mix");
    op(@"clamp",Clamp,@"in low high");
    op(@"power",Power,@"in1 in2");
    op(@"min",Minimum,@"in1 in2");
    op(@"max",Maximum,@"in1 in2");
    op(@"absval",Absolute,@"in");
    op(@"dotproduct",DotProduct,@"in1 in2",@"float");
    op(@"normalize",Normalize,@"in",@"vector3 vector2");
    op(@"crossproduct",CrossProduct,@"in1 in2",@"vector3");
    op(@"magnitude",Magnitude,@"in",@"float");
    op(@"convert",Convert,@"in");
    op(@"ramp4",Ramp,@"valuetl valuetr valuebl valuebr texcoord");
    op(@"remap",Remap,@"in inlow inhigh outlow outhigh");
    op(@"contrast",Contrast,@"in amount pivot");
    op(@"gamma",Gamma,@"in gamma");
    op(@"sin",Sine,@"in");
    op(@"cos",Cosine,@"in");
    op(@"floor",FloorOp,@"in");
    op(@"fract",Fraction,@"in");
    op(@"sqrt",SquareRoot,@"in");
    op(@"modulo",Modulo,@"in1 in2");
    op(@"smoothstep",Smooth,@"in low high");
    op(@"step",StepOp,@"in threshold");
    op(@"viewdirection",ViewDirection,@"",@"vector3");
    op(@"rotate3d",Rotate3,@"in amount axis",@"vector3");
    op(@"rotate2d",Rotate,@"in amount",@"vector2");
    op(@"combine2",Pair,@"in1 in2",@"vector2");
    op(@"ceil",Ceiling,@"in");
    op(@"round",RoundOp,@"in");
    op(@"tan",TanOp,@"in",@"float vector2 vector3");
    op(@"asin",AsinOp,@"in",@"float vector2 vector3");
    op(@"acos",AcosOp,@"in",@"float vector2 vector3");
    op(@"atan2",Atan2Op,@"iny inx",@"float vector2 vector3");
    op(@"ln",LogOp,@"in");
    op(@"exp",ExpOp,@"in");
    op(@"sign",SignOp,@"in");
    op(@"ifgreater",IfGreater,@"value1 value2 in1 in2");
    op(@"ifgreatereq",IfGreaterEqual,@"value1 value2 in1 in2");
    op(@"ifequal",IfEqual,@"value1 value2 in1 in2");
    op(@"ramplr",RampX,@"valuel valuer texcoord");
    op(@"ramptb",RampY,@"valuet valueb texcoord");
    op(@"luminance",Luma,@"in lumacoeffs",@"color3");
    op(@"rgbtohsv",RGBtoHSV,@"in",@"color3");
    op(@"hsvtorgb",HSVtoRGB,@"in",@"color3");
    op(@"inside",InsideMask,@"in mask",@"float color3");
    op(@"outside",OutsideMask,@"in mask",@"float color3");
    op(@"screen",BlendScreen,@"fg bg mix",@"float color3");
    op(@"difference",BlendDifference,@"fg bg mix",@"float color3");
    op(@"position",WorldP,@"",@"vector3");
    op(@"normal",WorldN,@"",@"vector3");
    op(@"tangent",WorldT,@"",@"vector3");
    op(@"bitangent",WorldB,@"",@"vector3");
    op(@"objectposition",ObjectP,@"",@"vector3");
    op(@"noise2d",Noise2D,@"amplitude pivot texcoord",@"float vector3 color3");
    op(@"noise3d",Noise3D,@"amplitude pivot position",@"float vector3 color3");
    op(@"cellnoise2d",Cell2D,@"texcoord",@"float");
    op(@"cellnoise3d",Cell3D,@"position",@"float");
    op(@"fractal2d",Fractal2D,@"amplitude octaves lacunarity diminish texcoord",@"float vector3 color3");
    op(@"fractal3d",Fractal3D,@"amplitude octaves lacunarity diminish position",@"float vector3 color3");
    op(@"worleynoise2d",Worley2D,@"texcoord jitter style",@"float");
    op(@"worleynoise3d",Worley3D,@"position jitter style",@"float");
    for (NSString *key in @[@"fractal2d",@"fractal3d",@"worleynoise2d",@"worleynoise3d"]) {
        NSMutableDictionary *info=[ops[key] mutableCopy];
        if ([key hasPrefix:@"fractal"])
            info[@"limits"]=@{@"octaves":@[@1,@8],@"lacunarity":@[@0,@4],@"diminish":@[@0,@1]};
        else info[@"limits"]=@{@"style":@[@0,@1],@"jitter":@[@0,@1]};
        ops[key]=info;
    }
    return ops;
}
}
