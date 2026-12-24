"""Exercise the flat MaterialX inspection pass with original in-memory data."""
from pathlib import Path
import runpy
import xml.etree.ElementTree as ET

inspect_graph=runpy.run_path(str(Path(__file__).resolve().parents[1]/"bench/openpbr.py"))["inspect_graph"]


def document():
    doc=ET.Element("materialx")
    def node(category,name,kind):
        return ET.SubElement(doc,category,name=name,type=kind)

    def link(owner,port,source,kind):
        return ET.SubElement(owner,"input",name=port,nodename=source,type=kind)

    output=node("surfacematerial","paint","material")
    link(output,"surfaceshader","surface","surfaceshader")
    surface=node("open_pbr_surface","surface","surfaceshader")
    link(surface,"geometry_normal","map","vector3")
    link(node("normalmap","map","vector3"),"in","normal","vector3")
    vector=node("combine3","normal","vector3")
    node("image","source","vector3")
    for i,channel in enumerate("rgb"):
        split=node("extract",channel,"float")
        link(split,"in","source","vector3")
        ET.SubElement(split,"input",name="index",type="integer",value=str(i))
        link(vector,f"in{i+1}","reverse" if channel=="g" else channel,"float")
    link(node("invert","reverse","float"),"in","g","float")
    node("image","other","color3")
    return doc


doc=document()
info=inspect_graph(doc)
assert info["depth"]==6 and not info["mismatches"] and not info["duplicates"]
assert info["unused"]==1 and info["normals"]=={"invert_green_from_image":1}
assert sum(info["edges"].values())==10
doc.find("./extract/input[@name='index']").set("value","2")
assert inspect_graph(doc)["normals"]=={"other":1}
s=doc.find("open_pbr_surface")
ET.SubElement(s,"input",name="opacity",type="float",nodename="other")
ET.SubElement(s,"input",name="opacity",type="float",value="1")
info=inspect_graph(doc)
assert info["mismatches"]==[dict(source="other",source_type="color3",node="surface",input="opacity",input_type="float")]
assert info["duplicates"]==[dict(node="surface",input="opacity")] and info["unused"]==0
for source,issue in (("surface","cycle"),("missing","Unknown connected node")):
    bad=document()
    bad.find("normalmap/input").set("nodename",source)
    try:
        inspect_graph(bad)
    except ValueError as e:
        assert issue in str(e)
    else:
        raise AssertionError(issue)
print("Material graph reachability, types, normal chain, duplicate inputs, cycles and missing links PASS")
