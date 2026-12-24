"""MaterialX 1.39 interchange for Mote. XML file inputs are opaque labels.
No asset paths, includes, shaders or custom definitions are executed.
Run with build/pbr/env/bin/python. See docs/MATERIALS.md.
"""
import argparse
import json
import math
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile
from xml.etree import ElementTree as ET

import MaterialX as mx

import materialx_looks as looks

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "build/mote-render"
SURFACE = "open_pbr_surface"
ROLES = {"Raw":"raw", "raw":"raw", "srgb_tx":"srgb", "lin_rec709":"linear"}
MAX_BYTES = 256 * 1024
# Expand only stock, in-memory SDK node graphs. Never load user implementations.
COLOUR_TRANSFORMS=frozenset(space+"_to_lin_rec709" for space in (
    "g18_rec709 g22_rec709 rec709_display acescg g22_ap1 srgb_texture lin_adobergb adobergb "
    "srgb_displayp3 lin_displayp3 lin_ap0_scene lin_rec2020_scene lin_ciexyzd65_scene srgb_ap1_scene"
).split())
COMPOUNDS=COLOUR_TRANSFORMS | frozenset("unifiednoise2d unifiednoise3d facingratio overlay switch place2d saturate hsvadjust colorcorrect range safepower distance trianglewave "
                    "reflect refract mincomponent maxcomponent checkerboard circle line cloverleaf "
                    "hexagon grid crosshatch tiledcircles tiledcloverleafs tiledhexagons "
                    "UsdTransform2d open_pbr_anisotropy randomfloat randomcolor".split())


def single(value):
    # Use binary32 for uniform seed arithmetic, as on the device.
    return struct.unpack("f",struct.pack("f",value))[0]


def literal(text, kind):
    if kind in ("string", "filename"):
        return text
    if kind == "boolean":
        if text not in ("true","false"):
            raise ValueError("Expected true or false")
        return text == "true"
    if kind == "integer":
        return int(text)
    size = {"float":1, "color3":3, "vector3":3, "vector2":2, "matrix33":9}.get(kind)
    values = [float(v) for v in text.split(",")]
    if len(values) != size or not all(map(math.isfinite, values)):
        raise ValueError(f"Invalid {kind} literal")
    return values[0] if size == 1 else values


def read_library():
    if mx.getVersionString() != "1.39.6":
        raise ValueError("Use MaterialX 1.39.6")
    lib = mx.createDocument()
    mx.loadLibraries(mx.getDefaultDataLibraryFolders(), mx.getDefaultDataSearchPath(), lib)
    spec = json.loads(subprocess.check_output([CLI, "schema"]))["openpbr"]
    nd = lib.getNodeDef("ND_open_pbr_surface_surfaceshader")
    if nd.getVersionString() != spec["definition"] or len(nd.getActiveInputs()) != len(spec["sockets"]):
        raise ValueError("Unexpected OpenPBR node definition")
    for p in nd.getActiveInputs():
        field = spec["sockets"][p.getName()]
        if p.getType() != field["type"] or (p.getValueString() and
                literal(p.getValueString(), p.getType()) != field.get("default")):
            raise ValueError(f"Default or type mismatch for {p.getName()}")
    return lib, spec


