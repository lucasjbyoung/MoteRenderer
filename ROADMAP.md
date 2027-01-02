# Mote roadmap

The [public roadmap](https://theroadmapai.com/r/moterenderer) highlights selected work for community feedback and voting. Keep reproducible defects in [GitHub Issues](https://github.com/lucasjbyoung/MoteRenderer/issues). Review incoming reports before publishing and remove private details. Mark an item **Completed** only when users can get the change and every linked issue is resolved. This sends notifications and can close those issues automatically.

Updated 2027-01-02. Milestones describe tested subsets. Use the [production backlog](docs/PARITY.md) for the combined feature target, outstanding controls and quality tests. No parity or release forecast.

## Ten development phases

Each phase groups several milestones. Start from the Preview 63 baseline. Apply the [independent review protocol](docs/REVIEW_PROTOCOL.md) before closing each phase and publishing its final change. Record the last accepted commit as the comparison base for the next phase. Earlier partial features remain subject to the detailed checks below.

| Phase | Scope | Evidence required to finish |
|---|---|---|
| 1 | Focused light and caustics | Compare guided paths and progressive photon merging at equal time and memory. Measure integrated flux, off-axis concentration, bias, noise, temporal stability and Metal replay against independent references. |
| 2 | Glass, liquids and water | Check nested interfaces, absorption by path length, total internal reflection, rough transmission and moving water against measured or analytic references. |
| 3 | GPU denoising | Compare raw, spatial and temporal results against independent high-sample frames. Track fine detail, ghosting, latency and peak memory. Keep raw output available. |
| 4 | Lighting and physical skies | Verify units, sun and sky energy, sampling, shadows, linking and convergence at difficult sun angles and high light counts. |
| 5 | MaterialX, OpenPBR and textures | Confirm graph evaluation, resource and colour handling, filtering and layered energy. Compare rendered swatches and animated textured scenes. |
| 6 | Production passes | Independently decode EXR channels, reconstruct beauty from light groups and test Cryptomatte identity and filtered coverage through motion. |
| 7 | Memory and interaction | Measure cold and warm builds, residency, edit latency, cancellation and memory pressure on representative scenes including an 8 GiB target. |
| 8 | Photorealistic showcases | Render original interiors and landscapes, verify asset rights, inspect motion and close crops, publish reproducible settings and timings for the actual frames. |
| 9 | First public Mac beta | Test clean installation, channels, upgrades, recovery and documentation. Public binaries, signing and notarisation still need separate approval. |
| 10 | Host integration | Verify real viewport and final renders, edits and animation per supported host, SDK and ABI. Respect licence and installation gates. Record unavailable targets separately. |

For every phase, test the relevant controls through the app, CLI and MCP and keep the two guide editions aligned. An unavailable host, a research script or a passing code review alone cannot establish feature support.

## Standalone import order

Make Blender a requirement for opening `.blend` files only. Keep each existing conversion route available until its replacement passes CLI, MCP, app, private package, missing-resource, camera, material and render replay checks with Blender absent. Optional finishing is a separate feature.

1. [Implemented native static FBX](docs/RESULTS.md#native-fbx-import), including binary and ASCII, source cameras, shared geometry and daylight inspection.
2. [Portable OpenUSD reader](docs/USD.md#portable-stage-reader) for USD, USDA and USDC. The 8 GiB Air passed the composed stage check. Retain Blender as an explicit alternative for unsupported stages.
3. [Native Alembic](docs/INTERFACES.md#native-alembic) samples one polygon pose in Preview 22. The Air passed Sail and the [Flag height and reset checks](docs/RESULTS.md#preview-23-air-feedback). Preview 34 adds [native cache animation](docs/RESULTS.md#alembic-motion-and-live-scrubbing) and velocity diagnostics.
4. [Native PLY and STL](docs/INTERFACES.md#native-ply-and-stl) passed the Spiral checks on the Air in Preview 23.
5. [Streaming OBJ](docs/RESULTS.md#streaming-wavefront-obj) in Preview 24 removes automatic Blender routing for large files. Retain the manual alternative. [Ripple passed on the Air](docs/RESULTS.md#preview-24-air-feedback).
6. [Native USDZ](docs/USD.md#usdz-import-work) in Preview 25 opens supported packages in the app, CLI and MCP. [Mosaic](docs/RESULTS.md#native-usdz-import) tests a binary layer, text layers and relative maps against the loose scene. The [Air check](docs/RESULTS.md#preview-25-air-feedback) confirmed the patterned floor and saved copy. Track broader camera, shader, alpha, environment and real-world package coverage separately.

## Scene export and interchange

Use each native reader as a round-trip check and keep the import order above. Save Scene remains the editable Mote master. Export Scene writes a separate interchange copy, distinct from image export.

1. **[Static USD](docs/USD.md#static-scene-export)** · Preview 20 exports an evaluated frame as USDA or USDC. [Tests](docs/RESULTS.md#static-usd-scene-export) cover the loss report, relative maps, mirrored placements, a second reader, raw Metal replay and retrieval via MCP. Air testing confirmed both encodings and the curve rejection. The mapped Print check passed in Preview 21. Extend independent reader comparisons to camera and light units, textured materials and large shared meshes before expanding coverage.
2. **[GLB and glTF](docs/INTERFACES.md#gltf-scene-export)** · Preview 29 exports a static asset with a perspective camera, shared triangle meshes and metallic-roughness materials. [Checks](docs/RESULTS.md#static-gltf-export) cover the app, CLI, MCP, independent reader and raw replay. The 8 GiB Air passed the Preview 29 checks. Follow up on larger meshes, emissive and transmission extensions, tangent handling, lighting and import of normal and packed roughness maps on portable builds. Verify external material appearance before claiming fidelity.
3. **[OBJ with MTL](docs/INTERFACES.md#obj-scene-export)** · Preview 30 writes one static object per visible placement, separate corner indices, linear diffuse colours and relative PNGs. [Checks](docs/RESULTS.md#static-obj-export) cover transformed normals, reflected faces, seams, repeated maps, MCP and independent imports. The 8 GiB Air confirmed Print, moved files, Ripple and Reeds rejection. Preview 31 addresses the missing export time in that test.
4. **[PLY and STL geometry export](docs/INTERFACES.md#mesh-export)** · Preview 31 adds one binary mesh, units, up axis and a size preview. Verify [persistent export timing](docs/INTERFACES.md#output-timing) and the [Spiral round trip](docs/RESULTS.md#binary-mesh-export) locally. Consider larger meshes, colour attributes and topology diagnostics separately. No automatic print repair or implicit baking.
5. **[Animated USD export](docs/USD.md#animated-scene-export)** · Preview 33 adds full-shot USDA and USDC for supported tracks. [Checks](docs/RESULTS.md#animated-usd-export) cover turns, reflections, camera motion, lens focus, light and material keys, fixed-topology cloth, fractional time codes, raw Metal comparison and frozen MCP delivery. Hold changes, animated masks, varying pupil radius and particles remain open. Reopening in Mote reads a single pose. Verify third-party playback and larger animated shots separately.
6. **[Alembic motion](docs/RESULTS.md#alembic-motion-and-live-scrubbing)** · Preview 34 imports constant-topology clips with fractional timing and sampled transforms. The app previews frames while dragging. All image and scene export formats share **File → Export**.
7. **[USDZ export](docs/USD.md#usdz-export)** · Preview 35 packs a pose or full shot with its PNG maps. [Checks](docs/RESULTS.md#usdz-export) cover relocation, playback, member limits, explicit loss approval and paged retrieval. Revisit FBX writing only with a verified writer licence and independent fidelity tests. No native host project writers planned.

Every format needs a preflight report of omissions, approximations and unsupported features, a strict mode, user confirmation for lossy output and safe handling of existing files. Stage and validate outputs before publishing. Expose the same choices through the app, CLI and MCP with scoped output access, deterministic replay, size/time measurements and guide examples. Never claim to recover original DCC graphs, simulation rigs or layer structure from a frozen snapshot.

## Renderer milestones

- [x] M0 · Standalone arm64 CPU and Metal compute fixture. Fixed seed, diffuse and rough metal, area shadows, PNG and optional EXR. [Evidence](docs/RESULTS.md).
- [x] M1 · Independent analytic CPU tests, linear EXR round-trip, triangle and instance Metal intersector probes, measured build and render memory. Compare hit IDs and distances including misses and nonuniform scale.
- [x] M2 · General scene and camera, indexed mesh, transforms, progressive film, cancellation. Add BSDF sampling, transmission, MIS and roulette. Test energy, mean convergence and deterministic sample scheduling.
- [x] M3 · Standalone USD ingestion and usdview delegate. Match CLI frames, handle live edits and cancellation. Reassess original core versus Cycles and Mitsuba using measured evidence. [Scope, build and test](docs/USD.md).
- [ ] M4 · Houdini Solaris and Maya integration. **Host renders gated**. An earlier Hydra delegate revision passed a local [arm64 compile and link check](docs/RESULTS.md#houdini-220508-build-check) against Houdini 22.0.508’s bundled USD. The local licence summary lists Apprentice for Houdini. [SideFX excludes third-party rendering](https://www.sidefx.com/faq/question/apprentice-restrictions/), so Solaris and husk tests still need an eligible licence. Maya and devkit unavailable. Separate ABI-pinned Solaris and Maya viewport packages after licensing checks. Validate real GPU output in each host. Gate husk and Maya batch independently.
- [x] M4 · Local Blender 5.3.1 integration. Mote selected in an isolated session. Rendered viewport, [material and camera edits](docs/RESULTS.md#blender-viewport-presentation), final Combined, background .blend and cancellation checks. [Subset and reproduction](docs/INTERFACES.md). Distribution, host Escape test and additional versions outstanding.
- [x] M4 · Local renderer CLI. Snapshot v1 and optional USD build, backend selection, validation, diagnostics, atomic publication, raw film and encoded outputs. Existing development controls retained.
- [x] M4 · [Standalone macOS app](#standalone-macos-app). Local SwiftUI workspace, progressive Metal and CPU rendering, original example scenes, inspection, editing, comparisons and export. [Measured scope](docs/RESULTS.md#native-macos-workspace).
- [x] M4 · [Independent 3D view and static 3D Studio import](docs/RESULTS.md#explore-and-3d-studio). Progressive Metal navigation, preview and PNG relinking in the app. Shared camera and conversion controls through the CLI and MCP.
- [x] M4 · [Static OBJ with MTL, glTF 2.0 and GLB](docs/RESULTS.md#obj-and-gltf-interchange). Shared previews, map repair, glTF perspective camera and optional OpenPBR inputs. Independent exporter and native reference checks.
- [x] M4 · Local MCP server. [Eighteen base tools plus optional native models, Blender scene conversion, finishing and MaterialX](docs/INTERFACES.md#mcp), shared CLI schema, render and sequence settings, snapshot inspection, [paged export](docs/INTERFACES.md#saving-a-revision) and validated private revisions, progress, cancellation, errors and [byte-identical CLI output](docs/RESULTS.md#adaptive-sampling-and-statistics). Other MCP clients and packaging remain to verify.
- [ ] Across milestones · Include each new renderer action, parameter, dependency, scope, default and reset in MCP, with behaviour and round-trip tests. Extend asset and graph editing, time samples, live host tools, batch and diagnostics as their native capabilities land.
- [x] M5 · Perspective film shifts and multiple rectangle lights. Split-light quadrature, occlusion and one- and two-light host comparisons. Three-light [Atelier benchmark](docs/RESULTS.md#atelier). Thin lens and homogeneous grey scattering tested standalone.
- [x] M5 · Scale-aware mesh origins, RGB absorption in isolated glass, Blender Volume Absorption, power-weighted rectangle selection and shifted thin lenses in upstream OpenUSD. [Tests and limitations](docs/RESULTS.md#mesh-boundaries-and-glass).
- [x] M5 · Standalone USD Y/Z up and scene metric conversion, optional snapshot export and MCP startup import. [Shifted-lens CPU/Metal comparisons](docs/RESULTS.md#external-scene-preparation) include a known sample-on-edge case. Live Hydra still requires Y-up metres.
- [x] M5 · [Indexed attributes, smooth normals, tangent maps and inline image filtering](docs/RESULTS.md#surface-attributes-and-filtering). Named UVs, linear, raw and sRGB roles, mip levels, UDIM, CPU and Metal, CLI and MCP. Blender image nodes and Hydra UV and normal attributes tested separately.
- [x] M5 · [PNG conversion, MCP image catalogue and direct Preview Surface connections](docs/RESULTS.md#png-input-and-preview-surface-graph). Opaque RGB8, three sockets, one shared UV set.
- [x] M5 · [HDR environment sampling](docs/RESULTS.md#environment-lighting). Analytic sky tests, CPU and Metal, CLI and MCP EXR imports, Blender World, USD dome and usdrecord.
- [x] M5 · [Flat material graph inspection and channel selection](docs/RESULTS.md#material-graph-inspection-and-channel-controls). Packed roughness and reversible tangent Y in CPU, Metal, USD, CLI and MCP.
- [x] M5 · [Optional OpenPBR and MaterialX subset](docs/MATERIALS.md). All 41 Surface inputs, 73 native operations, 41 SDK compound categories, HDR surface files, MCP discovery, editing, import and export, Blender, upstream Hydra and usdrecord. [Tests and measured limits](docs/RESULTS.md#openpbr-and-materialx).
- [ ] M5 · [External scene tests](docs/PARITY.md#external-scene-tests). SDK and native compilation on 49 of 54 reviewed documents by default, 51 with explicit scalar policy. All 15 image-free materials rendered on CPU and Metal with independent MCP replay. Preserve three authoring failures. Verify texture and full stage provenance before real-image comparisons.
- [x] M5 · [Texture filtering and procedural patterns](docs/RESULTS.md#filtering-and-procedural-textures). Per-texture 2–16 tap anisotropy, affine UV derivatives, procedural noise, channel separation, explicit Standard Surface conversion. Keep the checked Metal kernel and exact sky repeats.
- [x] M5 · [Look assignments](docs/MATERIALS.md#looks-and-collections), explicit colour conversions, tiled image placement, view-driven shading and unlit emission. SDK and native, CLI and MCP tests.
- [x] M5 · [OpenPBR glass and stochastic shadow controls](docs/RESULTS.md#openpbr-boundaries-and-shared-edges). Corrected CPU shared-edge misses. Preserve the analytic references when optimizing traversal.
- [x] M5 · [Triangle refinement and displacement](docs/RESULTS.md#displacement-and-subdivision). Linear and Loop, world edge target, CPU BVH, Metal displacement, signed scalar and tangent vectors. CLI, MCP, upstream USD and Blender checks.
- [x] M5 · [Inherited looks and numeric variants](docs/MATERIALS.md#inherited-looks-and-variants). Nested groups and collections, scoped shader overrides, optional assignment precedence and flattened replay.
- [x] M5 · [Adaptive linear tessellation](docs/RESULTS.md#adaptive-tessellation). World, pixel and sampled displacement criteria with shared transitions. Validated CPU and Metal, CLI, MCP, upstream Hydra and Blender.
- [x] M5 · [Ray visibility](docs/RESULTS.md#ray-visibility-and-filename-tokens) for camera, shadow and secondary rays. Native, CLI, MCP, MaterialX look assignments, Blender and upstream USD. [Filename tokens](docs/MATERIALS.md#filename-tokens) resolve graph defaults, shader-specific variants and geometry values to explicit resource keys.
- [x] M5 · [Nonlinear primary texture derivatives](docs/RESULTS.md#nonlinear-uv-filtering). Compile local Jacobians for selected image and height graphs, count fallbacks, compare against independent mip and slope calculations. CLI, MCP and XML replay.
- [x] M5 · [Flat glass texture footprints](docs/RESULTS.md#flat-glass-texture-filtering). Differential transport for native ideal dielectric chains, primary reflection and slab tests, plus MCP changes and Metal specialization.
- [x] M5 · [Smooth glass texture footprints](docs/RESULTS.md#smooth-glass-texture-filtering). Interpolated corner normals steer ideal reflection and transmission. Tested mirrored and nonuniform instances, exiting rays, collimated rays, two interfaces and MCP replay.
- [x] M5 · [Piecewise texture coordinates](docs/RESULTS.md#piecewise-texture-coordinates). Differentiate 22 more graph operations, varying power and remap ranges. Ten independent CPU and Metal charts with MCP edits and MaterialX replay.
- [x] M5 · [Stock MaterialX graphs](docs/RESULTS.md#stock-materialx-graphs). OpenPBR anisotropy, UsdTransform2d, randomfloat and randomcolor via the XML CLI and MCP. Check float and integer IDs with integer seeds, UV placement and local mip selection on CPU and Metal.
- [ ] M5 · Extend MaterialX to further surface models, compound networks in USD, viewer-specific visibility and light linking, procedural antialiasing, footprints after rough scattering, active normal maps and OpenPBR glass, streamed tiles, OCIO, Catmull-Clark, creases, adaptive curved patches, residual bump, curves and motion. Still need USD medium mapping, spatial light selection, nested dielectric and medium boundaries, and sparse VDB.
- [x] M6 · Optional pixel-centre depth, normals, instance, material, primitive and light IDs. Verified through CPU, Metal, CLI, MCP and Blender multilayer EXR. [Geometry passes](docs/INTERFACES.md#geometry-passes).
- [x] M6 · [Hydra geometry buffers and sampling controls](docs/USD.md#hydra-settings-and-outputs). Six geometry buffers and float RGBA, in headless upstream Hydra.
- [x] M5–6 · [Adaptive sampling and statistics](docs/RESULTS.md#adaptive-sampling-and-statistics). Separate pilot, linear moments, GPU compaction, sample-count and variance outputs. CPU, Metal, CLI, MCP, Hydra and Blender. Keep fixed as the default.
- [x] M6 · [Performance and linear comparisons](docs/INTERFACES.md#performance-and-linear-comparison). Wall stages, Metal command times, selected memory counters and specialization flags. Compare complete frames or rectangular regions from the CLI and MCP.
- [x] M6 · Optional [OCIO display and HDR denoising](docs/RESULTS.md#display-views-and-denoising) on a separate film. Check CPU and Metal, app, CLI and MCP jobs including cancellation.
- [ ] M6 · Stable cross-edit IDs, filtered coverage, light groups, Cryptomatte, deep output, guided and temporal denoising, resumable batches, farm diagnostics and memory stress scenes. Evaluate spectral extension independently.
- [x] [Source licensing](README.md#licensing) · Apache-2.0 for the core, GPL-3.0-or-later for five Blender API scripts.
- [ ] Before release · Resolve naming conflicts, audit dependencies and patents, reproduce clean builds, document supported versions and signing.

## Production shots

See the [five-renderer review](docs/FEATURES.md) and [shot specification](docs/SHOTS.md). Work from shared scene data, with CPU references, measured Metal paths, app and CLI controls, MCP discovery, edits and replay for each new feature.

- [x] Build and evaluate [Meridian](docs/MERIDIAN.md) in Blender. Exercise real animation frames and compare individual poses with the native renderer. Keep separate glass and fog studies.
- [x] [Native ranges](docs/INTERFACES.md#animated-shots), fractional evaluation, named instance targets, shot timeline, revision-pinned MCP jobs, atomic frame outputs and verified resume.
- [ ] Extend identity beyond instances, import animated stages, profile memory under pressure and add in-frame recovery, preview quality labels and failed-frame management.
- [x] [Fixed-budget scene shutter](docs/INTERFACES.md#shutter-and-reconstruction) for native tracks, box, tent and Gaussian reconstruction, deterministic per-frame seed policy and projected rigid motion outputs.
- [x] [Fixed-topology deformation](docs/INTERFACES.md#deforming-surfaces), normalized corner normals and barycentric motion vectors. Verify Blender cloth frames against the native sequence.
- [ ] Add per-ray Metal motion acceleration, rolling and weighted shutters, moving tangents, velocity inputs, adaptive time allocation, signed filters, disocclusion tests and fractional matte coverage.
- [x] [Native point prototypes](docs/INTERFACES.md#point-prototypes), stable IDs, velocity, spin, time gates, Mac picking and MCP edits. Verify Meridian’s 280 particles and a million-point grid.
- [x] [One-level USD point instancing](docs/USD.md#point-instancers) on direct mesh prototypes, including live Hydra visibility edits.
- [x] [Analytic spheres and oriented discs](docs/INTERFACES.md#analytic-shapes), USD Points diameters and Blender evaluated point cloud radii. Measured at [a million points](docs/RESULTS.md#analytic-points).
- [x] [Tapered linear strands](docs/RESULTS.md#tapered-strands) on CPU and Metal. Grouped acceleration, round ends, independent depth and normal tests, MCP edits, Mac selection and width control.
- [x] [Open linear groom exchange](docs/RESULTS.md#linear-groom-exchange) from OpenUSD BasisCurves and evaluated Blender Poly hair. Validate widths, units, IDs and root UVs. Test live Hydra and Mac edits, root texturing, picking and MCP replay.
- [ ] Add cubic bases, periodic curves, ribbons and strand deformation samples with motion vectors.
- [x] [Normalised fibre scattering](docs/RESULTS.md#fibre-scattering) with sampling and energy checks, backlit pigment comparisons, the Tresses example, Mac inspector and shared CLI and MCP controls.
- [ ] Improve fine-hair sampling. Check grazing motion, temporal sparkle, glints, dense-bundle noise, subpixel coverage and translated host shaders.
- [ ] Add coverage control, trails, timed host streams and streamed cloth caches with authored attributes and time samples.
- [x] [Nested ideal sphere glass](docs/RESULTS.md#nested-glass). Establish independent slab references, strict containment, interior camera restarts, CPU and Metal replay and the illustrated Tidepool example in the app, CLI and MCP.
- [x] [Convex glass meshes](docs/RESULTS.md#convex-glass-meshes). Support mixed convex and sphere hierarchies, report the medium on both sides and test oblique transmission, split pupils, clipping, edits and replay with Stillwater.
- [x] [Local fog and glass](docs/RESULTS.md#local-fog-and-glass). Support one homogeneous box, HG scattering, shadow attenuation, sky and sun, displacement by supported solid glass and the Solstice example in the app, CLI and MCP.
- [x] [RGB fog](docs/RESULTS.md#rgb-fog). Add absorption, scattering and emission per channel to one local box. Test camera, shadow, nested glass, light transport, region replay and Mac, CLI and MCP edits.
- [x] [Preview 16 on the M2 Air](docs/RESULTS.md#macbook-air-colour-fog-check). Verify the colour workflow, Off, Undo, region rendering and inspector fit.
- [x] [Density grids](docs/RESULTS.md#density-grids). Support two baked profiles and custom local density cells, exact segment integration, Metal and CPU scattering, coloured emission, camera readout, Undo and MCP cell edits.
- [x] [Sparse fog](docs/RESULTS.md#sparse-fog). Pack 4³ tiles, skip empty runs, add Wisps and expose storage choice and measured field sizes in the app, CLI and MCP. Compare against the dense implementation.
- [x] [Rigid field transforms](docs/RESULTS.md#fog-rotation). Rotate a local fog box and its density together. Preserve physical ray distances, glass displacement, region crops and CPU, Metal, Mac, CLI and MCP replay.
- [x] [Time-sampled fog](docs/RESULTS.md#density-animation). Blend fixed-resolution density keys or hold the preceding sample per shutter pose. Keep custom values, profile offsets, frame readout and deterministic replay available to CLI, MCP and the [Mac inspector](docs/MAC.md#density-animation-check).
- [x] [Velocity-driven fog](docs/RESULTS.md#fog-velocity). Move each density sample in metres per second, support per-cell speeds, test conservation and boundary loss, and verify every shutter pose against a rotated slab. Check the [Drift inspector](docs/MAC.md#fog-velocity-check) and CLI and MCP replay.
- [x] [Thermal emission](docs/RESULTS.md#thermal-emission). Add uniform temperatures, density remapping and fixed kelvin grids. Check RGB error against the CIE observer, ordered slabs, shutter poses and zero strength on CPU and Metal.
- [x] [OpenVDB density import](docs/RESULTS.md#openvdb-import). One named scalar grid, affine orthogonal bases, reflected axes, active and empty tiles, optional conservative reduction and self-contained replay in Preview 50.
- [x] [OpenVDB temperature](docs/RESULTS.md#openvdb-channels-and-sequences). Select a named grid, choose Kelvin or normalized input, check sparse holes and conserve the linear source during Fit.
- [x] [OpenVDB velocity](docs/RESULTS.md#openvdb-channels-and-sequences). Import aligned XYZ grids in source units or voxels per second. Validate signed motion and reflected axes.
- [x] [OpenVDB sequences](docs/RESULTS.md#openvdb-channels-and-sequences). Explicit files, shared framing, per-key fields, editable timing, subframe motion, baked films and MCP replay in Preview 51.
- [x] [Sparse OpenVDB transfer](docs/RESULTS.md#sparse-openvdb-transfer). Reduce helper memory and serialisation for empty space. Compare earlier snapshots and films and keep the existing import and agent budgets.
- [x] [Convex fog](docs/RESULTS.md#convex-fog). One homogeneous, closed, outward-wound mesh. Keep the shape independent of the surface scene and preserve the box and glass controls.
- [ ] Test overlapping media, general interiors and sparse grids beyond the local box budget. Preserve the supported global glass subset and reject ambiguous overlaps. Test a separate bounded caustics estimator for focused light.
- [ ] Compare temporal errors, artist controls, compositing and memory at matched quality. Keep each vendor, hardware configuration and engine mode separate.

## Standalone macOS app

- [x] Preview 33 · Export the current pose or [a full USD shot](docs/MAC.md#usd-export-check) without changing the playhead. Retain separate image sequence rendering.
- [x] Preview 32 · Three [editable gallery scenes](docs/INTERFACES.md#gallery-scenes) open in the live renderer. Keep the earlier twelve as Studies. Check [scene timings](docs/RESULTS.md#preview-32-gallery), first draw, particle scrubbing and memory on the 8 GiB Air before increasing the default sample count. Future outdoor work includes foliage transmission, water transport and a physically based sky.

The [Mac workspace](docs/INTERFACES.md#macos-app) uses the [existing renderer and control registry](docs/DESIGN.md#standalone-macos-app) without a DCC host. Run `make test-app` on a visible desktop. Use `make app-usd` then `python3 tests/mac_app.py` to include standalone USD.

### Open a scene and render

- [x] Native window with light and dark appearances, Finder document opening, file drops, recents, eight bundled scenes, collapsible panels, a neutral image canvas, native menus and keyboard shortcuts.
- [x] Open `.mote` snapshots and expose the existing optional OpenUSD loader for trusted `.usd`, `.usda` and `.usdc` stages. Adjust the camera, lights, object placement, visibility, basic materials, resolution and sampling. Undo, redo and reset.
- [x] Show progressive images, separate loading, preparation, sampling and saving, and report the actual backend, elapsed time and sample budget. Estimate remaining time for longer fixed-sample jobs. Cancel and restart while retaining the last completed image.
- [x] Inspect linear pixels, switch between beauty and geometry passes, pick objects and compare two frames with an A/B wipe. Save a reusable scene, export PNG, linear RGBA32F and optional OpenEXR. Reveal the output in Finder.
- [x] Orbit, pan, dolly and frame a selection or scene in [Explore](docs/INTERFACES.md#explore). Retain the last render, refine at rest and apply a camera in one undoable edit.
- [x] Share [render presets](docs/INTERFACES.md#render-presets) across app, CLI and MCP. Export completed render sets with optional source. Edit OpenPBR literals and glTF texture multipliers with validated undo and MCP replay.
- [x] Measure [instanced framing](docs/RESULTS.md#large-scene-framing), cache visible bounds and allow confirmed render interruption for Explore.
- [x] Reuse [prepared geometry, material buffers and film allocations](docs/RESULTS.md#camera-only-restarts) across camera moves. Compare raw colour, moments and picking with independent renders.
- [ ] Frame displaced surfaces, measure motion under memory pressure and expand the material inspector to graph connections and map replacement.
- [ ] Verify full-screen interaction, keyboard-only editing, VoiceOver, colour appearance across monitors and large-scene memory pressure. Test the distribution package separately.

### Bring in other scene formats

- [x] **[3D Studio (`.3ds`) static editor subset](docs/INTERFACES.md#3d-studio-import).** Test a multi-object scene with local transforms, smoothing groups, UV seams, per-face materials and relative texture paths. Check imported scale, orientation and framing. List approximations and skipped elements, including unsupported camera, light or animation data.
- [x] [Wavefront OBJ and MTL, glTF 2.0 and GLB](docs/INTERFACES.md#obj-and-gltf-import). Test indexed polygons, instancing, embedded maps, packed channels, an authored perspective camera, relinking and frozen MCP replay. Record [provenance](docs/DEPENDENCIES.md#active-build).
- [x] [Optional Blender scene conversion](docs/INTERFACES.md#blender-scene-import) of BLEND, OBJ, Alembic, PLY, STL, USD, USDA, USDC and USDZ. Select cameras, clip range, material and lighting modes. Test [large imported geometry](docs/RESULTS.md#large-scene-interchange) and frozen MCP variants.
- [x] Add optional [stable Metal hit order](docs/INTERFACES.md#hit-order), test exact triangle ties and measure the cost and repeatability on large imports.
- [x] Render [source daylight and glazing](docs/RESULTS.md#source-daylight-and-glazing). Test sun disks and spherical lights against analytic controls, clear glass with explicit shadow overrides, diffuse HDR emission, packed colour previews and independent Cycles reference frames. Keep a replayable CLI and MCP path.
- [x] Preserve [evaluated corner normals](docs/RESULTS.md#imported-corner-normals) across mirrored and nonuniform transforms. Expose Source and Flat in the Mac app, CLI and MCP, retain separate geometric passes and compact repeated face-varying data.
- [x] Preserve [direct base-colour textures and evaluate Principled inputs](docs/RESULTS.md#source-images-and-principled-materials). Validate compact pixels, missing links, higher resolution charts and opt-in OpenPBR variants.
- [ ] Improve UV transforms, grouped textures, normal maps, layered and tinted transmission, spot and textured lights, curves and animation. Match render-camera framing across interchange formats. Preserve transformed prototypes and avoid per-pose acceleration builds. Investigate C4D and MAX only through supported, authorised readers or host exports.
- [x] [glTF and GLB texture placement](docs/RESULTS.md#gltf-texture-placement) on one selected coordinate set. Check independent colour and metallic-roughness transforms through app, CLI and MCP.
- [x] [Select glTF and GLB camera poses](docs/RESULTS.md#camera-selection-and-clipping). Carry axial clip limits through the film, picking, native scene import, CLI, MCP, standalone USD and upstream Hydra. Verify the Blender final render and scene conversion separately.
- [ ] Test larger, licensed production scenes. Measure cancellation and memory under load. Extend glTF import to tangent-space normals, alpha, emissive materials, multiple simultaneous UV sets and lighting with independent transport references. Track animation, skins, sparse accessors and compressed formats separately.
- [x] Preview 3DS warnings, correct units and up axis, relink diffuse PNGs, choose a fitted view and generate studio lighting. Keep source files untouched. Expose options and diagnostics through the CLI and MCP.
- [ ] Extend the [independent exporter check](tests/studio_exchange.py) to production 3DS files, legacy encodings, map transforms, camera and light mapping and animated hierarchies. Revisit the import and snapshot limits for larger assets.

### Mac releases and updates

Prepare Sparkle 2 for the **first downloadable Mac build** so it can receive the next one. Keep ordinary source builds independent of the update service. See the [package inspection](docs/RESULTS.md#mac-release-readiness) and [update design](docs/DESIGN.md#mac-update-delivery).

- [x] Stage a [relocatable baseline and exercise signed discovery](docs/RESULTS.md#private-update-rehearsal) with a temporary signing key, isolated application identifier, private feed and real packaged Metal render.
- [x] [Cross-build for macOS 15.0](docs/RESULTS.md#mac-deployment-targets). Verify the compiled minimum OS, parser and raw frame agreement on the development Mac. Use the arm64 executable minimum for package metadata and the private test feeds.
- [x] [Run Studio on a second GPU generation](docs/RESULTS.md#macbook-air-studio-check). A private Developer ID build rendered on an 8 GiB M2 MacBook Air on macOS 27.4. Check CPU agreement, exact Metal replay, drawable presentation and layout at 1710 × 1107 points.
- [ ] Test on macOS 15 itself. Verify the advertised features on a clean Mac without the checkout, Homebrew or development SDKs. Test the packaged GPL adapter on a second machine. Complete the dependency and notice review before including optional layered, EXR or upstream USD components.
- [x] Add **Mote → Check for Updates…** and **Settings → Updates** with the installed version, last check, release notes, separate automatic check and installation preferences, and a persistent channel picker. Keep manual checks available when scheduled checks are off.
- [x] Default to **Release**. Allow **Beta** to receive eligible newer prereleases and stable builds. Switching back stops beta offers and waits for a newer stable build. Exclude branch builds and ordinary CI artifacts.
- [x] Sign and notarise three test apps. Verify [private upgrades](docs/RESULTS.md#private-mac-upgrades), failed downloads, bad signatures, pending channel lock, preserved settings and presets, launch without a feed, and Metal replay after installation on quit. Probe OS eligibility and test deferral during edits, renders and exports separately.
- [x] Verify [Sparkle relaunch, interrupted download recovery and the first scheduled check](docs/RESULTS.md#sparkle-relaunch-and-recovery) with private Developer ID builds, Apple notarisation and reference renders.
- [ ] Test later scheduled checks over time and migration between renderer versions. Verify the release build on a separate Mac without network access. See the [build matrix and checks](docs/MAC.md).
- [ ] With separate publication approval, publish the verified asset on a tagged GitHub release or prerelease. Test the uploaded asset before advertising it in the update feed. Confirm a real upgrade, relaunch and reference render before claiming automatic updates work.

### Source distribution

- [x] Prepare [one source release per main commit](docs/MAC.md#source-releases), including the guide, MCP launchers, documentation, checksums and website data. Reconcile missed pushes and partial uploads.
- [x] Verify the [first public source release](docs/RESULTS.md#first-public-source-release) on GitHub and confirm the matching source, guide search, screenshots and PDF on moterenderer.com. Repeat after each publication.

### First public Mac release

- [ ] Choose a release candidate only after the [first Mac beta checks](#scope-for-a-first-mac-beta), licence review and Mac checks above. Publish a tested feature and host matrix, minimum OS, known limitations and clear instructions for reporting regressions. Private previews stay out of Releases.
- [ ] Prepare the tagged source as ZIP and tar.gz, a compressed ZIP of the signed Mac app and a notarised DMG with installation instructions. Include the matching PDF, licence notices, supported adapter sources and MCP bundles. List SHA-256 checksums for the downloadable assets. Test building the extracted source, mounting the disk image, installing both app packages, rendering offline and updating from the supported channel.
- [ ] After approval, verify the public downloads and guide links from a clean Mac. Refresh the X draft using screenshots and renders from that release, link to the downloads and source, and separate available features from planned work. Lucas reviews and posts it himself.

### Acceptance checks

- [x] Open [Studio](fixtures/studio.mote) through macOS document services. Match the [Metal CLI baseline](docs/RESULTS.md#standalone-app-progress-baseline) in the native app. Cancel mid-render, supersede an active job with a camera edit, restart and reopen a saved scene. Verify [linear CLI and MCP replay](docs/RESULTS.md#native-macos-workspace) with matching settings.
- [x] Exercise 3DS with [Fold](fixtures/fold.py), broken data, missing textures and the larger [Knot](fixtures/knot.py). Compare Fold with a hand-built native reference. Log conversion, visible preview, final rendering, memory and matching CLI and MCP outputs.
- [x] Compare [original OBJ, glTF and GLB fixtures](fixtures/interchange.py) with a hand-built scene, independent exports and the app, CLI and MCP films.
- [x] [Measure first and repeated Metal setup](docs/RESULTS.md#metal-startup-timings) separately from shading in the Mac app, CLI and MCP. Preserve byte-identical Studio output across fresh processes and cache hits.
- [x] [Repeat Studio after relaunch on the 8 GiB Air](docs/RESULTS.md#macbook-air-repeat-launches). Record Atelier completion separately from the instrumented Studio checks.
- [x] [Notarise the private motion preview](docs/RESULTS.md#private-motion-archive), verify the stapled app after extraction and replay the packaged Meridian and Silk scenes on the development Mac.
- [x] [Optional Taildrop delivery](docs/MAC.md#private-preview-delivery) requires an explicitly paired checkout. Local testing is the default. Keep the recipient separate from the public update feed.
- [x] [Test the motion preview on the 8 GiB M2 Air](docs/RESULTS.md#macbook-air-motion-check). Meridian Motion took 4.64 s and 4.48 s. The tester reported success for range controls, Silk and Particles.
- [x] [Air Finder retest](docs/RESULTS.md#private-preview-6). The tester confirmed the fix for dropping Meridian Motion onto Particles.
- [ ] Measure [Plume](docs/INTERFACES.md#tapered-strands) at 640 × 400 and 32 spp on the 8 GiB Air. Check the width edit and undo. Preview 8 was confirmed working. Separate timings and ID observations were not supplied.
- [x] [Preview 9 Air report](docs/RESULTS.md#air-reeds-retest). Tresses took 10.99 s and 9.60 s, then 8.74 s after the Amber edit. Reproduced missing Undo in Free view and discontinuities at Reeds bends. Added scene history routing, labelled controls and [joint shading checks](docs/RESULTS.md#reeds-joint-shading).
- [x] [Explore history](docs/RESULTS.md#explore-history). Preview 10 on the Air exposed a disabled Undo after orbiting an unedited scene. Keep view changes separate from scene history and restore exact poses. Keep the view controls accessible with the inspector hidden.
- [x] The Air tester confirmed [preview 11](docs/RESULTS.md#private-preview-11) worked. No separate input timings or joint measurements were supplied.
- [x] [Batch Metal mesh builds and reuse unchanged meshes](docs/RESULTS.md#metal-mesh-builds) when moving objects or changing visibility. Verify fresh versus cached colour and picking.
- [x] Compare [all four presets on Atelier](docs/RESULTS.md#atelier-render-presets) at 960 × 600. Measure pilot cost, total render time, raw replay and error against an independent seed.
- [ ] Measure error near glass and on the surrounding floor at equal render time. Compare adaptive allocation to fixed budgets across multiple seeds before changing defaults.
- [ ] Retain an 8 GiB mesh test for future hardware qualification. Check PNG export, smaller laptop layouts, external displays and dense lists of missing assets. Repeat the reference and replay checks for each additional format.

## Product direction

Target the union of Redshift and RenderMan workflows, including their quality and configurability. Seek measurable improvements in error per unit of render time, interactive latency and automation on native Apple Silicon. Record matched tasks and trade-offs independently for each engine and host. Recheck the [competitive matrix](docs/FEATURES.md) as each feature lands. [MoteRenderer](https://github.com/lucasjbyoung/MoteRenderer) is the public development repository. The project website at moterenderer.com and community launch are future work. Name clearance, packaging, third-party notices and binary distribution remain open.

### Scope for a first Mac beta

Target a dependable static still-image workflow. Judge it on three tasks.

1. **Open a furnished interior.** Preserve the authored camera, smooth normals, texture placement, glazing and supported source lighting. Identify missing assets and unsupported nodes by name. Compare with an independently authored reference under matched lighting. Record any manual repair.
2. **Make and replay an edit.** Change a material, move the camera and render again. Measure first useful pixel, edit latency, peak memory and error at equal time. Save the scene and preset, reopen them and reproduce the linear image through CLI and MCP.
3. **Deliver the app.** Exercise the [release and update checks](#mac-releases-and-updates) on a clean Mac. Verify the [current build matrix](docs/MAC.md) and publish the supported import, output and hardware matrix with known omissions. Keep the broader [production targets](docs/PARITY.md#what-remains) tracked separately.

## macOS integration and automation

- [x] **Scene inspection.** Preview 26 adds [File → Inspect Scene](docs/INTERFACES.md#scene-inspection) and the optional [Finder Quick Action](docs/MAC.md#finder-quick-action). Check metadata and open one supported file. Preview small .mote, PLY and STL inputs with the same Metal engine. Keep import decisions in the app.
- [x] **[Air inspection](docs/RESULTS.md#preview-26-air-feedback).** The Finder action rendered Mosaic twice and previewed Spiral.ply. Done preserved the open scene. Open in Mote failed on PLY.
- [x] **[Numbered private action](docs/RESULTS.md#numbered-finder-action).** The Air showed the old warning after launching Preview 27. Separate the new action from the unnumbered entry, show the build inside the panel and reject inconsistent packages.
- [x] **[Finder retest on the Air](docs/RESULTS.md#preview-28-air-feedback).** The tester confirmed the numbered action and Open in Mote with Mote running and closed.
- [ ] **Finder verification.** Check alternate providers, older installed copies, disabled actions and Open in Mote with an edited scene. Keep the File menu path available. Confirm mixed selections are hidden and originals stay intact.
- [ ] **Import and export phase.** Extend preview to more formats with explicit access to referenced files and the existing import warnings. Add export a copy only for supported scenes. Preserve defaults and associations. Cover missing helpers, interrupted writes and existing destinations. Add multi-file processing with the queue.
- [x] **[Single-frame Shortcuts action](docs/RESULTS.md#shortcuts-single-frame).** Publish Render Mote Frame in the app catalogue. Use one saved .mote file, a live preset name and optional fractional time. Report progress, accept cancellation and pass a PNG to Quick Look or Save File. Compare direct action calls to CLI and MCP.
- [x] **[Shortcuts desktop checks](docs/MAC.md#shortcuts-check).** Confirmed action discovery, Draft and Balanced, fractional frames, Save File, the one-image approval and byte-exact cold and warm runner output on the development Mac.
- [x] **Preview 40 follow-up.** User confirmed the single-frame workflow including the selected scene, custom preset, Quick Look and cold relaunch.
- [x] **[Shortcuts range jobs](docs/RESULTS.md#shortcuts-range-jobs).** Start a range, return an identifiable job, check progress and errors, pause, cancel, resume after process loss, retrieve verified frames and contact sheets, and reveal the output. Reuse the CLI and MCP sequence contract.
- [ ] **Editor and reliability checks.** The user confirmed Preview 41. Local checks passed for folder selection, automatic job handoff, the status and contact sheet workflow, job selection, frame retrieval and Finder reveal. Test long job confirmation, Pause and Cancel in the editor, updated presets, Stop, protected destinations, a longer run across normal sleep and wake, a foreground document after background work and the minimum supported OS. Keep the restart, contention and read-only folder regressions.
- [x] **[App Shortcuts](docs/RESULTS.md#siri-and-app-shortcuts).** Preview 42 adds a saved Draft preview and a read-only progress reply, each with separate permission. Check the keyboard workflow, immutable scene, replacement, removal, ambiguous jobs and exact CLI and MCP output. Keep expensive batches and lossy conversions out of voice actions.
- [x] **Preview 42 follow-up.** The tester confirmed the saved favourite, voice preview, render progress and opt-out checks. VoiceOver, locked-device enforcement and upgrade behaviour still need device tests.
- [x] **[Render Jobs](docs/RESULTS.md#render-jobs-and-workflows).** Preview 43 adds durable job controls, Pause and Quit, optional local notifications, a [downloadable workflow](fixtures/Drift-Review.json), the Run Mote Workflow action and CLI and MCP replay. Exercise a 48-frame range after a missing source, process suspension and worker loss.
- [ ] **Additional field tests.** Verify notification revocation, the cost prompt in Shortcuts and real sleep and wake. Check existing jobs on upgrade and explain build mismatches before offering a new job.
- [ ] **Release checks.** Keep the illustrated setup, keyboard shortcuts, notifications and downloadable workflow in sync with the shipped app. Exercise installed and upgraded signed builds, user-disabled actions, offline use and the 8 GiB Air. Keep automation optional and avoid machine-wide handler changes.

## Usability and documentation by milestone

- [x] **Preview 43 follow-up.** The tester reported all requested checks passed. Keep physical sleep and wake, permission revocation and upgraded jobs separate from this report.
- [x] **[Workspace housekeeping](docs/RESULTS.md#workspace-housekeeping).** Preview 44 adds recent scenes, smaller resizable windows, topic help, feedback and local diagnostic copies, nested outline groups, filter and sort, find and replace and undoable bulk changes. Keep names independent of shot IDs and array order. Retain CLI and MCP validation, raw replay and same-name material tests.
- [ ] **Workspace follow-ups.** Check long translated labels, keyboard navigation with VoiceOver, multiple monitors and more than 100,000 instances. Consider drag-to-group and saved searches after artist feedback.

- [x] **Standalone stills.** Save, apply, replace, import and export portable render presets. Expose saving in the Render menu and by shortcut. Show filter radius and seed mode. Retain optional resolution, validation and one-step undo.
- [x] **Illustrated walkthroughs.** Lead with the three [full-resolution gallery renders](docs/RESULTS.md#window-and-large-frames) in the README and both guides. Recapture real controls with those scenes and retain specialised fixtures for features they cannot show.
- [x] **Standalone help.** Provide a searchable online guide and an illustrated PDF with direct topic links. Keep Help available in a clean source build. Include the offline file in packaged previews.
- [x] **Agent and host setup.** Ship two [source-only MCP bundles](docs/USER_GUIDE.md#install-an-mcp-bundle), four retrievable prompts and code to print JSON, TOML and CLI registration commands. Document local and URL-only clients, the Blender adapter and exchange routes for Maya, Houdini and 3ds Max.
- [ ] **Proposed plug-in guides.** For each host, distinguish file exchange, a temporary developer session and an installable plug-in. Draft prerequisites and test steps early. Publish illustrated installation steps in the web and PDF guides once verified on a clean supported host. Record OS, host and plug-in versions, licence requirements, installation, activation, renderer selection, a first frame and a short sequence. Check filenames, passes and colour, then cover troubleshooting, upgrade, disable and removal.
- [x] **Release documentation.** Track the PDF and bundle archives alongside the source. Check for stale files on test and during private packaging. Keep [verified capabilities](docs/RESULTS.md#agent-and-host-guide) distinct from client configuration recipes.
- [ ] **Every user-facing milestone.** Update [the guide](docs/USER_GUIDE.md), recapture affected workflows, check PDF links, refresh website search and compare the shipped file with the source. Verify desktop, laptop and phone layouts and keyboard-only use.
- [x] **Glass inspection.** Surface the eye medium and selected boundary in the Mac inspector after a render. Diagnose unsupported nesting through the air fallback message and `interior_stats` in CLI and MCP. Reject ambiguous glass pairs inside the supported subset.
- [x] **Fog inspector.** Add or remove fog, set the box centre and size, inspect camera placement, edit extinction, albedo and anisotropy and undo the changes.
- [x] **[Render Region](docs/INTERFACES.md#render-region).** Match Final, 1×/2×/4× overrides, samples, adaptive threshold, reversible selection, contextual preview, actual pixels and independent export. CPU, Metal, CLI and MCP [tests and measurements](docs/RESULTS.md#render-region).
- [x] **[Region check on the M2 Air](docs/RESULTS.md#macbook-air-region-check).** Recorded the first Solstice timings for the full frame, Match Final and Custom. The tester confirmed the workflow.
- [ ] **Region follow-up.** Capture exact bounds, a repeat run and peak memory on the 8 GiB Air. Add guard pixels and whole-frame comparisons before spatial filtering, then investigate range rendering and host borders.
- [ ] **Interiors and volumes.** Highlight problematic pairs and show live preflight when moving the camera. Define priority for non-convex shells.
- [ ] **Look development.** Add opt-in workspace profiles for layout, display and live updates, plus preset comparison, duplication and explicit per-project defaults. Keep portable render recipes independent of machine paths. Add missing-texture relink and recovery of unsaved work.
- [x] **[Animation queue](docs/RESULTS.md#animation-queue).** Preview 36 adds estimates after warmup, folder reveal, bounded retries, gap recovery and paged contact sheets for a single range. The app, CLI and MCP share frame verification.
- [x] **[Image sequence export](docs/RESULTS.md#image-sequence-export).** Preview 37 verifies saved ranges, previews filenames, preserves frame numbers or renumbers consecutively and publishes one new folder. PNG, linear float TIFF, raw RGBA and existing EXRs share app, CLI and MCP controls.
- [x] **[Direct animation export](docs/RESULTS.md#direct-animation-export).** Preview 38 opens the current shot’s range, format and filenames before asking for a destination. Saved frames are an explicit alternative.
- [ ] **Usability.** Add low-memory guidance on the 8 GiB Air, copyable diagnostics and accessible shortcuts.
- [x] **[Movie delivery](docs/RESULTS.md#movie-export).** Preview 39 renders a shot or reuses verified frames. H.264 MP4 and ProRes 422 or 4444 MOV share exact playback timing, CLI and MCP controls. SDR preview only.
- [x] **[Blender animation output](docs/RESULTS.md#blender-animation-output).** Enable native output controls, preview resolved names, reuse Metal within a render, compare stepped 32-bit EXR and pass channels, test colour, video, cancellation and missing frames. Expose a path-free settings summary to CLI and MCP.
- [ ] **Other hosts.** Qualify output ownership independently in each licensed host. Blender follow-ups include host shutter samples, a general animated snapshot bridge and validating additional compositing and video workflows.
- [ ] **Release.** Exercise installation and removal in bundle-capable clients. Test the offline PDF on a disconnected Mac. Version both guide editions with each app release, verify external links and include a short guide to changes with updates.

## Next handover

- [x] Preview 34 user checks passed for live scrubbing, the settled frame, **File → Export** and full-shot Alembic import. The [repository policy](CONTRIBUTING.md) welcomes issues. Maintainers handle fixes directly. Keep the [first release and announcement](#first-public-mac-release) separate from development previews.

- [x] **[Portable OpenUSD and import time](docs/RESULTS.md#portable-openusd-and-import-time).** Preview 19 adds a relocatable reader, layered USD fixtures and a persistent session timing report. The 8 GiB Air passed all four Preview 19 checks.
- [x] **[Static USD scene export](docs/RESULTS.md#static-usd-scene-export).** Preview 20 adds USDA and USDC in the app, CLI and MCP for a [defined subset](docs/USD.md#static-scene-export).
- [x] **[Finder registration and Print export](docs/RESULTS.md#finder-registration-and-print-export).** Preview 21 keeps native document support through packaging, identifies the running build and explains when PNG conversion needs approval.
- [x] **[Alembic SDK qualification](docs/RESULTS.md#alembic-sdk-check).** Pinned a local static build and verified a three-sample Ogawa fixture independently of Blender at read time.
- [x] **[Native Alembic pose import](docs/RESULTS.md#native-alembic-pose-import).** Select a time in the app, CLI and MCP, including the Scene launcher. Exercise the isolated Ogawa reader and frozen replay with Blender disabled. Ship notices with the helper.
- [x] **[Stream Wavefront OBJ](docs/RESULTS.md#streaming-wavefront-obj).** Preserve corner indices and material groups in compressed snapshots. Check native import, saved and frozen replay and the optional Blender route.
- [x] **[Native PLY and STL](docs/RESULTS.md#native-ply-and-stl).** Load polygon meshes directly. Check physical size, winding, normals and replay using Spiral in two unit systems. Label Width X, Height Y and Depth Z in the model sheet. Expose dimensions and options to agents.
- [ ] **Geometry follow-ups.** Qualify vertex colours with interpolation and colour management, point clouds with explicit radius and scan attributes, per-face UVs and large mesh memory. Keep nonstandard STL metadata visible as an omission until a convention can be selected and tested.
- [x] **[Native Alembic motion](docs/RESULTS.md#alembic-motion-and-live-scrubbing).** Preview 34 includes full-shot import, sample-time conversion, velocity diagnostics, fixed framing, live scrubbing and CLI/MCP replay.
- [ ] **Cache follow-ups.** Support visibility tracks and larger caches. Extend the four-pose shutter control to complex caches before considering velocity-based reconstruction. Quantify hierarchy interpolation error and bound rotating extents between keys.

- [x] [Staggered velocity](docs/RESULTS.md#staggered-velocity-and-flame-masks). Preview 52 reads the class per sample or accepts a manual layout. Verify the moving slab, reflections, reduction, shutter and MCP.
- [x] [Flame masks](docs/INTERFACES.md#openvdb-sequences). Preview 52 multiplies the thermal source by a separate scalar field. Beacon exercises a five-key shot. The importer still uses smoke density to filter the sources.

- [x] [Immersed solid references](docs/RESULTS.md#immersed-solid-references). Test dense and sparse fog coincident with two nested surfaces, clipping into the inner solid and repeated internal trips. Keep the immersed reference independent of the renderer.

- [x] [Global fog and glass](docs/RESULTS.md#global-fog-and-glass). Align primary flight and glass origins at the camera clip. Check finite lights, pupil sampling and single scattering against separate references. Preserve atmospheric controls and ship the [Atmosphere study](fixtures/atmosphere.py) with Preview 53.
- [x] [OpenVDB sequence memory](docs/RESULTS.md#openvdb-sequence-memory). Delay auxiliary tree reads until each sample is converted. Preserve the 524,288-cell cap, late failure, immutable revisions and dense transfer control.

- [x] [Fire colour ramps](docs/INTERFACES.md#fire-colour-ramps) · Preview 54 adds a shared Kelvin response with 2–16 linear RGB stops. Keep the [two-colour transport test](docs/RESULTS.md#mixing-two-fire-colours), the Ember window replay and editable and baked cache checks.

- [x] [Independent thermal emission](docs/INTERFACES.md#independent-thermal-emission) · Preview 55 adds the [Aurora study](fixtures/aurora.py). Retain the [analytic limit and sparse checks](docs/RESULTS.md#independent-thermal-emission), both layer orders, co-moving light, baked replay and the Mac, CLI and MCP comparisons.

- [x] [OpenVDB light](docs/INTERFACES.md#openvdb-light) · Preview 56 preserves masked and moving light outside smoke. Keep [Halo, Glide and Corona](docs/RESULTS.md#openvdb-light), the original density-weighted films and the mixed-velocity diagnostic.

- [x] [Convex fog](docs/INTERFACES.md#convex-fog) · Preview 57 adds Wedge, Pyramid and a mirrored custom mesh of up to 64 triangles. Keep the [clipped camera, glass, finite shadow, grazing and matched box tests](docs/RESULTS.md#convex-fog). The [guide chapter](docs/USER_GUIDE.md#shape-mist-with-a-wedge) is in the local PDF and searchable source. The first source release starts with this edition.

- [x] [Two fog regions](docs/INTERFACES.md#two-fog-regions) · Preview 58 supports separated homogeneous boxes and convex meshes, independent RGB controls and the [split and swap workflow](docs/USER_GUIDE.md#split-fog-into-two-regions). Preserve [the two-way transport checks](docs/RESULTS.md#two-fog-regions) and reject touching or overlapping volumes by default.

- [x] [Overlapping fog](docs/RESULTS.md#overlapping-fog) · Preview 59 adds two uniform regions with additive RGB transport, distinct phase functions, explicit priority and clear cutouts. Keep [the controls](docs/USER_GUIDE.md#mix-overlapping-fog), CLI, MCP and glass tests together.

- [x] [Grid overlap reference](docs/RESULTS.md#grid-overlap-reference) · Compared a clipped column integral with single grids and the uniform limit. Keep this separate from rendering two different fields.

- [x] [Layered grid fog](docs/RESULTS.md#layered-grid-fog) · Preview 60 renders a static grid and a uniform box or convex region. Keep the [Sunbreak guide](docs/USER_GUIDE.md#layer-fog-over-wisps), original column reference, two-lobe scattering, dense and sparse swap checks and [traversal budget](docs/DESIGN.md#layered-grid-fog).

- [x] [Animated layered fog](docs/RESULTS.md#animated-layered-fog) · Preview 61 evaluates density keys and signed wind at each shutter sample. Keep both pose paths, priority, empty poses, frozen revisions and range resume under test.
- [x] [Heat through haze](docs/INTERFACES.md#animated-layered-fog) · Integrate ordered emission in shared and grid-only segments, including independent light outside smoke.
- [x] [Layered OpenVDB](docs/MAC.md#animated-layered-fog-check) · Add a bank to Cinder and Beacon, swap at a subframe, preserve heat and velocity, protect the track and undo.

- [x] [Two-grid reference](docs/RESULTS.md#two-grid-reference) · Verify ordered integrals, an incremental traversal and the 381-interval upper bound. Keep the single-grid equivalent distinct from live two-grid rendering.

- [x] [Two static grids](docs/RESULTS.md#two-static-grids) · Preview 62 supports two independent boxes with ordered emission, sparse storage, shadow rays, scattering and priority. Preserve the 381-interval renders, frozen MCP replay and [Sunbreak swap](docs/MAC.md#two-static-grids-check).

- [x] [Two-lobe sampling](docs/RESULTS.md#sampling-two-scattering-lobes) · Evaluate the full directional mixture at a shared grid collision. Keep the fixed-collision integral, grey control, measured noise, broad sun and sky checks.
- [x] [Two moving grids reference](docs/RESULTS.md#two-moving-grids-reference) · Compare externally baked paired frames with analytic emission and transmission under opposite outflow. Keep shutter integration in linear light.

- [x] [Two moving grids](docs/RESULTS.md#two-moving-grids) · Preview 63 gives each grid independent motion, heat and keys on one shutter. Keep one fixed field, opposite winds, the shared memory limit, both pose paths, exact swaps, range resume and MCP replay under test.

- [x] [Focused light references](docs/RESULTS.md#finite-receiver-flux) · Check direct flux, smooth dielectric reflection and a parallel slab. Compare [ball lens concentration and photon radius](docs/RESULTS.md#ball-lens-and-photon-radius) to an independent axial integral. These are validation tools.

- [x] [Focused light sampling](docs/RESULTS.md#focused-light-on-metal) · Check a static lossless mirror for energy conservation. Move a square source across a ball lens to compare paths with two transmissions. The guide with per-cell sequences led the ball test. Retain progressive merging as the finite-radius comparison. Both remain research tools.

- [x] [Glass and liquid beams](docs/RESULTS.md#glass-and-liquid-beams) · Phase 2 begins with a sealed glass cell. Verify the path lengths through both materials, incident and reflected energy near three critical angles, inside cameras and oblique views. Correct the grazing distance to a finite light.

- [x] [One rough boundary](docs/RESULTS.md#rough-glass-and-camera-visibility) · Compare split transmitted and reflected power against an independent slope integral. Check both sides of the smooth critical angle and remove a Metal light leak through triangulated faces.

- [x] [Frosted slab](docs/RESULTS.md#rough-slab) · Verify repeated reflection inside a rough solid, escape, colour absorption and convergence with event depth. Compare two sky sampling strategies and independent angular transport.

- [x] [Multiple scattering on rough glass](docs/RESULTS.md#multiple-scattering-on-rough-glass) · Preview 64 adds an optional Smith walk at one boundary with air. Check the two exit lobes, reversed source and view directions, a balanced sky, polished replay and the cost on Alpenglow. Expose it in the app, CLI and MCP.

- [x] [Rough nested glass](docs/RESULTS.md#rough-nested-glass) · Preview 65 adds Nested scattering to closed dielectric solids. Compare relative indices, matched absorption, point-light reciprocity, split transmission and grazing paths against independent controls. Exercise the app, CLI and MCP.

- [x] [Open vessel controls](docs/RESULTS.md#air-gaps-and-wet-walls) · Measure the air-gap error against the glass to liquid target. Carry narrow-beam coverage checks through polished boundaries and preserve actual openings.

- [x] [Open glass vessels](docs/RESULTS.md#open-glass-vessels) · Preview 66 adds Sounding. One generated rectangular vessel shares a single boundary between polished glass and liquid. Check the rim, split pupils, clipped origins, waterline coverage and physical path length on CPU and Metal. Edit the same five fields from the app, CLI scene and MCP.

- [x] [Moving water reference](docs/RESULTS.md#travelling-wave-reference) · Compare a prescribed wave on animated meshes to independent reflection, transmission, shutter and distance calculations.

- [x] [Moving water](docs/RESULTS.md#moving-water) · Preview 67 adds a looping lake in Breeze. Check vertex heights and normals, signed travel, subframes, motion vectors, shutter, frozen poses, saved edits and a 96-frame movie. Measure the gap between triangles and continuous first crossings at grazing angles.

- [x] [Grazing wave contacts](docs/RESULTS.md#grazing-wave-contacts) · Resolve the six ambiguous lake rays, test stationary contacts on single harmonics and bound retries. Compare CPU and Metal with independent references for clipping, submerged starts, reflected and finite shadow paths. Measure temporal error and shutter sampling over the loop. The continuous surface remains experimental.

**Next standalone milestone** · Test a finite lake patch alongside the existing mesh. Resolve the closest hit at edges and where the boat or shore occludes the water. Check secondary origins and multi-component tangencies. Compare a compact list of difficult rays with the [single Metal pass](docs/RESULTS.md#scheduling-and-regression-checks). Compare moving reflections in linear films, shutter aliasing and full Metal frame times against Breeze before changing the production path. Keep flat water and [Sounding](docs/INTERFACES.md#open-glass-vessels) as controls. Follow with [focused-light integration](docs/SHOTS.md#5-participating-media-glass-and-caustics). Retain the existing path tracer as a control and reject duplicate transport.

Use the [shot plan](docs/SHOTS.md) in parallel with the engineering items below. The initial native frame, shutter, point, host transfer and [fixed-topology cloth](docs/RESULTS.md#deforming-cloth) paths are in place. The [Air retest](docs/RESULTS.md#private-preview-6) confirmed the Finder drop fix. Keep the desktop pasteboard test. Keep signing details and generated scenes out of Git. The [fibre model](docs/DESIGN.md#fibre-scattering) is in place. Preserve Reeds identity, [transmission through joints and Free view history](docs/RESULTS.md#reeds-joint-shading), Quill root textures, Plume joint IDs and the Tresses convergence comparison. Keep the pinned cloth and particle references. Preserve the sphere, convex mesh, off-axis refraction and [Solstice](docs/RESULTS.md#local-fog-and-glass) controls. Keep the [Render Region](docs/DESIGN.md#render-region) crop comparisons exact. Preserve the [first Air region results](docs/RESULTS.md#macbook-air-region-check) and compare like-for-like resolution and samples in future runs. Preserve the [RGB slab, shadow and scattering references](docs/RESULTS.md#rgb-fog), including cameras in the box and in glass. For [heterogeneous media](docs/SHOTS.md#5-participating-media-glass-and-caustics), keep the [dense reference](docs/DESIGN.md#density-grids) and the independent integral and inverse-flight tests. Keep [sparse tile](docs/RESULTS.md#sparse-fog) comparisons against identical dense fields, including scattered occupancy and oblique views. Preserve exact empty and uniform limits, shadow attenuation, RGB emission and cropped frames. Measure bytes, render time and error as occupancy varies. Recheck the [reader dependency pins](docs/DEPENDENCIES.md#openvdb-reader) when updating OpenVDB. Retain the global fog and glass guard and establish explicit overlap rules before generalising containment. Use `python3 tests/interfaces.py --hits --stress` in the portable build when changing Metal path specialisations. Carry new controls through CPU, Metal, app, CLI and MCP. Follow with velocity grids, focused-light transport and compositing. See the [remaining capability gaps](docs/FEATURES.md#mote-evidence-for-these-workflows).

Use the [material and texture comparison](docs/RESULTS.md#source-images-and-principled-materials) to investigate high energy samples, missing normal maps, transformed UVs, material groups and selected lighting differences. Keep Mapped as the default. Extend display views and colour-only denoising with guides and compare detail retention over several seeds. Reduce first-view setup and memory in Explore. Preserve the [camera-only restart tests](docs/RESULTS.md#camera-only-restarts), including the forced rebuild for adaptive geometry. Measure texture and geometry memory across import, final film and Explore. Keep the [format matrix](docs/INTERFACES.md#blender-scene-import), native readers and [render set replay](docs/RESULTS.md#render-presets-and-material-editing) intact. Keep all downloaded geometry, maps, conversions and private renders outside public commits.

1. Review [measurements and commands](docs/RESULTS.md). Continue [adaptive geometry](docs/RESULTS.md#adaptive-tessellation) with temporal stability, cached setup and residual normal detail. Use the continuous depth and oblique linear RGB controls together. Keep UV seams watertight and measure displacement setup separately from tracing. Preserve the shared-vertex tie case and distinguish geometric normals from shading normals. Preserve M0, M1 traversal, M2 transport and M3 plugin tests separately. No changes to the original error limits.
2. For Solaris, confirm whether SideFX issues the [Developer licence defined in Appendix A](docs/USD.md#local-compile-and-link-check-only) for a project like Mote. Check competitive-use restrictions, SDK terms and exact ABI. Do not assume Indie supports an unlisted third-party renderer. Start with a separately built local package using only SideFX libraries. For Maya, pin the installation, seat, devkit and bridge versions. Require actual Metal frames and logs from each host before changing status.
3. Preserve [CLI, MCP and Blender workflows](docs/INTERFACES.md). Run the background and UI Blender tests independently. Keep upstream USD libraries outside the host. Compare linear frames and require actual GPU work in logs. Use [the MCP quality run](docs/RESULTS.md#studio-convergence-over-mcp) for full-frame and crop errors with command timing.
4. Extend [surface and texture work](docs/PARITY.md#suggested-build-order) to normal-map derivatives, filtering across discontinuities and unsupported UV operations, colour transforms, remaining MaterialX signatures, environment filtering and adaptive error calibration. Preserve the [layered regression](docs/MATERIALS.md) and the larger-frame repeat check. Preserve [Metal repeatability tests](docs/RESULTS.md#metal-sampling-repeatability) across all cached variants. The cause of intermittent incomplete batches and incorrect colour on earlier builds is unconfirmed. Keep the measured kernel and check both counts and raw RGB. Recheck both opaque endpoints and [the two duplicate graph inputs](docs/RESULTS.md#material-graph-inspection-and-channel-controls) before any OpenPBR material claim. Preserve the analytic filter, mirror and grazing tests and measure shading energy loss. Keep stress tests for nested dielectrics, error versus time, asynchronous film publication, per-prim dirty updates and stable host IDs in scope. Keep geometric snapshot IDs distinct from picking and Cryptomatte. Keep spectral and heterogeneous media work behind independent reference tests.

See [design and gates](docs/DESIGN.md) and [feature comparison](docs/FEATURES.md).
