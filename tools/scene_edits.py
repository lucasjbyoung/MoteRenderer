"""Bounded JSON inspection and atomic, session-local snapshot revisions."""
import json

MAX_SCENE = 8 * 1024 * 1024
MAX_REVISIONS = 32
PAGE_BYTES = 48 * 1024


def resolve(doc, schema):
    """Expand optional defaults on a freshly decoded snapshot for inspection only."""
    fields = schema["properties"]
    if "size" in doc.get("medium",{}):
        for key, prop in fields["medium"]["properties"].items():
            if key == "overlap":
                if "second" in doc["medium"]:
                    doc["medium"].setdefault(key,prop["default"])
            elif "default" in prop:
                doc["medium"].setdefault(key,prop["default"].copy())
        if "second" in doc["medium"]:
            other=doc["medium"]["second"]
            props=fields["medium"]["properties"]["second"]["properties"]
            for key,prop in props.items():
                if "default" in prop:
                    other.setdefault(key,prop["default"].copy())
            if "boundary" in other:
                other["boundary"].setdefault("mirror",props["boundary"]["properties"]["mirror"]["default"])
            if "density" in other:
                for key in ("scale","storage"):
                    other["density"].setdefault(key,props["density"]["properties"][key]["default"])
        if "boundary" in doc["medium"]:
            props=fields["medium"]["properties"]["boundary"]["properties"]
            doc["medium"]["boundary"].setdefault("mirror",props["mirror"]["default"])
        for owner in (doc["medium"], doc["medium"].get("second", {})):
            if "temperature" not in owner:
                continue
            heat = owner["temperature"]
            props = fields["medium"]["properties"]["temperature"]["properties"]
            heat.setdefault("weighting",props["weighting"]["default"])
            heat.setdefault("strength",props["strength"]["default"])
            if "values" not in heat:
                heat.setdefault("kelvin",props["kelvin"]["default"])
            if "base_kelvin" in heat:
                heat.setdefault("density_range",props["density_range"]["default"].copy())
        if "density" in doc["medium"]:
            density=fields["medium"]["properties"]["density"]["properties"]
            for key in ("scale","storage"):
                doc["medium"]["density"].setdefault(key,density[key]["default"])
    clip = doc.get("animation",{})
    if "waves" in clip:
        wave = clip["waves"]
        props = fields["animation"]["properties"]["waves"]["properties"]
        for key in ("scale","reverse"):
            wave.setdefault(key,props[key]["default"])
        for term in wave["terms"]:
            term.setdefault("phase",props["terms"]["items"]["properties"]["phase"]["default"])
    pair = clip.get("density_pair",{})
    for track in (clip.get("density"),pair.get("first"),pair.get("second")):
        if not track:
            continue
        props = fields["animation"]["properties"]["density"]["properties"]
        track.setdefault("interpolation",props["interpolation"]["default"])
        track.setdefault("temperature_transport",props["temperature_transport"]["default"])
        if "velocity" in track:
            for key in ("vector","scale"):
                track["velocity"].setdefault(key,props["velocity"]["properties"][key]["default"])
        key_fields = props["keys"]["items"]["properties"]
        for sample in track["keys"]:
            for key in ("offset","weight"):
                sample.setdefault(key,key_fields[key]["default"])
    light = fields["light"]["properties"]
    for row in ([doc["light"]] if "light" in doc else doc.get("lights",[])):
        kind = row.setdefault("kind",light["kind"]["default"])
        size = {"sun":"angle","point":"radius"}.get(kind)
        if size:
            row.setdefault(size,light[size]["default"])
    for group, rows in (("environment", [doc["environment"]] if "environment" in doc else []),
                        ("camera", [doc["camera"]]), ("meshes",doc["meshes"]), ("instances", doc["instances"]),
                        ("materials", doc["materials"]), ("textures", doc.get("textures", []))):
        spec = fields[group] if group in ("camera","environment") else fields[group]["items"]
        for row in rows:
            if group=="instances":
                row.setdefault("visibility",{})
            nested={"meshes":"refinement","materials":"displacement","instances":"visibility"}.get(group)
            if group=="meshes" and "strands" in row:
                nested="strands"
            if nested and nested in row:
                for name,prop in spec["properties"][nested]["properties"].items():
                    if "default" in prop:
                        row[nested].setdefault(name,prop["default"])
            if group == "materials":
                if row["kind"] == "open_pbr_surface":
                    graph = spec["properties"]
                    for name in ("nodes", "inputs", "uv_set"):
                        row.setdefault(name, graph[name]["default"].copy() if name != "uv_set" else graph[name]["default"])
                    for name, prop in graph["inputs"]["properties"].items():
                        if "default" in prop:
                            row["inputs"].setdefault(name,prop["default"])
                    continue
                if "maps" in row:
                    maps = row["maps"]
                    for key, prop in spec["properties"]["maps"]["properties"].items():
                        needed = {"strength":"normal", "normal_y":"normal", "roughness_channel":"roughness"}.get(key)
                        if "default" in prop and (not needed or needed in maps):
                            maps.setdefault(key, prop["default"])
                if row["kind"] == "conductor":
                    continue
                branch = next(item["properties"] for item in spec["oneOf"]
                              if item["properties"]["kind"]["const"] == row["kind"])
                if row["kind"] == "diffuse":
                    row.setdefault("emission",branch["emission"]["default"])
                    continue
                if row["kind"] == "hair":
                    row.setdefault("ior",branch["ior"]["default"])
                    for key in ("longitudinal_roughness","azimuthal_roughness","cuticle_tilt","melanin","redness","absorption"):
                        row.setdefault(key,spec["properties"][key]["default"])
                    continue
                row.setdefault("alpha", branch["alpha"]["default"])
                row.setdefault("glass_scattering",spec["properties"]["glass_scattering"]["default"])
                row.setdefault("absorption",spec["properties"]["absorption"]["default"])
                continue
            for name, prop in spec["properties"].items():
                if "default" in prop and not (group=="materials" and name in ("nodes","inputs","uv_set")):
                    row.setdefault(name, prop["default"])