def check_xml(text, lib):
    if len(text.encode()) > MAX_BYTES or "<!" in re.sub(r"<!--.*?-->", "", text, flags=re.S):
        raise ValueError("Only self-contained XML up to 256 KiB is accepted")
    tree = ET.fromstring(text)
    if tree.tag != "materialx" or tree.get("version") != "1.39":
        raise ValueError("Expected MaterialX 1.39")
    if tree.get("colorspace", "lin_rec709") != "lin_rec709":
        raise ValueError("Use lin_rec709 working colours")
    # Validate before SDK deserialization. The SDK can merge duplicate siblings.
    todo = [(tree, 0, None)]
    count = 0
    while todo:
        item, level, parent = todo.pop()
        count += 1
        if count > 2048 or level > 8:
            raise ValueError("MaterialX element limit")
        if item.tag in ("include", "implementation", "nodedef", "typedef", "xi:include") or "}" in item.tag:
            raise ValueError(f"Unsupported element {item.tag}")
        allowed = {"name","type","version","colorspace","nodedef","xpos","ypos","doc","uiname","uifolder"}
        if level==1 and item.tag in (SURFACE,"standard_surface","surface_unlit","displacement"):
            allowed.add("inherit")
        if item.tag=="look":
            allowed.add("inherit")
            if level!=1 or not (len(item) or item.get("inherit")) or any(
                    p.tag not in ("materialassign","variantassign","visibility") for p in item):
                raise ValueError("Expected material, visibility or variant assignments in a look")
        elif item.tag=="lookgroup":
            allowed.update(("looks","default"))
            if level!=1 or len(item) or not looks.names(item.get("looks")):
                raise ValueError("Expected a nonempty top-level look group")
        elif item.tag=="variantset":
            allowed.update(("node","nodedef"))
            if level!=1 or not len(item) or any(p.tag!="variant" for p in item):
                raise ValueError("Expected a nonempty top-level variant set")
            for key in ("node","nodedef"):
                if key in item.attrib and not looks.names(item.get(key)):
                    raise ValueError("Empty shader restriction on variant set")
        elif item.tag=="variant":
            if level!=2 or parent!="variantset" or not len(item):
                raise ValueError("Expected a nonempty variant in a variant set")
            for p in item:
                if p.tag=="token":
                    continue
                if p.tag!="input" or "value" not in p.attrib or p.get("type") not in (
                        "boolean","float","color3","vector3","vector2","integer"):
                    raise ValueError("Variants require numeric or boolean inputs or filename tokens")
                literal(p.get("value"),p.get("type"))
        elif item.tag=="geominfo":
            allowed.update(("geom","collection"))
            if level!=1 or not len(item) or any(p.tag!="token" for p in item) or sum(
                    k in item.attrib for k in ("geom","collection"))!=1:
                raise ValueError("Use geometry tokens with either geom or collection")
        elif item.tag in ("token","tokendefault"):
            allowed.add("value")
            if len(item) or (item.tag=="tokendefault" and level!=1) or (
                    item.tag=="token" and parent not in ("variant","nodegraph","geominfo")):
                raise ValueError("Invalid filename token scope")
            if item.get("name")=="UDIM":
                raise ValueError("UDIM is reserved")
            looks.token_value(item)
        elif item.tag=="variantassign":
            allowed.update(("variantset","variant"))
            if level not in (2,3) or len(item) or not item.get("variantset") or not item.get("variant"):
                raise ValueError("Expected a variant selection in a look or material assignment")
        elif item.tag=="collection":
            allowed.update(("includegeom","excludegeom","includecollection"))
            if level!=1 or len(item) or not (item.get("includegeom") or item.get("includecollection")):
                raise ValueError("Specify includegeom or includecollection")
        elif item.tag=="visibility":
            allowed.update(("geom","collection","vistype","visible"))
            if level!=2 or parent!="look" or len(item) or sum(k in item.attrib for k in ("geom","collection"))!=1:
                raise ValueError("Specify either geom or collection for visibility")
            if item.get("visible","true") not in ("true","false"):
                raise ValueError("Expected boolean visible")
            if "vistype" in item.attrib and item.get("vistype") not in looks.VISIBILITY:
                raise ValueError("Expected camera, shadow or secondary visibility")
        elif item.tag=="materialassign":
            allowed.update(("geom","collection","material"))
            if level!=2 or any(p.tag!="variantassign" for p in item) or not item.get("material") or sum(k in item.attrib for k in ("geom","collection"))!=1:
                raise ValueError("Specify a material and either geom or collection")
        elif item.tag in ("input","output"):
            allowed.update(("value","nodename","nodegraph","output","interfacename"))
            if len(item) or sum(k in item.attrib for k in ("value","nodename","nodegraph","interfacename")) != 1:
                raise ValueError(f"Ambiguous port {item.get('name')}")
            if item.get("type") != "filename" and item.get("colorspace","lin_rec709") != "lin_rec709":
                raise ValueError("Only file texture inputs may change colour space")
        elif item is not tree and item.get("colorspace","lin_rec709") != "lin_rec709":
            raise ValueError("Unsupported node colour space")
        extra = item.attrib.keys() - allowed
        if extra:
            raise ValueError(f"Unsupported attributes {sorted(extra)}")
        names = set()
        for child in item:
            key = child.get("name","")
            if not re.fullmatch("[a-zA-Z_][a-zA-Z0-9_]{0,127}", key):
                raise ValueError("Invalid element name")
            if key in names:
                raise ValueError(f"Duplicate {item.get('name','document')}/{key}")
            names.add(key)
            todo.append((child,level+1,item.tag))
    looks.verify(tree)
    # Inherited inputs must come from this document, never a library
    # element of another class. Check the chain before SDK validation.
    shaders={n.get("name"):n for n in tree if n.tag in (SURFACE,"standard_surface","surface_unlit","displacement")}
    for node in shaders.values():
        if "inherit" not in node.attrib:
            continue
        seen={node.get("name")}
        current=node
        child=definition(node,lib)
        while "inherit" in current.attrib:
            parent=current.get("inherit")
            if parent in seen or parent not in shaders or len(seen)>=32:
                raise ValueError(f"Invalid shader inheritance at {parent}")
            seen.add(parent)
            current=shaders[parent]
            if current.tag!=node.tag or definition(current,lib).getName()!=child.getName():
                raise ValueError("Shader inheritance requires the same MaterialX NodeDef")
    doc = mx.createDocument()
    doc.setDataLibrary(lib)
    options = mx.XmlReadOptions()
    options.upgradeVersion = False
    mx.readFromXmlString(doc, ET.tostring(tree, encoding="unicode"), mx.FileSearchPath(), options)
    ok, why = doc.validate()
    if not ok:
        raise ValueError(why[:512])
    return tree,doc


def definition(node, lib):
    ports = {p.get("name"):p.get("type") for p in node}
    for nd in lib.getMatchingNodeDefs(node.tag):
        if node.get("nodedef", nd.getName()) != nd.getName() or nd.getType() != node.get("type"):
            continue
        if node.get("version", nd.getVersionString()) != nd.getVersionString():
            continue
        if nd.getVersionString() and not nd.getDefaultVersion() and not (node.get("version") or node.get("nodedef")):
            continue
        if all(nd.getActiveInput(k) and nd.getActiveInput(k).getType() == t for k,t in ports.items()):
            return nd
    raise ValueError(f"No matching MaterialX definition for {node.get('name')} ({node.tag})")


