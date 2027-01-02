# Standalone OpenUSD and host boundaries

For [Blender-assisted USD, USDA, USDC and USDZ import](INTERFACES.md#blender-scene-import), use `import-scene` or the Mac import preview. This route freezes evaluated meshes, cameras and preview materials using Blender’s own USD libraries. It has [separate measurements](RESULTS.md#large-scene-interchange). It provides no evidence for Hydra translation or host ABI compatibility.

## USDZ import work

[Preview 25](RESULTS.md#native-usdz-import) and current standalone readers can open a trusted, self-contained package without Blender. Choose **Open with OpenUSD**. Mote takes a static snapshot at the default time. The [translation contract](#translation-contract) still applies. Include a supported camera, lights, materials and triangulated meshes. A package prepared for Quick Look may lack the camera or lighting needed here. For the tested Blender export use one perspective camera, a rectangular area light with **Normalize** off and triangulated meshes. Recheck the exposure when changing light settings.

```sh
make build/mote-render build/mote-render-usd
python3 fixtures/mosaic.py build/tiles
build/mote-render-usd snapshot build/tiles/Mosaic.usdz >build/tiles/Mosaic.mote
build/mote-render-usd render build/tiles/Mosaic.usdz --backend metal --seed 42 --spp 32 --output build/mosaic-render
python3 tools/mote_mcp.py --scene build/tiles/Mosaic.usdz
```

The [fixture generator](../fixtures/mosaic.py) uses the headless SDK's `usdcat` and `usdzip`. The portable app requires neither tool to open a package. Keep any external Blender preview opt-in. That path has its own resolver and may read other files.

- One stored archive, up to 128 MiB. Start with a USD root layer. Include at most 512 regular entries, up to 64 USD layers, 64-byte member data alignment and matching names, offsets, sizes and checksums. No nested packages, ZIP64, compression, descriptors, encrypted entries or archive comments.
- Include every relative sublayer, reference, payload and supported asset inside the package, even for inactive choices. Use matching case and forward slashes. Clips, expression variables, URI schemes, external lookups and ambiguous names are outside this subset. A sibling texture cannot repair a broken package.
- Include opaque 8-bit RGB PNG or JPEG surface maps up to 32 MiB each and 4,194,304 decoded texels total across distinct path, role and wrap combinations. Colour, normal and roughness maps are covered. Exclude alpha cutouts, UDIM patterns, HDR and textured domes. The [reader design](DESIGN.md#packaged-usd-input) covers the trust boundary.
- Save a `.mote` to keep the evaluated scene and its decoded maps independently. Choose [USDZ export](#usdz-export) to keep the stage and its maps in one file or [loose layers](#static-scene-export) to edit the PNGs separately.

## Portable stage reader

Private Preview 19 introduced a separate arm64 reader. Preview 20 adds export in the same helper. From the checkout, use Xcode, Ninja and CMake with the [pinned archives and notices](DEPENDENCIES.md). The SDK is local to `build/sdk/portable`. The separate upstream headless SDK below supplies `usdcat` and `usdzip` **only for writing test fixtures**.

```sh
bash usd/build-portable.sh
make -j4 app-portable-usd
make test-portable-usd
python3 tests/mac_app.py --bundle build/portable/Mote.app
build/portable/Mote.app/Contents/MacOS/mote-render-usd snapshot fixtures/studio.usda >build/from-stage.mote
build/mote-render render build/from-stage.mote --output build/stage-render
python3 tools/mote_mcp.py --scene fixtures/studio.usda
```

The reader is staged by `tools/bundle_usd.py`. The private build disables OpenUSD's environment plug-in path during compilation of the plug library. This is necessary because it reads paths before the helper's main function runs. Only data for linked libraries is listed in the packaged index. The standard developer SDK and host builds keep their original search rules.

The MCP server tries `build/mote-render-usd` first, then the checkout's portable reader. Clients see a frozen `usd_snapshot` or `usdz_snapshot` and the usual inspect, edit, render and output tools. They can [export a copy](INTERFACES.md#usd-scene-export) to session storage. They cannot choose arbitrary file paths or edit source layers. Use a trusted stage with a supported camera, light and material. App and portable helper cap the regular root file at 128 MiB and the encoded scene at 256 MiB. MCP also applies its session limit. Loose USD may read much more through references. This is **not a sandbox**.

Choose **Open with OpenUSD** to evaluate the default time of USD, USDA, USDC or USDZ with the standalone translator below. Keep relative dependencies beside a loose stage or inside a package. Broken layer composition aborts the import. Direct USD does not use the model preview sheet. Click the elapsed time after rendering to see import time including process launch and snapshot decoding. Save a .mote copy to retain the translated scene without the source layers. Layer structure, variants, time samples and DCC-specific shader graphs are not preserved. The private reader excludes the optional MaterialX and EXR builds.

`make app` and `make app-usd` keep their existing destinations. The portable target stages a copy in `build/portable/Mote.app`. Use a clean checkout with `MACOSX_DEPLOYMENT_TARGET=15.0` and `HAVE_EXR=no` for the portable parent app. Rebuild the SDK cache when changing the toolchain or pins. Before distribution verify both the parent and the reader. Run `python3 tests/portable_usd.py /path/to/Mote.app` on a relocated copy. Sign libraries first, then the reader, then the parent. No shipping binaries in Git.

## Static scene export

`usd/export.mm` takes one validated Mote snapshot, evaluating animation at the specified frame or saved playhead. It writes a Y-up, metre-based stage with a default prim, reuses mesh definitions through internal references and binds UsdPreviewSurface materials per placement. Both encodings go through Sdf. A write stages the layer and its relative PNGs in a temporary sibling folder, reopens through the standalone translator, checks placement count, rectangle light count and resolution, then publishes only to a new directory. Preflight reports conversion choices. Disk, size, parsing and composition failures can still prevent a write.

- Supports indexed triangles, reflected transforms, face-varying normals and UVs, diffuse and metal, single-tile colour, roughness and tangent normal maps, rectangular lights and a constant dome. Mote ray visibility uses custom primvars. External renderers can ignore them. Imported references may expand to distinct mesh and material IDs.
- Reconstructs a perspective gate and pupil with a 50 mm lens. Carries shift, focus, clip range and RenderSettings resolution. The standalone reader honours resolution for the authored `/Mote/Render` settings path and keeps its existing 160 × 120 default for other stages. An unlimited far distance becomes 1,000,000 m. Original lens metadata, animation, shutter samples, source graph, simulation caches, render quality and edit history stay outside the export.
- Review `losses` before opting into approximations such as 8-bit texture rounding, filter changes, mask changes, omitted hidden placements or opaque glass tint. `blocked` always wins. Unsupported content includes curves, analytic primitives, layered surfaces, fog, mesh emission, displacement, refinement, HDR skies, UDIMs and non-rectangle explicit lights.
- Limits include 65,536 visible placements, 1,048,576 texture pixels total and 128 MiB each for layer text and output layer. Large shared meshes may consume considerably more memory when reopened. Save the editable master separately.

```sh
make test-cli-usd
python3 tests/usd_export.py --blender
python3 tests/usd_export.py build/portable/Mote.app/Contents/MacOS/mote-render-usd
python3 tests/mac_app.py --bundle build/portable/Mote.app --usd-export
```

The [regression](../tests/usd_export.py) also requires the headless SDK's `usdchecker`, development CLI and Metal. Only the optional `--blender` check requires Blender. [Results](RESULTS.md#static-usd-scene-export) distinguish strict pixel tests from independent geometry inspection. See [commands and MCP](INTERFACES.md#usd-scene-export).

## USDZ export

In Preview 35 or later, choose **USDZ · Package** in **File → Export → USD Scene**. Move the resulting **Scene.usdz** on its own. The app, CLI and MCP use the same material conversion, [animation restrictions](#animated-scene-export) and explicit loss approval as a loose layer. The current frame is the default. **Full shot** stores time samples. Reopening in Mote reads a static pose. Use an animation-aware viewer to play the shot.

The [OpenUSD package specification](https://openusd.org/release/spec_usdz.html) defines the layout. The [Sdf writer](https://openusd.org/release/api/class_sdf_zip_file_writer.html) stores an uncompressed, 64-byte aligned `Scene.usdc` first. The only other members are generated PNG maps with relative names. Mote applies its own [reader limits](#usdz-import-work), including 511 maps for one layer, 1,048,576 texture pixels total and 128 MiB for the complete archive. Preflight counts maps and pixels. Actual size is checked during writing, including the ZIP directory. Output stays in a temporary folder until the package alone passes normal dependency checks and translation. A failed write leaves an existing destination untouched.

Run `python3 bench/usdz.py` to compare the loose and packaged Print exports after deleting all inputs in the temporary test directory. Repeat with `--reader` and the extracted helper. The [package tests](../tests/usd_export.py) compare USDC and PNG member bytes, offsets, CRCs, moved-stage snapshots and linear renders. ZIP timestamps may vary. The [animation benchmark](../bench/usd_animation.py) evaluates samples through the separate viewer SDK. These checks cover Mote’s interchange subset. Quick Look and AR playback are untested. See the [measurements](RESULTS.md#usdz-export).

## Animated scene export

[Procedural waves](INTERFACES.md#moving-water) need sampled geometry for full-shot delivery. Export one evaluated time. Animated export refuses the clip even with other supported tracks and `--allow-lossy`.

Preview 33 adds **Full shot** for native .mote animation. Pass `--animated` to the USD helper or `animated: true` to [mote_export_scene](INTERFACES.md#usd-scene-export). The default remains one evaluated frame. The layer contains a start pose for default-time consumers and sparse numeric samples for playback. The playhead and render sequence are independent. Both USDA and USDC carry start and end time codes, frames per second, time codes per second and camera shutter offsets. The root layer also records integer `moteRateNumerator`, `moteRateDenominator` and `moteStep` values in custom layer data. Step concerns Mote frame output only. Every animation key is retained, including fractional times and keys outside the play range.

| Track | USD representation |
| --- | --- |
| Instance transform | Translation, quaternion orientation, signed scale in double precision. Named targets resolve before hidden placements are removed. Static transforms keep the matrix path. |
| Camera pose or eye | Rigid motion, gate size and offsets for pose keys. An eye track translates the fixed basis. Focus distance can change with a fixed nonzero aperture. |
| Fixed-topology mesh | Shared points and indexed face-varying normal values. The reader normalises sampled directions. No topology, UV or index animation. |
| Rectangle light | Centre and linear RGB emission. |
| Simple material | Untextured diffuse or metal base colour. |

Keep the [static restrictions](#static-scene-export). Additional blockers include a missing track set, unsupported held changes, animated masks, particle motion, animated hidden targets, varying pupil radius, animated mesh emission and a texture overriding animated tint. Loss approval never overrides a blocker. A shot may have up to 65,536 keys in total and two million sampled position and normal vectors. Layer text and final output still have separate 128 MiB limits. A dry run cannot predict every size or intermediate validation failure. Before publishing, reopen the default pose plus the first, midpoint and last numeric times through UsdImaging. Failure discards the staged directory.

```sh
make test-cli-usd
python3 tests/usd_animation.py build/portable/Mote.app/Contents/MacOS/mote-render-usd
# Optional isolated Blender 5.3.1 playback
python3 tests/usd_animation.py --blender
DYLD_LIBRARY_PATH="$PWD/build/sdk/view/lib" PYTHONPATH="$PWD/build/sdk/view/lib/python" \
  PYTHONDONTWRITEBYTECODE=1 build/sdk/viewenv/bin/python bench/usd_animation.py
```

Run the same benchmark with `--limit` for a separate 65,536-key placement test. The [benchmark](../bench/usd_animation.py) accepts `--reader` for a packaged helper and `--silk` for the optional original cloth example. It checks the composed stage with the separate Python SDK, samples each requested time into a disposable session layer, flattens that pose and compares actual Metal rendering to the native evaluator. See [measurements](RESULTS.md#animated-usd-export). The optional Blender check compares evaluated world-space vertices against Mote at keys and subframes for both encodings. These tests cover the writer. The app still imports one pose and does not reconstruct animation tracks.

## Animated transform probe

Preview 31 exports one pose. For moving placements, the [interpolation experiment](RESULTS.md#usd-transform-interpolation) found that storing only the matrices at the keys shrinks a turning mesh. Use separate double-precision translation, quaternion orientation and signed scale operations, in that order. Match `shot::Pose` by assigning a reflection to the Z scale. Keep static transforms as matrices, including any shear.

Run the [probe](../bench/usd_motion.py) with the isolated Python viewer SDK and an existing `build/mote-render`. It writes temporary stages, reopens them and checks against the native evaluator. It does not export a complete scene.

```sh
DYLD_LIBRARY_PATH="$PWD/build/sdk/view/lib" PYTHONPATH="$PWD/build/sdk/view/lib/python" \
  PYTHONDONTWRITEBYTECODE=1 build/sdk/viewenv/bin/python bench/usd_motion.py
```

Test held keys and rotations crossing 180° before generalising this result. Cameras, deformation, light tracks, visibility and particle instances need separate checks. Preserve unsupported tracks in the original document and report any omissions before export.

## Reproduce locally

Tested 2026-12-23 on the [results machine](RESULTS.md). No host SDK, host preferences or global plugin registration. From the repository root use existing CMake, Ninja and oneTBB in /opt/homebrew/opt/tbb. The optional scripts fetch pinned upstream OpenSubdiv and OpenUSD archives and verify SHA-256 before extraction. Both SDK builds and Python environments stay in ignored build/. Expect multiple GiB and several minutes of compilation. See [third-party terms](DEPENDENCIES.md). Neither SDK may be injected into Solaris or Maya.

```sh
bash usd/build-sdk.sh headless
make -j4 test-usd
make test-cli-usd
bash usd/build-sdk.sh viewer
make -j3 test-viewer
make test-record
```

**Two independent ABIs** share the OpenSubdiv build. The headless OpenUSD 26.05 C++ build disables Python and lives in build/sdk/local. The Python-enabled 26.05 build lives in build/sdk/view, using Python 3.13.12, PySide6 Essentials / shiboken6 6.10.2 and PyOpenGL 3.1.10 in build/sdk/viewenv. The latter builds upstream usdview, testusdview and usdrecord. The SDK build and consumer both preinclude the local tbb/version.h because oneTBB 2023.3.0 no longer reliably exposes TBB_INTERFACE_VERSION_MAJOR via blocked_range.h. The first Metal Hgi build selected obsolete task APIs without it. SDK sources are unmodified. Run a forced rebuild after SDK changes. The optional Make targets assume repository and SDK paths without spaces.

The plugins are separately linked under build/hdMote and build/viewPlugin with their own Metal source resources. PXR_PLUGINPATH_NAME is scoped to the process. Check the linked dylibs with `otool -L`. The headless CLI uses OpenEXR when available. When pkg-config finds OpenEXR, both upstream delegates also link the local OpenEXR libraries for dome input. Check the dynamic closure before deployment. The host compile probe predates this change.

## Translation contract

- Standalone `mote-render-usd` opens a composed stage, creates UsdImaging scene indices, flattens inherited state and converts to an immutable snapshot. It reads the stage [linear metric](https://openusd.org/release/api/group___usd_geom_linear_units__group.html) (default centimetres) and [up axis](https://openusd.org/release/api/group___usd_geom_up_axis__group.html) (Y or Z). Apply the metric to the complete instance affine transform, camera position, pupil radius, focus and rectangle centres and half edges. Keep local prototype points, camera angle, shift, f-number and radiance unchanged. For Z up rotate world vectors by (x,y,z) → (x,z,−y). Validate before and after conversion. Extreme scales may fail the existing float, area or determinant limits.
- The separate `mote-usd` regression program and live delegate still require Y up and metres. The latter consumes the terminal scene index without reading the originating USD stage. Test edits use the anonymous session layer. A trusted static stage can also be [converted for MCP at startup](INTERFACES.md#mcp). Neither SDK enables MaterialX. See [external scene readiness](PARITY.md#external-scene-tests) before evaluating third-party stages.
- One perspective camera, including horizontal and vertical aperture offsets. Match the gate aspect to the film. [UsdGeomCamera](https://openusd.org/release/api/class_usd_geom_camera.html) authors aperture and focal length in tenths of a scene unit. UsdImaging converts these to [Hydra world units](https://openusd.org/release/api/class_hd_camera.html) before translation. Divide offsets by the matching half aperture. A pass camera overrides the pose and gate using the conformed projection, including row 2 XY. In both paths fStop zero means pinhole. A positive fStop requires positive axial focusDistance. Circular pupil radius equals world focal length divided by twice fStop. Exposure stays constant. Read `clippingRange` in scene units and scale both limits in the standalone adapter. Hydra pass cameras use `GetClippingRange()`. Match [axial clipping](RESULTS.md#camera-selection-and-clipping) across beauty and geometry. Mote validates the upper distance limit of 1,000,000 both before and after unit conversion. Extra oblique clip planes, focus toggles, lens effects and shutter remain outside the tested subset.
- Up to 64 unnormalized rectangular lights emitting along local negative Z. Linear RGB times intensity and two to the exposure power. No temperature, exposure compensation or light filters.
- One optional unnormalized [UsdLuxDomeLight](https://openusd.org/release/api/class_usd_lux_dome_light.html). Constant colour or explicit latlong OpenEXR. Colour × intensity × 2^exposure. No temperature. A textured dome requires Y up and an upright orthogonal orientation. The image centre follows local +Z and the quarter-width meridian follows +X. See [map constraints](INTERFACES.md#environment-lighting). No general light filters, portal or light linking support. At least one rectangle or a dome is required.
- Triangles only, scheme none or [explicit Loop refinement](#displaced-meshes), winding corrected for left-handed topology. Static transformed vertices. [Primvars](../fixtures/primvars.usda) supports indexed or unindexed st, UVMap, texture-coordinate-role float2 arrays and float3 normals. Convert constant, uniform, vertex, varying or face-varying interpolation into corner indices. Correct left-handed face-varying order together with topology. Export the attributes on snapshot conversion. See [point instancers](#point-instancers). For open strands see [linear BasisCurves](#linear-basiscurves). No nested instances, face sets or motion. The standalone core's explicit instances have separate coverage.
- Constant displayColor or a bound [UsdPreviewSurface](https://openusd.org/release/spec_usdpreviewsurface.html). Approximate opaque dielectric diffuse color as Lambert and full metallic as Schlick conductor with alpha = max(0.02, roughness²). This is a deliberately incomplete shader mapping. Other shader inputs and color-space metadata are not generally interpreted. Treat files outside the tested subset as unsupported even if they load.
- The delegate pulls meshes, lights and materials directly from Hydra scene indices. Legacy per-prim mesh sync is absent. A synchronous render pass produces the requested outputs, flipping row order for Hydra. Stop cancels publication, Restart allows the next pass. No concurrent submissions, continuous background refinement, picking, clip-space depth, arbitrary collections or full render tag handling. The current implementation re-translates the scene per execution and reuses matching acceleration structures within a delegate.

### Linear BasisCurves

The [OpenUSD schema](https://openusd.org/release/api/class_usd_geom_basis_curves.html) defines width interpolation by topology and distinguishes round curves from oriented ribbons. The supported subset is `type = "linear"` and `wrap = "nonperiodic"`, at least two control points per strand. Provide explicit positive widths as diameters. Constant uses one value, uniform uses one per strand, vertex and varying use one per point. Hierarchy, mirrored scale and unit conversion apply through the instance. Optional uniform `int[] primvars:id` and `texCoord2f[] primvars:st` supply a distinct ID and a root UV per strand. Use one bound surface or constant display colour. See [picking and texture restrictions](INTERFACES.md#groom-import-and-picking).

```sh
build/mote-render-usd snapshot fixtures/reeds.usda > build/Reeds.mote
build/mote-render strand build/Reeds.mote --instance 2 --primitive 4
PXR_PLUGINPATH_NAME="$PWD/build/hdMote" build/mote-usd --check-reeds
```

[Reeds](../fixtures/reeds.usda) exercises a mirrored child of a translated parent. The [headless test](../usd/cli.cpp) edits widths and point counts in the session layer. The [viewer](../usd/viewer-test.py) measures the silhouette across a row, and usdrecord is compared against the direct Metal output. Unsupported inputs include ribbon normals, cyclic and cubic curves, instanced curves, indexed curve data, unrecognised primvars and tangent-space normals. A stage snapshot freezes the evaluated geometry. The standalone plugin test gives no Solaris or Maya ABI evidence.

### Preview Surface image connections

See [the generated print stage](../fixtures/print_tile.py). Feed a named [float2 primvar](https://openusd.org/release/api/class_usd_geom_primvar.html) from UsdPrimvarReader_float2.result directly into UsdUVTexture.st. All images in one material must use the same UV set. Set wrapS and wrapT explicitly to repeat or both to clamp. Use local resolved single 8-bit opaque RGB PNGs up to 16,777,216 pixels each. The snapshot exporter limits all exported images together to 1,048,576 base texels. The MCP byte limit can be tighter.

| Preview Surface input | Output | Role and conversion |
|---|---|---|
| diffuseColor | rgb | auto and sRGB decode before filtering. raw preserves numeric samples |
| roughness on fully metallic surfaces | r, g or b | raw. Square to alpha and clamp to at least 0.02 |
| normal | rgb | raw. Set RGB scale to 2 and bias to −1 for tangent normals. The alternate (2,−2,2) scale and (−1,1,−1) bias reverses green. |

Use unit scale and zero bias elsewhere. Identity texture transforms only. Unsupported graph shapes may be dropped by USD imaging before the delegate sees them. The standalone loader checks authored Shader, Material and NodeGraph links for missing targets before translation. The graph is flattened during import. No node editing, general MaterialX, arbitrary resolvers or USD UDIM pattern expansion.

### Hydra settings and outputs

Use GetRenderSettingDescriptors and SetRenderSetting. Integer `mote:spp` (1–65536), `mote:depth` (1–64) and `mote:roulette` (1–65) default to 32, 10 and 3. Unsigned `mote:seed` defaults to 42. Boolean `mote:independent` and `mote:uniformLights` default to false and select the same alternatives as [CLI sampling](INTERFACES.md#cli). For [adaptive sampling](INTERFACES.md#adaptive-sampling-and-statistics), integer `mote:noisePermille` (0–1000, default 0), `mote:minSpp` (1–65536, default 4) and `mote:pilotSpp` (4–256, default 16) use the standalone rules. Reset with descriptor defaults. Submit up to eight samples at a time. A sampling change invalidates any in-flight submission. No USD RenderSettings prim translation or live MCP connection to the delegate.

Bind any nonempty subset of the following equally sized, single-sampled render buffers. Colour and statistics alone skip geometry. Geometry alone skips path tracing. Zero is background for geometry. See [geometry semantics](INTERFACES.md#geometry-passes).

| Binding | Type | Contents |
|---|---|---|
| color | Float32Vec4 | linear RGB, opaque |
| cameraDepth | Float32 | positive axial metres |
| normal | Float32Vec3 | exterior world geometric normal |
| moteInstance, moteMaterial, motePrimitive, moteLight | Int32 | one-based snapshot IDs up to INT_MAX |
| moteSamples | Int32 | beauty sample count |
| moteLuminance, moteVariance, moteStandardError | Float32 | same moment statistics as CLI |

Do not use these IDs for Hydra picking. The [headless test](../usd/cli.cpp) maps buffers directly. Viewer and recorder tests use beauty. Multi-product host export is unverified.

## DCC gates

Houdini 22.0.508 is present under /Applications/Houdini. Read-only header and library checks found arm64, SideFX USD fork 26.05 revision aafaca05a53a6a745e38779b737156ab0afa4c32, libpxr_hd, Python 3.13, oneTBB 2022.1.0 interface 12150, MaterialX 1.39.5 and libc++. This differs from the upstream standalone library names, revision and TBB. Confirm the exact HDK compiler, deployment target and package terms before a separate build. After activation, `sesictrl print-license --summary --scrub-users` listed Apprentice. This supersedes the earlier 422 lookup. [SideFX excludes third-party rendering in Apprentice](https://www.sidefx.com/faq/question/apprentice-restrictions/). Mote rendering in Solaris and husk remains gated until a suitable licence is available. Review the [SideFX agreement](https://www.sidefx.com/download/eula/) for the specific edition before testing. No Houdini render was attempted or package installed. Maya and its matching devkit were not located. See [host acceptance criteria](DESIGN.md).

## Viewer and recorder

Run `make test-viewer` and `make test-record` separately. The latter also runs test-usd and requires OpenEXR. Use an active Mac GUI session for upstream testusdview. The Makefile scopes HOME to build/viewHome and selects the viewer lib directory for that process only. The initial test failed because the shared OpenSubdiv search path also contained headless libusd_trace. Scoping DYLD_LIBRARY_PATH to build/sdk/view/lib prevented the mix. Observed the viewer's libusd libraries from the Python-enabled build and libosdCPU from the shared OpenSubdiv build. Do not export these settings in a shell profile or copy them into a DCC.

The viewer contributes a default camera light as a distant light. The adapter excludes the synthetic light with no authored scene path under the upstream UsdImaging lights namespace. It rejects unsupported authored light types. This namespace test depends on the tested USD version. The recorder explicitly disables its camera light and color correction. The test loads the actual plugin through UsdImagingGL. Viewport screenshots include the viewer HUD and its display transform. Compare EXR pixels separately.


Headless checks render primvars.usda, lens.usda, two-lights.usda and studio.usda. Focus, aperture, transform, material and light edits are session-only. Compare both the shifted thin lens and original pinhole against usdrecord. Check the lens against a separately specified native camera in `make test-cli-usd`. The optional `build/mote-render-usd` combines the [native CLI](INTERFACES.md) with the same headless stage reader. CPU and GPU render the same translated data. Only the standalone loader applies the additional [centimetre and Z-up conversion](RESULTS.md#external-scene-preparation). Do not load either upstream ABI into Blender.

### Local compile and link check only

The [earlier 22.0.508 probe](RESULTS.md#houdini-220508-build-check) stops at the linker. The [SideFX agreement](https://www.sidefx.com/download/eula/) §3.7 excludes Apprentice from third-party rendering. [Appendix A, page 17](https://media.sidefx.com/EULA/SideFX-EULA-2021-10-13.pdf#page=17) defines a Developer License Type for creating commercial plug-ins and testing plug-ins, excluding commercial content production. I found no public offer or application in the [store](https://www.sidefx.com/buy/) or [licensing overview](https://www.sidefx.com/Support/licensing/). The [2024 forum thread](https://www.sidefx.com/forum/topic/96777/) contains member opinions only. Issuance, cost and eligibility for Mote remain unconfirmed. Clarify §4.2 on competitive use with SideFX before relying on any Houdini licence for renderer development. [Indie lists supported third-party renderers](https://www.sidefx.com/products/houdini-indie/), which does not establish eligibility for a new custom delegate. Confirm before buying a seat. Keep standalone tests on upstream USD using original fixtures. No Apprentice-authored stage or intermediate export for external rendering.

## OpenPBR networks

The two original 26.05 SDK configurations have MaterialX disabled. The optional [material build](MATERIALS.md) reads authored ND_open_pbr_surface_surfaceshader terminals directly through the Hydra scene index. For registry validation and XML layer references, build the stock usdMtlx plugin separately in each ABI. The optional script uses the existing build/sdk/OpenUSD source and local and view installs. See [provenance](DEPENDENCIES.md#optional-openpbr-and-materialx-development-tools).

```sh
bash usd/build-materialx.sh
make -j4 test-record
make test-cli-usd
make test-viewer
PXR_PLUGINPATH_NAME="$PWD/build/pbr/local" ./build/mote-render-usd snapshot fixtures/porcelain.usda > build/bowl.mote
PXR_PLUGINPATH_NAME="$PWD/build/pbr/local" python3 tools/mote_mcp.py --scene fixtures/porcelain.usda
```

Use only trusted USD inputs. The upstream resolver can load referenced files during the operator's startup import. The separate MCP XML tool treats filenames as labels. Never place these paths on a global or DCC plugin path. The build outputs are tied to the project location and ABI. Rebuild after moving the tree.

The [enamel stage](../fixtures/enamel.usda) authors a mix and a coat directly. [Porcelain](../fixtures/porcelain.usda) references an XML material with a named interface and output. The reader prefers the mtlx terminal and uses the common graph compiler. [Ink](../fixtures/ink.usda) needs the generated colour image from [print_tile.py](../fixtures/print_tile.py) beside the stage. It checks explicit srgb_tx on PNG and a named UVMap. The CLI suite also checks lin_rec709 on an EXR. Encoded PNG colours are decoded before freezing. The snapshot stores that result as linear.

Limit this path to direct supported ND nodes and explicit required operands. The standalone XML bridge supports additional standard graph expansion. USD imaging can drop metadata or connections before Mote sees them. Inputs on the USD path need explicit texture roles, matching horizontal and vertical wrap and file-backed single tiles. No general material assignment through MaterialX looks, arbitrary material layers, external asset packages, UDIM resolution from USD or live edit-back via MCP. The tests above target upstream OpenUSD only.

## Displaced meshes

[relief.usda](../fixtures/relief.usda) layers a connected scalar height and an explicit triangle Loop level over the enamel scene. The upstream translator accepts an optional `outputs:mtlx:displacement` terminal on the selected MaterialX OpenPBR network. Use `ND_displacement_float` or `ND_displacement_vector3` with output `out`, input `displacement` and optional float `scale`. Both inputs can connect to supported typed patterns. The vector form needs usable UVs. The headless delegate, viewer and recorder exercise the scalar network. A separate standalone USD test checks vector displacement on both CPU and Metal, including linear subdivision and analytic floor depth. Use Y up and metres on the layered path.

Author an integer `primvars:mote:levels` with constant interpolation. A scheme of `none` allows zero through seven linear splits. A scheme of `loop` requires one through seven steps. Mote uses its [finite triangle scheme](DESIGN.md#mesh-refinement) with smooth boundaries and linear corner attributes. Non-triangles, creases, sharp corners, holes and Catmull-Clark are unsupported. Mote does not implement arbitrary subdivision tag policies or exact OpenSubdiv evaluation. For linear adaptive refinement set constant token `primvars:mote:strategy` to `adaptive`. Optional constant settings under `primvars:mote:` include integer `min_levels` and float `target_edge_length`, `target_edge_pixels`, `target_displacement_error` and `max_displacement`. Use metres for distance values. [Mesh controls](MATERIALS.md#displacement-and-subdivision) define the combinations. Set at least one positive target. The headless and viewer tests edit the session layer, switch from Loop to adaptive linear and check actual frames. The other refinement controls are available by editing the frozen snapshot. Host selection and the USD source remain unchanged.

```sh
make test-cli-usd
make test-record
make test-viewer
build/mote-render-usd snapshot fixtures/relief.usda > build/usd-relief.mote
build/mote-render validate build/usd-relief.mote
```

Constant boolean primvars `primvars:mote:visible_camera`, `primvars:mote:visible_shadow` and `primvars:mote:visible_secondary` default to true. These [visibility controls](INTERFACES.md#ray-visibility) apply to meshes that pass the existing Hydra visibility test. Stage invisibility still removes the prim. The upstream headless test toggles camera and shadow separately and requires exact restoration. The USD CLI checks a frozen snapshot with the camera and secondary flags disabled.

The headless test changes scale and levels, compares direct and delegate frames and checks geometry outputs. The viewer measures the silhouette before, during and after a scale edit. See [recorded results](RESULTS.md#displacement-and-subdivision). No SideFX or Autodesk runtime was used.

## Point instancers

Open [Swarm](../fixtures/swarm.usda) or use `build/mote-render-usd snapshot fixtures/swarm.usda`. The [translator](../usd/translate.cpp) consumes the flattened Hydra topology for one level of direct triangle mesh prototypes. Positions are required. Optional per-point nonuniform scales, normalized quaternions, prototype-local transforms, instancer transforms, visibility and the Hydra mask are applied. The mask already reflects the stage's invisible IDs. In the fixture the central point is hidden.

Instances share mesh data and the bound prototype material. The snapshot contains explicit instances grouped by prototype, with local one-based pick IDs. An authored USD ID is **not** a pick ID. This path freezes the evaluated stage. It does not convert USD velocities, nested or native instancing, prototype hierarchies, custom point attributes or motion into a native shot. Unsupported active instancer primvars fail translation. Limit the composition to one million points and the usual instanced face budget. [Measured checks](RESULTS.md#usd-point-instancing) cover the two independent upstream ABIs.

## Points

[Beads](../fixtures/beads.usda) demonstrates three positive USD widths in stage units. Mote uses half each diameter as the local radius of a shared [analytic sphere](INTERFACES.md#analytic-shapes), then applies the full object transform. Constant, vertex and varying widths are supported. Use an explicit width array and one supported material or constant display colour. The scene index supplies positions in source order. There is no binding from authored IDs to persistent shot IDs. One million points maximum across Points prims. Unsupported attributes and missing or invalid widths fail translation. Use PointInstancer for explicit oriented mesh prototypes.