def inactive(doc, settings):
    notes = {}
    for i,a in enumerate(doc["instances"]):
        if a.get("mask",255)==0:
            notes[f"/instances/{i}/visibility"]="Mask zero hides all ray classes."
    if settings.get("backend") == "cpu":
        notes["hit_order"] = "CPU already breaks equal-distance ties by instance and primitive ID."
    if len(doc.get("lights", [])) <= 1:
        notes["light_sampling"] = "At most one emitter to select."
    if "environment" in doc:
        sky = doc["environment"]
        medium = doc.get("medium", {})
        if not sky.get("intensity", 1) or (medium.get("extinction") and "size" not in medium):
            notes["/environment"] = "Zero intensity or infinitely thick global medium."
        elif sky["width"] == 1:
            notes["/environment/rotation"] = "Single longitude column."
    if not settings["noise_permille"]:
        notes["min_spp"] = notes["pilot_spp"] = "Noise target is zero, fixed sample count."
    elif settings["min_spp"] == settings["spp"]:
        notes["pilot_spp"] = "Minimum equals maximum. Pilot is skipped."
    if settings["roulette"] > settings["depth"]:
        notes["roulette"] = "First roulette event is beyond path depth."
    if not doc["camera"].get("radius") and "focus" in doc["camera"]:
        notes["/camera/focus"] = "Pinhole camera."
    if "medium" in doc:
        fog = doc["medium"]
        for nested,owner in enumerate((fog, fog.get("second"))):
            if owner is None:
                continue
            prefix = "/medium/second" if nested else "/medium"
            clip = doc.get("animation",{})
            track = clip.get("density_pair",{}).get("second" if nested else "first")
            if "density" in owner and track is None:
                track = clip.get("density")
            heat = owner.get("temperature")
            heat_path = prefix + "/temperature"
            glowing = heat is not None
            if glowing and not heat.get("strength", .25):
                notes[heat_path] = "Thermal strength is zero."
                glowing = False
            elif glowing and "colour_ramp" in heat and not any(any(stop["rgb"]) for stop in heat["colour_ramp"]):
                notes[heat_path] = "All fire colour stops are black."
                glowing = False
            elif (glowing and "values" in heat and not any(heat["values"]) and not heat.get("radiance")
                  and (track or {}).get("temperature_transport")!="follow"):
                notes[heat_path] = "All cell temperatures are zero."
                glowing = False
            if not owner["extinction"]:
                notes[prefix+"/albedo"] = "Zero grey extinction."
                if not glowing and not any(any(owner.get(k,[])) for k in ("absorption","scattering","emission")):
                    if not nested or fog.get("overlap")!="second":
                        path = prefix+"/extinction" if not nested and "second" in fog else prefix
                        notes[path] = "Zero extinction and emission."
            if not (owner["extinction"] and owner["albedo"]) and not any(owner.get("scattering",[])):
                notes[prefix+"/g"] = "No phase scattering."
            # A zero grid neither disables its neighbour nor removes a priority cutout.
            density = owner.get("density", {})
            animated = track is not None
            if density.get("scale",1)==0 or (not animated and "values" in density and not any(density["values"])):
                if not glowing or heat.get("weighting")!="independent":
                    path = prefix+"/density" if "second" in fog else prefix
                    notes[path] = "All cell densities are zero."
    for i,row in enumerate(doc["materials"]):
        if row["kind"]=="hair" and row.get("melanin")==0:
            notes[f"/materials/{i}/redness"]="Set melanin above zero to mix pigments."
    if any(row["kind"] == "dielectric" for row in doc["materials"]):
        notes["/materials/*/color"] = "Required but unused on dielectric materials only. Tint with absorption."
    for i, tex in enumerate(doc.get("textures", [])):
        if tex.get("filter") in ("linear","nearest") and "bias" in tex:
            notes[f"/textures/{i}/bias"] = "Mip bias requires trilinear or anisotropic filtering."
        if tex.get("wrap") != "udim" and "missing" in tex:
            notes[f"/textures/{i}/missing"] = "Fallback is only used for absent UDIM tiles."
    for i, mesh in enumerate(doc["meshes"]):
        if "refinement" in mesh:
            detail=mesh["refinement"]
            path=f"/meshes/{i}/refinement/"
            if detail.get("strategy","uniform")!="adaptive":
                for name in ("min_levels","target_edge_pixels","target_displacement_error"):
                    notes[path+name]="Only used for adaptive subdivision."
            if not detail.get("levels",0):
                notes[path+"scheme"]=notes[path+"target_edge_length"]="No subdivision levels."
            if not detail.get("levels",0) or detail.get("scheme","linear")!="loop":
                notes[path+"boundary"]="Only used for Loop subdivision."
            if not any(a["mesh"]==i and "displacement" in doc["materials"][a["material"]] for a in doc["instances"]):
                notes[path+"max_displacement"]=notes[path+"seams"]="No displacement on this mesh."
    for i, mat in enumerate(doc["materials"]):
        if mat["kind"]=="open_pbr_surface":
            sockets=mat.get("inputs",{})
            for group, gate in (("coat","coat_weight"),("fuzz","fuzz_weight"),("thin_film","thin_film_weight"),
                                ("transmission","transmission_weight"),("subsurface","subsurface_weight"),
                                ("emission","emission_luminance")):
                if sockets.get(gate,0)==0:
                    for name in sockets:
                        if name.startswith(group+"_") and name!=gate:
                            notes[f"/materials/{i}/inputs/{name}"]=f"{gate} is zero."
            if sockets.get("geometry_thin_walled") is True:
                for name in ("transmission_depth","transmission_scatter","transmission_scatter_anisotropy",
                             "subsurface_radius","subsurface_radius_scale"):
                    if name in sockets:
                        notes[f"/materials/{i}/inputs/{name}"]="A sheet has no interior."
        if "glass_scattering" in mat and not mat.get("alpha") and "roughness" not in mat.get("maps", {}):
            notes[f"/materials/{i}/glass_scattering"] = "Polished glass has no microscopic scattering."
        if "roughness" in mat.get("maps", {}) and "alpha" in mat:
            notes[f"/materials/{i}/alpha"] = "Texture replaces constant alpha."
    return notes