def translate(text, library, terminal=None, bindings=None, textures=None, scalar_srgb="reject", standard_surface="reject",
              *, checked=None,selections=(),geometry=None):
    lib, spec = library
    tree,document = checked if checked is not None else check_xml(text,lib)
    if geometry is None:
        geometry={name:looks.token_value(t) for name,t in looks.table(tree,"tokendefault").items()}
    overrides=list(looks.overrides(tree,selections))
    # Shader terminals may share a compound graph yet select different
    # filenames. Memoize by effective token values, preserving sharing
    # across the two terminals whenever the same selections apply.
    contexts={}
    groups = {g.get("name"):g for g in tree.findall("nodegraph")}
    scopes = {name:{n.get("name"):n for n in g} for name,g in {"":tree,**groups}.items()}
    ends = {n.get("name"):n for n in tree.findall("surfacematerial")}
    if terminal is None and len(ends) == 1:
        terminal = next(iter(ends))
    if terminal not in ends:
        raise ValueError(f"Select a material from {sorted(ends)}")
    end = ends[terminal]
    definition(end, lib)
    terminals={port.get("name"):port for port in end}
    if (len(terminals)!=len(end) or "surfaceshader" not in terminals or
            set(terminals)-{"surfaceshader","displacementshader"}):
        raise ValueError("Expected a surface and optional displacement terminal")
    result = dict(kind=SURFACE, inputs={}, nodes={})
    nodes, images, visiting, used = result["nodes"], [], set(), {}
    uvs = set()
    conversions = []
    bindings = {} if bindings is None else bindings

    def resolve(port, scope, tokens=()):
        name = port.get("nodename")
        channel = None
        if "nodegraph" in port.attrib:
            scope = port.get("nodegraph")
            name = port.get("output")
        elif "interfacename" in port.attrib:
            name = port.get("interfacename")
        elif "output" in port.attrib and port.get("output") != "out":
            channel = port.get("output")
        source_key = (scope,name,channel)
        key = (source_key,tokens)
        split = contexts.setdefault(source_key,tokens)!=tokens
        if key in visiting or len(visiting) > 128:
            raise ValueError("Cyclic or overlong MaterialX graph")
        if key in used:
            return used[key]
        visiting.add(key)
        target = scopes[scope][name]
        if channel is not None:
            if target.tag not in ("separate2","separate3") or port.get("type")!="float":
                raise ValueError(f"Unsupported output {channel} at {name}")
            nd=definition(target,lib)
            outputs=[item.getName() for item in nd.getActiveOutputs()]
            if len(target)!=1 or target[0].get("name")!="in" or channel not in outputs:
                raise ValueError(f"Missing source or channel at {name}")
            source=read(target[0],scope,tokens)
            label=(scope+"__" if scope else "")+name+"__"+channel
            if split:
                label="disp__"+label
            value=lower(label,lib.getNodeDef("ND_extract_"+target[0].get("type")),
                        {"in":source,"index":outputs.index(channel)})
        elif port.get("type") != target.get("type"):
            raise ValueError(f"Type mismatch at {name}")
        elif target.tag in ("input","output"):
            value = read(target,scope,tokens)
        else:
            value = compile_node(target,scope,tokens,split)
        visiting.remove(key)
        used[key] = value
        return value

    def read(port, scope, tokens):
        if "value" in port.attrib:
            return literal(port.get("value"),port.get("type"))
        return resolve(port,scope,tokens)

    def compile_node(node, scope, tokens, split):
        source_key = (scope+"__" if scope else "")+node.get("name")
        key = ("disp__" if split else "")+source_key
        nd = definition(node,lib)
        op, kind = node.tag,node.get("type")
        if any(p.tag != "input" for p in node):
            raise ValueError(f"Unsupported children of {key}")
        # Select uniform overrides before following edges. A replaced link
        # must not leave an orphan node or request its unused image binding.
        values={}
        if overrides and kind in ("surfaceshader","displacementshader"):
            selected={}
            for categories,defs,variant in overrides:
                if categories and op not in categories or defs and nd.getName() not in defs:
                    continue
                for token in variant.findall("token"):
                    name=token.get("name")
                    pair=looks.token_value(token)
                    if name in selected and pair[0]!=selected[name][0]:
                        raise ValueError(f"Conflicting token types at {key}/{name}")
                    selected[name]=pair
                for port in variant.findall("input"):
                    field=port.get("name")
                    active=nd.getActiveInput(field)
                    if active is None:
                        continue
                    if port.get("type")!=active.getType():
                        raise ValueError(f"Variant type mismatch at {key}/{field}")
                    values[field]=literal(port.get("value"),active.getType())
            tokens=tuple(sorted(selected.items()))
        ports=node
        if "inherit" in node.attrib:
            ports=[]
            for field in document.getNode(node.get("name")).getActiveInputs():
                owner=scopes[""][field.getParent().getName()]
                ports.append(next(p for p in owner if p.get("name")==field.getName()))
        args = {p.get("name"):read(p,scope,tokens) for p in ports if p.get("name") not in values}
        args.update(values)
        if op=="displacement":
            field=nd.getActiveInput("displacement")
            kind=field.getType()
            value=args["displacement"] if "displacement" in args else literal(field.getValueString(),kind)
            offset=dict(type=kind,value=value)
            if "scale" in args:
                offset["scale"]=args["scale"]
            return offset
        if op=="surface_unlit":
            if args.get("transmission",0)!=0:
                raise ValueError("Unlit transmission is unsupported")
            result["inputs"]=dict(base_weight=0,specular_weight=0,geometry_thin_walled=True,
                                  emission_color=args.get("emission_color",[1,1,1]),
                                  emission_luminance=args.get("emission",1),geometry_opacity=args.get("opacity",1))
            conversions.append(dict(source=nd.getName(),target=SURFACE,mode="emission_only"))
            return SURFACE
        if op=="standard_surface":
            if standard_surface!="convert":
                raise ValueError("Standard Surface requires explicit standard_surface=convert")
            result["inputs"]=convert_standard(key,nd,args)
            conversions.append(dict(source=nd.getName(),version=nd.getVersionString(),
                                    graph="NG_standard_surface_to_open_pbr_surface",target=SURFACE))
            return SURFACE
        if op == SURFACE:
            if set(args) - spec["sockets"].keys():
                raise ValueError("Unknown OpenPBR socket")
            result["inputs"] = args
            return SURFACE
        if op == "geompropvalue" and kind == "vector2" and set(args)=={"geomprop"}:
            uvs.add(args["geomprop"])
            op,args = "texcoord",{}
        if op == "texcoord":
            if args.pop("index",0) != 0:
                raise ValueError("Use a named UV set")
        if op=="position" and args.get("space","object")=="object":
            args.pop("space",None)
            if args or key in nodes:
                raise ValueError(f"Invalid object position {key}")
            nodes[key]=dict(op="objectposition",type="vector3",inputs={})
            return {"node":key}
        if op in ("position","normal","tangent","bitangent","viewdirection"):
            if args.pop("space","world" if op=="viewdirection" else "object")!="world" or args.pop("index",0)!=0:
                raise ValueError("Use world space and the first tangent set")
        if op=="tiledimage":
            # Fold the standard scale/offset and physical-size ratios into
            # ordinary graph instructions, so filtering sees the affine map.
            def parameter(name):
                return args.pop(name,literal(nd.getActiveInput(name).getValueString(),"vector2"))
            coord=args.pop("texcoord",None)
            if coord is None:
                coord=lower(key+"__uv",lib.getNodeDef("ND_texcoord_vector2"),{})
            for operation,port in (("multiply","uvtiling"),("subtract","uvoffset"),
                                   ("divide","realworldimagesize"),("multiply","realworldtilesize")):
                value=parameter(port)
                if port=="realworldimagesize" and isinstance(value,list) and min(value)<=0:
                    raise ValueError("Expected positive image size")
                coord=lower(key+"__"+port,lib.getNodeDef("ND_"+operation+"_vector2"),dict(in1=coord,in2=value))
            args.update(texcoord=coord,uaddressmode="periodic",vaddressmode="periodic")
            op="image"
            nd=lib.getNodeDef("ND_image_"+kind)
        if op == "image":
            if kind not in ("float","color3","vector3"):
                raise ValueError("Use a scalar, colour or three-vector image")
            for name in ("default","framerange","frameoffset","frameendaction"):
                if name in args:
                    item=nd.getActiveInput(name)
                    if args.pop(name)!=literal(item.getValueString(),item.getType()):
                        raise ValueError(f"Unsupported image {name}")
            file = next((p for p in node if p.get("name")=="file"),None)
            if file is None or not file.get("value"):
                raise ValueError(f"Expected a filename label on {key}")
            role = ROLES.get(file.get("colorspace","lin_rec709" if kind=="color3" else "raw"))
            decode_red = kind=="float" and role=="srgb" and scalar_srgb=="red"
            if kind=="float" and role=="srgb" and scalar_srgb=="raw":
                role="raw"
            if not role or (role != "raw" and kind != "color3" and not decode_red):
                raise ValueError(f"Unknown or incorrect image role on {key}")
            template=args.pop("file")
            if not isinstance(template,str):
                raise ValueError("Expected a literal filename template")
            label=looks.filename(template,groups.get(scope),geometry,dict(tokens))
            binding=source_key if template==label else f"{source_key}@{label}"
            info=dict(node=binding,file=label,space=role,udim="<UDIM>" in label)
            if template!=label:
                info.update(source=source_key,template=template)
            images.append(info)
            index=bindings.get(binding)
            if textures is not None:
                if type(index) != int or not 0 <= index < len(textures):
                    raise ValueError(f"Bind image {binding} to an existing texture index")
                tex = textures[index]
                space = tex.get("space","linear")
                if ("linear" if space=="hdr" else space) != role or info["udim"] != (tex.get("wrap")=="udim"):
                    raise ValueError(f"Role or UDIM mismatch for {key}")
                for port in ("uaddressmode","vaddressmode"):
                    if port in args and args.pop(port) != ("clamp" if tex.get("wrap")=="clamp" else "periodic"):
                        raise ValueError(f"Address mode mismatch for {key}")
                if "filtertype" in args and args.pop("filtertype") != ("closest" if tex.get("filter")=="nearest" else "linear"):
                    raise ValueError(f"Filter mismatch for {key}")
            else:
                for port in ("uaddressmode","vaddressmode","filtertype"):
                    if port in args:
                        info[port]=args.pop(port)
            args["texture"] = index
            if decode_red:
                source=key+"__rgb"
                if source in nodes or set(args)-{"texture","texcoord"}:
                    raise ValueError(f"Unsupported scalar image at {key}")
                nodes[source]=dict(op="image",type="color3",inputs=args)
                op,args="extract",{"in":{"node":source},"index":0}
        if op!=node.tag and op!="image":
            nd=lib.getNodeDef("ND_texcoord_vector2" if op=="texcoord" else "ND_extract_color3")
        return lower(key,nd,args)

    def lower(key, nd, args, depth=0):
        if depth>12 or len(nodes)>=256 or len(key)>128:
            raise ValueError("Expanded MaterialX graph exceeds Mote limits")
        kind,op=nd.getType(),nd.getNodeString()
        # The stock random graphs convert uniform integers to floats.
        # Their per-channel seed offsets return to integer via ceil. Fold
        # this path here so no integer register or identity convert is needed.
        if op=="constant" and kind=="integer":
            return args.get("value",int(nd.getActiveInput("value").getValueString()))
        if op=="convert" and kind=="float" and nd.getActiveInput("in").getType()=="integer":
            value=args.get("in",0)
            if type(value)!=int or abs(value)>2**24:
                raise ValueError("Expected a uniform integer within the exact float range")
            return float(value)
        if op=="ceil" and kind=="integer":
            value=args.get("in",0.)
            if type(value)!=float or abs(value)>2**24:
                raise ValueError("Expected a uniform float within the exact integer range")
            return math.ceil(single(value))
        if op=="constant" and kind=="matrix33":
            return args.get("value",literal(nd.getActiveInput("value").getValueString(),"matrix33"))
        if op=="dot":
            return args.get("in",literal(nd.getActiveInput("in").getValueString(),kind))
        if op=="transformmatrix" and nd.getName() in ("ND_transformmatrix_vector2M3","ND_transformmatrix_vector3"):
            # MaterialX matrices are authored in row-vector convention.
            # Keep constants out of the per-hit ABI. Multiply by columns.
            source=args.get("in",literal(nd.getActiveInput("in").getValueString(),kind))
            mat=args.get("mat",literal(nd.getActiveInput("mat").getValueString(),"matrix33"))
            if not isinstance(mat,list) or len(mat)!=9:
                raise ValueError("Expected a constant 3 by 3 matrix")
            dim=2 if kind=="vector2" else 3
            components={}
            for j in range(dim):
                dot=lower(key+f"__axis{j}",lib.getNodeDef("ND_dotproduct_"+kind),
                          dict(in1=source,in2=mat[j::3][:dim]),depth+1)
                components[f"in{j+1}"]=dot
            ref=lower(key+("__linear" if dim==2 else ""),lib.getNodeDef(f"ND_combine{dim}_"+kind),components,depth+1)
            if dim==3:
                return ref
            return lower(key,lib.getNodeDef("ND_add_vector2"),dict(in1=ref,in2=mat[6:8]),depth+1)
        if op in COMPOUNDS:
            if op=="randomfloat":
                # The stock float overload scales its input by 4096 before
                # the cell lookup. Avoid aliasing distinct literal IDs.
                value=args.get("in",0)
                scale=4096 if nd.getActiveInput("in").getType()=="float" else 1
                if not isinstance(value,dict) and abs(value)*scale>spec["noise_coordinate_limits"]["cell"]:
                    raise ValueError("Random input exceeds the cell coordinate range")
            impl=nd.getImplementation()
            if not isinstance(impl,mx.NodeGraph) or len(impl.getOutputs())!=1:
                raise ValueError(f"Expected a standard library node graph for {op}")
            values={}
            def child(port):
                if port.getValueString():
                    return literal(port.getValueString(),port.getType())
                if port.getInterfaceName():
                    name=port.getInterfaceName()
                    if name not in args:
                        item=nd.getActiveInput(name)
                        if item.getDefaultGeomPropString()=="UV0":
                            args[name]=lower(key+"__uv",lib.getNodeDef("ND_texcoord_vector2"),{},depth+1)
                        elif item.getDefaultGeomPropString()=="Vworld":
                            args[name]=lower(key+"__view",lib.getNodeDef("ND_viewdirection_vector3"),{},depth+1)
                        elif item.getDefaultGeomPropString()=="Pobject":
                            label=key+"__position"
                            if label in nodes:
                                raise ValueError("Duplicate generated object position")
                            nodes[label]=dict(op="objectposition",type="vector3",inputs={})
                            args[name]={"node":label}
                        elif item.getDefaultGeomPropString()=="Nworld":
                            args[name]=lower(key+"__normal",lib.getNodeDef("ND_normal_vector3"),{},depth+1)
                        elif item.getValueString():
                            args[name]=literal(item.getValueString(),item.getType())
                        else:
                            raise ValueError(f"No implicit value for {op}.{name}")
                    return args[name]
                label=port.getNodeName()
                output=port.getOutputString()
                cache_key=(label,output)
                if cache_key in values:
                    return values[cache_key]
                ref=impl.getNode(label)
                if not ref or not ref.getNodeDef():
                    raise ValueError(f"Unresolved library node in {op}")
                dest=key if port==impl.getOutputs()[0] else key+f"__{depth}_"+str(list(impl.getNodes()).index(ref))
                args2={v.getName():child(v) for v in ref.getInputs()}
                if op=="randomcolor" and ref.getCategory()=="add" and all(
                        type(args2.get(k))==float for k in ("in1","in2")):
                    values[cache_key]=single(single(args2["in1"])+single(args2["in2"]))
                    return values[cache_key]
                # The pinned random graphs remap a cell value in [0,1].
                # Drop identity ranges, even when clamped. A nonidentity
                # range with clamping keeps the full stock implementation.
                if (op in ("randomfloat","randomcolor") and ref.getCategory()=="range" and
                        set(args2)<={"in","outlow","outhigh","doclamp"} and
                        isinstance(args2.get("in"),dict) and nodes[args2["in"]["node"]]["op"]=="cellnoise2d"):
                    if args2.get("outlow",0)==0 and args2.get("outhigh",1)==1:
                        values[cache_key]=args2["in"]
                        return values[cache_key]
                    if not args2.get("doclamp",False):
                        args2.pop("doclamp",None)
                        values[cache_key]=lower(dest,lib.getNodeDef("ND_remap_float"),args2,depth+1)
                        return values[cache_key]
                if ref.getCategory() in ("separate2","separate3"):
                    typ=ref.getInput("in").getType()
                    letters="rgb" if typ=="color3" else "xyz"
                    args2["index"]=letters.index(output[-1])
                    dest+="_"+str(args2["index"])
                    definition=lib.getNodeDef("ND_extract_"+typ)
                else:
                    definition=ref.getNodeDef()
                values[cache_key]=lower(dest,definition,args2,depth+1)
                return values[cache_key]
            return child(impl.getOutputs()[0])
        if op in ("ifequal","ifgreater","ifgreatereq"):
            for name in ("value1","value2"):
                if isinstance(args.get(name),(bool,int)):
                    args[name]=float(args[name])
        pattern = spec["patterns"].get(op)
        if not pattern or kind not in pattern["types"] or set(args)-set(pattern["inputs"]):
            raise ValueError(f"Unsupported {op} signature or inputs at {key}")
        for port in pattern["inputs"]:
            if port not in args and port not in ("texcoord","position"):
                p=nd.getActiveInput(port)
                if not p or not p.getValueString():
                    raise ValueError(f"Missing {key}/{port}")
                args[port]=literal(p.getValueString(),p.getType())
        if key in nodes:
            raise ValueError(f"Duplicate flattened node {key}")
        nodes[key]=dict(op=op,type=kind,inputs=args)
        return {"node":key}

    def convert_standard(key,source,args):
        # Use the source definition's defaults. The translator's own defaults
        # differ between versions. Evaluate the SDK's conversion graph as data.
        nd=lib.getNodeDef("ND_standard_surface_to_open_pbr_surface")
        graph=nd.getImplementation()
        ports={}
        for item in source.getActiveInputs():
            name=item.getName()
            default=literal(item.getValueString(),item.getType()) if item.getValueString() else None
            if nd.getActiveInput(name):
                args.setdefault(name,default)
            elif name in args and args[name]!=default:
                if name not in ("normal","tangent","coat_normal"):
                    raise ValueError(f"No OpenPBR translation for non-default {name}")
                ports["geometry_"+name]=args[name]
        opacity=args["opacity"]
        if not isinstance(opacity,list) or len(set(opacity))!=1:
            raise ValueError("Use achromatic constant Standard Surface opacity")
        cache={}
        def value(port):
            if port.getInterfaceName():
                return args[port.getInterfaceName()]
            if port.getValueString():
                return literal(port.getValueString(),port.getType())
            ref=port.getNodeName()
            if ref not in cache:
                node=graph.getNode(ref)
                inputs={p.getName():value(p) for p in node.getInputs()}
                if node.getCategory()=="dot":
                    linked=inputs["in"]
                elif node.getCategory()=="extract" and isinstance(inputs["in"],list):
                    linked=inputs["in"][inputs.get("index",0)]
                else:
                    linked=lower(key+"__"+ref,node.getNodeDef(),inputs)
                cache[ref]=linked
            return cache[ref]
        for output in graph.getOutputs():
            name=output.getName().removesuffix("_out")
            if spec["sockets"][name]["type"]!=output.getType():
                raise ValueError(f"Incompatible translator output {name}")
            ports[name]=value(output)
        return ports

    if resolve(terminals["surfaceshader"],"") != SURFACE:
        raise ValueError("Expected an OpenPBR Surface terminal")
    if "displacementshader" in terminals:
        offset=resolve(terminals["displacementshader"],"")
        if not isinstance(offset,dict) or "value" not in offset:
            raise ValueError("Expected a MaterialX displacement node")
        result["displacement"]=offset
    if len(uvs)>1:
        raise ValueError("Only one UV set per material")
    if uvs:
        result["uv_set"]=next(iter(uvs))
    if checked is None and set(bindings)-{i["node"] for i in images}:
        raise ValueError("Unused texture binding")
    return dict(terminal=terminal,terminals=list(ends),images=images,material=result,conversions=conversions,
                version=mx.getVersionString(),definition=spec["definition"])


