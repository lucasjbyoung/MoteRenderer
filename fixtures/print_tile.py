"""Write a tiny original PNG/Preview Surface test set under a caller-owned directory."""
from pathlib import Path
import struct
import zlib
import sys


def png(path, colors, alpha=False, size=2):
    def chunk(tag, data):
        return struct.pack(">I",len(data)) + tag + data + struct.pack(">I",zlib.crc32(tag+data))
    image = b"".join(b"\0" + bytes(v for rgb in colors[start:start+size] for v in rgb)
                     for start in reversed(range(0,size*size,size)))
    path.write_bytes(b"\x89PNG\r\n\x1a\n" +
        chunk(b"IHDR",struct.pack(">IIBBBBB",size,size,8,6 if alpha else 2,0,0,0)) +
        chunk(b"IDAT",zlib.compress(image)) + chunk(b"IEND",b""))


COLOR = [(243,147,24),(12,64,165),(24,130,67),(184,42,16)]
NORMAL = [(170,127,247),(95,127,247),(127,96,247),(127,161,247)]
ROUGH = [(r,r,r) for r in (110,153,90,128)]


def generate(folder):
    for name, colors in (("color",COLOR),("normal",NORMAL),("rough",ROUGH)):
        png(folder/(name+".png"),colors)
    for f in ("studio.usda","primvars.usda"):
        (folder/f).write_bytes(Path(__file__).with_name(f).read_bytes())
    stage=folder/"print.usda"
    stage.write_text('''#usda 1.0
(
    defaultPrim = "Studio"
    metersPerUnit = 1
    upAxis = "Y"
    subLayers = [@primvars.usda@]
)
over "Studio" {
    over "Floor" (prepend apiSchemas = ["MaterialBindingAPI"]) {
        rel material:binding = </Studio/Ink>
    }
    def Material "Ink" {
        token outputs:surface.connect = </Studio/Ink/Surface.outputs:surface>
        def Shader "Surface" {
            uniform token info:id = "UsdPreviewSurface"
            color3f inputs:diffuseColor.connect = </Studio/Ink/Color.outputs:rgb>
            float inputs:metallic = 1
            normal3f inputs:normal.connect = </Studio/Ink/Normal.outputs:rgb>
            float inputs:roughness.connect = </Studio/Ink/Rough.outputs:r>
            token outputs:surface
        }
        def Shader "UV" {
            uniform token info:id = "UsdPrimvarReader_float2"
            string inputs:varname = "UVMap"
            float2 outputs:result
        }
        def Shader "Color" {
            uniform token info:id = "UsdUVTexture"
            asset inputs:file = @color.png@
            token inputs:sourceColorSpace = "sRGB"
            token inputs:wrapS = "repeat"
            token inputs:wrapT = "repeat"
            float2 inputs:st.connect = </Studio/Ink/UV.outputs:result>
            float3 outputs:rgb
        }
        def Shader "Normal" {
            uniform token info:id = "UsdUVTexture"
            asset inputs:file = @normal.png@
            token inputs:sourceColorSpace = "raw"
            token inputs:wrapS = "repeat"
            token inputs:wrapT = "repeat"
            float4 inputs:scale = (2,2,2,1)
            float4 inputs:bias = (-1,-1,-1,0)
            float2 inputs:st.connect = </Studio/Ink/UV.outputs:result>
            float3 outputs:rgb
        }
        def Shader "Rough" {
            uniform token info:id = "UsdUVTexture"
            asset inputs:file = @rough.png@
            token inputs:sourceColorSpace = "raw"
            token inputs:wrapS = "repeat"
            token inputs:wrapT = "repeat"
            float2 inputs:st.connect = </Studio/Ink/UV.outputs:result>
            float outputs:r
        }
    }
}
''')
    return stage


if __name__=="__main__":
    output=Path(sys.argv[1])
    output.mkdir()
    print(generate(output))
