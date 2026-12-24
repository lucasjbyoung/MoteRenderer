"""Independent Mote scene corresponding to the extra light in two-lights.usda."""
import json


def pair(studio):
    data = json.loads(studio.read_text())
    data["lights"] = [data.pop("light"), dict(center=[3.2,1.6,-.5], u=[0,0,-.5],
                                                 v=[0,-1,0], emission=[1.35,4.5,9])]
    return json.dumps(data)
