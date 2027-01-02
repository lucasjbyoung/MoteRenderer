"""Local MCP stdio service. Only operator-selected, self-contained snapshots."""
import argparse
import base64
import json
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time

if __package__:
    from . import scene_edits, render_presets
else:
    import scene_edits, render_presets

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "build/mote-render"
USD_CLI = ROOT / "build/mote-render-usd"
PORTABLE_USD = ROOT / "build/portable/Mote.app/Contents/MacOS/mote-render-usd"
MX_PYTHON = ROOT / "build/pbr/env/bin/python"
VERSION = "2025-11-25"
CHUNK = 48 * 1024
SERVER_VERSION = "0.31.0"

# Prompts are user-invoked templates. Fetching one cannot run a render, write
# a preset, or change a revision. Keep scene names as literal data.
PROMPTS = {
    "first-light": ("Validate a scene and show a small Metal preview.",
        "Call mote_info and mote_validate. If available render a Metal preview at 32 spp, seed 42, "
        "format images. Fit within 480 x 300 preserving aspect ratio. Poll mote_status until complete, "
        "then show the PNG with mote_output and report the actual resolution and render time."),
    "compare-samples": ("Measure the effect of increasing samples.",
        "Validate and render the same revision at 16 and 128 spp with the same seed 42, backend, "
        "resolution and format all. Wait for both jobs. Use mote_compare with the 128 spp job as "
        "reference. Show both PNGs and report raw RGB error and timing. Treat the reference as noisy."),
    "glass-study": ("Compare an index change on Tidepool.",
        "On the Tidepool example inspect /materials/1/ior. If this is not that scene or the value "
        "is not 1.24, stop and explain. Use mote_edit to replace it with 1.52 in a new revision. "
        "Render both at 128 spp, seed 42 and format all. Wait for completion, compare linear RGB "
        "with mote_compare, show both PNGs and explain which boundary changed."),
    "preset-review": ("Check settings before reusing a preset.",
        "Use mote_info and mote_describe with section preset. List the available presets. "
        "Validate with Balanced and report the resolved sampling, seed and output dimensions. "
        "Explain which settings are inherited. Do not save, replace or remove anything.")
}


def integer(low, high):
    return {"type": "integer", "minimum": low, "maximum": high}


def choice(*values):
    return {"type": "string", "enum": list(values)}


MODEL_TYPES = {".vdb":"vdb", ".abc":"abc", ".ply":"ply", ".stl":"stl", ".3ds":"3ds", ".obj":"obj", ".gltf":"gltf", ".glb":"gltf"}