def export_material(scene, index, library):
    """Write a canonical flat graph. Image labels are symbolic slot references."""
    lib,spec=library
    material=scene["materials"][index]
    if material["kind"]!=SURFACE:
        raise ValueError("Export requires an OpenPBR material")
    root=ET.Element("materialx",version="1.39",colorspace="lin_rec709")
    nodes=material.get("nodes",{})
    bindings={}
    names=set(nodes)
    types={name:node["type"] for name,node in nodes.items()}

    def fresh(stem):
        while stem in names:
            stem+="_"
        names.add(stem)
        return stem

    def port(parent,name,value,kind=None,**attrs):
        if isinstance(value,dict):
            ref=value["node"]
            attrs["nodename"]=ref
            kind=kind or types[ref]
        else:
            if kind is None:
                if isinstance(value,list):
                    kind="vector2" if len(value)==2 else parent.get("type")
                    if kind=="float":
                        kind="vector3"
                else:
                    kind="float"
            attrs["value"]=", ".join(map(str,value)) if isinstance(value,list) else (
                str(value).lower() if isinstance(value,bool) else str(value))
        ET.SubElement(parent,"input",name=name,type=kind,**attrs)

    def helper(stem,op,kind,inputs):
        name=fresh(stem)
        types[name]=kind
        out=ET.SubElement(root,op,name=name,type=kind)
        for arg,value in inputs.items():
            port(out,arg,value,"integer" if arg=="index" else None)
        return {"node":name}

    def scalar(value):
        if isinstance(value,dict):
            return types[value["node"]]=="float"
        return not isinstance(value,list)

    def component(value,index,stem):
        if scalar(value):
            return value
        if isinstance(value,list):
            return value[index]
        return helper(stem,"extract","float",{"in":value,"index":index})

    uv=material.get("uv_set")
    default_uv=None
    for key,node in nodes.items():
        op,kind=node["op"],node["type"]
        args=dict(node["inputs"])
        if op=="texcoord" and uv:
            op,args="geompropvalue",{"geomprop":uv}
        width=2 if kind=="vector2" else 3
        if kind!="float" and op in ("clamp","smoothstep","contrast","remap"):
            # Standard definitions accept either all scalar parameters or
            # all matching the result. Mote broadcasts each independently.
            params={name:val for name,val in args.items() if name!="in"}
            if not all(map(scalar,params.values())):
                for name,val in params.items():
                    if scalar(val):
                        args[name]=helper(key+"__"+name,"convert",kind,{"in":val}) if isinstance(val,dict) else [val]*width
        if op=="step":
            if kind=="float":
                op,args="ifgreatereq",dict(value1=args["in"],value2=args["threshold"],in1=1.,in2=0.)
            else:
                parts={}
                for i in range(width):
                    stem=f"{key}__step{i}"
                    x=component(args["in"],i,stem+"_x")
                    y=component(args["threshold"],i,stem+"_edge")
                    parts[f"in{i+1}"]=helper(stem,"ifgreatereq","float",dict(value1=x,value2=y,in1=1.,in2=0.))
                op,args=f"combine{width}",parts
        if op=="gamma":
            # Preserve the nonnegative base even for integral exponents.
            power="float" if scalar(args["gamma"]) else kind
            one=1. if power=="float" else [1.]*width
            base=helper(key+"__base","max",kind,dict(in1=args["in"],in2=0.))
            exponent=helper(key+"__exponent","divide",power,dict(in1=one,in2=args["gamma"]))
            op,args="power",dict(in1=base,in2=exponent)
        if op=="objectposition":
            ET.SubElement(root,"position",name=key,type="vector3")
            continue
        out=ET.SubElement(root,op,name=key,type=kind)
        if op in ("position","normal","tangent","bitangent","viewdirection"):
            port(out,"space","world","string")
        if op=="image":
            i=args.pop("texture")
            tex=scene["textures"][i]
            role={"linear":"lin_rec709","hdr":"lin_rec709","raw":"raw","srgb":"srgb_tx"}[tex.get("space","linear")]
            label=f"mote_texture_{i}"+(".<UDIM>" if tex.get("wrap")=="udim" else "")
            port(out,"file",label,"filename",colorspace=role)
            bindings[key]=i
            if tex.get("wrap")=="clamp":
                for k in ("uaddressmode","vaddressmode"):
                    port(out,k,"clamp","string")
            if tex.get("filter")=="nearest":
                port(out,"filtertype","closest","string")
        if uv and op in ("image","ramp4","ramplr","ramptb","noise2d","cellnoise2d","fractal2d","worleynoise2d") and "texcoord" not in args:
            if default_uv is None:
                default_uv=fresh("mote_uv")
                coord=ET.SubElement(root,"geompropvalue",name=default_uv,type="vector2")
                port(coord,"geomprop",uv,"string")
            port(out,"texcoord",{"node":default_uv},"vector2")
        for name,val in args.items():
            explicit={"index":"integer","style":"integer","octaves":"integer","geomprop":"string"}.get(name)
            if name=="position":
                explicit="vector3"
            if name=="amplitude" and isinstance(val,list):
                explicit="vector3"
            if op=="convert" and isinstance(val,list) and len(val)==3:
                explicit="color3" if kind=="vector3" else "vector3"
            if op=="normalmap" and name=="scale" and isinstance(val,list):
                explicit="vector2"
            port(out,name,val,explicit)
    surface=fresh("mote_surface")
    shader=ET.SubElement(root,SURFACE,name=surface,type="surfaceshader")
    for name,value in material.get("inputs",{}).items():
        port(shader,name,value,spec["sockets"][name]["type"])
    if "displacement" in material:
        d=material["displacement"]
        name=fresh("mote_displacement")
        node=ET.SubElement(root,"displacement",name=name,type="displacementshader")
        port(node,"displacement",d["value"],d.get("type","float"))
        if "scale" in d:
            port(node,"scale",d["scale"],"float")
    terminal=fresh("mote_material")
    end=ET.SubElement(root,"surfacematerial",name=terminal,type="material")
    port(end,"surfaceshader",{"node":surface},"surfaceshader")
    if "displacement" in material:
        port(end,"displacementshader",{"node":name},"displacementshader")
    ET.indent(root, space="  ")
    text=ET.tostring(root,encoding="unicode")
    checked=translate(text,library,terminal,bindings,scene.get("textures",[]))
    if material.get("displacement",{}).get("type")=="vector3" and (uv or "st")!=checked["material"].get("uv_set","st"):
        raise ValueError("Vector displacement needs a reachable named coordinate to export a custom UV set")
    return dict(xml=text,terminal=terminal,bindings=[dict(node=k,index=v) for k,v in bindings.items()])


