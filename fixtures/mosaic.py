"""Author Mosaic's arches and inlaid floor, then package with the pinned SDK."""
import math
from pathlib import Path
import runpy
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
SDK = ROOT/"build/sdk/local/bin"


def arch(name, center, z, radius, width, shoulder, colour, angle):
    vertices, indices = [], []
    # March four corners of a rectangular section along the two legs and crown.
    rings = [(math.pi,0)] + [(math.pi*(1-i/64),shoulder) for i in range(65)] + [(0,0)]
    for i,(a,y) in enumerate(rings):
        for offset,depth in ((0,-.16),(0,.16),(-width,.16),(-width,-.16)):
            x = (radius+offset)*math.cos(a)
            vertices.append((center+x*math.cos(angle)+depth*math.sin(angle),
                             y+(radius+offset)*math.sin(a),z-x*math.sin(angle)+depth*math.cos(angle)))
        if i:
            for j in range(4):
                p,q = 4*(i-1)+j,4*(i-1)+(j+1)%4
                indices.extend([p,q,q+4,p,q+4,p+4])
    n = len(vertices)-4
    indices.extend([0,2,1,0,3,2,n,n+1,n+2,n,n+2,n+3])
    return f'''    def Mesh "{name}" {{
        int[] faceVertexCounts = {[3]*(len(indices)//3)}
        int[] faceVertexIndices = {indices}
        point3f[] points = {vertices}
        color3f[] primvars:displayColor = [{colour}]
        uniform token subdivisionScheme = "none"
    }}
'''


def generate(folder):
    folder.mkdir(parents=True,exist_ok=True)
    writer = runpy.run_path(str(ROOT/"fixtures/print_tile.py"))
    source = writer["generate"](folder)
    geometry = folder/"studio.usda"
    text = geometry.read_text().split('    def Xform "Stand"')[0]
    text = text.replace("4,0,-3","6,0,-6").replace("4,0,4","6,0,6")
    text = text.replace("(0, 1.4, 5)","(0, 2.6, 5.3)").replace(
        '        uniform token[] xformOpOrder = ["xformOp:translate"]',
        '        float xformOp:rotateX = -14\n        uniform token[] xformOpOrder = ["xformOp:translate","xformOp:rotateX"]')
    text = text.replace("(-0.6,3.5,1,1)","(-1.7,4.5,2,1)").replace("intensity = 12","intensity = 22")
    text += arch("Lagoon",-.58,-.42,1.35,.32,1.17,(.035,.49,.49),.4)
    text += arch("Tangerine",.88,.34,.97,.27,.75,(.92,.21,.06),-.45)
    text += arch("Honey",-.54,1.13,.62,.22,.47,(.96,.56,.11),.24)
    text += '''    def Mesh "Backdrop" {
        int[] faceVertexCounts = [3,3]
        int[] faceVertexIndices = [0,1,2,0,2,3]
        point3f[] points = [(-9,0,-3),(9,0,-3),(9,8,-3),(-9,8,-3)]
        color3f[] primvars:displayColor = [(0.28,0.35,0.46)]
        uniform token subdivisionScheme = "none"
    }
}
'''
    geometry.write_text(text)
    subprocess.run([SDK/"usdcat",geometry,"-o",folder/"geometry.usdc"],check=True)
    uv = folder/"primvars.usda"
    uv.write_text(uv.read_text().replace("@studio.usda@","@geometry.usdc@")
                  .replace("[(-1,0),(2,0),(2,1),(-1,1)]","[(-6,-6),(6,-6),(6,6),(-6,6)]"))
    stage = folder/"Mosaic.usda"
    material = source.read_text().replace("    defaultPrim", '    renderSettingsPrimPath = "/Mote/Render"\n    defaultPrim')
    maps = folder/"maps"
    maps.mkdir(exist_ok=True)
    palette = [(32,68,95),(232,207,158),(105,151,153),(238,230,210)]
    pixels = []
    for y in range(32):
        for x in range(32):
            u,v = abs(x-15.5),abs(y-15.5)
            pixels.append(palette[0 if max(u,v)>14 or u+v<6 else 1 if u+v<8 else 2 if u+v<15 else 3])
    writer["png"](maps/"color.png",pixels,size=32)
    for name in ("color","normal","rough"):
        if name!="color":
            (maps/(name+".png")).write_bytes((folder/(name+".png")).read_bytes())
        material = material.replace("@"+name+".png@","@maps/"+name+".png@")
    stage.write_text(material+'''
def Scope "Mote" {
    def RenderSettings "Render" {
        uniform int2 resolution = (800,600)
    }
}
''')
    package = folder/"Mosaic.usdz"
    subprocess.run([SDK/"usdzip",package.name,stage.name,uv.name,"geometry.usdc",
                    "maps/color.png","maps/normal.png","maps/rough.png"],cwd=folder,check=True)
    return package


if __name__ == "__main__":
    print(generate(Path(sys.argv[1])))