def definitions(scenes, controls, textures, environments, layered, comparison, schema, models, pngs, finishing):
    job = integer(1, 32)
    source = {"scene": choice(*scenes), "revision": dict(integer(0, scene_edits.MAX_REVISIONS), default=0,
              description="Immutable session revision. Zero selects the operator's original.")}
    path = {"type": "string", "description": "Snapshot pointer such as /camera/eye or /lights/0/emission."}
    change = dict(type="object", required=["op", "path"], additionalProperties=False,
                  properties={"op": choice("add", "replace", "remove"), "path": path,
                              "value": {"description": "New JSON value for add or replace. Omit for remove."}})
    if textures:
        change["properties"]["texture"] = dict(choice(*textures),
            description="Instead of value, insert a frozen image at /textures, /textures/- or /textures/N.")
    if environments:
        change["properties"]["environment"] = dict(choice(*environments),
            description="Instead of value, insert a frozen linear HDR map at /environment.")
    specs = {
        "mote_info": ("List build capabilities, operator scenes, snapshot origins, texture and environment names, limits and session revisions. "
                      "USD imports are frozen evaluated snapshots, without live stage access.", {}, []),
        "mote_describe": ("Discover performance metrics, versioned render controls and snapshot fields with types, units, defaults "
                          "and constraints. Native validation checks combinations and topology.",
                          {"section": choice("all", "render", "render_region", "sequence", "contact_sheet", "export_sequence", "export_movie", "preset", "snapshot", "performance", "comparison", "import_vdb","import_abc", "import_ply", "import_stl", "import_3ds", "import_obj", "import_gltf", "import_scene", "navigate", "strand", "export_scene")}, []),
        "mote_inspect": ("Read a scene revision. Use resolved to include optional defaults. Omit path for the root. "
                         "Follow next for arrays. Use snapshot without path or limit for exact .mote file bytes, "
                         "including bound textures and graph edits. Decode each base64 chunk and follow next as byte offset.",
                         {**source, "path": path, "view": dict(choice("authored", "resolved", "snapshot"), default="authored"),
                          "offset": integer(0, 2**31-1), "limit": integer(1, 1024)}, ["scene"]),
        "mote_edit": ("Apply ordered edits to a private copy. add inserts an array item (/- appends) or new key. "
                      "replace and remove require an existing field. dry_run validates only. "
                      "Organise instances, lights and materials with optional label and slash-separated group fields. Keep IDs unchanged. "
                      "Pass the returned revision explicitly to inspect, edit, validate or render.",
                      {**source, "changes": dict(type="array", items=change, minItems=1, maxItems=256),
                       "dry_run": {"type": "boolean", "default": False}}, ["scene", "changes"]),
        "mote_validate": ("Check a scene and optional render settings. Returns settings, inactive controls, wave_stats (mesh, period, direction, scale, terms, fraction and local heights for animation.waves), playhead glass interior_stats (enclosing objects and IOR or fallback reason), medium_stats for fog shape, optional second region, two grids with independent heat, storage and animation.density_pair.first and .second motion, or one grid with optional animation.density, velocity and temperature, overlap rule and eye_region (0 clear, 1 first, 2 second, 3 both contributing), convex boundary counts and mirror, rotation, world bounds, camera placement, density layout, animated density key times, blend, velocity shifts and escaped density, temperature mode, weighting, light-only cells, directory and payload bytes, response (blackbody, ramp or baked), colour stop count, kelvin range, hottest thermal source RGB, active tiles and render bytes, texture footprint_stats and CPU refinement_stats for detailed meshes. Set width and height to test screen-space refinement.",
                          {**source, **controls}, ["scene"]),
        "mote_render": ("Start a revision-pinned render. Poll mote_status with the job number. "
                        "Set width and height together. Optional region uses base pixels. Returned width and height describe the stored area. See region_stats for the projection.", {**source, **controls}, ["scene"]),
        "mote_status": ("Read job progress. For sequences see completed, reused, failed, remaining, attempts, failures and eta_ms (null while warming up). For stills see completed samples, state, available outputs, performance (wall stages, Metal shader setup, GPU command times and memory), wave_stats (mesh, period, direction, scale, terms, fraction and local heights for animation.waves), playhead glass interior_stats (enclosing objects and IOR or fallback reason), medium_stats for fog shape, optional second region, two grids with independent heat, storage and animation.density_pair.first and .second motion, or one grid with optional animation.density, velocity and temperature, overlap rule and eye_region (0 clear, 1 first, 2 second, 3 both contributing), convex boundary counts and mirror, rotation, world bounds and camera placement, texture footprint_stats and final refinement_stats including capped_edges, probe_points and timings.", {"job": job}, ["job"]),
        "mote_compare": ("Compare completed jobs with matching film dimensions and raw or all output. "
                         + comparison["metrics"], {"reference":job, "candidate":job, "region":comparison["region"]},
                         ["reference","candidate"]),
        "mote_cancel": ("Stop a running job and discard its unpublished results.", {"job": job}, ["job"]),
        "mote_output": ("Fetch a completed PNG preview or a chunk of EXR or top-first RGBA32F as base64. "
                        "Geometry adds geom (4 floats and 4 uint32 per pixel) and optional geometry.exr. "
                        "Motion adds motion (previous and next XY in pixels, uint32 validity bits 1 previous and 2 next) and optional motion.exr. "
                        "Sampling adds stats (1 uint32 and 3 floats per pixel) and optional sampling.exr. "
                        "Pass the returned next offset for more bytes.",
                        {"job": job, "format": choice("png", "exr", "rgba", "geom", "geometry.exr", "stats", "sampling.exr", "motion", "motion.exr"),
                         "offset": integer(0, 2**31-1)}, ["job", "format"]),
    }
    dry = {"type":"boolean", "default":False}
    specs["mote_export_scene"] = ("Preflight GLB, glTF, OBJ/MTL, PLY, STL or optional USD from a frozen revision. Choose USDA, USDC or a single USDZ package for one frame or the full shot. "
        "Defaults to strict dry_run. Set dry_run false to receive export_ms and stage files for mote_export_file. "
        "Only accept listed losses after user approval. No client filesystem paths.",
        {**source, **schema["export_scene"]}, ["scene"])
    specs["mote_export_movie"] = (
        "Verify a completed sequence and preview movie timing. Inherit fps or supply fps_num and fps_den. "
        "Set dry_run false to encode in the session. Use mote_export_file with file 0 and page until next is null.",
        {"job":job, **schema["export_movie"]}, ["job"])
    specs["mote_export_sequence"] = (
        "Verify a completed sequence job and preview numbered beauty filenames. Check available and formats. "
        "Set dry_run false to export into the session and retrieve with mote_export_file, file 0 through count-1. "
        "First, second and final names are previewed. No input or destination paths.",
        {"job":job, **schema["export_sequence"]}, ["job"])
    specs["mote_export_file"] = ("Read an immutable export file by zero-based manifest index. "
        "Decode base64, follow next until null and keep all files together.",
        {"export":integer(1,32), "file":integer(0,2**31-1), "offset":integer(0,2**31-1)}, ["export","file"])
    preset_name = schema["preset"]["document"]["properties"]["name"]
    temporal = schema["sequence"]
    for key in ("mote_validate", "mote_render", "mote_inspect"):
        specs[key][1]["time"] = temporal["time"]
    specs["mote_sequence"] = (
        "Render an inclusive range of an animated revision. Use plan for effective range and settings. "
        "For a Mote workflow, pass preset, start, end, step, retries and keep_going alongside an authorised scene. "
        "Status counts verified and new frames, reports eta_ms, attempts and failures. Limit pauses after N new frames. "
        "Use mote_contact_sheet to review and mote_resume to retry missing frames. Session storage only.",
        {**source, **controls, **{k:v for k,v in temporal.items() if k!="time"}, "plan":dry}, ["scene"])
    for key in ("mote_validate","mote_render"):
        specs[key][1]["shutter"] = temporal["shutter"]
        specs[key][1].update(schema["render_region"])
    specs["mote_pause"] = ("Pause a sequence at a frame boundary. Poll mote_status until paused.",
                           {"job":job}, ["job"])
    specs["mote_resume"] = ("Verify all published frames and retry missing frames with pinned scene and settings. "
                            "Keeps the last retry policy unless overridden.",
                            {"job":job, **{k:temporal[k] for k in ("limit","retries","keep_going")}}, ["job"])
    specs["mote_contact_sheet"] = ("Review a page of a sequence job as PNG. Includes frame numbers and marks missing frames. "
                                    "See sequence.pages on mote_status. No paths.",
                                    {"job":job, **schema["contact_sheet"]}, ["job"])
    specs["mote_output"][1]["frame"] = dict(temporal["start"],description="Required for published sequence frames.")
    for key in ("mote_validate", "mote_render", "mote_sequence"):
        specs[key][1].update(preset=preset_name, scene_size=dict(dry,
            description="Ignore preset resolution and use the scene size. Excludes width and height."))
    specs["mote_preset"] = (
        "List, inspect, save or remove render presets. Inspect returns a portable document. "
        "Save takes a name and partial settings over an optional base preset or completed job, or a complete document. "
        "Set replace explicitly to update a saved preset. Disk changes require an operator-enabled store.",
        dict(action=choice("list","inspect","save","remove"), name=preset_name, base=preset_name, job=job,
             settings=dict(type="object",properties=controls,required=[],additionalProperties=False),
             document=schema["preset"]["document"],scene_size=dry,replace=dry,dry_run=dry), ["action"])
    specs["mote_strand"] = (
        "Resolve one-based geometry instance and primitive IDs to zero-based mesh, strand and local segment. "
        "Returns id and root_uv when authored. Use the same scene revision as the geometry pass.",
        {**source, **schema["strand"]}, ["scene","instance","primitive"])
    specs["mote_navigate"] = (
        "Orbit, pan, dolly or fit a revision's render camera. Frame selection requires a zero-based target "
        "instance. Preview with dry_run or publish a new revision. The source remains unchanged.",
        {**source, **schema["navigate"], "dry_run":dry}, ["scene"])
    for kind in ("vdb","abc","ply","stl","3ds","obj","gltf","scene"):
        labels = [label for label,(fmt,_) in models.items() if fmt == kind]
        if not labels:
            continue
        parameters = {"scene":choice(*labels), **schema["import_"+kind], "dry_run":dry}
        for key,role in (("relink","srgb"),("relink_packed","raw")):
            if kind in ("vdb","abc","ply","stl","scene") or (role == "raw" and (kind != "gltf" or not layered)):
                continue
            available = [label for label,(space,_) in pngs.items() if space == role]
            if available:
                item = dict(type="object", additionalProperties=False, required=["material","texture"],
                            properties=dict(material=integer(0,4095), texture=choice(*available)))
                parameters[key] = dict(type="array", minItems=1, maxItems=128, items=item,
                    description=f"Replace a {role} map by zero-based material index using an operator-selected PNG.")
        specs["mote_import_"+kind] = (
            ("Read report.grids and select density, optional temperature, flame mask and velocity. Use weighting independent for light outside smoke and inspect light_only_cells. Auto detects staggered faces per file. Check report.frames for the resolved layout. Timing applies to all operator-selected files in order. " if kind=="vdb" else "") +
            ("For Ogawa use mode=animation and fps to import a shot. Seconds select its playhead. " if kind=="abc" else "") +
            ("For BLEND read report.blender_output for saved animation settings. Only the saved pose is imported. "
             if kind=="scene" else "") +
            f"Convert a frozen {kind.upper()} model. Use dry_run to preview settings, bounds, "
            "map status, approximations and skipped data. Each conversion starts from the original.",
            parameters, ["scene"])
    if finishing:
        specs["mote_describe"][1]["section"]["enum"].append("finish")
        specs["mote_finish"] = (
            "Finish a completed raw or all render with the operator's installed Blender. "
            "Returns a separate job for mote_status, mote_cancel, mote_compare and mote_output. "
            "The PNG uses the selected display view. RGBA stays linear with optional denoising.",
            {"job":job, **schema["finish"]}, ["job"])
    if layered:
        specs["mote_describe"][1]["section"]["enum"].append("openpbr")
        if MX_PYTHON.is_file():
            pair=dict(type="object",required=["node","index"],additionalProperties=False,
                      properties={"node":{"type":"string"},"index":integer(0,2**31-1)})
            mapping=dict(type="object",required=["instance","path"],additionalProperties=False,
                         properties={"instance":integer(0,127),"path":{"type":"string","maxLength":512}})
            variant=dict(type="object",required=["set","variant"],additionalProperties=False,
                         properties={k:{"type":"string","maxLength":128} for k in ("set","variant")})
            specs["mote_materialx"]=(
                "List MaterialX nodes with library, optionally set category to read upstream ports and defaults. "
                "Inspect self-contained MaterialX 1.39 XML or apply OpenPBR and optional displacement to a material index. Set mesh refinement with mote_edit. "
                "Use looks to discover inheritance, groups, collections, visibility and variants. Inspect or apply a look or group default "
                "to assign materials and camera, shadow or secondary visibility atomically. Bind exact returned image node keys, including resolved token labels, to snapshot texture indices. "
                "Export returns canonical XML and symbolic bindings. Edit the imported graph via mote_edit.",
                {**source,"action":choice("library","looks","inspect","apply","export"),"category":{"type":"string","maxLength":128},
                 "look":dict(type="string",maxLength=128,description="Instead of index or terminal. Material export requires all used materials to be OpenPBR."),
                 "visibility_only":dict(type="boolean",default=False,
                    description="Look export only. Include all three visibility settings for every instance and omit materials."),
                 "variants":dict(type="array",items=variant,minItems=0,maxItems=32,
                    description="Look-wide variant selections. Per-assignment selections take precedence."),
                 "assignment_order":dict(choice("reject","materialx"),default="reject",
                    description="Within one look reject overlaps or use the deepest geometry path then last assignment."),
                 "geometry":dict(type="array",items=mapping,minItems=0,maxItems=128,
                    description="Override /instances/i{index} with an absolute MaterialX path for this look only."),
                 "index":dict(integer(0,2**31-1),default=0,description="Material index to replace or export."),
                 "xml":{"type":"string","maxLength":262144},"terminal":{"type":"string"},
                 "bindings":dict(type="array",items=pair,minItems=0,maxItems=128),
                 "standard_surface":dict(choice("reject","convert"),default="reject",
                    description="Opt into the SDK's approximate Standard Surface to OpenPBR conversion."),
                 "scalar_srgb":dict(choice("reject","red","raw"),default="reject",
                    description="Ambiguous sRGB-labelled float image. Reject, decode red to linear, or bind as raw."),
                 "dry_run":{"type":"boolean","default":False}},["scene","action"])
    return {name: dict(name=name, description=description, inputSchema=dict(
        type="object", properties=properties, required=required, additionalProperties=False))
        for name, (description, properties, required) in specs.items()}