def catalog(library,category=None):
    lib,spec=library
    # Native signatures and the SDK describe different layers. This catalogue
    # exposes upstream definitions separately from Mote execution restrictions.
    categories=set(spec["patterns"])|COMPOUNDS|{SURFACE,"displacement","geompropvalue","surfacematerial","standard_surface",
                                               "surface_unlit","tiledimage","separate2","separate3","transformmatrix","dot"}
    categories.difference_update(("step","gamma","objectposition"))
    if category is None:
        return dict(version=mx.getVersionString(),categories=sorted(categories),
                    expanded=sorted(COMPOUNDS),colour_transforms=sorted(COLOUR_TRANSFORMS),
                    native_only=["gamma","step","objectposition"],
                    note="Use category for source definitions. Only supported signatures compile. Check with apply dry_run.")
    if category not in categories:
        raise ValueError("Unknown MaterialX category")
    definitions=[]
    allowed={"float","color3","vector3","vector2","matrix33","integer","boolean","string","filename","surfaceshader","material","displacementshader","multioutput"}
    for nd in lib.getMatchingNodeDefs(category):
        if nd.getType() not in allowed or any(i.getType() not in allowed for i in nd.getActiveInputs()):
            continue
        ports={}
        for item in nd.getActiveInputs():
            info=dict(type=item.getType())
            if item.getValueString():
                info["default"]=literal(item.getValueString(),item.getType())
            if item.getDefaultGeomPropString():
                info["geomprop"]=item.getDefaultGeomPropString()
            if item.getAttribute("doc"):
                info["description"]=item.getAttribute("doc")
            if item.getAttribute("unit"):
                info["unit"]=item.getAttribute("unit")
            ports[item.getName()]=info
        definitions.append(dict(name=nd.getName(),type=nd.getType(),version=nd.getVersionString(),inputs=ports,
                                outputs={o.getName():o.getType() for o in nd.getActiveOutputs()}))
    return dict(category=category,definitions=definitions,expanded=category in COMPOUNDS,
                native=spec["patterns"].get(category),note="SDK declarations. Use apply with dry_run for actual Mote acceptance.")


