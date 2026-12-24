#pragma once
#include <array>
#include <map>
#include <string>
#include <variant>

namespace mote {
// Typed interchange between scene adapters and the common graph compiler.
// A string is an internal edge, never a path.
using PortValue=std::variant<bool,int,float,std::array<float,2>,float3,std::string>;
using PortMap=std::map<std::string,PortValue>;
struct PatternNode {
    std::string op,type;
    PortMap inputs;
};
struct SurfaceNetwork {
    std::string uv;
    PortMap inputs;
    PortMap displacement;
    std::string displacementType;
    std::map<std::string,PatternNode> nodes;
};
}