def validate(schema, value, name="arguments"):
    kind = schema.get("type")
    if kind == "object":
        if (not isinstance(value, dict) or value.keys() - schema["properties"].keys()
                or set(schema["required"]) - value.keys()):
            raise ValueError(f"Invalid fields for {name}")
        for key, item in value.items():
            validate(schema["properties"][key], item, key)
    elif kind == "array":
        if not isinstance(value, list) or not schema["minItems"] <= len(value) <= schema["maxItems"]:
            raise ValueError(f"Invalid array for {name}")
        for i, item in enumerate(value):
            validate(schema["items"], item, f"{name}[{i}]")
    elif kind == "number":
        if type(value) not in (int, float) or not schema["minimum"] <= value <= schema["maximum"]:
            raise ValueError(f"Invalid number for {name}")
    elif kind == "integer":
        if type(value) is not int or not schema["minimum"] <= value <= schema["maximum"]:
            raise ValueError(f"Invalid integer for {name}")
    elif kind == "boolean":
        if type(value) is not bool:
            raise ValueError(f"Expected boolean for {name}")
    elif kind == "string":
        if (not isinstance(value, str) or ("enum" in schema and value not in schema["enum"]) or
                ("maxLength" in schema and len(value)>schema["maxLength"])):
            raise ValueError(f"Invalid value for {name}")


def read_model(kind, source, *flags):
    if kind in ("abc","vdb"):
        # Preserve the native number spellings. Re-encoding doubles as short
        # decimals can change which side of a float32 midpoint a subframe
        # lands on. The CLI writes a compact, sorted report/snapshot pair.
        wire = cli("import-"+kind, source, *flags)
        if "--report" not in flags:
            return wire.encode()
        prefix, separator = '{"report":', ',"snapshot":'
        if not wire.startswith(prefix) or not wire.endswith("}"):
            raise ValueError("Unexpected cache report")
        report, end = json.JSONDecoder().raw_decode(wire, len(prefix))
        if not wire.startswith(separator, end):
            raise ValueError("Missing cache snapshot")
        return {"report":report, "snapshot":wire[end+len(separator):-1].encode()}
    if kind != "obj":
        return json.loads(cli("import-"+kind, source, *flags))
    # Keep the compact JSON off the text pipe for dense OBJ meshes. The CLI
    # enforces its snapshot cap before output. The session cap still applies
    # to the frozen document, independently of the OBJ source byte count.
    with tempfile.TemporaryFile() as output:
        result = subprocess.run([CLI, "import-obj", source, *flags], stdin=subprocess.DEVNULL,
                                stdout=output, stderr=subprocess.PIPE, timeout=180)
        if result.returncode:
            raise ValueError(result.stderr.decode(errors="replace")[-512:] or "OBJ import failed")
        output.seek(0)
        return json.load(output)


def cli(*args):
    p = subprocess.run([CLI, *args], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=90 if args[0] in ("import-scene","import-vdb","import-abc","import-ply","import-stl") else 15)
    if p.returncode:
        raise ValueError(p.stderr.strip()[-512:] or "CLI failed")
    return p.stdout.strip()


def content(value, error=False):
    result = {"content": [{"type": "text", "text": json.dumps(value, allow_nan=False)}], "isError": error}
    if not error and "data" not in value:
        result["structuredContent"] = value
    return result