def geometry_paths(scene,overrides,limits):
    size=len(scene.get("instances",[]))
    if not 1<=size<=limits["max_instances"]:
        raise ValueError(f"Supply a scene with 1 to {limits['max_instances']} instances for a look")
    paths=[limits["default_geometry"].format(index=i) for i in range(size)]
    seen=set()
    for entry in overrides:
        i,path=entry["instance"],entry["path"]
        if not 0<=i<size or i in seen:
            raise ValueError("Invalid or duplicate instance mapping")
        if len(path)>512 or not re.fullmatch(r"(/[A-Za-z0-9_]+)+",path):
            raise ValueError("Use an absolute geometry path per instance")
        paths[i]=path
        seen.add(i)
    if len(set(paths))!=size:
        raise ValueError("Use distinct geometry paths")
    return paths


def translate_look(checked,library,request,scene,bindings):
    tree,_=checked
    limits=library[1]["looks"]
    paths=geometry_paths(scene,request.get("geometry",[]),limits)
    name=request["look"]
    apply=request["action"]=="apply"
    assigned,graphs,images,keys={}, {}, {}, {}
    edits=[]
    first=len(scene["materials"])
    # Distinct variants of a common terminal are distinct frozen materials.
    # One terminal with the same selections still shares a compiled graph.
    visibility={}
    for i,origin,terminal,selections,geometry in looks.plan(tree,request,paths,visibility):
        key=terminal,selections,geometry
        if key not in keys:
            if len(graphs)>=limits["max_terminals"]:
                raise ValueError("Look exceeds terminal limit")
            part=translate(None,library,terminal,bindings,scene.get("textures",[]) if apply else None,
                           request.get("scalar_srgb","reject"),request.get("standard_surface","reject"),
                           checked=checked,selections=selections,geometry=geometry)
            for image in part["images"]:
                if images.setdefault(image["node"],image)!=image:
                    raise ValueError(f"Ambiguous image {image['node']}")
            index=first+len(graphs)
            label=terminal if terminal not in graphs else f"{terminal}#{index}"
            keys[key]=label
            graphs[label]=dict(index=index,material=part["material"],conversions=part["conversions"],
                               selections=[{"set":s,"variant":v} for s,v in selections])
            if geometry:
                graphs[label]["geometry_tokens"]={k:v for k,(_,v) in geometry}
            edits.append(dict(op="add",path="/materials/-",value=part["material"]))
        label=keys[key]
        assigned[i]=dict(instance=i,path=paths[i],terminal=terminal,index=graphs[label]["index"],source=origin,graph=label)
    if set(bindings)-images.keys():
        raise ValueError("Unused look texture binding")
    affected=assigned.keys() | visibility.keys()
    if not affected:
        raise ValueError("Empty look")
    # One atomic instance replacement per path, even with 128 assignments
    # and three visibility types. Retain transforms, masks and unedited fields.
    for i in sorted(affected):
        row=scene["instances"][i].copy()
        if i in assigned:
            row["material"]=assigned[i]["index"]
        if i in visibility:
            row["visibility"]={**row.get("visibility",{}),**visibility[i]}
        edits.append(dict(op="replace",path=f"/instances/{i}",value=row))
    if apply:
        return dict(changes=edits)
    return dict(look=name,assignments=list(assigned.values()),materials=graphs,images=list(images.values()),
                visibility=[dict(instance=i,path=paths[i],values=values) for i,values in visibility.items()],
                unchanged=[i for i in range(len(paths)) if i not in affected])


