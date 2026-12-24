"""Inventory the reviewed OpenPBR Shader Playground material files offline.

Only reads the exact licensed text set. Never resolves textures, executes shaders
or imports the stage. See docs/DEPENDENCIES.md for provenance and terms.
"""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET

REVISION = "50afea120244f83294e16320f0366676fcfaed70"
NOTICE = "ee895467c37b4b294eccfc5628e0a1972f894b9b4e776fe3c507d231dc3a3459"
MATERIALS = "53ee9ffe2070d31c55b68a2914f41cf8f9e240b6743248a222ff72a510cafba1"


def reviewed_files(root):
    notice = root / "LICENSE.md"
    if not notice.is_file() or hashlib.sha256(notice.read_bytes()).hexdigest() != NOTICE:
        raise ValueError("Missing or unexpected licence. Review docs/DEPENDENCIES.md before use.")
    docs = {}
    digest = hashlib.sha256()
    for path in sorted((root / "ShdrPlygrnd/materials").glob("*.mtlx")):
        data = path.read_bytes()
        digest.update(path.name.encode() + b"\0" + data + b"\0")
        docs[path.name] = data
    if digest.hexdigest() != MATERIALS:
        raise ValueError("Expected the complete, unmodified material document set at " + REVISION)
    return docs


def inspect_graph(doc):
    """Check the flat, single-output node vocabulary found in the reviewed set."""
    nodes, ports, duplicates = {}, {}, []
    for node in doc:
        name = node.get("name")
        if not name or name in nodes or not node.get("type"):
            raise ValueError("Missing name/type or duplicate node")
        nodes[name] = node
        ports[name] = {}
        for port in node:
            key = port.get("name")
            if (port.tag != "input" or not key or not port.get("type")
                    or ("nodename" in port.attrib) == ("value" in port.attrib)
                    or any(k in port.attrib for k in ("nodegraph", "interfacename", "output"))):
                raise ValueError(f"Unsupported input {name}.{key}")
            if key in ports[name]:
                duplicates.append(dict(node=name, input=key))
                ports[name][key] = None
            else:
                ports[name][key] = port
    edges, mismatches, depths, visiting = Counter(), [], {}, set()

    def visit(name):
        if name in depths:
            return depths[name]
        if name in visiting:
            raise ValueError("Graph cycle at "+name)
        if name not in nodes:
            raise ValueError("Unknown connected node "+name)
        visiting.add(name)
        longest = 0
        for port in nodes[name]:
            key = port.get("name")
            if "nodename" not in port.attrib:
                continue
            upstream = port.get("nodename")
            longest = max(longest, 1 + visit(upstream))
            src, dst = nodes[upstream], nodes[name]
            edges[src.tag+" -> "+dst.tag] += 1
            if src.get("type") != port.get("type"):
                mismatches.append(dict(source=upstream, source_type=src.get("type"), node=name,
                                       input=key, input_type=port.get("type")))
        visiting.remove(name)
        depths[name] = longest
        return longest

    roots = [name for name,node in nodes.items() if node.tag == "surfacematerial"]
    if not roots:
        raise ValueError("Missing surface material")
    depth = max(visit(name) for name in roots)
    unused = len(nodes) - len(depths)
    for name in nodes:
        visit(name)

    def source(name, key):
        port = ports.get(name, {}).get(key)
        return None if port is None else port.get("nodename")

    def category(name):
        return nodes[name].tag if name in nodes else None

    # Require the same vector source, explicit XYZ indices and no custom
    # inversion amount before classifying the green-channel convention.
    normals = Counter()
    for name, node in nodes.items():
        if node.tag != "normalmap":
            continue
        vector = source(name, "in")
        r, inv, b = (source(vector, "in"+str(i)) for i in (1,2,3))
        g = source(inv, "in")
        channels = [r,g,b]
        raw = source(r, "in")
        if (category(vector) == "combine3" and category(inv) == "invert"
                and set(ports[inv]) == {"in"} and raw and all(
                    category(key) == "extract" and source(key, "in") == raw and
                    ports[key].get("index") is not None and ports[key]["index"].get("value") == str(i)
                    for i,key in enumerate(channels))):
            normals["invert_green_from_"+category(raw)] += 1
        else:
            normals["other"] += 1
    return dict(edges=edges, mismatches=mismatches, duplicates=duplicates, depth=depth, unused=unused, normals=normals)


def inventory(docs):
    nodes, spaces, props = Counter(), Counter(), Counter()
    inputs = defaultdict(Counter)
    tiled = repaired = 0
    edges, normals, depths = Counter(), Counter(), Counter()
    mismatches, duplicates = [], []
    unused = 0
    for name, data in docs.items():
        # Some MaterialX filenames use literal angle brackets in XML attributes.
        # Escape this token only in memory for the strict XML parser.
        repaired += b"<UDIM>" in data
        doc = ET.fromstring(data.replace(b"<UDIM>", b"&lt;UDIM&gt;"))
        try:
            graph = inspect_graph(doc)
        except ValueError as exc:
            raise ValueError(f"{name}: {exc}") from exc
        edges.update(graph["edges"])
        normals.update(graph["normals"])
        depths[graph["depth"]] += 1
        unused += graph["unused"]
        duplicates.extend(dict(document=name, **item) for item in graph["duplicates"])
        mismatches.extend(dict(document=name, **item) for item in graph["mismatches"])
        nodes.update(node.tag for node in doc.iter() if node.tag not in ("materialx", "input"))
        for port in doc.iter("input"):
            if port.get("type") == "filename":
                spaces[port.get("colorspace", "unspecified")] += 1
                tiled += "<UDIM>" in port.get("value", "")
            if port.get("name") == "geomprop":
                props[port.get("value", "unresolved")] += 1
        for port in doc.findall(".//open_pbr_surface/input"):
            link = any(key in port.attrib for key in ("nodegraph", "nodename", "interfacename"))
            inputs[port.attrib["name"]]["connected" if link else "literal"] += 1
    return dict(revision=REVISION, documents=len(docs), nodes=nodes, geomprops=props,
                graph=dict(edges=edges, connections=sum(edges.values()), document_depth_histogram=depths,
                           declared_type_mismatches=mismatches, duplicate_inputs=duplicates,
                           normal_chains=normals, unused_nodes=unused),
                file_colorspaces=spaces, udim_inputs=tiled, escaped_documents=repaired,
                distinct_surface_inputs=len(inputs), surface_inputs=inputs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="Reviewed asset root containing LICENSE.md")
    options = parser.parse_args()
    try:
        result = inventory(reviewed_files(options.directory))
    except (ValueError, OSError, ET.ParseError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, sort_keys=True))