class Job:
    def __init__(self, folder, scene, settings, flags, action, limit):
        self.folder = folder
        self.log = folder / "render.log"
        self.out = folder / "out"
        self.data = dict(settings, state="running", completed=0)
        folder.mkdir()
        self.sequence = action=="sequence"
        self.args = [CLI, action, scene, "--output", self.out, *flags]
        self.launch(*(["--limit",str(limit)] if limit else []))

    def launch(self, *extra):
        self.position = 0
        self.last = ""
        for field in ("error","event","reason","frame","samples","attempt","frame_ms"):
            self.data.pop(field,None)
        self.data.update(state="running",completed=0)
        if self.sequence:
            queue=self.data["sequence"]
            self.data.update(reused=0,rendered=0,attempts=0,failed=0,failures=[],
                             remaining=queue["count"],eta_ms=None)
            extra=(*extra,"--retries",str(queue["retries"]))
            if queue["keep_going"]:
                extra=(*extra,"--keep-going")
        with self.log.open("w") as log:
            self.child = subprocess.Popen([*self.args, *extra],
                                          stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT)

    def status(self):
        if self.data["state"] == "running":
            code = self.child.poll()
            if self.sequence:
                with self.log.open("rb") as stream:
                    stream.seek(self.position)
                    for raw in stream:
                        if not raw.endswith(b"\n") and code is None:
                            break
                        self.position += len(raw)
                        self.last = raw.decode(errors="replace").strip()
                        parts = self.last.split()
                        if not parts:
                            continue
                        if parts[0]=="begin-frame":
                            self.data.update(frame=int(parts[1]),samples=0)
                        elif parts[0]=="progress":
                            self.data.update(samples=int(parts[1]))
                        elif parts[0]=="queue":
                            update=json.loads(self.last.split(" ",1)[1])
                            if update["event"]=="failed":
                                self.data["failures"].append(dict(frame=update["frame"],attempts=update["attempt"],
                                                                  error=update.pop("reason")))
                            self.data.update(update)
                if code in (0,2) and self.last.startswith("{"):
                    result = json.loads(self.last)
                    for key in ("state","completed","remaining","eta_ms","rendered","reused","attempts","failed","failures","error"):
                        if key in result:
                            self.data[key]=result[key]
                elif code is not None:
                    self.data.update(state="failed",error=self.last[-512:] or "Sequence failed")
                return self.data
            lines = self.log.read_text(errors="replace").splitlines()
            for line in reversed(lines):
                parts = line.split()
                if len(parts) == 3 and parts[0] == "progress" and parts[1].isdigit():
                    self.data["completed"] = int(parts[1])
                    break
            if code == 0:
                self.data.update(json.loads((self.out / "result.json").read_text()))
                self.data.update(state="complete", outputs=sorted(f.name[len("frame."):] for f in self.out.glob("frame.*")))
            elif code is not None:
                self.data.update(state="failed", error=lines[-1][-512:] if lines else f"Exit {code}")
        return self.data

    def cancel(self):
        if self.status()["state"] == "running":
            self.child.terminate()
            try:
                self.child.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.child.kill()
                self.child.wait()
            # Read any final published frames so a cancelled range can be reviewed.
            if self.sequence:
                self.status()
                self.data.pop("error",None)
            self.data.update(state="cancelled")
            if not self.sequence:
                shutil.rmtree(self.folder)
        return self.data

    def pause(self):
        if not self.sequence or self.status()["state"]!="running" or not (self.out/"sequence.json").exists():
            raise ValueError("Wait for an active sequence to finish setup before requesting pause")
        self.child.send_signal(signal.SIGUSR1)
        return self.data

    def contact_sheet(self, page):
        if not self.sequence or not (self.out/"sequence.json").is_file():
            raise ValueError("Expected a sequence job after setup")
        with tempfile.TemporaryDirectory(dir=self.folder) as tmp:
            target=Path(tmp)/"review"
            cli("contact-sheet",self.out,"--page",str(page),"--output",target)
            encoded=base64.b64encode((target/"contact.png").read_bytes()).decode("ascii")
            return {"content":[dict(type="image",mimeType="image/png",data=encoded)]}

    def resume(self, args):
        if not self.sequence or self.status()["state"] not in ("paused","cancelled","failed"):
            raise ValueError("Expected a paused, cancelled or failed sequence")
        limit=args.get("limit")
        for key in ("retries","keep_going"):
            if key in args:
                self.data["sequence"][key]=args[key]
        flags = ["--resume"] if self.out.exists() else []
        self.launch(*flags, *(["--limit",str(limit)] if limit else []))
        return self.data

    def output(self, fmt, offset=0, frame=None):
        folder = self.out
        if self.sequence:
            if frame is None:
                raise ValueError("Specify a sequence frame")
            folder = self.out/f"frame-{frame}"
            if not (folder/"manifest.json").is_file() or not (folder/("frame."+fmt)).is_file():
                raise ValueError("Frame or channel unavailable")
        elif frame is not None or self.status()["state"] != "complete" or fmt not in self.data["outputs"]:
            raise ValueError("No completed output in that format")
        path = folder / ("frame." + fmt)
        size = path.stat().st_size
        if offset >= size or (fmt == "png" and offset):
            raise ValueError("Invalid output offset")
        with path.open("rb") as stream:
            stream.seek(offset)
            data = stream.read(-1 if fmt == "png" else CHUNK)
            end = stream.tell()
        encoded = base64.b64encode(data).decode("ascii")
        if fmt == "png":
            return {"content": [dict(type="image", mimeType="image/png", data=encoded)]}
        return content(dict(offset=offset, size=size, next=end if end < size else None, data=encoded))