def export_look(scene,library,name,geometry,visibility_only=False):
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,127}",name):
        raise ValueError("Expected a MaterialX look name")
    limits=library[1]["looks"]
    paths=geometry_paths(scene,geometry,limits)
    root=ET.Element("materialx",version="1.39",colorspace="lin_rec709")
    look=ET.Element("look",name=name)
    terminals,bindings={},{}
    for i,path in enumerate(paths):
        values=scene["instances"][i].get("visibility",{})
        for kind in looks.VISIBILITY:
            if visibility_only or kind in values:
                ET.SubElement(look,"visibility",name=f"vis{i}_{kind}",geom=path,vistype=kind,
                              visible="true" if values.get(kind,True) else "false")
        if visibility_only:
            continue
        index=scene["instances"][i]["material"]
        if index not in terminals:
            if len(terminals)>=limits["max_terminals"]:
                raise ValueError("Look exceeds terminal limit")
            part=export_material(scene,index,library)
            graph=ET.fromstring(part["xml"])
            # Use short, unique names even when two materials share local node names.
            names={n.get("name"):f"mat{index}_n{j}" for j,n in enumerate(graph)}
            for n in graph:
                n.set("name",names[n.get("name")])
                for port in n:
                    if "nodename" in port.attrib:
                        port.set("nodename",names[port.get("nodename")])
                root.append(n)
            terminals[index]=names[part["terminal"]]
            bindings.update({names[b["node"]]:b["index"] for b in part["bindings"]})
        ET.SubElement(look,"materialassign",name=f"instance{i}",material=terminals[index],geom=path)
    root.append(look)
    ET.indent(root,space="  ")
    text=ET.tostring(root,encoding="unicode")
    translate_look(check_xml(text,library[0]),library,dict(action="apply",look=name,geometry=geometry),scene,bindings)
    return dict(xml=text,look=name,bindings=[dict(node=k,index=v) for k,v in bindings.items()])


