# Mote roadmap

Updated 2026-12-26. Milestones describe tested subsets. Use the [production backlog](docs/PARITY.md) for the combined feature target, outstanding controls and quality tests. No parity or release forecast.

## Standalone import order

Make Blender a requirement for opening `.blend` files only. Keep each existing conversion route available until its replacement passes CLI, MCP, app, private package, missing-resource, camera, material and render replay checks with Blender absent. Optional finishing is a separate feature.

1. [Implemented native static FBX](docs/RESULTS.md#native-fbx-import), including binary and ASCII, source cameras, shared geometry and daylight inspection.
2. [Portable OpenUSD reader](docs/USD.md#portable-stage-reader) for USD, USDA and USDC. The 8 GiB Air passed the composed stage check. Retain Blender as an explicit alternative for unsupported stages.
3. Native Alembic geometry caches, including time selection and motion samples.
4. Native PLY and STL, then lift the large OBJ fallback with a bounded streaming reader.
5. Native USDZ with contained package resolution, size limits and no extraction outside the package.

## Scene export and interchange

Use each native reader as a round-trip check and keep the import order above. Save Scene remains the editable Mote master. Export Scene writes a separate interchange copy, distinct from image export.

1. **[Static USD](docs/USD.md#static-scene-export)** · Preview 20 exports an evaluated frame as USDA or USDC. [Tests](docs/RESULTS.md#static-usd-scene-export) cover the loss report, relative maps, mirrored placements, a second reader, raw Metal replay and retrieval via MCP. Air testing confirmed both encodings and the curve rejection. Repeat the mapped Print check with Preview 21. Extend independent reader comparisons to camera and light units, textured materials and large shared meshes before expanding coverage.
2. **Common DCC and web formats.** GLB then glTF for PBR delivery, OBJ with MTL for simple meshes. Offer PLY and STL for geometry once their readers land. Make scale, triangulation, normals and texture copying explicit. No implicit baking of procedural shading.
3. **Motion and packaging.** After native Alembic import, test USD time samples and Alembic caches at endpoints and subframes. Add self-contained USDZ after package containment and dependency checks. Revisit FBX writing only with a verified writer licence and independent fidelity tests. No native host project writers planned.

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
- [x] M4 · Local MCP server. [Sixteen base tools plus optional native models, Blender scene conversion, finishing and MaterialX](docs/INTERFACES.md#mcp), shared CLI schema, render and sequence settings, snapshot inspection, [paged export](docs/INTERFACES.md#saving-a-revision) and validated private revisions, progress, cancellation, errors and [byte-identical CLI output](docs/RESULTS.md#adaptive-sampling-and-statistics). Other MCP clients and packaging remain to verify.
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
- [ ] Test overlapping media, general interiors, sparse grids and velocity. Keep the global fog and glass guard. Test a separate bounded caustics estimator for focused light.
- [ ] Compare temporal errors, artist controls, compositing and memory at matched quality. Keep each vendor, hardware configuration and engine mode separate.

## Standalone macOS app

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

### Acceptance checks

- [x] Open [Studio](fixtures/studio.mote) through macOS document services. Match the [Metal CLI baseline](docs/RESULTS.md#standalone-app-progress-baseline) in the native app. Cancel mid-render, supersede an active job with a camera edit, restart and reopen a saved scene. Verify [linear CLI and MCP replay](docs/RESULTS.md#native-macos-workspace) with matching settings.
- [x] Exercise 3DS with [Fold](fixtures/fold.py), broken data, missing textures and the larger [Knot](fixtures/knot.py). Compare Fold with a hand-built native reference. Log conversion, visible preview, final rendering, memory and matching CLI and MCP outputs.
- [x] Compare [original OBJ, glTF and GLB fixtures](fixtures/interchange.py) with a hand-built scene, independent exports and the app, CLI and MCP films.
- [x] [Measure first and repeated Metal setup](docs/RESULTS.md#metal-startup-timings) separately from shading in the Mac app, CLI and MCP. Preserve byte-identical Studio output across fresh processes and cache hits.
- [x] [Repeat Studio after relaunch on the 8 GiB Air](docs/RESULTS.md#macbook-air-repeat-launches). Record Atelier completion separately from the instrumented Studio checks.
- [x] [Notarise the private motion preview](docs/RESULTS.md#private-motion-archive), verify the stapled app after extraction and replay the packaged Meridian and Silk scenes on the development Mac.
- [x] [Deliver private previews through Taildrop](docs/MAC.md#private-preview-delivery) using a checkout-local device pairing. Keep the recipient separate from the public update feed.
- [x] [Test the motion preview on the 8 GiB M2 Air](docs/RESULTS.md#macbook-air-motion-check). Meridian Motion took 4.64 s and 4.48 s. The tester reported success for range controls, Silk and Particles.
- [x] [Air Finder retest](docs/RESULTS.md#private-preview-6). The tester confirmed the fix for dropping Meridian Motion onto Particles.
- [ ] Measure [Plume](docs/INTERFACES.md#tapered-strands) at 640 × 400 and 32 spp on the 8 GiB Air. Check the width edit and undo. Preview 8 was confirmed working. Separate timings and ID observations were not supplied.
- [x] [Preview 9 Air report](docs/RESULTS.md#air-reeds-retest). Tresses took 10.99 s and 9.60 s, then 8.74 s after the Amber edit. Reproduced missing Undo in Free view and discontinuities at Reeds bends. Added scene history routing, labelled controls and [joint shading checks](docs/RESULTS.md#reeds-joint-shading).
- [x] [Explore history](docs/RESULTS.md#explore-history). Preview 10 on the Air exposed a disabled Undo after orbiting an unedited scene. Keep view changes separate from scene history and restore exact poses. Keep the view controls accessible with the inspector hidden.
- [x] The Air tester confirmed [preview 11](docs/RESULTS.md#private-preview-11) worked. No separate input timings or joint measurements were supplied.
- [x] [Batch Metal mesh builds and reuse unchanged meshes](docs/RESULTS.md#metal-mesh-builds) when moving objects or changing visibility. Verify fresh versus cached colour and picking.
- [x] Compare [all four presets on Atelier](docs/RESULTS.md#atelier-render-presets) at 960 × 600. Measure pilot cost, total render time, raw replay and error against an independent seed.
- [ ] Measure error near glass and on the surrounding floor at equal render time. Compare adaptive allocation to fixed budgets across multiple seeds before changing defaults.
- [ ] Verify the new mesh path on the Air. Check PNG export, smaller laptop layouts, external displays and dense lists of missing assets. Repeat the reference and replay checks for each additional format.

## Product direction

Target the union of Redshift and RenderMan workflows, including their quality and configurability. Seek measurable improvements in error per unit of render time, interactive latency and automation on native Apple Silicon. Record matched tasks and trade-offs independently for each engine and host. Recheck the [competitive matrix](docs/FEATURES.md) as each feature lands. [MoteRenderer](https://github.com/lucasjbyoung/MoteRenderer) is the public development repository. The project website at moterenderer.com and community launch are future work. Name clearance, packaging, third-party notices and binary distribution remain open.

### Scope for a first Mac beta

Target a dependable static still-image workflow. Judge it on three tasks.

1. **Open a furnished interior.** Preserve the authored camera, smooth normals, texture placement, glazing and supported source lighting. Identify missing assets and unsupported nodes by name. Compare with an independently authored reference under matched lighting. Record any manual repair.
2. **Make and replay an edit.** Change a material, move the camera and render again. Measure first useful pixel, edit latency, peak memory and error at equal time. Save the scene and preset, reopen them and reproduce the linear image through CLI and MCP.
3. **Deliver the app.** Exercise the [release and update checks](#mac-releases-and-updates) on a clean Mac. Verify the [current build matrix](docs/MAC.md) and publish the supported import, output and hardware matrix with known omissions. Keep the broader [production targets](docs/PARITY.md#what-remains) tracked separately.

## Usability and documentation by milestone

- [x] **Standalone stills.** Save, apply, replace, import and export portable render presets. Expose saving in the Render menu and by shortcut. Show filter radius and seed mode. Retain optional resolution, validation and one-step undo.
- [x] **Standalone help.** Provide a searchable online guide and an illustrated PDF with direct topic links. Keep Help available in a clean source build. Include the offline file in packaged previews.
- [x] **Agent and host setup.** Ship two [source-only MCP bundles](docs/USER_GUIDE.md#install-an-mcp-bundle), four retrievable prompts and code to print JSON, TOML and CLI registration commands. Document local and URL-only clients, the Blender adapter and exchange routes for Maya, Houdini and 3ds Max.
- [x] **Release documentation.** Track the PDF and bundle archives alongside the source. Check for stale files on test and during private packaging. Keep [verified capabilities](docs/RESULTS.md#agent-and-host-guide) distinct from client configuration recipes.
- [ ] **Every user-facing milestone.** Update [the guide](docs/USER_GUIDE.md), recapture affected workflows, check PDF links, refresh website search and compare the shipped file with the source. Verify desktop, laptop and phone layouts and keyboard-only use.
- [x] **Glass inspection.** Surface the eye medium and selected boundary in the Mac inspector after a render. Diagnose unsupported nesting through the air fallback message and `interior_stats` in CLI and MCP. Reject ambiguous glass pairs inside the supported subset.
- [x] **Fog inspector.** Add or remove fog, set the box centre and size, inspect camera placement, edit extinction, albedo and anisotropy and undo the changes.
- [x] **[Render Region](docs/INTERFACES.md#render-region).** Match Final, 1×/2×/4× overrides, samples, adaptive threshold, reversible selection, contextual preview, actual pixels and independent export. CPU, Metal, CLI and MCP [tests and measurements](docs/RESULTS.md#render-region).
- [x] **[Region check on the M2 Air](docs/RESULTS.md#macbook-air-region-check).** Recorded the first Solstice timings for the full frame, Match Final and Custom. The tester confirmed the workflow.
- [ ] **Region follow-up.** Capture exact bounds, a repeat run and peak memory on the 8 GiB Air. Add guard pixels and whole-frame comparisons before spatial filtering, then investigate range rendering and host borders.
- [ ] **Interiors and volumes.** Highlight problematic pairs and show live preflight when moving the camera. Add overlapping volumes, non-convex shells and explicit user priorities.
- [ ] **Look development.** Add opt-in workspace profiles for layout, display and live updates, plus preset comparison, duplication and explicit per-project defaults. Keep portable render recipes independent of machine paths. Add missing-texture relink and recovery of unsaved work.
- [ ] **Animation and output.** Add queue estimates, reveal output, frame retry and a review contact sheet. Add low-memory guidance on the 8 GiB Air, copyable diagnostics and accessible shortcuts.
- [ ] **Release.** Exercise installation and removal in bundle-capable clients. Test the offline PDF on a disconnected Mac. Version both guide editions with each app release, verify external links and include a short guide to changes with updates.

## Next handover

- [x] **[Portable OpenUSD and import time](docs/RESULTS.md#portable-openusd-and-import-time).** Preview 19 adds a relocatable reader, layered USD fixtures and a persistent session timing report. The 8 GiB Air passed all four Preview 19 checks.
- [x] **[Static USD scene export](docs/RESULTS.md#static-usd-scene-export).** Preview 20 adds USDA and USDC in the app, CLI and MCP for a [defined subset](docs/USD.md#static-scene-export).
- [x] **[Finder registration and Print export](docs/RESULTS.md#finder-registration-and-print-export).** Preview 21 keeps native document support through packaging, identifies the running build and explains when PNG conversion needs approval.
- [x] **[Alembic SDK qualification](docs/RESULTS.md#alembic-sdk-check).** Pinned a local static build and verified a three-sample Ogawa fixture independently of Blender at read time.
- [ ] **Native Alembic import.** Add bounded cache translation, time selection and a Blender-independent render replay test. Check actual bundled size and notices before delivery. Keep the [GLB export plan](#scene-export-and-interchange) and motion tests above.

**Next standalone milestone** · Retest the default Finder choice and Print export on the Air and continue the [standalone import order](#standalone-import-order) with native Alembic. Keep USDZ separate. Native FBX follow-ups include alpha and cutout foliage, transparent glass, map relinking, animated deformation and lower peak memory on large inputs.

Use the [shot plan](docs/SHOTS.md) in parallel with the engineering items below. The initial native frame, shutter, point, host transfer and [fixed-topology cloth](docs/RESULTS.md#deforming-cloth) paths are in place. The [Air retest](docs/RESULTS.md#private-preview-6) confirmed the Finder drop fix. Keep the desktop pasteboard test. Keep signing details and generated scenes out of Git. The [fibre model](docs/DESIGN.md#fibre-scattering) is in place. Preserve Reeds identity, [transmission through joints and Free view history](docs/RESULTS.md#reeds-joint-shading), Quill root textures, Plume joint IDs and the Tresses convergence comparison. Keep the pinned cloth and particle references. Preserve the sphere, convex mesh, off-axis refraction and [Solstice](docs/RESULTS.md#local-fog-and-glass) controls. Keep the [Render Region](docs/DESIGN.md#render-region) crop comparisons exact. Preserve the [first Air region results](docs/RESULTS.md#macbook-air-region-check) and compare like-for-like resolution and samples in future runs. Preserve the [RGB slab, shadow and scattering references](docs/RESULTS.md#rgb-fog), including cameras in the box and in glass. For [heterogeneous media](docs/SHOTS.md#5-participating-media-glass-and-caustics), keep the [dense reference](docs/DESIGN.md#density-grids) and the independent integral and inverse-flight tests. Next compare sparse active tiles and empty-space skipping against the same field. Preserve exact empty and uniform limits, shadow attenuation, RGB emission and cropped frames. Measure bytes, render time and error as occupancy varies. Review dependencies and redistribution before an OpenVDB reader. Retain the global fog and glass guard and establish explicit overlap rules before generalising containment. Use `python3 tests/interfaces.py --hits --stress` in the portable build when changing Metal path specialisations. Carry new controls through CPU, Metal, app, CLI and MCP. Follow with field transforms, animated velocity grids, focused-light transport and compositing. See the [remaining capability gaps](docs/FEATURES.md#mote-evidence-for-these-workflows).

Use the [material and texture comparison](docs/RESULTS.md#source-images-and-principled-materials) to investigate high energy samples, missing normal maps, transformed UVs, material groups and selected lighting differences. Keep Mapped as the default. Extend display views and colour-only denoising with guides and compare detail retention over several seeds. Reduce first-view setup and memory in Explore. Preserve the [camera-only restart tests](docs/RESULTS.md#camera-only-restarts), including the forced rebuild for adaptive geometry. Measure texture and geometry memory across import, final film and Explore. Keep the [format matrix](docs/INTERFACES.md#blender-scene-import), native readers and [render set replay](docs/RESULTS.md#render-presets-and-material-editing) intact. Keep all downloaded geometry, maps, conversions and private renders outside public commits.

1. Review [measurements and commands](docs/RESULTS.md). Continue [adaptive geometry](docs/RESULTS.md#adaptive-tessellation) with temporal stability, cached setup and residual normal detail. Use the continuous depth and oblique linear RGB controls together. Keep UV seams watertight and measure displacement setup separately from tracing. Preserve the shared-vertex tie case and distinguish geometric normals from shading normals. Preserve M0, M1 traversal, M2 transport and M3 plugin tests separately. No changes to the original error limits.
2. For Solaris, confirm whether SideFX issues the [Developer licence defined in Appendix A](docs/USD.md#local-compile-and-link-check-only) for a project like Mote. Check competitive-use restrictions, SDK terms and exact ABI. Do not assume Indie supports an unlisted third-party renderer. Start with a separately built local package using only SideFX libraries. For Maya, pin the installation, seat, devkit and bridge versions. Require actual Metal frames and logs from each host before changing status.
3. Preserve [CLI, MCP and Blender workflows](docs/INTERFACES.md). Run the background and UI Blender tests independently. Keep upstream USD libraries outside the host. Compare linear frames and require actual GPU work in logs. Use [the MCP quality run](docs/RESULTS.md#studio-convergence-over-mcp) for full-frame and crop errors with command timing.
4. Extend [surface and texture work](docs/PARITY.md#suggested-build-order) to normal-map derivatives, filtering across discontinuities and unsupported UV operations, colour transforms, remaining MaterialX signatures, environment filtering and adaptive error calibration. Preserve the [layered regression](docs/MATERIALS.md) and the larger-frame repeat check. Preserve [Metal repeatability tests](docs/RESULTS.md#metal-sampling-repeatability) across all cached variants. The cause of intermittent incomplete batches and incorrect colour on earlier builds is unconfirmed. Keep the measured kernel and check both counts and raw RGB. Recheck both opaque endpoints and [the two duplicate graph inputs](docs/RESULTS.md#material-graph-inspection-and-channel-controls) before any OpenPBR material claim. Preserve the analytic filter, mirror and grazing tests and measure shading energy loss. Keep stress tests for nested dielectrics, error versus time, asynchronous film publication, per-prim dirty updates and stable host IDs in scope. Keep geometric snapshot IDs distinct from picking and Cryptomatte. Keep spectral and heterogeneous media work behind independent reference tests.

See [design and gates](docs/DESIGN.md) and [feature comparison](docs/FEATURES.md).