class Server:
    def __init__(self, folder, sources, max_pixels=1048576, textures=(), environments=(), presets=(), preset_store=None,
                 blender_scenes=(), max_scene_mib=8, finishing=False, vdb_grid=None, vdb_next=(), vdb_fields=()):
        self.folder = folder
        self.schema = json.loads(cli("schema"))
        self.usd_exporter = USD_CLI if USD_CLI.is_file() else PORTABLE_USD
        if self.usd_exporter.is_file():
            usd = self.schema["usd_export_formats"]
            self.schema["export_scene"].update(self.schema["usd_export_options"])
            formats = self.schema["export_scene"]["format"]
            formats.update(default=usd[0], enum=usd + formats["enum"])
        maximum = self.schema["max_scene_bytes"]//(1024*1024)
        if not 1 <= max_scene_mib <= maximum:
            raise ValueError(f"Expected a scene limit of 1 to {maximum} MiB")
        self.scene_bytes = max_scene_mib * 1024 * 1024
        self.scenes = {}
        self.validated_sources = set()
        self.origins = {}
        self.models = {}
        self.vdb_flags = []
        if vdb_fields and sum(p.suffix.lower()==".vdb" for p in sources)!=1:
            raise ValueError("Initial VDB fields require one VDB scene")
        if vdb_next and (len(vdb_next)>15 or sum(p.suffix.lower()==".vdb" for p in sources)!=1):
            raise ValueError("--vdb-next needs one VDB scene and up to 15 more samples")
        self.pngs = {}
        for source in [*sources, *blender_scenes]:
            name = source.stem
            if not source.is_file() or name in self.scenes:
                raise ValueError("Specify existing scene files with unique names")
            # Freeze the catalog at launch. Neither paths nor commands come from MCP.
            snapshot = folder / f"scene-{len(self.scenes)}.mote"
            kind = MODEL_TYPES.get(source.suffix.lower())
            if source in blender_scenes or source.suffix.lower() == ".fbx":
                # Only the operator selects source scenes. Freeze the evaluated
                # result and all camera variants before accepting tool calls.
                if source.suffix.lower() == ".moteimport":
                    raise ValueError("Expected an original scene")
                model = folder / f"model-{len(self.models)}.moteimport"
                # Stream the archive to disk instead of piping a large base64
                # scene through the text subprocess buffer. The CLI validates
                # the complete snapshot before publishing any bytes.
                with model.open("xb") as output:
                    result = subprocess.run([CLI,"import-scene",source,"--report"], stdin=subprocess.DEVNULL,
                                            stdout=output, stderr=subprocess.PIPE, timeout=200)
                if result.returncode:
                    raise ValueError(result.stderr.decode(errors="replace")[-512:] or "Scene conversion failed")
                converted = json.loads(model.read_bytes())
                self.write_conversion(snapshot, converted["snapshot"], checked=True)
                self.models[name] = ("scene",model)
                self.origins[name] = "fbx_snapshot" if source.suffix.lower() == ".fbx" else "blender_snapshot"
                del converted
            elif kind:
                # Freeze exactly the contained assets consumed at launch. Do not
                # copy unrelated siblings, or let revisions reopen the originals.
                source_limit = (1024 if kind == "obj" else 32)*1024*1024
                if source.stat().st_size > source_limit:
                    raise ValueError("Model file too large")
                directory = folder / f"model-{len(self.models)}"
                directory.mkdir()
                model = directory / source.name
                shutil.copyfile(source, model)
                initial = ("--grid",vdb_grid) if kind=="vdb" and vdb_grid is not None else ()
                if kind=="vdb":
                    initial = (*initial,*vdb_fields)
                if kind=="vdb" and vdb_next:
                    total = model.stat().st_size
                    for i,path in enumerate(vdb_next):
                        if not path.is_file() or path.suffix.lower()!=".vdb" or path.stat().st_size>source_limit:
                            raise ValueError("Expected a VDB frame up to 32 MiB")
                        total += path.stat().st_size
                        if total>128*1024*1024:
                            raise ValueError("VDB sequence exceeds 128 MiB")
                        frozen = folder/f"volume-{i}.vdb"
                        shutil.copyfile(path,frozen)
                        self.vdb_flags.extend(["--next",frozen])
                    initial = (*initial,*self.vdb_flags)
                converted = read_model(kind, model if kind in ("vdb","abc","ply","stl") else source, "--report", *initial)
                self.write_conversion(snapshot, converted["snapshot"])
                report = converted["report"]
                needed = report.get("dependencies", [m["reference"] for m in report["maps"] if m["status"]=="resolved"])
                allowed = {".png",".jpg",".jpeg",".mtl",".bin"}
                for ref in map(Path,needed):
                    if ref.is_absolute() or ".." in ref.parts or ref.suffix.lower() not in allowed:
                        raise ValueError("Expected a contained model dependency")
                    original = source.parent / ref
                    original.resolve().relative_to(source.parent.resolve())
                    frozen = directory / ref
                    frozen.parent.mkdir(exist_ok=True, parents=True)
                    if not frozen.exists():
                        shutil.copyfile(original, frozen)
                replay = read_model(kind, model, *initial)
                if replay != converted["snapshot"]:
                    raise ValueError("Model changed while freezing dependencies")
                del converted, replay
                self.models[name] = (kind,model)
                self.origins[name] = kind+"_snapshot"
            elif source.suffix.lower() in (".usd", ".usda", ".usdc", ".usdz"):
                reader = USD_CLI if USD_CLI.is_file() else PORTABLE_USD
                if not reader.is_file():
                    raise ValueError("USD scenes require make build/mote-render-usd or make app-portable-usd")
                env = None if reader == USD_CLI else {"PATH":"/usr/bin:/bin", "HOME":str(folder), "TMPDIR":str(folder)}
                with snapshot.open("xb") as output:
                    converted = subprocess.run([reader, "snapshot", source], stdin=subprocess.DEVNULL, env=env,
                                               stdout=output, stderr=subprocess.PIPE, text=True, timeout=60)
                if converted.returncode:
                    raise ValueError(converted.stderr.strip()[-512:] or "USD conversion failed")
                if snapshot.stat().st_size > self.scene_bytes:
                    raise ValueError("Converted snapshot exceeds the session limit. Set --max-scene-mib at startup.")
                cli("validate", snapshot)
                self.origins[name] = "usdz_snapshot" if source.suffix.lower() == ".usdz" else "usd_snapshot"
            else:
                if source.suffix != ".mote" or source.stat().st_size > self.scene_bytes:
                    raise ValueError("Expected .mote within the session limit, FBX, 3DS, OBJ, glTF, GLB or a trusted USD stage")
                shutil.copyfile(source, snapshot)
                self.origins[name] = "mote"
            self.scenes[name] = snapshot
        self.textures = {}
        for role, filename in textures:
            source = Path(filename)
            label = source.stem
            if label in self.textures:
                raise ValueError("Texture labels must be unique")
            encoded = cli("texture", source, "--space", role)
            if len(encoded) > scene_edits.MAX_SCENE:
                raise ValueError("Converted texture exceeds session snapshot limit")
            self.textures[label] = encoded
            if self.models and role in ("srgb","raw"):
                replacement = folder / f"replacement-{len(self.pngs)}.png"
                self.pngs[label] = (role,replacement)
                shutil.copyfile(source, replacement)
        self.environments = {}
        for source in environments:
            label = source.stem
            if label in self.environments:
                raise ValueError("Environment labels must be unique")
            encoded = cli("environment", source)
            if len(encoded) > scene_edits.MAX_SCENE:
                raise ValueError("Converted environment exceeds session snapshot limit")
            self.environments[label] = encoded
        if self.schema["version"] != 1 or not 1 <= max_pixels <= self.schema["max_pixels"]:
            raise ValueError("Unsupported control version or pixel limit")
        self.limits = dict(max_pixels=max_pixels, sequence_pixels=67108864, scene_bytes=self.scene_bytes, jobs=32,
                           revisions=scene_edits.MAX_REVISIONS, concurrent_jobs=1,
                           static_shared_triangle_limit=self.schema["static_shared_triangle_limit"],
                           refinement=self.schema["refinement_limits"])
        # Preserve the original MCP default (all files) and expose the effective value.
        self.presets = render_presets.Library(self.schema["preset"], cli, folder, presets, preset_store)
        self.controls = self.schema["render"]
        self.controls["format"]["default"] = "all"
        self.revisions = {}
        self.tools = definitions(self.scenes, self.controls, self.textures, self.environments, "openpbr" in self.schema, self.schema["comparison"],
                                 self.schema, self.models, self.pngs, finishing)
        self.exports = []
        self.export_bytes = 0
        self.jobs = {}
        self.state = "new"

    def write_conversion(self, path, doc, checked=False):
        data = doc if isinstance(doc, bytes) else json.dumps(doc, separators=(",", ":"), allow_nan=False).encode()
        if len(data) > self.scene_bytes:
            raise ValueError("Converted snapshot exceeds the session limit. Set --max-scene-mib at startup.")
        path.write_bytes(data)
        if not checked:
            cli("validate", path)

    def export_scene(self, scene, args):
        kind = args.get("format", self.schema["export_scene"]["format"]["default"])
        reader = self.usd_exporter if kind in self.schema["usd_export_formats"] else CLI
        command = [reader, "export-scene", scene, "--format", kind]
        for key in ("units","up_axis"):
            if key in args:
                if kind not in ("ply","stl"):
                    raise ValueError("Units and up axis require PLY or STL")
                command.extend(["--"+key.replace("_","-"),args[key]])
        if args.get("animated"):
            command.append("--animated")
        dry = args.get("dry_run", True)
        if "time" in args:
            command.extend(["--time", str(args["time"])])
        if args.get("allow_lossy"):
            command.append("--allow-lossy")
        env = None if reader != PORTABLE_USD else {"PATH":"/usr/bin:/bin", "HOME":str(self.folder), "TMPDIR":str(self.folder)}
        return self.stage_export(command, dry, dict(scene=args["scene"],revision=args.get("revision",0)), env)

    def export_sequence(self, job, args, movie=False):
        if not job.sequence or job.status()["state"] != "complete":
            raise ValueError("Finish or resume the entire sequence before exporting")
        command = [CLI,"export-movie" if movie else "export-sequence",job.out]
        keys = ("codec","timing","fps_num","fps_den") if movie else ("template","format","padding","first_number")
        for key in keys:
            if key in args:
                command.extend(["--"+key.replace("_","-"),str(args[key])])
        dry = args.get("dry_run",True)
        if not dry:
            settings = job.data["sequence"]["settings"]
            pixels = settings["width"] * settings["height"] * job.data["sequence"]["count"]
            minimum = {"rgba":16, "tiff":12}.get(args.get("format"),0)
            if self.export_bytes + pixels * minimum > 256*1024*1024:
                raise ValueError("Session export limit is 256 MiB")
        filename = None
        if movie:
            filename = "Movie.mov" if args.get("codec") in ("prores422","prores4444") else "Movie.mp4"
        return self.stage_export(command, dry, dict(job=args["job"],revision=job.data["revision"]), filename=filename)

    def stage_export(self, command, dry, metadata, env=None, filename=None):
        folder = self.folder / f"export-{len(self.exports)+1}"
        if not dry:
            if len(self.exports) >= 32:
                raise ValueError("32 exports per session")
            command.extend(["--output", folder / filename if filename else folder])
        keep = False
        started = time.monotonic()
        try:
            if filename and not dry:
                folder.mkdir(mode=0o700)
            result = subprocess.run(command, capture_output=True, text=True, env=env,
                                    stdin=subprocess.DEVNULL, timeout=90)
            if result.returncode:
                raise ValueError(result.stderr.strip()[-512:] or "Scene export failed")
            report = json.loads(result.stdout)
            report.update(metadata)
            if not dry:
                files = [folder / name for name in report["files"]]
                if not files or any(p.parent != folder or p.is_symlink() or not p.is_file() for p in files):
                    raise ValueError("Invalid export manifest")
                size = sum(p.stat().st_size for p in files)
                if self.export_bytes + size > 256*1024*1024:
                    raise ValueError("Session export limit is 256 MiB")
                # Long ranges can exceed a client's message limit. The indexed
                # retrieval tool also returns the exact filename for every page.
                if "job" in metadata and len(files)>100:
                    del report["files"]
                self.exports.append(files)
                self.export_bytes += size
                report.update(export=len(self.exports), bytes=size, export_ms=(time.monotonic()-started)*1000)
                keep = True
            return content(report)
        finally:
            if not dry and not keep:
                shutil.rmtree(folder,ignore_errors=True)

    def call(self, name, args):
        validate(self.tools[name]["inputSchema"], args)
        if name == "mote_export_file":
            number, index, offset = args["export"], args["file"], args.get("offset",0)
            if number > len(self.exports) or index >= len(self.exports[number-1]):
                raise ValueError("Unknown export or file")
            item = self.exports[number-1][index]
            size = item.stat().st_size
            if offset >= size:
                raise ValueError("Offset outside exported file")
            with item.open("rb") as stream:
                stream.seek(offset)
                block = stream.read(CHUNK)
            end = offset + len(block)
            return content(dict(name=item.name, offset=offset, size=size, next=end if end<size else None,
                                base64=base64.b64encode(block).decode("ascii")))
        if name == "mote_preset":
            if "job" in args:
                job = self.jobs.get(args["job"])
                if (args["action"] != "save" or "base" in args or "document" in args or
                        not job or "source_job" in job.data or job.status()["state"] != "complete"):
                    raise ValueError("Save from one completed job without a base or document")
                changes = args.get("settings", {})
                if ("width" in changes) != ("height" in changes):
                    raise ValueError("Specify width and height together")
                settings = {k: job.data[k] for k in self.controls}
                if region := job.data.get("region_stats"):
                    settings.update(width=region["base_width"], height=region["base_height"])
                if args.get("scene_size"):
                    del settings["width"], settings["height"]
                args = dict(args, settings={**settings, **changes})
                del args["job"]
            return content(self.presets.action(args))
        if name == "mote_info":
            return content(dict(build=cli("info"), scenes=list(self.scenes), origins=self.origins, textures=list(self.textures),
                                environments=list(self.environments), limits=self.limits, presets=self.presets.catalogue(),
                                revisions=list(self.revisions.values()), schema_version=self.schema["version"]))
        if name == "mote_describe":
            section = args.get("section", "all")
            result = {"version": self.schema["version"], "limits": self.limits}
            for key in ("render","render_region","sequence","contact_sheet","export_sequence","export_movie","preset","snapshot","performance","comparison","openpbr","import_vdb","import_abc","import_ply","import_stl","import_3ds","import_obj","import_gltf","import_scene","navigate","strand"):
                if key in self.schema and section in (key, "all"):
                    result[key] = self.schema[key]
            if "mote_export_scene" in self.tools and section in ("all","export_scene"):
                result["export_scene"] = self.schema["export_scene"]
            if "mote_finish" in self.tools and section in ("all","finish"):
                result["finish"] = self.schema["finish"]
            return content(result)
        if name == "mote_finish":
            source = self.jobs.get(args["job"])
            if (not source or source.status()["state"] != "complete" or
                    "source_job" in source.data or "rgba" not in source.data["outputs"]):
                raise ValueError("Expected a completed source render with raw or all output")
            settings = {k:args.get(k,v["default"]) for k,v in self.schema["finish"].items()}
            flags = [token for k,v in settings.items() for token in ("--"+k,str(v))]
            return self.start_job("finish",source.out,dict(source_job=args["job"],settings=settings),flags)
        if "scene" in args:
            label, rev = args["scene"], args.get("revision", 0)
            scene = self.scenes[label]
            if rev:
                if self.revisions.get(rev, {}).get("scene") != label:
                    raise ValueError("Unknown revision for this scene")
                scene = self.folder / f"revision-{rev}.mote"
            if name == "mote_export_scene":
                return self.export_scene(scene,args)
            if name == "mote_strand":
                return content(json.loads(cli("strand",scene,"--instance",str(args["instance"]),
                                              "--primitive",str(args["primitive"]))))
            if name == "mote_navigate" or name.startswith("mote_import_"):
                key = name[5:]
                flags = [part for k in self.schema[key] if k in args
                         for part in ("--"+k.replace("_","-"), str(args[k]))]
                dry = args.get("dry_run", False)
                if name == "mote_navigate":
                    view = json.loads(cli("navigate", scene, *flags))
                    result = self.call("mote_edit", dict(scene=label, revision=rev, dry_run=dry,
                        changes=[dict(op="replace", path="/camera", value=view["camera"])]))
                    return content(dict(result["structuredContent"], **view))
                kind,source = self.models[label]
                for slot in ("relink","relink_packed"):
                    for mapping in args.get(slot, []):
                        flags.extend(["--"+slot.replace("_","-"), str(mapping["material"]), self.pngs[mapping["texture"]][1]])
                if kind=="vdb":
                    flags.extend(self.vdb_flags)
                model = read_model(kind, source, "--report", *flags)
                new = len(self.revisions)+1
                if not dry and new > self.limits["revisions"]:
                    raise ValueError("Session revision limit reached")
                record = dict(scene=label, parent=0, revision=None if dry else new, edits=1)
                destination = self.folder / ("preview.mote" if dry else f"revision-{new}.mote")
                self.write_conversion(destination, model["snapshot"], checked=kind=="scene")
                if not dry:
                    self.revisions[new] = record
                # Environment pixels are available through paged snapshot
                # inspection. Keep large images out of import summaries.
                sky = model["report"].get("source_environment")
                if kind=="scene" and isinstance(sky,dict):
                    sky.pop("pixels",None)
                if kind=="scene" and len(model["report"].get("objects",[]))>512:
                    model["report"]["object_count"]=len(model["report"]["objects"])
                    model["report"]["objects"]=model["report"]["objects"][:512]
                    model["report"]["objects_truncated"]=True
                return content(dict(record, valid=True, dry_run=dry, report=model["report"],
                                    relink=args.get("relink", []),relink_packed=args.get("relink_packed", [])))
            if name == "mote_inspect":
                # Edits have already passed native validation. The frozen source
                # is immutable for the whole session, including across pages.
                if not rev and label not in self.validated_sources:
                    cli("validate", scene)
                    self.validated_sources.add(label)
                pointer = args.get("path", "")
                view = args.get("view", "authored")
                if view == "snapshot" and "time" in args:
                    raise ValueError("Snapshot returns the original bytes. Use authored or resolved for time evaluation")
                if view == "snapshot":
                    offset=args.get("offset",0)
                    size=scene.stat().st_size
                    if "path" in args or "limit" in args or offset>=size:
                        raise ValueError("Snapshot takes only a scene, revision and byte offset within the file")
                    with scene.open("rb") as stream:
                        stream.seek(offset)
                        block=stream.read(CHUNK)
                    end=offset+len(block)
                    return content(dict(scene=label,revision=rev,view=view,offset=offset,size=size,
                                        next=end if end<size else None,base64=base64.b64encode(block).decode("ascii")))
                doc = json.loads(cli("evaluate",scene,"--time",str(args["time"])) if "time" in args else scene.read_bytes())
                if view == "resolved":
                    scene_edits.resolve(doc, self.schema["snapshot"])
                page = scene_edits.inspect(doc, pointer,
                                           args.get("offset", 0), args.get("limit", 64))
                return content(dict(scene=label, revision=rev, path=pointer, view=view, **page))
            if name=="mote_materialx":
                action=args["action"]
                if (action=="library" and set(args)-{"scene","revision","action","category"}) or (
                        action=="looks" and set(args)-{"scene","revision","action","xml"}) or (
                        action!="library" and "category" in args) or (action=="export" and set(args)-{"scene","revision","action","index","look","geometry","visibility_only"}) or (
                        action in ("looks","inspect","apply") and "xml" not in args) or (
                        action!="apply" and "dry_run" in args):
                    raise ValueError("Provide XML for looks, inspect or apply. Only apply supports dry_run.")
                cli("validate",scene)
                doc={} if action=="library" else json.loads(scene.read_bytes())
                response=subprocess.run([MX_PYTHON,ROOT/"tools/materialx_io.py","rpc"],
                    input=json.dumps(dict(request=args,snapshot=doc),allow_nan=False),timeout=20,
                    text=True,capture_output=True)
                if response.returncode:
                    raise ValueError(response.stderr.strip()[-768:] or "MaterialX import failed")
                result=json.loads(response.stdout)
                if action!="apply":
                    return content(result)
                changes=result["changes"] if "look" in args else [
                    dict(op="replace",path=f"/materials/{args.get('index',0)}",value=result["material"])]
                return self.call("mote_edit",dict(scene=label,revision=rev,changes=changes,dry_run=args.get("dry_run",False)))
            if name == "mote_edit":
                dry = args.get("dry_run", False)
                new = len(self.revisions)+1
                if not dry and new > self.limits["revisions"]:
                    raise ValueError("Session revision limit reached")
                imported = 0
                for change in args["changes"]:
                    sky = "environment" in change
                    if not sky and "texture" not in change:
                        continue
                    parts = scene_edits.tokens(change["path"])
                    if "value" in change or change["op"] == "remove" or (sky and "texture" in change):
                        raise ValueError("Choose one named asset or value to insert")
                    if sky:
                        if parts != ["environment"]:
                            raise ValueError("Insert an environment at /environment")
                        payload = self.environments[change["environment"]]
                    else:
                        if len(parts) not in (1,2) or parts[0] != "textures":
                            raise ValueError("Insert a texture in the texture table")
                        payload = self.textures[change["texture"]]
                    imported += len(payload)
                    if imported > scene_edits.MAX_SCENE:
                        raise ValueError("Image batch exceeds snapshot limit")
                    image = json.loads(payload)
                    change["value"] = [image] if not sky and len(parts)==1 else image
                report = scene_edits.edit(scene, self.folder / f"revision-{new}.mote", args["changes"], cli, dry, self.scene_bytes)
                record = dict(scene=label, parent=rev, revision=None if dry else new, edits=len(args["changes"]))
                if not dry:
                    self.revisions[new] = record
                return content(dict(record, valid=True, dry_run=dry, report=report))
            overrides = {k:args[k] for k in self.controls if k in args}
            settings = self.presets.merge(args.get("preset"), overrides, args.get("scene_size",False))
            doc = json.loads(scene.read_bytes()) if "width" not in settings or name == "mote_validate" else None
            if "width" not in settings:
                if not isinstance(doc, dict) or not {"width", "height"} <= doc.keys():
                    raise ValueError("Invalid snapshot dimensions")
                for axis in ("width", "height"):
                    if isinstance(doc[axis], float) and doc[axis].is_integer():
                        doc[axis] = int(doc[axis])
                    validate(self.controls[axis], doc[axis], axis)
                    settings[axis] = doc[axis]
            flags = [part for key, value in settings.items()
                     for part in ("--"+key.replace("_", "-"), str(value))]
            if "shutter" in args:
                flags.extend(["--shutter",json.dumps(args["shutter"],allow_nan=False)])
                settings["shutter"] = args["shutter"]
            if "time" in args:
                flags.extend(["--time",str(args["time"])])
                settings["time"] = args["time"]
            pixels = settings["width"] * settings["height"]
            if "region" in args:
                scale = args.get("region_scale", self.schema["render_region"]["region_scale"]["default"])
                box = args["region"]
                flags.extend(["--region", *map(str,box), "--region-scale", str(scale)])
                pixels = box[2]*box[3]*scale*scale
                settings.update(region=box, region_scale=scale)
            elif "region_scale" in args:
                raise ValueError("Region scale requires a region")
            if pixels > self.limits["max_pixels"]:
                raise ValueError("Film exceeds the session pixel limit")
            settings.update(scene=label, revision=rev)
            if "preset" in args:
                settings["preset"] = args["preset"]
            if name=="mote_sequence":
                for key in ("start","end","step"):
                    if key in args:
                        flags.extend(["--"+key,str(args[key])])
                policy=["--retries",str(args.get("retries",0))]
                if args.get("keep_going"):
                    policy.append("--keep-going")
                plan=json.loads(cli("sequence",scene,"--plan",*flags,*policy))
                if settings["width"]*settings["height"]*plan["count"]>self.limits["sequence_pixels"]:
                    raise ValueError("Range exceeds session sequence pixel limit")
                if args.get("plan"):
                    return content(plan)
                settings.update(sequence=plan,outputs=[])
                return self.start_job("sequence",scene,settings,flags,args.get("limit"))
            report = cli("validate", scene, *flags)
            if "region" in settings:
                region = next(json.loads(s.split(" ",1)[1]) for s in report.splitlines()
                              if s.startswith("region_stats "))
                settings.update(width=region["width"],height=region["height"],region_stats=region)
            if name == "mote_validate":
                validation=dict(valid=True,report=report,settings=settings,inactive=scene_edits.inactive(doc,settings))
                lines=[]
                for line in report.splitlines():
                    key,_,values=line.partition(" ")
                    if key in ("refinement_stats","footprint_stats","interior_stats","medium_stats","wave_stats","region_stats"):
                        validation[key]=json.loads(values)
                    else:
                        lines.append(line)
                validation["report"]="\n".join(lines)
                return content(validation)
            return self.start_job("render",scene,settings,flags)
        if name=="mote_compare":
            outputs=[]
            for key in ("reference","candidate"):
                selected=self.jobs.get(args[key])
                if not selected or selected.status()["state"]!="complete" or "rgba" not in selected.data["outputs"]:
                    raise ValueError(f"Expected a completed {key} job with raw or all output")
                outputs.append(selected.out)
            flags=["--region",*map(str,args["region"])] if "region" in args else []
            return content(json.loads(cli("compare",*outputs,*flags)))
        job = self.jobs.get(args["job"])
        if not job:
            raise ValueError("Unknown job")
        if name == "mote_cancel":
            return content(job.cancel())
        if name == "mote_output":
            return job.output(args["format"], args.get("offset", 0),args.get("frame"))
        if name in ("mote_export_sequence","mote_export_movie"):
            return self.export_sequence(job,args,movie=name=="mote_export_movie")
        if name=="mote_contact_sheet":
            return job.contact_sheet(args.get("page",1))
        if name=="mote_pause":
            return content(job.pause())
        if name=="mote_resume":
            if any(j.status()["state"]=="running" for j in self.jobs.values()):
                raise ValueError("One active job per session")
            return content(job.resume(args))
        return content(job.status())

    def start_job(self, action, scene, settings, flags, limit=None):
        if len(self.jobs) == self.limits["jobs"]:
            raise ValueError("Session full. Start a new session.")
        if any(j.status()["state"] == "running" for j in self.jobs.values()):
            raise ValueError("One active job per session")
        n = len(self.jobs)+1
        settings["job"] = n
        self.jobs[n] = Job(self.folder / str(n), scene, settings, flags, action, limit)
        return content(self.jobs[n].data)

    def handle(self, request):
        if not isinstance(request, dict) or request.get("jsonrpc") != "2.0" or not isinstance(request.get("method"), str):
            return failure(None, -32600, "Invalid request")
        method = request["method"]
        if "id" not in request:
            if method == "notifications/initialized" and self.state == "initializing":
                self.state = "ready"
            return None
        ident, params = request["id"], request.get("params", {})
        if type(ident) not in (str, int):
            return failure(None, -32600, "Invalid id")
        if not isinstance(params, dict):
            return failure(ident, -32602, "Invalid params")
        if method == "ping":
            result = {}
        elif method == "initialize" and self.state == "new":
            if (not isinstance(params.get("protocolVersion"), str) or
                    not isinstance(params.get("clientInfo"), dict) or not isinstance(params.get("capabilities"), dict)):
                return failure(ident, -32602, "Invalid initialize")
            self.state = "initializing"
            result = dict(protocolVersion=VERSION, capabilities={"tools": {}, "prompts": {}},
                          serverInfo=dict(name="mote", version=SERVER_VERSION))
        elif self.state != "ready":
            return failure(ident, -32600, "Initialize the session first")
        elif method == "prompts/list":
            argument = dict(name="scene", description="Registered scene name from mote_info", required=True)
            result = dict(prompts=[dict(name=name, description=entry[0], arguments=[argument])
                                   for name,entry in PROMPTS.items()])
        elif method == "prompts/get":
            name, args = params.get("name"), params.get("arguments")
            if not isinstance(name, str) or name not in PROMPTS:
                return failure(ident, -32602, "Unknown prompt")
            if (not isinstance(args, dict) or set(args)!={"scene"} or
                    not isinstance(args["scene"], str) or args["scene"] not in self.scenes):
                return failure(ident, -32602, "Expected one registered scene")
            description, body = PROMPTS[name]
            text = "Use Mote revision 0 of scene " + json.dumps(args["scene"]) + ". " + body
            result = dict(description=description,
                          messages=[dict(role="user",content=dict(type="text",text=text))])
        elif method == "tools/list":
            result = dict(tools=list(self.tools.values()))
        elif method == "tools/call":
            name = params.get("name")
            if not isinstance(name, str) or name not in self.tools:
                return failure(ident, -32602, "Unknown tool")
            try:
                result = self.call(name, params.get("arguments", {}))
            except (OSError, ValueError, subprocess.SubprocessError) as error:
                result = content({"error": str(error)}, error=True)
        else:
            return failure(ident, -32601, "Method not found")
        return dict(jsonrpc="2.0", id=ident, result=result)

    def serve(self):
        try:
            for line in sys.stdin.buffer:
                try:
                    response = self.handle(json.loads(line.decode("utf-8")))
                except (UnicodeError, ValueError, RecursionError):
                    response = failure(None, -32700, "Parse error")
                if response:
                    print(json.dumps(response, allow_nan=False, separators=(",", ":")), flush=True)
        finally:
            for job in self.jobs.values():
                job.cancel()


