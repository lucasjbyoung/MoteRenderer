"""Run under the optional MaterialX environment. No asset reads."""
import json
from pathlib import Path
import subprocess
import sys

from pattern_chart import chart
from pbr_cases import plate

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"tools"))
from materialx_io import COMPOUNDS, CLI, catalog, export_material, read_library, translate

lib=read_library()
for category in catalog(lib)["categories"]:
    assert catalog(lib,category)["definitions"],category

strip,_=chart()
for i,material in enumerate(strip["materials"]):
    out=export_material(strip,i,lib)
    bindings={b["node"]:b["index"] for b in out["bindings"]}
    strip["materials"][i]=translate(out["xml"],lib,bindings=bindings,textures=strip["textures"])["material"]
Path("chart.mote").write_text(json.dumps(strip))

count=0
for op in sorted(COMPOUNDS):
    tested=False
    for nd in lib[0].getMatchingNodeDefs(op):
        t=nd.getType()
        if t not in ("color3","float","vector3","vector2") or any(
                x.getType() in ("color4","vector4") for x in nd.getActiveInputs()):
            continue
        k={"color3":"base_color","vector3":"geometry_normal","float":"base_weight","vector2":"base_weight"}[t]
        helper='<magnitude name="size" type="float"><input name="in" type="vector2" nodename="test"/></magnitude>' if t=="vector2" else ""
        xml=f"""<materialx version="1.39">
          <{op} name="test" type="{t}" nodedef="{nd.getName()}"/>
          {helper}
          <open_pbr_surface name="p" type="surfaceshader">
            <input name="{k}" type="{'float' if helper else t}" nodename="{'size' if helper else 'test'}"/>
          </open_pbr_surface>
          <surfacematerial name="m" type="material">
            <input name="surfaceshader" type="surfaceshader" nodename="p"/>
          </surfacematerial>
        </materialx>"""
        scene=plate()
        scene["materials"]=[translate(xml,lib)["material"]]
        path=Path("compound.mote")
        path.write_text(json.dumps(scene))
        subprocess.run([CLI,"validate",path],check=True,stdout=subprocess.DEVNULL)
        export_material(scene,0,lib)
        tested=True
        count+=1
    assert tested,op
print(f"MaterialX SDK accepted chart export and {count} expanded signatures in {len(COMPOUNDS)} categories")
