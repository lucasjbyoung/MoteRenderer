# OpenPBR and MaterialX

## Scope

Use the optional layered build to render an OpenPBR Surface on CPU or Metal. The socket contract follows the **41 inputs** on MaterialX 1.39.6's OpenPBR 1.1.2 NodeDef. The pinned [Adobe implementation](DEPENDENCIES.md#optional-openpbr-and-materialx-development-tools) targets BSDF revision 1.1.1. The intake checks all SDK types and literal defaults against the native registry. Geometry supplies the four frame defaults. Treat the two revisions separately. See the [measured scope](RESULTS.md#openpbr-and-materialx).

| Entry point | Supported path | Boundary |
|---|---|---|
| [Mac material inspector](INTERFACES.md#editing-openpbr-materials) | All 41 socket controls, literal edits and glTF base colour, metalness and roughness multipliers | Other connected inputs display their source node. No graph rewiring |
| Native CLI and MCP | Typed OpenPBR graphs, scalar and vector displacement, numeric edits, connections, role-checked images, all 41 sockets | Bounded RGB program and one UV set per material |
| MaterialX CLI and MCP | Version 1.39 XML through the pinned SDK, standard node graphs, interfaces, image labels, canonical export | Selected terminal or bounded look, optional approximate Standard Surface conversion, no XML-driven file reads or executable code |
| Standalone USD and Hydra | Explicit mtlx terminal, direct pattern nodes, primvars, PNG and linear EXR, optional external XML via upstream usdMtlx | Separate parser. Fewer defaults and compound nodes than the XML route |
| Blender | Native Mote material properties, optional text graph, Metal final and interactive rendering | No general translation of Blender node groups, no live MCP host binding |

## Local build and commands

Use arm64 Python 3.13 and Xcode. Review [dependencies](DEPENDENCIES.md) before fetching. The optional bootstrap checks pinned archives and wheel hashes, writes only under ignored build/pbr and expects fresh SDK destinations. The ordinary Make targets never fetch software. Rebuild after changing the optional SDKs. Keep the generated Metal source local alongside the binary and the original licences in the SDK trees.

```sh
python3.13 tools/setup_pbr.py
make -j4 build/mote-render
./build/mote-render info
./build/mote-render schema
build/pbr/env/bin/python tools/materialx_io.py library --category open_pbr_surface
build/pbr/env/bin/python tools/materialx_io.py inspect fixtures/porcelain.mtlx
build/pbr/env/bin/python tools/materialx_io.py apply fixtures/porcelain.mtlx \
  --scene fixtures/studio.mote --index 1 > build/porcelain.mote
build/pbr/env/bin/python tools/materialx_io.py export --scene build/porcelain.mote --index 1 > build/bowl.mtlx
./build/mote-render render build/porcelain.mote --output build/bowl --format all
python3 fixtures/glaze.py > build/glaze.mote
./build/mote-render render build/glaze.mote --width 1440 --height 900 --spp 1024 \
  --seed 42 --aovs all --format all --output build/glaze
make test
python3 bench/atelier.py --glaze
```

Use fresh output directories. Check for `openpbr=1` and the Metal instruction and command logs. Without the optional dependency the baseline renderer remains available. No third-party assets are needed for these examples. [Glaze](../fixtures/glaze.py) extends Inlay with anisotropic gold, absorbing glass, coated ceramic with two texture tiles, fuzz and thin film.

## Authoring

The following is one material in a v1 scene. Select a mesh UV set with `uv_set` only when one exists. Default texture coordinates use st. Coordinates and tangent maps need a corresponding set on every mesh using the material.

```json
{
  "kind": "open_pbr_surface",
  "inputs": {
    "base_color": {"node": "paint"},
    "coat_weight": 0.75,
    "coat_roughness": 0.2,
    "specular_roughness": 0.4
  },
  "nodes": {
    "paint": {
      "op": "mix", "type": "color3",
      "inputs": {"fg": [0.04, 0.25, 0.55], "bg": [1, 0.65, 0.35], "mix": 0.875}
    }
  }
}
```

- Use linear Rec.709 RGB, metres for interior distances, micrometres for thin film and Y-up world axes. Treat emission luminance relative to the renderer's light units. The camera has no calibrated photometric exposure.
- Inspect `openpbr.sockets` in the schema for exact authoring bounds, types, descriptions and defaults. Numeric inputs accept matching typed connections. Thin-walled topology is a uniform boolean. Values computed by graphs are bounded at stores. A literal outside the bounds fails validation.
- The graph is acyclic. Each node has one output. Use registered op and type names, a dictionary of inputs and single-key node references. All named nodes must be reachable. Supply the listed native operands explicitly. Omit texture coordinates to use the primary UV. The native defaults for normal and height scale and invert amount are one. Extract defaults to channel zero. Author image slots as zero-based texture indices. Geometry nodes use world space. Positive rotate2d turns clockwise in UV space.
- The [native registry](../src/pbr_controls.h) lists 73 operations. The XML bridge expands 45 additional standard graph categories through the installed SDK. This includes checkerboard, shape patterns, range, colour correction and HSV adjustment. Use `library` to list names, then query a category for upstream definitions, default geometry and port types. The SDK can describe unsupported overloads. Use a dry run for executable validation.
- One material may contain 256 named nodes with 63 simultaneously live values. The compiler recycles registers after the last use. Only floats, color3, vector2 and vector3 travel through the pattern program. The snapshot also carries discrete parameters such as component indices. Avoid undefined mathematical domains. Near-zero divisors use zero reciprocal. Negative fractional powers and negative square roots return zero. No four-component, array or matrix pattern values.
- The image node reads a colour triple, a raw vector or a raw red scalar. Extract separates components. Normal maps decode from [0,1] in the local UV frame. Height-to-normal estimates the slope of a direct scalar image with neighbouring samples. Scale, resolution and UV filtering affect the result. See [texture derivatives](#texture-derivatives) for primary mip selection. All graphs use the existing filtered CPU and GPU atlas.

### Procedural patterns and filtering

Noise2d and noise3d expose amplitude and pivot. Fractal2d and fractal3d expose amplitude, one to eight octaves, lacunarity in [0,4] and diminish in [0,1]. These four categories support scalar, vector3 and color3 results. Cellnoise and Worley use scalar outputs. Worley has jitter in [0,1] and style 0 (distance) or 1 (solid). Use lowercase category names, such as `worleynoise2d`. Pass texcoord in 2D or position in 3D. An omitted coordinate uses the selected UV set or mesh-local position respectively. Cell noise coordinates are bounded to ±16,777,216. Other noise coordinates retain the ±10,000 bound before octave scaling. Noise is point sampled. Use [patina](../fixtures/patina.mtlx) for a connected example.

Use `/textures/0/filter` to choose `anisotropic2`, `anisotropic4`, `anisotropic8` or `anisotropic16` on the first slot. The default stays trilinear. This is a Mote resource setting. Rebind the same snapshot texture on XML import to preserve filtering and bias. [The filtering benchmark](../bench/filtering.py) measures error against an elongated, analytically averaged test pattern. [The patina benchmark](../bench/patina.py) applies a graph via MCP and combines it with an eight-tap UDIM texture before verifying a separate CLI render.

### Stock graphs

Use the same pinned MaterialX 1.39.6 environment as for other XML imports. Query the source signatures from the CLI or `mote_materialx` with action `library` and the exact category name. The four categories below use the existing native graph operations. They do not add new OpenPBR surface sockets.

| Category | Inputs and behaviour |
|---|---|
| `open_pbr_anisotropy` | Roughness and anisotropy are floats, both default to zero. Returns two microfacet widths. The [axes probe](../fixtures/axes.mtlx) puts them in R and G. |
| `UsdTransform2d` | A vector2 input, per-axis scale, rotation in degrees and translation. Defaults to identity with an input of (0,0). Connect texcoord explicitly for mesh UVs. The axes probe rotates +90° and reads a raw image in B. |
| `randomfloat` | A float or uniform integer input, integer seed, minimum and maximum. Defaults to seed zero and output range [0,1]. |
| `randomcolor` | A float or uniform integer input, integer seed and low and high bounds for hue, saturation and brightness. The [swatches](../fixtures/swatches.mtlx) use IDs 4 through 35. |

Integer inputs and seeds are uniform. The float randomfloat path multiplies its input by 4096 for cell lookup. Both randomcolor signatures use this path internally. Keep those IDs within ±4096. The integer randomfloat path accepts IDs up to ±16,777,216. Use seeds that also leave room for the colour graph's per-channel offsets. Out-of-range literal cell indices and unrepresentable integer conversions fail on import. Linked coordinates outside the runtime bound clamp, so distinct inputs can coincide. No uniqueness guarantee applies to random outputs.

```sh
P=build/pbr/env/bin/python
$P tools/materialx_io.py library --category randomcolor
$P tools/materialx_io.py inspect fixtures/axes.mtlx
python3 bench/stock.py --print-scene > build/plane.mote
$P tools/materialx_io.py apply fixtures/swatches.mtlx --scene build/plane.mote > build/swatches.mote
build/mote-render render build/swatches.mote --spp 1 --output build/swatches
python3 tests/interfaces.py --stock
python3 bench/stock.py
```

The benchmark constructs a UV plane and a 2 × 1 trilinear raw texture, binds `bands=0` for the axes probe and checks both charts. An arbitrary mesh needs UVs for these fixtures. [Results and limits](RESULTS.md#stock-materialx-graphs) cover XML conversion, seeded cell lookups and actual renders. The separate USD material parser has its own supported subset.

### Texture derivatives

For rays with a footprint the compiler passes the local UV transform to mipmapped image and height reads. Affine transforms can be calculated while loading the scene. Supported nonlinear graphs run extra instructions at the shading point. This is automatic with trilinear and anisotropic filtering. Use `linear` for bilinear sampling at level zero or `nearest` for unfiltered data.

- Query `openpbr.texture_derivatives` from the registry for supported operations. These include products, ratios, mix, variable rotation angles in degrees, positive bases with varying exponents, normalization and trigonometric warps. Remap and smoothstep accept moving endpoints. The [piecewise controls](RESULTS.md#piecewise-texture-coordinates) also cover ramps, repeating tiles, masks, min, max, clamp and conditional selection. The derivative follows the selected branch. Quantizers contribute zero slope inside each interval. This approximation misses changes across jumps, singularities, saturation boundaries and seams within one pixel.
- On XML export, scalar and vector step use comparisons, gamma uses a nonnegative base with a reciprocal exponent, and mixed bounds on clamp, smoothstep, contrast and remap expand scalar values to the output width. This can introduce additional graph nodes. Native and exported graphs still have to fit the graph limits.
- Inspect `footprint_stats` in native validation, result.json, MCP validation and completed jobs. It counts compiled mipmapped instructions by kind. `mesh` uses original derivatives, `affine` uses precomputed columns, `nonlinear` evaluates columns per shading point and `fallback` retains the mesh footprint for unsupported transforms. `instructions` counts extra operations. A height read and its source image both count and can reuse columns. The report is absent without eligible reads.
- Noise, object-space position and texture-driven coordinates are examples of fallbacks. The camera footprint continues through reflections and transmissions at native dielectric interfaces with zero roughness and either flat or interpolated normals. Active normal maps, OpenPBR scattering, rough events and volume scattering end the chain. Without a footprint or at a displacement vertex, sampling falls back to level zero at the default bias. See the measurements for [flat glass](RESULTS.md#flat-glass-texture-filtering) and [smooth glass](RESULTS.md#smooth-glass-texture-filtering). On highly elongated footprints, try `anisotropic16` and compare a crop with `trilinear`. The [smooth glass bands test](RESULTS.md#smooth-glass-texture-filtering) found that the isotropic filter blurred detail across the short axis. The graph budget includes derivative instructions. Use [the analytical comparison](RESULTS.md#nonlinear-uv-filtering) to separate lookup accuracy from scene antialiasing quality.

### Standard Surface

The XML bridge rejects Standard Surface by default. To opt into the pinned SDK's approximate conversion to OpenPBR, pass `--standard-surface convert` or set `"standard_surface":"convert"` for inspect and apply over MCP. The inspection result names the conversion graph. The source NodeDef determines omitted input values. The standard translation graph emits 36 outputs. Explicit base normal, coat normal and tangent connections can also carry through. Require a constant neutral opacity. Reject non-default specular or coat rotation, extra transmission roughness and coat affect color. Conversion may change the material appearance. Export writes OpenPBR. Use [satin](../fixtures/satin.mtlx) to test a multi-output connection and sheen conversion.

```sh
build/pbr/env/bin/python tools/materialx_io.py apply fixtures/satin.mtlx \
  --standard-surface convert --scene fixtures/studio.mote --index 1 > build/satin.mote
```

## MaterialX workflow over MCP

Start `python3 tools/mote_mcp.py --scene fixtures/studio.mote`. Keep operator-selected resources separate from XML. The optional MaterialX tool is advertised when the native model and project-local MaterialX Python are present.

1. Call `mote_describe` with `{"section":"openpbr"}`. Call `mote_materialx` with `{"scene":"studio","action":"library"}`, then add `"category":"colorcorrect"` for the SDK declarations. The schema distinguishes native sockets from source definitions.
2. Pass the XML **text** as `xml` with action `inspect`. Select `terminal` when multiple surfacematerials exist. Read the flattened graph and required image roles. For [porcelain](../fixtures/porcelain.mtlx) the terminal is bowl. Named subgraphs flatten to names such as glaze__enamel.
3. Use action `apply`, the same XML, `"index":1` and `"dry_run":true`. Repeat without dry_run for a private revision. Specify `revision` to branch from an earlier result. The original scene remains unchanged. Use [mote_edit](INTERFACES.md#mcp) for numeric edits and atomic connection changes.
4. Call `mote_inspect` with the returned revision, path `/materials/1/inputs` and view `resolved`. Per-hit graph links stay symbolic. Use `mote_validate` for inactive controls. Compare raw RGBA via `mote_render`, `mote_status` and `mote_output`. Render a previous revision for undo.
5. Call `mote_materialx` with action `export`, scene, revision and index. It returns canonical XML, terminal and image bindings. Reapply to a scene with matching slots. Export checks a fresh SDK translation. It flattens interfaces and groups, uses symbolic image labels and can reject native signatures with no supported XML equivalent. It does not preserve source formatting, look assignments, arbitrary metadata or external assets.

Use [snapshot export](INTERFACES.md#saving-a-revision) to retain the bound scene for use outside the session.

For the first edit after a successful import, substitute the returned revision for 1.

```json
{"scene":"studio","revision":1,"changes":[
  {"op":"replace","path":"/materials/1/nodes/glaze__enamel/inputs/mix","value":0.2},
  {"op":"replace","path":"/materials/1/inputs/coat_weight","value":0}
]}
```

### Looks and collections

Select a named MaterialX look to assign several surfaces at once. The default path for instance 1 is `/instances/i1`. To use a scene's own paths, supply geometry mappings. They affect this import only. The XML never opens a scene or fetches an asset.

```sh
P=build/pbr/env/bin/python
$P tools/materialx_io.py looks fixtures/finishes.mtlx
$P tools/materialx_io.py inspect fixtures/finishes.mtlx --scene fixtures/studio.mote --look gallery
$P tools/materialx_io.py apply fixtures/finishes.mtlx --scene fixtures/studio.mote --look gallery > build/gallery.mote
$P tools/materialx_io.py export --scene build/gallery.mote --look replay > build/replay.mtlx
$P tools/materialx_io.py inspect fixtures/finishes.mtlx --scene fixtures/studio.mote --look detail \
    --geom 1=/World/Sculpture/Pyramid
```

Over MCP use `mote_materialx` with `action` set to `looks`, `scene` set to `studio` and `xml` set to the **contents** of [finishes.mtlx](../fixtures/finishes.mtlx). Retain the XML for inspect and apply. Add `"look":"gallery"` instead of index or terminal. The inspection lists material indices, assignments, required images and untouched instances. For the detail look include `"geometry":[{"instance":1,"path":"/World/Sculpture/Pyramid"}]`. Use the same image bindings as for a single terminal. Test with dry_run before applying. After import, use `mote_inspect` on /instances and /materials. To export, send scene, revision, action export and a new look name. Rebind exported images by the returned names.

- Accept up to 128 instances and 64 assigned terminals. Require unique absolute paths. Mote uses the SDK geometry matcher on each path and resolves nested collections and inherited assignments. The selector / covers all instances.
- Each application appends one material per distinct winning terminal and variant selection and updates the matching instances. Matching selections share one graph. Unmatched instances retain their previous materials. Every assignment must match. Validation covers the entire new snapshot. Failed imports and dry runs create no revision. For alternatives, branch from the same revision to avoid accumulating unused materials.
- Look export requires all used surfaces to be exportable OpenPBR graphs. It emits one flat assignment per instance, short local node names, a single look and no unused slots. Material numbers can change. Use disjoint instance paths for export. A parent path that also names an instance can overlap a child.

### Displacement and subdivision

Use [relief.mtlx](../fixtures/relief.mtlx) with the [procedural panel](../fixtures/relief.py). One cosine drives both metallic colour and signed displacement. The surface alone should retain its colour when the displacement scale is zero. Run from the root, using a new render directory.

```sh
python3 fixtures/relief.py > build/panel.mote
P=build/pbr/env/bin/python
$P tools/materialx_io.py library --category displacement
$P tools/materialx_io.py apply fixtures/relief.mtlx --scene build/panel.mote --index 1 > build/relief.mote
build/mote-render validate build/relief.mote
build/mote-render render build/relief.mote --spp 512 --format all --aovs geometry --output build/relief
python3 bench/detail.py --large
```

The optional material field `displacement` maps the two [MaterialX displacement definitions](https://github.com/AcademySoftwareFoundation/MaterialX/blob/v1.39.6/libraries/pbrlib/pbrlib_defs.mtlx#L273-L285) onto one surface. Connect a `displacementshader` beside `surfaceshader` on the same `surfacematerial`. The optional record is separate from OpenPBR's 41 inputs.

| Material field | Default and meaning |
|---|---|
| type | `float` along the normal, or `vector3` along tangent, bitangent and normal. The signed components are already centred at zero |
| value | Required in native snapshots. Literal metres or a typed node link. The XML adapter reads an omitted value from the selected NodeDef |
| scale | Float or float link. Default 1. Negative scales invert the displacement |

For example `{"type":"vector3","value":[0.005,-0.01,0.02],"scale":0.5}` applies half the signed offset in world metres. Vector offsets require nondegenerate UVs at every triangle. The primary set defaults to `st`. Include a reachable coordinate node for a custom UV name on XML export. For height maps, use raw texture slots, subtract any midlevel and set the desired physical scale explicitly. View-dependent displacement fails compilation. Surface shading and displacement can reference the same nodes.

The optional mesh field `refinement` also works in the base build. For example `{"levels":5,"scheme":"loop","boundary":"pin","target_edge_length":0.02,"max_displacement":0.1}` sets five as a hard limit and requests two-centimetre edges.

| Mesh control | Default | Behaviour |
|---|---|---|
| levels | 0 | Zero through seven passes. Uniform splits replace each triangle with four. Level zero displaces existing vertices |
| scheme | linear | Linear midpoints preserve the underlying planar faces. Loop moves control points and rounds the shape |
| strategy | uniform | Use one level per mesh or choose `adaptive` to split shared edges. Adaptive requires linear, positive levels and at least one positive target |
| min_levels | 0 | Adaptive only. Uniform passes before testing targets, at most levels. Increase to sample finer features |
| target_edge_pixels | 0 | Adaptive only. Projected length in output pixels using the pinhole camera before displacement. Zero disables |
| target_displacement_error | 0 | Adaptive only. Sample offset residual in metres at edge midpoints and face centres. Requires a displaced instance. Zero disables |
| target_edge_length | 0 | In adaptive mode test each edge in world metres. Zero disables. For uniform, zero uses exactly levels. A positive value in metres selects the fewest uniform splits that would meet the target on the longest source edge, up to levels. Uses all instance transforms. This estimate precedes smoothing and displacement |
| boundary | smooth | Loop uses the two boundary neighbours. Pin fixes old boundary vertices |
| normals | auto | Rebuild area-weighted normals after Loop refinement or nonzero displacement. Otherwise preserve authored data. Explicit smooth, flat or preserve select the output independently of the displacement direction |
| seams | reject | Fail conflicting corner offsets at shared vertices. Average uses the arithmetic mean over incident triangle corners. Separate position indices are never welded |
| max_displacement | 0 | A positive metre limit rejects excessive individual offsets before averaging. Zero disables that limit. Acceleration structures always use the realised positions |

The [geometry pipeline](DESIGN.md#mesh-refinement) evaluates displacement per refined corner without pixel derivatives, including texture samples at the finest level. The result participates in shadows and secondary rays. For the ring panel try `{"levels":7,"strategy":"adaptive","min_levels":4,"target_displacement_error":0.002,"target_edge_pixels":2,"max_displacement":0.1}`. Any enabled target or instance can request a split. Check `capped_edges` after each change. A zero count only means the tested samples met their targets. Thin features can fit between samples. [Continuous height and oblique image measurements](RESULTS.md#adaptive-tessellation) show why a pixel-only test can miss steep relief. The camera-dependent topology can change between frames. Set a world length or minimum level for indirect views and surfaces behind the camera. Adaptive Loop and limit surfaces are unavailable. A displacement budget, smooth normals or a high sample count cannot restore geometric detail missing at the vertices. Check multiple refinement levels at final framing. The [benchmark](RESULTS.md#displacement-and-subdivision) shows large differences even at level six. Watch for inverted triangles and self-intersections. Mote checks degeneracy and indexed topology, without proving a valid solid.

### Inherited looks and variants

[editions.mtlx](../fixtures/editions.mtlx) exercises the [MaterialX geometry extensions](https://github.com/AcademySoftwareFoundation/MaterialX/blob/v1.39.6/documents/Specification/MaterialX.GeomExts.md#variantassign-elements). The base look uses ochre on both meshes. The child replaces the prop assignment, raising its surface and choosing teal. The nested group `exhibition` defaults to the base. The `colours` group defaults to the child.

```sh
P=build/pbr/env/bin/python
$P tools/materialx_io.py looks fixtures/editions.mtlx
$P tools/materialx_io.py inspect fixtures/editions.mtlx --scene fixtures/studio.mote --look colours
$P tools/materialx_io.py apply fixtures/editions.mtlx --scene fixtures/studio.mote --look colours \
  --variant colour=teal --assignment-order materialx > build/edition.mote
```

- Top-level OpenPBR, Standard Surface, unlit and displacement shaders may inherit inputs from another shader of the identical NodeDef in this document. The SDK resolves active inputs. A child port replaces its parent before variants apply. Cycles, unresolved parents, mixed definitions and chains over 32 shaders fail. The fixture inherits the coat and overrides roughness.
- Run [the look benchmark](../bench/looks.py) with `python3 bench/looks.py` to compare all three finishes and time inspection, application and rendering over stdio.
- The looks action lists parents, group members and defaults, variant sets and authored variant assignments. Choose a group with an explicit default or a look name directly. Collections can include other collections. Exclusions apply after inclusion. References must resolve without cycles.
- Deeper geometry paths win over broader inherited assignments. A child wins an equal-depth tie with its parent. The default `reject` protects existing imports from overlaps within one look. Opt into `materialx` to prefer a deeper match, then a later equal-depth declaration within the look.
- Variants override matching shader inputs with typed numeric or boolean literals, optionally scoped by node category or NodeDef. Look-wide selections apply in inheritance order, then requested choices, then the winning material assignment's own choices. Each set has one active variant. Select at most 32 sets explicitly. An unmatched port has no effect. Replacing a connection with a literal drops its otherwise unused dependency slice.
- Inspection identifies the source look and the graph used by each instance. Distinct variant selections can create multiple graphs from one material. Export writes the resolved look. Preserve the source XML to edit the original hierarchy. Arbitrary properties, multiple simultaneous material layers and per-face selectors remain open.

### Visibility assignments

[visibility.mtlx](../fixtures/visibility.mtlx) uses the [MaterialX 1.39.6 geometry extensions](https://github.com/AcademySoftwareFoundation/MaterialX/blob/v1.39.6/documents/Specification/MaterialX.GeomExts.md#visibility-elements). Select a path with `geom` or a named collection. Use `vistype` of `camera`, `shadow` or `secondary`. Omitted `visible` means true. Within a class, apply assignments from parent to child in authored order. An assignment without a type overrides individual classes. Unmentioned settings on the destination snapshot are preserved. The original integer mask stays independent. Illumination, per-light, viewer geometry and viewer collection filters are rejected.

```sh
P=build/pbr/env/bin/python
$P tools/materialx_io.py apply fixtures/visibility.mtlx --scene fixtures/studio.mote --look shadow_only > build/shadow.mote
$P tools/materialx_io.py export --scene build/shadow.mote --look isolated --visibility-only > build/isolated.mtlx
```

A visibility-only export writes all three settings for each instance without material assignments. Standard look export includes explicitly assigned ray classes and requires OpenPBR materials. Both forms are flattened. Inspect returns the affected paths and values. A single revision updates all affected instances while retaining transforms, masks and unrelated fields.

### Filename tokens

The [original token fixture](../fixtures/tokens.mtlx) uses [interface tokens](https://github.com/AcademySoftwareFoundation/MaterialX/blob/v1.39.6/documents/Specification/MaterialX.Specification.md#filename-substitutions) from a compound nodegraph and [geometry tokens](https://github.com/AcademySoftwareFoundation/MaterialX/blob/v1.39.6/documents/Specification/MaterialX.GeomExts.md#geometry-token-elements) from a named collection. It needs only four small linear swatches in the generated scene.

```sh
python3 fixtures/tokens.py > build/tokens.mote
P=build/pbr/env/bin/python
$P tools/materialx_io.py inspect fixtures/tokens.mtlx --scene build/tokens.mote --look studio
$P tools/materialx_io.py apply fixtures/tokens.mtlx --scene build/tokens.mote --look studio \
  --bind bands__swatch@rust-1.exr=2 --bind bands__swatch@jade-2.exr=3 > build/bound.mote
```

- `[finish]` is a graph interface token. A per-assignment choice replaces a look-wide choice from the same set. Apply [variant restrictions](https://github.com/AcademySoftwareFoundation/MaterialX/blob/v1.39.6/documents/Specification/MaterialX.Specification.md#variants) separately for each shader. When both `node` and `nodedef` lists are supplied both must match. The last matching set wins for a token. Conflicting types fail.
- [Shader tokens](../fixtures/shader_tokens.mtlx) connects one image to both terminals. With `--look studio`, bind `bands__swatch@jade.exr=3` and `bands__swatch@slate.exr=2` on the token scene above. Pass `--variant profile=high` and replace the second binding with `bands__swatch@cream.exr=0` to change relief independently. In MCP use `"variants":[{"set":"profile","variant":"high"}]` and the exact keys returned by inspect.
- `<part>` takes a geometry value from `geominfo` with either `geom` or `collection`. A deeper matching path wins. Conflicting equal-depth definitions fail. `tokendefault` supplies the fallback. The separate `<UDIM>` marker survives for the texture atlas.
- Use string or signed 32-bit integer tokens of up to 128 characters. Token substitution is a single pass. Brackets, braces and line breaks inside values, mismatched types, undeclared tokens and resolved templates beyond 1,024 characters fail. No environment lookup or file access. Other token types and custom shader interfaces remain open.
- With MCP, use `mote_describe` section `openpbr` and `looks.filename_tokens`. Send the XML through `mote_materialx` with `action` set to `looks` to discover the authored tokens, then `inspect` with the selected look. Use the exact `images[].node` keys for `bindings` on apply. The example requires `[{"node":"bands__swatch@rust-1.exr","index":2},{"node":"bands__swatch@jade-2.exr","index":3}]`. Keys distinguish two resolutions of one source. An exported material preserves the frozen texture index through symbolic rebinding. Keep the source XML for editing the template.

### Colour and placement

Use the library action's `colour_transforms` to discover 14 explicit colour3 transforms into linear Rec.709. These are the [pinned SDK graphs](https://github.com/AcademySoftwareFoundation/MaterialX/blob/v1.39.6/libraries/cmlib/cmlib_ng.mtlx), including ACEScg, sRGB, Display P3 and linear Rec. 2020. [Display P3 example](../fixtures/displayp3.mtlx). Bind encoded components as raw data when decoding explicitly. A resource tagged srgb has already been decoded before filtering. Running a nonlinear graph on a filtered texture can give a different result from converting each texel before filtering. Use explicit nodes for colour conversions. There is no automatic OCIO configuration, general gamut mapping or alternate working space. Negative values and values above one can propagate through intermediate nodes before terminal bounds apply.

[Placement](../fixtures/placement.mtlx) combines place2d and a constant 3 × 3 transform with filtered image sampling. Matrix inputs use MaterialX row-vector order. A vector2 acquires a homogeneous third component of one. Vector3 receives a linear transform. The compiler lowers these transforms to dot products and channel assembly. No dynamic matrix-valued pattern storage. Use tiledimage for periodic addressing, UV tiling, UV offset and physical size ratios. Require a bound image, positive literal image sizes and no frame animation or custom missing-file colour.

Use viewdirection in world space for the incoming ray direction. Facingratio uses the stock SDK graph. Rotate3d uses degrees, normalizes the axis and falls back to Y for a zero-length axis. Unifiednoise2d and unifiednoise3d expand to ordinary editable patterns, including currently unselected branches. Keep the graph instruction and register limits in mind. Surface_unlit maps to nonreflective emission with stochastic opacity. Nonzero or connected unlit transmission is rejected. Export writes the lowered OpenPBR network.

### Images and roles

Freeze an opaque PNG with `--texture srgb color.png` or a linear RGB scanline EXR with `--texture hdr light.exr` on the server command. Add the stem via a texture edit into the snapshot array. Bind a returned image node on apply with `"bindings":[{"node":"glow","index":3}]`. On the command line use `--bind glow=3`. XML filenames are labels, never permissions to resolve files. Use escaped `&lt;UDIM&gt;` inside a filename attribute for a table with wrap udim.

The native import `./build/mote-render texture light.exr --space hdr` requires OpenEXR. The linear, nonnegative RGB range extends to 65504. Rows are flipped into bottom-first surface order. This importer accepts full-window single-part scanlines at the origin, RGB half or float, up to 4096 × 2048 and at most 1,048,576 pixels. Session JSON limits can be smaller. To drive bright emission, extract intensity from HDR into emission_luminance. Terminal colour channels are bounded to [0,1].

Use srgb_tx for encoded colour, lin_rec709 for linear colour or HDR and raw for data. A scalar tagged sRGB fails by default. To specify the interpretation explicitly, set `scalar_srgb` to `red` for decoded red or `raw` for data. The CLI option is `--scalar-srgb`. The matching bound role is required. Test file wrap and filtering against the requested slots.

### Blender

In Mesh Data properties, **Mote Subdivision and Displacement** reads the eleven refinement controls from the CLI registry. Use the OpenPBR text block for the displacement graph. Changes act on the evaluated triangulated mesh. Materials on different face slots become different meshes, so a shared edge across slots can separate. Keep displaced shells within one material slot. Blender modifiers apply first. Avoid subdividing twice unintentionally.

With the layered build, use the Mote OpenPBR panel in Material properties and enable **Use OpenPBR**. This overrides the Blender surface. Registering the engine obtains the 41 fields from the same CLI schema. For a connected graph, assign a Blender Text block containing the JSON material above. An optional local textures array on that material is reindexed into the scene. The text is data. Linked inputs take precedence over UI properties. Authored properties replace unconnected values. Unset axes use the mesh frame. UI axes use Blender coordinates, JSON axes use Mote coordinates. Use the same JSON material with mote_edit to render a standalone revision. Live Blender UI state and scene edits are outside this server.

## Open work

The XML path accepts a self-contained version 1.39 document up to 256 KiB, 2,048 elements and eight nested levels. No custom implementations, user NodeDefs, includes, DTDs or executable code. Other surface models, layered closures, volume terminals, full MaterialX geometry extensions, filtered noise, arbitrary output routing beyond separate2 and separate3, general colour management and unbounded resources remain open. Unsupported graphs should produce a diagnostic. SDK validation alone does not establish equivalence across renderers.

See [measured slab attenuation and two-sheet shadows](RESULTS.md#openpbr-boundaries-and-shared-edges) for the analytic tests. Check [transport limits](DESIGN.md#layered-material-transport) before comparing glass, opacity or subsurface scenes. Mesh light sampling, stacked volumes, caustic efficiency, spectral reference tests, full scene interoperability and host automation remain separate milestones.