def failure(ident, code, message):
    return dict(jsonrpc="2.0", id=ident, error=dict(code=code, message=message))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scene", type=Path, action="append",
                        help="Freeze a .mote file, trusted VDB/ABC/PLY/STL/FBX/3DS/OBJ/glTF/GLB model with local dependencies or trusted USD stage by filename stem")
    parser.add_argument("--blender-scene", type=Path, action="append", default=[],
                        help="Evaluate a trusted scene once using installed Blender at startup")
    parser.add_argument("--enable-finishing", action="store_true",
                        help="Allow optional display and denoise jobs via the installed offline Blender adapter")
    parser.add_argument("--max-scene-mib", type=int, default=8, help="Snapshot and revision size cap in MiB, up to the native limit (default 8)")
    parser.add_argument("--texture", action="append", nargs=2, metavar=("SPACE","IMAGE"), default=[],
                        help="Freeze a PNG (srgb, linear or raw) or EXR (hdr) for mote_edit")
    parser.add_argument("--environment", action="append", type=Path, metavar="EXR", default=[],
                        help="Freeze a linear RGB lat-long OpenEXR map for mote_edit")
    parser.add_argument("--preset", type=Path, action="append", default=[],
                        help="Freeze one local .motepreset document as a read-only starting point")
    parser.add_argument("--preset-store", type=Path,
                        help="Allow saving, replacing and removing presets in this existing dedicated directory")
    parser.add_argument("--max-pixels", type=int, default=1048576, help="Session film cap, up to native CLI maximum")
    parser.add_argument("--vdb-next",action="append",type=Path,default=[],help="Freeze another trusted VDB frame. Repeat in sample order with one VDB scene.")
    parser.add_argument("--vdb-grid",help="Named density field for initial VDB snapshots (default density)")
    fields = ("temperature_grid","temperature_mode","flame_grid","weighting")
    parser.add_argument("--vdb-temperature-grid",help="Initial temperature field")
    parser.add_argument("--vdb-temperature-mode",choices=("kelvin","normalized"))
    parser.add_argument("--vdb-flame-grid",help="Initial flame mask")
    parser.add_argument("--vdb-weighting",choices=("density","independent"),help="Initial thermal weighting for a single VDB scene")
    opts = parser.parse_args()
    vdb_fields = []
    for key in fields:
        value = getattr(opts,"vdb_"+key)
        if value is not None:
            vdb_fields.extend(["--"+key.replace("_","-"),value])
    with tempfile.TemporaryDirectory(prefix="mote-mcp-") as folder:
        Server(Path(folder), opts.scene or ([] if opts.blender_scene else [ROOT / "fixtures/studio.mote"]), opts.max_pixels, opts.texture, opts.environment,
               opts.preset, opts.preset_store, opts.blender_scene, opts.max_scene_mib, opts.enable_finishing, opts.vdb_grid, opts.vdb_next, vdb_fields).serve()
