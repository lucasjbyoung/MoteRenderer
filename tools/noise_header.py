"""Adapt only the pinned MaterialX library's public vector syntax for C++ and MSL."""
from hashlib import sha256
from pathlib import Path
import re
import MaterialX as mx

source=Path(mx.__file__).parent/"libraries/stdlib/genglsl/lib/mx_noise.glsl"
raw=source.read_bytes()
if sha256(raw).hexdigest()!="5dfc4ec072be4a43c54e96bffa6f0b6aa8f347b81f20cd4126aead98af43fb92":
    raise SystemExit("Expected the reviewed MaterialX 1.39.6 noise library")
notice,body=raw.decode().split("*/",1)
print(notice+"*/")
print("""// Adapted by Mote from MaterialX 1.39.6. GLSL to C++ and MSL vector
// types, reference parameters and float literals. Original notice retained.
namespace mote_noise {
#ifdef __METAL_VERSION__
using vec2 = float2;
using vec3 = float3;
using vec4 = float4;
using uvec3 = uint3;
#else
using uint = unsigned int;
using glm::vec2;
using glm::vec3;
using glm::vec4;
using glm::uvec3;
using glm::sqrt;
using glm::dot;
using std::abs;
using std::floor;
using std::max;
using std::sqrt;
#endif""")
body=body.replace("out int ","LOCAL int &").replace("inout uint ","LOCAL uint &")
body=re.sub(r"(?<![\w.])(\d+\.\d+(?:[eE][+-]?\d+)?)(?![\w.])",r"\1f",body)
print(body)
print("}")