def tokens(pointer):
    if not pointer:
        return []
    if not pointer.startswith("/") or any(c in pointer for c in ("~", "\\")):
        raise ValueError("Use snapshot keys and zero-based indices, e.g. /materials/0/color")
    parts = pointer[1:].split("/")
    if any(not key for key in parts):
        raise ValueError("Empty snapshot key")
    return parts


def index(token, count, insert=False):
    if insert and token == "-":
        return count
    if not token.isascii() or not token.isdecimal() or (token.startswith("0") and token != "0"):
        raise ValueError("Expected a zero-based array index")
    i = int(token)
    if i >= count + int(insert):
        raise ValueError("Snapshot index out of range")
    return i


def lookup(value, parts):
    for key in parts:
        if isinstance(value, list):
            value = value[index(key, len(value))]
        elif isinstance(value, dict) and key in value:
            value = value[key]
        else:
            raise ValueError(f"No such snapshot field {key}")
    return value


def inspect(doc, pointer, offset=0, limit=64):
    value = lookup(doc, tokens(pointer))
    if not isinstance(value, list):
        if offset:
            raise ValueError("Offset requires an array")
        if isinstance(value, str) and len(value)>PAGE_BYTES:
            return {"length":len(value),"hint":"Use snapshot view for chunked bytes"}
        if len(json.dumps(value)) > PAGE_BYTES:
            return {"keys": list(value), "hint": "Select a field using a more specific path"}
        return {"value": value}
    if offset > len(value):
        raise ValueError("Offset exceeds array length")
    page = value[offset:offset+limit]
    while len(page) > 1 and len(json.dumps(page)) > PAGE_BYTES:
        page = page[:len(page)//2]
    if len(json.dumps(page)) > PAGE_BYTES:
        return {"count": len(value), "hint": f"Select {pointer}/{offset} and inspect its fields"}
    end = offset + len(page)
    return {"value": page, "count": len(value), "offset": offset, "next": end if end < len(value) else None}


def apply(doc, change):
    op, pointer = change["op"], change["path"]
    if ("value" in change) != (op != "remove"):
        raise ValueError("add/replace need a value and remove must omit it")
    parts = tokens(pointer)
    if not parts:
        raise ValueError("Edit a field inside the named snapshot")
    parent, key = lookup(doc, parts[:-1]), parts[-1]
    if isinstance(parent, list):
        i = index(key, len(parent), op == "add")
        if op == "add":
            parent.insert(i, change["value"])
            return
        key = i
    elif isinstance(parent, dict):
        if (op == "add") == (key in parent):
            raise ValueError("add needs a new key, replace/remove need an existing key")
    else:
        raise ValueError("Edit parent must be an object or array")
    if op == "remove":
        del parent[key]
    else:
        parent[key] = change["value"]


def edit(source, target, changes, validate, dry_run, max_scene=MAX_SCENE):
    # Only mutate this fresh decode. No shared scene state changes before native validation.
    doc = json.loads(source.read_bytes())
    for i, change in enumerate(changes):
        try:
            apply(doc, change)
        except ValueError as error:
            raise ValueError(f"Change {i} at {change['path']}: {error}") from error
    data = json.dumps(doc, allow_nan=False, separators=(",", ":")).encode()
    if len(data) > max_scene:
        raise ValueError("Edited snapshot exceeds the session size limit")
    staging = target.with_suffix(".pending.mote")
    try:
        staging.write_bytes(data)
        report = validate("validate", staging)
        if not dry_run:
            staging.rename(target)
        return report
    finally:
        staging.unlink(missing_ok=True)