def process(request,scene,library):
    mode=request["action"]
    if "visibility_only" in request and (mode!="export" or "look" not in request):
        raise ValueError("Visibility-only export requires a look")
    if ("variants" in request or "assignment_order" in request) and ("look" not in request or mode not in ("inspect","apply")):
        raise ValueError("Variant selections and assignment order require look inspection or application")
    if mode=="library":
        return catalog(library,request.get("category"))
    if mode=="looks":
        return looks.describe(check_xml(request["xml"],library[0])[0])
    if "look" in request and ("index" in request or request.get("terminal") is not None):
        raise ValueError("Choose a look or a single material")
    if request.get("geometry") and "look" not in request:
        raise ValueError("Geometry mappings require a look")
    index=request.get("index",0)
    if mode=="export":
        if "look" in request:
            return export_look(scene,library,request["look"],request.get("geometry",[]),
                               request.get("visibility_only",False))
        return export_material(scene,index,library)
    pairs=request.get("bindings",[])
    bindings={b["node"]:b["index"] for b in pairs}
    if len(bindings)!=len(pairs):
        raise ValueError("Duplicate texture binding")
    if "look" in request:
        return translate_look(check_xml(request["xml"],library[0]),library,request,scene,bindings)
    return translate(request["xml"],library,request.get("terminal"),bindings,
                     scene.get("textures",[]) if mode=="apply" else None,request.get("scalar_srgb","reject"),
                     request.get("standard_surface","reject"))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=["library","looks","inspect","apply","export","rpc"])
    parser.add_argument("xml",nargs="?",type=Path)
    parser.add_argument("--scene",type=Path)
    parser.add_argument("--index",type=int)
    parser.add_argument("--look",help="Import or export a named set of per-instance material assignments")
    parser.add_argument("--visibility-only",action="store_true",
                        help="Export only camera, shadow and secondary settings for all instances in a look")
    parser.add_argument("--variant",action="append",default=[],metavar="SET=NAME",
                        help="Select a look-wide variant before per-assignment overrides")
    parser.add_argument("--assignment-order",choices=["reject","materialx"],
                        help="Reject overlaps within a look or prefer deeper paths, then later assignments")
    parser.add_argument("--geom",action="append",default=[],metavar="INSTANCE=/PATH")
    parser.add_argument("--terminal")
    parser.add_argument("--standard-surface",choices=["reject","convert"],default="reject",
                        help="Explicitly use the SDK's approximate Standard Surface to OpenPBR graph")
    parser.add_argument("--category")
    parser.add_argument("--scalar-srgb",choices=["reject","red","raw"],default="reject")
    parser.add_argument("--bind",action="append",default=[],metavar="NODE=INDEX")
    opts=parser.parse_args()
    lib=read_library()
    if opts.action=="library":
        print(json.dumps(catalog(lib,opts.category),allow_nan=False,indent=2))
        return
    if opts.action=="rpc":
        payload=json.load(sys.stdin)
        print(json.dumps(process(payload["request"],payload["snapshot"],lib),allow_nan=False))
        return
    scene=json.loads(opts.scene.read_bytes()) if opts.scene else {}
    index=opts.index if opts.index is not None else 0
    if opts.action in ("apply","export") and opts.look is None and not 0<=index<len(scene.get("materials",[])):
        raise ValueError("Supply a scene and valid material index")
    args=dict(action=opts.action,terminal=opts.terminal,scalar_srgb=opts.scalar_srgb,
              standard_surface=opts.standard_surface,bindings=[])
    if opts.visibility_only:
        args["visibility_only"]=True
    if opts.look is not None:
        args["look"]=opts.look
    if opts.index is not None:
        args["index"]=opts.index
    for pair in opts.variant:
        key,value=pair.split("=",1)
        args.setdefault("variants",[]).append({"set":key,"variant":value})
    if opts.assignment_order:
        args["assignment_order"]=opts.assignment_order
    for pair in opts.geom:
        number,path=pair.split("=",1)
        args.setdefault("geometry",[]).append(dict(instance=int(number),path=path))
    if opts.action!="export":
        if not opts.xml or opts.xml.stat().st_size>MAX_BYTES:
            raise ValueError("Expected an XML document up to 256 KiB")
        args["xml"]=opts.xml.read_text()
    for pair in opts.bind:
        key,number=pair.rsplit("=",1)
        args["bindings"].append(dict(node=key,index=int(number)))
    response=process(args,scene,lib)
    if opts.action=="apply":
        if "changes" in response:
            from scene_edits import apply
            for change in response["changes"]:
                apply(scene,change)
        else:
            scene["materials"][index]=response["material"]
        encoded=json.dumps(scene,allow_nan=False,separators=(",",":"))
        with tempfile.TemporaryDirectory() as folder:
            filename=Path(folder)/"material.mote"
            filename.write_text(encoded)
            subprocess.run([CLI,"validate",filename],check=True,stdout=subprocess.DEVNULL)
        print(encoded)
    elif opts.action=="export":
        print(response["xml"])
    else:
        print(json.dumps(response,allow_nan=False,indent=2))


if __name__=="__main__":
    try:
        main()
    except Exception as error:
        sys.exit("MaterialX - "+str(error))
