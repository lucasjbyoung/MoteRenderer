"""Two charted meshes with self-contained linear swatches for tokens.mtlx."""
import json
from pathlib import Path


def scene():
    doc=json.loads(Path(__file__).with_name("studio.mote").read_text())
    for mesh in doc["meshes"]:
        idx=mesh["indices"]
        mesh["uv_sets"]=[dict(name="st",values=[[0,0],[1,0],[.5,1]],indices=[0,1,2]*(len(idx)//3))]
    swatches=[[.62,.54,.35],[.25,.12,.04],[.1,.14,.16],[.03,.33,.32]]
    doc["textures"]=[dict(width=1,height=1,space="linear",tiles=[dict(number=1001,pixels=[colour])])
                     for colour in swatches]
    return doc


if __name__=="__main__":
    print(json.dumps(scene(),separators=(",",":")))
