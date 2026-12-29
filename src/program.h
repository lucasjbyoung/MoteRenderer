// Plain shared records. Node indices address a material-local register file.
// Surface stores consume a register or an immediate triple.
enum PatternOpcode : uint {
    Literal, Coordinates, Image, Extract, Combine, NormalMap, Invert, Add, Subtract,
    Multiply, Divide, Mix, Clamp, Power, Minimum, Maximum, Absolute, DotProduct,
    Normalize, CrossProduct, Magnitude, Convert, Ramp, Remap, Contrast, Gamma,
    Sine, Cosine, FloorOp, Fraction, SquareRoot, Modulo, Smooth, StepOp, Rotate,
    Height, Pair, Ceiling, RoundOp, TanOp, AsinOp, AcosOp, Atan2Op, LogOp, ExpOp, SignOp,
    IfGreater, IfGreaterEqual, IfEqual, RampX, RampY, Luma, RGBtoHSV, HSVtoRGB,
    InsideMask, OutsideMask, BlendScreen, BlendDifference, WorldP, WorldN, WorldT, WorldB, ObjectP,
    Noise2D, Noise3D, Cell2D, Cell3D, Fractal2D, Fractal3D, Worley2D, Worley3D, Rotate3, ViewDirection, Store
};
struct Instruction {
    float3 value;
    uint op,a,b,c;
    uint d,e,extra,result;
};
static_assert(sizeof(Instruction)==48);
// Per-corner inputs to the separate, pre-traversal displacement kernel.
struct DetailPoint { float3 objectP,position,n,t,b,uv; };
static_assert(sizeof(DetailPoint)==96);
