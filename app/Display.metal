#include <metal_stdlib>
using namespace metal;
struct Vertex { float4 position [[position]]; float2 uv; };
struct Geometry { float4 zNormal; uint4 ids; };
struct View { float ev, split, zoom, offsetX, offsetY; uint pass; float left, top, width, height; };

vertex Vertex canvasVertex(uint i [[vertex_id]]) {
    float2 uv = float2((i << 1) & 2, i & 2);
    return {float4(uv * float2(2,-2) + float2(-1,1),0,1),uv};
}

fragment float4 canvasPixel(Vertex in [[stage_in]], texture2d<float> beauty [[texture(0)]],
                            texture2d<float> before [[texture(1)]], constant View &view [[buffer(0)]],
                            device const Geometry *geometry [[buffer(1)]]) {
    constexpr sampler image(coord::normalized, filter::linear, address::clamp_to_edge);
    float2 uv = (in.uv - 0.5 - float2(view.offsetX,view.offsetY)) / view.zoom + 0.5;
    if (view.pass == 0) {
        float3 rgb = in.uv.x < view.split ? before.sample(image,uv).xyz : beauty.sample(image,uv).xyz;
        // A separate texture keeps the surrounding full film immutable.
        if (view.width > 0) {
            float2 local = (uv - float2(view.left,view.top)) / float2(view.width,view.height);
            if (all(local >= 0.f) && all(local < 1.f)) rgb = before.sample(image,local).xyz;
        }
        float3 c = max(rgb,0.f) * exp2(view.ev);
        return float4(c / (1.f+c),1);
    }
    uint2 size = uint2(beauty.get_width(),beauty.get_height());
    uint2 p = min(uint2(saturate(uv)*float2(size)),size-1);
    Geometry g = geometry[p.x+p.y*size.x];
    if (g.zNormal.x == 0) return float4(0,0,0,1);
    if (view.pass == 1) return float4(.5f+.5f*g.zNormal.yzw,1);
    if (view.pass == 2) return float4(float3(1.f/(1.f+g.zNormal.x*.2f)),1);
    uint id = view.pass == 3 ? g.ids.x : g.ids.y;
    float3 color = .45f+.4f*cos(float(id)*2.4f+float3(0,2.1f,4.2f));
    return float4(id ? color : float3(0),1);
}
