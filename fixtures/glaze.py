"""Self-authored OpenPBR test still, shared geometry with Inlay."""
import json
from pathlib import Path
import subprocess
import sys
from inlay import decorate


def scene():
    s = decorate(json.loads(subprocess.check_output([sys.executable, Path(__file__).with_name("atelier.py")])))
    def material(**values):
        return dict(kind="open_pbr_surface", inputs=values)
    m = s["materials"]
    m[2] = material(base_color=[.95,.57,.21],base_metalness=1,specular_roughness=.27,
                    specular_roughness_anisotropy=.67,geometry_tangent=[0,1,0])
    m[3] = material(transmission_weight=1,transmission_depth=.18,transmission_color=[.21,.88,.74],
                    specular_roughness=.08,specular_ior=1.51)
    m[4] = material(base_color={"node":"enamel"},coat_weight=.85,coat_roughness=.16,
                    base_diffuse_roughness=.45,specular_roughness=.43)
    m[4]["nodes"] = {"enamel":dict(op="image",type="color3",inputs={"texture":0})}
    m[5] = material(fuzz_weight=.7,fuzz_roughness=.43,fuzz_color=[.96,.72,.54],
                    base_color=[.35,.035,.025],specular_roughness=.65)
    m.append(material(base_metalness=1,base_color=[.74,.78,.82],thin_film_weight=1,
                      thin_film_thickness=.368,thin_film_ior=1.62,specular_roughness=.34))
    s["instances"][-1]["material"]=6
    return s


if __name__ == "__main__":
    print(json.dumps(scene(),separators=(",",":")))
