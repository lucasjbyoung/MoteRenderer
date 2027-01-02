# M0 local run · 2026-12-23 GMT

Standalone test on arm64 Apple M5 Max, hw.memsize 137438953472 bytes (128 GiB), macOS 27.4 (26D5036g), Xcode 27.3 (27C47), Apple Clang 21.0.0. Metal reported unified memory, supportsRaytracing true and recommended working set 115448725504 bytes. This is advisory. No acceleration structures or hardware intersector used.

`make test` built Objective-C++ and compiled Metal at runtime, dispatched probe and full render, read the shared frame after command completion and exited successfully. OpenEXR headers emitted three unused-parameter warnings. One measured repeat at 320 × 200, 64 spp, seed 42 (4,096,000 primary paths) gave

| Measurement | Value |
|---|---|
| Single-thread CPU loop | 131.201 ms |
| Metal setup, probes, dispatch and readback | 48.082 ms |
| Render command GPU timestamp difference | 3.463 ms |
| CPU / GPU mean channel value | 0.14726730 / 0.14726737 |
| RGB L2 difference divided by CPU L2 | 0.00005036 (limit 0.01) |

Timings exclude encoding. Other render commands ranged down to 0.769 ms. Cache state, scheduling and warmup uncontrolled. No general speedup inference.

- GPU hit distance, miss and Smith normal-incidence probe passed. Both frames finite, nonnegative, expected background and clay/gold channel ordering, mean within 0.0005 of 0.1472673. Mean baseline measured from the initial CPU run.
- Two `./build/mote --cpu` runs gave identical PNG SHA-1 dd2c396d7d5e96b2e13f76eb582c456f9b389580. `./build/mote --metal` and the default check gave 3f45b501f573d95b58e82951ec850fb346bb1416. Local reproducibility observations only.
- Visually checked build/mote.png, with fine sampling noise in shadows. sips reported sRGB IEC61966-2.1. exrheader on build/mote.exr reported RGB half, PIZ and windows (0,0)–(319,199). No independent EXR pixel round-trip test.
- CPU and Metal compile shared math, so agreement detects execution and data-layout differences but can miss common physics mistakes. No independent high-precision oracle, host, competitive benchmark or production validation.

A separate clang++ build without MOTE_EXR or Homebrew link flags passed ./build/mote-png --check with relative L2 0.00005036 and wrote PNG only. Existing EXR files persist across PNG-only runs.

## M1 · 2026-12-23

Same system as M0. Before editing, `make -B test` gave CPU 124.468 ms, GPU command 1.318 ms, Metal incl setup 41.684 ms and relative L2 0.00005036. After changes `make -j3 test`, `./build/traversal`, `./build/mote --cpu` and `./build/mote --metal` passed. The PNG retained the red and gold spheres. All 64,000 EXR pixels matched native binary16 rounding from linear floats using an independent channel reader. Decoded peak 3.48438, maximum Metal quantization error 0.000975132. No M0 threshold changes. CPU tests cover sphere roots, axial GGX, Lambert normalization, Smith vs tangent form and integrated square solid angle (0.805432154 sr).

An observed repeat during SDK compilation gave the following. No performance comparison across workloads implied.

| Probe | Result |
|---|---|
| Two indexed meshes, three instances | AS build wall 13.770 ms, summed command timestamps 0.801 ms. Reported AS allocations 2,368 B, largest serial scratch 256 B, input buffers 340 B, device snapshot 2,097,152 B |
| Direct triangle traversal | 3 hits / 5 rays, max combined distance and barycentric error 4.22e-8, command 0.033 ms |
| Top-level instance traversal | 9 hits / 13 rays, max error 4.77e-7, command 0.038 ms. Whole probe including startup 81.870 ms |
| M0 render | CPU 156.738 ms, Metal incl setup 65.270 ms, command 1.404 ms. Shared film allocation 1,032,192 B, device snapshot 1,490,944 B, relative L2 unchanged |

The independent world-space double plane / Gram solver checks closest IDs and (t,u,v) within 1e-5 for metre-scale, non-edge rays. Includes overlapping geometry, masks, both sides, near/far clipping, rotation, shear, unequal scales and an oblique ray. Allocation sizes and device snapshots come from Metal, not process peak residency. No test of triangle edge ownership, motion or compaction.

## M2 and independent lens and medium tests · 2026-12-23

Same M5 Max and toolchain. From the root, ran `make test`, both `--cpu` and `--metal` on each of build/mote and build/mesh, and `./build/mesh --preview`, `--lens` and `--fog`. Also built the mesh executable directly without the EXR macro or Homebrew libraries, ran its --check and observed an explicit EXR skip. OpenEXR 3.5.5 headers still emit three unused-parameter warnings per including translation unit.

The room uses 2 meshes (quad and box), 7 instances, 34 instanced triangles, 5 materials, walls 4 m apart, a 3 m ceiling and a 1.44 × 1.10 m downward emitter of RGB 10. Camera at (0,1.5,5), vertical half-span 0.42 at unit distance. Gold alpha 0.18, glass alpha 0.08 and IOR 1.5. Seed 42, ten scattering events, roulette from event three. See src/fixture.h for all columns and placements.

| Fixture, 32 spp | CPU ms | Metal ms | CPU / Metal mean | Relative linear RGB L2 |
|---|---:|---:|---|---:|
| Pinhole 160 × 120 | 602.658 | 25.865 | 0.33303767 / 0.33303194 | 0.00030337 |
| Lens 80 × 60, pupil radius 0.16 m, focus 4 m | 156.132 | 19.242 | 0.33315794 / 0.33315354 | 0.00021395 |
| Fog 80 × 60, extinction 0.18/m, albedo 0.88, g 0.35, opaque second box | 192.060 | 20.750 | 0.21034826 / 0.21034574 | 0.00014080 |

Wall times cover integration and readback after setup, split 1 + 31. Pinhole time to first completed sample including setup was 20.683 ms CPU and 64.845 ms Metal. First AS wall 10.118 ms, AS 4,160 B, largest scratch 256 B, input 808 B, double film 622,592 B. GPU command timestamps 0.749 + 12.573 ms, single 32-sample repeat 5.257 ms. Polling, compilation caches and system load vary. Both backends gave identical RGB across sample partitions within each backend. A cancelled renderer retained the last complete film. A second thread also cancelled a test renderer before publication. Already submitted GPU work can run to completion.

Early glass tests failed at L2 0.03117302 with coincident floor and box bases. Depth sweeps isolated the discrepancy at the base after refraction. Both bases now clear the floor by 1 mm. Error fell to 0.00039898 before stratification. Coincident hits remain ambiguous. The 0.01 linear error bound was never relaxed. Room mean 0.33303767 ± 0.0005 is an additional fixed-seed CPU drift check, not an analytic ground truth.

| Independent test | Result |
|---|---|
| Unit furnace, normal view, alpha 0.36, 262,144 quadrature and sampled directions | Integral / sampled energy 1 / 1 Lambert, 0.8245266 / 0.8246486 conductor, 0.9831782 / 0.9826706 dielectric with radiance eta removed. PDF mass / accepted frequency 0.8852690 / 0.8854065 and 0.9871019 / 0.9865265 for GGX. Rejected samples count as zero |
| Uniform square over a 0.75 Lambert receiver | 1024² midpoint integration 0.17959239. Eight seeds × 16,384 samples mean 0.17959559. RMS error fell from 0.0016397 at 128 spp to 0.0001508. With roulette from event one, mean 0.17961546, RMS 0.0015732 to 0.0001516 |
| Other transport | Fresnel 0.04, total internal reflection, Snell direction, reciprocal slab eta factors, grazing reflection reciprocity, dyadic coverage and invalid input tests passed. 4,096 lens rays met within 2 μm on the focus plane, sampled mean squared pupil radius matched R²/2 |
| Medium | HG normalization, sampled and integrated mean cosine passed for g = −0.85, 0, 0.00001, 0.65, 0.9. Pure absorption over 2 m at 0.5/m gave 0.36743927 vs exp(−1) = 0.36787944 at 262,144 samples. Bound 0.005 is about 5.3 binomial standard deviations |

Visually inspected the pinhole, lens and fog PNGs. At 640 × 480, 256 spp the three integration + readback times were 352.205, 360.657 and 261.191 ms. First completed samples including setup took 56.578, 59.108 and 59.665 ms. EXR peak 10, 10 and 5.33984 respectively. Every RGB channel passed round-trip. Bright ceiling and refracted paths remain visibly noisy. These runs use no denoising.

```sh
clang++ -std=c++17 -O1 -ffp-contract=off -fsanitize=address,undefined -fno-omit-frame-pointer tests/transport.cpp -o build/transport-sanitized
./build/transport-sanitized
clang++ -std=c++17 -O2 -Wall -Wextra -ffp-contract=off -fobjc-arc src/mesh.mm src/renderer.mm -framework Metal -framework Foundation -framework CoreGraphics -framework ImageIO -o build/mesh-png
./build/mesh-png --check
```

The standalone CPU transport tests passed with ASan and UBSan. This does not cover the driver, Metal kernels or plugin binaries.

## M3 · independent upstream OpenUSD 26.05

[Build, versions and limits](USD.md). Apple USD tools 0.25.11 and the separate 26.05 usdchecker accepted fixtures/studio.usda. The two-triangle floor and six-triangle clay pyramid use a nested transform, constant displayColor, a bound UsdPreviewSurface and an unnormalized 2 × 1.5 m rectangle. Width 160, height 120, 32 spp, seed 42, aperture 56 × 42 and focal length 50 in USD camera units.

- Ran `./build/mote-usd --cpu fixtures/studio.usda` and `--metal`, `make test-usd`, `make test-record` and `make test-viewer`. Serial repeat via test-record gave stage + translation 7.576 ms, CPU 44.365 ms, Metal with setup 62.912 ms, relative linear L2 0.00051056.
- The dynamically loaded headless HdRenderDelegate rendered through its own render pass, four 8-sample Metal submissions and a mapped float RGBA AOV. First execution including plugin load 26.353 ms, raw RGB L2 vs standalone Metal exactly zero. `cmp build/usd.exr build/hydra.exr` passed. Stop prevented convergence and publication. Restart, edits, invalid topology rejection and teardown passed. Camera translation, material and parent transform edits took 3.111, 2.565 and 3.452 ms. Their relative changes were 0.653726, 0.719589 and 0.564451. Each matched a fresh Metal render exactly. Only the parent transform required an AS rebuild.
- The separate Python-enabled testusdview process loaded HdMoteRendererPlugin. At 597 × 540 it displayed the studio on Metal. Center RGBA changed from (221,110,54,255) to (64,194,120,255) after editing clay, then (0,0,0,255) after moving the camera. Inspected build/usdview.png, build/usdview-edit.png and build/usdview-camera.png. HUD text overlaps at this test window size. These are presentation checks. In a separate process usdrecord wrote a linear 160 × 120 float RGBA EXR, camera light and display correction disabled. Relative RGB L2 against CLI half EXR 0.00052483. This includes camera matrix and precision differences. Neither path exercises Solaris, husk, Maya or Maya batch.
- Local logs are ignored build/test.log, build/record-final.log and build/viewport-final.log. The latter two include actual submitted work and frame publication. Do not commit build artifacts.

## M3 comparison and sampler decision

One serial repeat after compilation on the same M5 Max. Scripts reproduce the studio in world space, box-filtered 160 × 120, 32 spp, seed 42, untextured diffuse surfaces, no environment, denoising or adaptive sampling. Compared linear floats with a 4,096 spp Mote reference at seed 2026, mean 0.08627348. No external reference is assumed exact. The reference shares Mote's model and potential bias.

| Path | 1 spp ms | Two 32 spp repeats ms | Mean | Relative L2 | Process max RSS bytes |
|---|---:|---:|---:|---:|---:|
| Mote Metal | 80.848 | 9.882 / 10.533 | 0.08628147 | 0.0299451 | 80,936,960 |
| Blender 5.3.1 Cycles Metal | 905.740 | 47.913 / 47.860 | 0.08627189 | 0.0164903 | 669,794,304 |
| Mitsuba 3.9.1 metal_ad_rgb | 29.129 | 4.144 / 3.798 | 0.08622726 | 0.0471562 | 101,892,096 |

Timings above include writes. Mote also encodes PNG and reopens EXR. Mote render/read times 73.959, 6.303 and 6.484 ms. Mitsuba evaluation/sync 24.894, 1.418 and 1.949 ms. Processes constructed scenes before the timer, Mote includes device creation on the first pass. Cycles debug logs identify M5 Max Metal for all three renders. Dr.Jit reported Metal allocations. RSS from /usr/bin/time -l covers different process lifetimes including the Mote reference. It is not a GPU memory comparison. Prior runs populated caches. Different sampling patterns, path policies, emitter implementations and executable overheads preclude general speed claims. Cycles had the lowest error, Mitsuba had the shortest warm time here. Mote independent jitter scored 0.0485820 against the same film. The new default reduced relative error by about 38%. Measure time to matched error over multiple seeds, resolution and scene complexity before drawing production conclusions.

```sh
mkdir -p build/compare/blender
python3 -m venv build/compare/env
build/compare/env/bin/python -m pip install --disable-pip-version-check --no-cache-dir --require-hashes --only-binary=:all: -r bench/requirements.txt
BLENDER_USER_RESOURCES="$PWD/build/compare/blender" PYTHONDONTWRITEBYTECODE=1 /usr/bin/time -l /Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup --offline-mode --debug-cycles --python-exit-code 1 --python bench/cycles.py
PYTHONDONTWRITEBYTECODE=1 /usr/bin/time -l build/compare/env/bin/python bench/mitsuba_test.py
make build/score
/usr/bin/time -l ./build/score
```

See [dependency boundaries](DEPENDENCIES.md). Stock processes only, outputs and environment under build/compare. Logs from this repeat are the three `*-final.log` files there. No competitive Redshift or RenderMan runs.

## Handover verification

Reran both `bash usd/build-sdk.sh headless` and `bash usd/build-sdk.sh viewer` against the existing local build trees. SHA-256 checks passed for both archives in both runs. This was an incremental reproduction, not an independent clean-room build. Then `make test`, `make test-record`, `make test-viewer` and `git diff --check` passed. See ignored build/verify.log. The headless load repeat took 189.516 ms after relinking versus 26.353 ms in the serial benchmark. The error measurements and viewport center checks stayed unchanged. Keep cache state explicit when reporting startup times.

## M4 local interfaces and M5 lighting · 2026-12-23

Same M5 Max, macOS, Xcode and OpenEXR as M2. Python 3.13.12 for local tools. Blender 5.3.1 arm64 build 6dba84d904e6 with Python 3.13.13 and NumPy 2.3.4. OpenUSD 26.05 with the two [isolated ABIs](USD.md). [Reproduction and feature limits](INTERFACES.md). No external registration or host installation.

```sh
make test
./build/mote --cpu
./build/mote --metal
./build/mesh --cpu
./build/mesh --metal
./build/mesh --preview
./build/mesh --lens
./build/mesh --fog
make test-cli-usd
make test-record
make test-viewer
make test-blender
make test-blender-ui
python3 blender/atelier.py --test-ui
git diff --check
```

All passed after the viewport fixes below. Logs under ignored build/final. The single-light studio keeps the M3 parameters. The second rectangle at (3.2,1.6,−0.5) is 1 × 2 m, faces −X and emits (1.35,4.5,9). Each comparison uses 160 × 120, 32 spp, seed 42. RGB relative L2 is measured before display, acceptance below 0.01. Single run wall times include different kinds of setup. They are diagnostic only.

| Check | One light | Two lights |
|---|---:|---:|
| Native CLI CPU / Metal linear L2 | 0.00054764 | 0.00023918 |
| CPU total including outputs, ms | 80.220 | 75.763 |
| Metal total including outputs, ms | 89.147 | 88.733 |
| Native snapshot / optional USD CLI Metal L2 | 0.00055710 | 0.00026980 |
| OpenUSD fixture CPU / Metal L2 | 0.00051056 | 0.00018174 |
| Hydra delegate / matching standalone USD Metal L2 | 0 | 0 |
| Blender EXR / native CLI Metal L2 | 0.00058092 | 0.00021945 |
| Blender render operator including file save, ms | 116.500 | 114.269 |

- Native CLI repeated Metal film matched exactly. Failures checked for malformed JSON, invalid parameters, dimensions, indices and existing destinations. Interrupt after observed Metal progress left neither staging nor a completed directory. otool on build/mote-render showed no host or USD libraries.
- The stdio client in tests/interfaces.py negotiated 2025-11-25, listed and called all six tools. Submit through observed completion took 120.988 ms Metal and 103.435 ms CPU, including validation and 5 ms poll interval, excluding retrieval. Native render portions 81.740 and 61.780 ms. All retrieved PNG, EXR and raw bytes matched direct CLI for both. Observed 64 of 65,536 samples before cancellation in one run. Busy rejection, failed validation, no output after cancellation, cancel-after-complete and EOF with a live child passed. Interoperability with external clients remains untested.
- The headless dynamic delegate matched the standalone film exactly for both stages and after live edits. Reducing rim intensity from 9 to 3 took 4.109 ms and changed linear RGB by 0.630392 relative L2. The recorder comparison stayed 0.00052483. The actual upstream viewer produced the same three center colors as M3.
- Final Blender and separate background -f 1 reopened .blend output matched exactly as float RGBA. Verified the shifted lens and aperture conversion, rejected a superseded preview and stopped an actual 65,536 spp worker after it reported the first 32 samples. This directly exercises worker teardown. Manual Escape in the host remains untested.
- In the GUI at 640 × 480 and 4 spp, the Metal worker took 99.290 ms to first completion, 16.374 ms on material edit and 15.273 ms on camera move. Worker times include polling and transfer to the adapter, exclude screenshot timing. Both edits reused acceleration structures. Before reuse, one separate-process run at the same resolution gave about 94 ms for the initial frame and 99 ms for a camera edit in a separate repeat. Cache state varies. No fixed latency guarantee.
- Initial viewport inspection found an extra sRGB transform and a stale window when the event loop was idle. Use linear Reinhard in the texture, then let Blender perform display conversion. The adapter now wakes the area on a bounded timer after completion. Window capture can lag behind framebuffer readback by several frames. The GUI test checks the actual center pixel in the framebuffer and waits up to 2.5 s for the screenshot to show the same color change. The display test checks orange dominance, green dominance and a black background because screen and film coordinates and display transforms differ. Linear thresholds stayed fixed. Ignoring unchanged dependency-graph snapshots prevented image loads from resubmitting unchanged work. The final four launches each drew exactly three distinct Metal frames with the expected edits. See build/final/blender-gui-6.log through blender-gui-9.log.
- The shifted camera and light table left M0, room, lens and fog linear errors at 0.00005036, 0.00030337, 0.00021395 and 0.00014080. The split emitter at 262,144 samples measured RGB (0.08982235,0.17963183,0.08981225) vs quadrature (0.08979620,0.17959239,0.08979620). Red and blue each see half of the square. Existing green tolerance 0.0006. Half-channel tolerance 0.001 allows for random side selection. Nearest emitter, opaque back and dark blocker checks passed.
- The 640 × 480, 256 spp room repeat took 899.401 ms integration and readback, lens 758.932 ms and fog 695.665 ms, materially slower than the earlier M2 observations. A diagnostic with the same binary, a separate working directory for each kernel, and only the Metal table count fixed at 1 compared dynamic / fixed / fixed / dynamic / dynamic / fixed. Dynamic 770.242, 727.434, 660.994 ms. Fixed 747.880, 779.668, 811.447 ms. EXRs were identical. No evidence to keep that specialization. The earlier speed remains unreproduced in this run. Investigate with controlled power state, GPU profiling and a matched prior binary before assigning a cause. Inspected preview, lens and fog images and verified all EXR pixels.

## Atelier

The [original generator](../fixtures/atelier.py) creates a cyclorama, a fluted clay vessel, brass and stone pedestals, a clear cut-glass bowl and three orbs. Five meshes, 31,052 unique triangles and 83,384 instanced triangles across ten transforms. Three rectangle emitters with different colors, thin lens radius 0.025 m, axial focus 8 m. Fixed depth ten, roulette from three. No denoising, adaptive sampling or textures.

```sh
make build/mote-render
python3 fixtures/atelier.py > build/atelier.mote
./build/mote-render render build/atelier.mote --output build/atelier --spp 4096 --width 1920 --height 1200
python3 bench/atelier.py
python3 blender/atelier.py --test-ui
```

Use a fresh output directory. The 1920 × 1200 Metal result at seed 42 traced 9,437,184,000 camera samples. 18.789 s from scene load through render/read, 19.000 s including output and EXR verification. Summed rounded command timestamps 17.650 s. Scene decode and validation 13.972 ms, AS wall 15.461 ms, AS allocations 2,942,080 B, scratch maximum 1,114,112 B, film 73,728,000 B. Inspected the PNG and EXR header. All 2,304,000 RGB half pixels matched native half rounding. Peak 10.5547, max quantization error 0.0039053. Files build/atelier/frame.png and frame.exr, log build/atelier.log.

Separate 320 × 200 runs compared raw RGB with an 8192 spp Metal reference at seed 2026, mean 0.11740155. Reference wall 2256.330 ms, summed GPU 2083.953 ms. The table reports medians across seeds 42, 7919 and 15838, and root mean squared relative error across those seeds. Each process starts fresh. Timings include launch and raw file output. Same-integrator reference with residual noise, no independent production baseline.

| spp | CLI wall ms | Summed GPU ms | RMS relative L2 |
|---:|---:|---:|---:|
| 32 | 105.210 | 9.737 | 0.3078124 |
| 128 | 129.308 | 31.419 | 0.1556538 |
| 512 | 227.222 | 131.044 | 0.0792538 |

At 960 × 600, 512 spp, seed 42, the generated Blender scene was saved, reopened in another process and rendered to a 32-bit RGBA linear EXR. Blender mean 0.11739017 vs native 0.11738402, relative linear RGB L2 0.00148086. Blender reported 1.99 s on the final test, worker 1510.586 ms. The extra camera-view test displayed the scene on Metal at 640 × 480, 96 spp and verified the terracotta area from a window screenshot. The verified local demo and launcher are in build/atelier-dqtqk6b7, log build/final/atelier.log. Preview noise, facet edges, color mapping, finite depth and glass caustic variance remain visible limitations.

## Houdini 22.0.508 build check

2026-12-23, same M5 Max, Apple Clang 21.0.0 (clang-2100.5.3.3), arm64 C++17. The existing usd/delegate.cpp and usd/translate.cpp passed syntax checks and compiled against the installed Houdini build's OpenUSD 26.05 headers. Linked both objects plus the host-free renderer as hdMote.dylib with undefined symbols treated as errors. file reported Mach-O arm64. otool -L showed @rpath/libpxr_hd.dylib, libtbb.12.15.dylib and Python 3.13, with no reference to the independently built USD SDKs. Expanded compiler and linker commands are in ignored build/houdini-22.0.508-check.lgSGna/build.log. No new host configuration, discovery, loading, rendering, or host timing. The local probe omits plugin resources and registration.

The independent `make test` passed in the same checkout. Room linear L2 0.00030337 at 160 × 120, 32 spp, seed 42. Inspected the room preview and EXR header. All 19,200 RGB half pixels passed readback. See standalone.log beside the build log. These results do not establish Solaris or husk compatibility.

## Mesh boundaries and glass

2026-12-23 on the same arm64 M5 Max, macOS 27.4, Xcode 27.3, Clang 21, OpenEXR 3.5.5, Blender 5.3.1 build 6dba84d904e6 and upstream OpenUSD 26.05. The earlier SideFX link check predates these changes. No new SideFX build, host load or render. Commands from the checkout root, with unique ignored output directories for CLI renders.

```sh
make test
./build/boundaries
./build/mesh --cpu
./build/mesh --metal
./build/mesh --preview
./build/mesh --lens
./build/mesh --fog
make test-cli-usd
make test-record
make test-viewer
make test-blender
make test-blender-ui
python3 blender/atelier.py --test-ui
python3 blender/atelier.py --tinted --test-ui
python3 fixtures/atelier.py --tinted > build/jade.mote
./build/mote-render render build/jade.mote --output build/jade --spp 4096 --width 1920 --height 1200
python3 bench/atelier.py
python3 bench/lights.py
git diff --check
```

The original 20 µm interval failed five of six [new visibility controls](../tests/boundaries.mm) on both backends. A 32 × 32 film, seed 42, nearly axial camera, no roulette and 64 spp test surface visibility. The normal-incidence glass tests use 128 spp, a mirrored cube instance and up to ten interfaces. The planar reference is the projected solid angle of a square with half-width one at height two times 0.75/π. The slab target sums the transmitted Fresnel series through eight internal reflections, with Beer attenuation on each traverse.

| Control | Analytic | Earlier Metal | Current CPU | Current Metal |
|---|---:|---:|---:|---:|
| Surface 4 µm from eye | 0.17959235 | 0 | 0.17955309 | 0.17955309 |
| Emitter 4 µm from eye | 1 | 0 | 1 | 1 |
| Blocker 6 µm above plate | 0 | 0.07604661 | 0 | 0 |
| Oblique mirrored plate at origin | 0.17959235 | 0.17955307 | 0.17954864 | 0.17955309 |
| Same translated by 4096 m per axis | 0.17959235 | 0 | 0.17954366 | 0.17954364 |
| Clear 8 µm slab, IOR 1.5 | 0.92307692 | 0.42616044 | 0.92194360 | 0.92194360 |
| 8 µm at 125000/m | 0.33911112 | — | 0.33864706 | 0.33864705 |
| 25 cm at 4/m | 0.33911112 | — | 0.33864706 | 0.33864706 |
| 25 cm at 2/m | 0.55930787 | — | 0.55856339 | 0.55856339 |
| 50 cm at 4/m | 0.12472865 | — | 0.12455549 | 0.12455550 |
| Interior emitter after one transmission | 0.15696189 | — | 0.15677570 | 0.15677570 |

Rough glass alpha 0.16, interior lamp at 0.25 m, half-width 0.01 m. Red/blue 0.36772305 on both, within bounds from the shortest and longest Beer paths. CLI rejected open and flipped absorbing boundaries. Tests check RGB before display conversion. The 0.003 clear slab tolerance spans about four standard errors of the Bernoulli transmission estimate at 131,072 samples. No existing thresholds changed. Scale tests cover specific configurations and do not guarantee watertight traversal.

- M0 / room / lens / fog CPU vs Metal relative linear RGB L2 of 0.00005036 / 0.00002000 / 0.00000033 / 0.00000040. Room mean CPU 0.33304050 and Metal 0.33304028. Separate 32 spp integration and readback 626.492 ms CPU and 28.277 ms Metal. At 640 × 480 and 256 spp the Metal preview, lens and fog took 345.641, 362.276 and 285.443 ms respectively. Fresh pre-change preview 359.551 ms. Timing varies greatly across sessions. Inspected PNG previews and EXR headers. All RGB half readbacks passed.
- Studio, two-light and absorbing pyramid CLI CPU/Metal relative L2 8.76e−8, 3.89e−8 and 8.76e−8. The zero-absorption blue channel remained identical to clear glass. Blender final and two-light EXR vs CLI 1.39e−7 and 5.56e−8. Reopening the saved scene in background matched final exactly. UI edits, cache reuse, cancellation and stdio MCP comparisons passed.
- Tinted Atelier uses bowl coefficients (9,1.25,3.5)/m. Original clear scene remains the default. At 960 × 600, 512 spp, Blender final vs native Metal L2 0.00088653 tinted and 0.00110546 clear. Tinted Blender worker 674.079 ms, host 1.12 s. Verified a separate 96 spp viewport for both variants. Local launchers under build/atelier-lmwamvzd (tinted) and build/atelier-szr3l4yb (clear). Final 1920 × 1200 tinted Metal, seed 42 and 4096 spp, 17.440 s through readback and 17.640 s including output, summed GPU 16.417 s. Verified 2,304,000 linear RGB half pixels, peak 9.67969, maximum rounding error 0.00389194. Image in build/origin-audit/jade-power. Visible noise in caustics and polygon faceting remain.

### Light selection

The 320 × 200 clear Atelier procedure above uses one 8192 spp reference per configuration, seed 2026. RMS relative L2 over seeds 42, 7919 and 15838, then median GPU command total at 512 spp. Different finite references retain noise. No timing guarantee.

| Configuration | 32 spp | 128 spp | 512 spp | 512 spp GPU ms |
|---|---:|---:|---:|---:|
| Original interval, uniform | 0.3078124 | 0.1556538 | 0.0792538 | 120.099 |
| Revised origins and glass, uniform | 0.3077707 | 0.1556360 | 0.0792477 | 117.507 |
| Power mixture only | 0.2989701 | 0.1512718 | 0.0770290 | 120.505 |
| Power mixture plus first choice stratification | 0.2867034 | 0.1450283 | 0.0735167 | 122.844 |

[64-light stress test](../bench/lights.py) uses 8 × 8 equal tiles, one at 1000 times the other radiances, the same square/receiver geometry, 64 × 48 near-axis film. Independent 1024² midpoint quadrature 3.83008280. Both CLI modes stratify the first UV and selection triple. At 512 spp uniform and power means 3.82980454 and 3.82975439. Same three seeds. RMS relative L2 at 32 / 128 / 512 spp was 0.8950340 / 0.4473326 / 0.2246364 uniform and 0.0220498 / 0.0110454 / 0.0054560 power. Median 512 spp command totals 19.498 and 19.323 ms respectively. This deliberately unequal case favours power sampling. No claim for occluded or distant emitters. CPU vs Metal at seed 42, 32 spp, 9e−8 and 5e−8. The two-light split test still matches quadrature. See build/origin-audit logs.

### USD camera

The [composed lens fixture](../fixtures/lens.usda) authors a 150 mm lens, f/1.5 and 3 m focus with shifts (+0.25, −0.125) in half-gates. At 160 × 120, 32 spp, seed 42, native snapshot vs USD CLI Metal 7.33e−8, USD CPU vs Metal 9e−8 and standalone USD Metal vs Hydra 0. The session edits to focus (3 → 2 m), fStop (1.5 → 0) and horizontal offset (0.21 → 0) took 7.154, 4.521 and 3.325 ms. Each matched a fresh Metal film. Focusing at 5 m put most geometry near focus and switching to pinhole produced only 0.0082 relative change. The 2 m edit exercises a clear focus change and preserves the existing >0.01 edit gate. Zero active focus, negative f-stop and negative aperture rejected. Recorder pass camera logged radius 0.05 m and both expected shifts. Half CLI vs float usdrecord relative L2 0.00020060 lens and 0.00020110 pinhole. The translated viewer camera showed black at center. A shifted gate restored the green subject with RGB (64,194,120). GUI uses conformed viewport framing. Inspected the display capture and matched linear EXRs separately.

## Geometry passes

2026-12-23, same toolchain and devices as the boundary tests. Ran all the commands in [Mesh boundaries and glass](#mesh-boundaries-and-glass) for the applicable CLI, Blender, upstream USD and CPU/Metal checks, then measured the optional passes separately. Logs in build/origin-audit/verified.

```sh
make test
make test-cli-usd
make test-record
make test-viewer
make test-blender
make test-blender-ui
python3 blender/atelier.py --tinted --test-ui
python3 bench/geometry.py
./build/mote-render render build/jade.mote --spp 4096 --width 1920 --height 1200 --aovs geometry --format all --output build/jade-passes
exrheader build/jade-passes/frame.geometry.exr
```

- Five-ray [fixture](../tests/interfaces.py) checks miss, mirrored glass, occlusion by a rectangle, a tilted triangle and a rectangle back face. Both backends gave exact integer IDs and met 1e−5 absolute depth and normal tolerance. Switching off the lens and changing seed and samples preserved the geometry bytes. Color was unchanged when passes were requested. CPU and Metal MCP retrieval matched direct CLI for all five files including the separate geometry EXR. Submit through observed completion took 97.879 ms CPU and 97.846 ms Metal in the 160 × 120, 32 spp run. No-EXR build checked separately with the same Clang options, excluding MOTE_EXR and pkg-config. Raw Metal geometry matched the OpenEXR-enabled build and images-only geometry failed without publishing.
- The [Blender multipart test](../tests/passes.cpp) reads the actual saved 32-bit ZIP EXR from an isolated studio render. Blender 5.3 uses MULTI_LAYER_IMAGE for media_type. Combined RGBA matched the separate beauty exactly. Maximum absolute depth difference vs native 0.000003338 m, normals after axis conversion and all four ID channels exact. 19,200 pixels checked. Depth tolerance 0.0001 m allows small projection differences between the two independently constructed cameras. File build/blender/run-a04u5mz4/passes.exr. The final jade Blender launcher is in build/atelier-9sh3k5wk. The upstream Hydra color test remains separate from CLI geometry output.
- [Geometry benchmark](../bench/geometry.py) at 640 × 400 and 128 spp, three runs of six paired Metal starts, alternating order. All 18 raw beauty pairs were identical and all geometry records within each run matched across seeds. Median wall ms without / with passes in each run were 305.203 / 353.597, 200.975 / 222.260 and 199.304 / 224.887. Geometry command medians 0.086, 0.053 and 0.054 ms. Full costs include Metal setup, readback, extra files and verification. In the first run beauty commands alone varied from 156.335 to 187.490 ms between groups. These are uncontrolled local timings.
- Repeated the exact 1920 × 1200, 4096 spp Metal request for tinted Atelier (seed 42, geometry enabled, all formats). Total 49.138 s and 19.589 s, summed beauty commands 47.668 s and 18.065 s, geometry commands 0.519 ms and 0.389 ms. Both used a 73,728,000-byte geometry buffer. All five output files compared byte-for-byte equal using cmp. The half beauty EXR also matched the earlier render without geometry. Inspected the PNG and typed EXR header. The writer read back all 2,304,000 pixels and eight geometry channels exactly. Outputs in build/origin-audit/verified/jade and repeat. The slower period also affected preview, lens and fog (910.301 / 1151.905 / 1055.287 ms). The cause is unconfirmed. Do not ascribe the full variation to the auxiliary kernel.

## Control coverage

2026-12-23, Apple M5 Max, macOS 27.4, Xcode 27.3, Apple Clang 21, Python 3.13.12, OpenEXR 3.5.5, upstream OpenUSD 26.05 and Blender 5.3.1 (6dba84d904e6). Logs and the example PNG under build/control-audit. No new dependency or numerical threshold change.

```sh
make test-interfaces
./build/mote-render schema
make test
make test-cli-usd
make test-record
make test-viewer
make test-blender
make test-blender-ui
exrheader build/room.exr
python3 bench/atelier.py --compare-samplers
git diff --check
```

- The [stdio client](../tests/interfaces.py) called all nine tools. Both validation and rendering describe the same **11 public render controls** as the native registry, with the documented MCP format default. The service chooses output storage. Checked field inventory, inspection pages, omitted versus resolved values, inactive reasons, wrong-scene references, rejected and dry-run transactions, parent retention, revision pinning, cancellation after progress, stale result rejection and EOF. A 64 × 48 edited scene with rotated camera, new light, reindexed floor, material replacements, reordered bindings and instance mask reproduced the independently authored CLI raw bytes. Separate revisions cover multiple lights, fog and glass. Field round trips do not prove the physical accuracy of every setting.
- Edited studio at 80 × 60, 16 spp, seed 97, uniform light sampling, depth 5, roulette 2, independent jitter, two lights, fog, thin lens and geometry passes. MCP raw beauty and geometry were byte-identical to direct CLI **on each corresponding backend**. A hidden instance disappeared from both ID passes. In separate Metal renders changing only depth, roulette, sampler, light selection, seed or spp changed beauty bytes. Returning to the starting settings reproduced them exactly.
- Unedited 160 × 120 studio, 32 spp, seed 42, geometry, all formats. Exact CLI vs MCP PNG, half EXR, geometry EXR and both raw files. Submit to observed completion with 5 ms polling and no retrieval took 98.521 ms Metal (native 65.603 ms) and 85.534 ms CPU (51.936 ms). Before the change 98.609 and 80.488 ms respectively. Individual local timings include process launch and validation, insufficient to distinguish overhead. CPU/Metal relative linear L2 was 8.76e−8 for studio, 3.89e−8 for two lights, 8.76e−8 for absorbing glass.
- Ran the [documented edit and render example](INTERFACES.md#editing-a-snapshot) over stdio. Revision 1 rendered on Metal at 640 × 480, 128 spp, depth 16 and roulette 4. All five outputs listed. Inspected its PNG and the root sphere and room previews. Verified the room half EXR header and writer readback (19,200 pixels). With an operator limit of 2,097,152 pixels the 2048 × 1024 request validated. The standard limit rejects that request.
- Upstream USD CLI vs native linear L2 for studio / pair / lens 9.38e−8 / 4.02e−8 / 7.33e−8. Headless Hydra, usdrecord and usdview passed including actual Metal commands. CLI half vs recorder float for lens 0.00020060. Blender final and reopened batch matched exactly, 1.39e−7 vs CLI. Two-light Blender vs CLI 7.34e−5 in both reruns, matching the earlier geometry-pass run in build/blender/run-a04u5mz4. Multipart normals and IDs, cancellation and viewport edits passed. No live MCP host control, commercial comparison, Solaris or Maya run.

### Sampler comparison

Clear Atelier, 320 × 200, 83,384 instanced triangles, three rectangles, power selection, depth 10 and roulette 3. Shared 8192 spp stratified Metal reference with seed 2026, mean 0.11738270. Alternate mode order at each of three seeds (42, 7919 and 15838) per sample count. RMS relative linear RGB L2 against that common noisy reference. Median wall times include process startup and raw file output. GPU times are sums of command times per frame.

| spp | Sampler | RMS relative L2 | Median wall ms | Median GPU ms | GPU range ms |
|---:|---|---:|---:|---:|---:|
| 32 | stratified | 0.2867034 | 107.473 | 8.299 | 7.632–15.872 |
| 32 | independent | 0.3043003 | 108.158 | 8.308 | 7.434–8.980 |
| 128 | stratified | 0.1450283 | 134.707 | 33.459 | 29.409–38.324 |
| 128 | independent | 0.1529757 | 134.899 | 32.393 | 29.282–34.618 |
| 512 | stratified | 0.0735167 | 225.376 | 126.070 | 117.803–128.188 |
| 512 | independent | 0.0780970 | 218.613 | 119.024 | 118.639–124.485 |

Stratification reduced measured error by 5.86% at 512 spp with a 5.92% higher median GPU time. GPU ranges overlap. Retain the stratified default for now. This compares two Mote modes at equal sample count on one static image. The reference shares the integrator, so this cannot establish unbiased transport, equal-time superiority, temporal stability or parity with other renderers.

## External scene preparation

2026-12-23, same machine and toolchain as [control coverage](#control-coverage). Ran `make test`, `make test-cli-usd`, `make test-record`, `make test-viewer` and `git diff --check`. All passed. Logs in build/control-audit/verified-test*.log. The new conversion is isolated to the standalone USD CLI. Existing live Hydra and host assumptions remain unchanged.

- [OpenPBR Shader Playground](PARITY.md#openpbr-shader-playground). Reviewed the pinned tree and licence. Retrieved the licence, two USDA metadata layers and 54 original MaterialX text documents into ignored build/control-audit/openpbr-50afea1202. Verified all 57 Git blob identities against the pinned tree. No geometry, textures, rendered images or third-party code downloaded. Run `python3 bench/openpbr.py build/control-audit/openpbr-50afea1202`. Repeated output was identical. Temporary copies missing one material or the licence failed as expected. Literal angle brackets around UDIM required in-memory XML escaping in 26 documents. The originals remain unchanged.
- The inventory counts all authored nodes including potentially unused inputs. Found 54 OpenPBR surface nodes, 31 distinct surface input names, 125 linked inputs and 140 literal inputs. Of 116 image nodes, 86 file inputs use UDIM. Filename colour roles were Raw (80), raw (1) and srgb_tx (35). There were 39 st geomprop reads, 33 normalmap nodes and one heighttonormal. The report is in build/control-audit/inventory.json. These counts describe the documents, independent of which bindings the scene uses. No MaterialX graph or third-party stage was rendered.
- The [new original stage](../fixtures/lens-zup-cm.usda) composes Studio in centimetres, Z up, with a 150 mm lens, f/1.5, 3 m focus and the same film shifts as [the metre control](../fixtures/lens.usda). Seed 42, 32 spp, raw and geometry passes. Zero and negative scale rejected. Omitting the unit metadata matched the explicit centimetre image exactly. A single 160 × 120 run including setup, readback and raw output took 79.056 / 77.043 ms CPU and 109.405 / 91.083 ms Metal for metre / centimetre respectively. No throughput inference.
- The original gate puts pixel-centre row 77 at vertical slope −0.175. At 8 m that exactly reaches the floor edge 1.4 m below the camera. Tiny changes in floating-point projection can change hit to miss there. The new test explicitly permits only floor-vs-miss along that row at 8 m within 1e−5 m. A second film requires every ID to match. Depth and normal components on matched hits use the existing 1e−5 absolute geometry tolerance. No prior test was loosened.

| Backend and size | Relative linear RGB L2 | Max matched depth or normal difference | Floor-edge ID differences |
|---|---:|---:|---:|
| CPU 160 × 120 | 9.42e−8 | 1.43e−6 | 67 |
| Metal 160 × 120 | 1.06e−7 | 2.38e−6 | 53 |
| CPU 144 × 108 | 9.37e−8 | 1.43e−6 | 0 |
| Metal 144 × 108 | 1.06e−7 | 2.38e−6 | 0 |

### Frozen USD over MCP

Same machine and toolchain. Five separate `./build/mote-render-usd snapshot fixtures/lens-zup-cm.usda` processes produced identical 1,025-byte JSON. Median launch through stdout capture was 211.135 ms, range 206.952–226.410 ms with Python monotonic timing. Includes USD startup and composition. The server converts once per operator-selected stage at launch.

The optional `make test-cli-usd` client started with two temporary USD stages, checked conductor conversion, inspected focus and pupil, removed its private source copy and rendered the original frozen centimetre fixture. Both CPU and Metal raw beauty and geometry matched their respective direct USD CLI bytes (160 × 120, 32 spp, seed 42). A client-supplied file path was rejected. An edit switched off the only light. The new revision returned black RGB and unit alpha, with revision 0 unmodified. No application scene changes or USD write-back. Repeated `make test`, `make test-cli-usd`, `make test-record`, `make test-viewer`, `make test-blender`, `make test-blender-ui` and `git diff --check`. All passed. Logs in build/control-audit/complete-test*.log.

## Surface attributes and filtering

2026-12-23, same M5 Max, Xcode 27.3, OpenEXR 3.5.5, upstream OpenUSD 26.05 and Blender 5.3.1 as [control coverage](#control-coverage). Logs under build/surface. All six Make targets passed. No threshold changes or new external dependencies.

```sh
make test
make test-cli-usd
make test-record
make test-viewer
make test-blender
make test-blender-ui
python3 bench/atelier.py
python3 bench/textures.py
python3 fixtures/inlay.py > build/surface/inlay.mote
./build/mote-render render build/surface/inlay.mote --width 1920 --height 1200 --spp 4096 --aovs geometry --output build/surface/inlay-4096
exrheader build/surface/inlay-4096/frame.exr
```

- [Analytic controls](../tests/surface.cpp) cover mirrored instances and UVs, inverse transpose, singular gradients, tangent handedness, raw, sRGB, wrap, tile seams, missing tiles, odd mip sizes and level blending. A 256 × 256 hemispherical quadrature with a 45° shading normal and near-grazing view integrated unit diffuse reflectance to 0.61731645. Significant loss is a limitation of the conservative correction. Opposite geometric hemispheres gave no leakage. Continuous diffuse reciprocity checked numerically.
- [Weave](../fixtures/weave.py), 8 × 8 colour and normal images in the interface test, 128 × 64, 32 spp, seed 42. CPU vs Metal relative linear L2 2.79829e−6. Each backend matched MCP bytes exactly. Edited UV set, normal strength, colour conversion, mip bias, filtering and normals all changed pixels. Unselected UV edits preserved them. Rejected invalid bindings, tiles, data roles and indices. The mip control test caught a reversed filter enum during development. After correction the minified checker matched a constant half-intensity map byte for byte on both backends, differing from point sampling.
- [USD primvars](../fixtures/primvars.usda) passed usdchecker. Reversed left-handed corner order preserved two sets and the indexed seam. The exported snapshot reproduced the original USD film. Headless Hydra raw L2 zero vs fresh Metal. Normal edit changed relative L2 by 0.121921 in 3.092 ms, with the updated frame matching a fresh render. [Blender test](../tests/mapped_blender.py) includes two UV layers, smooth normals, a tangent normal node and three independent generated images. Final saved EXR vs hand-authored raw Metal reference 2.39407e−7 at 160 × 120 and 32 spp. This verifies the node subset only.
- Untextured clear Atelier at 320 × 200 and 512 spp, identical RMS L2 0.0735167 in three configurations. Median GPU times over the same three seeds were 124.641 ms before changes, 132.335 ms with one combined kernel and 129.785 ms with separate plain and mapped kernels. Run ranges overlap for the baseline and specialized kernels. No speedup claim.
- [Filter benchmark](../bench/textures.py), 192 × 96, 64 × 64 checker repeated 13 × 7, fixed plain diffuse surface. Shared 2048 spp point-sampled reference, seed 2026, mean 0.1397378. Rotated method order across seeds 42, 7919 and 15838. Two runs yielded identical errors. The first overlapped the end of a large render. Times below are from the separate second run. Short command times varied greatly. The reference retains finite noise and the filtering changes the reconstruction. No general quality claim.

| Filter | RMS linear relative L2 at 8 spp | At 64 spp | Median GPU ms at 64 | Median wall ms at 64 |
|---|---:|---:|---:|---:|
| Nearest | 0.3143413 | 0.1104184 | 4.708 | 86.093 |
| Bilinear | 0.1102107 | 0.0415505 | 6.681 | 92.182 |
| Trilinear | 0.0329612 | 0.0225614 | 7.676 | 90.161 |

- [Decorated Atelier](../fixtures/inlay.py) uses two original 256 × 256 sRGB UDIM tiles, the absorbing bowl and smooth spheres. 88,584 mapped corners and 174,762 mip texels. 960 × 600 at 512 spp with geometry took 1.090 s. 1920 × 1200 at 4096 spp, seed 42, took 25.937 s through readback, 26.328 s total with file output. Beauty half EXR maximum 9.625 and maximum quantization error 0.00390053. Geometry EXR 2,304,000 pixels, four float and four unsigned channels verified. Inspected the PNG and EXR header. Thin patterned bands show texture resolution limits, with residual noise near the cut glass and visible faceting in the authored vase and bowl.

## PNG input and Preview Surface graph

Same machine and toolchain, 2026-12-23. Run `make test`, `make test-cli-usd` and `make test-record`. The [original four-colour fixture](../fixtures/print_tile.py) creates three 2 × 2 images and a connected material over the indexed primvar scene. The tests check row orientation and linear sRGB decode against independent Python values, raw normal and roughness, missing asset, alpha rejection, unknown UV, invalid role, unsupported scale, dangling links and invalid channels. OpenUSD 26.05 exposes the colour space on the file parameter. A link to an undeclared output initially disappeared during imaging translation. Standalone stage preflight now rejects missing shader targets before imaging. Live scene indices cannot recover an omitted link.

160 × 120, 32 spp, seed 42. Preview Surface CPU vs Metal linear L2 1.18618e−7. USD and frozen inline bytes matched within each backend. Total USD vs inline ms in one run were CPU 95.179 vs 79.867, Metal 86.691 vs 77.337. File launch and conversion timings fluctuate. The MCP client removed temporary PNGs after initialization, rendered the frozen stage, changed the image from the operator catalogue and restored the exact original film. A separate usdrecord render logged three images, 15 mip texels and actual Metal commands. CLI half vs recorder float relative L2 0.00020839. See build/surface/png-test2.log and png-record.log.

## Hydra geometry and sampling

OpenUSD 26.05 on the same Mac, 2026-12-23. Run `make test-record` (includes `test-usd`) and `make test-viewer`. Each authored headless scene at 160 × 120 compared every component of every mapped output to direct Metal after undoing the row flip. First execute used geometry only. Repeated on warm geometry, with beauty and after edits. Moved a rectangle into the camera frustum to check nonzero light IDs. All six outputs agreed exactly. The stopped pass left all seven unconverged. Tested unsupported picking descriptors, mapped buffer reallocation and multisampling refusal.

| Scene | Geometry including delegate load ms | Warm geometry ms | Warm beauty and geometry ms at 32 spp | Changed settings ms at 13 spp |
|---|---:|---:|---:|---:|
| Primvars | 28.868 | 0.517 | 2.708 | 3.223 |
| Lens | 27.495 | 0.705 | 2.747 | 1.965 |
| Two lights | 25.633 | 0.601 | 2.759 | 2.171 |
| Studio | 26.219 | 0.634 | 3.445 | 2.565 |

First three columns from build/surface/outputs2.log. Last from settings2.log with six new delegate settings, seed 4294967295, two scattering events, roulette at one, independent samples and uniform light selection. One observation each. Timings exclude the independent comparison. Splitting 13 samples into 8 + 5 reproduced a fresh 13-sample film exactly. Every invalid setting left the version unchanged. Reset reproduced the 32 spp seed 42 reference exactly. Viewer logged Metal work for colour. These tests do not exercise AOV export in a DCC or concurrent setting edits.

## Environment lighting

2026-12-23, same M5 Max and SDKs. Run `make test`, `python3 bench/environment.py`, `make test-cli-usd`, `make test-record` and `make test-blender`. [CDF controls](../tests/environment.cpp) cover polar cells, black and extreme luminance, rotated inverse lookup, mass normalization and rectangle occlusion. For 8 × 8 at 4096 spp, uniform radiance (2, 1, 0.5), diffuse (0.75, 0.5, 0.25), depth one, seed 42, mean MIS RGB was (1.49998832, 0.49999613, 0.12499903). BSDF-only matched the exact product (1.5, 0.5, 0.125). Splitting at seven samples was exact.

[Analytic benchmark](../bench/environment.py), 128 × 96 horizontal diffuse plane, 64 × 32 sky with six bright cells, rotation 37°, depth one. Independently integrating cosine over the upper cells gives (0.90478285, 0.45497132, 0.18367060). Seed 42 at 32 spp gave CPU/Metal relative L2 2.37630e−8. RMS relative linear L2 and median times across seeds 42, 7919 and 15838, rotated order, from build/surface/skybench.log.

| Proposal | 8 spp | 64 spp | 64 spp GPU ms | 64 spp wall ms |
|---|---:|---:|---:|---:|
| Scattering only | 3.2408954 | 1.1474535 | 1.883 | 79.919 |
| Solid angle | 2.9448896 | 1.0396723 | 3.014 | 86.811 |
| Luminance × solid angle | 0.2436584 | 0.0858913 | 3.008 | 83.320 |

The luminance proposal reduced error substantially here. The additional shadow query costs time. Small images are dominated by startup. No general speed or noise claim. Piecewise constant cells limit fidelity.

Studio, 160 × 120, 32 spp, seed 42. Four-column sky CPU/Metal L2 6.22512e−9. MCP matched each backend, four edited settings and exact replay. Read every exported half RGB component back into a map and tested named EXR insertion after deleting the temporary input. Constant USD dome matched native, EXR dome CPU/Metal L2 8.96576e−8 and baked Metal bytes identical. usdrecord with a separately generated EXR map versus CLI half L2 0.00021260. Blender 5.3.1 saved EXRs for constant and Closest environment worlds matched hand-authored raw Metal references exactly, 132.179 and 113.649 ms host wall. Two camera misses also matched an independent one-sample Cycles CPU render, (0.1875, 0.375, 0.75) and (9, 4.5, 1.5). These check orientation only. Logs under build/surface/{sky-suite,domecli,dome,world}.log.

## Adaptive sampling and statistics

2026-12-23 on the same Apple M5 Max, macOS 27.4, Xcode 27.3, OpenEXR 3.5.5. All six targets passed. Logs in ignored build/surface/final. No regression tolerances were relaxed.

```sh
make -j4 test
make -j4 test-cli-usd
make -j4 test-record
make -j4 test-viewer
make -j4 test-blender
make -j4 test-blender-ui
python3 bench/adaptive.py
git diff --check
```

- [Interface tests](../tests/interfaces.py) at 160 × 120, cap 32, minimum 4, 16 pilots and target 80‰. Every adaptive pixel equalled the corresponding 4, 8, 16 or 32 spp fixed prefix byte for byte on its own backend. CPU vs Metal relative linear RGB L2 1.04602e−7. Verified monotonic allocation under a tighter target, changed pilot count and minimum, variance against the first two samples, exact replay and zero pilot cost at equal bounds. At 513 × 513 with cap 33, pilot 4, minimum 16 and target 100‰, all 263,169 pixels matched the appropriate 16, 32 or 33 spp reference including the partial SIMD group. The 14 public settings round-tripped through MCP with identical CLI film, raw statistics and geometry. The MCP client also retrieved the sampling EXR byte for byte.
- [Core tests](../tests/boundaries.mm) on the 16 × 12 room compared 3 + 14 + 24 samples to one pass, including exact moment state, maximum enforcement and cancelled submission. Independent build without OpenEXR used `clang++ -std=c++17 -O2 -Wall -Wextra -ffp-contract=off -fobjc-arc src/cli.mm src/snapshot.mm src/renderer.mm -o build/mote-minimal -framework Metal -framework Foundation -framework CoreGraphics -framework ImageIO` with output under a fresh build subdirectory. CPU Studio with `--format all --aovs all --spp 32 --noise-permille 80` wrote preview and raw passes, 162,188 beauty and 307,200 pilot paths, 54.943 ms total. EXR import and images-only auxiliary output failed explicitly.
- [Hydra](USD.md#hydra-settings-and-outputs) on four headless scenes, 160 × 120, 32 spp cap, minimum 7, 12 pilots and 55‰. Exact agreement with direct Metal on beauty and all ten extra outputs including sample count, luminance, variance and standard error. Four sampling outputs alone took 3.130–3.752 ms, all eleven outputs 3.548–4.470 ms including the extra direct beauty read and comparison in the test. Reset recovered the original film. Nine render settings tested. Colour delivery retested separately in usdview and usdrecord.
- Blender 5.3.1 Studio, same adaptive parameters, saved EXR vs native relative linear L2 0.000202866, 113.597 ms wall. Small camera differences can move an allocation between budgets. For fixed 32 spp, adding auxiliary passes preserved Blender Combined exactly. Independent multipart reader found zero sample-count error and maximum absolute errors of 1.78814e−7, 7.82311e−8 and 5.96046e−8 for the other three statistics. Viewport edits and background batch passed.

[Benchmark](../bench/adaptive.py) against independent 8192 spp seed 2026 references. Studio 320 × 240, clear Atelier 320 × 200, stratified camera and first light, depth ten. Rotate order across seeds 42, 7919 and 15838. Adaptive cap 256, minimum 16 and 16 pilots per pixel. Beauty means exclude pilots. Median GPU command sum and process wall include pilot time. RMS relative linear L2 includes finite reference noise. Small film results use the dense path.

| Scene | Mode | Mean beauty spp | RMS L2 | GPU ms | Wall ms |
|---|---|---:|---:|---:|---:|
| Studio | Fixed 64 | 64 | 0.0196092 | 3.859 | 96.263 |
| Studio | Fixed 256 | 256 | 0.0099237 | 16.032 | 111.126 |
| Studio | 40‰ | 33.300 | 0.0232375 | 16.738 | 114.180 |
| Studio | 100‰ | 17.493 | 0.0358573 | 15.945 | 113.240 |
| Atelier | Fixed 64 | 64 | 0.2031774 | 15.641 | 113.222 |
| Atelier | Fixed 256 | 256 | 0.1035892 | 61.566 | 161.985 |
| Atelier | 40‰ | 242.064 | 0.1047866 | 71.179 | 175.810 |
| Atelier | 100‰ | 136.134 | 0.1270837 | 65.175 | 175.666 |

**Keep fixed sampling as the default.** The pilot reduced beauty paths yet failed to outperform fixed sampling at comparable error here. Divergence, the measured kernel and repeated dispatch costs need isolation. The minimum floor is important for under-sampled bright paths.

An implementation comparison used two local builds of the same revision with GPU compaction forced off or on. Studio 256 cap, minimum and pilot 16, 40‰, seed 42, raw plus sampling. Alternated order with one warm-up and four measured runs per build. All output statistics and beauty bytes identical. At 320 × 240, median command sum was 16.22 ms dense vs 16.38 ms compacted. At 960 × 720 it was 63.46 vs 55.83 ms, ranges 52.17–69.32 vs 55.68–57.28 ms. Ranges overlap. The current cutover of 262,144 pixels is provisional. The queue costs four bytes per pixel plus a counter. Raw observations in build/surface/ab.log.

A full [Inlay](../fixtures/inlay.py) repeat at 1920 × 1200, seed 42 and fixed 4096 spp, `--aovs all`, retained the original beauty half EXR, geometry EXR and PNG byte for byte. 9,437,184,000 retained paths. Statistics and geometry typed EXRs passed full readback. Elapsed 40.647 s to readback and 41.354 s including file output in this run. The earlier geometry-only run took 26.328 s total. The runs used different revisions and machine load. Isolate variance collection and transfer costs before inferring overhead. Local output in build/surface/final/inlay/.

## Material graph inspection and channel controls

Same machine, 2026-12-23. `python3 bench/openpbr.py build/control-audit/openpbr-50afea1202` verified the [licensed source set](DEPENDENCIES.md#external-test-scenes-and-commercial-comparisons), then inspected flat named links in 54 documents. One timed run took 117 ms including launch. 571 connections, zero unreachable nodes, maximum eight edges to a terminal. All 33 normalmap chains extracted three channels, inverted the middle one and recombined them. 32 use an image, one uses a height conversion. This describes authored graph structure only.

- OJfoam.mtlx connects a color3 output to a float geometry_opacity input.
- bottle.mtlx declares specular_roughness twice. ceramicMug.mtlx declares base_color twice.
- Both declarations contribute to the inventory. No automatic repair or precedence rule. These diagnostics use declared types, without loading external [MaterialX definitions](https://materialx.org/Specification.html), evaluating shaders or validating the full stage. [Original in-memory examples](../tests/material_graph.py) cover a nonmatching swizzle, duplicate, type disagreement, cycle, missing reference and unreachable node.

`make test` checks both green conventions on a mirrored tangent frame, RGB roughness selection, native validation and MCP edit, effect and reset. `make test-cli-usd` compares an original stage with negative Y and blue roughness against independently repacked pixels with positive Y and red roughness. Studio 160 × 120, 32 spp, seed 42. CPU relative linear L2 9.90144e−8, Metal 7.35136e−8. One CLI run including import and output took 105.230 ms CPU and 92.988 ms Metal. No material from the optional inventory was rendered. Logs in build/surface/channels.log and graphs.json.

After adding both selectors and their schema dependencies, reran the six [test targets](#adaptive-sampling-and-statistics) and git diff --check successfully. Latest logs in build/surface/verified. The normal and roughness controls are part of the material schema. They do not increase the count of 14 render options. Recreated the original Inlay fixture, rendered 960 × 600 at 512 spp, seed 42 with `--aovs all` in 2.166 s including output during the integration suite. Beauty PNG and EXR and the geometry EXR were byte-identical to the earlier 512 spp render. Inspected the preview and EXR metadata. Only the optional graph inventory reads the licensed external text set.

## OpenPBR and MaterialX

2026-12-24, arm64 Apple M5 Max with 128 GiB, macOS 27.4, Xcode 27.3, Apple Clang 21, OpenEXR 3.5.5, Python 3.13.12, upstream OpenUSD 26.05 and Blender 5.3.1. [Source pins](DEPENDENCIES.md#optional-openpbr-and-materialx-development-tools) and [local build](MATERIALS.md) apply. Logs and output under ignored build/pbr. No Houdini or Maya work. All frame differences below use raw linear RGB unless explicitly marked as viewport samples. Original thresholds unchanged.

```sh
make -j5 test
make -j5 test-cli-usd
make -j5 test-record
make test-viewer
make test-blender
make test-blender-ui
build/pbr/env/bin/python bench/materialx.py build/control-audit/openpbr-50afea1202 --render
python3 bench/atelier.py --glaze
```

All six Make targets passed. The root suite includes [stdio cases](../tests/pbr_cases.py), [chart](../tests/pattern_chart.py), [XML round trips](../tests/materialx_roundtrip.py) and [energy checks](../tests/pbr_energy.cpp) when the material SDKs are present. Original room, lens and fog relative L2 were 0.00002000, 0.00000033 and 0.00000040. Inspected room PNG and EXR. An independent minimal build of src/cli.mm, snapshot.mm and renderer.mm without OpenEXR, USD or the model reported all three flags zero and rendered Studio on Metal in 76.481 ms. It rejected the layered fixture.

In a clean local copy of the 125 source and documentation files, ran the root test without the optional SDKs. Then ran `python3.13 tools/setup_pbr.py`, rebuilt the CLI and used the [satin conversion command](MATERIALS.md#standard-surface). The 160 × 120 Metal render at seed 42 and 32 spp executed 75 instructions, 24.418 ms GPU, 676.066 ms total, half EXR peak 1.56055 and max quantization error 0.000480771. This checks the fresh bootstrap on this Mac with its existing development tools.

### Transport checks

- For each of 41 inputs, exercise its active layer over MCP, compare omitted literal defaults with the registry, reject a malformed edit, read a changed value, require different raw pixels and reset to the exact original film. The four axes have geometry-derived defaults. CPU and Metal on the same input matched the corresponding CLI films byte for byte.
- Studio, 40 × 30, 64 spp, seed 42, one rectangle and a two-colour environment. Relative L2 of CPU versus Metal was 1.10038e−7 on the mixed base, 7.77829e−8 with coat, 7.67160e−7 for fuzz, film and emission, 1.45422e−5 for coloured transmission, scattering and dispersion and 3.93278e−7 for subsurface scattering. These checks measure implementation agreement.
- The 32 × 16 emitter returned exactly [4,2,1]. With quarter coverage over 262,144 trials, red averaged 0.99702454 against 1 within the five-standard-error allowance of 0.018. Fully cut out gave black. A uniform white sky with specular weight zero returned [0.75,0.5,0.25] within 1e−5. CPU/Metal L2 was 1.46157e−8.
- Hemisphere midpoint quadrature at 256 × 512 and 512 × 1,024 directions integrates the public cosine-weighted evaluator independently of the sampled proposal. Compare against 262,144 deterministic samples per case. At view cosines 0.85 and 0.30, roughness 0.6 and base [0.82,0.57,0.21], the eight base, anisotropic metal, coated metal and fuzz cases had maximum channel integral 0.8611701, maximum refinement difference 0.00000387 and maximum proposal difference 0.00047289. Require refinement below 0.002, integral at most 1.001 and agreement within six estimated standard errors plus the observed refinement and 0.0001 for numerical error. This bounded check omits delta lobes, transmission and artistic energy overrides.
- RGB free flight, one metre, extinction [0,0.5,3] and albedo [0.6,0.7,0.8]. Integrated survival and scattering over 32,768 distance strata per selected channel. Max absolute error 0.000004005 against Beer and albedo × (1 − Beer). Allow one straddling stratum per channel. More complex overlapping media remain out of scope.

### Interchange and hosts

- 73 emissive strips at 8 spp exercised every native pattern. Maximum absolute channel error 1.85828e−7 on both backends against independently specified values. XML export and reimport preserved the raw chart. The SDK and native validator also accepted 66 expanded signatures across 41 stock graph categories on synthetic defaults. This second check measures compilation only. A separate sRGB UDIM and HDR emission case exercised source roles, missing and mismatched bindings, XML round trip and exact CPU and Metal replay via MCP.
- [Satin](../fixtures/satin.mtlx) uses the opt-in SDK Standard Surface translation, a named output and sheen. Studio, 160 × 120, 32 spp, seed 42 gave CPU/Metal L2 5.15560456e−6. Export and reimport reproduced the film. MCP edits changed it and reset exactly. Rejected a missing output and non-default specular rotation. The conversion is approximate. No independent Standard Surface reference was used.
- [Offline audit](../bench/materialx.py) of the 54 pinned Playground documents retained the original hashes. Escape literal UDIM tokens in memory only. With one synthetic pixel per slot, 49 translated and validated by default, containing 102 image references. Either explicit scalar policy brought this to 51 and 107. Fifteen were image-free. meetMAT and shadow require a choice for sRGB-tagged data. bottle and ceramicMug contain duplicate input names. OJfoam connects colour to scalar opacity. No automatic repairs. The three passes measured roughly 46 ms each inside translation of successful inputs, excluding library setup, native processes and failures. No full-stage, original texture or image quality claim.
- With --render, all 15 image-free materials were independently imported on Studio at 40 × 30, 64 spp, seed 42, a rectangle and a two-colour sky. Median CPU render time 26.115 ms, median GPU sample commands 37.649 ms. These small renders measure different stages of execution and are unsuitable as a speed comparison. Median CPU/Metal relative L2 1.16236e−7, worst 7.55762e−7. Independent MCP imports reproduced all 15 Metal RGBA32F files exactly. External materials and output stayed private. No original textures or stage were used.
- Both authored and external XML stages passed usdchecker with local usdMtlx. Enamel at 160 × 120, 32 spp, seed 42 gave CPU/Metal L2 5.1e−7. Live Hydra edits of mix and coat weight took 10.360 and 14.205 ms, changed the film by 0.634565 and 0.257401 and matched fresh renders. The recorder in the second ABI gave relative L2 0.00019837 for each against the half reference. Both stages froze and replayed identically through MCP. UVMap PNG and EXR stages matched their frozen snapshots on each backend. The 597 × 540 usdview display centre changed from (87,115,152) to (255,177,122) and back on reset.
- Isolated factory Blender rendered the connected graph with and without coat. Linear EXR versus CLI relative L2 was 1.93725e−7 and 1.70852e−7. Wall times were 128.912 and 132.869 ms in one repeat. The UI test observed four 640 × 480 Metal frames, including the switch from green Principled to blue OpenPBR and a subsequent camera move to black. The OpenPBR preview centre was (0.04144,0.08209,0.42847) after preview mapping. Original multilayer and batch controls passed.

### Glaze benchmark

[Fixture](../fixtures/glaze.py) uses three emitter rectangles, five meshes, 31,052 unique and 83,384 instanced triangles, ten placements, two image tiles and seven materials. 320 × 200 stratified runs compare linear films at seeds 42, 7919 and 15838 against a separate 8,192 spp seed 2026 reference. Reference mean 0.08298245, wall 22.778 s, GPU commands 22.492 s. The reference also contains sampling noise. Wall covers each standalone process. GPU times sum sample commands only.

| Samples per pixel | Median wall ms | Median GPU ms | GPU range ms | RMS relative L2 |
|---|---|---|---|---|
| 32 | 281.088 | 78.975 | 78.810–79.464 | 0.2327212 |
| 128 | 498.397 | 311.213 | 290.754–322.229 | 0.1173118 |
| 512 | 1544.529 | 1346.000 | 1313.198–1395.933 | 0.0595088 |

An earlier unmeasured mapped Metal kernel intermittently produced black horizontal groups on this workload. One 720 × 450, 32 spp repeat differed in 3,280 red samples in 103 groups with L2 0.0359647. A threadgroup limit alone failed to fix the problem. Root cause remains unknown. The current layered path uses the measured kernel and validates every pixel's sample count before publication. Four 720 × 450, 64 spp seed 42 processes including one with explicit sampling statistics produced byte-identical raw films in 830.658–965.970 ms total. Retain that test before changing kernel specialization.

The [larger study command](MATERIALS.md#local-build-and-commands) at 1440 × 900 and 1,024 spp completed 1,327,104,000 primary samples, 47.491 s through render and 47.879 s total, with build work elsewhere on the same machine. Film and statistics each allocated 41,484,288 bytes. Inspected the PNG, raw count report and RGB half EXR header. Peak was 10.1406, max half quantization 0.00386906. Geometry and sampling channel checks passed. Visible grain remains in glass, caustics and indirect highlights, and the curved background has visible facets. This is an original Mote fixture. No Redshift or RenderMan comparison was performed.

### Filtering and procedural textures

2026-12-24 on the same Mac. Run `python3 bench/filtering.py` and `python3 bench/patina.py` with the optional build. The affine test in `make test` rotates UVs by 45 degrees, scales by 256 and requires the same 0.5 mean as an integrated two-by-two checker. MCP changes the scale, checks the effect and restores both backends exactly. The independent C++ checks integrate stripes across a rank-one horizontal or vertical footprint. Existing nearest, trilinear, odd-size and seam controls remain active.

The [bands fixture](../fixtures/bands.py) has a primary footprint 16 texels long and half a texel wide. Compare to bilinear samples of a version with the high-frequency red channel replaced by its exact average. At 512 × 256, 16 spp and seed 42, three alternating runs per method gave these results. Timings vary with other work. The monotone assertion applies to error only.

| Filter | Absolute linear RGB RMS | Median sample commands ms |
|---|---|---|
| trilinear | 0.28372591 | 30.815 |
| anisotropic2 | 0.27050503 | 39.199 |
| anisotropic4 | 0.12740449 | 41.321 |
| anisotropic8 | 0.05432913 | 33.921 |
| anisotropic16 | 6.11801e−8 | 37.550 |

This chart intentionally aligns the footprint with the pattern. It establishes no universal quality ordering. The 32 × 16 version at 8 spp reached RMS 2.97e−8 CPU and 2.37e−8 Metal at 16 taps. Each setting was discovered, edited, read back, rendered, checked against CLI bytes and reset through MCP. An unregistered tap count was rejected.

Anisotropic code also exposed a repeatability failure in the **old unmeasured mapped kernel** with a 4 × 2 HDR sky and no surface textures. Seven of sixteen unmeasured runs differed materially from the CPU in a local diagnostic, sometimes losing part of a 32-pixel group's red contribution. All sixteen tracked runs agreed. Removed the unmeasured mapped kernel. On retest, 32 fresh Metal processes split between no outputs, geometry, sampling and both gave relative L2 6.2e−9 versus CPU. The root suite enforces eight exact raw repeats across the four AOV choices. No tolerance relaxation. Tracking protects sample completion, but cannot detect arbitrary channel corruption. The underlying compiler or hardware cause is undetermined.

The [procedural patina graph](../fixtures/patina.mtlx) gave CPU/Metal L2 5.07363e−7 on a 32 × 16 plane at 32 spp. The six scalar controls were varied and individually reset via MCP. The larger 960 × 600 test at 512 spp and seed 42 used both procedural and anisotropic specialization flags, two UDIM tiles and 48 instructions. The job completed in 12.823 s from MCP submission to completion. The separate CLI process took 22.099 s during other test work. The 9,216,000 RGBA32F bytes matched exactly. Inspected the PNG. Linear half EXR peak 10.3906 and max quantization error 0.00387478. Visible caustic noise remains. These two times include different background loads and are unsuitable for estimating protocol overhead.

### Look assignment, colour and saved revisions

On 2026-12-24, same M5 Max, Xcode, SDKs and settings as the [OpenPBR checks](#openpbr-and-materialx). Repeated all six Make targets after extending the shader. Repeated `make -j5 test` and `make test-cli-usd` after adding byte export. The root suite includes [all of the MCP cases](../tests/pbr_cases.py). No threshold changes.

- With [finishes](../fixtures/finishes.mtlx), Studio 160 × 120, 32 spp, seed 42 gave CPU/Metal L2 2.81089e−7. Inspected the blue stand and brass pyramid in the PNG. The three looks produced different images. Sharing a material, overriding a geometry path, preserving unmatched instances and undo passed. Overlap, invalid material, inheritance and unresolved assignments failed with no revision. The exported look reproduced the original film exactly on both backends.
- [Placement](../fixtures/placement.mtlx) on a 32 × 16 plane at 4 spp gave the exact checker mean of 0.5 after rotation, a uniform switch and a matrix transform. Decreasing the scale changed the result. Export and rebind restored the raw film. An unlit tiled image with emission 2 returned 1 in each channel at high minification. View-dependent unlit emission with unified 3D and 2D noise on Studio gave CPU/Metal L2 1.57192e−7 and 8.56944e−8.
- Tested [explicit colour conversion](MATERIALS.md#colour-and-placement) on a 32 × 16 emitting plane, 4 spp, patches [0.58,0.37,0.74] and [0.04,0.041,0.06]. The [double precision reference](../tests/colour.py) derives intensities from xy primaries and D65 and solves for linear sRGB components. See [W3C CSS Color 4](https://www.w3.org/TR/css-color-4/#predefined) for chromaticities and transfer functions. Maximum absolute channel errors across both backends were 4.843e−8 for encoded Display P3, 1.722e−8 for linear Display P3, 3.182e−8 for linear Rec. 2020 and 3.020e−8 for encoded sRGB. The 2e−6 bound allows for float32 arithmetic including the nonlinear transfer. The ten other transforms passed SDK expansion, native validation and export only.
- Repeated a clean local build of all 129 files with no optional material dependencies. The base test passed. Linked the pinned SDK directories into that copy's ignored build tree, then ran `make -j5 build/mote-render test-pbr-energy` from a missing generated noise header. The energy test now explicitly depends on header generation. The gallery command in [the material guide](MATERIALS.md#looks-and-collections) followed by `build/mote-render render build/gallery.mote --backend metal --format all --output build/check` took 19.155 ms on the GPU, 910.758 ms total. Inspected the half RGB PIZ EXR header and round-trip result, peak 10.8516, max quantization error 0.00370502.
- Repeated `python3 bench/atelier.py --glaze` after the two new native operations. The three errors agreed with the prior table to reported precision. Median GPU commands were 108.593, 423.212 and 1,968.527 ms during concurrent builds and tests. Four independent larger-frame repeats again matched. A separate interleaved check at 320 × 200, 256 spp, seed 42 in order ABBAABBA gave median 997.980 ms for the 71-pattern build and 921.390 ms for 73. All eight raw films were byte-identical. These timings vary with load and do not establish a general speed change.
- `python3 bench/patina.py` with the 73-pattern build transferred the full 5,127,487-byte [private revision](INTERFACES.md#saving-a-revision) via MCP in 0.068 s before rendering. The decoded scene matched the separately authored CLI data, including both image tiles. At 960 × 600, 512 spp, seed 42, MCP completion took 15.800 s and the separate CLI process 12.897 s. After the session closed, `build/mote-render render FOLDER/frozen.mote --format raw --width 960 --height 600 --spp 512 --seed 42 --output FOLDER/snapshot-replay` took 29.362 s. Use the printed folder for FOLDER. All three 9,216,000-byte RGBA32F films matched exactly. The longer time in a separate process underscores the variability of local timings. Inspected the new preview and linear EXR. Caustic grain and visible background facets remain.

### OpenPBR boundaries and shared edges

2026-12-24 on the same Mac. The CPU reference changed after the previous measurements. An offset emitter, oblique camera and microscopic receiver footprint showed fewer CPU hits along the diagonal of a triangulated square. With the seam at the centre the old CPU mean was 0.076026579. Translating the square by 0.125 m without changing coverage gave 0.076043896. Removing both transparent sheets left those results unchanged. A [direct regression](../tests/boundaries.mm) with independent jitter reproduced 61 missing or incorrectly ranged rays out of 262,144 in the old executable.

Use the geometric projection described in [PBRT, triangle meshes](https://pbr-book.org/4ed/Shapes/Triangle_Meshes). The CPU now uses double projected edge functions on the actual endpoints. No code imported, no Metal traversal change. The new CPU means were 0.07604389614 and 0.07604389590. This does not prescribe primitive ownership on an exact boundary or resolve coincident geometry. The old and new CPU CLI executables ran in order ABBAABBA during tests, constant seed 42. Over four renders each, the median render cost increased from 72.039 to 89.596 ms on Studio at 160 × 120, 32 spp and from 493.684 to 526.440 ms on the 25 cm slab below. Keep the corrected reference while evaluating future acceleration separately.

Run `make test` for [the analytic checks](../tests/pbr_cases.py). For a separate run use a fresh directory.

```sh
python3 fixtures/absorption.py > build/absorption.mote
build/mote-render render build/absorption.mote --backend metal --spp 256 --seed 42 --depth 10 --roulette 65 --format raw --output build/absorption
```

The slab has an emitter behind two smooth interfaces of IOR 1.5, normal incidence to within a 1e−5 camera half-span, a 32 × 32 film and 256 spp. For thickness d in metres let a = exp(−k d), with k = 4, 2, 0 per metre in RGB. With ten events and no roulette the permitted forward paths have zero through four pairs of internal reflections. Expected radiance is 0.96² a times the sum of (0.04 a)^(2j) for j from zero through four. Each test checks the analytic mean within five pixel-derived standard errors plus 2e−5 for numerical error. The standard error must stay below 0.00065. The blue channel has binomial standard error about 0.00052 for 262,144 primary samples. This bounds excessive noise separately from average energy. No treatment of nested interfaces, non-normal viewing or dispersion in this test.

| Thickness | Analytic RGB | CPU mean RGB | Metal mean RGB | CPU/Metal relative L2 |
|---|---|---|---|---|
| 0.25 m | 0.33911112, 0.55930787, 0.92307692 | 0.33886119, 0.55891366, 0.92250842 | 0.33885167, 0.55890030, 0.92250842 | 0.00017570 |
| 0.50 m | 0.12472865, 0.33911112, 0.92307692 | 0.12463479, 0.33886117, 0.92250837 | 0.12463234, 0.33885573, 0.92250838 | 0.00011583 |

MCP changed the slab thickness. Each film matched the independent CLI on that backend. A porous solid with a nontrivial interior, malformed mesh and combined global fog were rejected.

For the shadow test, use a 0.75 Lambert receiver in the z = 0 plane and a square emitter of radiance 5 at (1,0,1), side 0.5. At one bounce the unoccluded value at the origin is the area integral of 3.75 / (π (1 + x² + y²)²). The 256² and 512² midpoint estimates differ by less than 1e−7. Camera, emitter sampling and BSDF continuation keep the standard independent dimensions. Put two sheets between receiver and light and outside the camera rays. Their expected effect is the product of their uncovered fractions. Same 32 × 32, 256 spp, seed 42. Require zero behind opaque sheets, exact equality to removed geometry behind two transparent sheets and otherwise agreement within five measured standard errors plus 2e−6 for the finite footprint and quadrature. Cap the standard error at 0.00012, above the estimated 0.00008 at partial coverage.

| Opacity per sheet | Expected | CPU mean | Metal mean |
|---|---|---|---|
| 0 | 0.076043245 | 0.076043896 | 0.076043899 |
| 0.25 | 0.042774325 | 0.042840070 | 0.042840072 |
| 1 | 0 | 0 | 0 |

On this CPU reference, the [external material test](#interchange-and-hosts) again gave 15 exact Metal CLI/MCP replays. Median CPU/Metal L2 1.05979e−7 and maximum 7.47761e−7, median CPU render 30.021 ms and GPU commands 46.108 ms during other tests. No external textures used.

The direct diagonal test now reports **0 misses in 262,144 rays**. The root suite passed on both the layered build and a clean 130-file copy with no model or USD SDK. Room, lens and fog CPU/Metal relative L2 were 0.00000104, 0.00000030 and 0.00000040. Also ran `build/mesh --cpu` and `build/mesh --metal`. Room means 0.33304029 and 0.33304028. Rechecked the noisy 160 × 120 PNG and PIZ RGB half EXR, all 19,200 pixels round-tripped, maximum quantization error 0.00389194.

The CPU-only CLI path also completed four instrumented renders with no address or undefined-behaviour sanitizer reports. This build leaves out EXR, USD and host integration. Studio rejected the patina graph because its meshes have no UV set. Used Weave with st for the patterned surface. The chart comes from the XML round-trip test. Run the commands in fresh output directories.

```sh
clang++ -std=c++17 -O1 -ffp-contract=off -fobjc-arc -fsanitize=address,undefined -fno-sanitize-recover=all -fno-omit-frame-pointer -DMOTE_PBR -isystem build/pbr -isystem build/pbr/adobe -isystem build/pbr/glm-1.0.1 src/cli.mm src/snapshot.mm src/renderer.mm src/pbr.cpp -framework Metal -framework Foundation -framework CoreGraphics -framework ImageIO -o build/checked-cli
python3 fixtures/absorption.py >build/slab.mote
python3 fixtures/weave.py >build/woven.mote
build/pbr/env/bin/python tools/materialx_io.py apply fixtures/patina.mtlx --scene build/woven.mote --index 0 >build/patina-uv.mote
build/pbr/env/bin/python tools/materialx_io.py apply fixtures/finishes.mtlx --look gallery --scene fixtures/studio.mote >build/gallery.mote
(cd build && pbr/env/bin/python ../tests/materialx_roundtrip.py)
for name in slab patina-uv chart gallery; do
  build/checked-cli render "build/$name.mote" --backend cpu --spp 8 --seed 42 --format raw --output "build/checked-$name"
done
```

After the CPU fix all six integration commands at the top of the [material results](#openpbr-and-materialx) passed again. Enamel and the equivalent external XML each retained CLI half versus usdrecord float relative L2 0.00019837. usdview published Metal colour at 597 × 540. Isolated Blender passed batch/final equality, multilayer readback, worker cancellation and the viewport edit with logged OpenPBR instructions. No Houdini, Maya, Redshift or RenderMan runs. The check logs are local under build/pbr/verified/edge-*.log.

## Displacement and subdivision

2026-12-24, Apple M5 Max, 128 GiB, macOS 27.4, Xcode 27.3, Apple Clang 21.0.0, arm64 C++17 with contraction off, Python 3.13.12, OpenEXR 3.5.5, OpenUSD 26.05, MaterialX 1.39.6, Blender 5.3.1 build 6dba84d904e6. Kept [the pinned optional build](DEPENDENCIES.md#optional-openpbr-and-materialx-development-tools). No additional packages, host installations or third-party scene assets. Implementation references are linked from [the mesh design](DESIGN.md#mesh-refinement) and [material controls](MATERIALS.md#displacement-and-subdivision).

Run from the repository root with the existing optional SDKs. The isolated baseline repeat copied just tracked and nonignored source into an empty directory under build, without generated SDKs, then ran `make -j5 test` there.

```sh
make -j5 test
python3 tests/interfaces.py --detail
make -j5 test-cli-usd
make -j5 test-record
make test-viewer
make test-blender
make test-blender-ui
python3 bench/detail.py --large
python3 bench/looks.py
python3 bench/lights.py
python3 bench/geometry.py
python3 bench/atelier.py --glaze
python3 bench/patina.py
build/pbr/env/bin/python bench/materialx.py build/control-audit/openpbr-50afea1202 --render
git diff --check
```

### Geometry and material checks

- Both root configurations passed. The optional suite also exercised the SDK chart and compound graph cases. In the layered build the original room, thin-lens and fog CPU/Metal relative linear RGB L2 values were 0.00000104, 0.00000030 and 0.00000040. The first isolated baseline run found a test inventory error which treated a mesh-only record as an OpenPBR fixture. Separating the records and rerunning from a fresh source copy fixed the test. Existing numerical tolerances are unchanged.
- [Boundary checks](../tests/boundaries.mm) retained all 262,144 shared-diagonal hits. All 8,192 additional rays matched the original linear traversal exactly for distance, barycentrics, object and triangle, including duplicate instances, masks, parallel components and finite intervals. On a 160 × 120, 4 spp studio with three Loop steps, 386 triangles and a 0.1 m scalar offset, one CPU run took 161.074 ms before acceleration and 45.820 ms after. Raw RGBA was identical. This single comparison is indicative only.
- The quad produced nine shared vertices and eight faces after one split, retaining distinct UV midpoint values on the shared diagonal. Tests check tetrahedron weights, pinned and smooth boundaries, transformed edge targets, a shared prototype, invalid winding, disconnected fans, oversize requests and conflicting seam rejection or averaging.
- [CLI and MCP tests](../tests/refinement.py) moved a mirrored plane with nonuniform scale. A 0.25 m height brought axial depth from 3 to 2.75 m. A signed tangent vector scaled by 0.5 moved its projected centre to (−0.23, 0.155) and depth to 3.125 m. All 35 × 25 rays matched analytical coverage and depths within 2 µm on both backends. A shared raw texture node driving scale and base weight gave the expected depth. A separate 8 × 8 fixture raised one instance into the entire direct light cone. Every red sample of the 32 spp averaged film fell to zero, with the camera geometry buffer unchanged.
- Metal replay initially differed only in the centre geometry pixel at an exact six-way vertex tie. Depth 2.920000076 m and beauty matched, but primitive 278 or 43 and its face normal could win. The unique-hit replay camera now uses shift (0.000723, 0.002261). A separate centred-camera check requires the correct hit and depth on CPU and repeated Metal renders while allowing either incident primitive. Shared-edge coverage remains tested independently. With the final cosine fixture, MCP and CLI were byte-identical on each backend including geometry, and CPU/Metal beauty relative linear L2 was 9.48142e−8. Replacing and restoring scale or exporting and reapplying XML replayed the original frame.

### Relief benchmark

[bench/detail.py](../bench/detail.py) binds [relief.mtlx](../fixtures/relief.mtlx) to a 2.96 m panel over a diffuse receiver, with three rectangles and a constant environment. The cosine has angular frequency 57 per unit UV radius and signed amplitude 0.08 m. The 480 × 320, 512 spp, seed 42 Metal frame matched a separate CLI invocation byte for byte after MCP import and frozen snapshot retrieval. Submission through completion took 2.615 s in one run. Inspected the PNG, RGB half EXR and geometry channel layout. The initial lighting sketch put the back of a rectangle between the camera and the panel. Its ID and depth identified the occluder. The final fixture puts that light above the camera sightline. A second edge of a rectangle occluded 290 pixels in a 960 × 640 trial. The final fixture moves the right light to x = 3.18 m. Both sizes now require full coverage by the panel and floor with zero emitter IDs.

144 × 96, 32 spp, seed 42. Three fresh processes per backend and level. Times are medians in milliseconds. Metal total is the native render interval before file output. Prep includes topology, frames, offset evaluation and any first-use compilation. GPU offset is a subset of prep. AS is wall time constructing acceleration structures. Path is integration command time. All comparisons use raw linear RGB. Metal repeats were byte-identical.

| Splits | Total triangles | Metal total | Prep | GPU offset | AS | Path | CPU total | CPU/Metal L2 | Metal L2 vs 7 |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 4 | 514 | 125.64 | 15.66 | 0.016 | 5.01 | 14.36 | 739.69 | 0.00002547 | 0.9190 |
| 5 | 2,050 | 148.16 | 13.61 | 0.023 | 5.10 | 21.68 | 925.91 | 0.00007454 | 0.9710 |
| 6 | 8,194 | 106.09 | 12.96 | 0.093 | 5.09 | 17.43 | 951.16 | 0.00001987 | 0.4953 |
| 7 | 32,770 | 110.73 | 18.13 | 0.060 | 5.67 | 19.21 | 1,173.35 | 0.00039236 | 0.0000 |

Small CPU/Metal differences show agreement on the same polygons. They say little about convergence to the intended surface. Specular reflections, shadowing and under-resolved rings make image error nonmonotonic. The last column uses a finite comparison mesh. Against a second finite reference at nine effective steps, the level-seven and level-eight artistic frames had relative L2 0.24843 and 0.10354. The finer comparison uses the same seed, camera, lights and samples. Startup and scheduling vary enough that these totals cannot rank adjacent levels reliably.

An independent 97 × 97 pinhole probe instead solves the continuous surface equation with 48 bisections for each ray. Camera at (0,0,5), half-span 0.26, unrotated plane. At radial ray slope s, solve z + 0.08 cos(57 s z / 2.96) = 5 on [4.92, 5.08]. The absolute derivative of the cosine term is bounded by 0.08 × 57 × √2 × 0.26 / 2.96, below one. The test checks a linear-interpolation error bound derived from the maximum UV Hessian norm divided by the minimum axial slope. A 10 µm allowance covers float roundoff. Above seven effective steps the benchmark pre-splits the starting grid, retaining the same domain, diagonal and seven-step runtime cap.

| Effective splits | Panel triangles | RMS axial error in mm | Maximum in mm |
|---:|---:|---:|---:|
| 4 | 512 | 46.5961 | 140.2658 |
| 5 | 2,048 | 16.0155 | 60.5051 |
| 6 | 8,192 | 4.3541 | 15.9254 |
| 7 | 32,768 | 1.0971 | 4.0460 |
| 8 | 131,072 | 0.2809 | 1.0502 |
| 9 | 524,288 | 0.0695 | 0.2491 |

The final `--large` run used 960 × 640, 512 spp, seed 42, 524,288 displaced panel triangles plus the receiver. Metal evaluated 1,572,864 corners in 0.429 ms. Total preparation was 111.298 ms, AS build wall time 15.253 ms and native render time including setup 10.198 s. The geometry pass classified 137,471 panel pixels and 476,929 receiver pixels with zero directly visible lights or misses. The repeat without geometry outputs matched all 614,400 RGBA32F pixels byte for byte. Inspected the final PNG, half RGB EXR and separate four-float, four-uint geometry EXR.

The roughly fourfold reduction at fine levels is consistent with piecewise-linear interpolation. The deepest case used 1,572,864 Metal corner evaluations on a 4 × 4 starting grid of cells. Face-adaptive refinement, residual bump, limit shading normals, time-varying deformation and independent production-renderer comparisons remain open.

### Host and interchange evidence

- [USD relief](../fixtures/relief.usda) passed usdchecker. The standalone 160 × 120, 32 spp run used 1,152 displacement corners, 386 total triangles and a peak of 0.09375 m. CPU took 270.908 ms, Metal including setup 102.507 ms, relative linear L2 0.00000065. Hydra scale and refinement edits changed the frame by 0.147147 and 0.173813 and exactly matched freshly translated Metal. The half versus usdrecord float EXR relative L2 was 0.00020153. The frozen USD MCP revision replayed the standalone CLI bytes. A separate vector stage moved the floor up 0.25 m. CPU and Metal axial depth at (78,105) agreed with the camera equation within 4 µm. Bad UVs, excessive levels and authored Loop creases failed validation.
- The first usdview check sampled the black background because smoothing lowered the tip below the centre pixel. The current check measures width through the body at 64% of image height. Scale 0.75 → 1.75 → 0.75 gave 123 → 156 → 123 pixels on the 597 × 540 viewport. The original enamel and camera checks remain separate.
- Isolated Blender used its Mesh Data panel values and JSON material to render the same control shape with coat off. Metal evaluated 1,152 corners. Saved EXR versus the independent CLI gave relative linear RGB L2 0.000001001, final wall time 155.896 ms. The factory UI test also passed the existing material edit sequence. It does not exercise every new panel widget.
- [Editions](../fixtures/editions.mtlx) checks inherited shader inputs, look inheritance, nested collections and group defaults, variant selection and replacement, conflicting assignment policies and a displacement override on one of two instances. Inspect and apply agreed over XML CLI and MCP. Exported resolved looks replayed the native CPU and Metal frames independently. Negative cases include cyclic inheritance, unknown variants, invalid values and unmatched paths.
- The offline, pinned [OpenPBR Playground audit](PARITY.md#openpbr-shader-playground) retained 49/54 native validations by default and 51/54 under each explicit scalar image policy. Synthetic single-pixel slots test typing only. At 40 × 30, 64 spp, seed 42 all 15 image-free materials matched MCP exactly. Maximum CPU/Metal relative L2 was 7.48e−7. No new third-party imagery or host integration is implied.

### Look benchmark

[bench/looks.py](../bench/looks.py) ran three trials in rotating order on a local stdio session. Median milliseconds include service validation and the XML translation subprocess for inspection and application. Render time starts at submission and ends at observed completion, excluding output retrieval. All three finishes differed. Each 160 × 120, 32 spp, seed 42 Metal beauty replayed byte for byte on repeats and after flattened XML export and import.

| Selection | Inspect | Apply | Render |
|---|---:|---:|---:|
| Inherited shader, gallery look | 124.447 | 122.832 | 168.659 |
| Group default with inherited assignments and raised teal prop | 116.141 | 122.429 | 150.302 |
| Group default with explicit teal palette | 121.357 | 134.089 | 156.700 |

### Companion benchmarks

Same machine, separate regression workloads. Timing is descriptive and subject to concurrent work and GPU scheduling.

- `bench/lights.py` used 64 rectangles and a 1000:1 intensity range. At 64 × 48, 512 spp the independent quadrature mean was 3.83008280. Power sampling returned 3.82975439 with RMS relative L2 0.0054560. Uniform returned 3.82980454 and 0.2246364. CPU/Metal L2 at the parity check was 0.00000005 and 0.00000009 respectively.
- `bench/geometry.py` found six byte-identical pairs of beauty frames with optional geometric outputs enabled and disabled. Depth, normals and IDs were invariant across seeds. Median extra geometry dispatch was 0.079 ms.
- The three-light layered study in `bench/atelier.py --glaze` used 31,052 stored and 83,384 instanced triangles. Against a 320 × 200, 8,192 spp reference, three-seed stratified RMS relative L2 was 0.2327212, 0.1173118 and 0.0595088 at 32, 128 and 512 spp. Four 720 × 450, 64 spp Metal runs, including one with sampling outputs, produced identical linear beauty bytes.
- `bench/patina.py` transferred 5,127,487 bytes in 0.090 s. The 960 × 600, 512 spp Metal frame took 26.953 s through MCP. Independent CLI render time was 24.280 s. RGBA32F matched exactly.

### Adaptive tessellation

2026-12-24, M5 Max arm64, macOS 27.4, Xcode 27.3, Apple Clang 21, Python 3.13.12, OpenEXR 3.5.5. Local release flags with contraction disabled. Run `python3 bench/tessellation.py` after the layered build. The [script](../bench/tessellation.py) applies the original MaterialX relief graph through the CLI. It keeps raw floats, geometry and logs in a new ignored build directory. The [reference](../fixtures/relief.py) is the same continuous height equation as in the [uniform sweep](#relief-benchmark). Seed 42, 97 × 97 pinhole centre depths, 1 spp beauty, median of three per row. Use four effective uniform passes before the adaptive tests. A 4 × 4 starting grid gives two extra effective levels within the existing seven-pass cap. Triangles here exclude the floor. Times are milliseconds. Preparation includes tessellation, probe evaluation, final displacement and any first-use kernel setup. AS construction and tracing follow it.

| Effective cap | Error target mm | Triangles | Capped edges | RMS mm | Maximum mm | Tessellate | Final displacement | Total prep | Metal render | CPU render |
|---|---|---|---|---|---|---|---|---|---|---|
| 6 | uniform | 8,192 | — | 4.35409 | 15.92543 | 0.29 | 11.60 | 11.96 | 82.83 | 29.62 |
| 7 | uniform | 32,768 | — | 1.09712 | 4.04600 | 1.13 | 14.66 | 15.99 | 84.80 | 47.99 |
| 7 | 8 | 9,032 | 0 | 3.09040 | 11.57397 | 5.78 | 11.44 | 17.43 | 88.24 | 42.62 |
| 7 | 2 | 22,820 | 4,556 | 1.21717 | 4.09571 | 9.91 | 12.82 | 22.87 | 94.92 | 55.54 |
| 7 | 1 | 26,352 | 13,306 | 1.13011 | 4.09523 | 10.89 | 13.47 | 24.54 | 94.98 | 58.95 |
| 9 | 3 | 25,808 | 0 | 1.11649 | 4.37900 | 23.60 | 13.39 | 36.85 | 109.17 | 71.14 |
| 9 | 2 | 35,944 | 0 | 0.76482 | 2.72195 | 21.17 | 14.62 | 36.02 | 115.47 | 70.87 |
| 9 | 1 | 65,084 | 0 | 0.41828 | 1.33356 | 47.54 | 16.95 | 65.45 | 139.13 | 113.18 |

No holes across all 9,409 rays in each case. CPU/Metal maximum depth differences below 10 µm. Beauty repeated exactly. The symmetric probe exposed varying incident face IDs and geometric normals at shared edges, up to 37 ID changes across two comparisons per row. Require coverage, instance, material, light and depth there. The [root test](../tests/refinement.py) retains the failing axis and diagonal cases with 8 and 2 mm requests. Its measured regression limits of RMS below the requested residual and maximum below 2.1 times that value apply only to those two scenes. Those limits do not follow mathematically from the samples. Existing uniform Taylor bounds and transport tolerances are unchanged.

An earlier 2 mm experiment without longest-edge propagation used 18,624 triangles with a 13.96 mm peak. The additional splits lowered the peak to 4.10 mm. Before the traversal adjustment up to three exact centre-row Metal hits vanished. A separate oblique diagonal miss at the 8 mm setting motivated the candidate recheck. Both backends preserved a 2⁻²¹ m opening at 1 m. [Boundary tests](../tests/boundaries.mm) cover all eight split masks, orientation, area, chart seams, instancing, camera and film, the eye plane, budget and cap. `python3 bench/geometry.py` measured 0.057 ms median geometry command at 640 × 400, six seeds, 128 spp, invariant geometry and identical paired beauty. This includes the entire pass.

**Oblique check.** Same three lights and displaced panel as the uniform study. 144 × 96 at 32 spp, 10 bounces, roulette from 3, linear RGB L2 relative to the matching 524,290-triangle Metal frame. The camera distance was multiplied by 1, 1.25, 1.5, 2 and 1 again. Counts here include the two floor triangles.

| Strategy | Near triangles | Near L2 | Near setup ms | Near AS ms | Near GPU trace ms | Near render ms | Far triangles | Far L2 |
|---|---|---|---|---|---|---|---|---|
| Uniform 7 | 32,770 | 0.24843 | 15.45 | 5.35 | 16.12 | 98.47 | 32,770 | 0.22220 |
| 2 pixels, minimum 3 | 4,343 | 0.67896 | 11.36 | 4.34 | 13.48 | 90.04 | 1,176 | 0.83095 |
| 2 pixels and 2 mm, minimum 4 | 23,374 | 0.24647 | 22.88 | 5.17 | 17.48 | 102.34 | 22,916 | 0.21098 |

The combined setting used 28.7% fewer triangles near the camera with similar error, at higher setup cost. Pixel-only geometry lost substantial relief. Single frames include sampling noise. No speed or quality advantage inferred from small L2 differences. CPU/Metal L2 stayed below 0.01. Returning to the starting camera reproduced both beauty and geometry bytes for all four modes. This does not establish temporal smoothness. At 480 × 320, 512 spp the combined preview used 32,512 triangles, 9,380 capped edges, 26.18 ms prep and 1,318.28 ms GPU tracing. Exact replay. Inspected PNG and RGB half EXR. `python3 bench/detail.py --large` retained exact 960 × 640, 512 spp dense replay with and without the geometry pass.

`make test` passed in the layered and standalone trees. `make test-cli-usd`, `make test-record` and `make test-viewer` exercised upstream OpenUSD 26.05. After the camera and scale edit, changing 22 to 120 pixels reduced the headless scene from 76 triangles to 8. Both updates matched freshly translated Metal beauty and geometry. The 597 × 540 viewer silhouette measured 123, 156, 123, 196 and 123 pixels for Loop, raised, reset, adaptive linear and restored Loop. Multiple controls changed together in the viewer. Isolated Blender 5.3.1 `make test-blender` produced 120 triangles, 18 transition faces and 1,638 probes at 160 × 120 and 32 spp. Adaptive EXR vs CLI linear relative L2 was 2.73 × 10⁻⁷. The separate existing viewport sequence passed `make test-blender-ui`.

### Ray visibility and filename tokens

2026-12-24, same arm64 M5 Max, Xcode 27.3, macOS 27.4, MaterialX 1.39.6. `make test` includes [the visibility benchmark](../bench/visibility.py) and CLI/MCP checks. The [scene](../fixtures/visibility.py) has a Lambert receiver of reflectance 0.75 seen through a pinhole half-span of 10⁻⁵. Put a black sheet with half-width 64 m at 0.5 m above the receiver, behind the eye. The unit square half-width and height of the lamp are both 1 m. At the receiver centre use the projected solid angle result 0.75 × 4k atan(k) / π with k = 1/√2. For a unit sky the open reference is 0.75. The residual sky outside a fully blocking sheet is bounded by the projected fraction beyond the inscribed disk, approximately 0.25 / (4096 + 0.25). Samples use 32 × 32, depth 1, 256 spp, seed 42.

| Source | Shadow | Expected | CPU red | Metal red |
|---|---|---|---|---|
| Square | On | 0 | 0 | 0 |
| Square | Off | 0.41559482 | 0.41539850 | 0.41539849 |
| Sky | On | ≤ 0.00004578 | 0.00003855 | 0.00003855 |
| Sky | Off | 0.75 | 0.74961152 | 0.74961152 |

Each row held with secondary visibility both on and off, for a black diffuse or OpenPBR blocker. The square with shadows on requires exact black. Other comparisons use a 0.001 absolute Monte Carlo allowance and CPU/Metal difference below 0.0001. Example warm OpenPBR sky times with shadows off were 89.94 ms on Metal and 131.55 ms on CPU with secondary visibility on, 85.93 and 41.84 ms with it off. These include native setup. A first shader compilation took over three seconds. The test measures direct connections. It does not model per-light or per-lobe exclusions.

`python3 tests/interfaces.py --visibility` verifies all three flags, the old mask, object IDs, changed indirect shading, invalid edits, restoration, collection inheritance, untyped precedence, visibility-only XML and combined look replay on both backends. With OpenUSD 26.05 `make test-record` measured headless camera hide and restore at 16.85 and 15.75 ms, shadow off and on at 23.35 and 23.34 ms. Each matched a fresh render, with exact restoration. `make test-cli-usd` compared camera-excluded stages with frozen snapshots. `make test-viewer` retained the adaptive relief edits. Blender 5.3.1 built-in factory launcher tests passed. The shadow-only 160 × 120, 32 spp final EXR differed from standalone Metal by 0.000202 relative linear RGB L2. The UI smoke test covers the existing camera and material edits. No claim of live MCP host control.

`python3 tests/interfaces.py --tokens` runs the [token regression](../tests/token_looks.py). On the 160 × 120 studio, a single graph resolved to two explicitly bound texture labels. MCP application took 117.50 ms in one root run. At 16 spp, CPU vs Metal relative linear RGB L2 was 3.1513 × 10⁻⁷. Each matched the native CLI and its own flattened export replay byte for byte. An unbound key, missing token, bad scope, conflicting type and duplicate binding all failed before committing a revision. These are original one-pixel swatches. Texture path resolution, asset permissions and external scene fidelity are separate questions.

### Shader-specific filename variants

2026-12-24, same arm64 M5 Max, MaterialX 1.39.6. Run `python3 tests/interfaces.py --tokens`. The [shared source graph](../fixtures/shader_tokens.mtlx) uses the original token scene at 160 × 120, 16 spp. On both backends, changing the tint preserved the entire binary geometry buffer and changed linear beauty. Changing the displacement swatch with the tint held fixed changed geometry and beauty. Resolved XML replay reproduced both buffers byte for byte per backend. One warm MCP application took 178.97 ms. CLI and MCP snapshots matched. Tests also cover a category list, a NodeDef restriction, both filters together, overlapping sets, mismatched types, missing bindings and a restored shared graph.

This measures shader-specific substitution, binding and displacement of an original mesh with solid colour tiles. External asset loading, token expansion inside arbitrary third-party NodeDefs and fidelity to another renderer have separate requirements.

### Nonlinear UV filtering

2026-12-24, same machine, Clang 21, layered CPU and Metal builds. Run `python3 tests/interfaces.py --footprints` and `python3 bench/footprints.py`. The [chart](../tests/footprints.py) is a 2 × 2 metre square at unit camera distance with a full-frame UV set and a two-texel raw ramp. A 19 × 13 pinhole render at one sample per pixel emits the primary UV in red and green. An independent double-precision expression uses those coordinates and the known pixel spacing to predict trilinear blue or the height slope. This isolates footprint math from jitter and intersection differences.

| Mapping | Extra instructions | CPU max absolute | Metal max absolute |
|---|---:|---:|---:|
| Quadratic with sine and cosine | 15 | 6.61e-7 | 7.08e-7 |
| Polar | 23 | 2.34e-6 | 3.13e-6 |
| Mix and quotient | 14 | 1.90e-6 | 1.82e-6 |
| Cubic and square root | 11 | 3.50e-7 | 9.77e-7 |
| Varying rotation | 21 | 9.24e-7 | 1.23e-6 |
| Inverse trigonometric and tangent | 21 | 8.71e-7 | 1.39e-6 |
| Log, remap and contrast | 13 | 4.03e-6 | 4.03e-6 |
| Normalize, cross and dot | 22 | 3.71e-6 | 3.02e-6 |
| Fractional quadratic height | 4 | 1.12e-7 | 1.01e-7 |

Every row includes a fractional mip blend. The fixed absolute tolerance is 0.00005. The first curve implementation emitted 50 instructions. Removing zero tangents and identity products left the same measured errors. The MCP regression rejects an invalid filter, observes a change to linear sampling, checks simultaneous mesh and texture reports, restores trilinear and replays the MaterialX export exactly. A separate floor node originally reported a fallback. The [piecewise update](#piecewise-texture-coordinates) now treats its slope as zero.

The [larger comparison](../bench/footprints.py) scales the curved coordinates and both film axes by 32 to 608 × 416. One warm-up then five alternating repetitions per method, 1 spp. The original test added floor(u), zero inside this panel, to select the fallback at unchanged phase. The current benchmark uses the zero object-space Z coordinate instead. Each method repeated exactly.

| Footprint | Blue RMS | Max absolute | Metal command median |
|---|---:|---:|---:|
| Mesh | 0.16833501 | 0.4424669 | 4.904 ms |
| Local derivatives | 0.0000090112 | 0.00005290 | 6.269 ms |

The larger chart allows 0.0001 maximum absolute and 0.00001 RMS for float phase rounding after 32× scaling. This tests agreement with an analytic trilinear lookup. It does not establish agreement with supersampling, conformance for all graph signatures or quality on later ray bounces.

### Flat glass texture filtering

2026-12-24, same M5 Max and layered build. Run `make test`, `python3 tests/interfaces.py --minify`, `python3 tests/interfaces.py --footprints` and `python3 bench/footprints.py`. The base build includes the [tilted interface](../tests/surface.cpp) and [checker](../tests/interfaces.py) controls. A 1024 × 768 camera with pupil radius 0.15 and focus 3.5 compared both origin and direction derivatives for a fixed pupil sample against symmetric one-pixel differences. Both axes passed the existing 2e-6 vector tolerance for reflection and refraction at IOR 1.55. Grazing incidence reset the state. At 32 × 16, 8 spp, depth 3, the 256-repeat checker behind two flat glass faces exactly matched a constant 0.5 texture on each native backend. Nearest sampling gave a different image.

For the layered test the camera at Z=1 sees the emitting UV chart through air and two parallel faces at Z=0.8 and 0.2, IOR 1.5. The independent [reference](../tests/footprints.py) inverts the radial mapping of a ray in 0.4 m of air plus 0.6 m of glass. A second fixture reflects the chart using the virtual camera behind a flat interface. Both are stochastic Fresnel tests with 19 × 13 primary samples, 1 spp, seed 42 and depth 2. Black paths that failed to reach the chart are excluded. Compare only samples with a nonzero predicted mip level.

| Case | Filtered samples | CPU max absolute | Metal max absolute |
|---|---:|---:|---:|
| Parallel slab | 224 | 5.74e-6 | 5.74e-6 |
| Reflection | 15 | 6.51e-7 | 8.13e-7 |

MCP selected linear then restored trilinear on the slab. The first edit changed beauty and the second reproduced the CLI raw output exactly. The Metal log and performance report select the glass pipeline only for the eligible chart. At this milestone propagation stopped at smooth normals. The [subsequent controls](#smooth-glass-texture-filtering) extend coverage to that case. [Current limits](DESIGN.md#specular-ray-differentials) include rough and OpenPBR scattering, grazing paths and neglect of the numerical spawn offset.

The 304 × 208 chart, 1 spp and 16× frequency, yielded 57,378 nonblack samples. One warm-up and five alternating runs for each filter. Bilinear at level zero gave blue RMS 0.077375 against the analytic trilinear prediction. Propagating derivatives gave 0.00002704, maximum 0.00006195. The scaled control uses independent gates of 0.00003 RMS and 0.0002 peak to cover float phase, coordinate inversion and origin offset at two interfaces. The smaller chart retains 0.00005 absolute. These measurements isolate reconstruction on the visible paths, without a claim about convergence of the Fresnel estimator.

### Renderer timings and image comparison

2026-12-24 on the same machine. Use `python3 tests/interfaces.py --performance` for the [direct and preview timing controls](../tests/performance.py). Run the full `make test` for MCP comparisons and edits. A 32 × 24 Studio view at 65 spp and seed 42 submitted three beauty commands and one geometry pass. Summed native timestamps agreed with printed commands within each line's 0.0005 ms rounding interval. In one persistent session setup took 11.693, 0.124 and 1.570 ms for initial geometry, exact reuse and a vertex change. Reuse retained the same image and reported zero acceleration build and scratch. These tiny draws demonstrate cache behaviour. Timings include system variability.

For a [tessellation run](../bench/tessellation.py) use the generated directories with `build/mote-render compare move-0-dense move-0-combined`, passing the actual paths. The table uses one warm-up and seven measured CLI invocations per pair, including process startup. Structured metrics repeated exactly. The reference is the left input. The middle row uses `--region 36 24 72 48`.

| Comparison | Different pixels | Linear RGB RMSE | Relative L2 | Median wall ms |
|---|---:|---:|---:|---:|
| 144 × 96 dense vs combined | 5,271 / 13,824 | 0.04494425 | 0.24646726 | 16.70 |
| Central 72 × 48 | 3,154 / 3,456 | 0.08757899 | 0.25877956 | 17.90 |
| 480 × 320 preview vs repeat | 0 / 153,600 | 0 | 0 | 22.01 |

Both detail comparisons found a peak absolute error of 1.58973 in red at film position (86,34). The full-frame L2 agrees with the independent Python calculation. The [test](../tests/performance.py) includes signed bias, single-channel defects, a black reference, malformed dimensions, nonfinite samples, incomplete files, extra data and invalid regions. MCP uses session jobs only. Image-only outputs and jobs of different dimensions fail.

A fresh 480 × 320, 512 spp, 10-bounce, seed 42 Metal render of the adaptive panel reproduced the previous raw film byte for byte. It used 32,512 triangles with 9,380 capped edges. During concurrent testing, load, setup, integration and resolve took 0.80, 155.56, 2530.56 and 3.62 ms. File output added 92.99 ms before metadata. Inside these stages, one displacement command took 0.039 ms, acceleration builds 1.253 ms, 20 beauty commands 2477.19 ms and one geometry command 0.048 ms. The acceleration structures occupied 3,048,960 bytes with a largest scratch allocation of 1,474,560 bytes. EXR readback verified 153,600 RGB half pixels, four float geometry channels and four unsigned ID channels. The peak half quantization difference was 0.001946.

The same machine ran three additional controls after the visibility changes and before glass derivatives.

- `python3 bench/lights.py` at 512 spp gave relative L2 0.22464 with uniform light selection and 0.005456 with power selection. Median GPU commands were 33.94 and 26.74 ms.
- `python3 bench/geometry.py` returned six identical beauty pairs. Median independent geometry GPU time was 0.068 ms.
- `python3 bench/atelier.py --glaze` gave a 320 × 200, 8192 spp reference mean of 0.08298245. At 32, 128 and 512 spp, relative RMS L2 fell from 0.23272 to 0.11731 to 0.05951. Four 720 × 450, 64 spp raw frames repeated exactly.

### Studio convergence over MCP

2026-12-24 on the same M5 Max. Run `python3 bench/quality.py --large`. The [stdio benchmark](../bench/quality.py) builds the original [Glaze](../fixtures/glaze.py) snapshot and drives Metal using MCP. Read `performance.metal.beauty_ms` from each completed job. Compare 320 × 200 linear frames and their central 160 × 100 region against a separate 2,048 spp, seed 131 render of the same scene. Reference beauty time was 6,329.68 ms across 64 Metal commands. These are single trials. The reference still has Monte Carlo noise.

| Samples, seed 42 | Beauty GPU ms | Native render ms | Full relative L2 | Central relative L2 | Full RGB RMSE |
|---|---:|---:|---:|---:|---:|
| 32 | 75.21 | 261.48 | 0.231464 | 0.268578 | 0.073114 |
| 128 | 329.50 | 513.12 | 0.118725 | 0.132676 | 0.037503 |
| 512 | 1676.88 | 1905.30 | 0.063132 | 0.071372 | 0.019942 |

In the first session server-side linear comparisons took 16–23 ms each including the CLI process. A separate 512 spp job returned zero numerically different pixels. Downloaded raw films matched byte for byte. Its beauty GPU time was 1,438.81 ms, illustrating timing variability. An independent 960 × 600 frame uses the same camera frustum but a different pixel grid.

The first 960 × 600, 1,024 spp run submitted 171 Metal beauty commands totalling 26.225 s. Render wall time was 26.562 s, excluding file output. All 576,000 raw pixels were finite and nonnegative with alpha one. The maximum linear component was 10.28389. The PNG shows residual noise near the bowl, floor and shadowed highlights. The EXR contains three 16-bit floating-point channels at full resolution. The bowl uses rough OpenPBR transmission. It does not exercise the ideal native slab path. The large benchmark also saves the completed status as result.json and compares a fresh standalone render after the MCP session closes.

A second independently launched MCP session produced identical error reports at all three budgets, including the crop. Its 960 × 600 job used 34.482 s of GPU beauty time and 35.025 s of native render time. PNG, EXR and raw film bytes matched the first session. A fresh CLI render of the saved snapshot after the server stopped took 38.650 s of native render time. The comparison found zero different pixels across all 576,000. A separate binary comparison of frame.rgba also passed. Repeatability applies to this scene, binary and device. Timings are observations, without a performance guarantee.

### Final integration checks

On 2026-12-24, `make -j5 test` passed in the layered working tree and an isolated project copy without build/pbr or USD SDKs. That copy used the same installed OpenEXR. All 41 OpenPBR socket edits and 14 standalone render controls passed their interface checks in the layered run. The two builds exercised the new comparison and timing tools, baseline sphere and room, traversal, analytic transport, thin lens, fog, boundary and cancellation tests. Inspected both baseline PNGs and verified the RGB half EXR headers. The original gallery and separate shader-token fixtures both ran.

The upstream 26.05 runs used `make -j4 test-record` including test-usd, then `make -j4 test-viewer` and `make -j4 test-cli-usd`. CLI half vs usdrecord float linear L2 was 0.00021261. Metal command logs confirmed the viewport render. Both `make -j4 test-blender` and `make -j4 test-blender-ui` passed under the isolated factory launchers in Blender 5.3.1. These integration checks cover the existing fixture suites. The new analytic derivative and scoped variant controls were evaluated in the native CLI and MCP. No commercial host validation was performed.

A final `python3 bench/footprints.py` using structured command timestamps at depth 2 repeated the larger curve and slab errors above. Median GPU times were 5.690 ms mesh vs 3.332 ms local for the curve and 0.656 ms bilinear vs 0.561 ms trilinear through glass. Timing order changed across runs, so there is no stable speedup claim for such short GPU work. Use larger production scenes and matched settings for performance decisions.

### Smooth glass texture filtering

2026-12-24 · Apple M5 Max, macOS 27.4, Xcode 27.3, Apple Clang 21, Python 3.13, layered build as above. Run `make -j5 test` and `python3 tests/interfaces.py --footprints`. [The optical chart](../tests/footprints.py) measures the blue texture value on an emitting OpenPBR surface. Reflection and transmission are at a **native ideal dielectric**, IOR 1.5, Z=0.5. Corner normals proportional to (0.22x, 0.22y, 1) give a smooth radial field over two flat triangles. The pinhole camera is at Z=1. Transmission sees a square of half-width 1 at Z=0. Reflection sees a square of half-width 5.5 at Z=2. The two-texel ramp repeats 16 and 25 times respectively. Use 19 × 13, 1 spp, depth 2, seed 42.

A white texture control at the same seed measures the common path weight including index and shading-normal factors. Divide by it to recover receiver UV in red and green and the filtered lookup in blue. Skip only zero-weight paths. The independent reference inverts the radial mapping using angles and Snell's law and evaluates a central difference with slope step 1e-5. This checks the local mip choice conditional on reaching the chart. It does not measure the accuracy of Fresnel branch probabilities or total path energy.

| Path | Reached / blending | Previous CPU max | Previous Metal max | CPU max | Metal max |
|---|---:|---:|---:|---:|---:|
| Transmission | 230 / 230 | 0.207519 | 0.207519 | 1.47e−6 | 1.50e−6 |
| Reflection | 17 / 12 | 0.418335 | 0.418343 | 1.17e−6 | 1.29e−6 |

The previous build discarded the footprint at an interpolated normal. The new results retain the 5e−5 absolute gate. With a neutral tangent map at positive strength the trilinear result exactly matched level-zero bilinear. Zero strength restored the filtered result. MCP rejected zero normals, read back the edit to flat normals and reported more than 200 changed pixels. Restoring the original corner data reproduced the raw CLI film byte for byte on both backends.

[Finite differences](../tests/surface.cpp) also cover a mirrored instance scaled by (−2, 3, 0.5), a fixed pupil sample at radius 0.08 with focus 3.5, both axes of a 1024 × 768 camera and both sides of the interface. Origin and direction errors for reflection and refraction passed the existing 2e−6 vector tolerance. Parallel rays with distinct origins retained a nonzero footprint. Cancelling normals discarded the derivative. See [the local approximation and its limits](DESIGN.md#specular-ray-differentials).

Run [the smooth glass benchmark](../bench/smooth_glass.py) with `python3 bench/smooth_glass.py`. At 304 × 208, 16× ramp frequency, 1 spp, seed 42 and depth 2, each method repeated exactly across a warm-up and five timed runs in alternating order. The scaled test uses the existing slab limits of 3e−5 RMS and 2e−4 peak to allow for FP32 phase error and coordinate inversion. Metal command medians exclude startup and output.

| Path | Samples | Blue RMS at level zero | Blue RMS filtered | Filtered peak | Level zero / filtered ms |
|---|---:|---:|---:|---:|---:|
| Transmission | 59,936 | 0.084257 | 0.00000572 | 0.00002045 | 0.873 / 0.927 |
| Reflection | 3,296 | 0.195982 | 0.00000694 | 0.00002972 | 0.517 / 0.537 |

The same script puts the [bands fixture](../fixtures/bands.py) behind the smooth interface and compares **every pixel**, including Fresnel misses. Use 192 × 96, depth 2, 8 spp and seeds 42, 7919 and 15838. The reference uses level-zero bilinear at 1,024 spp and seed 2026, with 371.498 ms of GPU work. The CLI compares raw linear films. Pool mean squared errors across the three seeds before taking square roots. Times are median Metal beauty command totals.

| Method | RGB RMS | Red RMS | Green RMS | Blue RMS | GPU ms |
|---|---:|---:|---:|---:|---:|
| Bilinear | 0.029408 | 0.043147 | 0.021157 | 0.016889 | 1.656 |
| Trilinear | 0.112875 | 0.016337 | 0.184269 | 0.063247 | 2.256 |
| Anisotropic 16 | 0.018309 | 0.016516 | 0.021157 | 0.016889 | 2.019 |

On this elongated footprint, trilinear suppressed the narrow red columns but blurred the green bands across the short axis. Anisotropic 16 reduced total RMS by 37.7% versus level-zero bilinear while preserving the green detail. A repeat produced the same errors with different timing order. This finite-sample comparison uses the same renderer for the reference. It establishes neither general speedup nor a reason to change the default filter.

### Metal sampling repeatability

The first smooth-normal build failed the 160 × 120, 32 spp upstream primvar test in 12 of 12 fresh processes. The guard rejected incomplete batches before film publication. The same scene has corner normals and no textures. In isolated shader comparisons the previous implementation and a build excluding the new differential from the base kernel each passed eight of eight. Specializing the base Metal pipeline for both anisotropy and glass kept the unused code out of this scene. That change alone passed 16 primvar runs.

A larger two-interface test still found incomplete batches with anisotropy enabled. In a separate trial two constant trilinear frames returned complete counts but differed from a level-zero constant by 64 and 219 float components. The final mapped Metal implementation also keeps the per-sample path outside the pilot and beauty loops using a noinline function. The sample-count guard remains mandatory and logs the first invalid pixel, actual and target counts, sample interval and pipeline on failure. The compiler or hardware mechanism remains unconfirmed. This is a workaround tested on one machine. Sample counts alone cannot guarantee correct colour.

Repeat the headless check from the repository root after building `make test-record`. Use an isolated working tree for concurrent runs because these commands write the same files.

```sh
for i in $(seq 1 20); do
    PXR_PLUGINPATH_NAME="$PWD/build/hdMote" ./build/mote-usd --check-primvars || exit 1
done
python3 tests/interfaces.py --minify --stress
```

All twenty headless runs passed, including actual colour, combined outputs, settings, edits and teardown. The [checker control](../tests/interfaces.py) uses a 2 × 2 black and white texture repeated 256 times per axis, two glass interfaces at Z=3.55 and 3.1, IOR 1.5, a diffuse receiver at Z=0 and seed 42. At 32 × 16, 8 spp, depth 3, trilinear matched a constant 0.5 film exactly on CPU and Metal, for both flat and smooth glass. Nearest differed. At 192 × 96, 32 spp, depth 3, the smooth test alternates sampling AOVs on and off. The full raw frame matched the independent level-zero constant for 32 fresh processes per filter, trilinear and anisotropic4. The ordinary suite runs four repeats per filter.

A persistent preview session selected all four base measured pipeline combinations over seven draws, reusing the acceleration structures after the first draw. A fresh CLI process at the preview's default depth of ten matched each raw frame exactly. At that depth a path can revisit the texture after diffuse scattering, so the three-event constant-colour expectation only applies to the shallower test. The CLI and MCP both reported the selected switches in the new `performance.metal.mapped` field. Layered jobs retained their existing `layered` field.

The full layered `make -j5 test` and a clean standalone checkout of the staged sources without local SDKs both passed. The standalone run included the final persistent preview control, also checked separately with the layered build. Inspected both sphere and room PNGs and checked the half RGB EXRs. Relative linear CPU/Metal L2 in the layered build was 0.00005036 for the sphere control, 0.00000104 for the room, 0.00000030 for the thin lens and 0.00000040 for fog. All 41 OpenPBR socket edits and 14 render controls passed. Upstream OpenUSD 26.05 passed `make -j4 test-record` including test-usd, `make -j4 test-viewer` and `make -j4 test-cli-usd`. The final recorded CLI half vs usdrecord float RGB L2 was 0.00021261. Checked Metal commands and viewport edits. Houdini and Maya remain untested.

Additional checks on the same device and build

- `python3 bench/footprints.py` repeated the earlier nonlinear curve and slab errors. `python3 bench/geometry.py` reproduced six exact raw beauty pairs with and without the geometry pass. Median GPU time for the pass was 0.079 ms. In `python3 bench/lights.py` the 64-light, 1,000:1 radiance chart at 512 spp gave relative L2 0.2246364 uniform and 0.0054560 power-weighted.
- `python3 bench/atelier.py --glaze` at 320 × 200 vs 8,192 spp gave relative L2 0.2327212, 0.1173118 and 0.0595088 at 32, 128 and 512 spp. Median GPU beauty times were 158.187, 502.828 and 2,199.339 ms. Four fresh 720 × 450, 64 spp, seed 42 films matched exactly, including the statistics run. Total times ranged from 1.765 to 1.928 s.
- These absolute times were slower than the historical run. To compare directly, use `python3 fixtures/glaze.py > build/glaze.mote`. In separate builds of [the original public tree](https://github.com/lucasjbyoung/MoteRenderer/commit/484dfe7dc825faab382a7d9ee4c6eed9ab8b0e9f) and this revision, render with `--backend metal --width 320 --height 200 --spp 128 --seed 42 --format raw`. Alternate order, discard a warm-up pair and measure six pairs. Each executable must load its own shader sources and preprocessed model. All fourteen raw films matched exactly. Median GPU times were 518.594 ms (456.383–560.835) before and 522.663 ms (487.617–574.807) after. The ranges overlap and both selected the layered pipeline with all three optional features disabled.

### Blender viewport presentation

2026-12-24 · Blender 5.3.1 arm64, build 6dba84d904e6, Apple M5 Max. Use `make test-blender` and `make test-blender-ui` from the root, each with its own factory session. In five initial UI launches, three timed out despite a completed Metal frame and the expected framebuffer readback. One screenshot remained grey on the first frame. Two retained the orange material after the green edit. The old redraw timer spent part of its six requests waiting for the first texture upload.

The [adapter](../blender/mote_engine.py) now separates that wait from presenting the cached texture. The post-upload timer requests at most nine redraws over approximately 1.47 s, with increasing intervals. The [GUI test](../tests/blender.py) retains its original 2.5 s screenshot deadline and colour checks. No changes to the worker protocol or sampling.

Six consecutive factory launches passed. Each submitted exactly four viewport renders at 640 × 480 and 4 spp, checked both framebuffer and screenshot, and reused static geometry across edits. Median elapsed times from test start to the successful checks were 0.571 s for orange, 1.070 s for green, 1.543 s for blue OpenPBR and 2.010 s for the camera move to black. These cumulative times include the test's presentation waits. They do not measure interactive frame rate. The background integration run also passed, including cancellation, multilayer outputs and reopening the saved file. Final and batch images matched exactly, with relative linear RGB L2 of 1.39e−7 against the CLI. Window scheduling can vary on other desktops.

### Source licence checks

2026-12-24 on the same M5 Max. Compared the committed licence texts byte for byte with the [Apache](https://www.apache.org/licenses/LICENSE-2.0.txt) and [GNU](https://www.gnu.org/licenses/gpl-3.0.txt) originals. `python3 tests/licensing.py` matched the five GPL-3.0-or-later markers to the direct Blender API imports and the [README inventory](../README.md#licensing). This static check covers ordinary import statements in the project's Python source directories. It cannot establish third-party distribution rights or detect dynamic imports.

`make -j5 test` passed on an isolated checkout of the staged sources without local SDKs. Inspected the sphere and room previews and verified their RGB half EXR headers. The layered `make -j4 test-blender` and `make -j4 test-blender-ui` passed in isolated Blender 5.3.1 factory sessions. Batch and final frames were identical. All four viewport edits appeared on screen.

### Piecewise texture coordinates

2026-12-24 · Apple M5 Max, macOS 27.4, Xcode 27.3, Apple Clang 21, arm64, C++17, -O2, floating-point contraction disabled, Python 3.13.12 and the local MaterialX 1.39.6 build. Run `python3 tests/interfaces.py --footprints` and `python3 bench/footprints.py` after building the layered CLI. The expanded registry covers 53 operations in UV chains, 22 more than before. Remap and power also accept varying ranges and exponents respectively. No new filter setting is required.

The [ten charts](../tests/piecewise.py) use the existing [19 × 13 primary probe](#nonlinear-uv-filtering), seed 42 and one sample per pixel. Raw RG records the actual UVs. Python evaluates a separate formula at those coordinates and at ±0.000001 on each axis. The central differences predict the mip blend for a repeating black and white 2 × 1 texture in B. Every chart includes a fractional blend and at least one other mip regime. All 247 samples per chart per backend passed the existing absolute limit of 0.00005. Before this change the executable at `615e9fb` reported one mesh fallback on each graph. The new executable reported one nonlinear read and no fallback.

| Chart | Previous Metal max error | CPU max error | Metal max error | Extra instructions |
|---|---:|---:|---:|---:|
| Moving min, max and clamp | 0.33568 | 1.103e-6 | 8.345e-7 | 29 |
| Smoothstep and moving remap endpoints | 0.43161 | 2.171e-6 | 2.131e-6 | 38 |
| Three comparisons including equality | 0.33135 | 4.768e-7 | 4.768e-7 | 12 |
| Inside, outside, screen and difference | 0.49805 | 2.858e-7 | 2.560e-7 | 33 |
| Implicit and transformed ramps | 0.48244 | 1.276e-6 | 1.269e-6 | 60 |
| Varying period and five quantizers | 0.07812 | 8.535e-7 | 8.392e-7 | 9 |
| Varying luminance weights and gamma | 0.49078 | 2.045e-6 | 2.484e-6 | 29 |
| Per-axis limits | 0.30967 | 5.722e-7 | 5.722e-7 | 31 |
| Linked scalar and vector bounds | 0.30922 | 3.381e-6 | 2.947e-6 | 50 |
| Per-channel gamma and step | 0.48487 | 6.917e-7 | 6.321e-7 | 31 |

The initial implementation emitted 126 extra instructions for the nested ramps and 59 for smoothstep and remap. Sharing repeated factors and skipping inactive ramp axes reduced those counts to 60 and 38. The tests cap the authored graphs at those counts. XML can expand the program. The MCP checks cover discovery, validated revisions, snapshot readback, cycle rejection, changing the upper endpoint offset from 0.75 to 0.55 and restoring it. For both backends all ten raw films matched their respective CLI render byte for byte, including after MaterialX export, explicit texture rebinding and reapplication.

For 304 × 208, multiply both film axes and texture frequencies by 16. The mesh control adds the plane's zero object-space Z to the lookup to force fallback without changing phase. Compare all 63,232 blue values before the display transform. One warm-up per method, then five alternating runs, exact repeats. Timings are median Metal beauty commands, excluding compilation and transfers.

| Chart | Mesh RMS | Local RMS | Local max | Mesh ms | Local ms |
|---|---:|---:|---:|---:|---:|
| Smoothstep and remap | 0.17725 | 4.582e-6 | 4.321e-5 | 0.761 | 0.819 |
| Nested ramps | 0.19353 | 6.051e-6 | 3.365e-5 | 0.738 | 0.890 |
| Branches | 0.13053 | 2.823e-6 | 7.629e-6 | 0.714 | 0.735 |

These measurements test local trilinear reconstruction. Extra shading cost depends on graph structure. The derivatives do not integrate across a discontinuity or evaluate noise gradients. Near a singularity the interpreter's bounded arithmetic can depart from the mathematical derivative. General texture-driven coordinates, object-space projections and propagation through active normal maps still need separate controls.

Both the layered and isolated baseline `make -j5 test` passed. Inspected both previews and checked half RGB EXRs. `python3 bench/smooth_glass.py` gave 0.018309 RMS on the 16-tap glass bands. `python3 bench/patina.py` reproduced the MCP film exactly from the CLI at 960 × 600, 512 spp. `python3 bench/atelier.py --glaze` gave relative linear RGB L2 of 0.23272, 0.11731 and 0.05951 at 32, 128 and 512 spp versus 8,192 spp, and all four 720 × 450 repeats matched at 64 spp.

Upstream OpenUSD 26.05 passed `make -j4 test-record`, `make -j4 test-viewer` and `make -j4 test-cli-usd`. The CLI half vs usdrecord float relative L2 was 0.00021261. Metal command logs and viewport edits were present. Blender 5.3.1 passed `make -j4 test-blender` and `make -j4 test-blender-ui` with matching final and batch frames and four visible viewport states. These are host regression checks. The new charts ran through the standalone interfaces.

### Stock MaterialX graphs

2026-12-24 · Same Apple M5 Max, macOS 27.4, Xcode 27.3, Apple Clang 21, Python 3.13.12, OpenEXR 3.5.5 and MaterialX 1.39.6. Run `python3 tests/interfaces.py --stock` and `python3 bench/stock.py` on the layered build. The [SDK catalogue check](../tests/materialx_roundtrip.py) went from 66 to 72 expanded signatures in 45 categories, including the two input overloads of both random graphs. This count covers translation, validation and XML export. The new [render checks](../tests/stock.py) exercise all six added signatures via MCP.

The [axes chart](../fixtures/axes.mtlx) uses the 19 × 13 UV probe, one sample per pixel and seed 42. The raw red and green channels record the two widths from OpenPBR anisotropy. With roughness u and anisotropy v, check that the aspect ratio is 1−v and the sum of squares is 2u⁴. A width can exceed one. The first chart clipped it at the emission tint socket, giving a maximum error of 0.3343. Encoding half the signal and doubling emission luminance preserved the entire range. No tolerance changed.

Blue records a repeating, two-texel trilinear lookup. Scale UV by (8,10), rotate +90° with UsdTransform2d and add (0.25,0.125). The expected X coordinate is 0.25−10v and the fractional mip level is log₂(20/13). The maximum absolute channel error was 4.89e−7 on CPU and 5.41e−7 on Metal. A −90° edit changed the result. The exported, rebound XML reproduced the original raw frame on each backend. The larger 304 × 208 test multiplies the UV scale by 16 and retains the original orientation and mip level.

| 304 × 208 probe | CPU | Metal | Median Metal command |
|---|---:|---:|---:|
| Axes, RGB RMS | 1.865e−6 | 1.875e−6 | 0.810 ms |
| Axes, max absolute | 8.720e−6 | 8.771e−6 | Same runs |
| Distinct constant swatches | 32/32 | 32/32 | 0.824 ms |

The [swatches](../fixtures/swatches.mtlx) use an 8 × 4 grid, seed 42, float IDs 4 through 35, saturation from 0.35 and brightness from 0.4. The SDK scales each ID by 4096 before its cell lookup. The CPU executable at `444b4d7` rendered the same lowered snapshot as a single flat colour because all X coordinates exceeded 10,000. Increasing just the cell noise limit to 2²⁴ restored 32 distinct swatches. This also affects older cell noise materials with large coordinates. Other noise bounds are unchanged.

The stock seed checks use 11013 and 11014, a negative integer ID, positive float and integer IDs, a linked integer constant, rejected overflow and readback of the lowered graph. Compare with native cell values and Python HSV conversion. Maximum absolute error across CPU and Metal was 4.82e−8. This checks seed routing and colour mapping against the renderer's cell implementation. It does not independently validate the underlying noise function or guarantee distinct colours for arbitrary IDs.

The benchmark checks exact raw replay through one warm-up and five timed runs. An additional comparison alternated two saved swatch snapshots on the same Metal executable. With the full SDK range graphs the material used 82 nodes, 194 instructions and 9,312 bytes. Removing identity ranges on unit cell values and simplifying unclamped linear remaps reduced that to 18 nodes, 42 instructions and 2,016 bytes. After one warm-up each, seven runs per graph had medians of 1.275 and 0.836 ms respectively, with identical RGBA32F frames. This 34% reduction applies to the measured GPU command on this chart.

The [offline Playground audit](PARITY.md#openpbr-shader-playground) retained 49 of 54 native validations under the default scalar policy, 51 with either explicit interpretation. The textured cases use synthetic single-pixel bindings. All 15 image-free cases on the 40 × 30 studio at 64 spp and seed 42 reproduced the Metal result over MCP. The peak CPU versus Metal relative RGB L2 was 7.48e−7. Duplicate inputs, a mismatched opacity type and ambiguous scalar texture roles remain unresolved in the source documents. No external assets or derived images are distributed.

A second swatch run compared the palettes by UV cell, with a maximum absolute RGB difference of 2.46e−7 between CPU and Metal. `make -j5 test` passed with the layered SDK and on an isolated baseline checkout. Checked the sphere, room and palette PNGs and RGB half EXRs. `python3 bench/atelier.py --glaze` retained 0.05951 relative L2 at 512 spp and exact 720 × 450 replays. `python3 bench/patina.py` matched the independent 960 × 600, 512 spp render exactly.

After the Metal change, `python3 tests/interfaces.py --minify --stress` passed 32 raw repeats per filter and 20 fresh [Hydra primvar runs](#metal-sampling-repeatability) passed. `make -j4 test-record`, `make -j4 test-viewer`, `make -j4 test-cli-usd`, `make -j4 test-blender` and `make -j4 test-blender-ui` retained the upstream USD and Blender controls. The added categories are verified in the MaterialX XML process, standalone renderer and MCP. Direct USD node translation and Blender node editing have separate coverage.

### Standalone app progress baseline

2026-12-24 · Existing CLI at `3ea2003`, Apple M5 Max, macOS 27.4, Xcode 27.3 and OpenEXR 3.5.5. For the [planned app](../ROADMAP.md#standalone-macos-app), ran the following twice with fresh output directories.

```sh
build/mote-render render fixtures/studio.mote --backend metal --width 640 --height 480 --spp 128 --seed 42 --format all --output build/studio-progress
```

Both runs reported 10 completed batches, ending at 13, 26, 39, 52, 65, 78, 91, 104, 117 and 128 samples per pixel. The final raw RGBA32F files matched byte for byte. The batch size depends on resolution. The CLI reports sampling progress before it finishes writing output. The app will need to distinguish those stages and measure time to first visible pixels separately.

## Native macOS workspace

2026-12-24 · Apple M5 Max, 128 GiB, macOS 27.4 arm64, Xcode 27.3, Swift 6.4.4 in Swift 5 mode, Apple Clang 21, OpenEXR 3.5.5, optional OpenPBR and standalone OpenUSD 26.05. [App and controls](INTERFACES.md#macos-app) · [Implementation](DESIGN.md#standalone-macos-app) · [Test harness](../tests/mac_app.py).

```sh
make -j5 test
make -j5 test-app
make -j5 app-usd
python3 tests/mac_app.py
python3 tests/mac_app.py
MOTE_CAPTURE=1 python3 tests/mac_app.py
open -a "$PWD/build/Mote.app" fixtures/studio.mote
```

The two consecutive USD-enabled runs below used separate app processes on a visible desktop, without screenshot waits. The test launched the signed local bundle executable from a scratch working directory. Both runs used seed 42, stratified sampling, power-weighted light selection, depth 10 and roulette from 3, except for the adaptive case. Geometry was enabled except in that case. The Mac times start at render submission after file loading and initial validation, including any queue wait, renderer creation, CPU copies for previews, geometry and final publication. CLI times use the fresh process's reported `render_ms`. Neither column includes encoding. Scene loading and reuse of pipelines and acceleration data differ, so these figures do not establish a general speedup.

| Frame | Resolution | Samples per pixel | Mac runs (ms) | CLI runs (ms) | Exact comparison |
| --- | --- | ---: | ---: | ---: | --- |
| Atelier · Metal | 960 × 600 | 1,024 | 1539.64 / 1506.98 | 1422.34 / 1433.59 | CLI RGBA32F |
| Studio · Metal | 640 × 480 | 128 | 31.02 / 25.65 | 78.09 / 91.99 | CLI and MCP RGBA32F and geometry, CLI PNG and EXR |
| Studio · shifted | 640 × 480 | 32 | 28.50 / 31.33 | 77.85 / 74.61 | CLI and MCP RGBA32F |
| Shifted · CPU | 160 × 120 | 4 | 16.44 / 17.76 | 12.32 / 12.05 | CLI and MCP RGBA32F |
| Shifted · adaptive Metal | 160 × 120 | 64 ceiling | 15.17 / 16.17 | 71.77 / 70.43 | CLI and MCP RGBA32F |
| Glaze · OpenPBR Metal | 160 × 100 | 32 | 93.24 / 89.99 | 221.05 / 233.07 | CLI RGBA32F |
| Studio · USD Metal | 160 × 120 | 32 | 43.03 / 44.42 | 78.34 / 73.95 | Standalone USD CLI RGBA32F |

- **Startup and progress**. Process launch to the window marker took 248.89 / 224.38 ms. From the start of the in-app check just after the open request, the first Atelier drawable presentation callback arrived at 102.72 / 125.47 ms. The first CPU preview reached the UI 72.49 / 77.48 ms after render submission. Atelier's GPU beauty commands totalled 1419.83 / 1385.10 ms. The complete app film took 8.2% / 5.1% longer than the respective CLI measurement with the above timing differences. Peak child RSS reported before CLI comparisons was 459.1 / 471.2 MiB for the test sequence. This does not account for all unified GPU allocations.
- **Edit and cancellation**. Requested 65,536 samples at 640 × 480, waited for a partial frame and cancelled. The app reported 884 / 910 samples and acknowledged in 6.68 / 6.25 ms including test polling. The unchanged complete frame survived. A second active job was superseded by edits to the sample budget and camera shift `[0.21,-0.12]`. Edit to completion took 379.03 / 385.93 ms including the 350 ms delay. Reopening the saved snapshot reproduced beauty and geometry exactly. An invalid document left that scene and frame intact. The adaptive test used independent sampling, seed 97, target 50 per thousand, minimum 4 and pilot 16.
- **Visible controls**. A real window received local mouse events to collapse and restore the outline, select Camera and pick the vase from the geometry buffer. The test waited for presentation of beauty, normals, depth, object ID and material ID. Reviewed captures of the dark and light layouts, 1:1 view, selection, in-progress rendering and A/B divider. Separately opened Studio through Launch Services and inspected the 160 × 120 result. A first concurrent desktop run timed out waiting for picking. The test now waits for layout and uses the actual Metal view bounds. Keep desktop suites separate. The other 960 × 600, 1,024-sample examples completed in 3776–3787 ms for Inlay, 2183–2252 ms for Jade and 1103–1118 ms for Orbit.
- **Build coverage**. A clean source export without any optional SDK directories passed `make -j5 HAVE_EXR=no test-app`, including the CLI and MCP comparisons available in that build. The normal layered `make test-app` passed. Both USD-enabled runs above passed. The final raw files were compared as bytes before display transforms. The core `make test`, `make test-cli-usd`, `make test-record`, `make test-viewer`, `make test-blender` and `make test-blender-ui` passed. Inspected the sphere and room previews and RGB half EXR headers at 320 × 200 and 160 × 120. The test reader checked the pixels.
- **Independent material regression**. `python3 bench/atelier.py --glaze` at 320 × 200 gave stratified RMS relative L2 of 0.2327212, 0.1173118 and 0.0595088 at 32, 128 and 512 spp against the 8,192-spp reference. At 720 × 450 and seed 42, all four 64-spp raw beauty frames matched, including the run with sampling statistics.
- **Limits**. Only the original Studio ASCII stage was exercised through the app's USD helper. Import time, packaged USD dependencies, Finder drops, full-screen and VoiceOver behaviour, other displays and sustained large-film use still need independent checks. These measurements include warm system shader caches. A separate first Glaze invocation took 3.17 s during other desktop work. Timing is observational, with no performance threshold or assumed startup guarantee. No Houdini or Maya runtime was involved.

## Explore and 3D Studio

2026-12-24 · Apple M5 Max, 128 GiB, macOS 27.4 arm64, Xcode 27.3, Clang 21, Swift 6.4.4 with `-O -swift-version 5`, Python 3.13.12, OpenEXR 3.5.5, layered OpenPBR and standalone OpenUSD 26.05. [Workflow](INTERFACES.md#explore) · [Import limits](INTERFACES.md#3d-studio-import) · [Camera and conversion design](DESIGN.md#independent-view).

```sh
make -j5 test
python3 tests/interfaces.py --studio
python3 tests/studio_exchange.py   # optional, installed Assimp CLI only
make -j5 test-app
make -j5 app-usd
python3 tests/mac_app.py
python3 tests/mac_app.py
MOTE_CAPTURE=1 python3 tests/mac_app.py
```

### Independent references

- [Fold](../fixtures/fold.py) supplies two meshes, four triangles, a rotated and translated basis, 0.5 master scale, duplicated UV seam, intersecting smoothing masks, three material assignments, a relative 2 × 2 PNG, camera, light, keyframe and an unknown chunk. The [test](../tests/studio_import.py) builds a separate metre/Y-up front-view reference with explicit world-space positions, UV corners, area normals, colour samples, camera and lights. At 128 × 80, 32 spp, seed 42, relative linear RGB L2 was `1.06857756e-8` on CPU and `1.30090567e-8` on Metal. The new `1e-5` limit applies only to this comparison of independently rounded, transformed and baked data. No existing thresholds changed. Same-snapshot replay uses exact bytes.
- World and local representations gave identical converted scenes with the matching setting. Checked a non-overlapping smoothing mask, axes, units, scale policies, top and front views, shared map indices, missing or outside paths, a symlink, explicit relinking, invalid indices and malformed chunks. Verified analytic scene and selection distances, a 90° yaw with half-distance dolly, hidden geometry rejection and invalid controls. CLI and MCP discovery, dry runs, edits and exact raw replay passed even after deleting the registered sources and map files. The MCP server owns private revisions and cannot control a running app window.
- [Knot](../fixtures/knot.py) uses a continuous tube and a pedestal, 13,248 triangles and four material parts. In the [optional exchange test](../tests/studio_exchange.py) a separately installed Assimp 6.0.6 executable converted an original asymmetric tetrahedron into 3DS. Both readers found four faces, two assigned materials and Y-up bounds `[0,0,−2]` to `[1,3,0]`. In the other direction the Assimp CLI reported the same face and material counts for Knot with materials written before the meshes. An earlier version with materials following the meshes appeared there with a single default material. The independent bounds comparison uses `1e-5` absolute tolerance for the CLI's six-decimal single-precision output.
- The independent reader applied reciprocal master scale to Knot. Mote’s default multiply policy gives approximately 0.608 m width for a source width of 6.0835 at scale 0.1. Divide gives 60.835 m and matches the independent bounds. Ignore gives 6.0835 m. This is a convention choice. Verify a known physical length before rendering. Both the object positions and the fitted camera and lights scale, so the resulting image alone can hide the issue.

### Mac measurements

Two consecutive runs of the USD-enabled app, each in a fresh process without screenshot waits. Times in ms on the same machine. Stratified Metal, power sampling, depth 10, roulette 3, seed 42. Both static imports used the default world placement, Z up, multiply mode, metres, perspective camera and relative textures.

| Measurement | First run | Second run |
| --- | ---: | ---: |
| Atelier · first drawable after opening | 110.15 | 114.30 |
| Explore · first 32 spp, 640 × 400 | 86.03 | 128.80 |
| Explore · median of ten individual 2 spp updates | 8.23 | 7.74 |
| Explore · 15 rapid changes through 256 spp presentation | 545.80 | 810.96 |
| Fold · conversion including PNG and validation | 0.73 | 0.71 |
| Fold · open through first preview drawable | 338.07 | 325.96 |
| Knot · conversion and validation | 17.67 | 17.44 |
| Knot · open through first preview drawable | 326.82 | 319.77 |
| Studio · edit through render including 350 ms debounce | 381.44 | 375.39 |
| Studio · acknowledge cancellation of 65,536 spp job | 11.86 | 13.40 |

Navigation updates measure submission through main-thread publication. This excludes event polling and display latency. The burst test includes both deliberate waits, refinement and presentation. The final pose had yaw 15°, horizontal pan 0.08 widths and dolly 0.92. Its 256-sample RGBA32F matched the independently navigated CLI frame exactly, including the transition from two to 32 samples. Geometry remained identical while refining. Native mouse events picked the vase and moved the free camera. Reset reproduced the initial view. Leaving preserved the completed image and undo history.

| 960 × 600 Metal frame | spp | App times (ms) | CLI times (ms) | Matching raw files |
| --- | ---: | ---: | ---: | --- |
| Atelier | 1,024 | 1386.42 / 2750.14 | 1344.88 / 2759.47 | CLI |
| Fold | 32 | 66.37 / 335.82 | 81.07 / 86.43 | CLI and MCP |
| Fold, new camera | 32 | 80.19 / 109.63 | 126.50 / 121.35 | CLI |
| Knot | 32 | 65.50 / 62.66 | 114.32 / 117.74 | CLI and MCP |

The app measures render submission through publication, including queue wait and main-thread delays. The CLI column uses `render_ms`. Neither column includes conversion or encoding. Fold's slower completion included only 41.27 ms of GPU beauty commands. The cause of the remaining delay was not isolated. Peak child RSS before CLI comparisons was 480.1 / 486.7 MiB across the test sequence. This excludes some GPU allocations. Differences in caching, load and UI timing prevent general performance conclusions.

The [window tests](../app/AppChecks.swift) exercised malformed input, file scale and unit edits, top view, relinking, reset and acceptance. The saved Fold snapshot matched the CLI conversion. Framing instance 0 with yaw 25°, pitch −12°, pan (0.03, −0.04) and dolly 0.92 changed only the camera. Undo restored the original pose. The [Python driver](../tests/mac_app.py) checked the new frames alongside the prior CPU, Metal, adaptive, USD, optional layered, geometry, PNG and EXR comparisons. A clean source export without the optional SDKs passed `make -j5 HAVE_EXR=no test-app`, `python3 tests/interfaces.py --studio` and the separate exchange test.

Also ran `make -j5 test-cli-usd`, `make -j5 test-record`, `make -j5 test-viewer`, `make -j5 test-blender` and `make -j5 test-blender-ui` in this milestone. The upstream and Blender checks covered existing integrations. No new host importer was added. The original sphere and room controls retained their linear and RGB half checks. The independent `python3 bench/atelier.py --glaze` run reproduced stratified relative RMS L2 of 0.2327212, 0.1173118 and 0.0595088 at 32, 128 and 512 spp against 8,192 samples at 320 × 200. Four 720 × 450, 64-sample raw replays matched. The timings above preceded a layout-only change adding 34 points of height to the import sheet for warnings.

The evidence covers the authored models and a small independently exported static file. Other exporters, huge meshes, texture search beyond the source tree, general material conversion, animated scenes, full-screen use and assistive technology still need tests. No live DCC or remote session is required for this workflow.

## OBJ and glTF interchange

2026-12-24 on Apple M5 Max with 128 GiB, macOS 27.4 arm64, Xcode 27.3 (27C47), Apple Clang 21 with C++17, `-O2 -ffp-contract=off` and ARC, Swift 6.4.4 in Swift 5 mode with `-O`, Python 3.13.12, OpenEXR 3.5.5 and the existing optional OpenPBR build. See [import options](INTERFACES.md#obj-and-gltf-import) and [conversion policy](DESIGN.md#model-interchange). All source models, maps and geometry used here come from the [original generator](../fixtures/interchange.py) or [independent export test](../tests/studio_exchange.py).

```sh
make -j5 build/mote-render
python3 tests/interfaces.py --models
python3 tests/studio_exchange.py
make -j5 test
make -j5 test-app
make -j5 app-usd
python3 tests/mac_app.py
python3 tests/mac_app.py --launch-model
MOTE_CAPTURE=1 python3 tests/mac_app.py
python3 fixtures/interchange.py build/models
build/mote-render import-gltf build/models/Galleria.glb --view camera > build/elevation.mote
build/mote-render render build/elevation.mote --spp 1024 --seed 42 --output build/elevation
```

### Import correctness

- The [two-card test](../tests/model_import.py) compares Paper.obj and Cards.gltf to a separately constructed scene with a front camera, two area lights and two textured squares. With diffuse shading, 160 × 100, stratified 32 spp and seed 42, both imported RGBA32F films matched the reference byte for byte on each backend. This checks map orientation, tint, indexed corners, unit scale and framing. The two backend references are separate.
- Cards uses a single mesh with two instances, a parent translation and a child matrix. World bounds were (−1, −0.5, 0) to (1.25, 0.5, 0). After parent scale (2, 3, 1) and a 90° Z rotation they were (−4, −0.5, 0) to (−1, 4, 0) within 1e−10. Non-indexed strip and fan indices matched the expected winding sequence. The perspective camera produced 900 × 600 at eye (0.125, 0, 3) with vertical half-span tan(0.27).
- External, Base64 and GLB encodings of Cards produced equal snapshots and identical raw films. The JPEG check encoded the generated grid using macOS `sips` and verified identical external and embedded texture data plus a change from PNG. The encoder output has no fixed byte expectation across OS versions.
- OpenPBR map factors 0.75 and 0.8 multiplied by raw blue 255/255 and green 64/255 agreed with independently supplied constants. Relative linear RGB L2 was 6.1823e−8 on CPU and 6.7472e−8 on Metal. This new check permits 1e−6 for separate float rounding of the texture sample and product. The diffuse reference and storage replays require exact equality. No existing thresholds changed.
- The five-corner concave OBJ produced three triangles of total area 2.5 in either winding. Tests cover negative indices, authored and area-weighted normals, flat shading, numeric sRGB decoding, missing maps, a symlink, relinking, invalid indices and malformed files. glTF cases include truncation, accessor overrun, cycles, bad quaternions, unknown required extensions, skinning, invalid URIs and missing buffers.
- After startup and discovery the test removed the original files. MCP defaults, invalid settings, report readback, edits and dry runs all worked on the frozen catalogue. Custom settings matched CLI films exactly. Relinking sRGB colour or the separate raw packed slot changed the render and revision zero still reproduced the original. The first combined suite exposed a temporary output name shared with a MaterialX test. Model tests now use an isolated subdirectory and the full rerun passed.
- Separate Assimp 6.0.6 CLI exports from a two-material tetrahedron matched Mote and Assimp bounds (0, 0, 0) to (1, 2, 3) with four faces. Both glTF encodings produced the same 128 × 80, 32 spp Metal diffuse film. The 3DS axis and master scale comparisons also passed. This is a small independent exporter check. It does not establish equivalence with arbitrary DCC exports.

### Import preview and frame timings

Two sequential, separate launches of the USD-enabled local bundle without screen capture or concurrent benchmark runs. The [window harness](../app/AppChecks.swift) first exercised the existing examples and 3DS navigation checks. Measurements therefore include a warm renderer. Each column gives run 1 / run 2 in milliseconds. Import measures conversion and validation. Drawable measures opening the sheet through presentation of the 480 × 300 Metal preview at 32 spp, including that conversion and UI time. Final frames use 960 × 600, 32 spp, seed 42, the default perspective view, stratified sampling, power light selection and geometry passes. App total measures render request to publication. GPU measures beauty command time. CLI uses render_ms. Final render times exclude import and file output.

| Model | Import | Drawable | App total | GPU | CLI |
|---|---:|---:|---:|---:|---:|
| Arcade.obj | 12.35 / 10.52 | 327.64 / 319.55 | 62.47 / 62.63 | 20.77 / 14.54 | 112.15 / 106.62 |
| Cards.gltf | 0.73 / 1.18 | 313.79 / 317.34 | 144.54 / 320.91 | 127.32 / 158.23 | 205.12 / 164.22 |
| Galleria.glb | 2.39 / 2.56 | 319.60 / 318.54 | 279.68 / 285.34 | 253.21 / 261.74 | 331.07 / 328.10 |

Arcade and Galleria share 5,640 triangles, six meshes and five materials. Arcade is diffuse. Galleria uses OpenPBR and analytic normals on the two spheres. Cards has four instanced triangles with two sampled images. The different shaders and image coverage preclude a speed ranking by file format. Cards took 320.91 ms in the second run including 158.23 ms of GPU beauty commands. The extra latency was not isolated. Peak child RSS before CLI comparisons was 484.4 / 483.8 MiB across the two app sequences. This excludes some GPU allocations and does not isolate importer memory. Render cancellation in the existing Studio test took 5.90 / 7.43 ms. Import cancellation latency remains unmeasured.

The app changed OBJ normals and colour space, replaced the card textures, switched to native shading and restored the packed map on return to OpenPBR, then exercised Galleria’s Elevation camera. Reset restored each preview byte for byte. The three accepted snapshots matched CLI JSON. Each final RGBA32F matched both the CLI and MCP. The [driver](../tests/mac_app.py) also verified the Studio geometry, PNG and EXR comparisons. A separate capture run produced eleven window images. Inspected the model sheets, the 1,024 spp view from the GLB camera, the control previews and RGB half EXR channels. All generated assets and captures remain local.

The timing runs preceded a first-launch UI fix. Opening Galleria through macOS document services showed an empty inspector behind the import sheet. The window now hides empty scene controls until a document is loaded. The separate `--launch-model` run dismissed the initial GLB sheet, rendered Atelier and completed the remaining workspace and replay tests. A cancellation with an existing document retains that document.

From a clean source export without optional SDKs, `make -j5 HAVE_EXR=no test-app`, `python3 tests/interfaces.py --models` and `python3 tests/studio_exchange.py` passed. The baseline uses native shading. Also passed `make -j5 test-cli-usd`, `make -j5 test-record`, `make -j5 test-viewer`, `make -j5 test-blender` and `make -j5 test-blender-ui` on the normal build with OpenUSD 26.05 and Blender 5.3.1. These checks cover the existing bridges. The model importers run in the standalone workspace, CLI and MCP.

Sphere and room relative linear L2 were 0.00005036 and 0.00000104. The half EXR checks passed for 64,000 and 19,200 pixels. `python3 bench/atelier.py --glaze` gave relative RMS L2 0.2327212, 0.1173118 and 0.0595088 at 32, 128 and 512 spp against 8,192 spp at 320 × 200. All four 720 × 450 replays at 64 spp matched. The convergence run overlapped the separate screen capture run, so its timing is excluded.

Open work includes larger production files, memory pressure, more exporters, alpha, normal maps, original light rigs, deformation and animation. Neither identical input mappings nor film replay within Mote establish visual parity with another renderer.

## Render presets and material editing

2026-12-25 · Apple M5 Max, 128 GiB, arm64 macOS 27.4, Xcode 27.3, Apple Clang 21 `-O2 -ffp-contract=off` with ARC, Swift 6.4.4 in Swift 5 mode `-O`, Python 3.13.12, layered build with OpenEXR 3.5.5. Local wall times include scheduling and other work on the machine. Timings below are observations, never test thresholds.

- `python3 tests/interfaces.py --presets` and `make -j5 test` passed. [The preset suite](../tests/presets.py) covers all 14 settings, four defaults, changed output, explicit overrides, invalid combinations, completed job capture, immutable names, dry runs, replacement, deletion, restart and disk changes. Studio at 96 × 72, 16 spp, seed 4294967295, independent, uniform, depth 6, roulette 5, minimum 3, pilot 7, noise 70 per mille and all passes matched byte for byte between CLI and MCP for each backend separately.
- `make -j5 test-app` exercised the real window. Studio preset write, read and apply took 0.96 ms. 192 × 144 Metal at 24 spp maximum, seed 151, independent, uniform, depth 8, roulette 4, minimum 3, pilot 8 and noise 50 per mille took 23.77 ms total. After switching presets and resetting, re-rendering the opt-in scene and settings from **Render Set** reproduced all seven files byte for byte. The default export omitted source. An existing folder survived repeat export. Invalid and duplicate presets left the active shot intact. The harness uses an isolated library.
- Cards and Galleria at 960 × 600, 32 spp Metal, seed 42, geometry passes. Edited linear base colour (0.06, 0.34, 0.78), metalness 0.25, roughness 0.58, coat weight 0.65, thin wall enabled and tangent (1, 0, 0). Validation with debounce took 69.03 and 72.59 ms. Total renders took 149.32 and 219.04 ms. Films changed from the originals. Independent MCP edits of the source graphs matched both saved snapshots and both raw app and CLI films. The mapped graph retained its links. Zero tangent rejected, reset, undo, redo and a simultaneous preset change passed. The test checks 41 exposed sockets and exercises six, with no claim of general graph editing.
- On Studio, 640 × 480 Metal with a 65,536 spp request, **Keep Rendering** preserved the active job. **Stop & Explore** reached the first free view in 22.89 ms after sheet dismissal. Returning preserved the previous 128 spp image and the requested budget. No sample resumption.
- `make -j5 test-cli-usd`, `make -j5 test-record`, `make -j5 test-viewer`, `make -j5 test-blender`, `make -j5 test-blender-ui` and `python3 tests/studio_exchange.py` passed in their isolated environments. Original sphere, room, thin lens and fog relative linear L2 were 0.00005036, 0.00000104, 0.00000030 and 0.00000040. Both previews and RGB half EXR headers checked. `python3 bench/atelier.py --glaze` at 320 × 200 versus 8,192 spp returned RMS relative L2 0.2327212, 0.1173118 and 0.0595088 at 32, 128 and 512 spp. Median Metal times 103.944, 357.312 and 1,455.253 ms. No error limit changes.
- `make -j5 app-usd`, `python3 tests/mac_app.py --launch-model` and `python3 tests/mac_app.py --field` passed, including a real USD render. A clean index export with `make -j5 HAVE_EXR=no test-app` also passed. A supplementary screen capture run lost access to a window mid-run. The complete in-app checks and file comparisons passed independently of capture.

### Large scene framing

`python3 fixtures/interchange.py build/models --field` generates Field. `python3 tests/mac_app.py --field` opens it separately. One indexed 2,208-triangle mesh, 512 transformed instances, 1,130,496 instanced faces. The 960 × 600, 32 spp Metal image with seed 42 and geometry passes matched CLI and MCP exactly. Scene fit with 11° yaw and object 245 matched CLI camera records. Two launches per version, each with ten successive scene fits plus 1° yaw at 640 × 400.

| Observation | Before | Cached |
|---|---|---|
| Main-thread median per fit and submission, ms | 2.643 / 2.616 | 0.039 / 0.042 |
| Worker through UI publication at 2 spp, median ms | 9.63 / 9.21 | 10.00 / 9.40 |
| Explore entry, ms | 117.29 / 119.57 | 105.67 / 110.76 |
| GLB conversion, ms | 9.25 / 9.44 | 9.58 / 9.41 |
| Peak child RSS, MiB | 289.0 / 289.0 | 298.5 / 288.5 |

The timing reduction applies to main-thread framing. Worker times exclude drawable presentation and show no reliable improvement. This measures repeated geometry and pre-displacement bounds. Large unique meshes and displaced bounds need separate checks.

## Large scene interchange

2026-12-25 · Same Apple M5 Max and Xcode build as [the preset tests](#render-presets-and-material-editing). Optional external evaluator Blender 5.3.1 arm64, build `6dba84d904e6`, with its own Python and NumPy. See [import controls, route selection and limitations](INTERFACES.md#blender-scene-import). The Blender path is an explicit local conversion step. All the images below were traced by Mote. No DCC SDK enters the core.

### Public controls and regressions

- `make -j5 test-exchange` generated ten versions of an original eight-triangle scene in a separate factory-startup process. BLEND, FBX, Alembic, USD, USDA, USDC, USDZ, OBJ, PLY and STL all retained the triangle count and expected metre bounds to within 0.00001 m. Conversion took 681–838 ms per file including startup on one run. Metal rendered nonempty beauty and geometry for each at 96 × 72, 8 spp, seed 42. USD, USDZ and USDC matched exactly in raw beauty. A separately registered Blender file was removed after MCP startup. Selecting camera 2, the supported source light and clay in MCP matched the CLI snapshot, raw RGBA and geometry for CPU and Metal separately. The original revision replayed unchanged. Invalid variants, fit and dry run checked. The same test passed in a clean index export built with `HAVE_EXR=no` and without layered shading.
- `python3 tests/interfaces.py --packed` checks packed and JSON geometry equivalence, malformed base64 and zlib, short and trailing streams, bounds, indices and oversize declarations. A shifted five-pixel camera clips two foreground lights at 1.5 m. The oblique light lies more than 1.5 m along the ray but only 1 m down the optical axis. Both backends returned the expected background IDs and 2 m depths. MCP exercises zero default, 50 m cutoff, invalid edits, camera navigation and reset with raw beauty and geometry checks. Use a fresh MCP session for these submissions to retain the original job cap.
- `make -j4 test` passed. Sphere, room, thin lens and fog relative linear L2 remained 0.00005036, 0.00000104, 0.00000030 and 0.00000040. Inspected PNGs and RGB half EXRs. `make test-cli-usd`, `make test-record`, `make test-viewer`, `make test-blender`, `make test-blender-ui`, `make test-app`, `make app-usd` and `python3 tests/mac_app.py --launch-model` passed. The two Hydra targets require system libz for their snapshot bridge. Rebuild old plug-ins and shaders together. No change to the reference thresholds.

### Private interior test

An operator-provided interior came in four compatible representations. The inputs, snapshots, texture data, renders and window images are local only. No redistribution rights are inferred. A separate C4D document and a RAR containing MAX data were outside the readers tested. Source OBJ referenced an unsuffixed material library while both downloaded files had a numeric suffix. The temporary alias kept the originals intact.

Each conversion began with 234 evaluated mesh objects and 6,827,335 triangles. All produced 326 mesh parts by material and 6,827,175 triangles after discarding 160 collapsed or sub-threshold faces. No polygon reduction. Bounds spanned about 9.905 × 5.082 × 13.495 m. Eight perspective cameras survived BLEND, FBX and USDC. OBJ had no camera. Counts and timings cover this one file set.

| Input | Source MiB | Snapshot MiB | CLI import with report, s | Selected view | Load ms | Render ms including load | Total ms |
|---|---:|---:|---:|---|---:|---:|---:|
| BLEND | 413.6 | 94.65 | 5.94 | Active camera 2 | 683.48 | 1,153.59 | 1,219.24 |
| FBX | 180.9 | 75.18 | 4.64 | Camera 2 | 504.04 | 912.23 | 980.43 |
| USDC | 420.4 | 75.03 | 4.85 | Camera 2 | 512.46 | 939.45 | 1,003.78 |
| OBJ | 573.5 | 74.65 | 5.97 | Fitted exterior | 508.42 | 879.52 | 917.08 |

One run per format using `import-scene FILE --report` then a frozen variant and `render` at 512 × 512, 32 spp, seed 42, stratified Metal, depth 10, power selection, geometry and all formats. The square test films preserve the imported spans. The converted FBX and USDC camera aspects differed from the BLEND film. The fit sees the outer walls of the enclosed OBJ. Do not use these unaligned images as a numerical comparison.

For a matched view, replace all materials with RGB 0.55 diffuse, use the identical active Blender camera, 1.27 m axial near clip and one preview light in each snapshot. Keep 512 × 512, 32 spp and all other controls unchanged. Compare the original linear RGB and pinhole axial depth planes with BLEND before tone mapping.

| Format | Relative RGB L2 | Median absolute depth error | Pixels within 1 mm |
|---|---:|---:|---:|
| USDC | 0 | 0 m | 262,144 / 262,144 |
| FBX | 0.00393167 | 0.0000002384 m | 262,144 / 262,144 |
| OBJ | 0.01339099 | 0.0000004768 m | 262,142 / 262,144 |

These are measured differences on one view. The readers all used the same Blender evaluation process. They do not establish equivalence of the original shaders, lights or USD render delegates.

`python3 tests/mac_app.py --exchange FILE.blend` exercised the load prompt, preview, camera change, reset, acceptance, Metal rendering and saved-scene replay. The active 960 × 960 frame at 32 spp took 1,696.88 ms after conversion, with 892.37 ms of GPU work. Conversion took 5,376.99 ms. Peak child RSS was 1,786.7 MiB. Initial stdio startup exceeded the 10 s client timeout when piping the 95 MiB conversion through a text buffer. Streaming the archive to local disk and avoiding duplicate validation brought one run to 7.93 s. Using `--blender-scene` and `--max-scene-mib 128`, the MCP variant matched the CLI 512 × 512 raw beauty and geometry byte for byte. Startup cost depends on machine load and scene size.

**Lighting and materials.** The BLEND preview used 19 packed base colour maps. External images referenced by other versions were unavailable on this route. The active camera initially looked at a wall until the imported axial clipping plane was honoured. Only one of six source lights translated. Its 480 × 480, 64 spp render was nearly black with opaque approximations of the glazing. A separate private lighting study used three manually placed rectangular lights, the same camera, 1,024 × 1,024 Metal, 1,024 spp, seed 42, depth 10 and geometry. One run under concurrent test load took 39.65 s including output, with 37.67 s in beauty commands and 651,201,088 bytes of acceleration structures. Inspected the image and checked the RGB half EXR and geometry EXR. This study is relit and has simplified materials. No source-lighting parity claim.

### Ordering and large-scene replay

Blender's FBX reader returned the same set of mesh records in different orders. The adapter now sorts the evaluated parts before numbering them and remaps material and image bindings. Two fresh FBX conversions produced byte-identical archives. The generated FBX test now compares both complete conversions. Snapshot IDs remain local to a conversion. The order of evaluation can still matter at the image and light limits.

The first 960 × 540, 32 spp Metal app and CLI replays differed at two FBX pixels and one USDC pixel. Four fresh CLI renders of the very same saved FBX snapshot produced three distinct raw beauty files with identical geometry. Requesting fast acceleration builds still produced two different images over ten trials. That experimental setting was discarded.

After sorting, repeated the app's exchange checks with the default cameras at 32 spp, seed 42, depth 10 and preview lighting. BLEND (960 × 960), FBX (960 × 540) and OBJ (960 × 600) matched their saved-scene CLI renders byte for byte. All four geometry films matched. USDC (960 × 540) failed the strict beauty check at one pixel, maximum component difference 1.19209e−7 and linear RGB relative L2 4.96917e−10. The test reports the pixel count and first indices without changing the acceptance criterion. The BLEND MCP recheck took 7.56 s to initialise and matched both 512 × 512 films.

## Stable Metal hit order

2026-12-25 · Apple M5 Max, macOS 27.4, Xcode 27.3, Python 3.13.12. The [Stable option](INTERFACES.md#hit-order) addresses the [large-scene replay discrepancy](#ordering-and-large-scene-replay) without changing Fast defaults. The CPU reference already compares equal-distance hits by snapshot order. On a frozen FBX, enumerating candidates without committing yielded one raw image over six trials. Committing the nearest candidate during enumeration produced two images over eight trials. Bounding the search by the hardware hit and keeping all ties yielded one over eight. See the [algorithm](DESIGN.md#equal-distance-triangle-hits).

Run `python3 bench/hit_order.py FILE.mote` on a snapshot saved from the app. Four fresh processes per mode alternate order at 32 spp, seed 42, depth 10, stratified sampling, power light selection and geometry outputs. The table records median CLI render time before output encoding and summed beauty GPU command time, in milliseconds. The counts compare complete raw RGBA files within each mode. Each geometry film had one unique result across repetitions in its mode.

| Snapshot | Film | Fast render / GPU | Stable render / GPU | Unique RGBA Fast / Stable |
|---|---:|---:|---:|---:|
| FBX | 960 × 540 | 1,307.48 / 267.51 | 1,487.41 / 493.80 | 2 / 1 |
| USDC | 960 × 540 | 1,094.23 / 136.76 | 1,238.64 / 326.42 | 3 / 1 |
| BLEND | 960 × 960 | 2,240.00 / 900.43 | 3,284.61 / 1,842.56 | 1 / 1 |
| OBJ | 960 × 600 | 1,060.13 / 5.19 | 1,094.84 / 8.20 | 1 / 1 |

These are private interior snapshots with preview lighting and default views. OBJ has no camera and sees the exterior. Other tests ran concurrently, so these timings describe this run only. An earlier grouped run measured USDC at 1,100.23 and 1,255.68 ms respectively. Four identical replays on one machine do not establish universal bitwise reproducibility. Keep Fast for throughput and explicitly choose Stable for sensitive comparisons.

- `python3 tests/interfaces.py --hits` passed on 64 coincident triangles, eight per instance over eight instances. CPU and both basic and measured Metal kernels returned the lowest object, material and primitive IDs, with identical basic beauty on repeat.
- `python3 tests/mac_app.py --exchange FILE` now renders Fast, switches to Stable, saves the scene and compares Stable app and CLI linear beauty and geometry byte for byte. All four private sources passed. The BLEND variant also matched the Stable preset via MCP at 512 × 512 after 7.82 s server startup. Two separate Stable CLI runs each of Jade and `python3 fixtures/glaze.py` at 160 × 120, 32 spp, seed 42 and all AOVs reproduced the same raw RGBA, geometry and statistics.
- `make -j5 test`, `make test-exchange`, `make test-app`, `make app-usd`, `MOTE_CAPTURE=1 python3 tests/mac_app.py --launch-model`, `make test-record`, `make test-cli-usd` and `make test-viewer` passed. All 15 controls round-tripped via CLI, MCP and presets. Verified older presets without hit order resolve to Fast. The sphere, room, lens and fog relative linear L2 values were 0.00005036, 0.00000104, 0.00000030 and 0.00000040. Inspected the sphere and room previews, RGB half EXR checks, import sheet, completed render and preset sheet. No thresholds changed.
- An isolated source export without local SDKs passed `make -j5 HAVE_EXR=no test app`, `make -j5 HAVE_EXR=no test-exchange` and `python3 tests/mac_app.py`. EXR checks were skipped there. Stable MCP startup for the private BLEND took 7.82 s with a 128 MiB scene budget.

## Mac release readiness

2026-12-25 · Inspected local arm64 source revision `1a4ce0a` on macOS 27.4 with Xcode 27.3 and Python 3.13.12. The [public releases page](https://github.com/lucasjbyoung/MoteRenderer/releases) and public releases API returned no published releases. `git ls-remote --tags origin` listed no tags. This is a snapshot of public state.

- `plutil -p build/Mote.app/Contents/Info.plist` reported version 0.1, build 1. `codesign --verify --strict build/Mote.app` passed local verification. `codesign -dv build/Mote.app` identified an ad hoc signature without a team identifier.
- `otool -L` on the main executable found six Homebrew library paths for OpenEXR and Imath. The optional USD helper also linked to Homebrew TBB. `otool -l` showed its USD library search path inside the local SDK build. The [Blender conversion path](../src/scene_import.h) expects the separately licensed script in the checkout.
- No updater or feed is configured. This inspection did not exercise installation on a second Mac, signing for distribution, notarisation or an upgrade. See the [first-release checklist](../ROADMAP.md#mac-releases-and-updates).
- The documentation review included a fresh `make test` run. The MCP checks covered all 15 standalone render settings. Inspected the two previews and RGB half EXR outputs. The sphere, room, lens and fog relative linear L2 measurements reproduced the [previous results](#stable-metal-hit-order). These tests exercise the renderer only.

## Source daylight and glazing

2026-12-25 · Apple M5 Max, 128 GiB, arm64 macOS 27.4, Xcode 27.3, Apple Clang 21, Python 3.13.12, OpenEXR 3.5.5 and Blender 5.3.1 (6dba84d904e6). This extends [large scene interchange](#large-scene-interchange) and the native CPU and Metal [light models](DESIGN.md#analytic-emitters). The public tests author their own data. External sources, charts, snapshots, captures and reference films stay private.

### Independent controls

- `python3 tests/interfaces.py --daylight` exercises [point, sun and emission cases](../tests/daylight.py) on both backends. A near-axial 16 × 16 Lambert receiver has red albedo 0.5. Point intensity 9π at three metres and a sharp sun of irradiance π both returned 0.5. Doubling the distance returned 0.125. At 256 spp a 1.2 m sphere returned 0.499857 and a 0.85 radian disk 0.499871 on each backend. The finite tests allow 0.001 absolute error for sampling. Two overlapping solar disks above a constant sky returned 8.5. A half-metre bulb returned red 36 and axial depth 1.5 m. A packed HDR emission texture times its RGB gain produced (2, 1, 3) without an analytic lamp.
- A shadow-transparent ideal pane originally admitted direct light and a second refracted contribution after a diffuse scatter. This raised the interior mean and generated rare bright samples. With the explicit override, direct RGB through a two-interface pane now matches the open control byte for byte on CPU and Metal. Primary rays still see Fresnel losses at the two interfaces. The test checks the transmitted fraction against (1 − F₀)² within six binomial standard errors. Ordinary glass retains refractive paths.
- Discovery, defaults, non-default changes, invalid inputs, immutable revisions and direct CLI versus MCP output passed. The test includes negative radiance, invalid direction, malformed packed arrays, index wrap and map edits. `make test-exchange` retained ten mesh formats and added a second Blender scene with glass, a white transparent shadow branch, a packed image feeding a vector operation, a point, a sun, a rectangle and a World. A centre texel expected (0.5, 1, 4) after scaling. The external chart permits 0.005% relative error for the float EXR and colour round trip. Exact native film replay is required independently. Removing the originals after MCP registration still gave matching snapshot and raw Metal output.

### Private interior comparison

Selected the active perspective camera (2 of 8, 1.27 m axial near clip) and **Source** lighting with **Mapped** materials. The converted scene contains 234 mesh objects, 326 parts, 6,827,175 triangles and 98 materials. It omits four curves and 160 degenerate or sub-threshold faces. The earlier source route retained one rectangle, opaque glazing and 19 maps. The new conversion retained the rectangle, three suns, two points, a constant World, nine dielectric parts including four shadow overrides, 60 base-colour charts at 128² and one 512² HDR emission chart for the exterior. Repeating the import produced an identical 117,801,206-byte Source snapshot. A separate preview archive conversion took 8.59 s under load. The 128 MiB file and 512 MiB expansion limits are unchanged.

The independent Blender Cycles reference used the original scene, CPU, 10 threads, 384 × 384, 512 spp, source bounce limits (maximum 12), adaptive sampling and denoising off, compositor and sequencer off. Read the full float EXR as top-down linear RGBA32F. No AgX, exposure correction, tone mapping, clamping, image registration or brightness fit entered the comparison. Mote used Metal, 384 × 384, 512 spp, depth 10, roulette 3, seed 42, Fast hits, stratified sampling, power light selection and geometry. Rebuilt `7f72468` separately to reproduce the prior import and render. Both comparisons use the new pinhole ID mask of shadow-transparent dielectric parts, independent of pixel brightness.

| Region | Pixels | Prior mean absolute RGB error | New error | Reduction | New relative L2 |
|---|---:|---:|---:|---:|---:|
| Full frame | 147,456 | 0.315332 | 0.118845 | 62.3% | 0.2990 |
| Glazing | 10,806 | 2.695496 | 0.508007 | 81.2% | 0.1907 |
| Outside glazing | 136,650 | 0.127113 | 0.088071 | 30.7% | 0.7895 |

Run `python3 bench/daylight.py SCENE.mote REFERENCE.rgba BEFORE AFTER` with the new snapshot, independent top-down linear RGBA32F film and the two raw render folders. The [comparison](../bench/daylight.py) checks dimensions and selected settings. Independently match cameras and colour spaces. Before correcting the shadow override, full-frame error was 0.160067 and error outside the glazing was 0.131216. Changing to uniform selection alone produced 0.160635 and 0.131820. The windows account for much of the overall improvement. Differences in material response, bounce limits, texture filtering, visibility and Monte Carlo noise remain. This single noisy reference cannot establish production parity or a cross-renderer speed ratio.

### Performance and replay

The local 1,024 × 1,024 Source render used 4,096 spp and the same seed, depth and sampler. It took 151.85 s including output with other tests running. The beauty dispatches reported 148.59 s in 1,366 commands, the acceleration structures 651,201,088 bytes and texels 26,563,600 bytes. Inspected the PNG, RGB half EXR and geometry channel layout. EXR readback passed with peak 15.7656 and maximum half conversion error 0.00388145. The rug, upholstery and small specular details still differ visibly. No denoiser was applied.

In a separate timing run after the other GPU benchmarks, used clean source exports with `HAVE_EXR=no`, raw output and geometry at 384², 512 spp. Launched each CLI three times in order old, new, new, old, old, new. The median render including load and setup rose from 3.657 to 5.986 s. The corresponding median beauty GPU times were 2.474 and 4.692 s. The new conversion adds five lights, the World, more than four times the texel storage, split shadow queries and transmissive paths. These are different workloads. Fast hit order differed from the initial new frame by up to 2.96 × 10⁻⁸ relative RGB L2. Use Stable to compare equal-depth hits exactly.

For a time budget comparison, add `--time-budget-ms 4000` to the comparison command. This allows different sample counts and checks both reported render times against the budget, including loading and setup but excluding conversion and output. Repeated the six-run order at 512 spp before and 224 spp after. Median times were 3.595 s (3.566–3.864) and 3.283 s (3.272–3.530). The new frame's mean absolute error was 0.121528, down 61.5%. Outside the glazing the new error was 0.090962. This used the same independent reference and no denoising.

Timings varied markedly between batches. In a separate three-way check with three runs each, the old snapshot at 512 spp took a median 2.083 s in the prior renderer and 2.096 s in the new renderer. The new snapshot at 256 spp took 2.197 s and gave 0.121219 error. This isolates the cost of the changed workload from the baseline kernel on that scene. Avoid inferring a general speed ratio across batches.

- `make -j5 test` passed including layered and baseline scene controls, furnace, CLI, MCP and all 15 render settings. Sphere, room, lens and fog relative linear L2 were 0.00005036, 0.00000104, 0.00000030 and 0.00000040. Inspected sphere and room PNGs and RGB half EXRs. `python3 tests/interfaces.py --minify --stress` matched 32 repeats each for trilinear and anisotropic4 through smooth glass.
- `python3 bench/lights.py` retained the independent 64-rectangle quadrature control. At 512 spp the relative RMS errors were 0.2246364 uniform and 0.0054560 power, median GPU 31.40 and 33.88 ms respectively. `python3 bench/atelier.py --glaze` gave relative RMS errors 0.2327212, 0.1173118 and 0.0595088 at 32, 128 and 512 spp against 8,192 spp. Four 720 × 450 films at 64 spp matched exactly. Background work overlapped these timings.
- `make test-record` including Hydra primvars, `make test-cli-usd`, `make test-viewer`, `make test-blender` and `make test-blender-ui` passed for the existing supported fixtures. These tests do not establish new USD lamp translation, Houdini or Maya support.
- `make test-app`, `make app-usd`, `MOTE_CAPTURE=1 python3 tests/mac_app.py --launch-model` and the separate `--exchange FILE` run passed. Inspected the Source sheet and sun controls. At 960² and 32 spp the Stable app and CLI float beauty and geometry agreed byte for byte. The Source session reported 8.32 s conversion and peak child RSS 3,164 MiB while other tests ran.
- A private stdio run with `--blender-scene FILE --max-scene-mib 128` selected camera 2, mapped shading and source lighting. Rendered the frozen revision with Metal Stable at 512², 32 spp. Paged float beauty and geometry matched an independent CLI exactly. The 10 s test-client initialization deadline expired once under simultaneous load. The isolated repeat initialized in 8.12 s without changing the deadline. Large source evaluation happens before MCP initialization. Register a prepared snapshot with `--scene` when conversion time matters.
- An isolated source export without optional SDKs passed `make -j5 HAVE_EXR=no test app`, `make HAVE_EXR=no test-exchange` and `python3 tests/mac_app.py`. OpenEXR output checks were skipped only in that build. The optional external Blender process used its own OpenEXR support for the temporary charts.

## Imported corner normals

2026-12-25 · M5 Max, macOS 27.4, Xcode 27.3 and Blender 5.3.1. `make test-exchange` generated a mirrored plane at scale (−2,1,1) with two custom normals per shared edge. The test checks the sign of the winding and both transformed directions (X/Y ratios ±0.375 within 0.001 for Blender’s custom normal storage). Changing Source to Flat changed the Metal beauty and left all geometry bytes unchanged. The frozen MCP variants matched CLI snapshots after removal of both originals. Invalid normal modes were rejected.

The private daylight scene preserved normals on 326 parts. Raw Blender evaluation and packing took 13.48 s including process launch. Repeated UV values compressed losslessly from 65 to 13.35 MiB of expanded vector data. The source archive's packed arrays expand to 307.73 MiB. The emitted Source snapshot occupies about 169 MiB, above the prior 128 MiB file cap. Increased the file cap to 256 MiB for the app, CLI and opt-in MCP maximum, retaining 512 MiB for packed expansion and 8 MiB for the default MCP session. This is a memory tradeoff. Individual CPU and GPU copies add overhead.

At 384², 512 spp, Metal Fast, seed 42, depth 10 and source lighting, the same Cycles reference gave mean absolute linear RGB error 0.118845 Flat and 0.122224 Source. Outside the glazing it rose from 0.088071 to 0.091764. The pinhole geometry films matched exactly. Single render times including loads were 5.75 and 7.97 s with concurrent work. Source retains authored information but the existing bounded shading-normal correction can lose energy. There is no measured overall error improvement here.

`make -j5 test`, `make -j5 app-usd` and the isolated `MOTE_CAPTURE=1 python3 tests/mac_app.py --exchange FILE` passed. Inspected sphere and room previews and EXR headers. The UI source evaluation took 15.07 s and peak child RSS was 5,132 MiB. Stable app and CLI results matched exactly for both beauty and geometry at 960² and 32 spp. Use a client startup timeout appropriate for conversion or register a precomputed snapshot.

## Source images and Principled materials

2026-12-25 · same M5 Max, Xcode 27.3 and Blender 5.3.1. In `make test-exchange`, all 3,591 RGB texels of a 513 × 7 authored sRGB pattern survived both linked and packed paths exactly. Removing the external file produced a named loss. A second fixture exercised independent colour and roughness connections, metalness and IOR, CLI and frozen MCP variants. The root daylight controls measured mean linear RGB (0.25, 0.99607844, 0) from bytes and (2, 1, 3) from half on CPU and Metal within 1e−5. Malformed sizes, unknown encodings, delta on pixels and infinite half failed validation.

Re-evaluated the same private interior. The isolated conversion took 14.50 s, peak process RSS 4,367,548,416 bytes. The 236 MiB frozen evaluation produced 242 MiB snapshots. Of 79 textures, one direct 1771 × 2663 original qualified. The remainder were 59 colour, one emission and 18 roughness charts. 88 of 98 materials had Principled bindings. Many textures rely on group outputs or coordinates that preclude direct substitution.

Use `build/mote-render import-scene FILE --lighting source --shading mapped` and repeat with `openpbr`. Render each snapshot with `--width 384 --height 384 --spp 512 --format all --aovs geometry` and a fresh output directory. Compare against the same independent Cycles reference with `python3 bench/daylight.py SCENE.mote REFERENCE.rgba PREVIOUS_DIR CURRENT_DIR`. Seed 42, Metal Fast, depth 10, source normals. Single timings include scene setup and may vary with other work.

| Material variant | Render s | Linear RGB MAE | Glass mask | Other pixels |
|---|---:|---:|---:|---:|
| Mapped | 6.745 | 0.122151 | 0.505965 | 0.091800 |
| OpenPBR | 26.180 | 0.126576 | 0.511935 | 0.096103 |

Higher chart resolution made a small difference from 0.122224 with Source above. OpenPBR was visibly noisier and cost 3.88× here. Keep it opt-in. Neither experiment isolates BRDF agreement. Finite sampling, missing normals from shader graphs, differences in lights, chart projection and the reference’s own noise confound that comparison.

The app check with `python3 tests/mac_app.py --exchange FILE` took 15.27 s to convert, 2.43 s for Fast and 2.54 s for Stable (960², 32 spp). Peak child RSS 5482 MiB. Stable raw colour and geometry matched the standalone CLI byte for byte.

Ran `make -j5 test`, `make test-blender`, `make test-blender-ui`, `make -j5 app-usd` and inspected PNG and EXR controls. The isolated viewport edit test passed. In a fresh indexed copy without optional SDKs, `make -j5 HAVE_EXR=no test app` and `make HAVE_EXR=no test-exchange` completed the native fallback and ten-format tests.

## Display views and denoising

2026-12-25 · M5 Max, macOS 27.4, Xcode 27.3. The optional [finish job](INTERFACES.md#finish-a-render) ran through stock Blender 5.3.1, PyOpenColorIO 2.5.0 and Open Image Denoise 2.5.0. No changes to render samples or the original linear output.

- `make test-finish` exercised a 160 × 120 Metal Studio render at 8 spp against 512 spp, same seed 42 and depth 10. Linear mean absolute RGB error was 0.003150 raw, 0.001472 with CPU OIDN and 0.001478 with Metal OIDN. The +1 EV Standard ramp matched analytic sRGB within one byte. Default AgX kept the raw frame bit exact. Khronos PBR Neutral at −0.75 EV with 25% CPU denoising matched the independently mixed film within 1e−5 and the MCP job byte for byte. Tested discovery, stale source rejection, invalid options, cancellation and separate output reads.
- For the private Mapped interior use the [source image settings](#source-images-and-principled-materials) at 32 and 512 spp, `--format raw`, then time `build/mote-render finish LOW --denoise DEVICE --output NEW` and compare `build/mote-render compare HIGH NEW`. Default AgX at zero exposure. The table compares scene-linear output before the display transform. Wall time includes a fresh process. The original scene and reference both use Metal Fast.

| 384² processing | Wall s | Filter ms | View ms | Linear RGB RMSE vs 512 spp |
|---|---:|---:|---:|---:|
| Off | 0.80 | — | 23.47 | 0.112945 |
| CPU | 0.91 | 44.52 | 25.57 | 0.064840 |
| Metal | 0.98 | 145.05 | 22.92 | 0.064860 |

The first separate Metal filter probe took 2708 ms. Startup, compilation, working set and cache state matter. The larger Mapped 1024² at 2048 spp took 114.50 s to render and 1622 ms for the Metal filter. A 768² OpenPBR 512 spp version took 107.80 s and 1154 ms respectively under concurrent load. Inspected the AgX previews at +0.5 EV. Fabric and reflection detail can soften. These are single runs with a finite, correlated reference and different costs. They do not establish an equal-time advantage or physical agreement with another renderer.

`make -j5 test`, `make test-exchange`, `make -j5 app-usd` and `MOTE_FINISH_CHECK=1 python3 tests/mac_app.py` passed. Inspected the sheet, two native controls and EXR headers. At 640 × 480, 128 spp, 75% Metal and +0.5 EV the Mac export buffers exactly matched CLI RGBA and PNG. The test checks the data passed to the save panel and retains the original source. It does not automate the system file picker.

## Private update rehearsal

2026-12-25 · M5 Max, macOS 27.4, Xcode 27.3 and Sparkle 2.11.1. Ran `python3 tests/updates.py` with the [verified release archive](DEPENDENCIES.md#mac-updater-selection). Built a fresh baseline without OpenPBR, OpenEXR or native USD. Created three ad hoc signed builds in temporary storage. Signed ZIP enclosures and appcasts with a disposable in-memory key. Moved the installed test ZIP through a second directory and verified the extracted bundle with `codesign --verify --strict --deep`. Inspected linked libraries and the Settings view. The process used a system-only PATH, separate rehearsal identifier and temporary working directory on the development Mac.

From version 0.1.0 build 1, six loopback requests using the actual Sparkle information probe returned these results.

| Check | Observed |
|---|---|
| Release | 0.2.0 build 2 |
| Beta | 0.3.0-beta.1 build 3 |
| Return to Release | Build 2 |
| Only candidate requires macOS 99 | No compatible update |
| Signed for another bundle | Failed |
| Feed changed after signing | Failed |

The packaged Studio render (160 × 120, 128 spp, Metal, geometry) matched a fresh CLI RGBA render exactly. A separate Blender process using the bundled adapter preserved the film through AgX. The app run plus comparison took 5.39 s excluding compilation, packaging and signing. Toggled both automatic preferences, observed manual availability with scheduling disabled, persisted channel choice, and exercised delayed restart callbacks across a scene edit and render. A first test exposed an unwanted background check on channel change. Schedule resets now require enabled automatic checks.

This measured discovery, settings and callback behaviour on one development machine. No archive was served to the installer. Signature enforcement at installation, paused downloads, pending installs, offline launch on a second Mac, notarisation, relaunch and preservation of user files across upgrades remain open. No public asset or live appcast was created.

Also built the normal staging profile without the rehearsal flag against a temporary public key and reserved invalid example domain. Staging and signature checks passed. Ran `make -j5 app-usd`, `python3 tests/mac_app.py --field` and `make -j5 test`. Inspected the native preview PNGs and RGB half EXRs. The development executable has no Sparkle link.

## Camera-only restarts

2026-12-25 · M5 Max, macOS 27.4, Xcode 27.3, layered build. Run `make -f bench/poses.mk build/poses-bench`, then `/usr/bin/time -l build/poses-bench FILE.mote` from the root. The two [interior variants](#source-images-and-principled-materials) used source lighting, Stable hits, depth 10, seed 42, 640² and 2 spp. Nine horizontal film shifts from −0.06 to +0.06 in 0.015 increments. Alternate order per pair. Both paths reuse warm Metal pipelines and acceleration structures. Recreate copies the decoded scene and constructs a renderer per pose. Reset retains the renderer. Wall time ends after reading linear colour. The first view includes preparation after decoding. Peak RSS covers the whole comparison.

| Variant | First view ms | Recreate median wall / Metal ms | Reset median wall / Metal ms | Process peak RSS bytes |
|---|---:|---:|---:|---:|
| Mapped | 1645 | 390.04 / 74.55 | 66.88 / 66.16 | 7,630,520,320 |
| OpenPBR | 6909 | 632.18 / 302.85 | 273.44 / 271.01 | 7,505,428,480 |

For each variant all nine linear RGB films and three pinhole passes matched exactly. Most of the saving came from avoiding work outside the integration pass. First-view compilation and upload are still expensive. These are local timings under varying concurrent load. Do not infer a kernel speedup or a memory reduction from this comparison.

The 512-instance Field check (`make -j5 app-usd`, `python3 tests/mac_app.py --field`) measured median motion from worker to publication at 12.00 ms before and 7.15 ms after. Entry varied from 162 to 193 ms. The test requires reuse across ten moves and compares framing to independent CLI scans. CPU and Metal tests in `build/boundaries` checked three poses, two consecutive passes per pose against a fresh six-sample run, with and without moments. Verified picking, invalid cameras, cancellation and rejection of adaptive sampling and screen-dependent geometry.

`make -j4 test-record`, `make test-viewer` and `make test-cli-usd` passed. Observed Metal output for the 597 × 540 viewer edits and final CLI half versus usdrecord float linear RGB relative L2 of 0.00021261. Hydra retains its existing update path.

Ran `make -j5 test`, `make build/boundaries && ./build/boundaries`, `python3 tests/mac_app.py`, `make test-blender` and `make test-blender-ui`. Results included Metal command logs, preset, CLI and MCP replay, app camera return and the isolated Blender viewport edit. Inspected the original PNGs and half EXRs.

## glTF texture placement

2026-12-25 · M5 Max, macOS 27.4, Xcode 27.3. `python3 tests/interfaces.py --models` exercised [KHR_texture_transform](INTERFACES.md#obj-and-gltf-import) on two instanced cards. Added a required transform selecting TEXCOORD_1, scale (0.5, 0.75), rotation π/2 and offset (0.875, 0.25). The independent bottom-origin coordinates are (0.125 + 0.75 v, 0.75 − 0.5 u). At 160 × 100, 32 spp, seed 42, native transformed UVs and CPU and Metal linear frames matched the constructed reference exactly.

A first layered test edited the mesh UVs as a reference, also changing the basis used by the layered material. The CPU relative L2 was 0.000354. Holding the original UVs and constructing the two scalar equations separately isolated the placement. The original 1e−5 bound stayed fixed. Observed linear RGB relative L2 6.27e−8 CPU, 6.18e−8 Metal and 5.19e−8 on a varying packed map. Invalid arrays, booleans, missing sets, incompatible active sets, malformed CLI choices and invalid MCP edits were rejected. After removing source assets, MCP replayed both the transformed original and the Identity revision byte for byte.

For the paired timing, use the original Cards UV set, the colour placement above and a packed transform with offset (0.95, 0), scale (−0.9, 1) and rotation 0.05 radians. Eleven alternating `build/mote-render import-gltf FILE --uv-transform source` and `identity` invocations gave median wall times including launch of 19.64 and 19.10 ms respectively. At 320 × 200, 64 spp the transform changed 8,594 pixels. Inspected both previews. The maps can use separate placements on a shared set. One primitive cannot sample two different sets at once. Tangent-space normal maps and other unsupported slots remain outside this test.

`make -j5 test`, `make -j5 app-usd` and `MOTE_FINISH_CHECK=1 python3 tests/mac_app.py` passed. A fresh indexed build with `make -j4 HAVE_EXR=no test app` and `python3 tests/mac_app.py` also passed. The window check toggled placement, restored the preview, relinked and reset, then verified the accepted scene against CLI and MCP. Inspected control PNGs and half EXR headers. Repeated the isolated update rehearsal with `python3 tests/updates.py` (5.22 s excluding build, packaging and signing).

### Private Mac upgrades

2026-12-25 · Apple M5 Max, macOS 27.4, Xcode 27.3, Python 3.13.12, Sparkle 2.11.1. Ran the [private installation test](../tests/private_upgrade.py) with ad hoc signing, then Developer ID Application signing and finally a fresh build with `python3 tests/private_upgrade.py --developer-id "$FINGERPRINT" --notarize-with "$PROFILE"` under private signing and notarisation approval. Apple accepted the single ZIP containing all three signed test apps in 34.97 s including submission. Its log reported zero issues and 72 ticket entries. All three bundles passed hardened runtime and timestamp checks, stapling, ticket validation, strict recursive signature verification and Gatekeeper assessment. Only original bundled examples were included.

| Private signed test | Observed build after quit | Seconds |
| --- | --- | ---: |
| Feed unavailable at first launch, save a fixed-size preset | 1 | 2.42 |
| Missing archive, HTTP 404 | 1 | 1.29 |
| One byte changed after signing the archive | 1 | 1.18 |
| Enable Beta and automatic installation | 1 → 2 | 1.57 |
| Return to Release and install a newer stable build | 2 → 3 | 1.92 |
| Reopen with no feed server | 3 | 1.16 |

Single observations from process launch through verification, including Studio rendering, local transfers when applicable and Gatekeeper. Sparkle reported download error 2001 and installation error 4005 with a signature validation message. Each failed attempt retained a usable build. Versions 0.1.0, 0.1.1-beta.1 and 0.1.1 were private fixture labels. Both background checks downloaded and staged the expected ZIP, prevented a channel change while pending and installed on normal quit. The harness reopened the same path and checked schedule, automatic installation, channel and preset settings. All six 160 × 120, 128 spp Metal RGBA32F frames matched the independent CLI frame byte for byte. The saved preset also stayed byte-identical.

This is a same-Mac test with explicit background checks, a loopback feed, identical renderer code across builds and a dedicated test identifier. The ordinary package omits the driver. The feed was offline at the ends of the sequence. This did not disconnect the Mac from the internet. Automatic relaunch, scheduling over time, interrupted transfers, migration between renderer versions, a second Mac and a production HTTPS feed remain untested. No lasting Sparkle key, public archive or release was created.

Repeated `python3 tests/updates.py` separately. All six discovery cases passed, including the incompatible OS. Injected restart callbacks resumed once each after undo, completion of a new render and completion of an asynchronous RGBA export. Checked the exported film against the completed image. The discovery run took 6.23 s excluding build and staging.

Ran `make -j5 app-usd` and `make -j5 test` on the normal development tree. Inspected both control PNGs and the RGB half EXR headers.

### Camera selection and clipping

2026-12-25 · M5 Max, macOS 27.4, Xcode 27.3, Python 3.13.12, Blender 5.3.1 and the separate upstream OpenUSD 26.05 SDKs. The shared camera still occupies 96 bytes. The new far bound uses existing padding. Rebuild the executable and Metal sources as a unit.

The [two-card fixture](../fixtures/interchange.py) now includes a perspective lens at two poses, a skipped orthographic camera and a finite perspective frustum. Ran `python3 tests/interfaces.py --models` on the external-buffer, embedded and GLB forms. The second camera inherited a scaled parent. The resulting eye was (0.75, 0, 2) m and the near plane stayed at 0.01 m. The third camera enclosed the cards at depth 2 between 0.5 and 2.25 m. Removing its far plane preserved the 160 × 100, 32 spp linear image exactly on CPU and Metal. Verified options, rejected invalid selections and reversed ranges, removed the original files and replayed the chosen pose via MCP. Checked the native picker and return to the fitted preview with `MOTE_CAPTURE=1 MOTE_FINISH_CHECK=1 python3 tests/mac_app.py`. The second pose is shown in the local SourceCamera capture. Scene conversion, app acceptance and revision zero remain distinct operations.

`python3 tests/interfaces.py --packed` checks near and far edits, defaults, invalid ranges, navigation, reset, pinhole IDs and beauty on both backends. The shifted five-ray test retains both lights at axial depth 1 with a far limit of 1.5, including the oblique ray travelling over 1.5 m. It removes all three objects at depth 2. The near-only control instead removes the lights. Reject enabled clip distances that become subnormal or collapse into one FP32 plane. The first full control-coverage run found a missing edited far field. Added it to the independent readback document. No tolerance changes.

Ran `python3 bench/clipping.py` with six seeds, alternating order, Studio at 640 × 480, 64 spp, raw beauty and geometry. Medians in milliseconds include process startup in wall time. GPU columns sum the logged Metal commands per run.

| Axial camera range | Wall | Beauty GPU | Geometry GPU |
| --- | ---: | ---: | ---: |
| Unbounded | 144.314 | 16.037 | 0.080 |
| 0.25 to 12 m | 139.377 | 15.009 | 0.101 |
| 0.25 to 4.25 m | 129.288 | 4.854 | 0.095 |

Enclosing the scene preserved every raw byte. Cropping changed both buffers and reduced the amount of shading. The enclosing comparison does not establish a speedup. Separately, `python3 bench/geometry.py` on 640 × 400 tinted Atelier at 128 spp gave 207.820 / 206.731 ms median beauty GPU without / with geometry and 0.079 ms geometry. Six beauty pairs matched exactly. `python3 tests/interfaces.py --minify --stress` passed 32 raw repeats per mapped filter plus the preview pipeline changes.

- `make test-exchange` preserved the authored second Blender camera limits of 0.25 and 234.5 m through conversion. `make test-blender` rendered a separate 160 × 120, 32 spp final with the far plane at 4.25 m in 172.84 ms wall. Blender EXR versus independent CLI relative linear RGB L2 was 0.0001930. Batch and ordinary final matched exactly. `make test-blender-ui` passed the live edit check. The live Blender viewport still omits clip distances.
- `make test-cli-usd` read matching 0.25 to 12 m ranges in Y-up metre and Z-up centimetre stages. Changing the latter far plane to 425 cm changed the image. Its converted scene and original stage matched byte for byte on each backend in both raw colour and geometry. Kept the 160 × 120 boundary ties and zero 144 × 108 ID differences. `make test-record` included the upstream headless primvar test. Two live clipping edits took 4.17 and 4.70 ms, both matching fresh Metal beauty and geometry. The usdrecord pass logged the lens limits and relative linear L2 0.00020060 against the CLI half image. `make test-viewer` passed the separate 597 × 540 studio, enamel and relief sequences.

The [limits](INTERFACES.md#snapshot-v1) affect primary visibility. No oblique clip planes, orthographic projection, cut surfaces, recovery of refractive interiors at the near plane or animated camera evaluation. The importer still uses a studio rig. These runs use upstream USD and do not establish a render inside Houdini or Maya.

Repeated the authorised private interior import with source lighting and mapped shading. The fresh conversion took 21.57 s and differed from the previous snapshot only by the authored 100 m far plane. Near remained 1.27 m. Two 384 × 384, 32 spp, seed 42 Stable renders took 3.94 and 3.96 s wall. RGBA32F and geometry were byte-identical. Inspected the PNG and the four float and four integer EXR channels. No source files or renders are distributed.

Ran `make -j5 test`, `make -j6 app-usd`, `python3 tests/mac_app.py --launch-model`, the finish-enabled native check and a separate SDK-free source copy with `make -j4 HAVE_EXR=no test app` and `python3 tests/mac_app.py`. All passed after the coverage fixture correction. Inspected both preview PNGs and the RGB half EXR headers. The normal app remains a local development build.

### Sparkle relaunch and recovery

2026-12-25 · Rebuilt the [private Mac upgrade](#private-mac-upgrades) clients after the camera milestone on the same Mac. Ran `python3 tests/private_upgrade.py --relaunch` with ad hoc builds, then added `--developer-id "$FINGERPRINT" --notarize-with "$PROFILE"` for a separate private Developer ID run. Apple accepted the updated three-client archive in 37.47 s with zero issues. Stapling, ticket checks, strict signatures and Gatekeeper assessments passed.

- Opted into automatic checks and downloads with no prior check. Sparkle scheduled and performed the first request itself. The fixture returned a missing archive. Build 1 remained usable. In subsequent phases the test explicitly requested background checks to avoid waiting for the ordinary interval.
- The server advertised the correct length and closed after sending half of the archive. Sparkle reported 2001. A full-length archive with one altered byte gave 4005 and a signature error. Both attempts left the original installation untouched. Retrying with the correct file at the same URL succeeded. This verifies recovery by restarting the download. Byte-range resume remains untested.
- Release to Beta took 1.52 s through post-quit installation and verification. Beta to the newer Release took 1.65 s through verification. On the last hop the test invoked the installation callback supplied by Sparkle. Sparkle alone started build 3. The new process checked its version, persisted automatic preferences, Release channel and isolated preset. It rendered Studio again and wrote a completion marker. All seven 160 × 120, 128 spp RGBA32F frames were identical to the CLI control. The reported install times exclude waiting for the new process to finish its render.

The [build matrix](MAC.md) records the distinction between the locally rebuilt application and the portable package. The packaged baseline omits optional rendering SDKs. This run used the same renderer source for all three version labels. It does not cover a different physical Mac, extended scheduling, schema migration or public delivery.

Reran `python3 tests/updates.py` (6.87 s excluding build and staging) and the default `python3 tests/private_upgrade.py` without immediate relaunch. Both passed. Rebuilt the normal checkout via `make -j5 app-usd`, verified its ad hoc signature and confirmed the application has no Sparkle dependency with `otool -L`. Checked `vtool -show-build` on the SDK-free and updater-linked executables. Both reported arm64 build target macOS 27.4 and SDK 27.3.

### Mac deployment targets

2026-12-25 · Apple M5 Max on macOS 27.4, Xcode 27.3, SDK 27.3. The original deployment probe at 14.0 failed to compile floating-point `std::from_chars` and warned about Metal safe math. The installed headers require macOS 26 for that parser and macOS 15 for `MTLCompileOptions.mathMode`. Kept safe math. For earlier deployment targets the [decimal reader](DESIGN.md#model-interchange) now uses the system C numeric locale explicitly. Invalid input probes include whitespace, hex, excess signs, comma separators, overflow, nonzero input rounding to zero and trailing junk. Decimal fractions and signed exponents remain valid.

In a fresh SDK-free source copy, `MACOSX_DEPLOYMENT_TARGET=15.0 make -j5 HAVE_EXR=no app test` compiled the CLI for 15.0, but the first Swift link silently targeted 27.4. Passed the explicit Swift target through [App.mk](../app/App.mk) and rebuilt. Both arm64 executables now report `minos 15.0` via `vtool -show-build`. The CLI and app link `strtod_l` in place of the macOS 26 floating-point parser. The ordinary checkout retains its native build targets. A deliberate packaging target mismatch was rejected. Set the deployment target in a clean build tree. Existing objects can retain their original target when changing environment variables.

Compared the SDK-free native CLI (27.3 load command) and the 15.0 target using `python3 bench/deployment.py FIRST/mote-render SECOND/mote-render`. Arcade OBJ, 5,640 triangles, one warm-up then ten alternating process pairs. Median import including report output took 46.55 and 45.53 ms. All decoded snapshots and reports matched. Stable 320 × 200, 32 spp, seed 42 raw beauty and geometry matched byte for byte between targets on each backend. These times do not establish a performance advantage.

With the 15.0 target, `python3 tests/updates.py` passed the six feed probes including the incompatible OS and took 6.79 s excluding build and staging. `python3 tests/private_upgrade.py --relaunch` passed the first scheduled check, interrupted download, corrupt archive, installation and relaunch path. Each staged app reported 15.0. Both tests used ad hoc signatures. The [Developer ID tests](#sparkle-relaunch-and-recovery) used the earlier native target. A deployment target describes a build setting. Runtime compatibility on macOS 15 remains unverified. See the subsequent [M2 check](#macbook-air-studio-check) on macOS 27.4.

The 15.0-targeted `python3 tests/mac_app.py` run on macOS 27.4 opened a window in 671 ms and reported a first drawable in 1,525 ms under concurrent test load. Peak child RSS was 500.6 MiB. Checked the actual 3DS, OBJ, glTF and GLB previews, camera changes, preset round trip and app versus CLI and MCP linear replay. `make test-cli-usd`, `make app-usd` and `python3 tests/interfaces.py --models` also passed on the ordinary SDK-enabled checkout.

The final layered `make -j5 test` and the SDK-free suite passed. Inspected the native preview PNGs and both RGB half EXR headers. All test archives and comparison frames remain local.

### MacBook Air Studio check

2026-12-25 · A tester ran a private Developer ID signed, notarised and stapled build of `5cbe5ff` with a launch check on an Apple M2 MacBook Air with 8 GiB. Xcode 27.3 built the portable arm64 baseline for macOS 15.0 without the optional render SDKs or Sparkle. Both machines ran macOS 27.4. The Air report came from the tester. The M5 Max reference came from a local extraction of the same archive.

The check opened [Studio](../fixtures/studio.mote) at 160 × 120, 128 spp, seed 42, with geometry enabled. It rendered once on CPU, then twice on Metal. All three finished images reached the drawable on both machines. Timings cover render submission to frame publication. GPU timings cover the beauty commands alone.

| Observation | M2 Air, 8 GiB | M5 Max, 128 GiB |
| --- | ---: | ---: |
| CPU elapsed | 560.7 ms | 564.5 ms |
| First Metal elapsed / GPU | 2018.2 / 46.3 ms | 125.8 / 5.0 ms |
| Repeat Metal elapsed / GPU | 43.9 / 34.7 ms | 12.6 / 5.1 ms |
| CPU mean linear RGB | 0.0862801 | 0.0862801 |
| CPU vs Metal relative linear RGB L2 | 9.41849e-08 | 8.35851e-08 |
| Instance or material ID mismatches | 0 | 0 |
| Repeat Metal RGBA32F and geometry | Exact | Exact |
| Peak process RSS | 127 MiB | 139 MiB |

Each machine compared its own frames. Relative L2 stayed below 0.01 and the CPU mean stayed within 0.0005 of 0.08628. The tester reported smooth navigation and no clipped controls at 1710 × 1107 points. No measured interactive frame rate, cross-device byte comparison, PNG export, offline launch or large-scene memory result on the Air. RSS is a process measurement and omits some GPU and system costs. A macOS 15 runtime check is still open.

The Air's first elapsed time exceeded the repeat by 1974.3 ms while GPU shading differed by 11.6 ms. The original measurement cannot isolate shader creation, acceleration setup, scheduling or other overhead. This motivated [additional instrumentation](#metal-startup-timings).

### Metal startup timings

2026-12-25 · Apple M5 Max, macOS 27.4, Xcode 27.3. Ran `python3 bench/startup.py` with the layered CLI and the same Studio settings as above. Nine fresh preview workers rendered twice each. Process launch, device and queue acquisition before the preview loop, output encoding and file publication are outside the reported render times. The benchmark leaves system caches alone. All 18 linear RGBA and geometry pairs matched byte for byte.

| Median in ms | First frame | Second frame |
| --- | ---: | ---: |
| Render wall | 35.143 | 7.096 |
| Shader library creation | 1.249 | 0 |
| Pipeline creation | 1.204 | 0 |
| Acceleration build wall | 10.817 | 0 |
| Acceleration build commands | 0.338 | 0 |
| GPU shading | 5.531 | 5.896 |

Each first draw created one library and two pipelines. The second reused both pipelines, the library and the acceleration structures. Acceleration wall time includes command waits. The medians describe overlapping measurements. A fresh worker can benefit from earlier system compilation. This run does not establish a cause for the Air's launch delay or a speed improvement from instrumentation.

The updated portable diagnostic used the same Studio settings. Apple accepted the private Developer ID submission with zero issues. Verified the stapled ticket, signature and Gatekeeper assessment after ZIP extraction. Launched the extracted app three times on the M5 Max and checked completed drawables, raw RGB, instance and material IDs and exact in-process Metal replay.

| M5 Max launch | First Metal elapsed | Library creation | Pipeline creation | Acceleration build | Repeat elapsed |
| --- | ---: | ---: | ---: | ---: | ---: |
| First after extraction | 225.5 ms | 180.99 ms | 0.44 ms | 10.74 ms | 12.3 ms |
| Second | 42.9 ms | 0.61 ms | 0.47 ms | 10.73 ms | 10.2 ms |
| Third | 50.2 ms | 0.65 ms | 0.43 ms | 11.54 ms | 14.6 ms |

The library measurement includes source reads and the driver call. Each launch created a library even though the measured duration fell sharply across launches. Each in-process repeat reported zero creation times and counts, reused geometry and matched the first frame. All three runs gave CPU vs Metal relative linear RGB L2 8.35851e-08. See the [separate Air follow-up](#macbook-air-repeat-launches).

- Ran `make -j5 test`, `python3 tests/interfaces.py --performance`, `--minify --stress`, `--detail`, `build/boundaries` and `make -j5 test-usd` including the primvar check. Verified library and pipeline counts, GPU and wall logs, cache hits, camera resets, displacement, geometry-only pipeline creation, invalidated geometry and CLI/MCP replay. Blender 5.3.1 passed `make test-blender` and `make test-blender-ui` including viewport edits in an isolated session.
- Ran `make -j5 app-usd` and `MOTE_CAPTURE=1 python3 tests/mac_app.py`. Inspected the timing popover and tested copying through a private pasteboard. Sixteen CLI and eleven MCP frame comparisons passed. In a fresh source tree, `MACOSX_DEPLOYMENT_TARGET=15.0 make -j5 HAVE_EXR=no app test` and `python3 tests/mac_app.py --launch-model` passed with twelve CLI and nine MCP comparisons. Inspected both sets of sphere and room previews and the native RGB half EXR headers. No timing limit or image threshold changed.

### MacBook Air repeat launches

Two reports from the private **Air test 2** build on an 8 GiB Apple M2 MacBook Air, macOS 27.4 (26D5036l), 1710 × 1107 points. The diagnostic used the `0a375ef` renderer, before the mesh changes below. Studio at 160 × 120, 128 spp, seed 42. CPU, first Metal and repeat Metal all reached the display.

| Measured time in ms | First run | Report after restart |
| --- | ---: | ---: |
| CPU elapsed | 534.8 | 551.2 |
| Metal elapsed | 127.2 | 148.3 |
| First preview | 86.0 | 109.5 |
| Library creation | 2.24 | 0.81 |
| Pipeline creation | 1.74 | 0.32 |
| Acceleration build wall | 57.94 | 82.88 |
| GPU shading | 52.6 | 54.1 |
| Repeat elapsed | 40.9 | 51.5 |
| Repeat preview | 12.2 | 17.2 |
| Repeat GPU shading | 32.9 | 35.3 |

Both launches created one library and two pipelines, built geometry and then reused all three on repeat with zero creation or build time. Both reported CPU linear RGB mean 0.0862801, relative linear RGB L2 9.41849e-08 against Metal, zero ID mismatches and identical in-process Metal replay. Peak app RSS was 125 and 134 MiB respectively.

The earlier [2,018.2 ms first render](#macbook-air-studio-check) did not recur. Its cause is unknown. Geometry setup was the largest measured setup cost on both new launches. The intervals overlap. The tester also reported **1 min 13 s** for Atelier. The app opens that example at 960 × 600 and 1,024 spp by default. The actual settings, timing breakdown and output for that run were not supplied. Treat this as a completion report only.

### Metal mesh builds

Apple M5 Max, 128 GiB, macOS 27.4, Xcode 27.3. Ran `python3 bench/acceleration.py BEFORE/mote-render AFTER/mote-render` with a saved `0a375ef` CLI and the [batched build](DESIGN.md#mesh-acceleration-builds) on the same system with matching shaders. Seed 42 and geometry passes throughout. Ten pairs of fresh processes per scene with alternating order, discarding the first pair from the medians. The build wall time includes validation, uploads and command waits. GPU build time is included in the wall time. Each cell shows the serial result followed by the new result.

| Scene | Meshes | Render ms | Build wall ms | Build GPU ms | Build submissions | Peak scratch bytes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Studio 160 × 120, 128 spp | 2 | 82.464 → 83.837 | 12.004 → 12.258 | 0.474 → 0.542 | 3 → 2 | 256 → 512 |
| Atelier 960 × 600, 2 spp | 5 | 117.995 → 114.497 | 17.515 → 15.059 | 2.593 → 1.915 | 6 → 2 | 1,114,112 → 1,261,568 |
| [Grid](../fixtures/mesh_grid.py) 32 × 32, 4 spp | 1,024 | 245.036 → 87.584 | 177.602 → 22.776 | 57.016 → 3.826 | 1,025 → 33 | 32,768 → 32,768 |

The original submission count follows from its one command per mesh plus one for instances. The new renderer reports the count. In all 60 renders the raw RGBA and geometry files were byte-identical to the corresponding scene reference. The grid hits all 1,024 instances in reverse ID order. This synthetic workload isolates submission overhead. Studio was slightly slower, Atelier saved about 2.5 ms of setup and both needed more scratch. Scratch reports the largest individual allocation, excluding resident geometry and other driver memory. No M2 speedup or change to the 73 s Atelier result has been established.

For each scene, ran one persistent preview worker per version. After an initial draw, translated the last instance by 0.03 m along X nine times. Same settings except Atelier at 160 × 100. **Median acceleration build wall** fell from 0.901 to 0.388 ms for Studio, 4.382 to 0.849 ms for Atelier and 173.541 to 0.871 ms for the grid. The new path submitted one instance build on each edit. All 30 poses including the initial frames agreed byte for byte across versions in colour and picking data. The edit timings exclude shading and presentation.

**Regression checks**

- Ran `make -j5 test` and `python3 tests/interfaces.py --minify --stress`. Sphere and room relative linear RGB L2 were 0.00005036 and 0.00000104. Inspected sphere and room previews from both builds and the RGB half EXR headers. EXR readback passed for 64,000 and 19,200 pixels. No image thresholds changed.
- Ran the traversal, boundary and profile checks with Metal API validation. The 32, 33 and 65 mesh grids covered every ID and depth on both backends. The new CLI and MCP reports agreed on fresh builds. Preview checks covered cache hits, vertex and index changes, transforms, masks, materials, mesh rebinding and removing an instance. Two active renderers kept independent depth results after replacing the cache.
- Ran `make -j5 app-usd` and `python3 tests/mac_app.py`. A visibility edit changed the image and the panel showed **Instance build**. Undo restored the mask. Swift now links to a staging path so a failed compiler invocation cannot publish a stale executable as a successful build.
- Built an isolated arm64 baseline with `MACOSX_DEPLOYMENT_TARGET=15.0 make -j5 HAVE_EXR=no test app`. The third private preview uses the normal app launch with no updater, direct USD SDK, OpenEXR or layered material SDK. Apple accepted the private Developer ID submission with zero issues. After extracting the ZIP, verified file contents and permissions, signature, stapled ticket and Gatekeeper assessment. The archive stays local.
- Ran the `tests/mac_app.py` window harness against the extracted app with `--launch-model` and `--field` on macOS 27.4. Galleria opened for import. The main sequence passed twelve CLI and nine MCP comparisons. Field used 512 instances of one mesh, 1,130,496 instanced triangles. It rendered at 960 × 600, 32 spp in 113.56 ms, with a peak child RSS of 294.7 MiB. Cached framing and selection matched independent scans, and the resulting film matched CLI and MCP. These checks do not cover macOS 15 runtime or a fresh download on the Air.
- Ran `make -j5 test-usd`, `make -j5 test-cli-usd`, `make -j5 test-record` and `make -j5 test-viewer` with the upstream SDKs. Checked Metal command logs and image comparisons. The headless integration suite took the instance-only path ten times. Isolated Blender 5.3.1 passed `make -j5 test-blender` and `make -j5 test-blender-ui` with EXR pass checks and a visible viewport edit.

### Atelier render presets

Ran `python3 bench/presets.py --cli PATH/TO/mote-render` with the arm64 portable baseline on the M5 Max above. Used [Atelier](../fixtures/atelier.py) at its original 960 × 600, the shared Metal presets and geometry output. Only the output format was overridden to raw. The reference used Final with 8,192 spp and seed 2026. Each candidate used seed 42. Compared scene-linear RGB before display processing against the same reference. This measures sampling differences within Mote. The reference contains residual noise and shares the same integrator.

Each preset occupied each position once in four rotations, launching a fresh process for every draw. Medians exclude output encoding. Repeats matched raw RGBA byte for byte. All geometry buffers matched the reference. The fixture and the scene bundled in the private preview parsed to identical snapshots.

| Preset | Mean samples per pixel | Pilot samples per pixel | Render ms | GPU beauty ms | Relative RGB L2 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Draft | 8 | 0 | 126.82 | 23.95 | 0.5653669 |
| Balanced | 128 | 0 | 482.40 | 374.72 | 0.1420084 |
| Adaptive | 445.16 | 16 | 2,672.45 | 2,525.05 | 0.0893375 |
| Final | 1,024 | 0 | 3,163.71 | 3,021.73 | 0.0524670 |

Balanced took about 15% of Final's time with about 2.7 times its error. Adaptive used most of its 512-sample ceiling on this scene and saved only 16% of Final's time. For this view, try Balanced when adjusting lighting and Final for the finished image. These figures describe a single scene and seed on the development Mac. They give no timing estimate for the Air. The default still opens Atelier at 1,024 spp.

Rendered the extracted app’s Atelier snapshot with all four presets using the baseline CLI with PNG output. The 128-sample preview has obvious speckling around the glass bowl, its pedestal and the floor. This is reduced and still visible at 1,024 samples. Separately, `python3 bench/atelier.py` at 320 × 200 across three seeds gave stratified RMS relative L2 of 0.2867034, 0.1450283 and 0.0735167 at 32, 128 and 512 spp. Median GPU times were 9.010, 43.079 and 214.196 ms.

### Meridian

2026-12-25 · Apple M5 Max, 128 GiB, macOS 27.4, Xcode 27.3. Blender 5.3.1 arm64 build 6dba84d904e6 in fresh offline processes. [Reproduction](MERIDIAN.md) with `python3 bench/meridian.py --stills --movie` and a second `python3 bench/meridian.py` for the edit test. The [clock](../fixtures/meridian.py) uses 46 mesh prototypes, 112,494 unique triangles, 1,372 mesh instances, 317,232 triangles after instancing and seven lights. The two native snapshots were byte-identical across builds of the fixture. There are no external textures or downloaded assets.

**Animation and replay.** The saved Blender file uses Mote as its engine. At 320 × 192, 16 spp and seed 42, linear RGBA from Blender's 32-bit EXR matched the native CLI film exactly after row reversal. The first test used linearly interpolated Euler rotations and had relative linear RGB L2 0.00320665 between frame 1 and the extra closing pose at 97. The final fixture uses per-frame unit quaternion keys with the last quaternion equal to the negative of the first. On the same test frame 25 differed by 0.607244432 and frame 97 matched frame 1 exactly. The 96-frame video omits frame 97. Loop closure does not guarantee temporal stability of highlights or blur within a frame.

**Full sequence.** Blender rendered frames 1–96 in 171.80 s, including scene evaluation, worker startup and PNG output. The median Mote worker time reported by Blender was 1,160.69 ms per frame. Verified 96 Metal Combined publications at 960 × 576, 128 spp, seed 42 and 96 distinct PNG files. Encoded the sequence with FFmpeg 9.1 and decoded the silent H.264 file with FFprobe. It contained 96 frames at 24 fps, duration 4.00 s. Inspected playback at each quarter turn. The video retains visible sampling noise and uses instantaneous exposures. This is a Blender animation test. The standalone app, CLI and MCP do not yet evaluate a time range.

**Interfaces.** For both 320 × 192 studies with 16 spp, the Metal CLI and independent MCP client returned identical raw RGBA and geometry buffers. Changing Dawn extinction from 0.089 to 0.04 per metre through MCP gave relative linear RGB L2 0.10370344 and identical geometry. A negative edit was rejected. The portable CLI from the Air build also reproduced both files on the M5 Max. No Air run of Meridian has been measured.

**CPU check.** Repeated both snapshots with `--backend cpu --width 320 --height 192 --spp 16 --seed 42 --aovs geometry --format raw`. Compared against Metal with `mote-render compare` before display processing. CPU vs Metal relative RGB L2 was 0.00321130 for Meridian and 0.0000468044 for Dawn. Object, material and light picks all agreed. Dawn had three differing triangle IDs in 61,440 pixels at (110,33), (123,185) and (272,185). The triangles in each pair share two vertex indices. Axial depth differed by at most 2.39e-7 m at these locations. Repeating with `--hit-order stable` preserved the three differences. No tolerance was changed and the picking differences alone do not establish the cause of the beauty error.

**Finished stills.** Each ran at 1920 × 1152, 1,024 spp, seed 42, depth 10 with geometry passes, a round thin lens, stratified sampling and power-weighted light choice. The native Metal CLI rendered the actual Blender snapshot for Meridian and the separate macro camera and fog variant for Dawn. Applied AgX with Blender OCIO 2.5.0 and OIDN 2.5.0 on Metal to copies. Checked the preserved RGB half and separate geometry EXR channels. These single-run times include concurrent test activity and are unsuitable for a hardware ranking.

| Study | Render | GPU beauty | Metal HDR denoise | Mix |
| --- | ---: | ---: | ---: | ---: |
| Meridian | 33.988 s | 31.696 s | 267 ms | 85% |
| Dawn | 39.816 s | 37.879 s | 296 ms | 90% |

**Regression.** `make -j5 test`, `python3 blender/atelier.py`, `make test-blender` and `make test-blender-ui` passed. Inspected the original sphere and room previews and half EXR headers. Sphere and room relative linear RGB L2 were 0.00005036 and 0.00000104. The original Atelier Blender comparison was 0.00110546. The [feature comparison](FEATURES.md) uses vendor documentation. No commercial renderers or licensed scenes were used.

## Native animation

2026-12-25 · M5 Max 128 GiB, macOS 27.4, Xcode 27.3, Blender 5.3.1 (6dba84d904e6), Metal RT. Run `python3 bench/meridian.py --animation`. The isolated Blender exporter checks the 1,372 base poses, then captures 510 moving objects with 97 keys each. The animated JSON is about 23 MiB. The standalone renderer needs no Blender process to play it.

A 320 × 192 run with 16 spp, seed 42, depth 10, stratified samples, raw float RGBA and geometry took **7.60 s** for frames 1–96 including two CLI launches, pause after 27, verification and resume. Frame 1 took 80.20 ms through film resolve, median 40.31 ms and nearest-rank p95 54.64 ms. These per-frame measurements exclude sequence parsing, file output and checksums. Metal reused mesh acceleration structures for 94 of 96 frames. The higher of the two `/usr/bin/time -l` maximum RSS readings was 163.7 MiB and the higher reported peak memory footprint was 917.9 MiB. The two OS counters measure different things. The large JSON representation and hashing need further profiling on an 8 GiB machine.

The Blender engine’s linear EXRs at frames 1 and 25 matched native RGBA exactly. MCP rendered 41 separately with identical raw colour and geometry. `make app-usd` and `python3 -u tests/mac_app.py` exercised the window, two quick seeks and an interrupted two-frame range of Motion. At 160 × 120 and 128 spp, frame 25 in the app took 29.73 ms wall and 7.78 ms GPU. Its resumed RGBA and picking data matched the playhead. These observations cover selected poses on one Mac.

`make test` includes `tests/animation.py` through the interface suite. It checks 24000/1001 and 24 fps, subframes, named targets, invalid keys, a −2 to 4 range at step 3, reverse-order individual draws with equal raw beauty, geometry and sampling data, revision pinning, cancellation, hard worker loss and corrupt or absent files. Resume operates on entire published frames. There is no in-frame checkpoint, animated USD ingestion or general Blender animation importer.

## Shutter, reconstruction and motion

2026-12-25 · same M5 Max, macOS 27.4 and Xcode 27.3 as [native animation](#native-animation). Run `make test`, `make app-usd`, `python3 -u tests/mac_app.py` and `python3 bench/shutter.py "$DIR/Meridian-animated.mote"`. The [interface](INTERFACES.md#shutter-and-reconstruction) describes which estimates are supported.

- The 64 × 8 emissive half-plane moves 32 pixels over a one-frame shutter. With 32 midpoint strata, 1,024 spp and seed 42 both CPU and Metal gave exact box-filter ramp coverage at every pixel and total red 256. A small run took 29.26 ms CPU and 103.16 ms Metal. Seven jittered strata at 67 spp also matched across devices with exact rerun on this fixture. Zero shutter and the equivalent shifted instant matched their sharp controls.
- At 4,096 spp and one-pixel support, the first pixel beyond a static edge measured 0.125 for tent and 0.25 for box as predicted. Gaussian gave 0.0635376 on both backends against 0.0636389 from radial integration. The 0.005 absolute Gaussian allowance is about 3.7 independent-sampling standard errors for the eight-row average. Centre IDs and depth stay fixed per backend. Metal and CPU can round depth differently.
- On that edge a one-frame projection gives 32 pixels of object motion and 16 pixels with the moving camera. The new projection check allows 32 times eight FP32 ulps at unit depth (0.00003052 pixel), covering traversal, axial depth and vector storage. A strict first comparison saw 32.0000038 pixels. Visibility and frame-boundary flags are exact. Enabling the motion pass left raw beauty unchanged. The app saved a motion set at 160 × 120, 128 spp, seed 42, frame 25, tent radius 0.9 and four midpoint strata. RGBA and motion matched the CLI byte for byte.
- Meridian frame 41, 320 × 192, 128 spp total, seed 42, half-frame shutter, geometry and beauty. The 64-stratum render through resolve fell from 4,542 to 1,801 ms after reusing decoded rigid prototypes. Eight strata took 1,089 and 1,066 ms respectively. Before and after films matched byte for byte for sharp, eight, repeat and 64 strata. Other tests were running, so wall times include contention. Relative RGB L2 to the 64-stratum film was 0.31936 sharp and 0.29075 for eight. Equal spp with different spatial streams includes substantial Monte Carlo noise. This comparison does not establish convergence.
- The [native movie](MERIDIAN.md#native-shutter-study) rendered all 96 frames at 960 × 576, Gaussian support 1.5 px, locked seed 42, 256 spp split into eight midpoint strata over a 180° shutter. Sequence wall time was 191.80 s, median through resolve 1,820.81 ms, p95 2,621.59 ms. Local FFmpeg decoded 96 H.264 frames at 24 fps, duration 4.0 s. The original PNGs and linear half EXRs remain separate. The optional playback copy took 35.29 s including Metal OIDN 2.5.0 at 90%, OCIO 2.5.0 AgX at +0.25 stops and H.264 encoding. It also decoded as 96 frames at 24 fps. These are grouped time samples with a host accumulation step. No hardware motion traversal, deformation, rolling shutter, occlusion-aware reprojection or temporal denoising is implied.

## Point prototypes

2026-12-25 · Apple M5 Max 128 GiB, macOS 27.4, Xcode 27.3. Run `python3 bench/particles.py --meridian "$DIR/Meridian-animated.mote" --million`. Local native Metal, 160 × 96, 4 spp, seed 42, raw RGBA and geometry, one shared eight-triangle octahedron per point. The floor accounts for a further two triangles. RSS is the process maximum from macOS time. AS bytes are reported Metal acceleration structures. These columns must not be summed as a memory budget.

| Points | Wall s | RSS MiB | Load ms | AS wall ms | AS MiB | GPU beauty ms | Point picks |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 10,000 | 0.137 | 34.30 | 8.89 | 11.58 | 2.08 | 0.21 | 1,516 |
| 100,000 | 0.352 | 105.11 | 194.47 | 18.01 | 20.64 | 0.29 | 1,531 |
| 1,000,000 | 1.258 | 789.03 | 915.96 | 107.91 | 206.36 | 0.28 | 1,704 |

The staggered grid exercises actual centre hits. On the regular million-point grid the closest pinhole centres miss the diamonds because the smallest combined horizontal and vertical offset is 0.00125 m against 0.001 m radius. All centre picks missed the particles while 2,923 background pixels received colour from jittered samples. The native point records alone use 160 bytes per entry. This measures setup at small film size. Memory under pressure and moving million-point sequences on the 8 GiB M2 remain untested.

Replacing Meridian's last 280 explicit instances with two material prototypes preserved raw RGBA and geometry bit for bit. The first version lost signed zeroes in an identity rotation, changing two normal sign bits. Preserving the authored basis and skipping the identity multiplication restored exact matching. `tests/particles.py` covers CPU and Metal against baked poses, shuffled source rows, mask boundaries, invalid columns, shutter handles, MCP edits and replay. `make app-usd` and `python3 -u tests/mac_app.py` verified selection by sorted pick ID, radius edits and exact undo. Particles at 240 × 144, 128 spp took 78.44 ms initially, 51.86 ms for the edit and 15.04 ms on undo.

## USD point instancing

2026-12-25 · M5 Max, macOS 27.4, Xcode 27.3, upstream OpenUSD 26.05 headless and viewer builds. `make -j5 test-record` including `test-usd`, `make test-viewer` and `make test-cli-usd` passed. [Swarm](../fixtures/swarm.usda) is original, Y-up in metres, 160 × 120 at seed 42. Three transformed placements share a six-face mesh. Only IDs 15 and 55 are visible over the floor.

- [CLI test](../tests/point_usd.py) at 8 spp matched explicit matrices byte for byte in linear RGBA and geometry on each backend. CPU/Metal RGB relative L2 was 9.40e−8. One run measured 56.04 ms CPU and 99.03 ms Metal render wall time including startup. MCP reproduced Metal RGBA and geometry exactly. Invalid scale lengths and extra attributes failed.
- At 32 spp the direct Metal half EXR and `usdrecord` float had relative L2 0.00019912. Initially the image rendered but Hydra's legacy change tracker rejected a dirty instancer without a delegate entry. Creating and destroying HdInstancer fixed that failure.
- [Live viewer](../usd/viewer-test.py) measured left and right clay silhouette widths at 67% of the 597 × 540 viewport after stage mask edits. Counts were (81, 103), (0, 103), (81, 0) and (81, 103) on restore. No host SDK or host licence involved. This check covers one level and current-time edits only.

## Analytic points

2026-12-25 · Apple M5 Max, macOS 27.4, Xcode 27.3, Python 3.13.12. Ran `make -j5 test`, `make test-record`, `make test-viewer`, `make test-cli-usd`, `make test-blender`, `make test-blender-ui`, `make -j5 app-usd` and `python3 -u tests/mac_app.py`. Compared raw results before display and inspected the particle shelf preview. The original sphere and mesh controls remain separate.

- [Independent pinhole test](../tests/analytic_points.py), 101 × 81, 8 spp. Every CPU and Metal centre hit matched the analytic silhouette. Maximum combined axial depth and normal error was 1.08e−5 or less across 2,145 sphere pixels, 1,811 mirrored ellipsoid pixels, 8,181 camera-inside exits, 2,145 glass pixels and 1,659 tilted disc pixels. A zero-error requirement applies to hit membership. The floating error guard is 0.00015 for unit-scale surfaces near tangency. The inside test checks geometry only. No claim of camera-inside dielectric transport.
- Mixed triangle, sphere and disc scene, seed 42, 240 × 144, 32 spp. RGB relative L2 1.84e−7, zero ID mismatches. Mac shelf at 128 spp took 474.8 ms at first open, 16.60 ms for a shared shape edit and 29.46 ms undo with identical raw output. CLI/MCP tests cover both primitive variants, readback, invalid mixtures, new revisions and deterministic replay. The first combined run flagged a missing schema coverage entry. The coverage check now takes its examples from those exact edits.
- [USD Beads](../fixtures/beads.usda) on both upstream 26.05 builds, 160 × 120. At 8 spp, native transforms matched each backend exactly, CPU/Metal relative L2 1.85e−7. At 32 spp direct half vs `usdrecord` float L2 was 0.00020130. Live viewport diameters were 62, 124 and 62 pixels after doubling the central width and restoring it. Blender 5.3.1 (6dba84d904e6) rendered the separate three-point Studio fixture in 148.56 ms. The 32-bit EXR compared to the independent native reference at L2 5.66e−7. The engine also checked visibility, ID order and invalid radii. No simulated host cache or velocity blur in those transfers.

`python3 bench/particles.py --million` uses the same staggered grid, 160 × 96, 4 spp and seed 42. Single-process samples, with geometry readback. The octahedron is inscribed and covers fewer pixels. This is a scaling study, not an equal-error speed ranking.

| One million instances | Centre hits | Process wall | Load | Peak RSS | Acceleration wall | Beauty GPU |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Octahedron | 1,704 | 1.474 s | 1,086 ms | 802.81 MiB | 118.05 ms | 0.24 ms |
| Sphere | 2,965 | 1.309 s | 989 ms | 798.39 MiB | 72.30 ms | 1.85 ms |
| Disc | 2,932 | 1.401 s | 1,020 ms | 797.53 MiB | 74.95 ms | 0.27 ms |

All three reported 206.36 MiB of acceleration storage. Further runs during other tests took up to 1.835 s for the spheres. Loading and decoding the arrays dominates this low-pixel-count case. Dense overlapping shapes still need dedicated profiling. Do not add process RSS and acceleration allocation as independent physical memory readings.

The [Meridian Motion study](MERIDIAN.md#particle-study) opens at frame 41. The portable build rendered 480 × 288 at 128 spp with four shutter slices and geometry in 2.133 s including output, with a 156.08 MiB process RSS high-water mark reported by `time -l`. Total physical footprint reported separately was about 958 MiB. A fresh bake reproduced both raw files exactly. In an isolated tree `MACOSX_DEPLOYMENT_TARGET=15.0 make -j5 HAVE_EXR=no test app` first caught floating-point `from_chars` availability in the new time parser. Switched to the existing locale-independent decimal parser, tested signed and fractional input, decimal exponents, invalid text, overflow and non-finite values, then passed the baseline build and tests. The portable window harness passed on the development OS. Running on macOS 15 or on an 8 GiB Air is a separate check.

## Deforming cloth

2026-12-25 · M5 Max, macOS 27.4, Xcode 27.3, Python 3.13.12 and Blender 5.3.1 (6dba84d904e6). [Scene construction](../tests/blender.py) is original. `make test-blender` ran a new offline factory process. A 17 × 11 grid has 320 triangles, two pinned corners, UVs, smooth normals and a single diffuse indigo material. The in-memory Blender cloth solve through frame 21 took 17.91 ms in one run. [The exporter](../blender/mote_engine.py) captured frames 16–18 at 24 fps, restored the playhead and retained positions, normal values and constant bindings. `make test-blender-ui` also passed.

- Blender's Mote engine delivered a 32-bit EXR at each time. A separate `build/mote-render sequence "$DIR/Silk.mote" --format raw --aovs motion --output "$DIR/silk"` rendered the same shot. 160 × 120, 32 spp, seed 42, Metal. Relative linear RGB L2 was zero at each frame. Frame render wall times were 39.23, 4.89 and 3.98 ms in order. These two routes use the same transport engine. Cache agreement does not validate the cloth solver.
- For the table, render frame 17 with `--width 320 --height 240 --spp 64 --aovs motion --format all`, once per backend, then add `--shutter '{"open":-0.25,"close":0.25,"slices":8,"pattern":"midpoint"}'`. These times include render work but exclude output conversion. Other development tests were active. They are single observations.
- [The shearing plane](../tests/deformation.py) compared both directions of the motion pass with an analytic screen-space displacement at 2,500 hits. Maximum vector error was 3.04e−6 pixels on CPU and 1.06e−5 on Metal. The 2e−5 bound permits about two units of FP32 coordinate rounding on a 100-pixel-wide gate. No object IDs or validity flags may differ. Motion EXR inspection confirmed float components and a UINT mask. CLI and MCP agreed byte for byte on the shuttered plane. Tests cover position and normal edits, malformed arrays, hold interpolation, fractional reads and replay.

| Frame 17 | CPU render | Metal render | CPU vs Metal linear RGB L2 |
| --- | ---: | ---: | ---: |
| Sharp | 3,811.93 ms | 102.57 ms | 1.164e−4 |
| Eight shutter slices | 4,010.34 ms | 134.70 ms | 4.646e−7 |

The short cache is an interchange and correspondence check. It does not measure streaming cost, fibre scattering, the quality of a weave model or changing topology. The host may change a diagonal when tessellating a deforming quad. Triangulate before capture. The current evaluator decodes the complete changed surface for each slice.

`make -j5 test`, `make -j5 app-usd` and `python3 -u tests/mac_app.py` passed. In the first window comparison the CLI requested 128 spp while imported shots default to 32. At the matched 32 spp the Mac and CLI produced identical raw RGBA, geometry and motion at fractional frame 2.5, with 21.15 ms reported on the second Mac render.

## Portable motion check

2026-12-25 · Source `87f5729`, M5 Max and macOS 27.4. In an isolated source tree, `MACOSX_DEPLOYMENT_TARGET=15.0 make -j5 HAVE_EXR=no test app` passed. Verified a timestamped, private Developer ID arm64 build with system libraries only. No public release. The portable build excludes the optional layered shading SDK, OpenEXR, standalone USD helper and updater. Deployment target inspection is separate from running macOS 15.

- Ran the [Mac harness](../tests/mac_app.py) against the signed app and matching portable CLI. Passed the standard window, render and export checks. Repeated with `--meridian` and the [lighter shot](MERIDIAN.md#particle-study). At 480 × 288 and 32 spp, frame 41 took 625.57 ms including first setup, frame 2.5 took 232.39 ms. The fractional render matched the portable CLI in RGBA, geometry and motion bytes.
- The portable CLI rendered frames 39–43 from the same file with `--limit 2`, then `--resume` reused two completed frames and finished all five. The captured cloth rendered at frame 17.5. These are measurements from the development Mac. The [subsequent Air check](#macbook-air-motion-check) used the same shot.
- Replayed the full SDK Meridian shutter frames 1, 41 and 96 on the updated renderer at 960 × 576, 256 spp, Gaussian, eight time slices. Both half EXR and preview PNG matched the saved pre-particle film byte for byte at all three times.

The first extended run pointed the portable harness at a development MCP executable. The optional glTF Cards check failed while Meridian matched. Both importers used their documented defaults, a conductor in the portable build and OpenPBR in the layered build. Across those defaults geometry was identical but RGB relative L2 was 0.9834 with the layered image as reference. `import-gltf --shading native` yielded equal snapshots. Both builds then rendered that snapshot with identical RGBA and geometry at 32 spp. With the matching portable CLI and MCP, the complete signed-app run passed, including Cards and Galleria. Peak child RSS was 525.7 MiB across the run. Build profiles remain intentionally distinct.

## Private motion archive

2026-12-25 · Private preview 5, version 0.1.0, arm64 from `87f5729`. Tested on M5 Max, macOS 27.4, Xcode 27.3. Apple accepted the Developer ID app in 19.71 s with zero reported issues. The [notarisation helper](../tests/private_upgrade.py) submitted only the signed application. After stapling the ticket, packaged the app, two native shots, reference movie, test notes and licences. No GitHub binary release or update feed.

- Extracted the delivery ZIP with `ditto -xk`. The archive passed `unzip -tq`. Checked the app with `codesign --verify --deep --strict`, `xcrun stapler validate` and `spctl --assess --type execute -vv`. Gatekeeper reported Notarized Developer ID. All accompanying files matched their pre-package bytes.
- Ran the [Mac harness](../tests/mac_app.py) with its bundle path set to the extracted app and `--meridian` pointing to the extracted Meridian Motion shot. The matching portable CLI and MCP checks passed. Frame 41 took 206.43 ms and 2.5 took 201.28 ms at 480 × 288, 32 spp, four shutter slices. The fractional colour, geometry and motion files matched the CLI exactly. Peak child RSS was 537.1 MiB across the harness. These are individual observations with other tests active.
- Rendered the extracted scenes with the portable CLI. Meridian frames 39–43 paused after two frames, resumed with two reused frames and finished all five. RGBA, geometry and PNG matched the pre-package results on every frame. Silk at frame 17.5 also matched the prior motion vectors. The reference movie decoded as 96 frames at 960 × 576 and 24 fps. See the [subsequent Air check](#macbook-air-motion-check). The macOS 15 runtime check remains open.
- The repository check `make -j5 test` passed, including CLI and MCP replay. Inspected the sphere and room previews and verified the 320 × 200 and 160 × 120 half EXR windows on the full build.

### Private preview delivery

2026-12-25 · On the M5 Max, macOS 27.4, Tailscale CLI 1.107.296. Rechecked the SHA-256 of the 10,757,813-byte preview 5 archive against the tested copy. One `tailscale file cp` transfer to the selected Mac completed successfully. The [receiving Mac](#macbook-air-motion-check) later launched the preview and rendered the supplied scenes.

The [delivery helper](MAC.md#private-preview-delivery) then passed `python3 tools/deliver_preview.py --check "$ZIP"` on a staged copy and the live pairing without sending another file. The four offline tests in `python3 tests/deliver_preview.py` cover changes of address and name, replacement or unavailable peers, app verification, dry runs and dispatch of the same bytes that passed verification.

After adding these tests to `make -j5 test`, the full run passed including CLI and MCP. Inspected both previews and half EXR windows. The 160 × 120 room at 32 spp measured 0.00000104 CPU/Metal relative linear L2.

## MacBook Air motion check

2026-12-25 · Private preview 5 on the 8 GiB Apple M2 MacBook Air. The tester reported Meridian Motion render times of 4.64 s and 4.48 s, in that order. The supplied scene starts at frame 41, 480 × 288, four shutter slices, with a 32 spp app default. These are reported elapsed times. Exact frame numbers, per-stage timings and peak memory were not captured. The [motion exercises](../ROADMAP.md#acceptance-checks) including range rendering, Silk and the Particles shape edit and undo worked.

With Particles open, dragging Meridian Motion onto the app failed to load it. File → Open Scene succeeded. The prior SwiftUI handler could acknowledge a drop and silently return if its asynchronous file URL lookup failed. We have no trace of the original Finder gesture to establish the cause on the Air.

### Scene replacement over the Metal canvas

2026-12-25 · M5 Max, macOS 27.4, Xcode 27.3. The [desktop check](../app/AppChecks.swift) locates the file URL destination over the centre of the actual Metal image after picking a particle, editing a shared sphere to a disc and undoing. It uses a private AppKit pasteboard and a simulated dragging session. It checks first-file feedback, cancellation, rejected web URLs, unsupported extensions, move-only operations and recovery from an invalid snapshot. A valid drop interrupts a fresh particle render. The test clears the pasteboard immediately and waits for the new scene, cleared selection and history, and drawable presentation. The [Python harness](../tests/mac_app.py) compares the opening frame’s linear RGBA and geometry bytes to the CLI before seeking to 2.5 and comparing RGBA, geometry and motion.

- `make -j5 test` passed on the development build and in a clean portable tree with `MACOSX_DEPLOYMENT_TARGET=15.0` and `HAVE_EXR=no`. Inspected the sphere and room previews and full-build half EXR windows. Room, lens and fog relative linear L2 were 0.00000104, 0.00000030 and 0.00000040.
- `MOTE_CAPTURE=Drop make -j5 test-app` passed with the 100 × 80 pennant at 32 spp and exact opening and fractional comparisons. An earlier capture of all checkpoints revealed a border across the header and stopped on a later import screenshot error. Moved the border to the window edge and added named checkpoint capture. Inspected the corrected frame.
- `make -j5 app-usd` then `MOTE_CAPTURE=Drop python3 tests/mac_app.py --meridian "$DIR/Meridian Motion.mote"` passed. Inspected the filename and border over Particles. On the 480 × 288, 32 spp Meridian shot, frame 41 took 255.53 ms and 2.5 took 293.75 ms in this run. Both comparisons were byte exact. The USD film matched the CLI, and the standard import and MCP checks passed.

### Private preview 6

2026-12-25 · M5 Max, macOS 27.4, Xcode 27.3. Rebuilt the portable arm64 app with the same 15.0 deployment target and feature exclusions as preview 5. The signed app passed the Meridian window check and CLI comparisons. Apple accepted the app in 19.84 s with no reported issues. Stapled the ticket, assembled the 10,786,440-byte ZIP, extracted with `ditto -xk` and verified `unzip -tq`, the signature, staple and Gatekeeper assessment. Both shots, the reference movie and the licences match preview 5 byte for byte.

The portable CLI replayed Meridian Motion at frame 41 and Silk at 17.5, 32 spp, seed 42, Metal, geometry and motion respectively. Linear RGBA, geometry and PNG were byte identical to the earlier portable reference for each scene. Silk motion bytes also matched.

The extracted app passed the Mac harness with the matching portable CLI and MCP. The simulated drop opened frame 41 in a render measured at 256.00 ms, followed by 269.82 ms at frame 2.5. Both raw comparisons passed. Peak child RSS was 528.0 MiB during the full harness. `python3 tools/deliver_preview.py --check "$ZIP"` passed and one `--send` transfer completed to the paired Mac. The tester subsequently confirmed that the Finder drop fix worked on the 8 GiB M2 Air. No new timings or separate hover and cancellation observations were supplied.

## Tapered strands

2026-12-25 · Apple M5 Max, 128 GiB, macOS 27.4, Xcode 27.3, Python 3.13.12. [Scene format and controls](INTERFACES.md#tapered-strands) · [derivation and layout](DESIGN.md#tapered-strands). All comparisons below use raw linear data before display. No external groom assets or additional dependencies.

### Intersection controls

`python3 tests/interfaces.py --strands` uses an [independent reference](../tests/strands.py) at 69 × 55. Minimise squared distance minus squared radius over the family of balls and bisect the camera ray for the first valid boundary. Each backend matched all hit and miss decisions and IDs. The error combines axial depth in metres and three normal components using Euclidean distance.

| Case | Hits | Worst CPU | Worst Metal |
| --- | ---: | ---: | ---: |
| Constant diameter | 515 | 1.33e-6 | 1.05e-6 |
| Linear taper | 420 | 2.89e-6 | 2.97e-6 |
| Widening with mirrored nonuniform scale | 410 | 1.38e-5 | 1.40e-5 |
| Near plane through the sweep | 442 | 3.35e-6 | 2.69e-6 |

Axial and contained-tip probes, duplicate segment ordering, mixed linear triangle refinement and transformed selection bounds passed. The layered build also exercised OpenPBR and rejected explicit opacity, solid transmission and subsurface inputs. The [Whiskers fixture](../fixtures/whiskers.mote) at 160 × 100, 32 spp, seed 42 had zero ID differences and CPU/Metal relative RGB L2 of 1.75e-6. MCP exposed all four strand fields and the default multiplier. Invalid topology and widths failed. Independent edits to counts, centres, diameters and scale changed both buffers. Two MCP draws of each revision matched the corresponding CLI colour and geometry byte for byte.

### Feather and grid

[Plume](../fixtures/plume.py) uses seed 5729 to generate a gold shaft and 410 barbs in four groups with 4,172 total segments, three area lights and a two-triangle background. At 320 × 200, 8 spp and render seed 42, the first solver had relative RGB L2 of 0.01487 with four adjacent segment differences and one coverage difference. A fused ray residual and contacts relative to the first endpoint reduced the error to 0.005582. The remaining three differences in 64,000 centre rays were between adjacent segments on the same strand. Instance, material and light IDs all agreed. The colour error includes discontinuous secondary paths in a densely overlapping scene. Keep the exact Whiskers checks and report these differences separately.

Rendered the full feather using `build/mote-render render build/Plume.mote --width 1280 --height 800 --spp 256 --seed 42 --aovs geometry --format all --output build/plume-final` after generating the scene as in the interface guide. One Metal run took 7.945 s through render, including 7.748 s GPU beauty, with other checks active. Inspected the PNG. The RGB half EXR and four float plus four unsigned geometry channels passed readback for all 1,024,000 pixels.

### Strand timing and regressions

Ran `make app` then `python3 bench/strands.py --before "$BEFORE/build/mote-render"` with the saved c16b497 executable and its original sibling source and shader files. Without `--before` only the strand tests run. Final pass after the desktop suites, Metal, geometry enabled, raw output, seed 42. Each row is a fresh process. Acceleration storage excludes the position table, temporary buffers and film. RSS is the peak process measurement from `/usr/bin/time -l`.

| Scene | Film and spp | Load ms | Acceleration wall ms | Acceleration bytes | Beauty GPU ms | Render ms | RSS MiB |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Plume | 320 × 200 × 8 | 2.61 | 11.33 | 379,008 | 17.04 | 80.82 | 33.30 |
| 10,000 strands | 160 × 100 × 4 | 30.17 | 11.54 | 803,520 | 2.07 | 97.92 | 31.41 |
| 100,000 strands | 160 × 100 × 4 | 88.16 | 14.52 | 8,012,480 | 0.80 | 162.56 | 78.80 |

The Plume CPU reference took 1,376.94 ms to render with 17.28 MiB peak RSS. Each grid has one group of two-point strands. The 10,000 and 100,000 grids covered 2,818 and 2,769 centre rays respectively and replayed exactly on Metal. Repeated beauty command times were 4.10 and 1.70 ms. This small fixed film measures sparse coverage and setup cost. It cannot establish throughput for a dense production groom. A separate 100,000-strand run with `MTL_DEBUG_LAYER=1` and `--hit-order stable` matched the Fast colour and geometry exactly.

The original combined analytic pipeline raised the Particles GPU median from 30.22 to 38.92 ms under concurrent tests. Added a separate strand specialization. Two subsequent series each alternated ten launches per executable at 256 spp. Studio at 160 × 120 measured 14.53 → 13.96 and 12.68 → 13.46 ms, Particles at 240 × 144 measured 26.91 → 27.48 and 19.48 → 19.32 ms. All four series matched the old linear and geometry buffers exactly. Timings varied with concurrent load. No sustained speedup established.

- `make -j6 test` passed, as did `MACOSX_DEPLOYMENT_TARGET=15.0 make -j5 HAVE_EXR=no test app` in a separate tree without the layered SDK. Repeated the final `--strands` suite there. Two copies of a tapered segment, one moving and one statically sheared, passed a four-slice midpoint shutter at 64 × 40, 8 spp on both backends. Centre geometry matched the instantaneous shot and motion vectors matched projected translation. Sheared animation keys remain invalid. Inspected the sphere and room PNGs and EXR windows at 320 × 200 and 160 × 120. Sphere, room, lens and fog relative linear L2 were 0.00005036, 0.00000104, 0.00000030 and 0.00000040. No existing thresholds changed.
- `python3 tests/interfaces.py --minify --stress` passed including 32 replays per smooth-glass filter. Ran `build/boundaries` and `build/traversal` with `MTL_DEBUG_LAYER=1`.
- Upstream OpenUSD 26.05 passed `make -j5 test-record` including headless primvars, `make test-viewer` and `make test-cli-usd`. Verified actual 597 × 540 Metal viewport edits and CLI half versus usdrecord float linear RGB relative L2 of 0.00021261 on Swarm. Isolated Blender 5.3.1 passed `make test-blender` and `make test-blender-ui`, including point clouds, cloth, multilayer passes and viewport edits. These are existing host paths. No new groom import was tested.
- `MOTE_CAPTURE=Plume make -j5 test-app`, `make -j5 app-usd` and `python3 -u tests/mac_app.py --meridian "$DIR/Meridian Motion.mote"` passed. Inspected the selection panel and segment count. Opening Plume and setting Lagoon to 1.65 matched the respective CLI and MCP linear results. Base geometry matched too. The saved scene equalled the MCP edit. Undo restored both original buffers. The Meridian replacement at 41 and fractional frame at 2.5 matched the CLI.
- Remaining gaps include subpixel coverage, joint interiors seen from inside the sweep, single-precision geometry far from its origin, stable per-strand passes, control-point motion, groom translation and a dedicated fibre model. The feather uses conductor and diffuse materials.

### Private preview 7

2026-12-25 · The portable arm64 app targets macOS 15.0, with system libraries only. The private Developer ID build passed the signed window suite. Apple accepted the single app in 20.59 s with zero issues. Stapled and verified the ticket. The 10,919,753-byte ZIP passed `unzip -tq`, extraction, signature, staple and Gatekeeper checks. Meridian Motion frame 41 and Silk frame 17.5 at 32 spp and seed 42 still matched their previous portable reference in RGBA, geometry and PNG, plus motion for Silk.

The extracted app passed the full portable window harness on the M5 Max. Plume at 640 × 400 and 32 spp took 207.59 ms, followed by 290.02 ms for the width edit and 287.49 ms on undo. Peak child RSS was 533.0 MiB across the harness. These observations include concurrent work. The archive contains the previous motion examples plus Whiskers and the bundled Plume scene. The paired Mac check and one Taildrop transfer completed. Launch, timing and interaction on the receiving Air are pending.

## Linear groom exchange

2026-12-25 · Apple M5 Max, 128 GiB, macOS 27.4, Xcode 27.3, Clang 21, Python 3.13.12, OpenEXR 3.5.5, upstream OpenUSD 26.05 and Blender 5.3.1 arm64 build 6dba84d904e6. [Controls and picking](INTERFACES.md#groom-import-and-picking) · [data layout](DESIGN.md#strand-attributes-and-exchange) · [supported USD inputs](USD.md#linear-basiscurves).

[Native Reeds](../fixtures/reeds.mote), [USD Reeds](../fixtures/reeds.usda) and the [Blender authoring script](../tests/blender.py) describe the same three strands using independent local coordinates, widths and host transforms. There are 3, 4 and 2 control points, 6 segments, a mirrored nonuniform instance, source IDs 71, 19 and 45, three root UVs, one light and a two-triangle floor. Compare linear RGB before display mapping at 160 × 120 and seed 42. Each host path below used a real render.

| Comparison | spp | Relative RGB L2 |
| --- | ---: | ---: |
| Headless OpenUSD CPU vs Metal | 32 | 7.8e-7 |
| OpenUSD vs independent Mote file, CPU / Metal | 8 | 6.45e-7 / 1.53e-6 |
| OpenUSD colour and roughness texture, CPU vs Metal | 8 | 2.37e-6 |
| Mote half EXR vs usdrecord float EXR | 32 | 2.02e-4 |
| Blender final EXR vs independent Mote file | 32 | 1.95e-6 |
| Blender root colour EXR vs three independent solid materials | 32 | 1.22e-6 |
| Blender file import with source lighting vs independent Mote file, CPU / Metal | 8 | 2.59e-6 / 2.17e-6 |

### Import and selection checks

- `make -j5 test-record` includes usdchecker and `--check-reeds`. A run measured 15.20 ms for stage and translation, 303.44 ms CPU and 111.19 ms Metal including setup. Hydra changed widths to 0.625 and back in 8.65 and 7.67 ms, then counts to [2, 3, 4] and back in 10.33 and 8.21 ms. Each edit matched a fresh Metal render and checked geometry. Both resets restored the initial film exactly. In `make test-viewer`, the 597 × 540 usdview image had 108, 251 and 108 clay pixels along the middle row.
- `make test-cli-usd` checked all four supported width interpolations and centimetre scale. The frozen snapshots matched direct beauty and geometry byte for byte on each backend. The original Mote file matched every ID. Malformed counts, missing and zero widths, cubic and periodic topology, ribbon normals, unsupported primvars, wrong UV count and duplicate IDs failed. The [image test](../tests/interfaces.py) also bound PNG colour and roughness through uniform st, rejected a tangent normal and verified an edited root changes the film.
- `make test-blender` ran isolated background renders. Measured 218.95 ms for Reeds and 197.68 ms for the three-colour variation including EXR write. Tests also covered grouping by material, unit scale, visibility and invalid attributes. `make test-blender-ui` passed the existing rendered viewport edits. The groom-specific Blender checks use background final rendering. `make test-exchange` covered both a file containing only strand geometry and the mixed scene. The upper bound was 3.085 m and all IDs agreed. After deleting the temporary input, the MCP server retained the Blender conversion and reproduced Metal colour and geometry exactly. The USD test checks the same isolation and edits shared width.
- `python3 tests/interfaces.py --strands` compared a two-texel root emission texture with two solid emitters on both backends, byte for byte. The new `mote_strand` lookup follows the geometry AOV to a mesh, strand, segment and optional authored values. Changing an ID preserved colour. Moving a root changed colour and preserved geometry, with exact CLI and MCP repeats. The layered build accepted texcoord and rejected tangent, bitangent and normalmap nodes. An st value alone cannot define a tangent frame.
- Ran `MOTE_CAPTURE=Reeds make -j5 test-app`, `make -j5 app-usd`, `MOTE_CAPTURE=Reeds python3 tests/mac_app.py --meridian "$DIR/Meridian Motion.mote"` and `MOTE_CAPTURE=External python3 tests/mac_app.py --exchange "$RUN/Reeds.blend"`. The final harness clicks a pixel from primitive 4 of instance 2, checks source ID 19 and UV (0.5, 0.5), then clears the pick. The direct USD render matched the CLI, with ID 45 on segment 6 of the mesh. The Blender preview showed 3 strands, 2 triangles and 2 materials. The committed import at 960 × 720 and 32 spp matched CLI colour and geometry in stable hit order. Inspected both windows.
- `make -j6 test` and a separate `MACOSX_DEPLOYMENT_TARGET=15.0 make -j5 HAVE_EXR=no test app` without local SDKs covered both configurations. Sphere, room, lens and fog relative L2 remained 5.036e-5, 1.04e-6, 3.0e-7 and 4.0e-7. Inspected the sphere and room PNGs and EXR windows. Also ran `python3 tests/interfaces.py --minify --stress` and the traversal and boundaries binaries under the Metal validation layer. No threshold changes or new dependencies.

### Quill measurements

Use the Blender test directory printed by `make test-blender` as RUN. All generated files stay under ignored build/. Each conversion includes process startup. Five calls per format returned equivalent snapshots within each format. First start and median of the next four were 240.37 / 227.73 ms for USD and 1179.58 / 1023.94 ms for Blender.

```sh
python3 bench/strands.py
python3 bench/grooms.py --usd --blend "$RUN/Reeds.blend"
python3 bench/grooms.py --quality
python3 fixtures/plume.py --roots > build/Quill.mote
build/mote-render render build/Quill.mote --width 1280 --height 800 --spp 128 --seed 42 --aovs geometry --format all --output build/quill
```

Quill uses the same 411 strands and 4,172 segments as Plume. Two rows of an 8 × 2 texture colour the barbs. The original three lights and metallic and diffuse surfaces remain. Six alternating launches per scene at 640 × 400, 32 spp, seed 42, gave identical geometry across scenes, distinct colour and exact per-scene replay. Median GPU beauty time after the first launch was 235.32 ms for Plume and 279.46 ms for Quill. A second series gave 124.06 and 137.85 ms. The first series used 379,008 acceleration bytes for either scene and peak process RSS of 51.58 and 59.70 MiB on the first pair. Lighting paths, textures and surface values differ. Machine load varied. These observations do not isolate texture fetch cost. The larger Quill render took 5.80 s including renderer setup, 6.06 s through file output. Inspected the PNG and verified beauty and geometry EXRs.

| Quill at 320 × 200 | CPU vs Metal linear RGB L2 | Share of squared error in ten pixels | Adjacent segment ID differences |
| --- | ---: | ---: | ---: |
| 8 spp | 0.008133 | 95.05% | 3 |
| 32 spp | 0.011565 | 93.14% | 3 |
| 128 spp | 0.004956 | 62.61% | 3 |

The 32 spp comparison exceeds 1%. The benchmark reports the measured error separately from the analytic and frozen-replay gates. In all three cases only neighbours on the same strand differed among 64,000 centre picks. No object, material, light or strand changed. Dense overlaps can amplify small differences in secondary paths. The source of each outlier has not been isolated. Plume at 8 spp retained 0.005582 relative L2 with the same three neighbouring segment differences. The 10,000 and 100,000 strand grid tests replayed exactly on Metal.

Open issues include interior joints, coverage of very thin strands, far-origin precision, spline interpolation, animated grooms and physically based fibre scattering. The ID lookup needs the original revision. There is no persistent strand-ID image plane or automatic tracking across topology changes. The tests do not establish feature parity with other renderers.

### Private preview 8

2026-12-25 · Portable arm64 app targeting macOS 15.0. The signed window run passed before submitting the app alone. Apple accepted it in 19.99 s with zero reported issues. Stapling, signature, Gatekeeper, ZIP integrity and byte checks passed. The 11,095,596-byte archive includes Quill, native Reeds at 640 × 480 and the original optional Blender fixture. The portable and development CLIs agreed exactly on both new native scenes at 32 spp. Meridian Motion frame 41 and Silk frame 17.5 matched the previous portable reference in linear RGBA, geometry and PNG, plus motion for Silk.

The extracted app passed the window and Blender import suites. Peak child RSS across the main harness was 536.9 MiB. The bundled adapter took 1818.92 ms for one Reeds.blend conversion. The committed import matched CLI beauty and geometry. The private build excludes direct OpenUSD, OpenEXR, layered OpenPBR and updates. The paired Mac check and one Taildrop transfer succeeded. The Air tester later confirmed the build worked. No individual feature timings were supplied.

## Fibre scattering

2026-12-25 · Apple M5 Max with 128 GiB, macOS 27.4, Xcode 27.3, Clang 21, Python 3.13.12. [Scene controls and MCP](INTERFACES.md#hair-material) · [transport and assumptions](DESIGN.md#fibre-scattering) · [original Tresses generator](../fixtures/tresses.py).

### Single-fibre reference

`make build/fibre && build/fibre` integrated each marginal with 65,536 steps. The joint integral used 512 × 512 directions per state. The estimator used 262,144 draws for each state. The test also checks root-to-tip tilt, front and rear directions, and a separate sum through 100 specular orders at normal incidence. The final column reports the largest first-moment component error between the samples and the integrated mixture.

| Case | Integrated PDF | Linear RGB energy | Moment error |
| --- | ---: | --- | ---: |
| Unpigmented | 0.999999706 | 0.9999997 in each channel | 0.0007747 |
| Grazing | 1.000000577 | 1.0000005 in each channel | 0.0012272 |
| Axial, maximum roughness | 1.000001397 | 1.0000014 in each channel | 0.0009907 |
| Minimum roughness | 0.999997635 | 0.9999976 in each channel | 0.0007984 |
| Pigment, dye and absorption | 0.999999868 | 0.5572745, 0.1179332, 0.1313234 | 0.0021311 |

`MTL_DEBUG_LAYER=1 python3 tests/interfaces.py --hair` rendered a 51 × 35 full-frame cylinder with a white environment. Scattering-only sampling returned one to within 2e−6 per channel. With environment importance sampling and MIS, mean RGB at 64 spp was 0.99941857 CPU and 0.99941849 Metal. A rear directional light at 8 spp gave 3.42e−7 CPU/Metal relative linear RGB L2. Doubling the scene scale darkened the absorbing fibre. Halving absorption then recovered the original RGB exactly. Another instance and an adjacent but different strand still blocked the light. Disabling the other instance’s shadow rays recovered the unoccluded frame. The suite exercises the CLI and MCP inventory, resolved defaults, invalid assignments, independent edits, geometry and two raw replays per field.

Whiskers with the first material changed to hair at 160 × 100, 32 spp, depth 10, seed 42 initially gave 0.020678 relative L2. Three pixels near joints accounted for 84% of squared error. Suppressing just the incident span left a duplicate boundary at shared caps. The final overlap check and transverse frame gave 2.58e−6 with exact centre IDs. The mixed OpenPBR sphere case at depth 3 gave 7.18e−6. Both are below the existing 0.001 strand comparison tolerance.

### Tresses

```sh
python3 bench/fibre.py
python3 bench/fibre.py --convergence
python3 fixtures/tresses.py > build/Tresses.mote
build/mote-render render build/Tresses.mote --width 1280 --height 800 --spp 512 --seed 42 --backend metal --format all --aovs geometry --output build/tresses-final
```

The study contains 270 strands, 16,200 tapered segments, two backdrop triangles, four rectangular lights and a finite lens aperture. The CLI uses seed 42, depth 10 and geometry output unless noted. GPU beauty is elapsed command time. Initial timings include concurrent test activity.

- At 160 × 100 and 16 spp CPU render took 4348.31 ms and Metal 187.99 ms including setup, with 44.18 ms in GPU beauty. The centre IDs agreed. Relative RGB L2 was 0.175114. The linear RGB means were 0.1439044 and 0.1445076.
- The 640 × 400, 32 spp Metal run and replay had identical RGBA32F and geometry. GPU beauty took 1019.43 and 1431.68 ms. Peak process RSS was 63.81 and 64.33 MiB. The acceleration structures used 1,329,024 bytes. The Mac development window rendered in 1039.81 ms with 1007.63 ms in GPU beauty. App, CLI and MCP raw colour matched for Tresses and for applying Hair to Reeds. Undo restored Reeds colour and geometry.
- With only the two rear lights, white dye and redness 0.1, melanin 0.05 and 3 gave full-frame RGB means of 0.2923454 and 0.0210747 at 320 × 200 and 64 spp. Geometry matched exactly.
- At 1280 × 800 and 512 spp, Metal took 38.30 s including 38.00 s GPU beauty. Inspected the PNG. The RGB half EXR check covered 1,024,000 pixels, peak 5.79297 and maximum rounding error 0.00195217. Geometry EXR passed four float and four unsigned channels.

The separate depth sweep uses 96 × 60 and raw RGB only. Both errors use the norm of the seed 42 CPU frame as denominator. The last column compares Metal seeds 42 and 7919.

| Depth | spp | CPU mean | Metal mean | CPU / Metal L2 | Metal seed change L2 |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 16 | 0.0769132 | 0.0769133 | 0.0000457 | 0.9964458 |
| 2 | 16 | 0.1133190 | 0.1132770 | 0.0398804 | 0.8869005 |
| 4 | 16 | 0.1361846 | 0.1369969 | 0.1131523 | 0.8689085 |
| 10 | 16 | 0.1448535 | 0.1462787 | 0.1658237 | 0.8466126 |
| 10 | 64 | 0.1406326 | 0.1414747 | 0.1041980 | 0.4798200 |
| 10 | 256 | 0.1423219 | 0.1427039 | 0.0531700 | 0.2532232 |

The error grows on indirect paths and falls with more samples. The results are consistent with paths diverging among fine overlapping fibres. They do not establish the cause of every residual or bound systematic bias. Dense grooms remain noisy. The single-fibre tests remain independent gates. Further work includes temporal stability, glints, deformation, subpixel coverage, noncircular cross sections and translation of host hair shaders.

### Fibre integration checks

- `python3 bench/strands.py --before PATH_TO_PREVIOUS_CLI` compared ten alternating 256 spp launches per build against 8488510 with its original shaders. Studio and Particles matched exactly in raw beauty and geometry. Median GPU beauty moved from 17.82 to 18.18 ms and 39.803 to 39.996 ms under load. Plume at 320 × 200 and 8 spp gave 0.005582 relative L2, three adjacent segment ID differences and no other ID differences. Both 10,000 and 100,000 strand grids replayed exactly. `python3 bench/grooms.py --quality` measured 0.011565 for Quill at 32 spp with three adjacent segment differences.
- `MTL_DEBUG_LAYER=1` runs of `build/traversal` and `build/boundaries` passed. `python3 tests/interfaces.py --minify --stress` preserved 32 exact replays per smooth-glass filter.
- Upstream OpenUSD 26.05 passed `make test-record` including headless primvars, `make test-viewer` with live 597 × 540 Metal edits and `make test-cli-usd`. Blender 5.3.1 passed `make test-blender`, `make test-blender-ui` and `make test-exchange`. Reeds BLEND reported exact IDs and 2.17e−6 relative L2 against the native Metal reference.
- Ran `make test-app`, then `make app-usd` and `MOTE_CAPTURE=Tresses python3 tests/mac_app.py`. Checked the rendered window and shortened the two roughness labels to fit. A clean SDK-free `MACOSX_DEPLOYMENT_TARGET=15.0 make -j5 HAVE_EXR=no test app` caught missing address-space qualifiers on local shader references. The corrected build passed on macOS 27.4. Actual macOS 15 hardware remains untested.
- `make -j6 test` passed including the original sphere and indexed room. Inspected both PNGs and half EXR headers. The sphere relative L2 was 5.036e−5 and fog 4.0e−7. `python3 bench/atelier.py --glaze` gave stratified relative RMS L2 of 0.2327212, 0.1173118 and 0.0595088 at 32, 128 and 512 spp. All four 720 × 450, 64 spp frames matched exactly.
- `python3 bench/grooms.py --usd --blend "$RUN/Reeds.blend"` measured median subsequent conversions of 228.99 ms from USD and 811.83 ms from Blender, including process launch. The reader keeps the original surface until an explicit hair assignment.

### Private preview 9

2026-12-25 · Portable arm64 app, deployment target macOS 15.0. The signed window test passed with Tresses at 640 × 400, 32 spp, 235.38 ms preview, 507.08 ms GPU beauty and 524.47 ms total on the M5 Max. Tresses colour and geometry matched exactly between two launches of each of the portable and development CLIs. Apple accepted the app alone in 19.93 s and reported zero issues. Stapling, Gatekeeper assessment, signature, scene bytes and ZIP integrity passed. The private archive is 11,387,680 bytes. Meridian Motion frame 41 and Silk frame 17.5 preserved the prior portable colour, geometry and PNG plus Silk motion. The same direct USD, EXR, layered material and updater exclusions apply.

The extracted app passed the Meridian drop and fractional frame checks, Hair assignment and undo, Tresses replay and isolated Blender import. Tresses took 1039.98 ms in the extracted app on the same M5 Max. Peak child RSS across the main window harness was 528.6 MiB. The Reeds BLEND conversion took 876.52 ms and the imported scene matched the CLI colour and geometry. In a separate portable CLI check, changing Amber melanin from 0.7 to 2 at 32 spp lowered the mean RGB over 34,678 Amber centre hits from 0.266583 to 0.121473. The entire geometry buffer matched. The paired Mac check and one Taildrop transfer succeeded. See the [Air report](#air-reeds-retest) for timings and the two issues identified in this build.

### Air Reeds retest

2026-12-25 · Preview 9 on the 8 GiB M2 MacBook Air. The user measured **10.99 s** and **9.60 s** for Tresses and **8.74 s** after the Amber melanin edit. These are individual timings with a material change on the third run. They do not establish a speedup.

After Apply Hair, Undo was missing in Free view. The supplied image also showed dark wedges at the Reeds joints. Reproduced both locally, including a second issue where the window took ⌘Z even with no window history. The earlier model-level undo check bypassed that menu route.

## Reeds joint shading

2026-12-25 · M5 Max, 128 GiB, macOS 27.4, Xcode 27.3, Apple Clang 21, Python 3.13.12, OpenEXR 3.5.5. Compared with `d43dbdc` and its original shaders. [Reeds](../fixtures/reeds.mote) groups three wide polylines into one instance. Apply Hair assigns a scattering material to that whole group. It preserves the six segments, angular silhouettes and existing gaps above the floor.

Two issues contributed to the dark joins. A departing ray could hit an adjacent segment while still inside the first segment, counting the same crossing twice. The shading direction also changed abruptly at the joint. Both backends now test that entry against the source span and blend shading directions at bends. See the [design](DESIGN.md) for the immediate-neighbour restriction. This is still a piecewise linear groom with approximate joint shading.

`python3 bench/fibre.py --reeds --before PATH_TO_PREVIOUS_CLI` assigns a default white Hair material to instance index 1. The Metal render uses 640 × 480, 256 spp, depth 10 and seed 42 to match the stationary Free view. For each horizontal or vertical pair of pixels across a segment boundary within object 2, take the absolute difference of their linear RGB channel means. Average each set of differences separately.

| Segment IDs | Pixel pairs | Preview 9 | Corrected |
| --- | ---: | ---: | ---: |
| 1–2, right | 33 | 0.0034081 | 0.0024109 |
| 3–4, centre lower | 51 | 0.0064813 | 0.0024669 |
| 4–5, centre upper | 29 | 0.0327851 | 0.0019474 |

At the upper centre bend the mean discontinuity fell 94.1% and the maximum fell from 0.1077914 to 0.0124190. Geometry bytes matched exactly. Repeating the same comparison with `--seed` set to 7919, 217, 809 and 9651 preserved geometry in every pair. Across all five seeds the upper centre step fell by 91.3–94.8% and the lower centre step by 48.6–64.6%. The right joint was less consistent. Seed 809 increased its step by 0.11%, while the other four seeds reduced it by 21.1–46.0%. One timing pair under load measured 340.30 and 310.66 ms render time, 259.83 and 230.46 ms GPU beauty, with 63.56 MiB peak RSS for the new run. At 160 × 120 and 128 spp, CPU and Metal gave 3.224e−6 relative L2 with zero ID differences. The development and portable Metal renders at 640 × 480 matched in raw colour, geometry and PNG.

- [Hair tests](../tests/hair.py) compare a straight fibre before and after splitting it in two, lit by a sun along (0, 0.28, −0.96), at 51 × 35, depth 1 and 8 spp. The geometry is analytically identical, so the new relative L2 limit of 1e−5 allows only float error. The old CPU gave 0.994254. The corrected CPU gave 9.09e−8 and Metal 9.34e−8. Both preserved occlusion after a gap in a folded strand, between strands and across instances. The split white furnace stayed within 2e−6. Existing thresholds are unchanged.
- `python3 bench/fibre.py` measured 474.72 and 488.17 ms GPU beauty for Tresses at 640 × 400 and 32 spp with exact replay. IDs matched at 160 × 100. With `--convergence` at 96 × 60 and depth 10, CPU versus Metal relative L2 decreased from 0.1783407 to 0.1007206 to 0.0526464 at 16, 64 and 256 spp. Metal seeds 42 and 7919 differed by 0.2517611 at 256 spp. Dense groom noise remains significant.
- `make -j6 test` and a clean `MACOSX_DEPLOYMENT_TARGET=15.0 make -j5 HAVE_EXR=no test app` passed on macOS 27.4. Inspected the sphere, indexed room and corrected Reeds PNGs, EXR headers and readback results. With `MTL_DEBUG_LAYER=1`, `build/traversal`, `build/boundaries` and `python3 tests/interfaces.py --hair` passed. `python3 tests/interfaces.py --minify --stress` retained 32 smooth-glass replays per filter. `python3 bench/strands.py --before PATH_TO_PREVIOUS_CLI` preserved exact Studio and Particles colour and geometry and exact strand grid replay.
- OpenUSD 26.05 passed `make test-record`, `make test-cli-usd` and `make test-viewer`. Blender 5.3.1 passed `make test-blender`, `make test-blender-ui` and `make test-exchange`.
- `MOTE_CAPTURE=AppliedHair make -j5 test-app` passed. Inspected the labelled Undo Apply Hair action in the inspector and Undo and Redo in Free view. The desktop test sends actual menu shortcuts, exercises focused text history, moves the camera and repeats scene undo and redo through outstanding previews. It checks the restored material, selection, pose, film and geometry. Accepting an unchanged camera adds no extra undo step. A separate test caught an immediate Set & Render after undo clearing Redo before the replacement camera was ready. The corrected version preserved Redo, restored the original pixels and replayed the hair colour and geometry exactly. After `make app-usd`, `python3 tests/mac_app.py` passed again, including exact CLI colour matches for the USD scene and USD Reeds.

### Private preview 10

2026-12-25 · Signed arm64 app targeting macOS 15.0. After the immediate render fix, the signed app passed the window test. Apple accepted the app alone in 25.69 s with zero issues. Stapling, Gatekeeper, signature, scene bytes and ZIP integrity passed. All 12 packaged shaders matched the source. The final archive is 11,408,578 bytes. Direct USD, EXR, layered OpenPBR and automatic updates remain excluded from this portable package.

The extracted app passed the Meridian drop, fractional frame, Hair menu, immediate render and isolated Reeds BLEND tests. Meridian Motion frame 41 and Silk frame 17.5 matched the previous portable reference. Tresses at 640 × 400, 32 spp took 1216.18 ms total with 1196.29 ms GPU beauty on the M5 Max. Peak child RSS was 547.1 MiB across the main window checks. Reeds conversion took 1424.50 ms and the imported image and geometry matched the CLI exactly. After the paired Mac reconnected, the archive checksum and private preview checks passed. Taildrop completed one transfer of the verified ZIP. The Air retest is pending.

## Explore history

2026-12-25 · Preview 10 on the 8 GiB M2 Air showed disabled Undo and Redo after rotating the original orange Reeds scene. The previous regression started with an Apply Hair edit. Reproduced the missing action with two diffuse materials and no scene edits. The initial implementation only kept the render camera and the current pose. See [view history](DESIGN.md#independent-view) and [controls](INTERFACES.md#explore).

Tested on an Apple M5 Max, 128 GiB, macOS 27.4, Xcode 27.3, Python 3.13.12. The [desktop test](../app/AppChecks.swift) opens [Reeds](../fixtures/reeds.mote) at 160 × 120, locks seed 42, hides the inspector, starts Explore, then posts a mouse down, two drag updates and a release at an offset of 55 × 27.5 points. It invokes the Edit menu key equivalents for ⌘Z and ⇧⌘Z. Each restored camera, 256 spp Metal RGBA buffer and picking buffer matched its corresponding endpoint exactly. One undo exhausted the drag history. The saved document and last render were unchanged.

- With `MOTE_CAPTURE=OrbitHistory make -j5 test-app`, the drag took 394.74 ms, undo 239.12 ms and redo 221.58 ms to publish a fully refined Reeds preview. These individual measurements include queue time and polling. The drag also includes the 160 ms settling interval. The first interactive frame appears earlier. On the Atelier check, median 2 spp motion was 7.54 ms. The 256 spp burst matched the CLI.
- Verified pan, a simulated pinch using three dolly updates, a no-op reset, redo invalidation on reframing, rapid reset and undo, the 32-move limit, and leaving Explore. After Apply Hair, undoing an orbit preserved all three materials. Clicks on Undo Hair and Redo Hair changed the material at a fixed angle. Checked the inspector and collapsed layout in a 1020 × 680 point test window. Physical trackpad behaviour and timings on the Air remain unverified.
- `make -j6 test` passed with OpenEXR 3.5.5 and layered materials. Inspected the sphere and indexed room previews, EXR headers and readback logs. The separate `MACOSX_DEPLOYMENT_TARGET=15.0 make -j5 HAVE_EXR=no test app` build passed on macOS 27.4. `python3 tests/interfaces.py --studio` and `python3 tests/studio_exchange.py` passed with the independent Fold reference, camera edits, MCP replay and Assimp 6.0 exports. No changes to the renderer, navigation math, scene format or public controls.

### Private preview 11

2026-12-25 · The signed arm64 app targeting macOS 15.0 passed the window suite on macOS 27.4. The same Reeds test took 353.84 ms for the drag, 206.28 ms for undo and 186.97 ms for redo. Apple accepted the app alone in 25.52 s with zero issues. Signature, ticket, Gatekeeper, private example and ZIP checks passed. The ZIP is 11,439,001 bytes. All 12 packaged shaders matched the source. Meridian Motion frame 41 and Silk frame 17.5 matched the previous portable reference. The portable build still excludes direct USD loading, EXR, layered OpenPBR and automatic updates.

For the development build, `make app-usd` followed by `python3 tests/mac_app.py` passed, including orbit history, an immediate render on scene undo, exact USD Reeds colour versus the CLI, and the app versus MCP comparisons.

The extracted app reproduced both viewpoints exactly at 256 spp. Drag, undo and redo took 358.81, 203.59 and 184.50 ms respectively. The main window test peaked at 557.9 MiB child RSS. Isolated Reeds BLEND import took 1224.84 ms. Raw colour and geometry matched the CLI. After the paired Mac reconnected, the checksum and private preview checks passed. Taildrop completed one transfer of the verified ZIP. The Air user confirmed that Explore undo worked. No separate Air timings were reported.

## User Guide and preset access

2026-12-26 · Apple M5 Max, macOS 27.4, Xcode 27.3, Apple Clang 21, Python 3.13.12. The [User Guide](USER_GUIDE.md) covers 13 tasks with original window captures. The new Render menu and Shift-Command-P open the same preset library used by the inspector. In the isolated app test, saved Studio proofs without resolution, checked the filter radius and per-frame seed after reload, and compared the 192 × 144, 24 spp render set against CLI replay. The USD-enabled run measured 1.01 ms for write, read and apply, 20.78 ms total for the render with 3.11 ms on the GPU, and 540.6 MiB peak child RSS across the window test. Presets omit scene edits and workspace preferences.

- Ran `MOTE_CAPTURE=1 PYTHONUNBUFFERED=1 make -j6 test-app`, the guide builder, `make check-guide`, `make app-usd`, `python3 tests/mac_app.py`, `make -j6 test` and `python3 tests/interfaces.py --presets`. App, CLI, MCP and CPU/Metal replay passed. Inspected both preview images and EXR windows. The 320 × 200 sphere and 160 × 120 room half-float readbacks passed.
- ReportLab 4.4.10 produced a 14-page, 7,018,843-byte PDF. Checked links, outlines, bounds and rendered pages. Compared the app copy to the published PDF. Clean source builds can follow the web link without installing the publishing tools.
- The [online edition](https://moterenderer.com/guide/) passed nine website tests and Chrome checks at 1400, 390 and 320 pixels, including keyboard search, direct links and empty results. All 17 guide files and the home page matched the published bytes. Search runs in the browser. Rebuilding and reviewing both editions remains a release step.

## Nested glass

2026-12-26 · M5 Max, macOS 27.4, Xcode 27.3, Apple Clang 21. First [interior subset](DESIGN.md#nested-interiors), ideal native analytic spheres on both backends. Global fog remains excluded. No general mesh nesting, overlapping media, host support for nested materials or new caustics estimator.

### Independent axial reference

`make -j5 build/boundaries build/traversal`, `MTL_DEBUG_LAYER=1 build/boundaries` and `MTL_DEBUG_LAYER=1 build/traversal`. The control uses two concentric spheres of radii 0.50 m and 0.25 m in the normal-incidence slab limit. The outer index is 1.50 with red absorption 1/m. The inner index is 1.25 with green absorption 2/m. A separate scalar recursion enumerates Fresnel paths up to the event budget and applies exponential attenuation per segment. It includes the squared camera-medium index for the exit to air. For example the four-interface blue channel is 0.96² × (1 − (0.25/2.75)²)². No roulette, 32 × 32, seed 42, 256 spp unless noted. The 0.003 absolute tolerance covers five standard errors at 90% transmission, scaled by the squared camera index for inside views. Direct Beer tests at 8 spp use 0.000001. No existing thresholds changed.

| Channel or path | Reference | Before | CPU and Metal |
|---|---:|---:|---:|
| Outer red | 0.549778 | 0.699135 | 0.549002 |
| Core green | 0.333457 | 0.330249 | 0.332987 |
| Blue, four interfaces | 0.906430 | 0.897709 | 0.905151 |
| Blue, ten events | 0.909084 | 0.900936 | 0.907898 |
| Camera inside core, green | 0.902277 | 3.333074 | 0.902276 |
| Camera inside shell, red | 1.906193 | 2.158255 | 1.904656 |
| Internal light, green | 0.818731 | 1 | 0.818731 |
| Clipped origin, green | 0.722527 | 1 | 0.722527 |

All nine initial cases failed before the change. Reversing declaration order now produces the same outer red. Total internal reflection in the outer shell returned zero at 16 spp. Restarting the camera inside reproduced the direct Beer solution on both backends. The finite clearance test is conservative and the slab limit does not prove off-axis accuracy.

### Tidepool

- `python3 tests/interfaces.py --interiors` at 96 × 60, 32 spp, seed 42. CPU versus Metal relative linear RGB L2 was 0.00000745, then 0.00000639 after the IOR and absorption edit. CLI and MCP bytes matched per backend. The separate 0.0001 frame tolerance allows rare FP32 branch differences at curved boundaries. Colour changed while geometry stayed fixed. Rejected overlap, tangency, coincidence, a 0.1 µm gap at metre scale, fog and invalid edits.
- `python3 bench/interiors.py --before PATH/TO/mote-render` with the saved 81cdb39 worker and matching sources. After one warm-up, five exact repeats at 160 × 100 and 64 spp measured median CPU render 648.50 ms and Metal render 87.01 ms including 21.40 ms GPU beauty. At 640 × 400 and 256 spp Metal measured 908.83 ms including 824.22 ms GPU beauty. Raw colour and geometry matched across repeats. Ten alternating old and new jobs per version at 256 spp matched exactly on Studio and Particles. Median GPU beauty was 11.69 → 13.32 ms for Studio and 23.58 → 23.60 ms for Particles. Studio needs a second timing study. No speedup claim.
- The isolated capture run measured 921.10 ms total for the 640 × 400, 256 spp Metal example with 890.71 ms on the GPU. The app, CLI and MCP rendered identical raw colour before and after setting Amber to the Lagoon IOR of 1.52. During unattended window capture, the test lost key-window focus at the Reeds menu. Reopening the active test window restored the native Edit check. Undo remained enabled for the orbit and redid the exact view. The app still routes field edits separately.
- `make -j5 test-record`, `make test-cli-usd` and `make test-viewer` passed for the separate upstream OpenUSD builds. The last lens comparison had half versus float relative RGB L2 of 0.00021261. `make test-blender` and `make test-blender-ui` passed including Combined, IDs, cancellation and Metal viewport edits. These are regression checks on their existing fixtures.

## Agent and host guide

2026-12-26 · The current [PDF](../output/pdf/Mote-User-Guide.pdf) replaces the earlier 14-page edition. The 30-page, 7,950,097-byte book has two linked contents pages, fourteen illustrated tasks and fourteen setup and reference topics. Inspected all rendered pages, topic destinations, bounds, bookmarks and online links. No images of untested client or DCC installations were fabricated.

- Server 0.14.0 supports four [prompt templates](USER_GUIDE.md#ask-for-a-useful-render). `python3 tests/agent_setup.py` exercised the generated local command, both extracted bundle commands from paths containing spaces, discovery, prompt retrieval and errors, validation, a 64 × 40, 8 spp preview and PNG readback. Invalid paths failed. The two manifests passed `mcpb validate` using 2.1.2. Archive generation uses the standard library. These unsigned source launchers need a trusted built checkout.
- In isolated client settings, the generated Codex command registered a server and `codex mcp get mote --json` matched the generated TOML. Claude Code reported a connected local stdio server. No account settings changed. No live model session or desktop extension installation was tested. Other clients are configuration recipes based on the vendor references linked from the guide. No Maya or Solaris host render was attempted.
- `make check-release-guide` passed the clean-copy, bundle and smoke checks. In a disposable copy, separate edits to guide source, PDF, the server and one bundle each failed validation. A clean restore passed. The guide and two MCPB archives are tracked distribution documents. Full app packages stay private.
- `make -j6 test` passed with OpenEXR and the layered material tests. The studio controls, indexed room and both half-float readbacks passed. Inspected the two PNG previews and EXR data windows. A separate `MACOSX_DEPLOYMENT_TARGET=15.0 make -j5 HAVE_EXR=no test app` passed in a clean build tree. All 12 packaged shaders matched their sources.
- After publishing 36ecfdf, downloaded the public PDF and both MCP bundles and compared the bytes with the repository. The official MCPB 2.1.2 configuration expander resolved both extracted launchers with the chosen folder and file. The processes returned the expected scene names and four prompts. The [live guide](https://moterenderer.com/guide/) passed ten website tests and Chrome checks at 1400, 390 and 320 pixels. Verified search, keyboard navigation, empty results, client and host links, and simulated clipboard success and denial. All 18 guide files and the home page matched the deployment byte for byte.

### Private preview 12

2026-12-26 · Portable arm64 build targeting macOS 15, tested on macOS 27.4. The Developer ID app passed the signed window suite. Apple accepted the app in 26.24 s with zero issues. Verified signature, ticket, Gatekeeper assessment, ZIP integrity and extracted contents. The same 7,950,097-byte PDF shipped in the signed app and on the website. No public app binary or update feed. Direct USD, OpenEXR, layered OpenPBR and automatic updates remain excluded from the portable build. The Python MCP launchers use the separately built CLI.

- Meridian Motion frame 41 and Silk frame 17.5 matched the earlier portable references. The extracted app reproduced the checked Tidepool and matched-index images against CLI and MCP. First Tidepool render on the development Mac was 457.08 ms at 640 × 400, 256 spp, including 437.88 ms GPU. Reeds orbit, undo and redo took 387.44, 197.20 and 216.74 ms. Peak child RSS was 557.5 MiB across the main window suite. Isolated Reeds BLEND conversion took 1356.64 ms. Its render matched CLI colour and geometry. The development `make app-usd` and `python3 tests/mac_app.py` suite passed separately.
- A second `python3 bench/interiors.py --before PATH/TO/mote-render` pass gave 586.68 ms CPU and 79.56 ms Metal at 160 × 100, 64 spp. At 640 × 400 and 256 spp the Metal median was 503.15 ms including 434.66 ms GPU beauty. The alternating Studio medians were 18.33 and 15.73 ms, Particles 26.82 and 21.96 ms. Both controls retained exact colour and geometry. Timing order changed across runs. Measure under fixed load and thermal conditions before drawing performance conclusions.
- `tools/deliver_preview.py --check` passed and Taildrop completed one transfer of the verified 17,394,949-byte archive. The 8 GiB M2 Air user reported Tidepool at 6.95 s and 6.12 s after changing Amber from 1.24 to 1.52. Preset save, relaunch and application worked. Help opened the guide successfully. Network state and GPU-only timing were not reported.

## Convex glass meshes

2026-12-26 · Apple M5 Max, macOS 27.4, Xcode 27.3, Apple Clang 21.0.0, Python 3.13.12. [Stillwater](../fixtures/stillwater.mote) is an original static study with two nested faceted solids (60 and 44 triangles), five analytic spheres, a reflective floor and six lights. The low-index beads use 1.01. They approximate bubbles. The crystal around the teal inclusion is solid, with no open rim, fluid simulation, meniscus or scattering.

### Independent mesh controls

Ran `make -j6 build/traversal build/boundaries build/mote-render` then the two test binaries under `MTL_DEBUG_LAYER=1`. The prior sphere-only implementation failed all eleven mesh checks on CPU and Metal, including zero light through the oblique setup. [Boundaries](../tests/boundaries.mm) reuses the slab reference above on mirrored and non-uniformly scaled boxes, reversing declaration order as a separate control. With the [new classifier](DESIGN.md#nested-interiors), near-axis absorption, reflected paths, camera restart and clipping passed without changing the sphere limits.

| Control | Independent value | CPU | Metal |
| --- | ---: | ---: | ---: |
| Outer red, four events | 0.54977752 | 0.54900171 | 0.54900368 |
| Oblique red | 0.52055967 | 0.51960580 | 0.51960583 |
| Oblique green | 0.28730586 | 0.28677897 | 0.28677897 |
| Inside core, two events | 0.90227701 | 0.90227624 | 0.90227624 |
| Split pupil, green | 0.90936538 | 0.90948271 | 0.90948271 |
| Near clip, green | 0.72252735 | 0.72252738 | 0.72252738 |

- For incidence sine 0.6, conserve the tangential optical direction across the 1 → 1.5 → 1.25 → 1.5 → 1 stack. Predict the direct beam location using Snell’s law. A 2 mm square emitter and four-event limit isolate that path. Multiply unpolarised interface transmittances and the exponential losses over the refracted distances. With 32 × 32 pixels and 256 samples per pixel, 0.0032 bounds five standard errors of the unattenuated transmission estimator. For the 5 cm pupil centred on the side wall and distant focus, the two halves contribute 1 and exp(−0.2). Five standard errors are below 0.0009.
- `python3 tests/interfaces.py --interiors` exercised validation, hierarchy independent of instance order, failed revisions, mesh and sphere intersections, winding, concavity, face budget, fallback reasons and camera changes. CLI and MCP matched raw colour and geometry exactly per backend. At 96 × 60, 32 spp, seed 42, Stillwater relative linear RGB L2 was 0.000015164 outside and 0.000003976 with the eye inside Lagoon, 25 mm lens radius and 10 mm near clip. Tidepool was 0.000007447 and 0.000006387 before and after its edit.
- A first version placed the bottom face on the opaque floor. Relative L2 was 0.09488 even with stable Metal hit ordering. At equal mathematical depth the two traversals can still compute different FP32 distances. The fixture leaves a 0.1 mm clearance. The existing 0.0001 comparison limit is unchanged. Glass pairs are checked in the supported subset. Opaque contacts are not checked. No claim of general coincident-surface handling.

### Application and exchange checks

- The edge control in `tests/interiors.py` places a sphere centre 0.1 m from a long edge. Both adjacent face-normal projections overlap. A radius of 0.095 m clears the edge, 0.1 m and 0.105 m are rejected. A separate 2 m sphere encloses the whole mesh. These cases passed in the development and clean portable builds.
- `make -j5 app` then `MOTE_CAPTURE=1 python3 tests/mac_app.py` passed. In Stillwater the inspector identified instance 1 as the parent of instance 2 and reported both indices. The Tidepool edit hid stale data. The app film matched the CLI and MCP byte for byte on Metal. Comparing to the preceding renderer, Tidepool retained exact raw colour and geometry at 640 × 400, 256 spp, seed 42. Inspected the Stillwater PNG and the 640 × 400 linear RGB half EXR header. Readback passed for 256,000 pixels and four float plus four integer geometry channels. Noise remains visible in the reflected floor and small highlights.
- `make -j5 test-record`, `make test-cli-usd`, `make test-viewer`, `make test-blender` and `make test-blender-ui` passed. The six upstream viewer stages exercised the existing adapter. Reeds coverage returned from 251 to 108 on reset. Blender verified the viewport edit and exact final image. These are compatibility tests. They do not establish nested material translation from any host.
- `make -j5 check-release-guide` passed including MCP bundle and prompt replays. Checked all 30 PDF pages, both contents lists, bookmarks, online links and text bounds with Poppler and PyMuPDF. The app and local site contain the same 8,165,497-byte file as the repository. Search, deep links, the Stillwater image, copy controls and clipboard fallback passed in local Chrome at widths of 1400, 390 and 320 pixels.

### Performance and replay

`make -j6 test` passed on the development build. The clean portable build passed `MACOSX_DEPLOYMENT_TARGET=15.0 make -j5 HAVE_EXR=no test app`. Sphere, indexed room, lens and fog relative linear L2 were 0.00005036, 0.00000104, 0.00000030 and 0.00000040. Inspected the sphere and room PNGs and EXR data windows. The development EXR readbacks verified 64,000 and 19,200 pixels respectively.

`python3 bench/interiors.py --before PATH/TO/mote-render` used the 7a8af63 worker and matching sources for the alternating controls. For each glass scene use seed 42, one warm-up and five measured repeats. All six films matched within each backend and configuration, including geometry. Values below are medians in milliseconds for the development build on the M5 Max. Metal render includes work outside the GPU beauty commands.

| Scene | Pixels | spp | CPU render | Metal render | GPU beauty |
| --- | --- | ---: | ---: | ---: | ---: |
| Tidepool | 160 × 100 | 64 | 635.57 | 91.06 | 22.88 |
| Stillwater | 160 × 100 | 64 | 1878.81 | 104.35 | 30.49 |
| Tidepool | 640 × 400 | 256 | — | 989.25 | 905.59 |
| Stillwater | 640 × 400 | 256 | — | 1227.38 | 1149.81 |

The Studio and Particles controls retained exact colour and geometry across ten alternating old and new runs per scene. Median GPU beauty was 15.33 → 14.92 ms and 28.87 → 28.66 ms respectively. These differences are small relative to observed run-to-run variation. No speedup claim.

### Private preview 13

2026-12-26 · Renderer source `cf9ce44`, guide site `3df2941`. Deployment checks compared the live HTML, PDF and all fourteen screenshots to the reviewed files. The public repository PDF and both source-only MCP bundles matched their local counterparts. All eleven website tests passed. Repeated the Chrome search, keyboard, copy, image and deep-link checks on the production site at 1400, 390 and 320 pixels.

- To isolate timing variation on Tidepool, alternated the 7a8af63 and cf9ce44 development workers at 640 × 400, 256 spp, seed 42, Metal, raw colour and geometry. Used `bench/strands.py`’s draw helper with one warm-up and six measured jobs per build. Median GPU beauty was 911.92 → 911.03 ms. All fourteen films matched exactly. Keep portable and development figures separate.
- Private arm64 build targeting macOS 15. Apple accepted the Developer ID app in 24.92 s with zero issues. Verified the stapled ticket, Gatekeeper and ZIP contents. The signed and extracted window tests passed. The latter rendered Stillwater in 605.25 ms including 587.31 ms GPU and Tidepool in 535.40 ms including 517.44 ms GPU on the development M5 Max. Peak child RSS was 600.6 MiB across the window suite. Stillwater matched CLI and MCP. Reeds drag, undo and redo took 384.65, 225.99 and 208.73 ms. Isolated BLEND conversion took 1359.41 ms and the render matched CLI colour and geometry. Meridian Motion frame 41 and Silk frame 17.5 retained their reference films.
- The development `make app-usd` and `python3 tests/mac_app.py` suite passed independently. Direct USD loading, OpenEXR, layered OpenPBR and updates remain excluded from the portable build. No public app release. The signed archive contains the same guide as the public site. `tools/deliver_preview.py --check` passed and a single Taildrop transfer completed (17,670,288 bytes). The user reported 14.20 s on the 8 GiB M2 Air, 13.15 s after matching the index and 13.43 s after undo and re-render. Boundary and guide checks were confirmed. Network state and GPU-only timings were not recorded.

## Local fog and glass

2026-12-26 · Apple M5 Max, 128 GiB, arm64, macOS 27.4, Xcode 27.3, Apple Clang 21, Python 3.13.12. [Solstice](../fixtures/solstice.mote) is an original scene with nested smooth spheres, two brass spheres, a slatted sun, two rectangles and a point light. The [local medium](INTERFACES.md#local-fog) measures 6.6 × 2.9 × 1.92 m. Extinction is 0.14 per metre, albedo 0.92 and phase anisotropy 0.15. A visible amount of grain remains at the example's 256 spp, especially in the shadows and highlights.

### Optical checks

Ran `MTL_DEBUG_LAYER=1 build/boundaries` and `MTL_DEBUG_LAYER=1 build/traversal`. [Independent references](../tests/boundaries.mm) use a 32 × 32 near-axial view. For a 0.5 m slab with extinction 0.8 per metre, the primary and shadow segments each cross the slab once. A 0.75 diffuse plate under the normalised point or directional source gives 0.75 exp(−0.8). The clip tests shorten only the camera segment. The sun scattering test uses a delta beam parallel to the camera path. At optical depth 0.4 the one-event integral is 0.75 × 0.4 × exp(−0.4) × (1+g)/(1−g)². Use the bounded one-sample range and five worst-case standard errors at 262,144 paths. An absorbing box uses exact attenuation.

| Linear radiance | Reference | CPU | Metal |
| --- | ---: | ---: | ---: |
| Absorber under sun or point | 0.33699672 | 0.33699673 | 0.33699673 |
| Near clip under point | 0.41160873 | 0.41160873 | 0.41160873 |
| Absorber against white sky | 0.67032005 | 0.67032003 | 0.67032003 |
| Far clip against white sky | 0.81873075 | 0.81873077 | 0.81873077 |
| Single scattering, g = 0 | 0.20109601 | 0.20069747 | 0.20069747 |
| Single scattering, g = 0.35 | 0.64255531 | 0.64128194 | 0.64128200 |
| Single scattering, g = −0.35 | 0.07172149 | 0.07157934 | 0.07157935 |
| Box around clear nested spheres | 0.49745927 | 0.49675838 | 0.49675838 |
| Camera in the clear inner mesh | 1.10204363 | 1.10204418 | 1.10204418 |

Also checked signed-zero parallel rays, clear and absorbing convex and spherical shells, and restoration on exit from the child and parent. The independent white-sky single-scatter quadrature in [tests/fog.py](../tests/fog.py) predicts 0.82040022. CPU and Metal each gave 0.82061081 at 32 × 32, 256 spp, seed 42. Residual error includes the finite scattering sample and the finite slab width. In a separate run of the same test with OpenPBR enabled, both backends reproduced a unit emissive triangle seen through one metre of absorption to within 1.21e−8 at 16 × 16 and 8 spp. The negative test first used an open triangle, which failed the topology check. Replaced it with a closed convex mesh and verified that it passes without fog and fails with the OpenPBR interior and fog together.

### Editing and repeatability

- `python3 tests/interfaces.py --fog` checked the five properties, invalid edits, individual changes from revision zero, camera classification, geometry invariance, disabled versus absent, job readback and exact CLI and MCP agreement. At 80 × 50, 32 spp, seed 42, Solstice relative linear RGB L2 was 7.75011e−6 vs CPU. The full scene used 480 × 300, depth 10, 256 spp and seed 42. The OpenEXR 3.5.5 reader matched all 432,000 RGB half values against rounded raw floats. Mean 0.0949381, peak 230.875, maximum quantisation error 0.0496521. Checked the PNG and geometry EXR.
- The first portable suite exposed a stable-hit replay failure on 64 coincident triangles. One of ten diagnostic processes lost green and blue in pixels 224–255 with unchanged IDs. Kept the sample call outside the basic Metal accumulation loop, as already done for measured paths. Specialised local fog in the beauty pipelines. All 90 fresh Metal processes then produced identical RGBA at 32 × 24, 8 spp, alternating geometry-only and all outputs. No exactness checks were relaxed. The compiler or hardware cause remains unknown. Reproduce the longer regression with `python3 tests/interfaces.py --hits --stress` in a build without optional SDKs.
- The aggregate MCP inventory initially lacked the two box fields. Added Solstice to the coverage set while retaining the original global medium round trip. The portable suite passed using `MACOSX_DEPLOYMENT_TARGET=15.0 make -j5 HAVE_EXR=no test app` without the optional SDKs, followed by the longer hit-order test. `make test-record`, `make test-cli-usd`, `make test-viewer`, `make test-blender` and `make test-blender-ui` passed on the development build, including live viewport edits. These tests cover existing host capabilities.
- The first guide capture missed an AppKit sheet before it was ready. A second encountered a field editor focus failure. The test now retries the window capture briefly, makes the window key and verifies registered text undo. The complete isolated capture passed. A later signed run lost focus between two shortcuts. The window test now confirms focus before each shortcut. The guide now has 29 topics and 15 screenshots across 31 pages. `make check-release-guide` verified the app copy, source bundles and agent prompts.
- Scope is one axis-aligned, homogeneous grey region. Native smooth spheres and the supported convex glass subset displace the medium. Unsupported combinations are rejected while the box is active. No overlapping volumes, heterogeneous grids, self-emission, host volume import, global fog with glass or separate caustics solver.

### Quality and timing

`make -j6 test` passed with OpenEXR and OpenPBR enabled. Inspected the sphere and indexed room PNGs and read both linear EXRs. Relative L2 was 5.036e−5 for the sphere control, 1.04e−6 for the room, 3.0e−7 for the lens and 4.0e−7 for the global fog control.

Run `python3 bench/fog.py --convergence` for the [small image comparison](../bench/fog.py). On Metal at 128 × 80, RMS relative L2 across seeds 42, 7919 and 15838 was 0.0893629 at 64 spp, 0.0467842 at 256 and 0.0259789 at 1,024. The independent 8,192 spp estimate at seed 2026 has mean linear RGB 0.09485074 and carries its own noise. This is a whole-image measure at reduced resolution. It does not establish accuracy of individual highlights or error at the full example size.

Timing run with `python3 bench/fog.py --before /path/to/previous/build/mote-render --convergence` and the previous worker's own shader tree at `845986c`. Separate CLI processes, geometry enabled, raw film, seed 42, one warm-up and five alternating measured pairs for Solstice. Medians in milliseconds. Every repeat on a given configuration had identical colour and geometry. Dry removes the medium. Geometry stayed identical with or without the box.

| Scene | Size | spp | CPU render | Metal render | Metal beauty GPU |
| --- | --- | ---: | ---: | ---: | ---: |
| Dry | 128 × 80 | 64 | 1153.05 | 89.04 | 23.32 |
| Solstice | 128 × 80 | 64 | 1234.25 | 98.73 | 28.97 |
| Dry | 480 × 300 | 256 | — | 679.75 | 606.94 |
| Solstice | 480 × 300 | 256 | — | 925.10 | 852.89 |

At 256 spp, Studio 160 × 120 median GPU beauty changed from 15.04 to 15.52 ms. Stillwater 320 × 200 changed from 314.16 to 304.63 ms. One warm-up and six alternating measured pairs per scene. All fourteen films per scene were identical across builds. These small timing differences do not establish a general speed change.

### Private preview 14

2026-12-26 · Renderer source `09a6c4d`, guide site `cb1197b`. The GitHub guide PDF and both MCP launchers matched local copies. All twelve website tests passed. A first live screenshot check returned the previous Compare image during deployment. Rechecking the production URLs confirmed identical HTML, PDF and all fifteen images. Chrome passed search, keyboard, deep links and prompt checks at widths 1400, 390 and 320.

- The signed arm64 app targets macOS 15. Apple accepted it in 27.60 s with no issues. Verified the stapled ticket, Gatekeeper, the extracted app and the bundled PDF. Both signed and extracted windows passed the Reeds undo, redo and immediate render checks. The test harness reactivated the isolated window for native menu validation. Solstice and the clear revision matched CLI and MCP. In the extracted app on the M5 Max, Solstice took 473.05 ms including 452.79 ms GPU, clear took 340.88 ms including 329.68 ms GPU and the restored render took 459.87 ms including 446.69 ms GPU. Peak child RSS was 574.4 MiB across the window suite. These are single in-app measurements with cached state.
- Meridian Motion frame 41 and Silk frame 17.5 matched the earlier reference files. Isolated Reeds BLEND conversion took 1445.67 ms and the result matched CLI colour and geometry. The development `make app-usd` and `python3 tests/mac_app.py` checks passed separately. Direct USD loading, OpenEXR, layered OpenPBR and automatic updates remain outside the portable build.
- `tools/deliver_preview.py --check` passed and a single private Taildrop transfer completed (18,569,636 bytes). The user recorded 8.33 s with fog and 6.31 s with extinction zero on the 8 GiB M2 Air. Restoring the fog with Undo and opening the guide both passed. No public app release.

## Render region experiment

2026-12-26 · [Initial experiment for Render Region](DESIGN.md#render-region). Isolated experiment on the M5 Max with a copy of the portable Preview 14 worker and its runtime Metal sources. Preview 14 had no selected-area rendering in the app or production worker. Existing comparison regions operate on finished images.

In the 480 × 300 Solstice frame, select 160 × 160 pixels starting at (184,64) from the upper left. Keep the full scene, original camera vectors and seed 42. Dispatch only 160k × 160k pixels at linear scale k. In the experimental basic beauty and geometry kernels use the full index (floor(i/(160k))+64k) × 480k + (i mod 160k) + 184k for ray generation and sample keys, with virtual dimensions 480k × 300k. Continue to address previous, next and geometry storage with local index i. Compare every row to the same coordinates in a full render from the unmodified worker. Save all portable formats and geometry. Compare RGBA32F and the complete 32-byte geometry records before display.

| Full film | Region | spp | Full render | Region render | Full GPU beauty | Region GPU beauty |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 480 × 300 | 160 × 160 | 256 | 976.97 ms | 256.72 ms | 897.91 ms | 184.18 ms |
| 960 × 600 | 320 × 320 | 256 | 3635.74 ms | 884.52 ms | 3548.45 ms | 817.27 ms |
| 960 × 600 | 320 × 320 | 1024 | 12958.76 ms | 3545.24 ms | 12672.22 ms | 3445.88 ms |

Every checked pair matched byte for byte. The first row is a median of five alternating pairs after warm-up. Each larger row is a single timed pair. The 2× selection at 256 spp costs roughly as much as the original full frame while resolving more detail in the sphere. Four times the samples cuts grain at a further cost. A smaller film still requires scene setup and off-screen visibility. These figures do not predict Air performance. No production controls, CPU regions, adaptive sampling, motion, denoising or host integration were exercised in this experiment.

## Render region

2026-12-26 · Apple M5 Max, 128 GiB, macOS 27.4, Xcode 27.3, Apple Clang 21, Python 3.13.12 and OpenEXR 3.5.5. [Workflow and controls](INTERFACES.md#render-region) · [projection and film indexing](DESIGN.md#render-region).

- `make -j6 test` and a separate `MACOSX_DEPLOYMENT_TARGET=15.0 make -j5 HAVE_EXR=no test app` passed. Standard sphere RGB relative L2 0.00005036 and room fog 0.00000040. Inspected both PNGs and read back finite RGB from the EXRs. The 320 × 320 Solstice detail at 512 spp had mean linear RGB 0.109891 and peak 10.65625. Every half channel matched the independently rounded raw film. The four FLOAT and four UINT geometry channels passed the native round trip.
- `MTL_DEBUG_LAYER=1 python3 tests/interfaces.py --region` and the portable region test passed, including the added mapped Weave, compacted window and MCP budget cases. Both backends matched independent row crops byte for byte for the first and last pixels, whole frame, shifted finite-aperture camera, tent and Gaussian filters, adaptive statistics, motion at frame 2.5 with four shutter strata, UDIM and normal maps with adaptive screen-space refinement and Reeds at 4×. Verified Metal queues on both sides of the 512² threshold, optional layered OpenPBR and Solstice. MCP discovery, validation, scale defaults, invalid requests, preset scope and two exact replays passed. The Metal validation layer also ran `build/boundaries` and `build/traversal`. Portable `python3 tests/interfaces.py --hits --stress` retained stable coincident-triangle order.
- `make app-usd` and `MOTE_CAPTURE=1 python3 tests/mac_app.py` passed. The window test posts native events for a reverse drag, move and resize. It checks Undo, Redo, clear, Match Final colour and geometry, 2× detail, Actual Pixels, live changes and cancellation. The 512 spp raw export matched CLI and MCP and the original full image remained available. A first isolated menu check timed out when the window was inactive. Bringing the test window to the front allowed native Edit menu checks to run. No tolerance changes.
- `make test-record` (including test-usd), `make test-viewer`, `make test-cli-usd`, `make test-blender` and `make test-blender-ui` passed. Upstream USD 26.05, CLI half vs usdrecord float relative L2 0.00021261. Blender 5.3.1 background and viewport edit passed. These protect full-frame host rendering. Region jobs currently cover single native frames, including a selected animation time. No host border translation, sequence regions, stitching or spatial denoising equivalence.

### Region timing

`python3 bench/regions.py` ran sequential workers with raw RGBA, geometry and seed 42. Each case starts with one pair, then takes the median of five alternating full and region runs. Each process starts fresh. System shader caches were left alone. Render time runs through readback and excludes file writing. Each pair in the table reads full / region. RSS is the worker’s maximum resident set from `/usr/bin/time -l`. It excludes the Mac app, which retains a full frame for comparison.

| Scene and backend | Full → stored | spp | First render ms | Median render ms | GPU beauty ms | Peak RSS MiB | Speedup |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Solstice Metal | 480 × 300 → 160 × 160 | 256 | 509.29 / 189.85 | 499.26 / 186.72 | 432.40 / 114.35 | 39.72 / 28.89 | 2.67× |
| Solstice Metal | 960 × 600 → 320 × 320 | 512 | 3515.59 / 1704.29 | 6767.57 / 1615.41 | 6663.87 / 1523.09 | 79.27 / 35.86 | 4.19× |
| Solstice CPU | 120 × 75 → 40 × 40 | 32 | 582.56 / 123.93 | 551.52 / 116.44 | — | 10.61 / 10.05 | 4.74× |
| Tresses Metal | 480 × 300 → 128 × 96 | 64 | 1164.97 / 227.03 | 1128.30 / 223.84 | 1044.79 / 144.20 | 49.98 / 33.66 | 5.04× |

All 24 pairs matched exactly in linear colour and geometry. The Solstice box [184,64,160,160] uses a 480 × 300 base. CPU uses a quarter-scale base and box. Tresses uses [83,51,64,48] in 240 × 150 at 2×. Doubling the scale traces four times the pixels inside the box. Increasing samples adds separate work. Compare at equal settings, including the virtual resolution. Scene setup and full-scene traversal remain. The speedups apply to these crops and this machine.

For non-region regression use `bench/fog.py`’s `compare` with the previous `9ec9fd9` worker and matching Metal sources. One warm-up pair then six alternating pairs per scene at 256 spp. Previous / current median GPU beauty ms were 14.96 / 15.00 for Studio 160 × 120 and 306.72 / 351.64 for Stillwater 320 × 200. Colour and geometry matched on every run. The first comparison showed a 14.6% slowdown on Stillwater. Solstice also showed substantial variation between the first and later runs. Repeat the controls before attributing a change to the new shader.

Repeated the full-frame controls with two warm-up pairs followed by twelve alternating pairs, using the same workers, seed, samples and raw geometry checks. Stillwater measured 308.71 / 310.10 ms and Studio 15.56 / 15.46 ms. At 240 × 150 Solstice measured 173.65 / 192.54 ms. Reversing the initial worker order gave 215.84 / 218.93 ms at that size and 904.03 / 876.53 ms at the native 480 × 300. The median of the twelve within-pair new / old ratios at native size was 1.011. Every pair matched exactly. The slowdown did not reproduce consistently. GPU times varied substantially, including a 2256 ms outlier. Recheck under controlled load for smaller performance differences.

### Private preview 15

2026-12-26 · Renderer source `9aef876` and guide site `6fa7de1`. The 32-page [PDF](../output/pdf/Mote-User-Guide.pdf) has 30 topics and 16 screenshots. [Inspect a render region](https://moterenderer.com/guide/#render-region) is on page 9. Rebuilt from the app captures, reviewed all pages and checked text bounds, outlines, contents and links. `make check-release-guide` passed in both trees. Verified the public GitHub PDF, both MCP bundles, all 13 site tests and the production HTML, PDF and screenshots. Keyboard search, deep links, images and clipboard fallback passed at 1400, 390 and 320 px.

- Portable arm64, macOS 15 minimum, 33 system libraries. Private Developer ID signature verified. Notarisation accepted in 28.67 s with zero issues. Checked staples, Gatekeeper, ZIP integrity, examples and the bundled PDF after extraction. No public binary, updater, direct USD, OpenEXR or layered OpenPBR in the private preview. The MCP launchers use a separate local build.
- Both signed and extracted window runs passed. On the M5 Max, the extracted app ran Solstice 480 × 300 at 256 spp in 951.86 ms (931.39 GPU) and the 2× detail at 512 spp in 1702.35 ms (1664.95 GPU). The latter represents more sample paths than the lower-resolution full image. Region RGBA matched CLI and MCP. The suite reported 580.6 MiB peak child RSS across all scenes. Direct Reeds BLEND import with installed Blender matched CLI RGBA and geometry. Original Meridian frame 41 and Silk at 17.5 matched the earlier portable reference, including motion for Silk.
- Verified the paired Mac and completed one private Taildrop transfer of 19,312,936 bytes. [Air results](#macbook-air-region-check) follow.

### MacBook Air region check

2026-12-26 · Preview 15, Solstice on an 8 GiB M2 MacBook Air. The tester reported one elapsed time per step and confirmed that the workflow checks worked. The test covered Detail at Actual Pixels, the original image toggle, region PNG export, resize and Undo, returning to the original frame and the guide.

| Test | Requested settings | Reported time |
| --- | --- | ---: |
| Full frame | 480 × 300, 256 spp | 8.32 s |
| Match Final | Box around the blue sphere, 1×, 256 spp | 1.93 s |
| Custom | Same selection, 2× per axis, 512 spp, fixed | 13.13 s |

Match Final saved 6.39 s (76.8%) over the default full frame, a 4.31× speedup for this selection. Custom took 6.80× the Match Final time. At a fixed box size it requests eight times the camera samples, four times as many pixels at twice the samples per pixel. A comparable full Custom frame would be 960 × 600 at 512 spp. That time was not measured on the Air.

The requested selection was roughly 160 × 160. Exact bounds, repeat timings and peak memory were not reported. The [controlled measurements](#region-timing) on the M5 Max used a fixed box and independent raw comparisons.

## RGB fog

2026-12-26 · Apple M5 Max, 128 GiB, macOS 27.4, Xcode 27.3, Apple Clang 21, Python 3.13.12 and OpenEXR 3.5.5. [Local medium controls](INTERFACES.md#local-fog) and [integration equations](DESIGN.md#rgb-fog). Solstice keeps its original grey box. The guide adds absorption (0.24, 0.08, 0.02), scattering (0.02, 0.05, 0.09) and emission (0.11, 0.032, 0.008) per metre. Combined extinction is (0.40, 0.27, 0.25) per metre.

### Light transport checks

- `MTL_DEBUG_LAYER=1 build/boundaries` passed on both backends. Through a 0.5 m slab the primary and sun shadow crossed 1 m in total. Blue returned 0.33699673, expected 0.33699672. The slab with its own light and no external emitter gave (1.00000000, 0.29999927, 0.41209990), expected (1.00000000, 0.29999925, 0.41209994). These cover zero, small and finite optical depth. An inside eye and near/far clipping shortened the visible source correctly.
- In a one-event isotropic sun test, the distance from eye to event plus event to exit is fixed. The closed form is `s L exp(−t L)` for scattering `s` and extinction `t`. At 1,048,576 paths, CPU and Metal both gave (0, 0.20064124, 0.09542793), expected (0, 0.20109601, 0.09564422). With grey fog added, green gave 0.21166462 against 0.21228573. Bounds use five worst-case standard errors for the equal-channel mixture. The zero-scattering red control is exact.
- From inside two solids the absorbing and glowing exterior gave 1.11977816 through spheres and 1.11977863 through convex meshes, expected 1.11977856. An initial test setup used an invalid refractive index of 1. The corrected reference uses the original 1.25 core, the two-interface Fresnel calculation and the radiance ratio. No existing limit changed.
- `MTL_DEBUG_LAYER=1 python3 tests/interfaces.py --fog` includes a white furnace. A 4 m box has equal total extinction 0.8 per metre, scattering (0, 0.2, 0.4) and emission equal to absorption in a unit sky. Unit radiance is stationary. At 32 × 32, 256 spp, seed 42, depth 20 and roulette disabled, both backends averaged (1.001376, 1.000992, 1.000558). Maximum albedo 0.5 bounds omitted energy by 2⁻²⁰. The 0.01 tolerance covers five worst-case standard errors for 262,144 samples bounded by 2. The portable worker passed the same test.
- In the layered build, absorption and emission in front of an emissive OpenPBR surface had maximum absolute error 1.57 × 10⁻⁷ on both backends. An active medium with a solid OpenPBR interior failed validation as required.

### Image and interface checks

Solstice at 80 × 50, 32 spp and seed 42 gave CPU/Metal relative linear RGB L2 of 7.6544 × 10⁻⁶ in colour and 7.7501 × 10⁻⁶ in grey. Discrete geometry IDs agreed across backends. The depth and normal channels are floating point. On each backend geometry bytes stayed identical before and after edits. Discovery, zero defaults, invalid edits, per-row effects, readback, status and CLI/MCP replay passed. On CPU and Metal the adaptive 2× crop of [17,9,35,27] matched the corresponding full film exactly at 32 spp maximum and noise 50 per mille.

Inspected the sphere, room and RGB Solstice PNGs and read back their EXRs. At 480 × 300, 256 spp, seed 42, Metal Solstice had mean 0.152937 and peak 230.875 in half precision. All 144,000 RGB pixels matched the raw film rounded to half. The geometry EXR passed four FLOAT and four UINT channels. Bright samples and visible grain remain around the glass and highlights.

`make -j6 test` and `MTL_DEBUG_LAYER=1 build/traversal` passed. A separate `MACOSX_DEPLOYMENT_TARGET=15.0 make -j5 HAVE_EXR=no test app` passed along with `python3 tests/interfaces.py --hits --stress` and `python3 tests/interfaces.py --minify --stress`. Repeated the focused fog suite after adding the furnace. With the optional SDKs, `make test-record`, `make test-viewer` and `make test-cli-usd` passed. CLI half versus usdrecord float linear RGB relative L2 was 0.00021261. Blender 5.3.1 passed `make test-blender` and `make test-blender-ui`, including viewport edits. These check existing host paths. Volume import, overlapping media, sparse fields, temperature and velocity remain open. Only one homogeneous axis-aligned local box accepts RGB. Global fog remains grey and excludes glass.

### RGB fog timing

`python3 bench/fog.py --colour --convergence --before /path/to/prior/build/mote-render` used the previous worker with its own `src` tree at `0a06c07`. Each Solstice pair ran in fresh CLI processes with raw colour, geometry and seed 42. Discard the first pair, alternate order and take the median of five runs per case. Times include render and readback. GPU beauty excludes setup and geometry output. The two looks trace different paths.

| Worker | Pixels | spp | Grey render ms | RGB render ms | Grey GPU ms | RGB GPU ms |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| CPU | 128 × 80 | 64 | 1753.223 | 1766.011 | — | — |
| Metal | 128 × 80 | 64 | 118.246 | 122.811 | 29.702 | 36.289 |
| Metal | 480 × 300 | 256 | 994.501 | 1197.570 | 909.336 | 1081.081 |

At the guide settings, adding colour and glow cost 203 ms (20.4%) in this run. Repeats matched byte for byte, including geometry. Grey fog matched the earlier build at all three settings. Studio at 160 × 120 and Stillwater at 320 × 200, both 256 spp, also matched exactly across builds. Median GPU times from six pairs after warmup were 15.895 → 16.347 ms and 347.765 → 336.848 ms respectively. Treat these small timing differences as observations from a single run.

At 128 × 80 on Metal an 8192 spp RGB estimate with seed 2026 gave linear RGB mean 0.15283204. RMS relative L2 over seeds 42, 7919 and 15838 against that estimate was 0.0856175 at 64 spp, 0.0428701 at 256 and 0.0242115 at 1024. The reference retains sampling error.

`make app-usd` and `python3 tests/mac_app.py` passed. The Mac app saved a coloured scene identical to one assembled independently from the original with three MCP edits. App, CLI and MCP agreed byte for byte on the resulting linear RGBA. Undo restored the original grey frame. The optional USD app and signed portable build both passed.

For a direct regression check, reran the original grey Solstice at 480 × 300 and 256 spp, seed 42, against the same earlier worker. Used `bench/strands.py`’s `draw` with raw colour and geometry, two warm-up pairs then twelve alternating pairs. Old and new median GPU beauty times were 507.276 and 506.573 ms. The median within-pair new / old ratio was 0.983. All frames matched exactly. This run was much faster overall than the colour comparison. Compare times within each run and avoid inferring a speedup from the small difference.

### Private preview 16

2026-12-26 · Renderer source `d93935d` and guide site `804ab35`. [Colour the fog](https://moterenderer.com/guide/#fog-colour) is on page 10 of the [PDF](../output/pdf/Mote-User-Guide.pdf). Reviewed 33 pages, 31 topics and 17 screenshots. Checked text bounds, outlines, contents and links. `make check-release-guide` passed in both source trees. Verified the public GitHub guide and two MCP launchers. All 14 website tests passed. During deployment the site first served the previous PDF. After propagation the production HTML, PDF and all screenshots matched byte for byte. Tested search, keyboard navigation, direct links and clipboard fallback at 1400, 390 and 320 px.

- Private Developer ID build 16 targets arm64, macOS 15 or later and 33 system libraries. Notarisation accepted in 23.05 s, zero issues. Verified the staple, Gatekeeper assessment, signature, ZIP integrity, sample files and bundled PDF. Direct USD, layered OpenPBR, OpenEXR and automatic updates remain outside this preview. MCP runs separately from source.
- Ran the window suite before submission and again from the extracted archive. On the M5 Max, extracted Solstice at 480 × 300 and 256 spp took 545.30 ms grey (523.33 GPU), 706.36 ms coloured (685.95 GPU) and 538.40 ms after Undo (517.70 GPU). These are individual app timings. Raw CLI and MCP replays matched. Peak child RSS across the suite was 583.2 MiB. The additional Reeds BLEND check with installed Blender matched CLI colour and geometry. Meridian Motion frame 41 and Silk at 17.5 reproduced previous portable frames including Silk motion.
- Verified the paired Mac and completed one private Taildrop transfer of 20,028,709 bytes. See the [Air results](#macbook-air-colour-fog-check). No public binary or update feed was published.

### MacBook Air colour fog check

2026-12-26 · Preview 16, 8 GiB M2 Air. The tester reported 8.91 s for the original Solstice frame and 8.52 s then 8.44 s with the guide’s colour settings (mean 8.48 s). Requested full settings were 480 × 300 and 256 spp. One original and two colour runs cannot establish a speed advantage.

The tester confirmed that setting grey extinction to zero retained the colour, Off cleared it and Undo worked. The 129 × 161 Match Final region took 1.52 s, with a comfortable inspector fit. That rectangle contains 20,769 pixels, 14.42% of the requested full film. The workflow changed extinction before the crop. The final full-frame settings and exact region origin were not reported, so no paired speedup is claimed.

## Density grids

2026-12-26 · Apple M5 Max, 128 GiB, macOS 27.4, Xcode 27.3, Apple Clang 21, Python 3.13.12 and OpenEXR 3.5.5. [Authored fields](INTERFACES.md#fog-density), [integration](DESIGN.md#density-grids) and [illustrated guide](https://moterenderer.com/guide/#density). The native scene, Mac app, CLI and MCP now support one local box containing a static scalar field. Bank uses 64 vertical layers. Billows uses 64 × 48 × 24 samples (53,671 active at scale 1.5, 294,912 bytes in the field). Switching to Uniform removes the field.

### Optical depth and image checks

`MTL_DEBUG_LAYER=1 build/boundaries` and `MTL_DEBUG_LAYER=1 build/traversal` passed. The independent reference clips every cell separately in double precision. Across 1,024 rays through a 4 × 3 × 5 field, maximum absolute error for integrated density length and reintegration to a sampled event was 1.6021 × 10⁻⁶ m. This includes clipped intervals, signed zero, corners, internal faces and empty cells. Both the CPU and Metal checks below use actual traced images.

| Control | Expected | CPU | Metal |
| --- | ---: | ---: | ---: |
| Empty field over diffuse plate | 0.75000000 | 0.74999994 | 0.74999994 |
| Unit field | 0.33699672 | 0.33699673 | 0.33699673 |
| Nonuniform, camera and sun shadow | 0.27590958 | 0.27590957 | 0.27590957 |
| Near clip on camera leg only | 0.41160873 | 0.41160870 | 0.41160870 |
| Grey, one scattering event | 0.22744900 | 0.22653366 | 0.22653366 |
| RGB, one scattering event, red | 0.26068553 | 0.25980046 | 0.25980046 |
| Oblique emission through 60 cells in the box | 3.12035016 | 3.12035006 | 3.12035005 |

The half-metre slab has four equal Z layers with multipliers [0,1,0,4]. Its density integral is 5/8 m. The one-event reference uses the same constant total optical path as the [uniform sun test](#light-transport-checks), with five worst-case standard errors at 262,144 grey and 1,048,576 RGB samples. Initially the plate blocked the sun in the scatter-only fixture. Disabled it for those checks. Moved the oblique beam centre away from a cell edge so the finite footprint and axial reference follow the same cell sequence. Explicit tied crossings remain in the independent test. No tolerance was relaxed.

- `MTL_DEBUG_LAYER=1 python3 tests/interfaces.py --fog` verified schema discovery, scale default, all profiles, invalid edits, camera readout including empty space, a cell edit, zero density, geometry and exact CLI/MCP replay. Billows at 1.5, 80 × 50, 32 spp and seed 42 gave CPU/Metal relative linear RGB L2 of 7.7477 × 10⁻⁶. The layered OpenPBR test used one empty half and double density in the other. Maximum absolute error was 1.57 × 10⁻⁷ on both backends.
- `MTL_DEBUG_LAYER=1 python3 tests/interfaces.py --region` verified the adaptive 2× crop with both Billows and RGB coefficients. Raw channels matched each full render exactly. The Mac app saved the same Billows scene as a separate MCP edit, reproduced CLI and MCP RGBA and restored the original pixels with Undo.
- Inspected the sphere and room PNG and EXR controls and Solstice renders. At 480 × 300 and 256 spp, seed 42, the Metal Billows EXR mean was 0.104427 in grey and 0.169757 with the guide RGB rows. Both matched raw RGB rounded to half throughout. The initial 24 × 16 × 12 preset showed visible steps in the glowing mist. Raising the resolution reduced those edges. Cell boundaries can still show.
- `make -j6 test`, `make test-app`, `make test-record`, `make test-cli-usd`, `make test-viewer`, `make test-blender` and `make test-blender-ui` passed. OpenUSD 26.05 recorded Metal output with CLI half versus usdrecord float relative L2 of 0.00021261. Blender 5.3.1 passed background and live viewport checks. These are existing integration regressions. The grid has no host importer yet.
- In a clean portable tree `MACOSX_DEPLOYMENT_TARGET=15.0 make -j5 HAVE_EXR=no test app` passed, followed by `python3 tests/interfaces.py --hits --stress` and `python3 tests/interfaces.py --minify --stress`. These ran on macOS 27.4.

### Density capacity

`python3 bench/density_capacity.py` renders 128 × 80 at 32 spp, seed 42. A 64³ custom grid fills 4, 16 or 64 Z layers at density 16, 4 or 1. All three give the same unit density length at normal incidence. The maximum absolute linear error against exp(−0.8) was 1.74 × 10⁻⁷. The harness rotates the order, discards one round, takes the median of five and checks raw RGBA and geometry replay. It also checked the first and last MCP pages, edited cell 262143 and reproduced the original snapshot and image after the edit.

| Active fraction | Stored FP32 field | GPU beauty ms |
| ---: | ---: | ---: |
| 6.25% | 1 MiB | 0.596 |
| 25% | 1 MiB | 0.586 |
| 100% | 1 MiB | 0.469 |

The field uses the same space regardless of occupancy. These short runs included other app testing. The times do not establish a difference between occupancies. Use these cases to evaluate sparse storage and empty-space skipping. Field bytes exclude JSON, staging copies and other renderer allocations. No sparse files, overlapping boxes, motion grids, temperature or independent emission fields yet.

### Density profile timing

`python3 bench/density.py --before /path/to/previous/build/mote-render` compared Solstice with its original uniform fog and Bank and Billows each scaled by 1.5. Fixed seed 42, grey extinction 0.14, albedo 0.92, g 0.15, raw colour and geometry. Each case used a fresh CLI process, one warm-up and five measured runs with alternating order. Times are medians. CPU and Metal used different workloads. The profile timings include changes in the light paths as well as grid traversal.

| Backend and settings | Uniform ms | Bank ms | Billows ms |
| --- | ---: | ---: | ---: |
| CPU render 80 × 50, 32 spp | 255.801 | 280.838 | 306.999 |
| Metal render 480 × 300, 256 spp | 1008.672 | 1247.003 | 1424.679 |
| GPU beauty 480 × 300, 256 spp | 934.007 | 1178.414 | 1347.898 |

All repeated raw films matched within each profile. Geometry matched across profiles. Uniform colour and geometry matched the Preview 16 worker with its matching sources at `12f4f09`. At full size Bank added 23.6% and Billows added 41.2% in this run.

An additional six alternating pairs used Billows at 1.5, unchanged settings and box [198,64,129,161]. This copies the [Air selection size](#macbook-air-colour-fog-check) with a chosen origin on the M5 Max. Every crop matched the full film exactly in RGBA and geometry. After one warm-up pair, median full / region render time was 1428.641 / 289.895 ms (4.93×), GPU beauty 1355.718 / 214.213 ms and peak CLI RSS 40.33 / 29.03 MiB. These are separate from the earlier Air workflow timings.

### Private preview 17

2026-12-26 · Renderer source `0b971e6` and guide site `29711b6`. See [Shape fog density](https://moterenderer.com/guide/#density) on page 11 of the [PDF](../output/pdf/Mote-User-Guide.pdf). Reviewed all 34 pages, 32 topics and 18 screenshots. Checked text bounds, contents, outlines, links and both `make check-release-guide` runs. GitHub served matching PDF and MCP launchers. All 15 website tests passed. The live HTML, PDF and screenshots matched the reviewed files. One early browser run could not decode the new image. Two subsequent runs passed search, keyboard navigation, links and clipboard fallback at 1400, 390 and 320 px, including HTTP 200 and image decoding at each width.

- The first capture run lost keyboard focus during hair history. The second captured all guide topics before an optional Galleria screenshot failed. The separate native suite passed with the test window active, including Galleria. `make app-usd` and `python3 tests/mac_app.py` passed, including Reeds USD and Billows RGBA comparisons.
- Developer ID arm64 build 17, minimum macOS 15, 33 system libraries. Notarisation accepted in 25.65 s with zero issues. Verified the staple, signature, Gatekeeper, ZIP integrity, bundled guide, shaders, scenes and window tests before submission and after extraction as applicable. The portable build omits direct USD, OpenEXR, layered OpenPBR and automatic updates. MCP uses the separate source checkout.
- From the extracted app on the M5 Max, at 480 × 300 and 256 spp, Solstice took 518.79 ms (497.98 GPU), Billows 1.5 took 677.43 ms (659.26 GPU) and the restored uniform frame took 471.21 ms (452.76 GPU). Peak child RSS across the suite was 603.7 MiB. These are individual app measurements. The matched CLI medians above capture a different run. App, CLI and MCP agreed on the raw Billows frame. Reeds BLEND matched CLI colour and geometry with installed Blender. Meridian Motion at 41 and Silk at 17.5 retained prior frame bytes including Silk motion.
- One private Taildrop transfer completed to the verified Mac, 20,899,597 bytes. No public binary or update feed. For the Air check, keep Billows 1.5 and the film settings unchanged from the full render through Match Final. Record selection dimensions and confirm that Undo from Uniform restores the profile and scale.

## Native FBX import

2026-12-26 · Apple M5 Max, 128 GiB, macOS 27.4 (26D5036g), Xcode 27.3, optimised arm64, Metal ray tracing. The development build includes OpenEXR and OpenPBR. The separate macOS 15.0 target uses `HAVE_EXR=no` and no optional material or host SDK. See [reader provenance](DEPENDENCIES.md#fbx-reader), [import settings](INTERFACES.md#native-fbx) and [roadmap](../ROADMAP.md#standalone-import-order). Timings are individual observations. Some regression jobs overlapped.

### Reproduce the import checks

```sh
python3 tests/interfaces.py --fbx
make test-exchange
python3 fixtures/arcade.py build/Arcade.fbx
BLENDER=/unavailable MOTE_CAPTURE=NativeFBX python3 tests/mac_app.py --exchange build/Arcade.fbx
build/mote-render import-scene build/Arcade.fbx --lighting daylight --enclosure hide >build/arcade.mote
build/mote-render render build/arcade.mote --width 320 --height 200 --spp 64 --seed 42 --format all --aovs geometry --output build/arcade-proof
```

- Original ASCII panel at 64 × 48, 8 spp, seed 42. Linear CPU/Metal RGB relative L2 2.819e-8 with matching instance, material, primitive and emitter IDs. Metal colour and geometry replayed exactly. Tested repeated mesh definitions, different UV indices, reflection, invalid input, absent/outside/symlink maps, source/solid changes, enclosure restoration, invalid settings and frozen MCP dry run and commit after removing the source. The same test passed on the portable CLI.
- The isolated Blender 5.3.1 exporter generated an eight-triangle binary FBX in the ten-format exchange test. The CLI read the FBX in 18.57 ms including process startup and validation. It matched the authored bounds, selected a source camera and replayed the conversion. Confirmed nonempty Metal beauty and geometry. The original 513 × 7 packed image fixture now includes UV coordinates, an identity Point mapping and a reroute. A nonidentity scale rejects direct substitution. Raw texels, source lighting, glass, roughness, OpenPBR and frozen agent revisions passed.
- Arcade has 3,204 visible triangles after hiding its enclosing box. With Blender disabled, the Mac sheet converted it in 2.23 ms and exercised Keep, Hide, restore, Daylight, acceptance and rendering. At 960 × 600, 32 spp, seed 42, fast and stable app totals were 244 and 343 ms. Stable RGBA and geometry matched the CLI byte for byte. Peak child RSS 353.5 MiB. At 320 × 200, 64 spp, both build configurations produced identical snapshots, raw colour, geometry and PNG.

### Private exterior stress test

The inputs and their derivatives are outside source control. These numbers describe one file pair and carry no redistribution rights. No source changed. The earlier Blender conversion of a 1.8 GiB binary FBX 7400 reached the converter's 16 million triangle ceiling. The app displayed a generic conversion failure. The failed process recorded a 12.31 GB peak memory footprint. Unresolved absolute texture paths were a separate issue.

- Native conversion retained 31,846,713 visible triangles before the optional camera-box exclusion. One hidden node was skipped and four collapsed triangles failed the existing area test. The snapshot stored 1,851,486 triangles in 78 mesh parts and 29,964 placements. The CLI `--report` took 13.64 s including full validation and serialisation. A Windows path to a wood texture could not resolve on four material slots.
- The source camera sat inside an opaque box. Its counterpart in the authoring file was a render-disabled volume boundary. The all-black frame had valid hit IDs. With **Camera box → Hide** and **Lighting → Daylight**, the visible count became 31,846,701. With an unavailable Blender path, the app reported 8.54 s conversion and 4,329 MiB peak child RSS. At 1920 × 1080, 32 spp, seed 42, fast took 1.72 s and stable took 2.26 s. Stable app and CLI raw RGBA and IDs matched. The 8 GiB M2 has not been measured on this scene.
- The same FBX registered through `--scene` with a 128 MiB session limit. MCP startup took 17.57 s. After the enclosure and lighting revision, MCP and CLI raw colour and geometry matched at 480 × 270, 8 spp, seed 42. Allow enough client startup time for large files.
- The Blender version used a procedural World and no explicit lamps. Nine linked mesh data blocks were missing. Following unchanged UVs through identity nodes recovered four packed 2K colour textures. The two formats contain different geometry and materials. The new inspection rig does not recover the source sky, node groups or view transform.
- In a private combined study, matching wood, metal and glass assignments from the Blender conversion were applied to the FBX. The ground, climbing plants and daylight were art directed. At 960 × 540, 256 spp, seed 42, stable Metal twice produced identical raw colour, geometry, PNG and EXR. Fast replays differed in one pixel by at most 1.714e-7 linear, relative L2 4.131e-10, with identical IDs and PNG. Fast and stable chose different surfaces at 79 pixels. Keep Stable for overlapping geometry. No thresholds changed.

### Regression checks

- `make -j6 test`, `make test-cli-usd`, `make test-exchange`, `make test-blender`, `make test-app` and `make check-release-guide` passed. Checked the sphere and indexed room PNGs and RGB half EXRs. The first app run caught an enclosure setting leaking into glTF camera selection. Scoped that option to FBX, added a guard and reran the full window test. The initial isolated Blender viewport run read a grey screenshot after the blue surface edit. `make test-blender-ui` passed on a fresh isolated retry with unchanged assertions.
- A clean `MACOSX_DEPLOYMENT_TARGET=15.0 make -j5 HAVE_EXR=no test app` and the portable release guide checks passed. A fresh isolated compile of the optional Sparkle 2.11.1 configuration also included the reader notice. No update feed or public download was enabled.
- MCP 0.15.0, both deterministic source launchers and the configuration helper exercised real startup, prompts, rendering and PNG output. The guide has 32 topics, 18 original screenshots and 34 PDF pages. Checked every bookmark, contents link, page title, text bound and online chapter link, and inspected rendered pages. The FBX sheet uses Arcade. No private captures or commercial files ship.

### Private preview 18

2026-12-26 · Renderer source `6c5082a` and website `fb59981`. The [import guide](https://moterenderer.com/guide/#import) is on page 4, the [FBX exchange workflow](https://moterenderer.com/guide/#max) on page 34. Live HTML, 18 WebP captures, 12,055,389-byte PDF and both source bundles matched the reviewed files. All 16 site checks passed. Tested search, keyboard navigation, deep links and code copy at 1400, 390 and 320 px. A transient image request reset prompted a second check. Native FBX and Tresses both decoded at all three widths.

- The stable private study matched the development and portable builds exactly in RGBA, geometry and PNG. The optional OpenUSD app passed its window, CLI and MCP checks including Studio and Reeds. The private portable build omits the optional SDKs and updater.
- The first signed window test timed out waiting for a 3DS drawable. The unchanged signed app passed on retry with the desktop kept awake and the test window brought to the front. Developer ID validation, private Apple notarisation (31.05 s, no reported issues), stapling, Gatekeeper and ZIP checks passed. Meridian frame 41 and Silk 17.5 matched the prior reference files.
- The extracted arm64 macOS 15.0 app passed its window suite, the isolated Reeds BLEND check and the new Arcade FBX check with Blender unavailable. Each imported frame matched stable CLI RGBA and geometry, with 362.8 MiB peak child RSS for Arcade. Confirmed the packaged PDF, bundled adapter, FBX licence and example files against their sources. Delivered the verified 21,111,557-byte private ZIP once via the paired Taildrop destination. Recipient hardware results remain pending. No public binary or third-party test scene was published.

## Preview 18 Air feedback

On the 8 GiB M2 Air, the tester confirmed the Arcade FBX camera-box and lighting steps and the saved scene check. First render 2.35 s, repeat 2.41 s. The requested import time was missed, so neither value measures import. Preview 19 highlights conversion time and retains it in the completed render report.

## Portable OpenUSD and import time

26 December 2026 · Preview 19 · Apple M5 Max, 128 GiB, macOS 27.4 (26D5036g), Xcode 27.3, CMake 4.5.2, Ninja 1.13.2 and Python 3.13.12. [Build and reproduce](USD.md#portable-stage-reader). Separate arm64 build with macOS 15.0 deployment target and no EXR or PBR SDK in the portable app. The minimum OS is a link and load-command check on a newer Mac.

- Preview 18 feedback prompted a labelled Import time in the sheet and the completed frame report. The original Arcade binary with Blender disabled measured 2.74 ms conversion on the development Mac. With the box hidden and Daylight selected, the 960 × 600, 32 spp fast frame took 281.86 ms. The stable-hit comparison took 331.47 ms. The native test checked the same conversion value after camera and lighting changes and in the repeat report. The resulting linear and geometry buffers matched the CLI.
- The first relocation test deliberately supplied an invalid external plug-in index. Clearing the path in main was too late. Disabling the environment path in the portable plug library prevented reading the external index. The new process registered 14 packaged indices. The dependency walk and a separate dynamic loader trace found 33 packaged libraries, all loaded from the relocated Frameworks directory. No external runpaths. The parent still links only system libraries. The portable app grew from about 29 to 94 MiB before private signing and adapter staging.
- The [regression](../tests/portable_usd.py) uses usdcat to generate the crate, then exercises a moved app with no SDK search path. The text and binary snapshots matched. A stronger layer changed the pyramid from orange to blue. The 160 × 120 Metal render at 8 spp and seed 42 changed raw RGBA with identical geometry. After removing the source files, MCP replayed both buffers exactly. A second colour edit changed RGBA again and preserved geometry. Also checked centimetre/Z-up lens conversion, Reeds, relative PNG maps and rejection of invalid data, missing layers, missing images and oversized roots. The three private example files also passed a 32 spp development render comparison and the Cobalt stage passed usdchecker.
- Signed window test at 160 × 120, Metal, 32 spp and seed 42. Studio reported 639.45 ms to import and 145.71 ms to render. Reeds rendered in 95.14 ms with strand metadata intact. Concurrent development tests were running. These timings describe this pass only.
- Limitations include trusted references outside the selected folder, a 128 MiB root limit, a 256 MiB snapshot limit, default-time evaluation and the [translator subset](USD.md#translation-contract). The root limit does not bound composed memory. Timing is diagnostic and clears on reopening a snapshot. Scene export beyond .mote remains [planned](../ROADMAP.md#scene-export-and-interchange).

### Portable reader measurements

Fresh helper process per sample on the M5 Max using the extracted, stapled app. Run each of Clay.usda, Clay.usdc and Cobalt.usd once in that order, then five more times apiece rotating the starting file. Measure wall time from process launch through parsing stdout as JSON, excluding rendering. The first observation is order dependent. The shared libraries may already be cached for the next file. Other regression work was in progress.

| Root | First (ms) | Median of next five (ms) | Range of next five (ms) |
| --- | ---: | ---: | ---: |
| Clay.usda | 1370.92 | 259.03 | 251.78–324.49 |
| Clay.usdc | 315.72 | 248.34 | 226.55–273.18 |
| Cobalt.usd | 267.47 | 273.91 | 255.36–354.30 |

Peak child RSS across the 18 helper launches was 50.05 MiB. Each decoded snapshot matched the development CLI and all repeats. These are very small stages. Startup cost remains substantial and the numbers do not predict large-scene memory or Air performance. Future work should separate loader, schema, stage and JSON costs before changing process lifetime.

### Preview 19 checks

- Passed the root `make test` and a fresh `MACOSX_DEPLOYMENT_TARGET=15.0 make -j5 HAVE_EXR=no test app`. Development room, thin lens and fog relative linear L2 were 1.04e-6, 3.0e-7 and 4.0e-7. Inspected both PNGs and half RGB EXR headers. The room EXR round trip passed for 19,200 pixels.
- Passed `make test-cli-usd`, `make test-record` including test-usd, `make test-viewer` and `make test-exchange`. The viewer logged real Metal presentation. Existing Blender conversion stays separately selectable. Passed `make test-app`, `make test-portable-usd` and the portable `make check-release-guide`. The signed app matched the standalone reference on the Studio and Reeds linear buffers.
- The private Developer ID app, including its libraries and helper, was accepted for notarisation in 42.13 s with zero issues. Verified the stapled ticket, Gatekeeper, all original examples and the 34-page PDF including page links, bookmarks and the new capture. Public app distribution and automatic updates remain off. Apps and generated scene files stay out of Git.

### Private preview 19

Source `f5fd3c4` and guide site `9fd9477`. The extracted, notarised app passed the native window suite, including Studio (384.03 ms import, 131.06 ms render) and Reeds (91.81 ms render). Their linear buffers matched the CLI. Verified **Import time** on repeats for the optional Blender route (1131.50 ms) and for native FBX with Blender unavailable (1.58 ms). A separate `tests/mac_app.py --bundle` FBX run retained 3.95 ms from preview through repeat. Meridian and Silk matched the earlier reference. The development `make app-usd` window suite passed separately.

Repeated relocation, composition and MCP checks on the extracted app. Moved the source layers after exporting a Cobalt snapshot from the packaged helper. Reopening the snapshot with the portable CLI reproduced the development render's linear colour, geometry and PNG at 32 spp. Verified all six third-party reader licence and notice files byte for byte and checked the relocated library metadata.

All 17 guide site tests passed. The live HTML, PDF and 18 images matched the local edition after deployment. Verified search for import time and direct USD, keyboard navigation and deep links at 1400, 390 and 320 px. The public PDF matched the one embedded in the app. Taildrop reported successful transfer of the 33,838,476-byte private ZIP to the paired Mac. The tester subsequently confirmed all four Preview 19 checks passed on the 8 GiB M2 Air, including the binary layer, blue override, saved copy and FBX timing display. No new Air timings were provided.

## Static USD scene export

26 December 2026 · Preview 20 · Apple M5 Max, 128 GiB, macOS 27.4 (26D5036g), Xcode 27.3, CMake 4.5.2, Ninja 1.13.2, Python 3.13.12. See [scene subset](USD.md#static-scene-export), [CLI and agent workflow](INTERFACES.md#usd-scene-export) and the [app check](MAC.md#usd-export-check). Existing OpenUSD and system zlib. No new third-party library.

### Correctness and timing

`make -j4 test-cli-usd` measured a fresh development CLI process per export, including validation, writing the layer and reimport before publication. Single wall times during concurrent build and window checks. Excludes usdchecker and render time. These small fixtures do not establish production throughput.

| Scene | Film | USDA ms | USDA bytes | USDC ms | USDC bytes |
| --- | --- | ---: | ---: | ---: | ---: |
| Studio, two meshes | 160 × 120 | 374.25 | 3,319 | 623.78 | 3,134 |
| Clay, frozen from studio.usda | 160 × 120 | 377.12 | 3,330 | 734.61 | 3,134 |
| Third placement, reflected | 192 × 144 | 418.02 | 3,800 | 1,079.93 | 3,392 |

- Moved each directory, ran `usdchecker`, reopened through the standalone translator and rendered Metal, 8 spp, seed 42. Linear RGBA32F was byte-identical on all six cases. Studio and Clay matched complete geometry buffers. For a shared placement with negative X scale, disabled shadow visibility, shifted camera and clip planes, depth and normals matched pixel for pixel. Reimport expands references so snapshot-local IDs can differ.
- An earlier candidate matched Studio but changed 2,848 Clay depth samples by up to 2.86 × 10⁻⁶ m. The PNG was identical. The gate from the USD camera differed from the native literal by one float step. SIMD normalisation produced a vertical basis of 0.99999994. Dividing the axis by the same length used for the aperture fixes this case. Both camera encodings now require exact comparisons. No tolerance changed.
- `python3 tests/usd_export.py --blender` also read both mirrored copies via stock Blender 5.3.1 in isolated processes. Three meshes, fourteen triangles, two materials and identical imported snapshots across encodings. Camera eye, rectangle centre, half-edges and emitted RGB were within 0.000002 of source after axis conversion. The tolerance covers single-precision conversion at the fixture's scale. This check does not compare Blender shading or film gate conventions.
- Evaluated motion at frame 2.5, checked strict defaults, rejected duplicate flags, existing output, missing maps and unsupported curves. A moved three-map Print fixture retained mesh and material records. Reopened texels differed by at most half an 8-bit step plus float roundoff after explicit consent. The exported folder omits source graphs, motion, render controls and undo history.
- MCP tested discovery, schema, invalid requests, dry runs, edits, USDC readback, a 200-placement paged USDA transfer, strict loss refusal and all four files of the approved mapped export. The portable-only session deleted the original layers and re-exported a revised material. The app test changed colour and film to 480 × 360, opened the sheet, exported both encodings without another render and verified pending edits stayed dirty. Automated destinations bypass the native save panel.

### Preview 20 checks

- `make -j5 test`, `make test-app`, `make test-exchange`, `make -j4 test-viewer` and `make -j5 test-record` including headless USD passed. Checked the sphere and room PNGs, 160 × 120 half-float RGB room EXR, real Metal viewport commands and edits. The ten CLI half vs usdrecord float comparisons gave relative linear RGB L2 from 0.00019837 to 0.00021261.
- Built a separate arm64 tree with `MACOSX_DEPLOYMENT_TARGET=15.0 make -j5 HAVE_EXR=no test app`, `make app-portable-usd` and `make HAVE_EXR=no check-release-guide`. Portable app excludes EXR, layered OpenPBR and updates. Tested on macOS 27.4. macOS 15 runtime and the Air picker check remain open.
- Updated [the illustrated guide](../output/pdf/Mote-User-Guide.pdf) to 35 pages with 33 topics and 19 screenshots. Page 20 covers [USD export](https://moterenderer.com/guide/#usd-export). Checked PDF links, outline, text bounds and rendered pages.

### Private preview 20

Renderer `12ef640` and guide site `fd8c979`. The original candidate failed the added Clay camera assertion and was withheld. The corrected Developer ID build passed the camera checks before submission, was accepted in 40.44 s with zero issues and passed ticket and Gatekeeper checks after extraction. The extracted window suite, separate scene export sheet, Blender and native FBX import, fixed Meridian and Silk frames, relocation, portable MCP and six USD round trips passed. Studio USD import took 349.92 ms and the 160 × 120, 32 spp render took 111.71 ms on the development Mac.

Used the extracted helper to write the enclosed examples, moved each folder and rendered both snapshots with the portable Metal CLI at 32 spp, seed 42. Geometry matched byte for byte for all three. Export times include process launch and structural reimport.

| Source | Copy | Files | Bytes | Export ms | Relative linear RGB L2 |
| --- | --- | ---: | ---: | ---: | ---: |
| Clay.usda | USDA | 1 | 3,330 | 349.87 | 0 |
| Cobalt.usd, edited colour | USDC | 1 | 3,134 | 277.92 | 0 |
| Print.mote, 8-bit conversion approved | USDA and PNGs | 4 | 6,010 | 259.62 | 0.000495764 |

Print changed the PNG as expected. Reeds stayed blocked even with consent. The website passed 18 tests. Production HTML, PDF and all 19 screenshots matched local files. Search, keyboard navigation and deep links passed at 1400, 390 and 320 px. The PDF in the extracted app matches production and the public repository. Taildrop reported success for the corrected private 34,166,338-byte archive. Air results pending. No public app release or update feed.

## Alembic SDK check

26 December 2026 · Same M5 Max and toolchain as Preview 20. Development experiment only. See [dependency inventory](DEPENDENCIES.md#native-alembic-evaluation). This does not change the private app, CLI or agent tools.

```sh
bash tools/build_alembic.sh
python3 tests/alembic_sdk.py
```

The first six-job build with cached verified archives took 18.35 s. CMake warned about a newline in the upstream processor setting and the linker ignored a duplicate math library. The arm64 probe linked the local static archives and only loaded system C++ and System libraries. The archive sizes were 4,234,432 bytes for Alembic and 308,800 bytes for Imath. The 1,039,448-byte test executable is an initial size measurement. A full reader and packaged size remain unmeasured.

The isolated Blender 5.3.1 factory process authored a 3,196-byte Ogawa fixture at 24 fps and exited. A fresh native process read it six times with identical output. First launch took 171.07 ms, median of five repeats 3.81 ms including process startup. For frames 1, 2 and 3, X translations were 0, 0.5 and 1, local vertex heights were 2, 2.5 and 3. Verified triangle winding and time bounds around frame 1.5. No interpolation, native Mote snapshot, motion blur or rendered cache comparison yet. The current `.abc` artist workflow still requires Blender.

## Finder registration and Print export

26 December 2026 · Preview 21 · Apple M5 Max, 128 GiB, macOS 27.4 (26D5036g), Xcode 27.3 and Python 3.13.12. [Reproduction](MAC.md#finder-document-check).

**Air feedback on Preview 20.** Clay and edited Cobalt round trips passed, as did the Reeds rejection. A double-click on Print reported `Unknown field far_clip`. Opening inside Mote produced no conversion prompt. Opening a .mote scene keeps the original embedded values. Preparing a separate USD copy is the step that asks for permission to round the textures to 8-bit PNG.

**Diagnosis.** The source app declares .mote. The private preparation step had removed both the document types and exported type declarations. On the development Mac, `NSWorkspace` excluded the Preview 20 bundle from the list for Print and selected a different build. Rebuilt `f1a5ba9`, immediately before the clipping change, with `make HAVE_EXR=no build/mote-render`. Running `build/mote-render validate Print.mote` reproduced the exact error. Current validation accepted those same bytes. This explains how an old schema can produce the symptom. The Air's selected executable was not observed.

**Fix.** Keep the .mote editor and exported extension in private builds and omit external format associations. The delivery helper now rejects a missing registration even in a signed archive. The Mote menu shows the private preview number. The USD panel explains when conversion occurs, and the File menu follows the same availability checks as the toolbar. The original Print fixture is byte-identical between the two kits. SHA-256 `1162b5e273c3ba4eb4a781ac2ee0e1cd97d2d7a1f88c0a444b00b34f49af2e37`.

**Verification.** Five `python3 tests/deliver_preview.py` tests passed. `tools/deliver_preview.py --check` rejected the old ZIP for missing Finder support and accepted the new one. The development USD app passed the normal window suite and `python3 tests/mac_app.py --usd-export`. A real targeted document open with `--finder-print` rendered the unchanged Print asset at 160 × 120, Metal, 32 spp in 89.58 ms in the development app and 108.84 ms in the extracted private app. It verified the far plane, three textures, the File menu command, no output before approval and three maps after moving the folder. The test sets the approval binding and passes a destination directly. It does not drive the native save panel.

The corrected Developer ID build was accepted in 34.82 s with zero issues. Confirmed the stapled ticket, Gatekeeper assessment, relocated libraries, bundled PDF and original examples. After the first targeted launch, `NSWorkspace` selected the extracted Preview 21 app as the default on this Mac without an explicit change to the system handler. Air selection needs a separate check.

The private helper exported Clay USDA in 235.59 ms and edited Cobalt USDC in 233.49 ms. Both returned exact linear RGB, geometry and PNG at 32 spp, seed 42. Print USDA and three maps took 248.12 ms and 6,010 bytes. Geometry was exact and the approved 8-bit conversion gave relative linear RGB L2 0.000495764, unchanged from Preview 20. Reeds remained blocked. No renderer tolerance or scene data changed.

### Private preview 21

Renderer `d838cd4` and guide site `aac1f2a`. On the development Mac, checked the selected application URL, then launched Print again through `/usr/bin/open` with no app name, bundle path or identifier. The default handler was the extracted Preview 21 bundle. It rendered in 104.72 ms and repeated the menu, approval and moved-folder checks. The original Print bytes still matched. This is an actual Launch Services document event on the development Mac. The Air default and physical Finder double-click remain for the tester.

`make -j5 test`, `make check-guide`, `make HAVE_EXR=no check-release-guide` in the separate portable tree, the extracted app suite, native FBX, Blender exchange, relocated helper, USD round trips, independent Blender import and MCP file retrieval passed. Inspected the sphere and room PNGs and half RGB room EXR. The 19 website tests passed. The first production PDF fetch briefly returned the previous edition. A fresh request matched the repository and the app. Verified all 19 images, 35 PDF pages, live search for Print.mote and far_clip, keyboard navigation and deep links. Two mobile image requests reset during navigation. Explicit decode checks for both and the two revised guide topics passed at 320, 390 and 1400 px. See [opening scenes](https://moterenderer.com/guide/#import) and [exporting USD](https://moterenderer.com/guide/#usd-export).

Taildrop reported success for the 34,184,648-byte private ZIP. No public binary or update feed.

### Preview 21 Air feedback

The tester confirmed both checks passed on the 8 GiB M2 Air. Finder opened Print and the USD copy workflow with texture approval worked. No new timings supplied.

## Native Alembic pose import

26 December 2026 · Preview 22 · Apple M5 Max, 128 GiB, macOS 27.4 (26D5036g), Xcode 27.3 (27C47), Apple Clang 21, Python 3.13.12. [Dependency provenance](DEPENDENCIES.md#native-alembic-evaluation) and [supported subset](INTERFACES.md#native-alembic).

```sh
make alembic
python3 tests/alembic_sdk.py
make test-alembic
python3 tests/alembic_import.py --fixtures build/guide-cache
BLENDER=/unavailable python3 tests/interfaces.py --alembic --existing build/guide-cache
make -j5 WITH_ALEMBIC=1 app-usd
BLENDER=/unavailable MOTE_CAPTURE=Alembic python3 tests/mac_app.py --alembic build/guide-cache/Sail.abc
```

The isolated factory writer in Blender 5.3.1, build 6dba84d904e6, authored both caches. The reader needs neither a Blender process nor a host SDK. Replay from existing files ran with an unavailable Blender path. Archive metadata varies between writer runs. The checks compare decoded results and linear output.

- **Flag.** At 24 fps the three samples translate by 0, 0.5, 1 m and deform from 2 to 3 m in height. Frame 1.5 at 0.0625 s produced 0.25 m translation and 2.25 m height. With the same fitted lights and camera, an independent triangle from the fixture equations gave byte-identical RGBA and geometry buffers on each backend at 96 × 60, 8 spp, seed 42. CPU versus Metal linear RGB relative L2 was `1.07e-7`. Keep the same cyclic starting corner for exact barycentric rounding. Reordering the triangle during test development changed raw bytes.
- **Sail.** 25 samples over 0–1 s, mirrored animated parent, 1,961 points and 1,872 quads. One hard corner forces Blender to write normals. Checked winding, all 11,232 UV indices, normal direction, changing image and six equal decoded midpoints. A 2,952,166-byte input took 88.82 ms first, 88.83 ms median of the next five, including CLI launch, worker and Python JSON decode. The middle pose in the development window rendered at 960 × 600, 32 spp in 96.15 ms including 23.15 ms GPU work. The app's saved mesh matched the CLI import and raw RGBA matched the CLI render. Inspected 360 × 225 Metal images at 0, 0.25, 0.5 and 1 s with 32 spp and seed 42.
- **Validation and automation.** Checked a single-sample Studio archive (2 meshes, 8 triangles, time zero), missing helper, broken and oversized files, time bounds, units, axes, camera and normal choices. MCP 0.16.0 and the extracted Scene bundle accepted a trusted .abc, discovered the schema, rejected invalid values, ran a dry run and created two revisions. Removing the operator file after initialisation left the sampled and original Metal films and geometry passes byte-identical to their CLI controls. This exercises the stdio launcher without claiming installation in a third-party client.
- **Limits.** This is a single clay pose, with a camera fitted to its bounds. Interpolated positions can disagree with nearest-sampled normals between keys. Rotation and scale changes hold the preceding transform. Camera, lights, materials, velocity blur and topology changes need further work. The 32 MiB input cap does not bound decoded memory. Use trusted archives only.

### Private preview 22

The clean portable build used `MACOSX_DEPLOYMENT_TARGET=15.0`, `HAVE_EXR=no`, `WITH_ALEMBIC=1` and `app-portable-usd`. The signed arm64 Ogawa worker is 1,149,472 bytes with only Apple system dependencies. The three licence and notice files total 48,148 bytes. The private Developer ID build was accepted in 34.92 s with zero issues. Stapled the ticket and verified the extracted app and scenes. No Sparkle feed, automatic updates, layered OpenPBR or OpenEXR output in this package.

The extracted app rendered Sail at 960 × 600, 32 spp in 108.77 ms, 52.88 ms on the GPU. The saved geometry and linear RGBA matched the independent CLI replay. A clean basic build without the helper prompted before Blender evaluation of Studio. It reported two cameras, took 1,167.65 ms to import and matched both RGBA and geometry on the 960 × 540 stable replay. This is a different scene and conversion path.

Passed `make -j5 test`, `make test-exchange`, `make test-cli-usd`, `make test-blender`, `make test-blender-ui`, `python3 tests/licensing.py`, the window suite with USD and the extracted bundle suite. Covered Print open and explicit texture conversion, native FBX, Blender exchange, relocated USD, independent reimport and raw motion regressions. Inspected the sphere and room previews. Read back both EXRs with OpenEXR 3.5.5. All RGB values were finite, with respective peaks of 3.484375 and 10. Linear relative L2 was 0.00005036 for the spheres, 0.00000104 for the room, 0.00000030 for thin lens and 0.00000040 for fog.

`make check-guide` and the clean portable tree's `make HAVE_EXR=no WITH_ALEMBIC=1 check-release-guide` passed. The PDF has 34 topics, 20 illustrated workflows and 36 pages. Verified titles, text bounds, links, bookmarks and the exact bundled PDF. The two source launchers and config helper support the updated server. The Scene launcher alone takes a selected file. Replayed both examples and custom inputs on the no-EXR build.

Taildrop completed for the 36,072,110-byte private ZIP, SHA-256 `bb785fd5db98eeb101e1ecca2acd0e7339990c3b29c2b445432b891d09eb7275`. Air performance and the new controls on that screen still need confirmation. Finder Quick Actions, Shortcuts and Siri remain [planned work](../ROADMAP.md#macos-integration-and-automation).

Source `82013c2` and guide site `a3eb61c`. Compared the published source launchers with both repository archives. All 20 website tests passed. The live guide initially served the previous PDF during deployment. Rechecked the canonical URL and matched all 20 screenshots, HTML and the 36-page PDF to the generated assets. The [live Alembic chapter](https://moterenderer.com/guide/#alembic) loaded its full screenshot and three steps at 1,400, 390 and 320 pixels wide. Tested search for `Sail.abc` and `mote_import_abc`, keyboard navigation and deep links at each width.

### Preview 22 Air feedback

On the 8 GiB M2 Air the tester reported 145.73 ms import and a 0.32 s render for Sail. The time controls and save/reopen workflow passed. The tester could not find the Flag height in the **Size · X, Y, Z** row. The fourth check remains unconfirmed on the Air. Preview 23 labels the three values directly.

## Native PLY and STL

26 December 2026 · Preview 23 · arm64 Apple M5 Max, 128 GiB, macOS 27.4 (26D5036g), Xcode 27.3 (27C47), Python 3.13.12. See [input limits and settings](INTERFACES.md#native-ply-and-stl), [format references](DEPENDENCIES.md#ply-and-stl) and [window checks](MAC.md#native-mesh-checks).

```sh
make build/mote-render
BLENDER=/unavailable python3 tests/interfaces.py --polygons
python3 bench/polygons.py
make test-exchange
make WITH_ALEMBIC=1 app-usd
python3 fixtures/spiral.py build/mesh-examples
BLENDER=/unavailable python3 tests/mac_app.py --polygon build/mesh-examples/Spiral.ply
BLENDER=/unavailable python3 tests/mac_app.py --polygon build/mesh-examples/Spiral.stl
```

The [Spiral fixture](../fixtures/spiral.py) is a closed fluted vase, 7,682 points and 15,360 triangles. Its PLY contains double positions in metres with Y up (384,261 bytes). Its STL uses float positions in millimetres with Z up (768,084 bytes). The transformed dimensions are 0.08621089 × 0.12 × 0.08621089 m. The two default unit and axis choices produced byte-identical snapshots for each explicit normal setting. At 320 × 200, 32 spp, seed 42, each pair of Metal films and geometry passes matched exactly. Flat and smooth images differed as expected.

| Input | Normals | Snapshot bytes | First import ms | Median next five ms | Metal render ms |
| --- | --- | ---: | ---: | ---: | ---: |
| PLY | Flat | 717,508 | 47.81 | 48.59 | 212.58 |
| STL | Flat | 717,508 | 53.10 | 52.67 | 158.38 |
| PLY | Smooth | 1,424,482 | 69.55 | 71.28 | 158.90 |
| STL | Smooth | 1,424,482 | 76.09 | 72.76 | 197.46 |

Each import includes a fresh CLI process and capture of snapshot JSON on stdout. Render times are separate single runs from result.json while other regression work was running. The app's **Import time** measures conversion in process. Avoid drawing speed conclusions between encodings from this run.

The first implementation repeated smooth normals at each corner. Referencing shared values by point reduced each smooth snapshot from 3,875,821 to 1,424,482 bytes (63.2%). Replayed both versions. Linear RGBA and geometry were unchanged. OBJ retains split normals at independent corners.

- The 96 × 60 triangle control at 8 spp, seed 42 matched an independent OBJ on CPU and Metal. PLY ASCII and both binary byte orders produced the same arrays. ASCII STL matched a binary STL whose header began with solid, whose facet normal opposed its winding and whose attribute word was nonzero. The two diagnostics were present. Within each backend raw geometry and RGBA were identical across the controls. CPU versus Metal linear RGB relative L2 was `9.23e-8`.
- An independent factory Blender 5.3.1 export produced two 8-triangle Studio meshes in metres with Z up. At those explicit settings each native reader reported 8 × 2.41000009 × 7 m and identical Metal RGBA. The explicit Blender conversion route stayed available.
- Covered reordered and ignored PLY properties, unknown lists, concave polygons, vertex normals and UVs, out-of-range indices, bad counts, truncation, invalid numbers and trailing bytes. The extracted MCP 0.17.0 Scene launcher discovered both tools, validated choices, returned dimensions, rejected invalid edits and reproduced raw films and geometry for original and changed revisions after source removal.
- In the native import sheet **Width X**, **Height Y** and **Depth Z** appear under the image and counts. The Flag window test evaluated the first sample, 0.0625 s and Reset, checking 2, 2.25 and 2 m before accepting and rendering. The initial test left the modal sheet open during termination. The final test accepts the pose before exit. Spiral checked scale changes, reset, smooth normals, saved mesh equality and bit-exact 960 × 600, 32 spp app versus CLI replay for both files.

Limits include trusted static files up to 32 MiB, neutral shading, no point clouds or colour reconstruction, no inferred units and no attempt to repair topology. Coincident STL points can smooth across separate solids. No Air performance claims for this build yet.

### Preview 23 regression checks

Passed `make -j5 test`, `make test-alembic`, `make test-exchange`, `make test-cli-usd`, both isolated Blender targets, `python3 tests/licensing.py` and the USD-enabled app suite. The room, thin lens and fog linear relative L2 values were 0.00000104, 0.00000030 and 0.00000040. Inspected sphere, room and Spiral previews and read back finite RGB EXR data with OpenEXR 3.5.5. The corresponding peaks were 3.484375, 10 and 1.7275391.

The separate arm64 macOS 15 deployment build used `HAVE_EXR=no WITH_ALEMBIC=1 app-portable-usd`. Its CLI passed the polygon suite without Blender and produced byte-identical smooth Spiral snapshots to the development build. `make check-guide` and the portable tree's `check-release-guide` passed. Inspected the new Flag and Spiral screenshots, the 37-page PDF and the contents links. Verified the same PDF in the private package. Apple accepted the signed build in 33.96 s with zero issues. Verified the stapled ticket.

### Private preview 23

Source `1a2af1b`, guide site `d62ec49`. The extracted package passed the desktop suite, Print open and export, native FBX, Blender exchange, relocated USD, independent stage import, MCP revision export and motion regressions. With Blender disabled, Flag displayed 2 → 2.25 → 2 m across the sample and reset check. Smooth Spiral at 960 × 600, 32 spp, seed 42 took 108.79 ms for PLY (43.15 ms GPU) and 141.45 ms for STL (21.01 ms GPU). Each saved mesh and linear film matched the CLI. These are individual M5 Max measurements.

Taildrop completed for the 36,645,794-byte private ZIP, SHA-256 `acdedb27deb265011e0d941c51565d30be6535313f710947e4ec12fd1a8900ad`. The [8 GiB Air checks](#preview-23-air-feedback) followed. The [online guide](https://moterenderer.com/guide/#polygon-import) has 35 topics, 21 screenshots and the matching 37-page PDF. All 21 website tests passed. Verified the live HTML, PDF, source launchers and screenshots byte for byte. Checked search, keyboard navigation, both new illustrated examples and deep links at 1,400, 390 and 320 pixels.

### Preview 23 Air feedback

26 December 2026 · 8 GiB Apple M2 MacBook Air. The tester confirmed the Flag height change at 0.0625 s and Reset, then reported **29.61 ms import and 0.36 s render** for Spiral.ply in the smooth shading workflow. The STL comparison, normal controls and dimension labels passed. No separate STL timings were supplied.

## Streaming Wavefront OBJ

26 December 2026 · Preview 24 · arm64 Apple M5 Max, 128 GiB, macOS 27.4 (26D5036g), Xcode 27.3, Apple Clang 21, Python 3.13.12, OpenEXR 3.5.5. See the [reader design](DESIGN.md#model-interchange), [limits and reports](INTERFACES.md#obj-and-gltf-import), [guide](https://moterenderer.com/guide/#wavefront) and [window checks](MAC.md#native-mesh-checks). No new dependency or shader change.

### Ripple

[Original generator](../fixtures/ripple.py), 640 columns × 512 quad rows, 328,320 points, an independent UV seam and one smoothing group over two material assignments. Source 39,807,985 bytes plus 61 bytes of MTL. The Preview 23 CLI rejected the OBJ at its 32 MiB resource limit. The Preview 24 reader produced 655,360 triangles at a height of 1.2 m with no discarded triangles or skipped polygons. Small Arcade OBJ snapshot bytes still matched Preview 23.

`python3 bench/wavefront.py` measures separate CLI processes with Blender disabled. Each import includes startup, text input, validation, serialisation and delivery to a pipe. RSS is the largest import process measurement from `/usr/bin/time -l` across six runs. The separate Metal measurement uses the saved snapshot at 320 × 200, 32 spp, seed 42, geometry on. Other checks ran concurrently. These individual render times are indicative.

| Normals | Snapshot bytes | First import ms | Next five median ms | Peak RSS MiB | Render ms |
|---|---:|---:|---:|---:|---:|
| As authored | 6,945,302 | 629.90 | 620.46 | 161.9 | 249.41 |
| Smooth | 6,945,302 | 574.70 | 614.32 | 161.8 | 268.21 |
| Flat | 3,766,696 | 454.32 | 460.82 | 118.7 | 176.06 |

Each mode returned identical snapshot bytes across all six imports. Authored and Smooth matched in raw linear RGBA and geometry. Flat changed the film. `python3 bench/polygons.py` still matched the PLY and STL snapshots, films and geometry in both modes. The development window showed **433.74 ms** conversion and **157.16 ms** total for the accepted 960 × 600, 32 spp image (37.05 ms GPU). Saved meshes and linear RGBA matched the CLI. Window conversion excludes process startup, output JSON and preview rendering.

### Private interior comparison

Used the same operator-provided OBJ as the [earlier exchange comparison](#large-scene-interchange). No source files, paths, converted scenes or images are redistributed. One `import-obj FILE --report` run with Blender unavailable took 10.01 s and peaked at 1,726 MiB RSS. The supplied filename differed from the material library reference. The reader reported the missing library and kept neutral materials. A scratch copy with the expected MTL filename took 8.05 s, peak 1,709 MiB. The MTL supplied constants but all 19 image references remained unresolved.

The 601,406,149-byte input had 4,320,694 faces, 234 object labels and 96 materials. Imported 6,827,148 triangles in 326 parts. Counted 160 collapsed triangles, six omitted invalid boundaries and 1,795 twisted quads with projected edge crossings split along the shorter diagonal. The fitted camera sees the exterior. Two 256 × 160 Metal renders, 4 spp, seed 42 with geometry, matched byte for byte in both raw outputs. The first process peaked at 3.21 GiB RSS. An MCP session launched with `--max-scene-mib 160` froze the scene in 19.70 s. After removing the scratch originals, `mote_import_obj` dry run took 10.15 s, reproduced the report and revision zero matched the CLI colour and geometry. This case exceeds the default 8 MiB session limit.

For a matched framing check, used the earlier BLEND snapshot’s camera, 1.27 m near clip and single preview light, replaced all materials with neutral 0.55 diffuse and rendered 512 × 512 Metal, 32 spp, seed 42, stable hit order. The comparison is between two importers rendering the same OBJ through Mote. An initial comparison to a previously frozen flat Blender conversion gave 0.135808 relative linear RGB L2 with native authored normals. Removing the normals isolated the difference. Removing UVs as well left the flat film unchanged. A fresh `import-obj --normals flat` returned the same mesh records as the stripped version.

| Native and external options | Relative linear RGB L2 vs external | Absolute depth error median | Pixels within 1 mm |
|---|---:|---:|---:|
| Flat vs legacy flat | 0.00410227 | 0.0000002384 m | 262,141 of 262,144 |
| As authored vs Blender 5.3.1 source normals | 0.01831964 | 0.0000002384 m | 262,141 of 262,144 |

The fresh optional `import-scene FILE --normals source --shading clay` took 17.03 s. The earlier 5.97 s measurement used a different converter and payload. Neither timing is a controlled speed ratio. Blender supplied normals on 325 of 326 parts, Mote on all 326. Remaining differences in shading, triangulation and small geometry need further investigation. No tolerance changed. This comparison does not test original shader fidelity. Streaming avoids holding the whole input text, but the indexed source, compressed snapshot, validation buffers and Metal resources can still require gigabytes. Use Ripple for the first 8 GiB check.

### Preview 24 regression checks

`make -j5 test` passed with room, thin lens and fog relative linear L2 of 0.00000104, 0.00000030 and 0.00000040. Inspected the sphere and room previews, fitted exterior, matched interiors and Ripple sheet. Independent OpenEXR reads verified finite RGB and peaks of 3.484375, 10, 4.6171875 and 0.68212891 respectively for sphere, room, fitted exterior and native matched interior.

- `BLENDER=/unavailable python3 tests/interfaces.py --large-obj` passed on the development and macOS 15 deployment builds. Checked byte boundaries in continued faces and comments, signed indices, invalid numbers and references, line and source limits, collapsed faces and twisted quads. Decoded packed delta indices and corner attributes independently. Compared with the plain path and the analytic average at a shared edge. The 4 × 10⁻⁸ absolute vector bound accommodates rounding the two 1/√2 components to float32.
- The scene launcher opened the generated 38 MiB OBJ with default snapshot settings. After removing the original OBJ and MTL, the dry run matched the CLI report and a revision changed all six import options. CLI, saved and frozen MCP colour and geometry matched for both revisions at 96 × 60, 8 spp, seed 42.
- In the separate `HAVE_EXR=no WITH_ALEMBIC=1 app-portable-usd` checkout, the Ripple snapshot matched development bytes and `--models` and `--polygons` passed. Both builds ran on macOS 27.4. The minimum deployment version is a build check.
- `make test-alembic`, `make test-exchange`, `make test-cli-usd`, `python3 tests/studio_exchange.py` with Assimp 6.0, `make test-blender`, `make test-blender-ui`, `python3 tests/licensing.py` and the USD-enabled desktop suite passed. The isolated Blender viewport changed colour and then framed an empty area as expected.
- `make check-guide` and the portable build’s `check-release-guide` passed. Reviewed the new illustrated page and checked the outlines, links and text bounds of the 38-page PDF. The website import and 22 local site tests passed.

### Private preview 24

Source `c75abf9`, guide site `e1e3260`. The separate `python3 tests/mac_app.py --launch-model` run passed initial preview cancellation and the full desktop replay. Verified the public MCP launchers, PDF and the embedded guide against the checkout. All 22 website tests passed. Compared the production HTML, PDF and 22 screenshots byte for byte. Checked search, keyboard navigation, the Flag and Ripple deep links and image loading at 1,400, 390 and 320 pixels.

Apple accepted the private Developer ID build in 33.62 s with zero issues. Verified signing, stapled ticket, extraction, Finder Print open and export, app and Blender exchange, native FBX, Meridian drop and motion replay, portable OpenUSD, independent export checks and MCP revision retrieval. With Blender disabled the extracted app passed Sail, Flag, both Spiral files and Ripple. The Ripple import took **420.80 ms** and its 960 × 600, 32 spp, seed 42 Metal render took **143.87 ms**, including 40.46 ms on the GPU. Saved meshes and linear RGBA matched the CLI. These figures are from the development M5 Max.

Taildrop completed for the 44,501,148-byte private ZIP, SHA-256 `534e0586ce81946abb57d199e7d3df6f7c974ec8712bc2b76c137ae5b40a839b`. The [8 GiB Air results](#preview-24-air-feedback) followed. No public app or update feed was published.

### Preview 24 Air feedback

26 December 2026 · 8 GiB M2 MacBook Air. The tester confirmed Native OBJ, 655,360 triangles, two materials and a height of 1.2 m. Ripple took **2,812.65 ms to import**, **0.74 s to render** and **0.65 s to repeat**. The saved .mote retained its shape and colours, cancellation preserved the previous render and the controls fitted the screen.

### USDZ feasibility check

26 December 2026 · Development M5 Max, local OpenUSD 26.05. Used the SDK’s `usdzip` with the [Studio stage](../fixtures/studio.usda) and, separately, the [Print generator](../fixtures/print_tile.py). Packaged `print.usda` first, followed by `primvars.usda` and the colour, normal and roughness PNGs. Listed the entries and moved both archives away from the loose inputs. Ran the headless diagnostic `build/mote-usd --metal FILE` from scratch with its shader source available.

At 160 × 120 and 32 spp the loose and packaged Studio images matched byte for byte in PNG and half EXR. Metal time including setup was 86.18 and 113.33 ms respectively in one run. Loose Print rendered in 89.40 ms, but packaged Print stopped at `Missing local texture`. The development and private portable `snapshot` commands both rejected the USDZ extension. This was the state before Preview 25. The original Print archive also lacked a nested sublayer. See the [follow-up](#native-usdz-import).

## Native USDZ import

27 December 2026 · Preview 25 · arm64 Apple M5 Max, 128 GiB, macOS 27.4 (26D5036g), Xcode 27.3 (27C47), Apple clang 21.0.0, Python 3.13.12. OpenUSD 26.05 development and isolated arm64 portable SDKs. The latter uses a macOS 15.0 deployment target, `HAVE_EXR=no WITH_ALEMBIC=1`. See the [package contract](USD.md#usdz-import-work).

**Print follow-up.** The first archive described above omitted `studio.usda`, which is loaded by `primvars.usda`. The new reader rejects that archive before stage composition, even with loose files beside it. Rebuilding Print with the three layers and all three PNGs gave a byte-identical snapshot to loose Print. The previous missing-texture message alone could not establish that the archive was complete.

**Mosaic.** [Original generator](../fixtures/mosaic.py), three arches, patterned floor and backdrop. The SDK wrote a USDA root, another text layer, USDC geometry and three PNGs under maps/. The selected camera and render settings give 800 × 600. `BLENDER=/unavailable MOTE_CAPTURE=Mosaic python3 tests/mac_app.py --package build/tiles/Mosaic.usdz` in the development USD app recorded 640.74 ms import and 196.12 ms render (102.96 ms GPU) at 32 spp, seed 42. Checked the window capture, the saved camera, meshes and textures and exact app versus CLI RGBA after removing the temporary input.

**Conversion benchmark.** Run `python3 bench/usdz.py`, then repeat with `--reader build/portable/Mote.app/Contents/MacOS/mote-render-usd` pointing at the isolated build. Each trial uses a fresh reader process. The first pair starts with the package and the order alternates. The times include launch and writing the snapshot to a pipe. Other tests ran concurrently, so these are measurements under load. The 16,696-byte package and loose layers yielded identical 132,518-byte snapshots in all twelve trials per reader.

| Reader and source | First ms | Median of next five ms | Highest child RSS MiB |
| --- | ---: | ---: | ---: |
| Development USDZ | 386.59 | 383.64 | 63.4 |
| Development USDA | 386.94 | 388.95 | 63.6 |
| Portable USDZ | 804.24 | 417.78 | 55.6 |
| Portable USDA | 405.42 | 403.86 | 56.1 |

The benchmark renders each frozen input through the same development CLI at 160 × 120, 8 spp, seed 42, geometry enabled. CPU and Metal relative linear RGB L2 was 4.42518933e-6 in both runs. Zero pixels differed in object, material, primitive or light ID. Metal float RGBA and all geometry bytes repeated exactly. CPU, Metal and Metal replay took 490.72, 116.67 and 108.90 ms for the development snapshot, and 588.06, 131.26 and 116.77 ms for the portable snapshot. These timings do not isolate a renderer speed difference between the readers.

### Package regression checks

- `BLENDER=/unavailable python3 tests/interfaces.py --usdz`, `make test-cli-usd`, isolated `make test-portable-usd` and `python3 tests/portable_usd.py /path/to/Mote.app` passed. The [independent packer](../tests/usdz.py) covers sublayers, references, payloads, a crate root, nested image paths, JPEG, non-opaque alpha, missing layers and maps beside loose substitutes, unsupported paths, file conflicts, directory mismatches, CRC, truncation, alignment, compression, member and layer counts and archive size. Both readers rejected the invalid cases.
- The Mote Scene launcher registered `usdz_snapshot` in MCP 0.19.0. After package deletion the original revision matched saved Metal RGBA and geometry byte for byte. A colour edit changed the beauty and preserved geometry. The portable test runs without the development reader in its relocated checkout.
- `python3 tests/usdz.py --blender` and the same check with `--reader` set to the extracted helper passed. Blender 5.3.1 (6dba84d904e6) in a separate factory session wrote USDA and USDZ, then exited. Studio used one perspective camera and triangulated meshes without exported normals. A normalised area light failed explicitly in both formats. An unnormalised rectangle with exported intensity 12 gave identical snapshots and Metal colour and geometry at 160 × 120, 8 spp, seed 42.
- `make test-record` including `test-usd` and separate `make test-viewer` passed. The 597 × 540 usdview edit changed (221, 110, 54) to (64, 194, 120), with Metal command logs. PyOpenGL logged an unavailable optional NumPy handler. These are existing delegate controls. Package preflight is specific to the standalone readers.
- `make test-alembic`, `make test-exchange`, `make test-blender`, `python3 tests/licensing.py`, `make check-guide` and portable `make check-release-guide` passed. The guide has 37 topics, 23 screenshots and 39 PDF pages. Checked page bounds, outlines, contents destinations and online links. The guide site passed all 23 local tests.

The supported static subset still requires a suitable stage. There is no automatic camera or light synthesis for AR assets, general-purpose archive support, packaged HDR lighting, animated package import or USDZ writing. The app's automated check accepts the named test package directly. See the [Air check](#preview-25-air-feedback) for the interactive confirmation and 8 GiB timings.

### Preview 25 regression checks

`make -j5 test` passed. Inspected sphere, room and Mosaic previews. The independent OpenEXR readback of 320 × 200, 160 × 120 and 800 × 600 reported means 0.147267274, 0.333040409 and 0.0685470847. Room, thin lens and fog linear L2 were 1.04e-6, 3.0e-7 and 4.0e-7. `make test-blender-ui` passed with four Metal viewport frames at 640 × 480 in the isolated factory session. Development and extracted desktop suites passed, including Explore undo, render regions, hair and material edits. The extracted app also passed targeted Finder Print, export and reimport, Reeds, Arcade, Sail, Flag, Spiral PLY and STL, and Ripple checks.

Apple accepted the private Developer ID build in 38.76 s with zero issues. Verified the stapled ticket, signatures, resources, ZIP and extracted files. In the extracted app, Mosaic imported in **470.51 ms**, rendered in **247.73 ms** (150.35 ms GPU) at 800 × 600 and 32 spp, seed 42, and matched the CLI's linear RGBA exactly. In an additional benchmark alongside the desktop checks, package versus loose median times were 596.57 versus 560.59 ms for development and 559.53 versus 533.04 ms for the extracted reader. Snapshot identity, RGB error, ID agreement and exact Metal replay held. The timings vary with machine load. No public release or update feed.

### Private preview 25

Source `8dcd6a9`, guide site `ef3a3b5`. Taildrop completed for the private 45,134,943-byte ZIP, SHA-256 `597829b81f6f4fb1ea40350c7629402b1ce17604d56181d4d10699f8eb7ca302`. The archive includes Mosaic.usdz, test instructions and the embedded guide. Compared both public .mcpb files and the GitHub PDF with the checkout. The production guide HTML, 23 WebP images and PDF matched the website checkout. At 1,400, 390 and 320 px, search, keyboard navigation, clipboard behaviour, deep links and image loads passed. A separate Alembic deep link run timed out waiting for global network idle. Waiting for the target image to decode verified all three widths for both Mosaic and Alembic without horizontal overflow.

### Finder type inventory

27 December 2026 · Read-only Swift probe on the same development Mac. Compared `UTType(filenameExtension:)` and `UTType.types(tag:tagClass:conformingTo:)` using the filename extension tag class with the document identifiers in [app/Info.plist](../app/Info.plist). The preferred type matched a development declaration for all 14 extensions accepted by the app. FBX, GLB and glTF each had a second provider type. PNG, TXT and companion MTL files had no match. Installed software can change these results. The private app deliberately registers only .mote. This inventory establishes neither Finder action visibility nor default app selection. For the first action test alternate type identifiers as well as unrelated files and recheck the actual extension and supported reader on invocation. No handlers were changed.

### Preview 25 Air feedback

27 December 2026 · 8 GiB M2 MacBook Air. The tester confirmed Mosaic.usdz opened in the native reader, the patterned floor and arches displayed correctly and the saved copy reopened with the same appearance. Metal, 800 × 600, 32 spp. **Import 1,208.10 ms**, separate from total elapsed **1,564.81 ms**, first preview 435.30 ms. Shader libraries reused, two new pipelines in 6.86 ms, acceleration build 12.65 ms and GPU shading 1,485.03 ms. The repeat render took **1.49 s**. Stages can overlap.

## Scene inspection and Finder

27 December 2026 · Preview 26 · Apple M5 Max, 128 GiB, macOS 27.4 (26D5036g), Xcode 27.3, Apple clang 21.0.0, Swift 6.4.4 in Swift 5 language mode, Python 3.13.12. Built with `make -j6 WITH_FINDER=1 WITH_ALEMBIC=1 app-usd`. The isolated portable checkout targets macOS 15.0 with `HAVE_EXR=no WITH_FINDER=1 WITH_ALEMBIC=1 app-portable-usd`.

Used the [Mosaic snapshot](#native-usdz-import) and original [Spiral](../fixtures/spiral.py) inputs with `BLENDER=/unavailable MOTE_CAPTURE=Inspect python3 tests/mac_app.py --inspect "/path/to/Mosaic Study.mote"`. A separate Studio render remained in the current document. Tested Metal at 8 spp, seed 42, AOVs off. Times are single measurements in milliseconds including reading, any native mesh conversion, rendering and conversion for display. The GPU column is the renderer’s device time.

| File | Preview | Development elapsed | GPU |
| --- | --- | ---: | ---: |
| Mosaic Study.mote | 400 × 300 | 25.54 | 15.43 |
| Spiral.ply | 480 × 300 | 22.36 | 4.52 |
| Spiral.stl | 480 × 300 | 27.21 | 4.66 |

All three linear RGBA buffers matched the direct CLI and MCP jobs byte for byte. Verified repeat, immediate stop and restart, close retaining the previous frame and document state, explicit open, declaration coverage, malformed and changed inputs, links, directories, remote URLs and the inline size limit. No additional sampling controls or renderer defaults were introduced. An early development build was discarded after the Swift compiler detected that an input had changed. Rebuilt before testing.

`swift tests/finder_action.swift build/Mote.app` reads the packaged predicate and checks one provider for each of 14 types and three alternate identifiers. It rejects unrelated, empty, multi-item and multi-attachment inputs. The same test checks the sandbox, read-only entitlement, embedded shader copies, roles and parent versions. File providers on this machine matched and preserved six URLs containing spaces, #, ampersand and an accented filename. These tests cover the component and its declared rules. Finder menu visibility and live handoff require a separate host test.

**Controller check.** A separate local test executable linked [the action controller](../app/action/Controller.swift) with the same Swift inspector, bridge objects and shader resources. Passed a real `NSItemProvider(contentsOf:)` for Mosaic Study.mote as one attachment on one NSExtensionItem. The initially unrendered view accepted the URL. After requesting the preview, the 400 × 300 RGBA film matched `build/mote-render render "Mosaic Study.mote" --width 400 --height 300 --spp 8 --seed 42 --backend metal --aovs none --format raw --output DEST`. Disappearance closed the session. Empty and duplicate items returned an error without selecting a file. This check used an in-process host outside the extension sandbox.

**Build and signature.** The development app passed the full `python3 tests/mac_app.py` run, including CLI and MCP comparisons. `make check-guide` and the separate portable `make check-release-guide` passed. Checked all 40 PDF pages for links, bookmarks, bounds and destinations, and reviewed the inspection page and contents visually. All 24 website tests passed. Local browser tests covered search, keyboard navigation, deep links and clipboard fallback at 1,400, 390 and 320 px.

Apple accepted the private Developer ID build in 39.29 s with zero issues. Verified signing, stapling and the extracted copy. The action executable targets arm64 macOS 15.0. The signed parent retains the .mote declaration only. The nested action contains the controller and Metal shader sources. The signed app passed the portable reader and USD export checks. The extracted Print document opened through Launch Services. A read-only `pluginkit -m -v -A -D -i com.moterenderer.Mote.PrivateAir.Inspect` query returned the viewer in the extracted copy. No default handler or extension preferences were set.

**Finder on the development Mac.** With one Mosaic Study.mote or Spiral.ply selected, Quick Actions offered Customise. The Finder settings sheet showed two Inspect in Mote entries with both switches off on this machine, which has development and private builds. Left both off. This confirms discovery in settings. Running inside Finder’s sandbox and the handoff from that host still need a check on a Mac where the owner has enabled the action. The app’s File → Inspect Scene route works separately. A development build with `WITH_FINDER=0` removed the staged action, and rebuilding with `WITH_FINDER=1` restored it.

**Regression.** `make -j5 test` passed including CLI and MCP. Relative linear RGB L2 was 0.00000104 for the room, 0.00000030 for thin lens and 0.00000040 for fog. Reviewed both PNG previews and read back both half-float EXRs independently. The 320 × 200 sphere control had mean 0.147267274 and peak 3.484375. The 160 × 120 room had mean 0.333040409 and peak 10.

**Extracted build.** The same inspector test on the signed, extracted app passed, with exact CLI and MCP agreement on all three films. On the M5 Max the elapsed and GPU times were 22.79 and 13.40 ms for Mosaic, 15.84 and 1.15 ms for PLY and 17.52 and 1.33 ms for STL. These are File menu checks. The extracted app also passed the window suite, scene exchange, FBX, portable USD, both USD export encodings with Blender 5.3.1 as an independent reader, Sail, Flag, both Spiral meshes, Ripple and Mosaic.usdz. The parent and embedded action passed the Swift check after extraction.

**Delivery and guide.** Taildrop completed for the private Mote-Air-26.zip, 47,437,761 bytes, SHA-256 `3cfd0e865b100a47da27983e68905c7a386c295d96a3e94b3c0068f12a8ae27f`. [Source 273fba2](https://github.com/lucasjbyoung/MoteRenderer/commit/273fba2) and guide site revision `45e465f` were pushed and checked. The downloaded GitHub and [live guide](https://moterenderer.com/guide/#finder) PDFs matched the copy inside the signed app. Both published MCP bundles, the website HTML and 24 screenshots matched their respective local copies. Live tests at 1,400, 390 and 320 px passed search, keyboard, copying prompts and deep links. Two background image requests reset during rapid desktop navigation. A separate scroll and decode through all 24 illustrations at each width passed. The Air check for Finder activation, first and repeat previews, preserving the current document and the PLY handoff is pending.

### Preview 26 Air feedback

27 December 2026 · 8 GiB M2 MacBook Air. The tester invoked **Inspect in Mote** from Finder. The Mosaic Study preview looked correct and took 1.64 s, then 1.54 s. **Done** kept the existing scene. Spiral.ply preview worked. **Open in Mote** prompted the tester to open the scene manually. This exposed a gap in the in-process controller test.

## Finder document handoff

27 December 2026 · Preview 27 · Apple M5 Max, macOS 27.4, Xcode 27.3. Used the same renderer, fixtures, sample settings and toolchain as [Preview 26](#scene-inspection-and-finder). No new renderer controls or entitlements.

**Reproduction.** Ran a disposable nested Swift sender before and after signing with the action’s sandbox entitlements. Outside the sandbox the parent identifier was readable. Inside, the parent path was correct but its Info.plist was unreadable and the bundle lookup returned no identifier. This reproduces the branch that displays the manual-open message. A second local test passed a PLY file directly to a receiver with no PLY declaration. Launch Services returned `kLSAppDoesNotClaimTypeErr` (−10820) for the sandboxed caller. A disposable PLY Viewer with `LSHandlerRank=None` received the original file URL. These are development Mac observations. There was no system log from the Air.

**Fix.** The action now matches its enclosing app against the registered URLs for its own parent identifier and prevents substitution by another running build. The private app accepts the import types as viewers at rank None. Only .mote is owned. The package check compares receiver types with the action catalogue. A wrong path or detached action cannot dispatch from the test sender.

**Development tests.** Built with `make -j6 WITH_ALEMBIC=1 WITH_FINDER=1 app-usd`. The activation test passed for 14 types plus three aliases. `BLENDER=/unavailable python3 tests/finder_handoff.py build/Mote.app` used [a sandboxed sender](../tests/finder_sender.swift) with the production handoff code and real Launch Services events. Even with the parent plist unreadable, both native sheets appeared in Mote. Each showed 0.12 m height. Cancelling preserved the Studio frame and the original files. Sender process launch through the open callback took 343.71 ms for PLY and 69.90 ms for STL. These timings exclude mesh conversion and display. The sender uses bundled files and the test supplies the action identity. The Finder host and its file permissions need a separate check.

The full development window suite passed. The three inspection films from `python3 tests/mac_app.py --inspect "/path/to/Mosaic Study.mote"` matched CLI and MCP byte for byte. The elapsed times were 25.74 ms for Mosaic, 19.87 ms for Spiral.ply and 25.47 ms for Spiral.stl. The isolated arm64 macOS 15.0 build passed `make check-release-guide`. Checked links, outlines and text bounds across the guide’s 40 pages and reviewed the revised page 26 visually. The website passed all 24 local tests.

**Renderer regression.** `make -j5 test` passed. Reviewed both control PNGs and read the half-float EXRs independently. Sphere mean 0.147267274, peak 3.484375 at 320 × 200. Room mean 0.333040409, peak 10 at 160 × 120. Relative linear L2 remained 1.04e−6 for the room, 3.0e−7 for the thin lens and 4.0e−7 for fog.

**Private package.** Apple accepted the signed build in 40.62 s with zero issues. Stapling and extraction passed. Both parent and extension reported build 27. The four imported type descriptions matched the source and only the native scene type was exported. The extracted app passed the Print.mote document event and export consent check and the main window suite. Read-only Launch Services queries before and after opening the new private build returned the same default app paths for PLY, STL, FBX, USDZ, BLEND, ABC and OBJ. PlugInKit listed the extracted action alongside the previous version.

**Extracted handoff.** `BLENDER=/unavailable python3 tests/finder_handoff.py "/path/to/Mote.app"` passed for both files. Sender launch to callback was 242.91 ms for PLY and 131.98 ms for STL. Both sheets and cancellations passed with the receiving app’s Info.plist unreadable to the sender. After quitting Mote, a separate invocation of the same sender opened the STL in the extracted app with no app test flags. Verified the running path and the native sheet. It showed 9.28 ms import, 15,360 triangles and Height Y of 0.12 m. Clicked Import Scene and visually checked the completed spiral at 960 × 600, 32 spp, seed 42, Metal, displayed time 0.38 s. The tests left Finder preferences unchanged. The actual Finder button on the Air remains to be tested.

The extracted build also passed native FBX, exchange, portable OpenUSD, USD export including independent Blender 5.3.1 imports, Alembic, PLY, STL, OBJ, USDZ and all three app inspection comparisons with the CLI and MCP.

**Delivery.** Taildrop completed for Mote-Air-27.zip, 47,444,061 bytes, SHA-256 `85b1fd914176d593800be7d394a1acc1d2568717d2bae2b82d71ebf4794917a3`. Verified [source 86868e1](https://github.com/lucasjbyoung/MoteRenderer/commit/86868e1), both downloadable MCP bundles and guide site revision `9076500`. The [live guide](https://moterenderer.com/guide/#finder) matched the reviewed HTML, PDF and all 24 images. The PDF in the app matched the GitHub download. Local and live tests at 1,400, 390 and 320 px passed search, keyboard, deep links, clipboard fallback and image decoding.

### Preview 27 Air feedback

27 December 2026 · 8 GiB M2 MacBook Air. After launching Preview 27, the tester saw the earlier “Open the containing Mote app” warning with Mote running and closed. The screenshot shows Spiral.ply. Compared the packaged Finder executables in the original private ZIPs. Only Preview 26 contains that text. Preview 27 has the revised Launch Services lookup. Both used the same action identifier, display name and short version 0.1.0. The screenshot is consistent with the older action still running. It does not establish whether Finder selected an older bundle or retained a running instance on the Air. The Preview 27 handoff remains unconfirmed there.

## Numbered Finder action

27 December 2026 · Preview 28 · M5 Max, macOS 27.4 (26D5036g), Xcode 27.3, Swift 6.4.4. Same renderer and sampling controls as Preview 27.

**Identity.** Use [one private action identifier](../tools/finder_action.py) distinct from the earlier unnumbered entry and the development build. Private build 28 and its nested action use 0.1.28 and build 28. The Finder display name, name and preview label are all **Inspect in Mote 28**. The inspector reads **Preview 28** from its own bundle, including when opened from the app. The separate action may need enabling once in Finder’s Customise list. No extension preferences, default handlers or older copies were changed by the test.

**Regression.** `python3 tests/deliver_preview.py` passed six tests covering missing actions, an older identifier, stale label and version metadata, and reuse of the new identifier across simulated builds 28 and 29. Built with `make -j6 WITH_ALEMBIC=1 WITH_FINDER=1 app-usd`. The development activation and sandboxed handoff tests passed. The full development window suite passed. With Blender unavailable, `python3 tests/mac_app.py --inspect "/path/to/Mosaic Study.mote"` matched the raw CLI and MCP films. At 8 spp and seed 42, elapsed and GPU times were 25.36 and 16.03 ms for Mosaic (400 × 300), 26.10 and 7.16 ms for PLY, 26.23 and 5.74 ms for STL (both 480 × 300).

**Distribution checks.** The isolated arm64 macOS 15.0 build passed `make check-release-guide`. Reviewed the 40-page guide’s links, bookmarks and text bounds and the updated inspection page visually. The new screenshot shows the File menu panel with private build metadata on an isolated copy. The first screen capture failed. A second capture completed and was checked before packaging. All 24 local website tests passed, with separate navigation and image checks at 1,400, 390 and 320 px.

Apple accepted the signed app in 38.49 s with zero issues. Stapling and extraction passed. The packaged action test checked the activation predicate, entitlements, versions, label and viewer types. Compared the extracted action executables byte for byte with their respective ZIP entries. A read-only PlugInKit query showed both legacy bundles with the old identifier and only the extracted 0.1.28 action with the new identifier. The shared badge logic reported Preview 28 on both the new app and extension. The seven default application queries from the handoff test returned unchanged paths. These checks cover the development Mac. They cannot confirm which action is enabled on the Air.

**Finder list.** Checked the Finder category in System Settings on the development Mac after opening the extracted build. The list showed two unnumbered Inspect in Mote rows and a separate Inspect in Mote 28 row. All three switches were off. Left them unchanged and restored the original By App grouping. By App alone did not distinguish the copies. Finder invocation on an enabled machine still needs confirmation.

**Regression.** `make -j5 test` passed. Reviewed the sphere and room PNGs. Independent EXR readback returned mean 0.147267274 and peak 3.484375 for the 320 × 200 sphere control and mean 0.333040409 and peak 10 for the 160 × 120 room. Room, thin lens and fog relative linear L2 were 1.04e−6, 3.0e−7 and 4.0e−7.

**Signed app.** `BLENDER=/unavailable python3 tests/finder_handoff.py "/path/to/Mote.app"` passed for PLY and STL with the extracted app. Both native import sheets showed 0.12 m height. Cancel preserved Studio. Sender process to callback took 241.29 ms and 79.53 ms respectively, excluding receiver processing. With Mote closed, a separate invocation of the sender passed Spiral #1.ply to the numbered action’s containing app. Checked **About Mote · Preview 28**, the 6.25 ms native import, 15,360 triangles, 0.12 m height, and the completed 960 × 600 Metal render at 32 spp after Import Scene. The sender uses the production handoff code with a test file and the extracted action’s identifier and URL. This does not exercise a Finder-supplied URL.

The extracted build also passed the main window suite, Print document event, exchange, FBX, portable USD and export checks with Blender 5.3.1 as independent reader, Alembic, both polygon formats, OBJ, USDZ, Swift action tests and raw CLI and MCP comparisons for all three inspection films.

**Delivery and documentation.** Taildrop completed for the 47,446,441-byte Mote-Air-28.zip, SHA-256 `68e829b635d3b94f567b679f44cd0de3253863671bd2eb0e915ba4ae8384cb09`. Verified [source 53a22fc](https://github.com/lucasjbyoung/MoteRenderer/commit/53a22fc), both public MCP bundle downloads and website revision `fc455a1`. The app, GitHub and [live guide](https://moterenderer.com/guide/#finder) PDFs matched. Verified all 24 live screenshots and HTML against the local edition. Live search, keyboard navigation, deep links, badge instructions, clipboard fallback and image decoding passed at 1,400, 390 and 320 px.

### Preview 28 Air feedback

27 December 2026 · 8 GiB M2 MacBook Air. The tester confirmed that the numbered Finder action and **Open in Mote** now work for the requested Spiral.ply and Spiral.stl checks with Mote running and closed. No new timings were reported.

## Static glTF export

27 December 2026 · Preview 29 · Apple M5 Max, 128 GiB, macOS 27.4 (26D5036g), Xcode 27.3, Apple Clang 21 C++17 with `-O2 -ffp-contract=off`, Swift 6.4.4 in Swift 5 mode, Python 3.13.12. See the [writer](DESIGN.md#static-gltf-delivery), [format limits](INTERFACES.md#gltf-scene-export) and [Mac check](MAC.md#gltf-export-check). No new library. The separate portable build targets arm64 macOS 15.0 with OpenEXR and layered materials disabled. Tests ran on the development Mac.

### Export measurements

`python3 bench/gltf_export.py --mapped /path/to/Print.mote` and again with `--cli /path/to/portable-build/mote-render`. Each entry is the median of five fresh processes in milliseconds, including loading, conversion, the staged native read and publication into a new folder. The independent Assimp 6.0.6 read ran separately. Other checks were running during these measurements. They are indicative timings for these fixtures only.

| Scene | Format | Files | Total bytes | Development ms | Portable ms |
| --- | --- | ---: | ---: | ---: | ---: |
| Studio | GLB | 1 | 1,900 | 15.37 | 9.68 |
| Studio | glTF | 2 | 1,889 | 15.22 | 10.76 |
| Grid | GLB | 1 | 594,464 | 40.02 | 33.14 |
| Grid | glTF | 2 | 594,454 | 41.54 | 33.50 |
| Print | GLB | 1 | 3,140 | 19.82 | 11.38 |
| Print | glTF | 5 | 2,924 | 20.29 | 10.66 |

Studio and Print have eight triangles in two meshes. Grid shares a 128 × 128 quad grid triangulated into 32,768 faces across eight placements, four mirrored. All five writes of each case matched byte for byte. Assimp read the expected faces, meshes, camera and embedded image counts with no lights. An isolated factory, offline Blender 5.3.1 (6dba84d904e6) background session opened both Print copies. Checked the camera position and clip range, two meshes of two and six faces, one floor UV chart, three 2 × 2 images, sRGB colour, two non-colour maps, normal node and linked Principled inputs. World vertices, UVs, decoded images and camera angle agreed between encodings. External shading remains unverified.

### Regression and delivery checks

- `python3 tests/interfaces.py --gltf-export` exercised default and explicit formats, strict refusal, invalid options, existing and dangling destinations, shear rejection, fractional playhead, shared mirrored placements, seam splitting, GLB boundaries and PNG rows. The [independent decoder](../tests/gltf_export.py) checked blue-to-green roughness packing, flipped normal green, normal strength, colour tint and texture filtering. The 480-placement MCP case required multiple pages. Verified edited revision readback and exact MCP bytes for both mapped exports. Repeated without a USD executable in the checkout. The first isolated renderer test lacked the Metal headers. Restoring the source shader directory allowed the full check to pass.
- Studio at 160 × 120, Metal 8 spp, seed 42. Selected the saved camera and native shading on import. Restored the omitted rectangle light and film size. Both encodings matched the original linear RGBA32F and complete geometry buffers exactly. With the portable CLI, reimported Print at 480 × 360, 32 spp, seed 42 and matched linear RGBA between formats. Mote supplied studio lighting and skipped normals from maps and packed roughness on that build. Do not infer equality to the original textured material.
- `make -j5 test` passed after correcting a test variable that shadowed the configuration helper. Reviewed the sphere and indexed room PNGs. Independent half EXR readback gave mean 0.147267274 and peak 3.484375 for the sphere and mean 0.333040409 and peak 10 for the room. Room, thin lens and fog relative linear L2 were 1.04e−6, 3.0e−7 and 4.0e−7. `make test-cli-usd`, `make -j4 test-record` and `make test-viewer` passed with upstream OpenUSD 26.05. Retained the original USD export controls and checked emitted Metal commands.
- `make -j5 WITH_ALEMBIC=1 WITH_FINDER=1 app-usd check-release-guide`, `python3 tests/mac_app.py`, `--usd-export`, `--gltf-export`, Finder activation, handoff and inspection passed. The Print menu check cleared consent on format changes, preserved the open document and finished render, moved both copies and compared every byte with CLI output. Repeated the new check on the signed and extracted app. The native save panel and Air UI need a manual check. Reeds and Meridian Motion report unsupported non-triangle geometry.
- `make guide` produced a 41-page PDF. Checked the rendered pages, new Print chapter, outlines, page links, text bounds and matching bundled copy. MCP 0.20.0 and the two rebuilt source launchers passed `python3 tests/agent_setup.py`, including actual GLB and glTF registration and Metal output. All 25 local site tests passed. Verified search for Scene.bin, keyboard navigation, all 25 screenshots and deep links at 1,400, 390 and 320 px.
- Apple accepted the private Developer ID build in 42.87 s with zero issues. Stapling and extraction passed. Mote-Air-29.zip contains 47,833,195 bytes with SHA-256 `19536fa9b38b87037440ebff9054e65ebd9c62848c248145201124f6776c1c38`.

**Preview 29 delivery.** The extracted app passed the full window suite, GLB, separate glTF, both USD encodings, moved assets, Studio edits, document opening, FBX, Blender, Alembic, PLY, STL, OBJ, USDZ, sandbox handoff and inspection. Meridian frame 41 and Silk frame 17.5 matched earlier controls. Taildrop completed for the verified private ZIP. The tester subsequently reported all Preview 29 checks working on the 8 GiB M2 Air, including export, moved files and Reeds rejection. No timings were supplied.

Verified [source c8c3fe4](https://github.com/lucasjbyoung/MoteRenderer/commit/c8c3fe4), both raw MCPB downloads and site revision `3e0f969`. The first live PDF request during deployment returned the previous edition. A repeat download and full recheck matched the GitHub, app and local copies. The [live export chapter](https://moterenderer.com/guide/#gltf-export), all 25 images, mobile layout, deep links, keyboard controls and search passed at 1,400, 390 and 320 px.

## Static OBJ export

27 December 2026 · Preview 30 · Apple M5 Max, 128 GiB, macOS 27.4 (26D5036g), Xcode 27.3, Apple Clang 21, C++17 with `-O2 -ffp-contract=off`, Python 3.13.12. [Workflow and limits](INTERFACES.md#obj-scene-export) · [design](DESIGN.md#static-obj-delivery) · [guide](USER_GUIDE.md#export-obj-and-mtl).

### OBJ measurements

`python3 bench/gltf_export.py --mapped /path/to/Print.mote` times five fresh CLI processes including parse, encode, staged reimport and exclusive publication. The separate plan call, output comparison and Assimp inspection are outside the timed interval. Repeat with `--cli` pointing at the arm64 macOS 15.0 baseline without OpenEXR or layered shading. For the large case run `python3 fixtures/ripple.py build/obj-bench` and `build/mote-render import-obj build/obj-bench/Ripple.obj >build/obj-bench/Ripple.mote`, then `python3 bench/gltf_export.py --format obj --mapped build/obj-bench/Ripple.mote`. Concurrent regression jobs make these elapsed times indicative.

| Source | Placed triangles | Output bytes | Development median ms (range) | Baseline median ms (range) |
| --- | ---: | ---: | ---: | ---: |
| Studio | 8 | 515 | 20.49 (19.24–21.67) | 14.90 (14.30–15.58) |
| Print | 8 | 754 | 29.66 (25.58–36.51) | 15.31 (14.75–32.24) |
| Grid, 8 placements | 262,144 | 8,322,120 | 214.06 (194.34–232.74) | 243.07 (234.11–317.54) |
| Ripple | 655,360 | 75,365,888 | 1,541.94 (1,493.75–1,629.56) | 1,486.51 (1,240.42–1,613.99) |

Each run repeated exactly within its build. Assimp 6.0.6 `info -r` confirmed face and mesh counts and no lights or cameras in OBJ. For Grid the GLB retained one 32,768-triangle mesh, 8 placements and 594,464 bytes. OBJ flattened the 8 placements. An initial single Ripple export under `/usr/bin/time -l` took 1.16 s and peaked at 207,241,216 bytes RSS. The 6.6 MiB input is a packed .mote file. An OBJ copy can be much larger than its source.

### OBJ correctness and delivery checks

- `python3 tests/interfaces.py --obj-export` on both builds exercised the shared schema, consent, no replacement of existing destinations or dangling symlinks, collapsed triangles, blocked strands, negative scale with shear, independent UV and normal indices, texture reuse, PNG sample order, moved files and deterministic output. `mote_export_scene` handled a subframe and a material revision. The test reassembled a 480-object, 2,240-face OBJ across `mote_export_file` pages and compared its bytes to the CLI. Both source launchers passed `python3 tests/agent_setup.py` with MCP 0.21.0, including the Mote Scene OBJ input.
- Studio, Metal, 160 × 120, 8 spp, seed 42. Restore only camera, light and film dimensions after moving the folder. Identity placements, including the mapped floor with an authored UV seam, matched raw RGBA and geometry exactly. The original scaled placement gave linear RGB relative L2 6.63121783e−8, maximum absolute depth change 1.90734863e−6, zero ID differences and identical replay. Reimport with flat normals matched an independently calculated world-space mesh exactly. No tolerance was relaxed.
- Ripple, baseline Metal at 960 × 600, 32 spp, seed 42. Using both automatically fitted rigs gave 11 ID differences in 576,000 pixels and relative L2 0.00021135615. The fit depends on the input bounds, which change slightly when the original OBJ coordinates pass through the float snapshot. Restoring the original camera and lights gave identical geometry and PNG, zero ID differences and relative linear RGB L2 9.3738303e−9. All 332,160 decoded positions matched. Exactly 3,656 normals changed through renormalisation, maximum vector distance 6.6640019e−8. `BLENDER=/unavailable python3 tests/interfaces.py --large-obj` on both builds now verifies exact decoded positions, indices, UVs and fixed-rig geometry at 96 × 60, 8 spp, seed 42. A normal initially rounded from unit length has norm error at most half a binary32 epsilon. Normalising and rounding again allows one epsilon overall. No pixel tolerance was added.
- Isolated factory Blender 5.3.1 (6dba84d904e6), background and offline with automatic scripts disabled, imported the original chart and Print with `wm.obj_import`. Verified separate mesh objects, polygon counts, material bindings, chart seam UVs and reflected face orientation, one 2 × 2 colour map per scene and the chart’s four decoded texels. No claim of equivalent shading in external applications.
- The baseline, layered and development USD CLIs wrote identical Print files. A fresh baseline import and Metal render at 960 × 600, 32 spp, seed 42 took 168.69 ms render time. Inspected the patterned floor and orange pyramid. This is a diffuse copy with new lighting. Glass, metals, normal and roughness maps and the source camera cannot be recovered from this copy.
- `make -j5 WITH_ALEMBIC=1 WITH_FINDER=1 app-usd check-release-guide`, Finder activation, handoff, `python3 tests/mac_app.py`, `--usd-export` and `--gltf-export` passed. Running the guide target in a separate make invocation first removed the optional USD helper. Restaging both targets together restored it. The combined export check used both real menu entries and sheets and compared the moved GLB, glTF and OBJ files against CLI bytes in development, signed and extracted apps. The native save panel remains a manual check.
- `make -j5 test` and `make test-cli-usd` passed. Reran the expanded OBJ and glTF checks independently in both builds. Reviewed sphere and room PNGs. Independent half EXR readback gave sphere mean 0.147267274, peak 3.484375 and room mean 0.333040409, peak 10. Room, thin lens and fog relative linear L2 remained 1.04e−6, 3.0e−7 and 4.0e−7.
- `make -j4 test-record` and `make test-viewer` passed on standalone OpenUSD 26.05 with Metal commands and viewport edits. No host SDK was added. `make guide` produced 42 pages. Reviewed rendered pages, links, outlines, text bounds, new Print chapter and numbered Finder capture. All 26 local site tests passed. Search, keyboard controls, deep links and all 26 screenshots passed at 1,400, 390 and 320 px.
- Apple accepted the private Developer ID app in 45.37 s with zero issues. Stapled and verified the ticket before packaging. Mote-Air-30.zip contains 48,149,949 bytes with SHA-256 `b29edd42137c3b1a5e625dc8e8220296be16648c4e02e0d78534aeb9d7f85be9`.

**Preview 30 delivery.** The extracted app passed the full window suite, Print document open and all three native export variants, both USD encodings, Blender, FBX, Alembic, PLY, STL, Ripple OBJ, USDZ, Finder handoff and inspection. Meridian frame 41 and Silk frame 17.5 matched earlier controls. Taildrop confirmed transfer of the verified private ZIP. The tester confirmed Print, moved files, Ripple and Reeds rejection on the M2 Air. Preview 30 displayed no export time once the sheet closed, so no Air duration was recorded. Preview 31 addresses this below. No public app binary was released.

Verified [source 90ebcc7](https://github.com/lucasjbyoung/MoteRenderer/commit/90ebcc7), the two raw MCPB downloads and website revision `bf9d026`. During deployment the first HTML response was still Preview 29. The live Preview 30 HTML, PDF and all 26 screenshots then matched the published files byte for byte. The PDF also matched the extracted app and GitHub. The [OBJ chapter](https://moterenderer.com/guide/#obj-export) loaded with the Print capture. Search for Scene.mtl, keyboard navigation, image decoding and deep links passed at 1,400, 390 and 320 px.

## Binary mesh export

27 December 2026 · Preview 31 · Apple M5 Max, 128 GiB, macOS 27.4 (26D5036g), Xcode 27.3, Apple Clang 21, C++17 with `-O2 -ffp-contract=off`, Python 3.13.12. [Mesh workflow](INTERFACES.md#mesh-export) · [output timing](INTERFACES.md#output-timing) · [design](DESIGN.md#binary-mesh-delivery).

### Mesh measurements

`python3 bench/mesh_export.py` and `python3 bench/mesh_export.py --cli /path/to/baseline/build/mote-render`. Five fresh CLI processes per format after one preflight. This includes loading a .mote snapshot, conversion, writing, native reimport and exclusive publication. File comparison and independent Assimp inspection are outside the timer. Concurrent development tests make these elapsed times indicative. The baseline is arm64 targeting macOS 15.0 without layered shading or EXR, measured on the development Mac.

| Original fixture | Format | Triangles | File bytes | Development median ms (range) | Baseline median ms (range) |
| --- | --- | ---: | ---: | ---: | ---: |
| Spiral | PLY | 15,360 | 292,061 | 62.57 (59.18–65.39) | 63.56 (63.43–73.47) |
| Spiral | STL | 15,360 | 768,084 | 72.02 (67.81–74.26) | 65.00 (62.42–68.07) |
| Grid, 8 placements | PLY | 200,704 | 3,835,176 | 176.22 (171.44–178.09) | 178.63 (171.75–185.82) |
| Grid, 8 placements | STL | 200,704 | 10,035,284 | 246.21 (225.54–247.39) | 246.31 (233.60–266.93) |

Exports repeated byte for byte. The first PLY writer split flat corners unnecessarily, producing 46,080 rows and 752,838 bytes for Spiral. Removing the face index when no normals are written preserved 7,682 shared vertices and cut the file by 61%. A larger 262,144-triangle grid is blocked in both formats to match reader limits. Neither exporter repairs geometry or certifies suitability for printing.

### Mesh regression checks

- `python3 tests/interfaces.py --mesh-export` on both builds. Independently decoded little-endian faces, normals, zero STL attribute bytes, seam UVs, reflected faces, all five unit scales and both axes. Tested invalid options, blocked strands, no replacement, moved folders, subframe evaluation, approval, material omission and deterministic files. The new regression compares Spiral with a fixed rig at 96 × 60, Metal, 8 spp and seed 42. Raw colour and geometry matched exactly.
- The facet check allows half a binary32 epsilon in vector length error from the final rounding of a double unit vector. The dimension check allows one binary32 epsilon for scaling and coordinate rounding. These are new representation checks. No existing image tolerance changed.
- Spiral at 960 × 600, Metal, 32 spp, seed 42 in the baseline. Import Spiral.ply, export both defaults, then reopen. STL height 0.12 m. PLY height 0.11999999731779099 m after float conversion. With a fresh automatic camera and rig, STL matched exactly. PLY gave 3 changed IDs in 576,000 pixels and linear RGB relative L2 0.00062606948. Restoring the original camera and lights gave zero changed IDs, relative L2 zero, identical geometry and PNG in both formats. All four repeats were identical. The files carry no rig.
- Assimp 6.0.6 `info -r` independently confirmed face and mesh counts. Isolated Blender 5.3.1 (6dba84d904e6) in offline factory mode with automatic scripts disabled opened Spiral and Print in both formats. Checked positive polygon areas, counts, the Print PLY UV layer and world height after axis conversion. Spiral measured 0.1199999992 m from PLY and 0.1200000048 m from STL. The initial probe used Blender local dimensions. Corrected it to compare transformed vertex positions.
- MCP 0.22.0 tested schema discovery, the saved and selected pose, revision-specific edits, axis and unit readback, `export_ms` on writes only and complete multi-page retrieval. Both source launchers passed `python3 tests/agent_setup.py` with the scene launcher reopening both formats. The normal CLI keeps JSON on stdout and reports successful write time on stderr.
- `make -j5 WITH_ALEMBIC=1 WITH_FINDER=1 app-usd check-release-guide`, Finder activation and handoff, `python3 tests/mac_app.py`, `--usd-export` and `--gltf-export` passed. The combined test opened the File menu and sheets, changed scale, axes and format, checked approval reset and preserved the previous result on failure. Verified positive elapsed times and path-free timing text. Moved GLB, glTF, OBJ, PLY and STL files matched CLI bytes on the development, signed and extracted apps. Manual checks remain for the native destination picker and Control-click to copy on the Air.
- `make -j5 test` and `make test-cli-usd` passed. Inspected both reference PNGs. An independent half EXR reader measured sphere mean 0.147267274, peak 3.484375 and room mean 0.333040409, peak 10. Room, thin lens and fog relative linear L2 were 1.04e−6, 3.0e−7 and 4.0e−7. Reran the expanded Spiral fixed-rig test separately in both builds.
- `make -j4 test-record` and `make test-viewer` passed with standalone OpenUSD 26.05, Metal commands, frame comparisons and viewport changes. The new export controls apply only to PLY and STL. No DCC plug-in or SDK was added.
- Regenerated the 44-page guide from the shared source and captures with `python3 tools/guide.py` and `make check-guide`. Fixed contents dividers crossing titles at 14 rows. Reviewed pages, links, text bounds and the new mesh and timing screenshots. The bundled PDF matches the tracked copy. All 27 local site tests passed. Search, deep links, keyboard controls and all 28 screenshots passed at 1,400, 390 and 320 px.
- Private Developer ID signature verified. Apple accepted the submission in 46.07 s with zero issues. Stapling and extraction passed. Mote-Air-31.zip contains 48,799,236 bytes with SHA-256 `afaa9204f41188ebfe39c815d29eeda3f586129d06202f0f20e8c58332691390`.

**Preview 31 verification.** The extracted app passed the full window suite, native exports, Print document handling, both USD encodings, Blender, FBX, Alembic, PLY, STL, Ripple, USDZ, Finder handoff and inspection. Meridian frame 41 and Silk frame 17.5 matched previous controls. The Air was offline at first. Taildrop subsequently confirmed transfer of all 48,799,236 bytes on retry. No public app binary was released. The next Air check covers Ripple timing after the sheet closes, Copy Export Time, both Spiral formats, approval reset and cancellation.

Verified [source e1fb6dc](https://github.com/lucasjbyoung/MoteRenderer/commit/e1fb6dc), both raw MCPB downloads and site revision `b709c08`. The live HTML, PDF and all 28 screenshots matched the published files byte for byte. The PDF also matched GitHub and the extracted app. The [mesh](https://moterenderer.com/guide/#mesh-export) and [export timing](https://moterenderer.com/guide/#export-time) chapters, search, keyboard navigation and deep links passed at 1,400, 390 and 320 px. Four image requests reset in the first browser run. The full check passed over HTTP/1.1, then all 28 images loaded and decoded at each width with default Chrome settings.

## USD transform interpolation

27 December 2026 · Same M5 Max and CLI as Preview 31. OpenUSD 26.05 Python viewer build. Ran the [transform probe](USD.md#animated-transform-probe) twice with identical measurements. This tests a design for animated export. The app still writes one USD pose.

Reopened USDA and USDC stages with samples at 1, 25 and 49 at 24 fps. Compared the spire in [motion.mote](../fixtures/motion.mote) with `mote-render evaluate` at 1, 6.25, 12.5, 13, 25, 25.75, 37, 48.5 and 49. Repeated with reflected Z and Y scale multipliers of 1, 2 and 0.5 at the three keys. Both encodings and both fixtures matched at the keys.

| Representation | Largest absolute matrix coefficient error | Frame 13 determinant relative to Mote |
| --- | ---: | ---: |
| One sampled matrix | 0.209031 | 0.5 |
| Translation, quaternion orientation, signed scale | 9.44e−16 | 1.0 |

At the midpoint of a 90° Y rotation, averaging matrices shortens the X and Z axes by a factor of 1/√2 each. The volume therefore halves. The new 1e−12 comparison allows double-precision rounding when normalising and converting unit-scale poses. No image threshold changed. This check covers transforms alone. A full stage writer, motion sampling through the reader and rendered subframe comparisons remain open.

## Preview 32 gallery

28 December 2026 · Apple M5 Max, 128 GiB, macOS 27.4, Xcode 27.3, Apple Clang 21, Python 3.13.12. [Generator](../fixtures/wild.py), [construction and limits](DESIGN.md#gallery-construction), [app and agent commands](INTERFACES.md#gallery-scenes). The app opens Sunbreak unless a document was supplied. Alpenglow and Drift complete the shelf. The twelve earlier examples are in Studies.

### Generated data and repeatability

Run `python3 bench/gallery.py`. Two independent generator runs were byte identical for each scene. The table counts triangles after placement separately from shared storage. Snapshot bytes include the generator’s trailing newline. Each scene fits the default 8 MiB MCP allowance. The app’s build step omits the newline.

| Scene | Bytes | Stored triangles | Placed triangles | Other geometry | Median render ms |
| --- | ---: | ---: | ---: | --- | ---: |
| Sunbreak | 4,061,185 | 169,276 | 3,562,696 | 4,205 placements | 326.71 |
| Alpenglow | 5,448,858 | 343,317 | 3,546,273 | 4,529 placements | 283.07 |
| Drift | 2,577,726 | 2 | 2 | 40,000 moving spheres | 189.92 |

Three fresh CLI runs at 320 × 180, 32 spp, seed 42, Metal, Stable, geometry AOVs per scene. Raw RGBA32F and geometry repeated exactly. Disabling fog in Sunbreak and lowering the lake interface IOR from 1.333 to 1.01 changed linear RGB relative L2 by 2.260248 and 0.584188 with byte-identical geometry passes. On Drift the differences for frames 1 and 48 relative to frame 24 were 1.462088 and 1.287350. Geometry changed at both endpoints.

**Overlap.** At 1024 × 576, 256 spp, seed 42 with Fast hit ordering, four runs of the final forest through CLI and MCP produced two raw colours at pixel (325, 57). Peak absolute channel difference 0.0001398474. No other pixel differed. All four geometry buffers matched. With Stable ordering the four colour and geometry buffers matched byte for byte. Stable costs extra traversal, particularly among the overlapping sprays. Kept Fast for the opening view. The new window test renders a second complete film at 64 spp with Stable in each interface. No image tolerance was relaxed.

### Window and large frames

`MOTE_CAPTURE=1 python3 tests/mac_app.py --gallery` opened the app without a document and waited for the actual Metal drawable at 256 spp on each scene. Process to window 318.15 ms, Sunbreak first presentation 319.51 ms after starting the window check. Peak child RSS 475.8 MiB. At 64 spp the full-resolution Stable RGBA and geometry buffers matched the native CLI and paged MCP output exactly in all three cases.

| Scene | Window GPU ms | Window elapsed ms | Large PNG and EXR spp | Large render s | Half EXR mean RGB | Peak channel |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Sunbreak | 4,929.83 | 5,153.98 | 2,048 | 134.29 | 7.626839 | 20,160 |
| Alpenglow | 1,911.78 | 2,080.72 | 1,024 | 16.27 | 0.198468 | 9.5234 |
| Drift | 1,616.69 | 1,710.99 | 1,024 | 14.07 | 0.204427 | 20.8281 |

Large images used 2048 × 1152, Metal, seed 42, stratified sampling, default Fast ordering, the authored camera and frame, and Mote’s own PNG transform. An independent OpenEXR reader checked every RGB channel for finite values. Directly visible sunlight dominates the forest’s linear mean. An earlier 0.017-radian test sun overflowed half-float EXR at higher radiance. The final art direction uses a 0.035-radian disc. The first 80.97 s forest pass used coarser foliage. The final pass used individual near needles. Other GPU tasks overlapped some measurements. These are observed wall times, unsuitable for hardware comparisons.

The final PNGs are renderer outputs. The three screenshots show actual 2820 × 1820 app windows at the bundled settings. No compositing, external imagery, denoising or generative fill. Kept the originals and sharing copies outside the repository.

### Preview 32 validation

- `make -j5 test` passed, including baseline reference images, optional OpenPBR furnace, CLI and MCP tests. Inspected the sphere and room previews. OpenEXR readback means were 0.147267274 and 0.333040409. Room, thin lens and fog linear relative L2 were 1.04e−6, 3.0e−7 and 4.0e−7.
- `make -j5 test-app`, `make -j5 WITH_ALEMBIC=1 WITH_FINDER=1 app-usd check-release-guide` and `python3 tests/mac_app.py` passed on the development desktop. The original Atelier picking and view checks now explicitly open that study after the first live Sunbreak frame. `python3 tests/licensing.py` confirmed the same five Blender scripts. No additional dependency or asset licence.
- `python3 tools/guide.py` and `make check-guide` passed. The 44-page guide includes the new forest view, timings and Finder badge. The other walkthroughs retain some earlier shelf illustrations. Checked page thumbnails, text bounds, links, contents and PDF bookmarks. Imported the 42 topics and 29 hashed assets into a local copy of the search page. Chrome checks at 1400, 390 and 320 px covered the three names, other queries, keyboard use, deep links, numbered action and all 28 images. This check did not deploy the site.
- Rebuilt the isolated macOS 15.0 arm64 target with `HAVE_EXR=no WITH_ALEMBIC=1 WITH_FINDER=1` and the existing portable SDK. The private build omits layered OpenPBR, EXR and automatic updates. Verified Developer ID, hardened runtime, notarisation in 56.67 s with zero issues, and stapled tickets. The 57,079,725-byte archive has SHA-256 `bdbd629ae71f64a04c1e2a23e2d9b0f288b9694521634397f5e04b4311440c5a`. All 15 scene snapshots are present. The three gallery snapshots and thumbnails match the development bundle byte for byte.
- The extracted app passed the full window suite, Finder handoff and inspection, Print document opening, Blender, FBX, USD, Alembic, PLY, STL, OBJ and USDZ checks. Meridian frame 41 and Silk frame 17.5 matched prior control bytes. In the extracted gallery Sunbreak first presented at 309.61 ms and completed in 5374.38 ms. Peak child RSS was 475.4 MiB. All three Stable films matched CLI and MCP colour and geometry bytes. On the development build, `python3 tests/mac_app.py --gallery --launch-model` returned to the forest after cancelling the initial GLB import and repeated all three comparisons successfully.
- Taildrop reported the paired Air offline. The verified private ZIP is retained locally for retry. Air timings remain open.

## Animated USD export

28 December 2026 · Preview 33 · Apple M5 Max, macOS 27.4 arm64, Apple clang 21.0.0, Swift 6.4.4, Python 3.13.12, OpenUSD 26.05. The developer build has layered materials and OpenEXR. The separate macOS 15.0 deployment build uses the portable USD SDK, Alembic and Finder, without layered materials, EXR or automatic updates. This run used the development Mac.

### Measured shot replay

Ran the [independent stage comparison](USD.md#animated-scene-export) with the Python viewer SDK, separately linked from the writing helper. The test reads composed transforms, gates, focus, light, colour, points and normal directions, then places each pose in a fresh session opinion, flattens it and reopens through the standalone reader. Reference films come directly from `mote-render evaluate`. Metal, 8 spp, seed 42, geometry passes. Motion and its two variants use 160 × 120, Pennant 100 × 80 and Silk 160 × 120. Timings below include launching the CLI, conversion, reopening and publishing. They are single observations during other checks, unsuitable for hardware comparisons.

| Shot | Times per encoding | USDA bytes / ms | USDC bytes / ms | Worst linear RGB relative L2 |
| --- | ---: | ---: | ---: | ---: |
| Eye translation with handles | 3 | 3,803 / 232.18 | 3,462 / 229.07 | 0 |
| Motion | 7 | 4,280 / 212.20 | 3,864 / 222.13 | 4.67e−8 |
| Pennant | 5 | 3,059 / 215.07 | 3,314 / 225.12 | 1.16e−7 |
| Reflected Motion with camera, focus, colour and light edits | 5 | 5,468 / 216.40 | 4,493 / 222.51 | 2.09e−8 |
| Silk | 4 | 208,795 / 241.91 | 52,890 / 236.30 | 7.81e−8 |

The signed and extracted helper, the portable build before signing and the development reader gave the same maxima over 48 comparisons each. Separate operation order and animated placement coefficients agreed within 1e−12 for the double-precision control, including Motion at 6.25, 13 and 48.5. The reflected shot tests −2 to 50, step 3, 24000/1001 fps, a 37.125 key and shutter offsets −0.25 and 0.25. The ordinary rate and time codes plus exact integer metadata survived both encodings. The largest checked attribute error was 5.73e−7 or less. The new 1e−6 absolute attribute gate accounts for float interpolation of RGB values up to 18 and the metre conversion. A separate 1e−6 relative linear RGB gate guards these small fixtures. No existing threshold changed.

Alpha, object, material and light identity matched exactly. Pennant's shared diagonal changed the triangle ID at up to 10 of 8,000 pixels. Its vertical gate of 0.4 reopens as 0.40000003576278687 after the single-precision camera conversion. The animated default pose and static frame 1 reopen identically. Matching that one gate also gave byte-identical raw colour and geometry against the original first frame. The benchmark above leaves the gate untouched. Other fixtures had zero primitive changes. No general guarantee of cross-application shader parity.

### Full key budget

Ran `bench/usd_animation.py --limit` in the viewer environment with `--reader` set to the signed, extracted helper. The generated scene has a fixed floor and 256 rotating placements with 256 keys each. The 257 placements share two meshes. Export and structural verification took 1.015 s for 9,225,888 USDA bytes and 0.767 s for 1,639,087 USDC bytes. The independent reader found every key. Compared all 256 moving matrices to the native evaluator at 1, 50.125, 128.5, 255.75 and 256. Maximum coefficient difference was 3.37e−14 in both formats. This is a structural stress test. The separate invalid case with more than 65,536 keys was blocked at preflight.

### Preview 33 checks

- `make test-cli-usd` passed. The new [regression](../tests/usd_animation.py) covers strict defaults, incompatible options, invalid tracks, key budget, a collapsed intermediate mesh, cleanup, moved directories, no overwrite, both encodings and usdchecker. Motion exported with six original keys across two tracks. The app and CLI USDC files matched byte for byte. `MOTE_CAPTURE=USDAnimation python3 tests/mac_app.py --usd-export` exercised the actual sheet, format and scope changes, approval reset and a preserved 12.5 playhead. The native destination picker remains a separate manual check.
- MCP 0.23.0 exported 102,692 bytes in three pages from a revision after source removal. A subsequent timing edit did not affect the original bytes. Repeated with only the portable helper discoverable. Both launcher manifests were rebuilt. The [interface reference](INTERFACES.md#usd-scene-export) describes the strict defaults.
- `python3 tests/usd_animation.py --blender` used isolated factory Blender 5.3.1 build 6dba84d904e6. Compared every evaluated world vertex for seven Motion and five Pennant poses per encoding. Text and binary produced identical host samples. Maximum coordinate errors were 3.02e−7 m and 7.63e−8 m respectively. This is an external playback check. It does not verify Blender light radiometry, normal interpolation, materials or shutter rendering.
- `make -j6 test`, `make -j6 test-record`, `make -j5 test-viewer`, `make test-blender`, `make test-blender-ui` and `python3 tests/licensing.py` passed. Verified Metal commands and viewport edits. Reviewed the sphere and room PNGs, read both half-float EXRs and measured RGB means 0.147267 and 0.333040. Room, lens and fog CPU/Metal relative L2 were 1.04e−6, 3.0e−7 and 4.0e−7.
- The first desktop check lost key-window focus at Edit menu validation. A separate foreground `make -j5 test-app` passed without changes to those checks. `make -j5 WITH_ALEMBIC=1 WITH_FINDER=1 app-usd check-release-guide` and `python3 tests/mac_app.py` passed. The new guide chapter uses the Full shot sheet on page 21. Checked the 45 PDF pages, bookmarks, links, text bounds and image crops. The local searchable copy verified 30 asset hashes, 43 topics, 29 pictures and Chrome search, keyboard shortcuts and fragment navigation at 1400, 390 and 320 px. Some older walkthroughs retain the earlier scene shelf. No website deployment.
- A private 49-frame playback check sampled the exported Motion USDC through the separate viewer SDK and rendered the sampled poses in Mote with Metal, 640 × 480, 128 spp, seed 42. The local 24 fps H.264 copy is for visual inspection. The app still opens USD at the default pose. Full-shot output excludes particles, changing aperture radius and held changes. Meridian Motion explicitly blocked on particles, primitives and lighting. Shutter sampling and reconstructing a native shot from USD remain open.
- Verified Developer ID and Apple notarisation in 38.60 s with zero issues. Verified stapling, the extracted arm64 app, bundled guide, CLI and MCP replay, independently evaluated Blender motion, native window and export sheets, Print opening, Finder inspection and sandbox handoff, Blender and FBX exchange, static USD, Alembic, PLY, STL, OBJ, USDZ and three gallery scenes. A local test script initially looked for the previous archive directory. Corrected the path and repeated the checks on the same signed bytes. Meridian frame 41 and Silk frame 17.5 matched the previous controls. A normal launch of the extracted app displayed the Motion scene and timeline.
- The private archive has 57,416,393 bytes and SHA-256 `e3bdda644bc2d9e034ab70c380f2b2d1c24799ee87f9e70426197b4cbb888888`. The paired Air was offline at delivery. Retained the ZIP locally for retry. No Air measurements for this build.

## Alembic motion and live scrubbing

29 December 2026 · Preview 34 · Apple M5 Max, macOS 27.4 arm64, Apple clang 21.0.0, Swift 6.4.4, Python 3.13.12. Same pinned Alembic 1.8.13 and Imath libraries as the [single pose](#native-alembic-pose-import). No new renderer dependency. The Preview 33 user check completed the USD tasks and reported a blank view with “Seeking” during continuous movement. The old 90 ms delayed render was cancelled at every input.

### Cache measurements

Use `make alembic`, `make test-alembic`, `python3 tests/alembic_import.py --fixtures build/guide-cache` and `python3 bench/alembic_motion.py build/guide-cache/Sail.abc`. The fixture generator uses a separate factory Blender process for Sail and Flag and a [small SDK writer](../tests/alembic_motion.cpp) for the remaining controls. Imports and the benchmark run with Blender unavailable. Repeat `python3 tests/interfaces.py --alembic --existing build/guide-cache` on the portable build. The CLI and MCP controls are in [Native Alembic](INTERFACES.md#native-alembic).

- Flag starts at 1/24 s and ends at 3/24 s. The animated playhead at 0.0625 s maps to frame 1.5. Translation and deformation at frames 1, 1.5, 2 and 3 agree with the source equations. At 96 × 60, 8 spp, seed 42 the still and independent mesh agree on each backend. CPU against Metal linear RGB relative L2 was 1.07e−7. A four-slice midpoint shutter from −0.5 to +0.5 frames matched the float32 sum of four independently posed 2 spp Metal renders byte for byte.
- Fin has a negative start time, a mirrored nonuniform scale, a 90° turn and two transform keys across three shape samples. Checked 24, 25 and 30000/1001 fps, fractional holds, Z-up conversion and local 100 cm/s → 1 m/s at every rate. Velocities are diagnostics only. Topology and visibility changes both failed import. See [interpolation limits](DESIGN.md#alembic-cache-evaluation).
- Sail has a reflected parent, 3,744 triangles, corner UVs and 25 samples at 24 fps. The CLI single pose took 70.71 ms on the first call and 75.80 ms median on five repeats including Python decoding. The full shot took 1,105.77 ms including decoding. In the separate benchmark, conversion to 15,754,600 native bytes took 1,156.2 ms initially and 1,166.7 ms median over the next three launches. The comparison below includes process startup and output. GPU time accounts for only part of that interval. Other verification was running on the same Mac.

| Sail frame | CLI ms | RGB relative L2 vs baked pose | Object or material changes |
| --- | ---: | ---: | ---: |
| 1 | 512.5 | 6.73e−7 | 0 |
| 7.5 | 443.0 | 0.022437 | 0 |
| 13 | 504.7 | 3.54e−7 | 0 |
| 25 | 483.4 | 0.000785 | 0 |

These 320 × 200 Stable Metal films use a fixed camera, 16 spp and seed 42. Single poses bake world positions and use the nearest normals. Animation retains the mirrored instance and interpolates normals. At 7.5, independently interpolating the two neighbouring sets of world normals in the control reduced the error to 5.13e−7. Placement and baked vertices can round differently, including the small residual at frame 25. No visual parity claim for arbitrary caches.

At frame 7.5, converting the CLI doubles to shorter Python decimals changed 963 bytes of colour and 1,320 bytes of geometry, despite equal Python values. Repeating with unchanged bytes produced zero differences. MCP 0.24.0 preserves the native Alembic snapshot bytes. With a 32 MiB session, conversion after deleting the original took 1,642.7 ms. Paged retrieval matched the full native file. All four MCP frames matched CLI colour and geometry exactly. This check covers import and replay of the frozen revision. Editing numeric arrays may still re-encode them.

### Timeline and delivery

`make test-app` sent mouse events to the Motion slider and observed 16 distinct preview images before release at frame 37. A separate burst of 80 playhead updates in 1,137.9 ms showed 44 distinct previews and 62 drawable presentations. A presentation can repeat an image. The development USD build observed 24 images during the mouse drag and 46 previews in its burst. The settled 160 × 120, 128 spp frame 25 matched the resumed film and geometry exactly. These counts are observations with no fixed playback-rate guarantee. The test checks image and sequence menu availability before and during the drag.

`make -j6 test`, `make -j5 WITH_ALEMBIC=1 WITH_FINDER=1 app-usd check-release-guide`, `python3 tests/mac_app.py` and the USD export window test passed. Inspected the sphere and room PNGs and decoded both EXRs, RGB means 0.147267 and 0.333040. The development Alembic sheet imported the complete Sail clip in 701.95 ms. Frame 13 rendered at 960 × 600, 32 spp in 121.07 ms and frame 25 in 121.53 ms. The saved frame 13 matched the CLI exactly. The static check still passes.

The guide has 44 topics, 30 original captures and 46 PDF pages. Checked all outlines, internal targets, text bounds and page renders. A separate local site build verified all 31 assets. Search, keyboard navigation, deep links and decoded images passed at 1,400, 390 and 320 CSS pixels. Reviewed the unchanged guide and refreshed the server fingerprint after preserving native decimals. No live website deployment.

### Preview 34 extracted app

The private arm64 macOS 15.0-targeted build passed Developer ID verification, Apple notarisation, stapling and extraction checks on 27.4. The minimum OS was not exercised. No public binary release. The first extracted window run lost focus in the existing Edit menu test. A rerun with the test window active passed including Reeds view and hair history. The signed Motion drag displayed 24 distinct previews before release. During 80 faster requests in 1,076.7 ms there were 46 distinct preview films and 98 drawable presentations. Frame 37 settled in 19.40 ms at 160 × 120, 128 spp. Workload and display refresh affect these counts.

The extracted app imported Sail's full shot in 767.81 ms. At 960 × 600 with seed 42, 32 spp, published frames 13 and 25 took 113.54 and 103.85 ms including 30.73 and 19.75 ms GPU shading. The saved middle frame matched the CLI. In both builds, the Flag height control still reads 2, 2.25 and 2 metres.

`make test-cli-usd` passed. The signed helper exported the generated gust.mote with `export-scene … --format usdc --animated` in 0.836 s. The result was 2,856,738 bytes. Used the separate viewer SDK and the [benchmark reader](../bench/usd_animation.py) to check 25 samples each on points, normals and the instance transform, 24 fps and frames 1–25. The maximum absolute component difference against `mote-render evaluate` across frames 1, 7.5, 13 and 25 was 4.46e−7 or less. Also ran `tests/usd_animation.py --blender` with the extracted helper on Motion and Pennant. Blender 5.3.1 world-coordinate errors were at most 3.02e−7 and 7.63e−8 respectively. Native USD reimport still reads one pose.

The extracted export sheets, portable reader relocation, private Finder badge, document handoff, isolated external imports and image comparisons passed. Sunbreak, Alpenglow and Drift matched Stable CLI and MCP frames. All three packaged reader notices and the guide matched the checked files. Launched the verified app with the editable Sail shot locally and inspected the completed frame 13. Private delivery was attempted once. The paired Mac was offline and the ZIP was retained for retry.

## Public repository and feedback

2026-12-29, Apple M5 Max, macOS 27.4, Xcode 27.3, Apple Clang 21, Swift 6.4.4 and Python 3.13.12. Preview 34 passed the four user checks for live scrubbing, the settled frame, the Export menu and reading the full Alembic shot.

Verified the public repository settings with the GitHub API. Issues and private reporting are enabled, pull requests are disabled and the owner is the sole collaborator. Checked the effective force-push and deletion rules for `main` and the active update and deletion rules for `v*` tags. Secret scanning, push protection and Dependabot alerts were already enabled. Gitleaks 8.30.1 with `git --redact --log-opts="origin/main"` found no matches in the 92 commits published before this change. This check covers the published branch with default rules. It cannot rule out every credential or vulnerability.

Ran `actionlint .github/workflows/codeql.yml`, checked the three issue forms and their labels against the repository, rendered the README with GitHub Markdown and checked local documentation links. In a fresh source tree, `make -j3 HAVE_EXR=no build/app/Mote build/app/Inspect` built the two Swift executables in 51.33 s. Check hosted analysis and alerts separately in [Actions](https://github.com/lucasjbyoung/MoteRenderer/actions/workflows/codeql.yml) and [Security](https://github.com/lucasjbyoung/MoteRenderer/security). The local compile measures buildability only.

`python3 tests/licensing.py`, `make check-guide` and `make -j6 test` passed, including CLI and MCP replay. Inspected both PNGs and read the EXRs. At 320 × 200, 64 spp and seed 42 the sphere control had CPU/Metal linear RGB relative L2 of 5.036e−5. At 160 × 120 and 32 spp the room, thin lens and fog errors were 1.04e−6, 3.0e−7 and 4.0e−7. Room integration and readback took 1161.17 ms on CPU and 21.90 ms on Metal. No renderer or tolerance changes.

### First code scanning pass

The first [hosted checks](https://github.com/lucasjbyoung/MoteRenderer/actions/runs/52416099299) reported one Python pattern in the guide builder and six C++ arithmetic conversions. The guide parses repository metadata. Its old expression was never used to sanitise arbitrary HTML. The replacement accepts one plain-text comment with the expected field count. `python3 tests/guide_metadata.py` tests both valid forms and six malformed inputs. With identical captures, both builders produced byte-identical PDFs and guide JSON, including all image hashes. One local USD animation capture postdated the published guide, so the checked PDF and matching Preview 34 assets were retained. The guide tool digest changed.

Texture offset and fog grid counts now multiply in `size_t`. Limits of 999 tiles, 15 levels and 64 cells per axis already bounded these products. The EXR comparison squares double values for its linear L2 calculation. The environment sampler computes the solid angle density in double precision before rounding to the stored float. For the first cell of a 3 × 1 sky with grey values 5, 1 and 1, the old result was 0.1705231518. The new result is 0.1705231369, equal to the stored probability divided by 4π/3 and rounded once. The independent check in `tests/environment.cpp` retains the original normalisation, lookup and furnace tests.

`make -j5 test-record` passed all ten OpenUSD comparisons with relative linear L2 from 0.00019837 to 0.00021261, retaining the 0.01 limit. `make test-viewer` exercised Studio, Swarm, Beads, Reeds, Enamel and Relief. Metal published 78 colour frames at 32 spp across those runs. Verified the three forms in the live issue chooser, opened the bug form without submitting, and kept GitHub’s built-in private reporting link to avoid a duplicate.

After the arithmetic and guide changes, `make -j6 test`, `python3 tests/licensing.py`, `actionlint` and `make -j4 WITH_ALEMBIC=1 WITH_FINDER=1 app-usd check-release-guide` passed. A fresh `make -j3 HAVE_EXR=no build/app/Mote build/app/Inspect build/environment-test check-guide` without the layered SDK took 50.56 s. The sky test passed in both builds. Rechecked both PNGs and EXRs. The four linear errors above were unchanged at the displayed precision. Room integration and readback took 1148.16 ms CPU and 24.80 ms Metal while other work was running. These timings are regression observations only.

GitHub exposes standard secret scanning and push protection here. Additional non-provider patterns remained disabled after an API request and were absent from the repository settings page. Retain an independent redacted scan of the published branch before release. The workflow now includes a fourth job for the GitHub Actions files themselves.

The first hosted Swift build spent more than five minutes on native dependencies before reaching Swift. Moved that job to `make scan-swift`. In a clean tree it produced arm64 object files for both Swift targets in 19.78 s locally without fetching ufbx. Check the Swift analysis on the latest commit. This compile omits optional update code and does not replace the linked application checks above.

The [first object-only run](https://github.com/lucasjbyoung/MoteRenderer/actions/runs/52417779645) cleared the seven earlier alerts. C/C++, Python and Actions analyses succeeded. Swift compilation succeeded but CodeQL reported no extracted code. The next attempt uses per-file Swift objects in one batch per target, absolute input paths and the original bridging header without a precompiled copy. `make scan-swift` produced all 23 app and four extension objects in 20.98 s on the local Mac. The [next hosted run](https://github.com/lucasjbyoung/MoteRenderer/actions/runs/52419471332) completed all four analyses successfully at `c72eacb`. GitHub reported zero open code scanning alerts after that run.

## Gallery guide checks

On 29 December 2026 the 46-page guide uses all three original [large Metal renders](#window-and-large-frames). The source PNGs and the Sunbreak window matched the reviewed copies pixel for pixel. The PDF embeds JPEGs and the site uses WebP. These are display copies. The original linear buffers remain the basis for comparisons.

On the M5 Max, `python3 bench/gallery.py` repeated the 320 × 180, 32 spp, seed 42 Stable colour and geometry buffers exactly. Median times were 315.34 ms for Sunbreak, 277.74 ms for Alpenglow and 205.59 ms for Drift. The [isolated guide run](MAC.md#guide-maintenance) reached the first forest drawable in 201.80 ms. The 1024 × 576 Fast 256 spp window renders took 2,314.62, 951.66 and 802.59 ms respectively. All three 64 spp Stable films matched the CLI and MCP. Peak child RSS was 735.8 MiB including the extra controls. Changing the forest colour or density preserved geometry and changed the linear film. The 160 × 160 lake region at 2× and 512 spp left the full film intact.

The gallery run exercised selection, view history, saving an isolated preset, progress and output timing. `make scan-swift`, `make -j4 WITH_ALEMBIC=1 WITH_FINDER=1 app-usd check-release-guide`, the licensing check and actionlint passed. Poppler rendered every page. PyMuPDF verified page titles, bookmark count, bounds and chapter links. The website importer checked 33 digests. All 28 site tests passed. In Chrome the guide fit at 1470 and 375 pixels. Slash focused search, “mainsail” found the selection chapter, Enter jumped there and Escape restored all 44 topics. The phone contents list opened and returned to the first chapter.

## USDZ export

Preview 35 adds [packaged delivery](USD.md#usdz-export) through the optional USD helper, the native sheet and MCP. The app reads back the default pose of a shot. Keep the .mote master to retain an editable timeline. These tests ran on an M5 Max, macOS 27.4, Xcode 27.3, Apple Clang 21, Swift 6.4.4, Python 3.13.12 and OpenUSD 26.05.

### Moving the file

`python3 bench/usdz.py` alternated six fresh processes each for USDC with three PNGs and the same stage as USDZ. Each export includes verification. The second through sixth times below are medians. The signed row uses the extracted private application’s helper with `--reader`. Other regression jobs were running. The timings describe the cost of these small examples and cannot establish a speed advantage.

| Build | USDC first / median ms | USDZ first / median ms | USDZ peak RSS MiB |
| --- | ---: | ---: | ---: |
| Development | 299.47 / 344.57 | 321.65 / 334.26 | 64.5 |
| Portable | 355.88 / 290.62 | 330.96 / 295.97 | 57.5 |
| Signed | 232.42 / 240.83 | 239.91 / 239.60 | 57.6 |

Print produced a 5,056-byte package. After moving the package alone and removing all inputs, the binary snapshots, 160 × 120 Metal RGBA and geometry at 8 spp and seed 42 matched loose USDC plus the same converted PNGs exactly. The original float textures do change. Against the editable Print master at 32 spp the loose PNG conversion measured 0.000496 relative linear RGB L2 and preserved the geometry. The independent Mosaic package still matched its loose input. CPU and Metal RGB differed by 4.43e−6 relative L2 with zero ID mismatches.

### Interchange and playback

- `python3 tests/usd_export.py --blender` checked edited cameras, shared placements, mirrored transforms, PNG approval and relocation. The static suite also checks a material track alongside three maps. Python’s ZIP reader compared USDC and PNG payloads, offsets, storage and CRCs. A 511-map scene reached 512 members. A 512th map blocked preflight and delivery even with loss approval. MCP recovered all pages of the large package, and rejected an invalid file index. The complete 128 MiB output limit is checked on disk. The tests do not approach it with authored layers.
- `python3 tests/usd_animation.py --blender` checked sparse keys, fractional timing, a frozen MCP revision and failed midpoint replay. Blender 5.3.1 returned the same poses for all three encodings. Worst world coordinate differences from the native evaluation were 3.02e−7 m for Motion and 7.63e−8 m for Pennant.
- The [viewer SDK run](USD.md#animated-scene-export) compared 20 poses across four shots with `bench/usd_animation.py`. All three encodings matched one another. Worst relative linear RGB L2 against the native poses was 1.16e−7. Pennant retained up to ten shared-edge primitive ownership changes. The `--limit` run wrote 65,536 keys in 0.857 s to a 1,639,253-byte USDZ. The largest matrix error was 3.37e−14.
- `make -j5 test`, `make test-cli-usd`, `make -j5 test-record`, `make test-viewer`, `make test-blender`, `python3 tests/licensing.py` and `make -j5 WITH_ALEMBIC=1 WITH_FINDER=1 app-usd check-release-guide` passed. Both root PNGs and half EXRs were checked. The `--usd-export` window test verified that changing formats resets approval, the package contains all three maps and the unsaved edit survives. The test supplies a destination directly. A background launch twice missed the Edit menu key window. The isolated `python3 tests/mac_app.py --foreground` run passed the same native undo, redo, film and MCP comparisons.
- Poppler and PyMuPDF checked all 46 guide pages and links. Reviewed the six changed pages against the gallery edition. The separate site passed 29 tests. The offline guide includes the Print package sheet and the current Finder badge.

### Private Preview 35

The arm64 app targets macOS 15.0. The extracted app passed signature and notarisation checks on 27.4. The minimum OS remains untested. The portable build uses the standalone USD reader, Alembic and Finder inspection. It omits OpenEXR, layered OpenPBR and the updater. The isolated Blender adapter retains its separate licence. No public download or update feed was published.

The extracted helper passed the relocated reader, static and animated export suites with Blender playback. Independent USDZ packages reopened on the same Mac. For the [local manual check](MAC.md#usd-export-check), use Print and Motion. Confirm the single file, PNG warning, reopening from a new location and the playhead after saving a full shot. The verified archive stayed local. No second-machine measurements were taken.

The extracted window also lost focus during the first two Edit menu runs. Opening its Window menu in the foreground run allowed native validation to proceed. The unedited Reeds orbit, Undo, Redo and exact 256 spp replay passed. Keep GUI checks separate from other active applications.

### Preview 35 feedback

The tester reported that the Preview 35 checks worked. No separate timing or additional host coverage was reported.

## Animation queue

29 December 2026 on Apple M5 Max, macOS 27.4, Apple clang 21.0.0, Swift 6.4.4 and Python 3.13.12. [Queue controls](INTERFACES.md#animation-queue) apply to a single pinned shot. They leave the transport, random dimensions, raw output and scene format unchanged.

### Estimates and recovery

Run `python3 bench/queue.py` after generating the gallery. Drift, frames 1–37 step 3, 40,000 particles, 320 × 180, Metal Stable, 64 spp, seed 42, all outputs. Times are wall milliseconds. Both development runs overlapped local compilation, so use these as smoke measurements. The clean build omits the optional layered material and OpenEXR SDKs.

| Measurement | Development 1 | Development 2 | Clean build |
| --- | ---: | ---: | ---: |
| 13 frames including process startup | 2797.93 | 2157.67 | 2205.89 |
| After 2 new frames, estimate / observed time left | 924.48 / 1005.28 | 886.68 / 839.38 | 925.60 / 859.14 |
| After 6 | 589.97 / 667.61 | 542.40 / 532.31 | 534.66 / 561.24 |
| After 10 | 293.19 / 288.80 | 223.36 / 234.05 | 237.93 / 254.12 |
| Verify 12 frames and restore frame 22 | 654.79 | 503.70 | 441.66 |
| Verify and encode page 1, 12 pictures | 186.15 | 156.03 | 118.74 |
| Verify and encode page 2, one picture | 64.31 | 53.31 | 35.80 |

The first estimator included cold setup. It predicted 22,965 ms after one success with 1,558 ms left. The [revised estimator](DESIGN.md#animation-queue) ignores this first sample, waits for two new successes and keeps up to five recent times. The observed remainder ends at the last publish event. Variable geometry, shading, failures and I/O can change it substantially. The initial estimate and retry timings describe this fixture only.

Moved frame 22 aside and resumed. Each run took one attempt. Frame 37 retained its file timestamp. Both the restored linear RGBA and PNG matched the original and an independently rendered still byte for byte. The contact sheets measured 1,639,568 and 143,086 bytes. Review reads the files again, so a large pass set or slow drive will cost more.

At the larger manual check settings, the clean CLI ran the same 13 frames in 22.75 s and wrote 137,935,211 bytes while Swift compilation was running. Use `build/mote-render sequence build/app/examples/Drift.mote --step 3 --start 1 --end 37 --output build/drift-queue --backend metal --spp 256 --width 1024 --height 576 --seed 42 --format all` with a new output folder. After two successes, the estimate was 18.97 s against 19.15 s remaining. At six and ten completions the pairs were 12.41 / 12.00 s and 5.14 / 5.21 s. This uses default hit ordering and includes process startup in the total.

### Queue regression checks

- `python3 tests/interfaces.py --queue` passed with and without layered materials. The full interface run initially found two tests using the same output path. Queue fixtures now have their own directory. A zero focus distance with a nonzero aperture fails at frame 2. Two retries and continuation take five attempts across three frames. Frames 1 and 3 survive. A second run verifies both and only attempts frame 2. Persistent failures stop at one by default and at 32 with continuation.
- Checked invalid policy and page values, cancellation, pinned revisions, complete verification before writes, a symlink at the missing frame, changed settings, corrupt content, paused and last pages, and CLI versus MCP PNG bytes. A CPU Motion run at 4 spp, frames 1–3, yielded byte-identical contact sheets from raw-only and image-only folders.
- The Drift window test pauses after warmup, resumes with verified frames and opens both pages. Stable 1024 × 576 gallery images at 64 spp retained exact app, CLI and MCP linear RGBA and geometry for Sunbreak, Alpenglow and Drift. A contact sheet is an sRGB review image. The per-frame linear data remains authoritative. Arbitrary output names, movie encoding, multiple queued shots and recovery within a frame remain open.

### Private Preview 36

- `make -j5 test`, `make test-cli-usd`, `make scan-swift`, `python3 tests/licensing.py` and `make -j5 WITH_ALEMBIC=1 WITH_FINDER=1 app-usd check-release-guide` passed. Inspected the sphere and room PNGs and checked their RGB half EXRs. The sphere peak was 3.48438 and the room peak was 10. The baseline build targeted arm64 macOS 15.0 and used the cached FBX, portable OpenUSD and Alembic dependencies. It excludes OpenEXR, layered OpenPBR and automatic updates. Runtime testing was on 27.4 only.
- The background `make test-app` launch timed out waiting for the Edit menu. The first foreground replay saw a missing USD film because the development bundle was rebuilt with the USD reader between rendering and comparison. Keep the bundle fixed until the whole test finishes. The complete `python3 tests/mac_app.py --foreground` run with USD passed after giving the test window focus through its Window menu. The unedited Reeds orbit, native Undo and Redo and exact 256 spp replay passed. The isolated private build also passed the full window suite against its own baseline CLI.
- In a manual run of the first signed candidate, opened Motion with focus keys 5, 0, 5 and pupil radius 0.1. At 160 × 120 and 32 spp, Metal completed frames 1 and 3 with one retry and continuation enabled. **Retry Missing Frames** reported two reused frames. The **Save PNG** panel wrote a page identical to a separate CLI review with **Not rendered** at frame 2. **Back** initially hid the lens error. Kept frame and review errors separate and added a Drift regression for return, failure details and a second retry. The [window test](MAC.md#animation-queue-check) now requires these checks.
- Reviewed the 48-page PDF, including both new Drift captures. All 46 topics, bookmarks, bounds and links passed. Both MCP bundles passed their launch checks. The [searchable edition](https://moterenderer.com/guide/#frame-queue) passed 31 site tests. Checked production search at desktop and 390 pixel widths and verified the HTML and 35 assets on both hostnames, including the PDF.
- Rebuilt the app after the error display fix. Both `make scan-swift` and `make -j5 WITH_ALEMBIC=1 WITH_FINDER=1 app-usd check-release-guide` passed again. The standard gallery and `MOTE_GUIDE_GALLERY=1 python3 tests/mac_app.py --gallery` passed with the additional failure test. Verified the signed portable reader and export helper with `tests/portable_usd.py` and `tests/usd_export.py`. Apple accepted the revised private build. Verified the extracted app with Gatekeeper, the stapled ticket and the bundled PDF. Repeated the Finder action, PLY and STL handoff, inspection, gallery including failure recovery, and USD export window checks on the final ZIP. The complete foreground suite preceded the display fix. The final window runs targeted the affected queue and adjacent integration checks.

**Desktop confirmation.** The owner confirmed all four Preview 36 [Drift checks](MAC.md#animation-queue-check), including pause, partial review, reuse and saving the contact sheet. No additional timings were reported.

## Image sequence export

29 December 2026 on Apple M5 Max, macOS 27.4, Apple clang 21.0.0, Swift 6.4.4 and Python 3.13.12. [CLI and agent controls](INTERFACES.md#image-sequence-export) · [desktop procedure](MAC.md#image-sequence-check).

Run `python3 bench/image_sequence.py` after generating the gallery. Repeat with `--cli` pointing to the clean build targeting macOS 15 without OpenEXR or the layered SDK. Drift, 40,000 particles, frames 1–37 step 3, Metal Stable, 320 × 180, 64 spp, seed 42, all outputs. Each row is one pass over 13 frames. Times in ms, internal / process wall. Verification is included on every export. Plan and render report only wall time.

| Operation | Development | Clean build | Output bytes |
| --- | ---: | ---: | ---: |
| Render originals | 1118.61 | 1507.24 | — |
| Preview names | 36.49 | 23.37 | — |
| Copy PNG | 29.90 / 47.04 | 22.04 / 30.29 | 1,796,055 |
| Linear float TIFF | 62.06 / 77.21 | 45.47 / 55.07 | 8,996,338 |
| Copy EXR | 31.42 / 47.03 | No source EXR | 4,348,773 |
| Copy raw RGBA | 47.69 / 65.21 | 35.14 / 46.87 | 11,980,800 |

These are local filesystem samples under concurrent test load. The development range also checks EXRs on every pass. File copies may benefit from volume cloning. The times cannot predict delivery to network storage. Both runs interrupted a TIFF export after file creation, checked that staging and destination were absent and repeated the original plan successfully.

- `python3 tests/interfaces.py --queue` and `python3 tests/interfaces.py --image-sequence` passed in both builds. Motion at 160 × 120, CPU, 4 spp, frames −2, 1, 4 at 24000/1001 fps. The independent strip decoder compared every RGB float with the stored film, including values above one. All three copied formats retained the original bytes when available. Moved folders, invalid names, nested targets, links, existing output, missing frames and changed content were exercised. A clean CLI also copied the existing EXRs from a 13-frame Preview 36 folder without an EXR encoder.
- An independent MCP job matched the CLI film after paging the TIFF. A 101-frame, 8 × 8 CPU range returned a bounded report and file 100 matched the original raw bytes of frame 101. Plans and failed exports consumed no file handles. Session exports share the existing data budget.
- The Mac sheet verifies the range before enabling export and rechecks it during delivery. The Drift window replay checked the last PNG against frame 37, refused a collision without replacing the receipt and wrote linear TIFF with the original numbers. It also checked pause, reuse, both review pages and a preserved frame error. Development gallery Stable colour and geometry were identical across app, CLI and MCP.
- The system EXR writer changed a linear probe value of 10 in an exploratory test. EXR delivery therefore copies existing files only. TIFF requires raw film and contains RGB, without alpha, auxiliary passes or a display adjustment. No movie encoding or change to host output ownership. Integrity checks do not authenticate an untrusted folder. A hard process kill may leave a hidden staging directory.

### Private Preview 37

- `make scan-swift`, `python3 tests/licensing.py` and `make -j5 WITH_ALEMBIC=1 WITH_FINDER=1 app-usd check-release-guide` passed. The first foreground test lost the timing popover after it appeared. A second `python3 tests/mac_app.py --foreground` passed the full window and CLI/MCP comparisons, including USD. Activated the test window via its Window menu for the native Edit checks.
- Ran `python3 bench/gallery.py`. Stable 320 × 180, 32 spp, seed 42, Metal median render times were 601.48 ms for Sunbreak, 544.42 ms for Alpenglow and 438.71 ms for Drift, with exact repeated colour and geometry. Under concurrent load `python3 bench/queue.py` restored frame 22 without changing the 12 verified files. Raw RGBA and PNG matched.
- Captured the real queue, contact sheet and export dialog with `MOTE_CAPTURE=1 python3 tests/mac_app.py --gallery` and refreshed the numbered Inspect capture. Reviewed the 49-page PDF. All 47 chapters, bookmarks, contents destinations, online links and text bounds passed. The website passed 32 tests. Live Chrome searches for `mote_export_sequence` at 1470 px and `Drift.{frame}` at 390 px each returned only the intended chapter without horizontal overflow. The HTML, 33 screenshots, two large renders and PDF matched the deployed bytes on both domains after retrying an interrupted download.
- Private arm64 build targeting macOS 15, 33 relocated OpenUSD libraries, Alembic and Finder. No layered SDK, EXR writer or updater. Developer ID signature verified. Apple accepted the private app in 55.04 s with zero reported issues. Stapling, ZIP extraction, Gatekeeper, PDF identity, the Finder action, sandbox handoff and inspection, full gallery replay and USD window checks passed. The deployment target was inspected, without a runtime test on macOS 15.
- Used the extracted app’s **File → Export → Image Sequence** with a copy of a Preview 36 Motion range, 160 × 120, 13 frames, step 3, while Sunbreak remained open. The native folder panel offered a new sibling. The sheet and persistent status button both showed 32.44 ms. All 13 PNGs numbered 1001–1013 matched their sources, as did all 13 copied EXRs from the portable CLI. The range directory still matched its original recursively.
- `make -j5 test` passed. Inspected both control PNGs and verified RGB half channels with `exrheader`. Peak sphere and room values were 3.48438 and 10. The separate `make test-app` replay passed without the optional USD reader. The test window needed activation for Edit in both runs. Restored the development bundle with `make -j5 WITH_ALEMBIC=1 WITH_FINDER=1 app-usd check-release-guide`. The extracted portable reader passed `tests/portable_usd.py` and `tests/usd_export.py`, including moved assets, reimport and paged retrieval.
- `make test-cli-usd` passed, including the animated export (102,692 bytes over three MCP pages), edited lighting, camera clipping, OpenPBR networks, vector displacement, MaterialX resources and packed channel orientation. These are standalone tests. No new DCC integration is implied.

## Direct animation export

29 December 2026 · Preview 38 · Apple M5 Max, arm64 macOS 27.4, Apple clang 21.0.0, Swift 6.4.4, Python 3.13.12. [Desktop check](MAC.md#image-sequence-check) · [formats and automation](INTERFACES.md#image-sequence-export).

Preview 37 asked for a completed folder when the artist expected to export the open animation. The File menu now starts with the shot. Only **From Saved Range** requests earlier frames. Direct export uses the serial render queue. It keeps the current playhead, consumes each frame inside a temporary folder and publishes the images together. Use **Render Range** to retain work across interruptions.

- Ran `MOTE_GUIDE_GALLERY=1 python3 tests/mac_app.py --gallery` on the development bundle. Drift, 40,000 particles, Metal Stable, 320 × 180, 64 spp, seed 42. The sheet opened at frames 1–48 before any range existed. Frames 1–37 step 3 rendered and exported to 13 PNGs numbered 1001–1013 in 962.68 ms. Each file matched the corresponding PNG from a separate resumable range byte for byte. Gallery colour and geometry matched the CLI and MCP.
- Rejected frame 49 and step zero. Cancelled after the first completed image, retried, refused to replace the destination and opened a single 32-bit linear TIFF. An invalid lens on frame 2 retained its diagnostic. Neither failure nor cancellation published a partial folder. The existing saved-range, contact sheet and recovery checks still passed.
- Ran `python3 bench/image_sequence.py` on development and clean macOS 15 target builds. Copying 13 existing PNGs took 20.99 and 21.69 ms internally, respectively. TIFF conversion took 38.94 and 41.25 ms. Both passed interrupted TIFF cleanup and retry. These local single runs exclude rendering for saved frames. The desktop timings above include rendering.
- `make -j5 test`, `make scan-swift`, `make -j5 WITH_ALEMBIC=1 WITH_FINDER=1 app-usd check-release-guide` and the clean build’s `python3 tests/interfaces.py --queue` passed. Inspected the sphere and room PNGs and checked half RGB EXR channels with `exrheader`. Respective linear peaks were 3.48438 and 10.
- Updated the Image Sequence and Finder screenshots. Reviewed the new pages in the 49-page PDF and checked 47 chapters, bookmarks, destinations, text bounds and links. The website passed 32 tests. Production HTML, 33 screenshots, two renders and the PDF matched the guide build on both domains. Searching for “From Saved Range” found only the intended chapter.
- `python3 bench/gallery.py` under concurrent test load, Metal Stable at 320 × 180, 32 spp, seed 42. Three-run medians were 356.59 ms for Sunbreak, 245.30 ms for Alpenglow and 139.94 ms for Drift. Repeat colour and geometry matched exactly.

### Private Preview 38

- Built arm64 for macOS 15 with the portable OpenUSD reader, Alembic and Finder. Verified the Developer ID signature. Apple accepted the app in 46.15 s with zero reported issues. The ticket, extracted ZIP, Gatekeeper assessment and bundled PDF passed verification. Ran `tests/portable_usd.py` on the extracted app and `tests/usd_export.py` on the signed helper. The minimum OS is a build target, tested here on macOS 27.4.
- This private build can reuse existing EXRs. New EXR encoding, layered OpenPBR and automatic updates are absent. Direct export writes beauty images only. CLI and MCP continue to use separate render and export operations. Cancelling a direct export drops its staged frames. A hard process kill can leave a hidden temporary folder.
- `make test-app` passed including Edit menu history, CLI and MCP comparisons. Activated the development test window through its Window menu for the native shortcuts. Restored the development bundle with the optional readers and rechecked the guide. On the extracted private app, `swift tests/finder_action.swift`, `BLENDER=/unavailable python3 tests/finder_handoff.py` and the `tests/mac_app.py` inspection, gallery and USD export checks passed. The same 13-image direct export took 506.06 ms in this run, with all 13 PNGs matching the resumable render. Timings vary with system load.
- Used the extracted app’s native controls. With Sunbreak open, **File → Export → Image Sequence** explained that the scene was still. On Drift, both the toolbar and File menu opened frames 1–48 step 1 directly. **From Saved Range** recognised all 13 images from a Preview 36 Motion range at 160 × 120. **Back** restored Drift. Set the last frame to 2 and used the macOS save panel to name a new folder. Metal, 1024 × 576, 256 spp took 4.20 s including export. Verified two distinct PNGs, no metadata or subfolders and the unchanged playhead at frame 24. The same elapsed time remained in the status bar after **Done**.

**Desktop confirmation.** The owner reported that the Preview 38 direct image sequence test passed. No additional timings were supplied.

## Movie export

29 December 2026 · Preview 39 · Apple M5 Max · arm64 macOS 27.4 · Apple clang 21.0.0 · Swift 6.4.4 · Python 3.13.12 · FFmpeg and ffprobe 9.1. [Commands and controls](INTERFACES.md#movie-export) · [desktop check](MAC.md#movie-check) · [timing rules](SHOTS.md#movie-export-acceptance-plan).

`python3 tests/interfaces.py --movie` passed on the development build and a clean macOS 15 target without the layered SDK or EXR. The independent parser reads the sample descriptions, time scale, sample sizes and actual time-to-sample entries from MP4 and MOV. Motion, CPU, 160 × 120, 4 spp, 24000/1001 fps. Frames −2, 1 and 4 end at 7007/24000 seconds for timeline and 3003/24000 seconds for consecutive playback. Ending at frame 5 holds the last image for two ticks on the timeline. Tested all three codecs and both timing modes, including one raw frame. A 25 fps override changed the file timing. Partial jobs, edited and missing files, odd width, invalid controls, duplicate arguments, output inside the range and existing files were rejected. MCP resumed a partial raw job, encoded twice at 30000/1001 fps and read both movies in 48 KiB pages. Discovery, defaults and invalid edits are exercised through the shared registry.

Run `python3 bench/movie.py` and repeat with `--cli` pointing to the clean build. Drift, 40,000 particles, 320 × 180, Metal Stable, 64 spp, seed 42, frames 1–37 step 3 at 24 fps. Single local runs including source verification, encoding and publication, excluding rendering. Errors are over decoded RGB against 13 source PNGs, in 8-bit display levels. The two builds had the same measured errors and file lengths. Wall time varies with codec startup and concurrent tests.

| Codec | Timing | Development ms | Clean ms | Bytes | Mean absolute | RMS | Peak |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| H.264 | Timeline | 201.06 | 162.09 | 392,569 | 11.602 | 19.584 | 214 |
| H.264 | Consecutive | 186.59 | 149.36 | 274,425 | 13.892 | 22.690 | 214 |
| ProRes 422 | Timeline | 259.58 | 236.77 | 1,510,203 | 6.596 | 11.704 | 101 |
| ProRes 422 | Consecutive | 237.64 | 235.21 | 1,510,195 | 6.596 | 11.704 | 101 |
| ProRes 4444 | Timeline | 231.81 | 257.17 | 2,970,547 | 0.009 | 0.094 | 1 |
| ProRes 4444 | Consecutive | 243.08 | 231.05 | 2,970,539 | 0.009 | 0.094 | 1 |

- Independent ffprobe checks verified every packet timestamp, including the final duration, and confirmed a single stream tagged with sRGB transfer and Rec. 709 primaries and matrix. Each decoded Drift frame matched its own reference more closely than any other. On a separate asymmetric 256 × 192 chart, saturated patches, greys and highlights had maximum centre errors of 2, 3 and 0 for H.264, ProRes 422 and ProRes 4444 respectively. Fine coloured particles expose larger errors in the two chroma-subsampled formats. Prefer 4444 when preserving detail matters. These are opaque display previews. Keep the original linear film for finishing.
- Terminated H.264 during writing, verified cleanup and encoded the 160-frame chart again. Peak process RSS for this retry was 49.0 MiB in development and 48.4 MiB in the clean build. The writer streams one source image at a time with retained frame digests. The app stores temporary rendered frames on disk while its sheet is open. Timings and memory are local observations. A forced kill can leave temporary files.
- `MOTE_CAPTURE=Movie python3 tests/mac_app.py --gallery` drove the File menu action. Direct Drift ProRes 4444 including render took 1315.77 ms. Changing to consecutive H.264 at 24000/1001 fps reused the rendered images in 75.21 ms. Repeated with `MOTE_GUIDE_GALLERY=1 MOTE_CAPTURE=1` at 818.67 and 57.73 ms. Tested cancellation during rendering, invalid range and playback, collision refusal, playhead, range invalidation and saved ProRes 422 from the completed queue. The earlier 13 PNG comparison remains byte exact.
- `python3 bench/queue.py` restored frame 22 in 285.59 ms with 12 verified neighbours, exact PNG and linear RGBA. `python3 bench/image_sequence.py` passed interrupted TIFF cleanup on both builds. `python3 bench/gallery.py` at 320 × 180, 32 spp, seed 42, Metal Stable gave medians of 190.54, 247.63 and 143.75 ms for Sunbreak, Alpenglow and Drift respectively with exact repeat colour and geometry.

### Private Preview 39

- Built the standalone arm64 app targeting macOS 15 with 33 relocated OpenUSD libraries, Alembic and Finder. No optional layered SDK, EXR encoder or updater. Used the current macOS 27.4 desktop for execution. Apple accepted the Developer ID signed app in 54.60 seconds with zero reported issues. Verified the stapled ticket, ZIP, extracted signature, Gatekeeper and byte-identical PDF. The signed USD helper passed `tests/usd_export.py`. The extracted app passed `tests/portable_usd.py`, `tests/finder_action.swift`, `tests/finder_handoff.py` with Blender unavailable and `tests/mac_app.py` with `--inspect`, `--gallery` and `--usd-export` separately. Its direct 13-frame ProRes 4444 movie took 1289.55 ms and the cached H.264 re-encode took 67.60 ms.
- Ran a longer independent test on the clean CLI. Drift at 1024 × 576, Metal Stable, 256 spp, seed 42, all 48 frames, step 1, 24 fps. Using the same completed PNG range, the 2.000 s H.264 High MP4 took 745.57 ms to encode and occupied 2,783,033 bytes. ProRes 4444 MOV took 838.06 ms and occupied 29,647,867 bytes. Decoded every frame with FFmpeg, compared against every original RGB byte and inspected the first, middle and last frames. Mean absolute error, RMS and peak were 11.051, 19.518 and 243 for H.264 and 2.120, 3.016 and 34 for ProRes 4444. The one-level peak in the small test does not generalise to larger frames. Neither format is a lossless substitute for linear output.
- `make -j5 test`, `make scan-swift`, `make test-cli-usd`, `make test-app` and `make -j5 WITH_ALEMBIC=1 WITH_FINDER=1 app-usd check-release-guide` passed. Inspected both control PNGs and their RGB half channels with `exrheader`. Peak sphere and room values were 3.48438 and 10. Renamed the otherwise unused material opcode enum tag to avoid an SDK type collision. The enumerators, shared layout and transport instructions are unchanged.
- Rebuilt the 50-page PDF and checked all 48 chapter destinations, bookmarks, text bounds and online links. Reviewed the new Movie and updated queue captures. All 33 website tests passed. A search for `mote_export_movie` at 1280 px and “ProRes 4444” at 390 px each returned only the movie chapter with no horizontal overflow. Compared the deployed HTML, 34 illustrations, two large renders and PDF on both domains. After a stale image and slow single PDF downloads, all 76 comparisons passed with the PDF checked in 1 MiB ranges.
- The full upstream USD app replay (`python3 tests/mac_app.py`) passed, including the raw app and MCP comparisons. Repeated `python3 tests/interfaces.py --movie` on both builds with all three codecs exercised through MCP.
- Opened the signed app on Drift at frame 24 and used **File → Export → Movie** and the native Save panel. Frames 1–7 step 3, 1024 × 576, Metal, 256 spp, H.264, Preserve timeline at 24 fps took 6.79 s including rendering. FFmpeg decoded all three images. The `ffprobe` packet starts were 0, 3 and 6 with durations of 3, 3 and 1 in units of 1/24 s. The displayed 0.292 s matched. Switching to Consecutive showed 0.125 s and enabled export from cache. Closing kept frame 24 and the timed Finder link.

## Blender animation output

29 December 2026. The user confirmed all four Preview 39 movie checks. This milestone updates the source adapter, tests and guide. No new standalone app version. Apple M5 Max 128 GiB, arm64 macOS 27.4 (26D5036l), Xcode 27.3 (27C47), Apple Clang 21, Python 3.13.12, OpenEXR 3.5.5, Blender 5.3.1 (6dba84d904e6). All Blender runs used separate offline factory processes, original scenes and ignored output directories. [Setup and controls](INTERFACES.md#blender-animation-output).

### Stepped output and cancellation

Run `make test-blender-animation`, included in `make -j5 test-blender`. [The fixture](../tests/blender.py) saves a moving object in a 320 × 240 project at 50%, 32 spp, Metal, seed 42, start 3, end 13, step 3, Blender rate 24 / 1.001. [The driver](../tests/blender_animation.py) builds the native reference from one base pose and four explicit X translations of −0.75, −0.25, 0.25 and 0.75 m. This checks frame selection, publication, row order and host output using the same scene conversion and transport code. It cannot establish independent transport accuracy.

- Blender reopened the project with the engine registered and `-a` wrote only frames 3, 6, 9 and 12 to a relative folder with spaces and five padded digits. The three warmed worker times had a median of 6.901 ms after a 74.382 ms first worker. Total process wall 0.930 s including host startup and writing. Verified one Metal device initialisation, three mesh acceleration reuses with rebuilt instances, four distinct films, exact 32-bit linear RGBA and alpha against a paused and resumed native sequence. The independent OpenEXR reader measured zero maximum difference across Combined, depth, three normal components, four identifiers and four sampling statistics on every multilayer frame.
- Explicit batch overrides of destination, step and bounds produced only frames 6 and 12 with three digits and exact RGBA. With Overwrite off and Placeholders on, removing frame 9 and running the same job rendered just frame 9, preserving bytes and modification times of its neighbours. Sent an interrupt to the isolated background host during the second frame at 65,536 spp after sampling started. Only frame 3 survived. No placeholder or worker directory remained. Restart rendered 6, 9 and 12 and all four EXRs matched the reference. This covers Blender's break signal. Manual Escape, hard-kill recovery and detection of damaged host files remain unverified. Only Mote's native queue checks frame contents before reuse.
- Verified AgX versus an explicit Standard output override at +1 stop with dithering disabled, and extension-free filenames. Against an independent sRGB transfer on the doubled linear film, maximum PNG channel error was one level out of 255 on each frame. The saved scene view remained AgX. Blender's H.264 MP4 decoded as four consecutive 160 × 120 frames at 24000/1001 fps, 0.166833 s. Step 3 skips images and does not preserve the original duration in this movie.
- The CLI and MCP `report.blender_output` matched the saved plan. MCP retained the plan after the source moved following server startup. No destination was returned. A client-supplied path failed. The native shot resumed after one frame in MCP and all four colour, geometry and sampling buffers were byte-identical to the CLI. This tests a private animated snapshot separately from the single-pose .blend import.
- `make test-blender-ui` passed four displayed Metal viewport states, including the OpenPBR edit. The final and batch Studio checks matched exactly, with linear RGB relative L2 1.38548e−7 against the independent Studio CLI fixture. `make test-exchange` passed the original host writers, lighting, material, normal and frozen replay cases.

### Meridian output benchmark

- Compared the previous adapter at `6fd9db9` with one worker reused across each job. Same generated Meridian project, Metal, 320 × 192, 16 spp, seed 42, AgX PNG, `-s 1 -e 40 -j 5 -a`, eight images. Two runs before took 6.396 and 6.372 s. Two runs with reuse took 6.057 and 6.015 s. Median worker times after the first frame were 470.809 and 464.344 ms before, 434.515 and 435.030 ms with reuse. Device initialisations fell from eight to one. All decoded PNG bytes matched across the four runs. These measurements include scene serialisation and process overhead. The gain applies to these local jobs.
- `python3 bench/blender_output.py --capture` showed frame 13 of the clock in the 640 × 447 Metal viewport at 128 spp with the named output, count and Render Animation button visible. The saved 640 × 384, 64 spp, 24 fps project rendered 13 unique PNGs in 14.493 s including startup, evaluation and saving. First worker 780.508 ms, warm median 701.809 ms. Frames 1–37 step 3 used one Metal worker, 12 mesh reuses and fresh instance builds. The log showed per-frame sample progress. The check used a separate destination so the original demo is ready to render.
- `python3 bench/meridian.py --animation` exposed a stale assumption in the benchmark about the first JSON field. Reading the result by key restored the pause at 27 and resume to 96. At 320 × 192, 16 spp, native range wall 6.91 s, median render 26.29 ms, p95 50.76 ms, 94 mesh reuses. Frames 1 and 25 matched the Blender EXRs exactly. Relative linear RGB L2 from frame 1 was 0.607244 at 25 and zero at 97. MCP matched resumed colour and geometry on 41.
- `python3 bench/blender_output.py --video` took 110.959 s for Blender to render and encode all 96 frames, 640 × 384, 64 spp, seed 42. The first worker submission took 781.195 ms, the warm median was 765.251 ms, and 95 frames reused mesh acceleration. This run overlapped other tests. FFprobe decoded one silent H.264 stream, 24 fps, 4.000 s, 1,912,525 bytes. Ran the added `compare_playback` check on this clip. FFmpeg decoded 96 distinct images. Each of 13 stepped PNGs matched its own frame more closely than the adjacent frames. Mean absolute difference 4.012 display levels out of 255. Inspected four quarter-turn poses. The 64 spp study still shows sampling noise, especially on glass and polished metal.
- `make -j5 test` and `make -j5 WITH_ALEMBIC=1 WITH_FINDER=1 app-usd check-release-guide` passed. Reviewed the control PNGs and checked RGB half headers using `exrheader`. Peak linear values were 3.48438 and 10. Verified the development bundle's PDF against the tracked copy, 51 pages, all bookmarks, title bounds, topic destinations and web links. Reviewed the Blender setup and animation pages. The refreshed searchable guide passed all 34 local website tests.

## Shortcuts single frame

29 December 2026 · Preview 40 · Apple M5 Max · arm64 macOS 27.4 (26D5036l) · Xcode 27.3 · Swift 6.4.4 · Python 3.13.12. The user confirmed the preceding [Blender animation](#blender-animation-output) desktop test.

### Preset and queue baseline

- `python3 tests/interfaces.py --presets` and `python3 tests/interfaces.py --queue` passed. Covered all 15 settings, read-only and durable presets, frozen MCP replay, verified gaps, retries, pause, resume and integrity failures.
- `python3 bench/queue.py` on Drift, 320 × 180, Metal Stable, 64 spp, seed 42, frames 1–37 step 3. All 13 frames took 1113.28 ms including setup. With frame 22 removed, resume reused 12 and reconstructed that one in 273.49 ms. The linear RGBA and PNG matched exactly. Contact pages took 76.03 and 25.81 ms.

### App Intent and direct render checks

- `python3 tests/shortcuts.py` launched the actual app in the background with a disposable library. Verified the [action catalogue](../tools/app_intents.py), invoked `RenderMoteFrame.perform()` and repeated the render to capture the raw film before encoding. No gallery window or workspace render. Checked the default, four built-ins, two saved presets, file and memory inputs, a deleted preset, corrupt preset, wrong type, malformed scene, frame on a still and frame 49 on Drift. Cancelling through Progress after a batch prevented delivery.
- Studio is a 160 × 120 still on Metal Draft, 8 spp, seed 42. Drift has 40,000 particles at 24 fps. The Small CPU preset gives 96 × 54, 8 spp, seed 42, raw format at the saved frame 24. Dailies uses 256 × 144, Metal Stable, tent radius 1.1, 64 spp, seed 765 with per-frame scrambling. Frames 22.5 and 31 changed the image. The PNG and linear RGBA agreed byte for byte with separately submitted CLI and MCP jobs in every case.
- Development build, in that order, 32.80, 347.16, 123.26 and 123.21 ms inside the action. The first portable compilation caught a preset parameter initialiser requiring macOS 26. Switched to the provider's default result, rebuilt for macOS 15 and repeated the test with `--bundle`. Both runs used macOS 27.4.

### Private Preview 40

- Built the portable arm64 app with 33 relocated OpenUSD libraries, Alembic, Finder, the updated Blender adapter and the guide. Omits optional layered OpenPBR, new EXR encoding and automatic updates. Checked the metadata, minimum OS and Developer ID signatures. The signed reader passed `tests/portable_usd.py` and `tests/usd_export.py`. Apple accepted the private submission in 52.87 s, with zero reported issues. Verified the staple, ZIP extraction and Gatekeeper assessment.
- Repeated `python3 tests/shortcuts.py --bundle "/path/to/Mote.app"` three times on the extracted build. Medians from entry to the action through PNG delivery, excluding process launch and all downstream Shortcuts actions, follow. The full test process including negative cases and replays took a median 1659.11 ms from launch to exit, excluding the separate CLI and MCP checks. These measurements overlapped other CLI regressions.

| Scene | Preset | Frame | Median | Range |
| --- | --- | ---: | ---: | ---: |
| Studio | Draft | still | 27.05 ms | 26.17–30.42 ms |
| Drift | Small CPU | 24 | 312.35 ms | 308.76–318.28 ms |
| Drift | Dailies | 22.5 | 123.08 ms | 107.65–128.20 ms |
| Drift | Dailies | 31 | 107.01 ms | 97.45–120.38 ms |

- All three processes returned the same bytes per case. Inspected the two Metal particle frames. Peak linear values were 8.844388 and 9.871969 before the display transform.
- `make -j5 test`, `make scan-swift`, `make -j5 test-app`, `make -j5 WITH_ALEMBIC=1 WITH_FINDER=1 app-usd check-release-guide` and `python3 tests/licensing.py` passed. Checked both control PNGs and RGB half channels with `exrheader`. Peak linear values were 3.48438 and 10. The development gallery passed pause, recovery, both review pages, direct PNG and movie delivery and exact stable CLI and MCP replay.
- `make guide` rebuilt the shared 50-topic edition with 35 illustrated tasks and 15 reference pages. Refreshed the Finder inspector, checked all 52 PDF pages with Poppler, verified the text bounds, bookmarks, contents links and web destinations, and compared the embedded PDF. All 35 website tests passed.
- The upstream USD app replay passed with `python3 tests/mac_app.py`. The extracted preview passed Finder activation, handoff, inspection, Print document launch, gallery and USD export checks. Its gallery run reported 478.5 MiB peak child RSS.

### Live Shortcuts checks

- Created one temporary workflow in Apple Shortcuts on the development Mac. Found Render Mote Frame by name. Chose Drift.mote directly in Scene. The four built-ins appeared and Draft was selected by default. At frame 22.5 the editor displayed the rendered particles while Mote retained its completed 256 spp Sunbreak view.
- Switched to Balanced and frame 31. The editor returned Drift-31. With **Save File** set to ask for a folder and overwriting disabled, the resulting 1024 × 576 PNG was 1,195,802 bytes. It matched a separate `build/mote-render render build/app/examples/Drift.mote --time 31 --preset Balanced --aovs none --output build/check31` byte for byte. Balanced used 128 spp, Metal, seed 42. CLI render 724.74 ms, total 811.84 ms.
- Two initial `shortcuts run` checks waited after the action completed. Cancelled both, located the separate system Privacy panel and repeated with **Allow Once**. The cold and warm `--output-type public.png` results exactly matched Save File and the CLI. Verified Quick Look from the Privacy panel. Removed the temporary workflow and checked its identifier was absent.
- Remaining manual coverage includes the standalone Quick Look step (stopped before visually verifying its panel), Select File as an input, replacing a saved preset while the editor is open, Stop in the editor, protected folders and the minimum macOS version. The action delivers a single preview. Persistent range jobs and Siri phrases remain on the roadmap.

## Shortcuts range jobs

29 December 2026 · Preview 41 · Apple M5 Max · arm64 macOS 27.4 (26D5036l) · Xcode 27.3 · Swift 6.4.4 · Python 3.13.12. The user confirmed the Preview 40 desktop workflow. The following measurements use the [packaged actions](INTERFACES.md#shortcuts-range-jobs) with disposable job and preset directories.

### Restart and output verification

- `python3 tests/shortcut_ranges.py` calls the native actions through a background test launch. Drift frames 1 through 23 by 2, 256 × 144, Metal Stable, 64 spp, per-frame seed 765, tent radius 1.1, no auxiliary passes, all formats, one retry and Keep Going. The first launch pauses after a frame, saves a partial sheet, cancels a resume and exits during another resume. Delete the original scene and move the saved preset out of the library before the next launch.
- A separate process holding the job directory lock prevented a second worker. After release, the new process recognised the interrupted job. A substituted range manifest blocked sheet retrieval. A damaged PNG blocked both frame retrieval and rendering. The failed resume left the changed bytes in place. After restoring the original, the worker verified existing frames and finished the shot. It removed both private input copies. Checked missing IDs, linked and read-only destinations, a concurrent start, an out-of-range end, an off-step request, an unpublished frame and resume of a completed job.
- The development run reused two frames and took 729.26 ms from Resume through a completed status. The independent CLI and MCP runs rendered all twelve in 1185.21 and 829.16 ms respectively. The macOS 15 deployment build on this newer OS reused two in 721.42 ms. Its reference runs took 849.06 and 1027.63 ms. Status polling has a 100 ms interval. Times include setup and availability checks and are unsuitable for calculating GPU speedups. All twelve raw RGBA films and PNGs matched between the app, CLI and MCP. The complete contact sheet also matched across all three interfaces in both checks.
- `python3 tests/interfaces.py --queue` passed. In `python3 bench/queue.py`, Drift 1 through 37 by 3, 320 × 180, Metal Stable, 64 spp and seed 42 took 1205.55 ms including setup. After frame six the estimate was 489.38 ms with 490.98 ms actually remaining. Restoring frame 22 with 12 verified neighbours took 376.37 ms. The linear film and PNG matched exactly. Review pages took 108.89 and 35.18 ms.

### Private Preview 41

- The clean arm64 portable build targeted macOS 15.0 with Finder, Alembic and 33 relocated OpenUSD libraries. It omits layered OpenPBR, new EXR encoding and Sparkle. The development build keeps the layered SDKs and OpenEXR. The example renders, app binaries and private signing materials stay outside Git.
- Generated the guide with a fresh numbered Finder capture and the reviewed gallery images. Inspected all 53 pages including the second contents page and automation topic. Checked all 53 bookmarks, topic links, text bounds and both contents link sets. The 51 topics include 35 illustrated tasks. The website importer verified 38 assets and all 36 website tests passed.
- `make test` passed. Inspected the 320 × 200 and 160 × 120 control PNGs and checked the half-float RGB EXR channels with `exrheader`. CPU/Metal relative linear L2 was 0.00000104 for the room, 0.00000030 for the thin lens and 0.00000040 for fog. No change to renderer tolerances, sampling or output formats.
- `make scan-swift`, `make -j5 test-app` and `make -j5 WITH_ALEMBIC=1 WITH_FINDER=1 app-usd check-release-guide` passed. Rechecked the single-frame action, Finder metadata, inspection and sandbox handoff. The gallery test compared Sunbreak, Alpenglow and Drift with CLI and MCP. Private Developer ID signing, portable USD relocation, USD export, Apple notarisation (39.57 s, zero issues), stapling, extraction, Gatekeeper and the embedded guide comparison passed.
- Ran `python3 tests/shortcut_ranges.py --bundle "/path/to/Mote.app"` three times on the extracted preview. All three runs reused two frames and finished the other ten, with exact CLI and MCP raw films, PNGs and sheets. Resume through completed status took 616.56, 621.26 and 625.14 ms. Median independent full twelve-frame CLI and MCP runs were 724.07 and 758.50 ms. The single-frame CPU and Metal test passed separately.
- The private ZIP is 67,864,486 bytes, SHA-256 `eb258973ca64acc8db9fd07fabdbbdfde4b1567629b5cf945b457a676c9cf8fe`. Local delivery only. No public app release.

### Apple Shortcuts editor

- Used a separate temporary shortcut on this Mac. All seven Mote actions were discoverable. Selected the supplied Drift.mote and a new local destination through the file and folder pickers. Start Mote Range with Draft, 1 through 7 by 2, fed Get Mote Render Status with a 20 second wait, then Get Mote Contact Sheet. Both job variables connected automatically. The result in the editor displayed all four frames.
- The job chooser showed the scene, 1–7, a short ID, complete, 4 of 4 and Draft. Get Mote Render Frame returned frame 5 and Reveal Mote Render selected the correct folder in Finder. Compared all four raw films, PNGs and geometry buffers to an independent `build/mote-render sequence Drift.mote --preset Draft --start 1 --end 7 --step 2 --output reference`. Exact on this machine even with Fast hit order. The stricter regression uses Stable. Removed the temporary workflow and isolated its record after testing.
- The signed extracted build passed Finder inspection, handoff, Print, gallery and USD export window checks. The native app with the upstream USD helper also passed the full window and film replay suite.

### Limits

Only one range per app process. Keep the original build, system, device, access and output files for resume. Recovery is explicit. Completion counts can lag at process exit until the next verification. Unfinished jobs retain their source data locally. The tests cover a read-only directory and process exit, leaving physical sleep and wake, system privacy prompts, Siri, cloud file providers and operation on macOS 15 for separate checks.

## Siri and App Shortcuts

30 December 2026 · Preview 42 · Apple M5 Max · arm64 macOS 27.4 (26D5036l) · Xcode 27.3 · Swift 6.4.4 · Python 3.13.12. The user confirmed Preview 41. Physical sleep and wake remain a separate check.

### Local actions and replay

- `python3 tests/voice_shortcuts.py` checks the two [App Shortcuts](INTERFACES.md#app-shortcuts) in the packaged Xcode metadata, including four English phrase templates, parameter count, authentication policies and output types. It launches two fresh app processes with an isolated library and invokes the Swift actions. Both ran without opening a workspace. Saving a favourite left the status opt-in off in the gallery test. The background check enabled status first and kept it on through favourite removal.
- Studio 160 × 120 and Drift 512 × 288 at frame 22.5 used Metal Draft, 8 spp and no auxiliary passes. Studio kept its original size. Drift started at 1024 × 576. The action returned a fresh PNG matching the proof. A separate render through the same path exposed linear float RGBA. Both buffers matched the independent CLI and MCP requests byte for byte. After removing the source files, a second launch reproduced Drift exactly. Empty, invalid, unapproved, stale and revoked requests failed. The test removed its own saved scene and status marker.
- `MOTE_CAPTURE=Voice python3 tests/mac_app.py --gallery` opened the settings from the Render menu with ⇧⌘K. ⌘Return saved Sunbreak. Checked the thumbnail against a second render, preserved the full-resolution workspace and confirmed live app range reporting. The first attempt after the timings popover lost keyboard focus. The test now routes the two key equivalents through the actual menu and attached sheet before opening the popover. Sunbreak, Alpenglow and Drift retained exact Stable film and geometry replay through CLI and MCP.
- The portable build targets macOS 15.0 and contains the Finder extension, Alembic and 33 relocated OpenUSD libraries. It omits the layered SDKs, new EXR encoding and Sparkle. The development build includes OpenEXR and layered materials. Both use the same scene, render preset and output contract. The macOS choices only control local action access. Reproduction through CLI and MCP takes an explicit scene and render settings.

### Renderer and delivery checks

- `make test`, `make scan-swift`, `python3 tests/licensing.py` and `python3 tests/interfaces.py --queue` passed. The original control, room, thin lens and fog CPU–Metal linear relative L2 values were 0.00005036, 0.00000104, 0.00000030 and 0.00000040. Inspected both PNGs and verified the RGB half EXR headers and readbacks. No tolerance changes.
- `python3 bench/queue.py` ran Drift 1–37 by 3 at 320 × 180, Metal Stable, 64 spp and seed 42 in 1344.25 ms including setup. The estimate after six frames was 641.08 ms with 590.01 ms remaining. Restoring frame 22 with 12 verified neighbours took 309.85 ms. The linear RGBA film and PNG were exact. Review pages took 81.70 and 26.60 ms.
- Generated the shared guide with `python3 tools/guide.py` using the new sheet and the Preview 42 Finder capture. Reviewed the 54 PDF pages including the detailed settings page. Checked titles, outlines, text bounds, contents destinations and online links. Website import verified 39 assets across 52 topics. All 37 local website tests passed.
- Xcode extracted an invalid icon name for the first favourite tile without a diagnostic. A new AppKit check on the exported symbols correctly rejected that build. Changed the favourite to `photo.artframe` and checked it alongside `chart.bar.fill`. Discarded the first archive for delivery and repeated private signing and notarisation.
- The first `make -j5 test-app` run lost focus at the region drag. The complete baseline and OpenUSD runs of `python3 tests/mac_app.py --foreground` passed with the test window selected from Window → Mote. This included the original drag, resize, undo, detail and cancellation checks, and the CLI and MCP comparisons. After the icon correction repeated `make scan-swift` and `make -j5 WITH_ALEMBIC=1 WITH_FINDER=1 app-usd check-release-guide`.
- `python3 tests/shortcuts.py` and `python3 tests/shortcut_ranges.py` retained single-frame and range replay. For Drift 1–23 by 2 the development build reused two frames and reported completion 631.58 ms after resume. The new progress action reported paused, running, interrupted, failed and complete states without the scene, preset or folder. Tested multiple active jobs with a constructed pair and an independently held lock for the second owner.
- Searched for Mote in a blank macOS Shortcuts editor. Both new actions appeared alongside the existing seven. Removed the empty test shortcut and confirmed the original count. This verifies catalogue discovery on the development machine with multiple local builds present. It does not identify which copy handled a spoken command.

### Private Preview 42

Apple accepted the corrected private app in 44.88 s with zero reported issues. Verified the stapled ticket, Gatekeeper assessment and the bundled guide after unpacking. The signed portable USD reader and export tests passed, including relocated maps, SDK archives, linear replay, loss approval and paged MCP output.

Ran `python3 tests/voice_shortcuts.py --bundle <extracted-app>` three times. These are wall times for the App Intent call through the returned PNG. They exclude loading the app and recognition by Siri. The first two renders follow the proof in a warm process. The last render runs in a fresh process with the original sources removed.

| Metal Draft at 8 spp | Run 1 | Run 2 | Run 3 | Median |
| --- | ---: | ---: | ---: | ---: |
| Studio 160 × 120 | 31.69 ms | 30.88 ms | 29.81 ms | 30.88 ms |
| Drift 512 × 288 | 156.52 ms | 153.91 ms | 179.52 ms | 156.52 ms |
| Drift after relaunch | 185.02 ms | 164.05 ms | 161.63 ms | 164.05 ms |

The median second launch through exit was 651.86 ms including the additional raw render and opt-out tests. The corrected development build took 44.72, 229.17 and 228.21 ms for the three individual actions while other checks ran. The portable development build took 44.19, 199.34 and 213.60 ms. Scheduling and caches varied. These measurements do not establish a performance difference between builds.

The extracted build also passed `tests/shortcuts.py`, `tests/shortcut_ranges.py`, `swift tests/finder_action.swift` and the Blender-disabled handoff test. Confirmed all nine actions in the packaged metadata. The extracted app passed Blender-disabled inspection, the gallery, USD export and Finder Print checks. The local copy passed signature, staple and Gatekeeper checks. Opened Sunbreak and used ⇧⌘K in this copy. The accessibility tree showed Use Current Scene with ⌘Return, no saved favourite and Allow render status off. Left both permissions unchanged.

### Remaining checks

Spoken Siri recognition, the returned snippet in Siri, actual locked-device enforcement, VoiceOver speech and an upgrade on the minimum OS remain unverified. The proof caps the film size. It does not bound geometry or scene setup time. The status action covers the running workspace and local Shortcuts ranges. Use the originating interface for separate CLI, MCP and host jobs. The favourite and status permission are local preferences with no remote write path.

## Render Jobs and workflows

30 December 2026. Apple M5 Max, arm64 macOS 27.4 (26D5036l), Xcode 27.3, Swift 6.4.4 and Python 3.13.12. The Preview 42 tester reported that all four checks passed, including spoken preview, status and opt-out. The measurements below exercise Preview 43 locally.

### Range recovery

Ran `python3 tests/workflows.py` with the development app, the portable build with its own CLI, and the extracted private app with the development CLI. The bundled [Drift Review](../fixtures/Drift-Review.json) plan gives frames 1–48 by 1 at 1024 × 576, 24 fps, Draft, Metal Fast, 8 spp, locked seed 42, geometry passes, one retry and stop on failure. The replay uses the same scene at 320 × 180. Each run used a separate job store.

The test requested the same drain as **Pause and Quit**. The worker saved six frames and rejected a new submission while quitting. Removed the input scene, restarted, suspended the test child after 16 frames, checked the checkpoint stayed fixed for 400 ms, continued it and killed it after frame 17. The next launch found the interrupted job, verified and reused all 17 frames, and rendered the remaining 31. The first film's modification time stayed fixed. Compared all 48 linear RGBA and PNG files byte for byte against independent fresh CLI and MCP jobs. All four contact pages regenerated from the recovered output matched MCP.

| Elapsed time | Through first pause | Recovery after loss | Fresh CLI | Fresh MCP job |
| --- | ---: | ---: | ---: | ---: |
| Development | 560.80 ms | 1474.09 ms | 2071.97 ms | 2326.12 ms |
| Portable | 929.55 ms | 1117.41 ms | 1375.88 ms | 2231.40 ms |
| Extracted | 481.34 ms | 799.06 ms | 1957.56 ms | 1846.03 ms |

Single runs with other tests and variable caches. App timings include job bookkeeping and a 20 ms opt-out check, excluding process launch. Each CLI timing includes launch. MCP timing ends at job completion before file retrieval. The two recovery columns omit the middle process and measure different amounts of work. Avoid ranking the builds from these times.

Captured the local notification requests inside the test app before dispatch to macOS. After recovery only the 24, 36 and 48 frame messages appeared. Checked the identifier, count-only progress, final state and opt-out. The gallery test invoked **Run Mote Workflow** for a four-frame job, paused a second job, opened the actual sheet with ⇧⌘J and checked the original workspace film after closing.

Repeated with `python3 tests/workflows.py --bundle "build/Preview 43/Mote.app" --full` on the unmodified 1024 × 576 Drift file. Pausing took 1305.59 ms through frame 6. Recovering and finishing the last 31 frames took 4332.53 ms after verifying 17 existing frames. Fresh jobs took 12660.12 ms via CLI and 15333.78 ms via MCP under concurrent test load. All films, PNGs and four pages matched again.

### Queue and desktop regressions

- `python3 tests/interfaces.py --queue` compared the shared workflow plan with explicit arguments. A custom Daily preset at 13 spp gave the same 16-frame plan in the CLI and MCP. Rejected missing and mismatched presets, extra destination fields, missing values and wrong Boolean types.
- `python3 bench/queue.py` rendered Drift frames 1–37 by 3 at 320 × 180, Metal Stable, 64 spp and seed 42 in 1317.55 ms. After six frames the 570.21 ms estimate compared with 553.31 ms remaining. Rebuilding frame 22 took 331.32 ms with 12 verified neighbours and identical RGBA and PNG. The two review pages took 80.49 and 27.98 ms.
- `make test`, `make scan-swift` and `python3 tests/licensing.py` passed. CPU and Metal relative linear RGB L2 was 0.00005036 for the original control, 0.00000104 for the room, 0.00000030 for thin lens and 0.00000040 for fog. Inspected the preview images and checked half RGB EXR output.
- Ran `make -j5 test-app`, then `make -j5 WITH_ALEMBIC=1 WITH_FINDER=1 app-usd check-release-guide`, `python3 tests/mac_app.py --foreground` and `MOTE_CAPTURE=Jobs python3 tests/mac_app.py --gallery`. Selected the test window for native keyboard checks. The OpenUSD run matched the CLI and MCP, including the Galleria material edit. The gallery matched Sunbreak, Alpenglow and Drift.

### Private Preview 43

The portable build targets macOS 15.0 on arm64 with the standalone OpenUSD reader, Alembic, Finder action and Blender adapter. It omits the layered material SDK, new EXR encoding and Sparkle. The signed build passed `tests/portable_usd.py` and `tests/usd_export.py`. Apple accepted the submission in 44 seconds with no issues. Verified the extracted signature, stapled ticket, Gatekeeper assessment, Finder label and example files.

Repeated `tests/shortcuts.py`, `tests/shortcut_ranges.py`, `tests/voice_shortcuts.py` and the workflow test on all three builds. On the extracted app, checked `swift tests/finder_action.swift`, `BLENDER=/unavailable python3 tests/finder_handoff.py` and the separate `tests/mac_app.py` inspection, gallery, USD export and Finder Print runs. Opened the local private copy on Sunbreak. ⇧⌘J showed Render Jobs with notifications off. The Drift Review picker displayed Draft, 1–48 by 1, 1024 × 576, 8 spp and Start Render. Cancel returned to the job list without a submission.

The [guide](USER_GUIDE.md) contains 53 topics, 37 illustrated. Checked the 55-page PDF's titles, text bounds, bookmarks, links and rendered pages. Compared the bundled PDF and workflow with their repository copies. The website import verified 41 assets and all 38 site tests passed.

### Field checks

The automated interruption simulates process suspension and loss. Physical sleep and wake, the quit prompt during a real job, macOS banner delivery and revocation, Shortcuts editor confirmation and a run on macOS 15 remain [manual checks](MAC.md#render-jobs-check). Existing jobs retain their original build requirement. Keep the output folder intact. The job list covers local workflows and Shortcuts ranges. Ordinary Render Range, CLI, MCP and host jobs retain their own controls.

## Workspace housekeeping

The tester confirmed the Preview 43 job checks. For Preview 44 on 30 December 2026, used an Apple M5 Max, arm64 macOS 27.4 (26D5036l), Xcode 27.3, Swift 6.4.4 and Python 3.13.12.

### Scene organisation and rendering

Ran `python3 tests/interfaces.py --outline` with the layered and baseline builds. At 160 × 120, 8 spp, seed 42, the Metal Studio film and geometry buffer matched byte for byte across original and labelled scenes, CLI and MCP revision replay. Hiding the two objects changed the film. Invalid names and nested paths failed validation. The registry and native decoder accept optional labels and groups without touching shot IDs.

Ran `make test`, `make scan-swift` and `python3 tests/licensing.py`. The room, thin lens and fog CPU/Metal relative linear L2 errors were 1.04e-6, 3.0e-7 and 4.0e-7. Checked the two PNG previews and RGB half EXR channels. The 64,000 and 19,200 pixel checks passed.

Ran `MOTE_CAPTURE=1 python3 tests/mac_app.py --workspace`. Sunbreak at 1024 × 576, 256 spp, seed 42, Metal Fast showed a first preview at 296.05 ms and completed in 5629.85 ms, including 5372.00 ms GPU shading. The [workspace checks](MAC.md#workspace-checks) measured the following on the main thread. These are individual observations of the operations, excluding display refresh.

| Operation | Development | Signed and extracted |
| --- | ---: | ---: |
| Filter 4,205 objects for 254 cedar trees | 6.79 ms | 7.38 ms |
| Apply Forest/North, rebuild index, sort and collapse | 5.59 ms | 5.91 ms |
| Replace Cedar with Pine on all 254 | 2.65 ms | 3.18 ms |

The extracted app showed the same scene at 299.42 ms and finished at 6441.72 ms including 6219.73 ms of GPU work. Timings include different background loads. Do not infer a packaging penalty from one run. Checked 840 × 560 sizing, the two panels, Find focus, synthetic duplicate recent names, nested natural order, one-step undo and redo, unchanged film after a rename, native file readback, object visibility, light power, plain material colour and duplicate material names. Checked all three support reports on an isolated pasteboard and the 100-event limit. No report was submitted.

Also used `build/mote-render render` with Metal Stable, 160 × 120, 8 spp, seed 42, raw format and geometry enabled. Assigned the same label and folder to every instance, light and material in Inlay, Motion at frame 25 and Studio with material 0 changed to a default OpenPBR surface. Compared each to its corresponding unlabelled input. All three raw films and geometry buffers matched exactly.

### Private Preview 44

Ran `make test-app`, then `make WITH_ALEMBIC=1 WITH_FINDER=1 app-usd check-release-guide` and `python3 tests/mac_app.py --foreground`. Both suites passed, including Reeds native Undo and Redo and the app, CLI and MCP film comparisons. Ran `MOTE_GUIDE_GALLERY=1 MOTE_CAPTURE=1 python3 tests/mac_app.py --gallery` for the forest, lake and Drift. Kept Stable 64 spp comparisons separate from the Fast measurements.

The private arm64 build targets macOS 15.0 with standalone OpenUSD, Alembic, the Finder action and the Blender adapter. It omits the layered material SDK, new EXR encoding and Sparkle. Ran `tests/portable_usd.py` and `tests/usd_export.py` on the signed build. Apple accepted it in 41.62 seconds with no issues. Verified the ticket, Gatekeeper, signature, PDF, workflow and scenes after extracting the ZIP. Repeated `python3 tests/mac_app.py --workspace` with the extracted bundle.

On the extracted build ran the Shortcuts, ranges, workflows, voice actions, Finder action and handoff tests plus the separate `tests/mac_app.py` inspection, gallery, USD export and Finder Print checks. All passed. The 48-frame workflow matched the CLI, MCP and four review pages. The gallery test reported peak child RSS of 538.8 MiB.

Opened the local signed copy on Sunbreak. ⌘F focused the outline and Cedar narrowed 4,205 objects to 254. Escape cleared it. ⌥⌘F opened Find and Replace. After entering Cedar and Pine, Select Matches showed 254 selected and Apply to 254. Cancel preserved the finished 256 spp frame and original names. Help showed the three report destinations and copy commands. Support & Diagnostics identified build 44.

The [guide](USER_GUIDE.md) now covers 57 topics, 40 illustrated. Checked the 14 distinct Mac topic links, both source MCP bundles, the two contents pages, bookmarks, text bounds, links and all 59 rendered PDF pages. Matched all 44 website assets to the generated guide and ran all 39 site tests.

### Limits

Groups organise the outline within each category. They have no transform. Replacement targets literal display names. Older readers reject scenes with these optional fields and interchange formats can lose them. Animation can override base edits. The diagnostic log contains session events only. Multi-display window restoration, VoiceOver, very large outlines and runtime on macOS 15 still need field checks.

## Sparse fog

30 December 2026 · Private Preview 45. The owner confirmed all Preview 44 workspace checks. Tested on arm64 Apple M5 Max, macOS 27.4 (26D5036l), Xcode 27.3, Swift 6.4.4 and Python 3.13.12. See [density grids](DESIGN.md#density-grids), [controls](INTERFACES.md#fog-density) and the [Mac check](MAC.md#sparse-fog-check).

### Equal fields and different layouts

Ran `python3 bench/sparse.py --before build/preview45/before/build/mote-render` with the previous CLI from 5d8600d and its matching shaders. Metal at 512 × 320, 64 spp, seed 42. Each measurement launched a fresh process. Warmed each layout once, then alternated order across six rounds. The table gives median GPU shading time. It excludes field construction, upload, compilation, geometry and display. Other development work was running. These timings illustrate the trade-off on this device.

| 64³ field | Occupied cells | Active tiles of 4096 | Sparse KiB | Dense ms | Sparse ms | Auto |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Empty | 0 | 0 | 16 | 39.601 | 12.835 | Sparse |
| Four adjacent layers | 16,384 | 256 | 80 | 40.002 | 22.597 | Sparse |
| Sixteen layers | 65,536 | 1024 | 272 | 30.155 | 21.543 | Sparse |
| Full box | 262,144 | 4096 | 1040 | 28.598 | 40.105 | Dense |
| Scattered cells | 16,384 | 4096 | 1040 | 32.264 | 41.590 | Dense |
| Four layers, wider rays | 16,384 | 256 | 80 | 30.317 | 35.646 | Dense |
| Solstice, RGB Wisps × 1.5 | 19,722 | 608 | 168 | 486.638 | 712.351 | Dense |

Dense used 1024 KiB throughout. At 6.25% cell occupancy, clustered layers saved 92.2% of field storage and shaded 1.77× faster. Scattering those cells across all tiles cost an extra 16 KiB and more time. Forced Sparse saved 83.6% of grid storage on Wisps but slowed shading by 46%. Auto uses a conservative camera, scattering and occupancy test. It cannot predict performance for every path.

Compared raw linear RGBA and geometry bytes for every timed frame, Auto and both overrides. All matched exactly within each backend, including separate CPU checks at 80 × 50, 16 spp. All six custom Metal fields matched the earlier dense worker. Wisps is new. CPU and Metal have separate floating-point comparisons. `python3 bench/density_capacity.py` at 128 × 80, 32 spp, seed 42 measured a maximum 1.74e-7 absolute error against exp(−0.8) over all three nonempty slab densities. MCP read the first and last pages, edited cell 262143 and reproduced the original snapshot and raw film.

### Transport checks

`build/boundaries` exercised vacuum, uniform fog, a camera and direct light crossing two layers separated by 56 empty cells, plus signed rays, tied faces and partial tiles. Dense and sparse integrals matched exactly for 65,536 rays and all 14,065 tested inverse flights. Independent double precision cell intersections gave a maximum error of 1.454e-6 against rounded FP32 faces (5e-6 limit) and 5.275e-6 against ideal faces (1e-5 limit for this new test). For example, the eighth Y boundary out of eleven over [−1, 1] rounds to 0.4545454979 from 0.4545454545. At a direction component of −0.0151996 that shifts the crossing by about 2.85e-6 before density weighting. This is a separate check of face representation. Existing tolerances are unchanged.

Ran `MTL_DEBUG_LAYER=1 python3 tests/interfaces.py --fog`, `python3 tests/interfaces.py --region` and the minification stress test. Validated registry defaults, invalid fields, cell edits, revision replay, RGB transport, layered OpenPBR and exact adaptive region crops. The portable baseline also passed the fog, region, performance, hit order and minification stress checks. Replayed the upstream Hydra primvar test.

### Desktop checks

The first test accepted the prior completed frame while the new field was being validated. Updated the test to wait for pending validation. With `MOTE_CAPTURE=Wisps python3 tests/mac_app.py`, the portable development build rendered Solstice at 480 × 300, 256 spp. Auto, Dense and Sparse matched byte for byte, including geometry. The test undid both storage edits and the profile, saved a scene copy and matched the sparse frame in CLI and MCP. Separate Stable Metal draws of Sunbreak with Wisps at scale 1.5, 512 × 288, 64 spp and seed 42 also matched in all three modes. The sparse field used 608 tiles and 172,032 bytes.

Ran `make scan-swift`, `make test-record` and `make test-cli-usd`. Headless, usdrecord and the stage reader passed their existing scene comparisons. These checks do not establish host volume import. Ran `MOTE_GUIDE_GALLERY=1 MOTE_CAPTURE=1 python3 tests/mac_app.py --gallery` with the updated portable development bundle. Sunbreak at 1024 × 576 and 256 spp rendered Sparse Wisps in 9.62 s with 8.93 s of GPU shading. The gallery's separate Stable 64 spp frames matched the CLI and MCP.

The [guide](USER_GUIDE.md) now has 58 topics, 41 illustrated. Checked all 60 rendered PDF pages, bookmarks, contents links, text bounds, 14 help targets and both source bundles. All 40 website tests passed. The guide generator and website copies matched across 45 assets, including the PDF.

### Private Preview 45

Ran `make -j5 test`, including the source licence and five Blender script checks. Inspected both previews and RGB half EXRs (64,000 and 19,200 pixels). Relative linear L2 for the room, thin lens and fog checks was 1.04e-6, 3.0e-7 and 4.0e-7. Ran `make WITH_ALEMBIC=1 WITH_FINDER=1 test-app`, then `make WITH_ALEMBIC=1 WITH_FINDER=1 app-usd check-release-guide` and `python3 tests/mac_app.py --foreground`. Both desktop runs passed the Solstice profile and storage checks, Reeds navigation, Undo, and CLI and MCP comparisons. The development Finder action and sandbox handoff passed.

The private arm64 package targets macOS 15.0. It includes the standalone OpenUSD and Alembic readers, Blender adapter, Finder action and PDF. It omits the optional layered SDK, new EXR encoding and Sparkle. Ran `tests/portable_usd.py` and `tests/usd_export.py` against the signed package. Apple accepted it in 54.13 s with zero reported issues. Verified stapling, Gatekeeper and the extracted app. This build was prepared for local testing.

On the extracted app, `tests/mac_app.py --workspace` filtered 4,205 objects to 254 in 6.52 ms. The Shortcuts, ranges, workflow and voice action tests passed, including 48 frames and four review pages. Ran the Finder action, handoff, inspection, USD export and Print document tests. Ran the gallery again with `MOTE_GUIDE_GALLERY=1` against this bundle. The 1024 × 576, 256 spp Sparse Wisps shot took 8.71 s (8.04 s GPU), with the expected 168 KiB field and unchanged geometry. Peak child RSS across the gallery suite was 848.4 MiB. This is a workflow check, separate from the alternating layout benchmark. Rechecked the local copy's signature, ticket, Finder action and bundled PDF.

### Limits

The grid size excludes the editable dense snapshot, CPU staging, other scene resources and transient buffers. No sparse file reader, overlapping media, field rotation, motion or velocity data yet. The same one-box and 64-cell per axis limits apply. Earlier builds reject Wisps and explicit storage fields. A scene omitting storage continues to work with the existing profiles.

## Fog rotation

30 December 2026 · Private Preview 46. The owner confirmed all Preview 45 checks. Ran on an Apple M5 Max with arm64 macOS 27.4 (26D5036l), Xcode 27.3, Swift 6.4.4 and Python 3.13.12.

[Local fog](INTERFACES.md#local-fog) now turns about its centre, including custom cells. CPU and Metal apply the same inverse rotation to the ray before clipping. Scalar distances stay in metres for shadow connections, free flights and glass boundaries. The command and MCP inspection results include the authored angles, enclosing world bounds and density at the camera in the rotated field. No new random dimensions. The first turn can compile a separate Metal pipeline. The shared medium grew from 112 to 176 bytes and settings from 256 to 320 bytes.

### Optical checks

Ran `MTL_DEBUG_LAYER=1 build/boundaries`. A 0.25 m slab turned 60° around Y gives 0.5 m on each leg of the camera and sun path. With extinction 0.8 per metre the reference is 0.75 × exp(−0.8). For four layers of relative density [0, 1, 0, 4], clipping the primary halfway through the slab leaves 1/8 density metre on that leg and 5/8 on the point-light connection. All three checks use the existing 1e−6 absolute tolerance.

| Case | Reference | CPU | Metal |
| --- | ---: | ---: | ---: |
| Rotated absorber, sun | 0.33699672 | 0.33699670 | 0.33699671 |
| Clipped layers, point | 0.41160873 | 0.41160944 | 0.41160945 |
| Same layers, sparse | 0.41160873 | 0.41160944 | 0.41160945 |

Tested parallel rays on both half-open faces after a quarter turn. A separate 9 × 7 × 11 field at [0.75, −0.25, 0.5] turns [28, −37, 19] degrees. The independent reference reverses the three axes individually in double precision and clips against every cell. Over 4,096 rays and 2,258 inverse flights, maximum integral error was 3.99e−6. The 1e−5 bound for this comparison allows for single-precision projection at grazing cell faces. Dense and sparse results were identical. The existing 65,536-ray, 14,065-flight sparse check still passed with its original bounds.

Ran `python3 tests/interfaces.py --fog` and `--region` with and without the layered SDK. Solstice with RGB fog, Sparse Wisps at scale 1.5, [12, −25, 18] degrees, 80 × 50, 32 spp and seed 42 gave CPU/Metal linear RGB relative L2 of 7.62e−5 against the existing 1e−4 limit. Turning changed colour and preserved geometry. Checked discovery, defaults, malformed and global edits, quarter-turn camera density, enclosing bounds, explicit zero and full turns, revision replay, storage switches and exact 2× adaptive crops. The CLI and MCP films matched byte for byte. Two independent MCP sessions keep the expanded suite within the existing 32-job limit.

Ran `python3 bench/density_capacity.py` and `python3 bench/sparse.py --before BEFORE/mote-render` with the previous executable and matching shaders. The capacity check kept a maximum error of 1.74e−7 and replayed both ends of the paged field. All seven storage comparisons passed, including scattered cells, oblique rays and Wisps.

### GPU timings

Ran `python3 bench/fog_rotation.py --before BEFORE/mote-render` against 1863148 with its matching shaders. Solstice with Wisps at 1.5, seed 42, 80 × 50 at 16 spp on CPU and 480 × 300 at 64 spp on Metal. Each backend reproduced its own previous raw colour and geometry for both omitted and explicit zero angles. Turning [12, −25, 18] kept geometry identical and gave byte-identical Dense and Sparse colour.

The first implementation used a uniform branch in the Metal shader. The table shows why we revisited it. These are GPU shading times in ms for that prototype, taking the median of six measured frames per case after warm-up and reversing the order on alternate runs. Times exclude process startup and scene preparation.

| Solstice | First run | After desktop checks | After all tests |
| --- | ---: | ---: | ---: |
| Previous Dense | 389.20 | 169.99 | 363.15 |
| Dense, angles omitted | 414.21 | 190.22 | 446.37 |
| Dense, explicit zero | 417.64 | 198.78 | 438.89 |
| Dense, rotated | 412.45 | 197.48 | 452.88 |
| Sparse, rotated | 604.27 | 283.44 | 596.81 |

Compared the branch with Metal function constant 11, using matching portable builds and 10 alternating pairs per case after warm-up. The first two runs overlapped other workloads and the specialised version won 9 and 3 of the 10 unturned Dense pairs respectively. With the other tests finished, it won 9/10 Dense (457.23 → 363.56 ms), 8/10 Sparse (579.37 → 545.99 ms) and 7/10 rotated Dense (446.40 → 405.55 ms). Uniform was split 5/10 (274.90 → 280.14 ms). Films matched exactly for each pair. The result supports specialising the turn for grid workloads. It does not establish a universal speedup.

The final build uses bit 2048 only for active, non-identity turns. The maximum cache sizes in pipeline references are 512 basic, 2,048 measured and 4,096 layered. Creation stays lazy. Under Metal API validation, the first observed turned absorber, dense and sparse pipeline setup times were 1.02, 1.27 and 1.10 s. These are setup costs under validation, separate from shading. The layered 90° check turns a one-metre X axis onto world Z, with a vacuum half and a double-density half. Against the one-metre analytic reference with RGB absorption and emission over unit OpenPBR radiance, maximum errors were 1.57e−7 on both backends.

Repeated the Solstice benchmark twice on the final implementation after all other Mote tests finished. Same settings, alternating order and warm-up as above. Both CPU and Metal passed the raw film and geometry checks in each run.

| Final comparison | Run 1, ms | Run 2, ms |
| --- | ---: | ---: |
| Previous Dense | 169.34 | 305.27 |
| Dense, angles omitted | 166.95 | 401.46 |
| Dense, explicit zero | 163.86 | 402.42 |
| Dense, rotated | 192.27 | 473.08 |
| Sparse, rotated | 280.26 | 574.53 |

The first run put unturned Dense in the same range as the previous build (163–171 vs 166–171 ms). In the second run individual samples jumped mid-test, including in the reference. The unturned samples rounded to 163, 166, 413, 407, 396 and 415 ms versus 165, 228, 179, 382, 525 and 404 ms previously. This leaves uncertainty about performance under load. The turned Dense medians were 15% and 18% higher than unturned in these scenes. Turning changes the path through the field, so this includes a change in shading workload. Sparse reduced field bytes and cost more GPU time in both runs.

### Desktop and integration

Ran `make test` from the root. A first run under concurrent rendering hit the MCP stock test's ten-second limit. `python3 tests/interfaces.py --stock` passed in isolation. The next run caught a stale control inventory. Updated the expected medium fields and the example used for coverage, then passed the complete suite with unchanged timeouts and thresholds. This includes `python3 tests/licensing.py` with the five Blender API scripts. Inspected both previews and checked 64,000 and 19,200 RGB half pixels in the EXRs. Relative linear L2 for room, thin lens and fog was 1.04e−6, 3.0e−7 and 4.0e−7 respectively.

Ran `make scan-swift`, `make test-record` and `make test-cli-usd` with the standalone SDKs. Verified Hydra edits, primvars, actual Metal commands, usdrecord films and the stage reader. These are regression tests. Importing a rotated USD volume remains separate work. Ran `python3 tests/interfaces.py --minify --stress` with and without the optional material SDK and `--hits --stress` on the baseline. The 192 × 96 smooth-glass controls matched the constant reference in all 32 Metal repeats for each filter.

Ran `make WITH_ALEMBIC=1 WITH_FINDER=1 test-app`, then `make WITH_ALEMBIC=1 WITH_FINDER=1 app-usd check-release-guide`, the development Finder action and handoff, and `python3 tests/mac_app.py --foreground`. The foreground launcher twice timed out waiting for a key window for the Reeds Edit menu. After closing a second development instance and selecting the isolated test window, native Undo and Redo passed. Both desktop builds saved the turned Solstice scene and matched the CLI film and an independent MCP edit. Reset removed the key and restored the original sparse colour and geometry. Undo restored the angles.

Ran `MOTE_GUIDE_GALLERY=1 MOTE_CAPTURE=1 python3 tests/mac_app.py --gallery`. On the initial build with Sparse Wisps at scale 1.5, rotating Sunbreak 12° about Z changed the mist and preserved the geometry film. The 1024 × 576, 256 spp shot took 8.22 s including 8.02 s GPU shading, with a 168 KiB field. This is one window run, separate from the alternating benchmark.

The [guide](USER_GUIDE.md) has 59 topics, 42 illustrated. Ran `make check-guide` and the release checks. Inspected all 61 rendered PDF pages and checked titles, links, bookmarks, text bounds, 15 app help targets and both source bundles. All 41 website tests passed.

### Private Preview 46

The private arm64 package targets macOS 15.0. It includes standalone OpenUSD, Alembic, the Finder action, Blender adapter and PDF. It omits the optional layered SDK, new EXR encoding and Sparkle. Ran `tests/portable_usd.py` and `tests/usd_export.py` against the signed build. Apple accepted the initial submission in 43.69 s and the final specialised build in 53.68 s with zero reported issues. Both were private. The final archive contains the same rotation and geometry headers as the verified source. Verified the stapled ticket, Gatekeeper, extracted app and scenes. This is a local test build.

On the first extracted copy, `python3 tests/mac_app.py --workspace` matched 254 trees among 4,205 objects in 10.11 ms. The Finder action, handoff, inspection, Shortcuts, range recovery, workflows and voice action suites passed, including 48 frames and four review pages. Voice action tests invoke the actions programmatically and do not measure speech recognition.

Repeated the gallery against that first package with `MOTE_GUIDE_GALLERY=1`. The same rotated Sunbreak shot took 9.28 s (8.86 s GPU) during regression testing. Peak child RSS across the gallery was 932.3 MiB. The separate Stable Sunbreak, Alpenglow and Drift checks matched the CLI and MCP. The USD export and Print document checks passed. Verified the local copy's signature, ticket, Finder action and PDF.

Repeated the root suite, Metal boundary checks, isolated portable and layered fog and region suites, hit-order and filter stress tests, storage benchmarks, OpenUSD regressions and desktop runs with the final code. Repeated the signed worker, export, Finder, workspace, Shortcuts, workflow, voice action and gallery checks. On the final extracted build the same search took 8.09 ms. The first gallery run peaked at 873.3 MiB child RSS. The rotated Sunbreak shot took 21.72 s (11.73 s to first preview, 9.79 s GPU). The unturned Sparse Wisps immediately before it took 11.25 s (1.15 s to first preview, 9.76 s GPU). After relaunching the same extracted app the turn took 8.52 s (0.25 s to first preview, 8.34 s GPU), against 8.49 s unturned (0.29 s to first preview, 8.32 s GPU). The long first preview is consistent with pipeline preparation. Its timing includes other setup and does not isolate compilation. No driver cache was cleared.

### Limits

One static box, up to 64 cells on each axis. Rotation is rigid. No scale, shear, moving density, overlapping volumes, OpenVDB exchange or velocity interpolation. Earlier previews reject an authored rotation, even [0, 0, 0]. Orientation → Reset removes the key. Keep the original scene if you need to reopen it in an earlier preview.

## Density animation

30 December 2026 · Private Preview 47. The owner confirmed all Preview 46 checks. Apple M5 Max, arm64 macOS 27.4 (26D5036l), Xcode 27.3, Apple clang 21.0.0, Swift 6.4.4 and Python 3.13.12. [Design](DESIGN.md#density-animation) · [CLI, Mac and MCP controls](INTERFACES.md#density-animation).

### Density and shutter integrals

Ran `MTL_DEBUG_LAYER=1 python3 tests/interfaces.py --fog-motion` in the layered checkout and a separate macOS 15.0 deployment build without OpenPBR or OpenEXR. The 16 × 16, 8 spp, seed 42 test looks through one metre of pure absorber at a constant sky. Four equal cells along Z, extinction 0.8 per metre, no scattering. The maximum raw transmission error on each backend in each build was 3.50 × 10⁻⁸ or less. The 2 × 10⁻⁶ guard covers single-precision arithmetic, summation and less than 10⁻⁸ deviation from unit path length.

- At frame 0 use four midpoint shutter samples over [−1,1]. Keys at −1, 0.25 and 1 have densities 0, 0.5 and 2. Compare with the mean of exp(−0.8ρ) at ρ = 0.1, 0.3, 0.5 and 1.5. Exercise both the native retime path and a camera track forcing full pose evaluation.
- A second shutter check used a completely empty sparse field at frame 0, with density 2 at −1 and 1. All four subframes contained fog. Both backends agreed with the independent mean transmission within 1.65 × 10⁻⁸. A separate zero-scale bake retained all unscaled values.
- Checked negative and fractional frames, holds, endpoint clamping, signed offsets, zero padding, custom overrides, invalid and duplicate keys, discarded invalid cells, 16 Wisps keys accepted and 17 rejected. For the rotated 2³ grid, Dense, Sparse and static evaluation matched byte for byte on each backend.
- Paused a five-frame range, refused a modified key on resume, then restored the shot and compared every frame with a separate render. MCP discovery, resolved defaults, malformed edits, a successful multi-field edit, playhead statistics and two immutable revisions matched the corresponding CLI records and raw films.
- Ran the [documented MCP edit](INTERFACES.md#density-animation) on Solstice. Frame 25 at 128 × 80, 16 spp on Metal reproduced the supplied Solstice Lift example exactly in RGBA and geometry.

### Solstice through five frames

Ran `python3 bench/fog_motion.py --before build/preview47/before/build/mote-render` with 3f84b93 and its matching shaders. Wisps at scale 1.5 with offsets [0,0,0] at frame 1 and [0,8,0] at frame 49. Seed 42, frames 1, 13, 25, 37 and 49. CPU 80 × 50 at 16 spp and Metal 480 × 300 at 64 spp. For each backend the unshifted key matched both static builds. All five colour films differed from each other, while geometry stayed identical. Dense, Sparse and separately evaluated static grids matched exactly at every frame.

| Storage | Render grid at endpoints | Render grid between keys | Median load | Median GPU beauty | Median render |
| --- | ---: | ---: | ---: | ---: | ---: |
| Dense | 1,048,576 B | 1,048,576 B | 13.34 ms | 345.13 ms | 453.50 ms |
| Sparse | 172,032 B | 275,200 B | 13.44 ms | 579.46 ms | 672.66 ms |

One untimed Metal sweep followed by three timed sweeps of five fresh CLI processes per layout. Alternated layout order. The 2,097,152 bytes of native keys are separate from the render grid. Blending the two fields raises occupancy from 19,722 to 38,092 cells and 608 to 1,011 of 4,096 tiles. Sparse saved memory but cost more GPU time in this scattering shot. Auto retains Dense. These medians describe one machine and scene. The build ran alongside Swift compilation for part of the benchmark.

### Desktop and regression checks

- Ran `make test`, `MTL_DEBUG_LAYER=1 build/boundaries`, `python3 tests/interfaces.py --minify --stress`, `python3 bench/density_capacity.py` and `python3 bench/sparse.py --rounds 1`. All seven occupancy and view cases kept exact raw geometry and colour. The occupancy run is a correctness check only. The root suite includes source licence checks for all five Blender API scripts. Inspected both PNG controls and their three-channel half-float EXR headers. The 320 × 200 and 160 × 120 round trips had maximum quantisation errors 0.000975132 and 0.00389194.
- Ran `MTL_DEBUG_LAYER=1 python3 tests/interfaces.py --fog` and `python3 tests/interfaces.py --region` in both builds. The added 2× region through sparse, rotated RGB fog at 25.5 frames used four shutter midpoints across a density key. Beauty, geometry and motion agreed exactly with a crop on each backend.
- Ran `make test-record`, `make test-cli-usd` and `make test-viewer`. The upstream viewer delivered 597 × 540 Metal films at 32 spp, including live Reeds, Enamel and Relief edits and resets. The optional PyOpenGL NumPy handler was unavailable. Viewer tests passed. `make test-blender` passed with Blender 5.3.1 in isolated background sessions, including animation, multilayer EXR and MCP replay. These check existing integrations only. They do not establish host volume support.
- With `WITH_ALEMBIC=1 WITH_FINDER=1`, ran `make test-app` and `make app-usd check-release-guide`. Checked the native Edit menu with the test window active. Ran the [gallery test](MAC.md#density-animation-check) with guide capture enabled. Repeated ForestMotion after replacing an unavailable system icon. In Sunbreak at 1024 × 576, 256 spp, Sparse Wisps scale 1.5, frame 25 changed colour and retained the static geometry. Hold restored static colour exactly. The repeated frame showed its first preview after 308 ms and completed in 7.88 s under concurrent test load. Adding, retiming and clearing a key and undoing the full edit sequence passed. An independent CLI sequence with Auto storage and seed 42 rendered frames 1, 25 and 49 with identical geometry. Relative linear RGB L2 from frame 1 to 25 was 0.362 and from 1 to 49 was 0.591.
- The [guide](USER_GUIDE.md) has 60 topics, 43 illustrated and 16 inspector help targets. Ran `make check-guide`, reviewed all 62 rendered PDF pages and checked chapter titles, text bounds, links and bookmarks. Both MCP bundles passed. Corrected the Finder badge expected by the website suite and passed all 42 website tests.

### Private Preview 47

The private arm64 app targets macOS 15.0 with OpenUSD, Alembic, Finder inspection, the Blender adapter and the PDF. The deployment build omits layered OpenPBR, new EXR encoding and Sparkle. Ran `tests/portable_usd.py` and `tests/usd_export.py` on the signed app and reader. Apple accepted the submission in 45.44 s with zero issues. Validated the stapled app after extraction, Gatekeeper, the embedded guide and all packaged examples, including Solstice Lift. The two standalone CLIs matched at frame 25 with Stable hit order. The packaged OpenUSD helper is a reader and scene exporter only.

Ran the native USD app suite with `python3 tests/mac_app.py --foreground`. Both desktop suites completed the Galleria surface MCP replay. On the extracted bundle, the workspace test found 254 trees among 4,205 objects in 12.23 ms. Finder registration and handoff, inspection, Shortcuts, range recovery, the 48-frame workflow and App Shortcuts replay passed. Spoken Siri recognition was outside the test. The packaged gallery, CLI and MCP scene replays, USD export controls and Print open and export checks passed. The packaged app rendered the animated forest at 1024 × 576, 256 spp, with a 331 ms preview, 9.12 s GPU time and 9.28 s total. These are single renders and depend on machine load.

### Limits

One fixed local box and one scalar density field. The renderer interpolates each cell independently. The two bright bands in the middle Sunbreak frame show how a fade can differ from transporting a single plume. No velocity field, moving bounds, overlap, OpenVDB, host volume translation or volumetric motion vectors. The 16 MiB ceiling counts native key samples only. Clip preparation, interpolation and packing run on the CPU. Metal traces the evaluated fields. Private tests ran on macOS 27.4. Runtime behaviour on 15.0 remains unverified.

## Fog velocity

30 December 2026 · Private Preview 48. The owner confirmed all Preview 47 checks. Apple M5 Max, arm64 macOS 27.4 (26D5036l), Xcode 27.3, Apple clang 21.0.0, Swift 6.4.4 and Python 3.13.12. [Method](DESIGN.md#fog-velocity) · [controls and example](INTERFACES.md#fog-velocity) · [illustrated walkthrough](https://moterenderer.com/guide/#fog-velocity).

### Translation and shutter tests

Ran `MTL_DEBUG_LAYER=1 python3 tests/interfaces.py --fog-velocity` in the layered development build and an independent macOS 15.0 deployment build without OpenPBR or OpenEXR. The [reference](../tests/fog_velocity.py) intersects every pair of source and destination boxes in metres on a 5 × 3 × 2 grid. At frames −1.5, 0, 0.125, 1.25 and 6, the maximum cell error was below 5 × 10⁻⁷. The difference between the retained sum and source minus exits stayed below 10⁻¹⁰ before FP32 rounding. A separate four-cell field lost exactly half its original density at frame 5 and all at 6. Two converging cells summed to 7. A concentration of 17 failed.

The 16 × 16, 8 spp, seed 42 test rotates a 4 × 1 × 1 slab by 90° around Z. Local X moves along world Y at 1 m/s, 2 fps. A nearly axial ray crosses one metre with extinction 0.8 per metre. A shutter from −1 to +1 at frame 0 sees densities 1.25, 1.75, 1.75 and 1.25 at four midpoints. At frame 2 the playhead is clear but the shutter sees 0.75, 0.25, 0 and 0. Compare raw channels against the mean of exp(−0.8ρ) for the samples. The largest absolute errors were 3.06 × 10⁻⁸ on CPU and 2.91 × 10⁻⁸ on Metal. The existing 2 × 10⁻⁶ allowance covers FP32 evaluation, accumulation and less than 10⁻⁸ slant error. Both the fast pose path and a camera track passed.

Also exercised fractional 24000/1001 timing, signed scale, Hold, two aligned keys, complete exit at extreme speed, invalid vectors including at zero scale, static evaluation, dense and sparse replay, interrupted sequences and changed-velocity resume refusal. The [MCP example](INTERFACES.md#fog-velocity) matched the Solstice Drift file at frame 25 in raw Metal colour and geometry, 128 × 80, 16 spp, seed 42. Validation and job status agreed on a one-second travel time, four-cell shift and no outflow. Edits to per-cell velocity, uniform vector and scale changed the rendered image. Both revisions replayed exactly on each backend.

### Solstice velocity benchmark

Ran `python3 bench/fog_velocity.py --before PREVIOUS/mote-render` with the Preview 47 CLI and matching shader sources. Solstice, Wisps 64³, scale 1.5, 24 fps, 0.18125 m/s local Y, seed 42. Frames 1, 13, 25, 37 and 49 moved 0, 2, 4, 6 and 8 cells. All retained 19,722 occupied cells with no loss. On CPU at 80 × 50, 16 spp and Metal at 480 × 300, 64 spp, each moving frame matched an independently offset reference, a matched pair of moving keys and forced sparse storage on the same backend. All five colours differed and geometry stayed fixed. With velocity omitted, every frame matched Preview 47. That fade matched the moving field only at the two endpoints.

One warm-up sweep followed by three timed sweeps with alternating order, 15 fresh Metal processes per case. The load column covers decode and validation. Render includes setup and readback. GPU beauty is measured separately. Other integration checks ran on the machine, so the small dense timing differences do not establish a speedup.

| Solstice at 480 × 300 | Median load | Median GPU beauty | Median render |
| --- | ---: | ---: | ---: |
| Two-key fade, Dense | 12.78 ms | 422.57 ms | 522.04 ms |
| One moving key, Dense | 13.40 ms | 414.08 ms | 501.96 ms |
| Two matched moving keys, Dense | 13.20 ms | 408.95 ms | 496.45 ms |
| One moving key, Sparse | 12.79 ms | 611.78 ms | 703.48 ms |

The same benchmark includes a 64³ vector field. In a one-metre cube, every even X column travels half a cell in one second. The odd columns stay still. The 128 × 80 Metal film at 32 spp matched an independently authored alternating 0.5, 1.5 density grid exactly. No loss. The 3,670,789-byte JSON took a median 74.54 ms to load in three measured runs following one warm-up. The decoded vector array cost 8 MiB. MCP inspected the first and last pages, edited vector 262143 to move its cell outside the box, reported exactly one unit of lost density and replayed revision zero exactly. Use `python3 bench/fog_velocity.py --capacity-only` for this check alone.

### Sunbreak and delivery checks

- Ran `make test`, `MTL_DEBUG_LAYER=1 build/boundaries`, `python3 tests/interfaces.py --minify --stress`, `python3 bench/density_capacity.py` and `python3 bench/sparse.py --rounds 1`. All seven sparse comparisons preserved raw colour and geometry. The sphere, room, thin-lens and global fog CPU/Metal relative linear L2 values were 0.00005036, 0.00000104, 0.00000030 and 0.00000040. Inspected the 320 × 200 and 160 × 120 PNGs and both half-float RGB EXRs. The five Blender script licences passed.
- Repeated `python3 tests/interfaces.py --region` and `MTL_DEBUG_LAYER=1 python3 tests/interfaces.py --fog` in both builds. Retained the earlier density animation tests. The new 2× region through a rotated, sparse RGB grid used negative velocity scale at frame 24.5, 8 spp, four stratified shutter samples from −1 to +1. Raw beauty, geometry and motion passes matched full-frame crops exactly on each backend. Geometry motion still describes surfaces.
- `make test-record`, `make test-cli-usd`, `make test-viewer` and `make test-blender` passed. The upstream viewer delivered 597 × 540 Metal frames at 32 spp, with live edits. Its optional PyOpenGL NumPy handler was unavailable. Blender 5.3.1 ran isolated animation, point cloud, cloth, hair and multilayer EXR checks. These are existing host regressions. No host volume exchange was exercised.
- With `WITH_ALEMBIC=1 WITH_FINDER=1`, ran `make test-app` and `make app-usd check-release-guide`, then `python3 tests/mac_app.py --foreground`. Both native desktop suites reached Galleria surface MCP replay. Kept the app window active for Edit menu history. The [illustrated gallery](MAC.md#fog-velocity-check) rendered Sunbreak frame 25 at 1024 × 576, 256 spp, Sparse Wisps, scale 1.5 and local Y 0.9375 m/s. The one-key drift and matched pair had identical raw colour and geometry. The original fade had different colour. The single-key render took 254 ms to first preview, 3.31 s GPU and 3.62 s total. Reversing velocity, removing it and undoing the edits passed.
- Ran `build/mote-render sequence` on the same shot with Auto selecting Dense at frames 1, 25 and 49 with geometry enabled, 256 spp, seed 42. Geometry was byte-identical to the original fade at frame 25. A separate 768 × 432, 128 spp range produced 49 distinct raw films. Each frame shifted by a further 1/6 cell without loss. Native `export-movie --codec h264` took 978 ms. Verified 49 frames at 24 fps and inspected five decoded frames.
- Compared the new endpoints and the unchanged midpoint fade with archived Preview 47 Fast frames. Raw geometry was identical. One pixel differed in RGB at frames 1 and 49, two at 25. Maximum channel difference was 0.000140. Repeated all three frames with `--hit-order stable --region 318 49 256 144`, covering both differing pixels at the original projection and 256 spp. Both binaries reproduced the fade byte for byte. Velocity agreed with both endpoints, changed the middle colour and retained identical geometry. Use [Stable](#stable-metal-hit-order) for exact forest comparisons.
- The new [guide](USER_GUIDE.md) contains 61 topics with 44 screenshots and 17 inspector help targets. Reviewed all 63 PDF pages including page 17 for velocity, checked outlines, both contents pages, text bounds, topic links and bundled PDF identity. The website guide build and 43 tests passed.

### Private Preview 48

The private arm64 app targets macOS 15.0. This is a deployment target, tested here on 27.4. It includes the portable OpenUSD helper, Alembic, Finder inspection, the Blender adapter and the PDF. The standalone deployment build omits layered OpenPBR and OpenEXR. Apple accepted the submission in 56.40 s with zero issues. Verified the stapled ticket, Gatekeeper, extraction, examples and signed portable USD round trips. Sunbreak Drift and Solstice Drift at frame 13.5 matched byte for byte between the layered and deployment CLIs for Metal beauty and geometry, 224 × 126, 32 spp, seed 42, Stable hit order and four shutter midpoints from −0.5 to +0.5.

In the extracted build the Sunbreak drift render at frame 25 took 280 ms to first preview, 3.46 s GPU and 3.82 s total. This was one 1024 × 576 render at 256 spp. The workspace search found 254 trees among 4,205 objects in 6.71 ms. Finder registration, sandbox handoff, inspection, Shortcuts, recovery, the 48-frame workflow and App Shortcuts replay passed. The extracted gallery reproduced the velocity checks, original scene CLI and MCP films, USD and USDZ sheet exports and the Print open, consent and relocated PNG workflow. Verified the final local copy with strict code signature validation, Gatekeeper and the bundled PDF comparison. Spoken Siri recognition was outside this test.

### Velocity limits

The renderer translates the supplied cells in straight lines and clips them at the local box. It does not simulate fluid forces. Fractional overlap can soften edges. A mismatched pair of keys can still show two features, and a convergent flow may reach the density guard between valid endpoints. The app edits the uniform velocity and the multiplier. Supply the optional individual cell vectors through scene data, the CLI or MCP. Motion preparation and packing run on CPU. Metal traces each evaluated field. No moving bounds, overlapping media, OpenVDB reader, time-varying velocity grid or volumetric motion pass.

## Thermal emission

30 December 2026 · Private Preview 49. The owner confirmed all Preview 48 checks. Apple M5 Max, arm64 macOS 27.4 (26D5036l), Xcode 27.3, Apple clang 21.0.0, Swift 6.4.4 and Python 3.13.12. [Method](DESIGN.md#thermal-emission) · [controls and agent example](INTERFACES.md#thermal-emission) · [desktop check](MAC.md#thermal-emission-check).

### Colour and transport

Ran `python3 bench/thermal.py --cie build/cie.csv --observer-only` using the pinned [CIE 1931 two-degree observer](DEPENDENCIES.md#temperature-reference) separately from the renderer. The benchmark integrates all 471 wavelengths at 1 nm intervals, normalises at 3000 K, and applies the same linear Rec.709 gamut rule. It compares the result with the compiled lookup at all 11,001 integer temperatures from 1000 to 12000 K. A first fit using analytic X, Y and Z gave about 6% relative RGB error at 1000 K. Keeping the integrated Y and using the Krystek chromaticity reduced this to 0.646%. The test caps both peak relative errors at 0.8% to leave room for rounding while catching the earlier failure.

| Quantity | Median | Worst | At 2200 K |
| --- | ---: | ---: | ---: |
| Linear RGB vector distance divided by reference norm | 0.1245% | 0.6687% at 1001 K | 0.0584% |
| Absolute relative Y error | 0.1042% | 0.6815% at 1001 K | 0.0796% |

This measures the source approximation under one observer and gamut rule. Exposure, display and the physical properties of a particular flame are outside that comparison.

- Ran `MTL_DEBUG_LAYER=1 python3 tests/interfaces.py --thermal` on the layered build and an isolated baseline targeting macOS 15 without OpenPBR or OpenEXR. The [reference](../tests/thermal.py) composes sources from back to front, independently of the forward transport walk. Used 16 × 16, 8 spp, seed 42, a nearly axial one-metre segment, absorption [0,0.4,1.2] per metre, manual RGB emission [0.02,0.04,0.08] and sky [0.11,0.16,0.31]. Checked a uniform 3000 K source, eight cells in both orders including unheated layers and an empty sparse field. Worst absolute channel error was 1.681 × 10⁻⁷ or less on both backends. The 3 × 10⁻⁶ bound covers FP32 source rounding, integration, accumulation and the small ray slant.
- Turned a four-cell box 90° about Z. The key moves 1 m/s along local X at 2 fps. The centre ray at frame 2 sees only sky. Four midpoints from frame 1 to 3 sample density 0.75, 0.25, 0 and 0. The ramp gives 3000 and 1800 K in the two lit samples. Replacing it with a fixed map gives 2200 K in both, even though the maximum occupied temperature at the playhead is 4000 K. The density-only and camera-track paths agree. Static evaluation at 1.25 replays the timed film exactly.
- Checked CLI and stdio MCP discovery, invalid combinations, disabled controls, resolved defaults, single-cell edits, five distinct revisions and byte-identical frozen replay on each backend. The [documented edit](INTERFACES.md#thermal-emission) at frame 25 matched the Solstice Heat scene exactly in raw colour and geometry at 128 × 80, 16 spp on Metal. Validation also distinguishes purely thermal emission at zero extinction from an inactive medium.
- Repeated `MTL_DEBUG_LAYER=1 python3 tests/interfaces.py --fog` and `python3 tests/interfaces.py --region` in both builds. The rotated, sparse hot slab over an emissive OpenPBR surface had maximum absolute channel errors of 2.529 × 10⁻⁷ Metal and 3.432 × 10⁻⁷ CPU in the layered build. The 2× region through moving, rotated RGB Wisps matched the full film crop on both backends at frame 24.5, four stratified shutter samples, 8 spp and Stable hits.
- `MTL_DEBUG_LAYER=1 python3 bench/density_capacity.py` filled every density cell and lit just the last one at 3000 K. A 16 × 16 film looked down the last XY column at 8 spp with zero extinction. The 64³ dense and fully occupied sparse buffers gave a maximum absolute error of 4.843 × 10⁻⁸ on CPU and Metal. MCP read the last two temperatures, turned off cell 262143, returned the exact white background and replayed the original revision. Also retained density-only paging and the 6.25%, 25% and 100% optical depth checks.

### Solstice temperature benchmark

Ran `python3 bench/thermal.py --before PREVIOUS/mote-render --cie build/cie.csv` with the matching Preview 48 executable and shaders. Frame 25, 24 fps, one key at 1, local Y velocity 0.18125 m/s, Wisps 64³ at scale 1.5, seed 42, geometry enabled. Uniform used 2200 K. The ramp covered 1200 to 2200 K across scaled densities 0 to 1. Both used strength 0.25.

CPU at 80 × 50, 16 spp and Metal at 480 × 300, 64 spp each reproduced the previous unheated frame with and without a disabled ramp. Geometry stayed fixed across modes. Uniform and ramp changed the raw image independently. Dense and sparse ramps were byte-identical. Alternated order in fresh Metal processes with one warm-up sweep and five measured sweeps. Values are medians. Render includes setup and readback. The table uses the run after the other suites finished. During two earlier runs alongside other tests, dense ramp GPU medians were 530 and 787 ms. These timings describe this machine and workload.

| Source | Grid bytes | GPU beauty ms | Load ms | Render ms |
| --- | ---: | ---: | ---: | ---: |
| No temperature | 1,048,576 | 404.542 | 12.446 | 522.905 |
| Uniform | 1,048,576 | 474.783 | 12.528 | 571.618 |
| Density ramp, dense | 4,194,304 | 625.475 | 13.508 | 724.440 |
| Density ramp, sparse | 638,976 | 853.056 | 14.996 | 967.132 |

The dense ramp added 3 MiB to the working field. Sparse stored 608 active tiles plus 4096 directory words. It saved 84.8% of the dense ramp's buffer but was slower on this scattering scene. Auto chose dense. These counts exclude scene copies, temperature inputs, temporary packing, allocator overhead and additional shutter poses.

### Ember and Sunbreak

- Generate the [Ember study](../fixtures/ember.py) with `python3 fixtures/ember.py > build/Ember.mote`. A sculpted 64³ density field rises from a copper bowl. Temperature spans 1700 to 3240 K over densities 0 to 1.18 with strength 11. Metal rendered 864 × 864 at 512 spp, seed 42, geometry, PNG and OpenEXR in 15.06 s render and 15.27 s total with other tests active. The half-float RGB peak was 13.89. Cell structure remains visible in the upper plume.
- Ran `build/mote-render sequence` and `export-movie` on the heated Sunbreak shot at 768 × 432, 96 spp, seed 42, Fast, raw, no AOVs. Checked all 49 distinct films, the 0 to 8 cell displacement and the 2200 K maximum at every frame. The H.264 movie was 49 frames at 24 fps, 2.042 s. Reviewed frames 1, 13, 25, 37 and 49. These are local renders.
- Replayed the extracted Sunbreak Heat and Solstice Heat scenes at frame 13.5 with four shutter midpoints spanning ±0.5 frame, 224 × 126. Also replayed Ember at 320 × 320. The development and portable CLI builds produced identical raw Metal colour and geometry for all three at 32 spp, Stable, seed 42.

### Cross-backend reflection check

Compared those three films with CPU renders before display conversion. Raw RGB relative L2 was 0.002679 for Ember, 9.56 × 10⁻⁶ for Solstice Heat and 3.36 × 10⁻⁷ for Sunbreak Heat. All instance, material and light IDs agreed. Two Sunbreak pixels had different triangle IDs. The other triangle IDs agreed.

The largest CPU to Metal difference in Ember was 0.4391 linear red at (142,229) on the copper bowl. At 320 × 320, masking all five surfaces with `mask: 0` left a relative L2 of 5.72 × 10⁻⁷ and a maximum channel difference of 1.82 × 10⁻⁵ or less. On the original scene `--region 134 221 16 16` gave relative L2 0.00861 at 32 spp and 0.00226 at 2048 spp. Peak channel difference fell to 0.07164.

As a control, [the benchmark](../bench/thermal.py) sets both endpoints to 3000 K and strength to 1 on the same region at 512 spp. Comparing that ordered cell integral with the original manual RGB source on **each** device gave relative L2 of 8.30 × 10⁻⁸ CPU and 1.81 × 10⁻⁷ Metal or less. Comparing CPU to Metal with manual emission alone gave 0.00225. This isolates a residual difference involving surface paths. The test does not establish its exact cause or guarantee matching glints across devices.

### Desktop and integration

- `make -j4 test` passed after updating both fog field inventories to include temperature. The original sphere, indexed room, thin lens and fog CPU to Metal relative linear L2 values were 0.00005036, 0.00000104, 0.00000030 and 0.00000040. Inspected both PNGs and checked their half-float RGB EXRs. Also ran `MTL_DEBUG_LAYER=1 build/boundaries`, `python3 tests/interfaces.py --minify --stress`, `python3 bench/sparse.py --rounds 1` and the source licence and MCP bundle checks.
- With `WITH_ALEMBIC=1 WITH_FINDER=1`, ran `make test-app`, `make app-usd check-release-guide` and `python3 tests/mac_app.py --foreground`. Both desktop runs reached Galleria surface MCP replay. The keyboard checks had a focused window.
- Ran `MOTE_GUIDE_GALLERY=1 MOTE_CAPTURE=1 python3 tests/mac_app.py --gallery`. At frame 25 in Sunbreak, adding a 1200 to 2200 K ramp with strength 0.25 to Drift changed colour while preserving geometry. Zero strength restored the original linear colour and geometry exactly. Undo restored the ramp and then removed it while retaining velocity. The development run took 6.09 s for the heated frame at 1024 × 576 and 256 spp.
- `make test-record`, `make test-cli-usd` and `make test-viewer` passed. Upstream Hydra delivered 597 × 540 Metal frames at 32 spp and live edits. The optional PyOpenGL NumPy handler was unavailable. The isolated Blender 5.3.1 `test-blender` run used the existing CLI and checked animation and final output. These are regression checks for the shared renderer. They do not establish host volume support.
- Reviewed the [illustrated guide](USER_GUIDE.md), 62 topics with 45 captures and 18 inspector help links. Checked all 64 PDF pages, page 18 in detail, text bounds, bookmarks, both contents pages, topic links, and byte identity in the signed app. The website build passed all 44 tests.

### Private Preview 49

Arm64, deployment target macOS 15.0, tested on 27.4. The portable app includes the OpenUSD reader, Alembic, Finder action, Blender adapter and PDF. Layered OpenPBR and OpenEXR are development options. Apple accepted the private Developer ID app in 57.31 s with zero reported issues. The 80,281,222-byte archive passed extraction, signature, stapling, Gatekeeper and example identity checks. No public binary release.

Repeated the gallery in the extracted app. First heated preview 1013 ms, GPU 9.65 s and total 10.51 s while other suites were active. Search found 254 trees among 4205 objects in 7.29 ms. Finder handoff, inspection, workspace, App Intents, Shortcuts, 48 workflow frames, USD export and Print checks passed. In the signed local window checked Add heat in a uniform box, then Drift and Add heat. Changed End · K to 2350 and observed live rendering. Undo restored 2200, then removed heat and velocity separately.

### Thermal limits

One local box, one linear remap or fixed cell temperatures. Density-driven heat follows moving density. Independently supplied temperatures remain in box coordinates. No fluid or combustion simulation, spectral emission, direct volume light sampling, external volume grid importer or host volume translation. The extra GPU work is sensitive to cell count, scattering, view and tile layout. The 64³ grid can show steps in bright regions.

## OpenVDB import

30 December 2026 · Preview 50 · Apple M5 Max, arm64, macOS 27.4 (26D5036l), Xcode 27.3 (27C47), Apple Clang 21.0.0, Swift 6.4.4 and Python 3.13.12. See the [reader pins and licence review](DEPENDENCIES.md#openvdb-reader), [conversion method](DESIGN.md#openvdb-conversion), [interface](INTERFACES.md#openvdb-import) and [desktop procedure](MAC.md#openvdb-check).

### Grid verification

Built the static SDK with `JOBS=12 bash tools/build_openvdb.sh` and the separate C++20 reader with `make build/mote-vdb`. The reader links only system libraries on this machine. No Blender, host or OpenVDB runtime installation is needed to use the packaged reader. The host-free renderer still builds without the optional SDK. A CLI copied without its reader gave an actionable error for .vdb.

- `make test-openvdb` and `MTL_DEBUG_LAYER=1 python3 tests/interfaces.py --vdb` passed. Repeated the suite in the isolated portable checkout without the layered material or EXR SDKs. [Original fixtures](../fixtures/volume.cpp) use the pinned upstream writer. The independent reference specifies native cells and the expected box without using a VDB decoder. It shares the preview camera, lights and hidden framing mesh.
- Plume’s active indices run from (−2,−1,2) to (0,0,3). After 2, 3 and 4 metre voxel spacing, a 90° Z rotation and translation, the box centre is (7.5,−4,20) with local sizes (6,6,8) m. Its three nonzero values are 0.25, 0.75 and 1.5. At 96 × 60, 32 spp, seed 42, direct and native linear RGBA matched byte for byte on each backend. CPU versus Metal RGB relative L2 was 4.79316 × 10⁻⁷.
- Switching to the reflected double grid, Z up and centimetres reversed X into [0.5, 0.125] with −90° X rotation. Two constant active tiles around an empty tile represented 1,024 active voxels. Reducing 65 cells to 64 retained the reference integral of 6 within 10⁻⁶. Exact refused reduction. Oversize input and bounds, invalid values, nonzero inactive data or background, empty and zero fields, vector and level-set fields, shear, frustum and truncated input all failed.
- Launched the generated Scene MCPB and a separate server with `--vdb-grid`. Verified control discovery, defaults, non-default readback, bad edits, dry run and a new revision. Removing the source did not change replay. Both Metal films matched CLI output exactly.

### Nimbus benchmark

Generated with `build/vdb-fixtures build/guide-cache` then ran `python3 bench/openvdb.py`. Nimbus was 457,027 bytes in this run. The active bounds span 103 × 58 × 72 with 92,369 active voxels. Fit produced a 64 × 58 × 64 field in a 5.665 × 3.19 × 3.96 m box. The 1,539,605-byte native snapshot includes 60,049 occupied cells. The automatic render layout was dense at 950,272 bytes. This example demonstrates supported conversion, not large production cache throughput.

| Development build | Measurement |
|---|---:|
| CLI import wall, five processes | 193.34, 193.19, 193.76, 190.16, 184.07 ms |
| Median import and peak RSS | 193.19 ms, 23.2 MiB |
| Separate reader invocation | 72.06 ms, 17.4 MiB |
| CPU direct, snapshot, repeated snapshot | 530.43, 450.93, 455.64 ms |
| Metal direct, snapshot, repeated snapshot | 282.45, 200.16, 185.61 ms |

Import includes process launch, validation and report output. RSS is the maximum reported by macOS `/usr/bin/time -l`, not a sum of simultaneous processes. Render rows use CLI render_ms at 192 × 120, 64 spp and seed 42. Runs overlapped other checks. Direct, saved and repeated frames were byte identical within each backend. Between CPU and Metal, raw RGB relative L2 was 0.00136713 in both development and portable builds. This is a stochastic scattering comparison, separate from the analytic spatial check. A tighter crop made by scaling both film vectors by 0.62 rendered on Metal at 960 × 600, 2,048 spp in 32.24 s under load. EXR readback verified 576,000 RGB pixels, peak 2.44141 and maximum half quantisation error 0.000976562.

### Preview 50 desktop

`BLENDER=/unavailable MOTE_CAPTURE=Volume python3 tests/mac_app.py --vdb build/guide-cache/Nimbus.vdb` passed. The sheet waited for Load Preview. Conversion was 194.66 ms before the 128 spp sheet preview. Exact blocked a stale import, centimetres changed the height by a factor of 100 and Reset recovered the original dimensions. Import Scene delivered 960 × 600, 32 spp on Metal in 174.02 ms, first preview 94.45 ms and GPU 146.57 ms. The desktop timing includes different work from the CLI benchmark.

The additional three-axis test reduced a 67 × 69 × 71 span with one constant tile and a distant voxel to 64³. The integral of 386 was preserved to within 10⁻⁵ and the field retained the 90° Y rotation. A named field with no default density opened via the startup option. A separate mixed file kept its vector field out of the scalar import. Paged transfer of Nimbus after deleting its source preserved the original snapshot bytes. An MCP edit to half density rendered identically to the equivalent native document.

Ran `make test` from the root, including the sphere, indexed room, OpenPBR, CLI, MCP and licensing checks. Reviewed the two control PNGs and the EXR readbacks. `make test-alembic`, `python3 tests/interfaces.py --thermal`, `python3 tests/interfaces.py --fog-velocity`, `make test-cli-usd` and `make -j5 test-record` passed. The final dome CLI half versus upstream usdrecord float RGB relative L2 was 0.00021261. These checks cover existing interoperability, not VDB translation by Hydra.

With `WITH_VDB=1 WITH_ALEMBIC=1 WITH_FINDER=1`, the development window suite passed via `make test-app`. Ran `MOTE_GUIDE_GALLERY=1 MOTE_CAPTURE=1 python3 tests/mac_app.py --gallery` with real gallery frames and compared Sunbreak, Alpenglow and Drift with CLI and MCP. A window capture initially missed the image sequence sheet. A complete rerun passed. The updated guide covers 63 topics with 46 illustrations, 19 in-app help targets and 65 PDF pages. Reviewed the rendered pages and checked text bounds, bookmarks and links. The website’s 45 tests passed after updating the expected Finder badge.

### Private Preview 50

The arm64 build targets macOS 15.0 and was exercised on 27.4. The package contains the standalone reader, its seven notices, the portable USD reader, Alembic, the Finder action, Blender adapter and the verified guide. The test ZIP includes Nimbus and Two Fields, the latter a copy of the original Plume grid fixture. Signing used Developer ID. Apple accepted the private build in 55.16 s with zero issues. Verified stapling, deep signatures, Gatekeeper, the guide and notices after extracting the 82,875,335-byte archive. No public binary release.

`make -j5 WITH_VDB=1 WITH_ALEMBIC=1 WITH_FINDER=1 app-usd check-release-guide` and `python3 tests/mac_app.py --foreground` passed, including displayed images, edits, native save and reopen controls, and app versus CLI and MCP replay. `make -j4 test-viewer` delivered 597 × 540 and 1196 × 798 Metal colour at 32 spp in upstream Hydra. These are regression checks for the existing viewer and document paths.

The extracted app’s Nimbus test took 342.13 ms to convert. At 960 × 600 and 32 spp it rendered in 217.98 ms including 137.29 ms GPU time. `bench/openvdb.py` with the isolated CLI and `--reader` pointing to the extracted helper verified equal grid values and report data. That helper took 182.01 ms and 17.4 MiB on a separate invocation. The portable CLI used its own adjacent reader for the five imports, with a median of 329.37 ms and peak RSS of 22.1 MiB. Import wall times varied across runs. No speed comparison between signing modes is intended.

The extracted build passed the workspace, 15 Finder document types with three aliases, frame, range, 48-frame workflow and App Shortcuts replay checks. The command tests exercise the intents directly. Spoken recognition and actual Finder interaction are separate manual checks.

### OpenVDB limits

One static density field with bounded source and output dimensions. No channel registration, cache sequence, sparse streaming, direct GPU tree traversal or DCC volume translation. Use trusted files. A process watchdog cannot prevent all allocations inside the decoder. Exact preserves the grid resolution, not double precision. Fit preserves integrated density to rounding and does not promise unchanged optical depth along a given ray. User validation with third-party assets and testing on the deployment minimum remain open.

## OpenVDB channels and sequences

30 December 2026 · Preview 51 · Apple M5 Max, macOS 27.4 (26D5036l), Xcode 27.3 (27C47), Apple Clang 21.0.0, Swift 6.4.4 and Python 3.13.12. Same [optional reader and licence pins](DEPENDENCIES.md#openvdb-reader) as Preview 50. The previous density-only limits describe that build. See [current controls](INTERFACES.md#openvdb-sequences) and [conversion](DESIGN.md#openvdb-conversion).

### Channel and frame references

Ran `make build/vdb-fixtures build/mote-vdb build/mote-render`, `build/vdb-fixtures build/guide-cache`, `MTL_DEBUG_LAYER=1 make test-openvdb`, `BLENDER=/unavailable MTL_DEBUG_LAYER=1 python3 tests/interfaces.py --vdb` and `make test-alembic`. Also ran the volume suite in an isolated macOS 15.0 deployment build. Direct Plume and the independent hand-built box matched on each backend, with relative linear RGB L2 4.79316 × 10⁻⁷ between CPU and Metal.

- **Heat.** Tested Kelvin, normalized endpoints, cold holes, inactive data, non-finite and out-of-range values. Ember has one 3000 K voxel in a constant density tile. Combining it with a cold voxel gave exactly half the original RGB and a representative 3000 K. A separate test rejects negative radiance.
- **Velocity.** Ash uses a reflected basis with pitches 2, 3 and 4. At centimetre scale, −2 source voxels/s along X gave +0.04 local m/s. Signed scale, fractional fps, negative frame origin, offsets, staggered vectors and transform mismatches are covered. Kept base velocities addressed after density offsets.
- **Timing.** Ash and Wake at frames 1 and 49, 24 fps, give 0.5 hot mass from each side and 0.25 cold mass at the centre at frame 25. The test checks 1.25 density, 2500 representative K and the independently weighted linear source to 10⁻⁶ relative. Checked an empty middle frame, hold, exact CPU and Metal baked-frame replay, a changed four-slice shutter and exact repeated shutter film. The stdio test freezes the files, removes both originals and checks invalid edits, discovery, resolved keys, dry run, exact revision bytes and Metal RGBA.

### Cinder benchmark

`python3 bench/vdb_motion.py` reads the original five-file study with density, normalized temperature from 1200 to 3200 K, strength 2 and optional world velocity. The sequence uses four-frame spacing at 24 fps. Median import includes process startup, the helper and JSON output over three runs. Two independent CLI renders per backend use 192 × 120, 64 spp and seed 42. Raw RGBA repeated exactly per backend. Compare RGB before display mapping. Measurements include concurrent development work.

| Case | Time | Snapshot bytes | Import ms | CPU ms | Metal ms | Relative L2 |
|---|---:|---:|---:|---:|---:|---:|
| Temperature | static | 341,862 | 63.77 | 344.81 / 383.66 | 144.50 / 144.28 | 4.47 × 10⁻⁶ |
| Heat + velocity | 4.5 | 1,027,739 | 164.22 | 534.65 / 528.41 | 177.50 / 174.78 | 4.35 × 10⁻⁶ |
| Five files | 8.5 | 5,141,846 | 547.82 | 445.76 / 457.25 | 262.23 / 248.76 | 7.52 × 10⁻⁶ |

`python3 bench/vdb_scale.py` cycles the same five sources to isolate sample-count costs. Single-run wall time and maximum resident set size from macOS time -l, measuring each command separately. Draw is a fresh Metal CLI process through complete raw output at frame 1 with the same film settings. Process peaks can overlap. Do not add these figures or treat them as GPU allocation measurements.

| Samples | Reader ms / MiB | Import ms / MiB | Draw ms / MiB | Scene bytes |
|---|---:|---:|---:|---:|
| 1 | 46.08 / 22.25 | 127.88 / 22.30 | 178.74 / 37.83 | 1,027,739 |
| 5 | 190.89 / 65.17 | 465.53 / 64.88 | 244.27 / 65.62 | 5,141,843 |
| 13 | 428.50 / 147.22 | 1148.82 / 147.33 | 417.16 / 120.75 | 13,365,527 |

The first films at 5 and 13 samples were byte-identical. At 35 × 42 × 26 cells per sample, 14 would need 535,080 cells. The reader rejected it with no scene on stdout. This exceeds the aggregate budget even though 14 is under the 16-file maximum. The 13-key document exceeds the default 8 MiB agent limit. Retain explicit operator opt-in. The one-file `python3 bench/openvdb.py` Nimbus control imported in a median 144.06 ms with exact direct, frozen and repeat film per backend. CPU/Metal relative L2 was 0.00136713.

### Cinder desktop

`BLENDER=/unavailable MOTE_CAPTURE=1 python3 tests/mac_app.py --vdb build/guide-cache/Cinder-01.vdb` exercised the real import window. Rejected a normalized file as Kelvin, chose the correct mapping, added the remaining four files, changed spacing and accepted the shot. Initial conversion took 302.24 ms. At 960 × 600 and 32 spp, frames 1, 8.5, 17 and 8.5 took 254.44, 264.22, 252.02 and 226.67 ms. The repeated subframe was exact. Removing heat and velocity removed the matching key fields. Nimbus passed Load Preview, Exact rejection, stale import rejection, centimetres, reset and render.

For a separate finished example run `python3 fixtures/cinder.py > build/Cinder.mote`. Both builds produced the same 5,094,753 bytes. This variant uses 1100–2520 K, strength 106, a darker rig, depth of field, 240 deterministic embers and a four-pose half-frame shutter. Frame 9 at 720 × 900, Metal, seed 42, 1024 spp and `--format all` took 11.207 s render time. Inspected the PNG. The half EXR readback reported peak 5.15625 and maximum quantisation error 0.001786.

The packaged Scene MCPB launched against this .mote file. At frames 1, 9 and 17, 128 × 160, 32 spp, seed 42, both native backends matched their respective CLI films byte for byte. CPU/Metal relative linear RGB L2 was 1.70 × 10⁻⁶, 1.33 × 10⁻⁶ and 2.72 × 10⁻⁶. All three Metal films differed.

### Preview 51 checks

Ran `make -j6 WITH_ALEMBIC=1 WITH_VDB=1 WITH_FINDER=1 app-usd build/mote-render`, then `MOTE_GUIDE_GALLERY=1 MOTE_CAPTURE=1 python3 -u tests/mac_app.py --gallery`. A preset sheet capture failed in the first run. The complete rerun passed with all images and exact gallery film replay against the CLI and MCP. The guide includes the new Cinder window and refreshed Grid tab. Ran `python3 tools/guide.py`, `make check-guide`, PDF text and link checks and visual review of all 66 pages. The companion site passed 46 tests after importing the 64 topics and 47 illustrations.

The first broad run caught the obsolete list of thermal properties, and the guide check caught a conditional Help link. Added explicit coverage for the radiance field, invalid edits, resolved transport mode and both link destinations. Reran `make test` from the root. It passed the original sphere and indexed room, OpenPBR furnace, interface, motion, thermal, licensing and delivery tests. Inspected both PNGs and half EXR readbacks. Peaks were 3.48438 and 10, maximum rounding errors 0.000975132 and 0.00389194. With the pinned observer, `python3 bench/thermal.py --cie build/cie.csv --observer-only` gave maximum relative errors of 0.006687 RGB and 0.006816 luminance. `python3 bench/fog_velocity.py --capacity-only` matched the independent half-cell film for the 64³ control and replayed the MCP edit and original.

`make -j5 WITH_ALEMBIC=1 WITH_VDB=1 WITH_FINDER=1 test-app` passed. The final development Cinder window rerun took 336.11 ms to import and 191.05 / 188.72 ms for the repeated subframe. `make -j5 WITH_ALEMBIC=1 WITH_VDB=1 WITH_FINDER=1 app-usd check-release-guide` passed the bundled PDF comparison and both launchers. Signed portable USD replay and static export passed. Apple accepted the private arm64 build with zero issues. The stapled ZIP passed Gatekeeper and file comparisons after extraction.

The full `python3 tests/mac_app.py --foreground` run with the development USD helper passed. `make -j4 test-cli-usd` passed, including texture freeze, colour edits and native playback. Both baseline and layered OpenVDB suites accepted 16 small files with an origin of −64 and rate 30000/1001 and rejected file 17. The extracted reader repeated the 1/5/13-sample test and 14-sample budget rejection.

On the extracted app, Nimbus took 82.28 ms to import. Cinder took 279.95 ms with the same five samples. Frames 1, 8.5, 17 and 8.5 at 960 × 600 and 32 spp took 104.38, 94.67, 95.89 and 96.91 ms. The repeated image matched exactly. `bench/openvdb.py`, `bench/vdb_motion.py` and `bench/vdb_scale.py` verified the extracted reader against the portable CLI. The five-sample import median was 413.85 ms and the CPU/Metal relative L2 at time 8.5 was 7.52 × 10⁻⁶. Seven reader notices matched the pinned build. Workspace, Finder registration, sandbox handoff and inspection, frame and range actions, workflows and App Shortcuts passed. These checks do not assess spoken Siri recognition.

### Volume limits in Preview 51

The CPU stages, decodes and resamples the whole sequence before rendering. The renderer retains fixed resolution, one medium and one common transform. Velocity is piecewise constant per key and cannot follow changing trajectories between samples. Lost outflow never returns and a density above 16 after motion is an explicit error. The density-weighted RGB merge cannot retain the spatial ordering of sources inside a coarse cell. No staggered face sampling, fluid simulation, sparse file streaming, volume export or DCC volume translation. Tests use authored files and the development OS. Production simulations and execution on macOS 15 remain unverified.

## Sparse OpenVDB transfer

30 December 2026 · Source after private Preview 51 · Same M5 Max, macOS 27.4, Xcode 27.3 and [reader libraries](DEPENDENCIES.md#openvdb-reader) as the [Cinder benchmark](#cinder-benchmark). No public scene or control changes. The signed Preview 51 archive retains its original dense transfer.

### Import measurements

Ran `python3 bench/vdb_scale.py --cli NEW/mote-render --before BEFORE/mote-render` three times with isolated arm64 macOS 15 deployment builds, no layered SDK and no optional EXR. BEFORE used the Preview 51 implementation. Both builds had their own reader and shader sources. Same 35 × 42 × 26 Cinder fields, normalized temperature, strength 2, world velocity, one-frame spacing, first frame at 192 × 120, 64 spp and seed 42. Each row reports median wall time and median peak resident size from macOS time -l. The import command includes staging, its child reader, validation and writing a complete scene. Each peak is a single-process measure. Reader and parent lifetimes can overlap.

| Samples | Earlier import ms / MiB | New import ms / MiB | New reader ms / MiB | Transfer bytes | New draw ms / MiB |
|---:|---:|---:|---:|---:|---:|
| 1 | 111.71 / 22.27 | 94.46 / 18.95 | 28.42 / 18.52 | 691,711 | 140.00 / 36.55 |
| 5 | 420.27 / 64.89 | 333.48 / 52.06 | 93.85 / 51.94 | 3,471,823 | 225.52 / 64.41 |
| 13 | 1060.13 / 147.64 | 824.87 / 109.14 | 223.60 / 109.11 | 9,026,083 | 400.22 / 119.52 |

At 13 samples import time fell by 22.2% and peak resident size by 26.1%. The earlier first draw took 403.71 ms at 119.47 MiB. This test shows savings on import. It provides little evidence of a difference in rendering speed.

The 13-key scene still takes 13,365,527 bytes and exceeds the default MCP document budget. Dense .mote decoding and GPU work are unchanged. Preserve the 524,288-cell cap. Fourteen copies still failed with empty stdout. The reader holds all input trees during inspection and releases each one after converting its sample. [Representation and checks](DESIGN.md#sparse-openvdb-transfer).

### Replay and desktop checks

Every saved scene and first Metal film matched the earlier implementation byte for byte. At four-frame spacing the full 13-key report and the CPU and Metal films at 1, 8.5 and 49 also matched their respective originals at 128 × 80, 32 spp and seed 42. The three times produced distinct images per backend. A separate mixed-version check used the new importer and the earlier dense helper. It produced the same 13,368,016-byte report. `python3 bench/vdb_motion.py --reader build/mote-vdb` retained 7.52 × 10⁻⁶ relative linear RGB L2 at 8.5 and exact repeats per backend. `python3 bench/openvdb.py` reproduced the Nimbus control.

Ran `MTL_DEBUG_LAYER=1 make test-openvdb` with the layered SDK and `make test-openvdb` in the plain build. Cold → Ember → Cold compared the compact response with direct dense output for every field, including reduced radiance, vector holes and completely empty endpoints. A local test reader supplied duplicates, reversed, negative, out-of-bounds, Boolean, fractional and text indices, a truncated density array, bad dimensions and excess occupancy. Each failed before scene output. `make -j6 test`, `make test-cli-usd test-alembic` and `make WITH_VDB=1 WITH_FINDER=1 WITH_ALEMBIC=1 app-usd check-release-guide` passed. Inspected the sphere and room previews and EXR headers. Half-float readbacks passed at peaks 3.48438 and 10.

The signed Preview 51 file picker also opened Cinder-01 and selected 02–05 together. Choosing Kelvin for normalized input blocked import. Normalized 1200–3200 K, strength 0.25 and vel unlocked the shot at 24 fps. The timeline covered 1–17 at spacing four. The inspector at frame 10 reported 38,220 temperatures and 38,220 vectors after the 960 × 600, 32 spp Metal render. After an initial window inspection timeout, confirmed the separate finished scene visually in the signed preview. The window showed the plume, a 240-particle system, a 1–17 timeline at 24 fps and frame 9 complete at 720 × 900, 32 spp, Metal, 0.35 s. See the [1024 spp CLI render and MCPB tests](#cinder-desktop).

The optimized development app passed `BLENDER=/unavailable python3 tests/mac_app.py --vdb build/guide-cache/Nimbus.vdb` and the Cinder-01.vdb variant. Three additional Cinder runs with the upstream USD helper took 181.69, 186.67 and 198.78 ms to convert the five samples. Separately, from accepting the prepared import to the first presented beauty drawable took 469.63, 466.37 and 475.85 ms. This interval includes workspace preparation. It excludes the preview sheet and its conversion. The app revisited 8.5 after frame 17 at 960 × 600, 32 spp, with identical RGBA in each run.

The full development window rerun via `make WITH_ALEMBIC=1 WITH_FINDER=1 WITH_VDB=1 test-app` timed out waiting for the Edit menu key window. The initial foreground retry timed out waiting for Sunbreak presentation. Both suites had passed on the original Preview 51 build.

After the other tests finished, the development app with the USD helper completed Sunbreak at 1024 × 576 and 256 spp in 6.11 s in a direct launch. The automated window check still timed out waiting for the final Metal drawable. The isolated foreground launch and a fresh control run against the unchanged signed Preview 51 app also timed out there. The control completed the same render in 7.55 s. The timeout is reproducible without the transfer change. The cause remains open. Keep the key-window and final-presentation assertions intact for a repeat on an active desktop.

A subsequent direct launch showed the full forest in the viewport. The display callback passed at 256 spp with 406.17 ms to first drawable and 6071.43 ms to render Sunbreak. The suite reached Reeds and timed out waiting for native Edit menu focus.
The final isolated `python3 tests/mac_app.py --foreground` retry also reached OrbitHistory and timed out on the Edit menu key window. The original Preview 51 suite passed this step. The sparse-transfer change has no edits to the menu or undo code.

## Staggered velocity and flame masks

30 December 2026 · Private Preview 52 · Apple M5 Max, macOS 27.4, Xcode 27.3, Python 3.13.12. [Same pinned OpenVDB reader](DEPENDENCIES.md#openvdb-reader). No new library or external sample. The helper reconstructs velocities and bakes unit-strength masked RGB at import. CPU and Metal use the existing [thermal transport](DESIGN.md#face-velocities-and-flame-masks) and shutter samples. The preview also includes the [sparse transfer change](#sparse-openvdb-transfer).

### Reference checks

Ran `MTL_DEBUG_LAYER=1 make test-openvdb` with the layered renderer and `make HAVE_EXR=no test-openvdb` with a clean macOS 15 deployment build. Both passed [the new controls](../tests/vdb_faces.py) and the earlier volume checks.

- A Vec3D slab has zero entering X velocity, 2 m/s leaving and unrelated Y and Z components on that face. Auto recovered (1,0,0). At frame 13, 24 fps, the original unit mass split equally between the starting cell and its neighbour. Reversing the sign selected the other neighbour. A manually centred read remained stationary. Auto changed per key with mixed tags. With reflected pitches (−2,3,4), Z up and centimetre index units, the three-axis case gave (−0.04,−0.03,0.12) m/s in the local box.
- In the 128-to-64 Fit case the two source densities 1 and 3 had reconstructed speeds 3 and 6. The output speed was 5.25 and the 3000 K mask values 0.25 and 0.75 yielded 0.625 unit luminance. The final cell used an absent face as zero. Its density remained 0.5 with zero radiance. Invalid masks, scalar staggering, duplicate channels, missing dependencies and invalid layout names failed.
- At 80 × 48, 64 spp, seed 42, the moving slab with a quarter mask at strength 4 matched a manually centred, unmasked 3000 K reference at strength 1 byte for byte on each backend. Four midpoint slices across one frame changed the film and still matched that reference. A 2400 K edit also changed the film. MCP 0.27.0 reproduced the CLI snapshot and Metal film after deleting the input. Five frozen Beacon files passed preflight, paged revision retrieval and exact Metal replay at 8.5, 96 × 60, 32 spp, seed 42 under the default 8 MiB revision cap.

### Beacon benchmark

Generate `build/vdb-fixtures build/guide-cache`, then run `python3 bench/vdb_motion.py --beacon`. Each import is the median of three whole CLI runs including JSON output. All cases use a 35 × 42 × 26 field. Render times are two fresh runs at 192 × 120, 64 spp, seed 42. Repeated reports and raw films within a backend matched exactly.

| Fields | Frame | Import ms | CPU ms | Metal ms | Linear RGB relative L2 |
|---|---:|---:|---:|---:|---:|
| Normalized temperature and faces | 4.5 | 114.38 | 359.92 / 357.82 | 152.72 / 143.82 | 4.94e−6 |
| Flame alone at 3000 K | static | 80.74 | 371.82 / 367.80 | 157.24 / 146.74 | 4.66e−6 |
| Temperature, flame and faces | 4.5 | 146.82 | 312.02 / 319.36 | 147.44 / 145.32 | 5.17e−6 |
| Five keys, four-frame spacing, all fields | 8.5 | 529.39 | 495.50 / 493.31 | 332.73 / 328.63 | 4.95e−4 |

The mask changed the Metal image by 0.08713 relative L2 with temperature and motion held fixed. The larger five-key CPU/Metal difference repeated. The three largest channel deviations contributed 91.43% of squared error with peak absolute error 0.01982. Switching Metal to seed 43 changed the image by 0.19170 relative to the CPU norm. This is a noise comparison, not a proof of equal paths. The 7,727,716-byte five-key scene retains RGB for every cell. More keys can exceed the MCP cap before reaching the native cell budget. There is no standalone emission without density, live mask layer after import, flow solver or support for misaligned grids.

Ran `python3 bench/openvdb.py`, `python3 bench/vdb_motion.py` and `python3 bench/vdb_scale.py --before BEFORE/mote-render` with the previous reader and shaders. Nimbus median import was 157.63 ms. Cinder five-key median was 344.11 ms and linear RGB L2 was 7.52e−6. One, five and thirteen Cinder samples retained exact earlier snapshot and first film bytes. The thirteen-key shot also matched both earlier backends at frames 1, 8.5 and 49 with spacing 4. Only the predicted metadata and defaults were added to the report. Fourteen samples still failed before output.

### Beacon shot and packaging

Run `python3 fixtures/cinder.py --beacon > build/Beacon.mote` then `build/mote-render render build/Beacon.mote --time 9 --backend metal --spp 1024 --seed 42 --format all --output build/beacon-still`. The 720 × 900 four-slice shot uses 240 moving sparks, 1100–2520 K masked light, strength 192 and two suns. Metal rendered in 7960.04 ms. The PNG and PIZ half RGB EXR were checked, peak 5.15625 and maximum half conversion error 0.00157. The extracted Scene MCPB matched the CLI exactly on each backend at 128 × 160, 32 spp, seed 42. CPU/Metal relative RGB L2 at frames 1, 9 and 17 was 2.34e−6, 2.43e−6 and 2.39e−5.

The root `make test`, a clean standalone `make -j4 HAVE_EXR=no test` targeting macOS 15, `make test-cli-usd test-alembic`, `python3 tests/licensing.py` and `make -j5 WITH_ALEMBIC=1 WITH_VDB=1 WITH_FINDER=1 app-usd check-release-guide` passed. Room, lens and fog relative linear L2 were 1.04e−6, 3.0e−7 and 4.0e−7. Both source MCPBs, 21 help destinations, 65 topics, 67 PDF pages, all bookmark targets, page links, text bounds and rendered pages were checked. The separate website suite passed 47 tests.

With `BLENDER=/unavailable MOTE_CAPTURE=1 python3 tests/mac_app.py --vdb build/guide-cache/Beacon-01.vdb` the five files took 359.18 ms to import and 463.77 ms from acceptance to first drawable. The sheet checked flame alone, switching to a temperature map, a forced layout and automatic detection after removing and reselecting velocity. The 960 × 600, 32 spp renders at 1, 8.5, 17 and 8.5 took 258.05, 247.27, 235.54 and 242.42 ms, with exact subframe replay. Nimbus and Cinder also passed. The automated sheet supplies file URLs directly. The development gallery passed the Sunbreak, Alpenglow and Drift app, CLI and MCP comparisons.

The Apple silicon package targets macOS 15.0. The private Developer ID build passed portable USD replay and export, Apple notarisation (57.54 s), stapling and Gatekeeper. The extracted app passed workspace, Shortcuts frame and range, 48-frame workflow, App Shortcuts, Finder registration, sandbox handoff and inspection. All three volume window tests passed. Beacon import took 599.69 ms and acceptance to first drawable took 659.27 ms. The 8.5 render and revisit took 258.31 and 231.33 ms and agreed exactly. These were separate launches during other tests, not a speed comparison. Repeated `bench/openvdb.py`, `bench/vdb_motion.py` and its `--beacon` variant with the standalone CLI and `--reader` pointing to the extracted helper. All compared arrays matched, including per-key masked RGB. The checked live site had the same HTML, images, downloads and PDF at both addresses. A search for flame_kelvin followed by Return selected topic 40.

The full development suite with the USD reader passed via `python3 -u tests/mac_app.py --foreground` after an initial Edit menu key-window timeout. Two manual attempts interacted with a view-history comparison and a preset sheet. Both runs were discarded. The clean rerun used only window activation at Reeds, leaving the test to perform all menu actions. The 256 spp drag took 428.95 ms and native undo and redo took 236.36 and 217.31 ms. Both view-history tests passed, including the unedited orbit and exact hair replay. The last Galleria material render matched CLI and MCP. The separate `make WITH_ALEMBIC=1 WITH_VDB=1 WITH_FINDER=1 test-app` run passed with the same focus assistance. Restored the USD helper and repeated `app-usd check-release-guide`. See [desktop focus](MAC.md#edit-menu-focus-in-desktop-checks).

In `build/Preview 52` the extracted files matched the ZIP. Code signature, stapler ticket, Gatekeeper and bundled PDF checks passed. With the extracted bundle, the Sunbreak, Alpenglow and Drift gallery matched CLI RGBA and geometry and MCP RGBA. The window suite also passed both USD shot modes and the separate Finder Print launch. Test on macOS 27.4 only. No release binary was published.

For a local motion review, rendered 65 distinct Beacon frames at quarter-frame intervals from 1 to 17 inclusive. Use a four-slice midpoint shutter spanning −0.0625 to +0.0625 frames, 576 × 720, Metal, 192 spp, seed 42. The summed render time was 121.98 s under mixed load. All 65 half EXR checks and shutter reports passed. FFmpeg 9.1 encoded the PNGs as silent H.264 at 24 fps for fourfold slow motion. The verified decode contained 65 frames and ran for 2.708 s. This file is separate from the private app archive.

## Immersed solid references

30 December 2026 · M5 Max · Next boundary work after the [Beacon checks](#staggered-velocity-and-flame-masks). In `tests/boundaries.mm`, use a 32 × 32 pinhole plate, 256 spp, no roulette and the independent normal-incidence slab recurrence. Run `make build/boundaries` then `MTL_DEBUG_LAYER=1 build/boundaries`. The full boundary executable took 19.51 s on the development build and 18.41 s on the clean arm64 build with validation enabled, alongside other work. All prior thresholds are unchanged.

Two smooth shells with indices 1.5 and 1.25 displace the four middle cells of an eight-cell, two-metre grid with densities 1, 2, 80, 80, 80, 80, 3, 4. At extinction 0.6 per metre, the direct beam samples 2.5 density-metres outside glass. The internal high-density cells cannot attenuate the beam. Starting 0.125 m inside the core on the camera side or clipping to that point leaves 0.75 density-metres behind the glass. Scale the existing slab tolerance by the known Beer factor and reserve 2e−6 absolute error for endpoint offsets. A separate enclosing grey box covers the whole finite beam with up to ten events including internal reflections.

| Blue channel | Analytic | Sphere CPU / Metal | Closed mesh CPU / Metal |
|---|---:|---:|---:|
| Dense or sparse exterior | 0.20225185 | 0.20196657 / 0.20196657 | 0.20196663 / 0.20196700 |
| Clip to core or move the eye | 0.94853775 | 0.94853514 / 0.94853514 | 0.94853723 / 0.94853723 |
| Ten events in uniform exterior | 0.49891613 | 0.49826574 / 0.49826574 | 0.49826597 / 0.49826689 |

**Experimental global medium.** The shipping check still rejects glass in global fog. In an isolated test build only, allowed validated smooth shells in an unbounded grey atmosphere. With the same plate at 512 spp and zero albedo, the ten-event transmission mean was 0.49841686 on the CPU against 0.49891613. With the near plane 1.625 m from the eye, beyond both shells and 0.375 m before the emitter, the old global convention counted two full metres. The mean was 0.30277061 against 0.79851622 for the visible segment. In a second trial starting atmospheric flights at the near plane, both devices measured 0.79782677. Both shapes passed this and two earlier plane positions. These experiments demonstrate a difference between the existing global convention and local clipping. They do not establish immersed scattering, shadow connections, lens support or general media overlap. Keep the guard and resolve the [camera convention](DESIGN.md#camera-and-light-extensions) before enabling that combination.

## Global fog and glass

30 December 2026 · Preview 53 · Apple M5 Max, macOS 27.4, Xcode 27.3, Apple Clang 21, Swift 6.4.4, Python 3.13.12. The [Atmosphere study](../fixtures/atmosphere.py) and [interface instructions](INTERFACES.md#global-fog) cover the Mac app, CLI and MCP 0.28.0. No new sampling dimensions, dependencies or shader buffer fields.

### Optical references

Ran an isolated trial before changing scene validation, then `MTL_DEBUG_LAYER=1 build/boundaries` and the integrated tests. For each of a sphere pair and a mirrored convex mesh pair, the 32 × 32 axial probe has an outer index of 1.5 and an inner index of 1.25. The atmospheric extinction is 0.6 per metre. The slab oracle enumerates Fresnel paths, and the blue channel has no interior absorption. The global collision estimator samples survival even for zero albedo. The previous bounded absorbing controls retain their tighter error budgets.

| Path | Reference | CPU | Metal |
|---|---:|---:|---:|
| Reflected trips, 10 events, mesh | 0.49891613 | 0.49841686 | 0.49841960 |
| Direct transmission, 4 events, mesh | 0.49745927 | 0.49700351 | 0.49700626 |
| Near plane 0.25 m before entry, mesh | 0.57796521 | 0.57721514 | 0.57721872 |
| Near plane 0.875 m from eye, in core, mesh | 1.10248322 | 1.10124934 | 1.10124636 |
| Near plane 1.625 m from eye, behind shell | 0.79851622 | 0.79782677 | 0.79782677 |
| Isotropic single scatter, either pair | 0.04188582 | 0.04207208 | 0.04207208 |
| Pupil centred on external face | 0.92330098 | 0.92299830 | 0.92299830 |
| Internal point, red | 0.55561367 | 0.55561358 | 0.55561358 |
| Clear finite connection outside sphere | 0.17618685 | 0.17664219 | 0.17664220 |

The stochastic probes use 512 spp. Five worst-case standard errors for a unit Bernoulli path at 524,288 samples fit inside 0.0035. Multiply by the squared starting index for an origin in the core. The independent single-scatter integral uses 8,192 midpoints from 0.125 to 0.5 m. Its integrand is `0.75 × 0.6 × exp(−0.6 × (t − 0.125 + 1 + t)) / (1 + t)²`. This checks both the collision location and the entire shadow leg back to a point one metre behind the camera. The maximum contribution is below 0.31, giving a five-standard-error bound below 0.0015. The split pupil averages equal areas of air and red-absorbing glass over 0.1 m. The interior point checks 0.1 m to a 75% diffuse plate plus 0.2 m to the light. Both a blocked finite connection and the sky seen through a far plane inside the core returned exactly zero.

### First visible point

The original implementation attenuated primary global paths before the near plane. Both atmospheric flight sampling and glass classification now start at the first visible point. Previously rendered global scenes with nonzero near clip can change. Reflections preserve membership. Lights at infinity remain blocked in positive global extinction. A far clip through the glass cannot exempt the sky from this rule. The eye readout remains a centre measurement. Rough or partially hidden glass, overlapping or touching shells and solid OpenPBR interiors still fail with active fog. No bending of direct shadow connections, general overlap priorities or specialised caustic estimator.

The first Solstice cutaway revealed 149 conflicting IDs, all for the plinth underside and floor at the same height. The previous CLI without any fog reproduced all 149 in Fast and Stable. That contact is ambiguous even in Stable because the two transformed ray distances can round differently. The original fixture now embeds the bottom 1 mm below the floor with the top unchanged at 0.192 m. `python3 tests/interfaces.py --fog` checks the exposed upward normals and all 23,040 integer ID tuples on CPU and both Metal modes, including the cut through the core. Depth and normal floats are separate from the ID check. This fixture correction does not resolve arbitrary coincident faces in imported scenes.

### Atmosphere

Two faceted bottles contain two smaller tinted solids. Their four convex meshes use 112 glass triangles. The fluted brass, enamel seals, screen and illuminated hoops bring the scene to 279 instances with five area lights. Global extinction 0.042/m, albedo 0.42, g 0.22, seed 42. `MOTE_CAPTURE=Atmosphere python3 tests/mac_app.py` against the upstream USD development app showed 267.02 ms to preview, 2,013.49 ms of GPU work and 2,074.48 ms total at 640 × 400 and 1,024 spp. CLI and MCP reproduced the raw app film exactly. The same suite switched Solstice to Global, retained geometry, saved the edited scene and undid to the exact Local film.

The separate 1280 × 800 Metal still at 4,096 spp took 68.25 s while other tests ran. Inspected the PNG and RGB half EXR. Peak 3.70898, maximum half conversion error 0.000976562. The full image and scene accompany the private preview. Small sources can still give a grainy result. Two of the concentric hoops are emissive meshes, so use more samples for close inspection.

### Raw replay and timings

`python3 bench/immersed.py --before DIR/mote-render` used the previous worker with its own shader sources. The current CLI generated one warm-up and three repeats for each backend, 192 × 120, 64 spp, seed 42, fixed sampling and geometry AOVs. Times are medians in ms under concurrent test load. CPU and Metal render times include renderer setup. The GPU column is measured beauty commands only.

| Scene | CPU | Metal | GPU | Linear RGB relative L2 |
|---|---:|---:|---:|---:|
| Studio with global mist | 3650.7 | 163.4 | 12.8 | 3.13e−7 |
| Solstice local | 6434.7 | 208.3 | 66.7 | 2.03e−5 |
| Solstice global | 7994.5 | 213.1 | 86.9 | 9.43e−6 |
| Solstice global, 5.8 m near plane | 4449.9 | 155.0 | 47.1 | 1.65e−5 |

Zero mismatches for instance, material, primitive and light IDs across backends on all four frames. Each backend independently repeated the same raw colour and geometry bytes. Both old and new workers matched exactly on Studio with unclipped global fog and Solstice with local fog, holding the input fixed. These controls also passed before the plinth correction. The comparison concerns worker behaviour, not equality between the old and revised fixture.

## OpenVDB sequence memory

30 December 2026 · same M5 Max and toolchain. [Two-stage reader](DESIGN.md#sparse-openvdb-transfer), unchanged output layout and file limits. Ran `make test-openvdb` and `python3 bench/vdb_scale.py --before DIR/mote-render --before-reader DIR/mote-vdb` with the previous CLI and helper. Cycled the five original Cinder files with normalized temperature (1,200–3,200 K), strength 2 and world velocity. Each invocation is a fresh process. Peak resident set in MiB from `/usr/bin/time -l`. These sample runs overlapped other tests. Use the memory comparison, not the elapsed times, to judge this change.

| Keys | Previous reader | Reader | Previous import | Import | Reader ms, previous / current |
|---:|---:|---:|---:|---:|---:|
| 1 | 18.77 | 18.70 | 20.73 | 20.66 | 63 / 67 |
| 5 | 49.83 | 37.23 | 51.98 | 46.48 | 166 / 170 |
| 13 | 110.81 | 61.78 | 111.25 | 96.19 | 416 / 401 |

At 13 keys the reader peak fell 44%. Import fell 14%. A separate initial trial measured 65.42 MiB for the reader. The 9,026,862-byte response and 13,365,527-byte dense scene still cost memory. First draw reached 120.27 MiB, close to the earlier 120.05 MiB. Density trees, the dense client scene and renderer storage remain separate targets.

Decoded reader messages, snapshot bytes and first-frame linear films matched. Checked reports, four-frame key spacing and exact CPU and Metal output at frames 1, 8.5 and 49. Fourteen keys still exceeded the 524,288-cell limit and emitted no scene. Nonfinite heat or flow at key three failed without a partial snapshot. The same files imported with those channels unselected. No new SDKs, cache format or automatic path discovery.

### Preview 53 integration checks

The development build used OpenEXR, the optional material SDKs and upstream USD. Ran `make -j5 -o check-guide test` while refreshing the screenshots, then `make check-guide` and `make WITH_ALEMBIC=1 WITH_VDB=1 WITH_FINDER=1 app-usd check-release-guide`. The separate arm64 baseline used `MACOSX_DEPLOYMENT_TARGET=15.0 make -j4 HAVE_EXR=no test` and the portable USD SDK. Both passed. After the plinth change the targeted fog suite and the region replay passed again. Original sphere, room, lens and global fog linear relative L2 were 5.036e−5, 1.04e−6, 3.0e−7 and 4.0e−7. Inspected the controls and checked the two RGB half EXRs. The baseline intentionally omits EXR.

`python3 tests/interfaces.py --minify --stress` passed 32 Metal repeats per filter. Ran `make test-record` including live Hydra primvar edits, `make test-viewer` with Metal colour publication, `make test-cli-usd test-alembic`, the app suite and the gallery checks. This qualifies the upstream builds. No new DCC host tests or changes to Houdini and Maya status.

The [guide](https://moterenderer.com/guide/#global-fog) has 66 topics including 49 illustrated tasks. Reviewed all 68 pages, the Atmosphere capture, outline, bounds, chapter links and both contents pages. The website passed 48 tests. Verified the live search for “global fog” and 108 asset and page comparisons across both domains, including every byte of the PDF. The two source-only MCP bundles passed their installed launcher and render tests.

Apple accepted the private arm64 app and Finder action. Verified both tickets, the ZIP, the extracted signatures and Gatekeeper. Compared the packaged guide and OpenVDB notices with the originals. The local Preview 53 folder contains the same signed build and the 4,096 spp Atmosphere still. The macOS 15.0 deployment target was tested on macOS 27.4.

The signed reader independently repeated the 13-key comparison against the older helper. Peak reader RSS was 63.42 MiB versus 109.05 MiB, import 94.72 versus 109.09 MiB and first draw 118.69 versus 120.91 MiB. The report, snapshot, three CPU and Metal frames and refusal at 14 keys all passed. Repeated `bench/openvdb.py` and `bench/vdb_motion.py` with the extracted reader, including `--beacon`. Nimbus, Cinder and Beacon passed in the window. Cinder and Beacon took 434.16 and 434.60 ms from acceptance to first drawable.

The signed workspace, Shortcuts frame, interrupted range, 48-frame review, App Shortcuts and Finder activation, inspection and sandbox handoff passed. These are automated actions. Spoken recognition and a live Finder selection are separate checks. A focused rerun of the region test passed the native Edit menu, raw CLI and MCP comparisons after the initial window lacked focus.

The extracted app passed the illustrated gallery with `MOTE_GUIDE_GALLERY=1`. It completed the forest controls, 1,024 spp lake, 13-image sequence and movie checks. Sunbreak, Alpenglow and Drift matched the CLI and MCP at 64 spp with Stable hit order. Verified USD strict preflight, fractional frame, full shot, approval reset, Print launch through Launch Services and the moved maps.

The first full window run selected Glaze from the development CLI and the portable app rejected its OpenPBR inputs. Repeated with the [matching baseline runner](MAC.md#edit-menu-focus-in-desktop-checks), `--bundle` and `--foreground`. Both native Reeds history checks passed after bringing the isolated app to the front. The extracted app rendered Atmosphere in 3,834.38 ms with a 105.58 ms first preview and 3,787.91 ms GPU time. This is a single run under load. The raw Atmosphere and global Solstice films matched the portable CLI and MCP byte for byte. Glaze remains part of the separate layered test.

### Mixing two fire colours

Before introducing a colour editor, checked the existing explicit RGB field with `python3 tests/interfaces.py --thermal` in both build trees. Two keys at frames 0 and 2, 2 fps, move along local X at 2 m/s in a rotated box. At frame 1 the two cells coincide. The temperature readout is 3,000 K. The independent result for the 1:3 density mixture of (1, 0.25, 0) and (0, 0.125, 2) is (0.25, 0.15625, 1.5) before the 0.5 strength factor. Applying a temperature lookup after mixing would change the light.

With 16 × 16 pixels, 8 spp and seed 42, both CPU and Metal were within 8.49e−8 absolute RGB of the analytic absorption and emission integral. The evaluated scene preserved the exact mixture and dense, sparse and baked frames matched byte for byte on each backend. This tests the transport of precomputed colours. The default blackbody response is unchanged.

## Fire colour ramps

30 December 2026 · Preview 54 · Apple M5 Max, macOS 27.4, Xcode 27.3, Apple Clang 21, Python 3.13.12. [Controls and MCP](INTERFACES.md#fire-colour-ramps) · [method](DESIGN.md#fire-colour-ramps).

### Transport and replay

Ran `MTL_DEBUG_LAYER=1 python3 tests/interfaces.py --thermal` with analytical slabs, 16 × 16, 8 spp, seed 42. For the colour ramp slab the largest absolute RGB error was 1.681e−7 on CPU and Metal. Checked all three knots, values between knots, both clamps, zero temperature, a nonzero cold endpoint and dense and sparse storage. The moving density test used a 90° rotated field, four shutter midpoints and a fixed temperature map for comparison. The [two-source mixture](#mixing-two-fire-colours) reproduced the independently authored RGB fields exactly. Re-evaluating the mean temperature would have changed the image.

The MCP checks cover discovery and default blackbody, built-in palettes, an individual channel edit, immutable earlier revisions, removal, inactive all-black and zero-strength settings, excessive and unordered stops, unknown fields, malformed triples, negative and out-of-range channels, booleans and distinct decimal stops that coincide in FP32. Earlier controls and thresholds are unchanged.

### Ember benchmark

Ran `python3 bench/thermal.py --before DIR/mote-render`. The earlier binary needs its matching pbr directory and adjacent src tree. The new `--fire-only` option isolates this comparison. [Ember](../fixtures/ember.py) at 128 × 128, 32 spp, seed 42, geometry enabled, four rotations through the responses with order reversed on alternate passes. Times are medians of the last three trials, in ms. Other builds and tests ran concurrently. GPU time covers the beauty commands.

| Response | CPU render | Metal render | GPU |
|---|---:|---:|---:|
| Blackbody | 4258.74 | 162.82 | 26.68 |
| Copper | 4295.55 | 163.88 | 26.87 |
| Iris | 4058.49 | 170.81 | 28.82 |
| Lagoon | 3993.02 | 173.80 | 27.52 |

Each backend returned four distinct raw films, byte-exact repeats, unchanged geometry and the previous worker's exact blackbody film. Dense 64³ thermal storage stayed at 4 MiB including 3 MiB of RGB, with no per-ray ramp lookup. On the separate Wisps control, 608 occupied tiles used 638,976 bytes including the directory. The sparse output matched dense. The existing constant 3000 K vs manual source reflection test gave linear relative L2 of 8.30e−8 CPU and 1.80e−7 Metal.

Inspected the three 960 × 960 Metal renders at 1,024 spp and seed 42. Copper, Lagoon and Iris took 28.04, 28.15 and 24.63 seconds under load. Geometry buffers matched. Verified all 921,600 geometry and RGB half EXR pixels per frame. Maximum half conversion error across the three was 0.0078125, at HDR values up to 17.2188. The fixed 64³ field can show steps in the wisps. Higher sampling reduces noise but cannot recover finer volume detail.

### Light in a thinning layer

The additional `--thermal` control puts a half-metre hot layer in front of or behind half a metre of cold smoke. The 1 × 1 × 8 grid uses two tiles, so the last case also checks a skipped tile. Absorption coefficients at unit density are [0, 0.4, 1.2] per metre. The hot layer has density 1, 1/256 or 1/65536. Scaling its 3000 K colour stop by the reciprocal density keeps the emitted RGB per metre at [0.5, 1, 0.25]. The cold layer absorbs light from behind. It leaves a light in front unchanged.

The independent integral uses geometric length and attenuates the incident sky through both layers. Dense and sparse images agreed byte for byte on both backends. Maximum absolute error against each finite-density reference was 3.013e−7. The largest difference from the zero-extinction limit fell from 0.107764 to 0.000545 and then 0.00000210. With density set exactly to zero and the brightest stop retained, the hot tile went dark as expected for Preview 54. A density-independent emitter must instead retain the quarter-unit red contribution. This is a [reference for independent emission](DESIGN.md#independent-thermal-emission).

### Preview 54 integration checks

Built the development app with upstream USD, OpenEXR and the material SDKs. Built the portable arm64 app with a macOS 15.0 deployment target and without OpenEXR or the layered SDK. Both include Finder, Alembic and OpenVDB. The baseline suite ran with `MACOSX_DEPLOYMENT_TARGET=15.0 make -j5 -o check-guide HAVE_EXR=no test` while capturing the guide. The development tree ran `make WITH_ALEMBIC=1 WITH_VDB=1 WITH_FINDER=1 app-usd check-release-guide` with the finished edition. Both copies of the PDF matched the source.

Ran `make test-openvdb` and the thermal checks in both builds. Deleted the Ash and Wake caches after registering them in MCP. At frame 25 the collision mixed to [0.4, 0, 0.8] in the centre cell. Evaluating the ramp at its mean temperature of 2500 K would instead give [0, 4, 0]. The scene validator also rejected a ramp over baked Beacon values. An explicit RGB key later in a shot also disables remapping on earlier frames. The dense and sparse last-cell probes in `python3 bench/density_capacity.py` agreed with the reference within 4.85e−8 and the original paged MCP revision replayed exactly.

The [Ember window check](MAC.md#fire-colour-check) covered creation, a channel edit, removal, undo, redo, Blackbody reset and scene reopening. A saved decimal could differ by one double-precision step when Foundation reopened it. The preset label now compares values at the same precision as the renderer. Authoring values stay intact. In the development app the original and Lagoon took 2.69 and 2.42 s at 576 × 576 and 256 spp. The reopened Lagoon at matching quality took 2.64 s and reproduced the original colour and geometry. Blackbody and Lagoon matched separate CLI and MCP renders in both build trees.

The root `make -j4 test` suite passed, including the sphere and indexed room, OpenPBR, CLI, MCP, both source bundles and guide checks. The 160 × 120 room fog comparison gave relative linear RGB L2 of 4.0e−7. Checked the PNGs and the 19,200 half RGB pixels of the room EXR. Ran the additional thin-layer case separately in both builds, including Metal validation on the development tree. `python3 tests/licensing.py` found the existing five Blender scripts.

Apple accepted the private preview. Stapled and verified the tickets and checked the extracted signatures, Finder extension, Gatekeeper, OpenVDB notices and embedded guide. The local folder matched the extracted copy. Reran the Ember test with the portable tree’s CLI and MCP. The signed app completed Blackbody in 3.65 s, Lagoon in 2.54 s and the reopened Lagoon in 2.53 s at 256 spp. Its first Blackbody preview arrived in 1.30 s. The editable and original raw colours matched the CLI and MCP exactly.

Also registered the extracted Cinder.mote and Beacon.mote together in MCP. Copied the Iris stops from `mote_describe` onto Cinder and checked the paged snapshot against an independent JSON edit. At frame 8.5, 96 × 60, 32 spp and seed 42, the largest absolute change in a linear channel was 8.414. The job through raw readback took 577 ms on CPU and 300 ms on Metal. The edited and original films replayed exactly per backend. The Beacon edit failed as required.

With Blender unavailable the extracted OpenVDB windows passed Nimbus, Cinder and Beacon. Repeated `bench/openvdb.py` and `bench/vdb_motion.py` with and without `--beacon` using the extracted reader. The respective raw CPU/Metal relative L2 values were 0.001367, 7.52e−6 and 0.000495. Each backend repeated exactly. The signed portable USD and USD export suites, workspace, Finder handoff and inspection, Shortcuts, App Shortcuts and 48-frame workflow checks passed. No DCC, spoken Siri, physical Finder selection or macOS 15 runtime qualification in this pass.

The extracted gallery completed the 256 spp Sunbreak fog edits, the 1,024 spp lake, both review pages, queue recovery, 13 image sequence frames and movie checks. Stable Sunbreak, Alpenglow and Drift at 64 spp matched CLI colour and geometry and replayed through MCP. The USD subframe and full-shot export sheet and Finder Print document tests passed. Peak child RSS in the gallery test was 1,004.8 MiB. Automated Finder checks use the registered action and isolated test documents.

The [new chapter](https://moterenderer.com/guide/#fire-colour) is page 20 of 69. Reviewed every page, both contents pages, all chapter links, text bounds and bookmarks. The website has 67 topics, 50 illustrated and 17 reference pages. All 49 site tests passed. Verified live search at 1,400 and 390 pixels wide with keyboard focus, Lagoon ramp search, Enter, image decode and Escape. The www redirects and content checks passed for all 55 guide files.

Ran the complete development window suite with `python3 -u tests/mac_app.py --foreground` on a visible desktop. Preset replay matched the render set, including EXR. Reeds, Free view, hair, glass, animated scenes, local and global fog, import and surface checks passed with 27 app-to-MCP comparisons. The Reeds orbit, undo and redo at 256 spp took 375, 216 and 204 ms. The standalone Ember.mote in the example folder has the original 864 × 864 film. The Studies version uses 576 × 576. Only those dimensions differed. Their 96 × 96, 16 spp, seed 42 raw colour and geometry matched exactly on each backend.

## Independent thermal emission

30 December 2026 · Preview 55 · Apple M5 Max, macOS 27.4, Xcode 27.3, Apple Clang 21 and Python 3.13.12. [Transport](DESIGN.md#independent-thermal-emission) · [CLI, MCP and Mac controls](INTERFACES.md#independent-thermal-emission).

### Light through empty cells

Ran `MTL_DEBUG_LAYER=1 python3 tests/interfaces.py --thermal` with the development build and the thermal tests again in the portable checkout targeting macOS 15.0. At 16 × 16, 8 spp, seed 42, the half-metre source layer used linear RGB [0.5, 1, 0.25] per metre, densities 1, 1/256, 1/65536 and 0 and channel extinction [0, 0.4, 1.2]. An adjoining half metre of unit-density smoke went in front and behind. The independent reference integrated each layer with double precision expm1. Maximum absolute error across the original and independent cases was 3.013e−7 on each backend. At zero density the new mode kept the red contribution of 0.25, the default went dark and both sparse tiles remained allocated for the independent source. The directory took 8 bytes and the payload 2048.

The other slabs stayed below 1.681e−7. Checked uniform heat, a density remap with a clear emitting endpoint and a half-density absorber, a completely empty tile between sources, strength zero, colour stops, camera and density changes, velocity, a collision, four midpoint shutter samples and static evaluation. Two independent moving sources with zero density and a zero smoke key weight met at frame 1. The baked RGB before strength was [0.5, 0.1875, 1]. Baked and moving frames matched exactly at the same time. MCP 0.30.0 rejected an invalid enum and a boolean, reported both choices, kept the density default and replayed the original revision after enabling the new mode.

Ran `MTL_DEBUG_LAYER=1 python3 tests/interfaces.py --fog` to exercise the layered specialisation separately. A 16 × 16, 8 spp OpenPBR emitter sits behind a sparse box turned 90 degrees. The clear back half emits at 3000 K and strength 0.5. The front half has density 2. The added light must cross the full foreground optical column. Maximum absolute error including manual RGB and the attenuated surface was 9.885e−8 on both CPU and Metal.

A fractional-frame test caught a compatibility failure. At frame 0.06, normalising a legal maximum channel by its translated mass produced 1000000.0000000001 in double precision. Testing the actual FP32 value preserved the endpoint and the previous CLI's evaluated snapshot byte for byte. Two independent full-power cells converging into one still failed validation at the collision. No tolerance changed.

### Storage and timing

`python3 bench/independent.py` traced 128 × 80 at 32 spp, seed 42. A 64³ box contained no smoke. Its last 4, 16 or 64 slices emitted in inverse proportion to their thickness over a white environment. Both CPU and Metal returned linear [2, 1.5, 1.25] with zero measured error. Colour and geometry matched byte for byte across the three layouts within each backend. Metal beauty times are medians of four draws per layout after the first, with rotating order.

| Slices | Dense ms | Sparse ms | Auto ms | Auto storage |
| ---: | ---: | ---: | ---: | ---: |
| 4 | 1.874 | 0.595 | 0.682 | 272 KiB |
| 16 | 1.797 | 0.885 | 0.875 | 1040 KiB |
| 64 | 1.894 | 2.222 | 2.012 | 4096 KiB |

These are grid bytes. The first two cases include a 16 KiB directory. Auto selected dense for the full grid. The exported scene, original arrays, acceleration structures and temporary allocations are separate. A short GPU run does not predict end-to-end performance. `python3 bench/density_capacity.py` also passed the last-cell, paged edit and replay checks. `python3 bench/thermal.py --before DIR/mote-render` used the previous CLI and its shader resources. The original Ember Blackbody replay was exact. On the 128 × 128, 32 spp Ember comparison the GPU medians for Blackbody, Copper, Iris and Lagoon were 16.36, 18.72, 16.85 and 16.05 ms respectively.

### Aurora

[The original scene](../fixtures/aurora.py) uses Alpenglow's lake and mountains, 670 triangles for stars and two folded luminous curtains in a single rotated 64³ volume. It has 53,295 emitting cells, 1,818 occupied tiles and zero smoke. Kelvin selects a six-stop artistic palette. The open ripple surface uses a dark conductor for reflection. This study measures neither atmospheric spectra nor refractive water.

Generate `python3 fixtures/aurora.py > build/Aurora.mote`. Ran `build/mote-render render build/Aurora.mote --backend metal --width 1600 --height 900 --spp 1024 --seed 42 --hit-order stable --format all --aovs geometry --output build/aurora-full`. Render 51.04 s, total 51.42 s. Inspected the PNG. All 1,440,000 half RGB pixels passed EXR readback, maximum quantisation error 0.000976324. The four float and four unsigned geometry channels passed. The authored scene is 1024 × 576. The bundled study differs only in film dimensions.

The [window test](MAC.md#independent-emission-check) presented 800 × 450, 128 spp in 1.47 s on the development build and 1.50 s in the extracted app. At 64 spp Stable, switching to Density removed the curtains while preserving geometry. Undo returned the original raw film and geometry. The CLI and MCP reproduced the app's linear images for both settings. The extracted Stable, Density and undo runs took 1.96, 1.61 and 1.00 s. The same test exercised Ember's editable stops, Blackbody reset, undo, redo and saved scene replay.

A separate `python3 bench/independent.py --aurora` run compared Auto, forced dense and forced sparse at 320 × 180, 16 spp, seed 42, Stable. Raw colour and geometry were identical across layouts within each backend. The dense field took 4,194,304 bytes. The sparse field took 1,878,016. Median Metal beauty times over three subsequent runs were 18.77, 23.31 and 29.86 ms respectively during other tests. Auto selected the same dense layout as forced dense. Their spread illustrates timing noise. The smaller allocation did not make this oblique view faster.

Registered the extracted Aurora.mote with `python3 tools/mote_mcp.py --scene FILE`. At 512 × 288, 64 spp, seed 42 and Stable hit order, the [documented edit](INTERFACES.md#independent-thermal-emission) changed 102,822 pixels, relative linear RGB L2 0.914135 against the original. The paged snapshot equalled a one-field JSON change. The emitted-cell count went from 53,295 to 0 and back to 53,295 on revision 0 replay. Geometry was identical throughout and the original film replayed exactly. Inspected both PNGs. The stars stayed visible while the two curtains and their reflections disappeared.

### Smoke-free OpenVDB references

`make test-openvdb` on both builds generated three [original controls](../fixtures/volume.cpp). The [test](../tests/vdb_faces.py) records what the current importer actually retains and separately constructs a native target from the authored voxel positions. The native images are references for future conversion. The importer still uses the density bounds and samples auxiliary fields only at smoke.

| Cache | Current density-weighted conversion | Native independent target, relative to 3000 K | Maximum absolute error, either backend |
| --- | --- | ---: | ---: |
| Halo | One smoke voxel retained, both lights outside its bounds lost | 0.75 near + 0.25 × 0.5 far | 2.977e−8 |
| HaloClear | Empty density rejected | 1.0 | 1.193e−7 |
| HaloWide | Fit reduces 128 to 64 cells. Only the light at Z = 127 survives the mass average. | 2 × (0.5 + 0.25) | 1.192e−7 |

The Halo camera looks down negative Z through a unit cell with optical depth ln 2. HaloClear removes only that cell. HaloWide uses zero extinction and two source voxels per output cell. Keep the temperature, mask, volume denominator and optical column separate. Test the union bounds across keys and remeasure tree residency before increasing importer limits.

### Preview 55 integration checks

Ran the development and isolated baseline suites with `make -j5 -o check-guide test` and `MACOSX_DEPLOYMENT_TARGET=15.0 make -j4 -o check-guide HAVE_EXR=no test` during guide capture. Reran both thermal checks after the endpoint fix and added a separate analytic remap test. The macOS 15 target was built on 27.4. The tests used the current OS. Checked the sphere and indexed room previews, PIZ half RGB room EXR and Aurora outputs. `MTL_DEBUG_LAYER=1 build/boundaries`, `python3 tests/interfaces.py --minify --stress`, `make test-record` and `make test-viewer` passed. The two smooth-glass filtering modes each matched the raw reference 32 times. The upstream Hydra primvar and shadow visibility edits ran on Metal. These checks do not add host volume translation.

Captured the original screens with `MOTE_CAPTURE=1 python3 -u tests/mac_app.py --fire`, the numbered Finder inspector and `MOTE_GUIDE_GALLERY=1 MOTE_CAPTURE=ForestHeat python3 -u tests/mac_app.py --gallery`. Ran `python3 tools/guide.py`, `make check-guide` and `make -j4 WITH_ALEMBIC=1 WITH_VDB=1 WITH_FINDER=1 app-usd check-release-guide`. Reviewed all 70 PDF pages, the two contents pages, page links, text bounds, bookmarks and the [new topic](https://moterenderer.com/guide/#independent-light) on page 21. Both directories now have 34 entries. The site passed 50 tests and has 51 illustrated topics and 17 reference topics. Verified search, keyboard navigation, screenshot decoding, reset and horizontal fit at 1400 and 390 pixels. Checked 56 live redirects and digests or files. The complete 41,870,517-byte download matched the tracked source PDF and the guide inside the extracted app.

The arm64 private app used the portable OpenUSD reader, Alembic, OpenVDB and Finder extension. Verified signatures, relocated stage rendering, export, map handling and frozen MCP replay before submission. Apple accepted it with zero reported issues. Stapling, Gatekeeper and the extracted copy passed. The local folder matched extraction. Checked Finder configuration, preview, sandbox handoff, STL and PLY import and cancellation. App Intents, range recovery, App Shortcuts and 48 workflow frames matched CLI and MCP. Speech recognition and a physical Finder click were outside these checks.

With Blender disabled, the extracted Nimbus, Cinder and Beacon window tests passed. Repeated `bench/openvdb.py` and `bench/vdb_motion.py` with and without `--beacon`, using the extracted reader. Raw CPU/Metal relative L2 was 0.00136713 on Nimbus, 0.00000752 on the Cinder sequence and 0.00049536 on the masked Beacon sequence. The per-backend repeats were exact. The separate Beacon seed change gave 0.1917021. The signed reader still performs density-weighted conversion. Its Halo and HaloWide density, temperature and radiance arrays matched the development import and it rejected HaloClear with the same empty-grid diagnostic. See [planned import checks](DESIGN.md#proposed-openvdb-light-preservation).

Ran the full `make -j4 test` and a separate `MACOSX_DEPLOYMENT_TARGET=15.0 make -j4 HAVE_EXR=no test`, both with guide checks. Both passed, including MCP and the two source bundles. The room fog relative linear L2 was 4.0e−7. The development build verified the 19,200-pixel EXR, the baseline omitted EXR. `make test-cli-usd` passed the stage, export, edit, geometry and texture replays. `python3 tests/licensing.py` confirmed the same five Blender API scripts.

The extracted gallery passed Sunbreak and its animated fog and heat changes, Alpenglow at 1024 spp, Drift, queue review and recovery, 13 PNGs and movie export. The 64 spp Stable gallery replays matched the CLI and MCP. The extracted USD export sheet checked the current subframe, full shot, approval reset and unchanged playhead. Print opened through the test document route and passed the File menu and moved-texture checks.

The final `python3 -u tests/mac_app.py --foreground` run passed on the development app. It included native Edit menu orbit undo and redo, Free view replay, render preset disk replay, clipping, local and global fog, animation and the USD, 3DS, OBJ and glTF checks. The CLI and MCP film comparisons passed. No app binary or local example files were added to the source distribution.

## OpenVDB light

31 December 2026 · Preview 56 · Apple M5 Max, macOS 27.4, Xcode 27.3, Apple Clang 21 and Python 3.13.12. [Import controls](INTERFACES.md#openvdb-light) · [conversion](DESIGN.md#openvdb-light-preservation) · [guide](https://moterenderer.com/guide/#vdb-light).

Ran `make openvdb`, `MTL_DEBUG_LAYER=1 make test-openvdb` and `MTL_DEBUG_LAYER=1 python3 tests/interfaces.py --thermal`. Repeated the latter two against a separate macOS 15.0 deployment build without OpenEXR or the layered SDK. Both builds ran on the same newer Mac. `make test-alembic` passed with the shared cache staging code.

### Clear cells and moving sources

With independent import, the [three Halo caches](#smoke-free-openvdb-references) reached the existing native targets on CPU and Metal. The test replaces the fitted rig with the same camera, absorption and black background as the reference. All 16 × 16, 8 spp, seed 42 linear RGBA bytes matched on each backend. Maximum absolute RGB errors against the analytic values were 2.98e−8 for Halo, 1.20e−7 for HaloClear and 1.20e−7 for HaloWide. The original density-mode results remain under test. A 65 × 8 × 8 source with an active 8³ temperature tile reduces to seven full columns and 57/65 of the eighth. The packed offsets include all 512 light-only cells. Compared density, temperature and radiance with the uncompressed reader.

Glide has empty smoke and one 3000 K cell at X = 0 on frame 1 and X = 2 on frame 25. At 24 fps, 2 m/s gives one full central source at frame 13 and half-cell splits at 7 and 19. The velocity at X = 700 does not grow the box. With just the first sample, half of the light exits by frame 7 and all of it by 13. The two-file MCP test deletes both originals and verifies dry run, invalid requests, revision 1 snapshot bytes and the exact CPU and Metal frame at 80 × 48, 16 spp and seed 42. The Scene MCPB also started from HaloClear using the two optional fields and replayed the import after source removal. This exercises the bundled launcher with substituted configuration, not a client installer.

Exact refused the 128-cell input. Fit refused conflicting speeds contributing to a single glowing cell. Removing velocity allowed the same scalar fields. A 257-cell support span failed before conversion. Density remains required as a named grid. There is no implicit empty grid, automatic channel guessing or new cache budget.

### Corona measurements

Generate `build/vdb-fixtures build/guide-cache` and run `python3 bench/vdb_light.py`. Corona has a separate plume, temperature field and flame mask. Front camera, strength 4, 192 × 120, 64 spp, seed 42. Median of three CLI imports with report. Peak resident set per process in MiB. Reader time is a separate dense request, outside the CLI timings. Other builds and rendering were active, so use the timings as observations.

| Weighting | Grid | Snapshot bytes | Import ms / MiB | Reader ms / MiB | CPU ms | Metal ms | RGB relative L2 |
| --- | --- | ---: | --- | --- | --- | --- | ---: |
| Density | 45 × 39 × 22 | 862,907 | 162.07 / 21.81 | 75.70 / 25.02 | 225.63, 233.00 | 244.92, 211.20 | 5.97e−8 |
| Independent | 62 × 53 × 25 | 2,905,921 | 404.94 / 31.59 | 168.46 / 35.61 | 405.69, 357.54 | 210.67, 229.99 | 1.21e−6 |

All three reports and both films per backend repeated exactly. The 25,537 extra light-only cells change the image. The 0.969 Metal relative difference includes the refitted camera and extinction. Use Halo to isolate emission. In the Mac window the development import took 147.50 ms for Corona and 20.20 ms for HaloClear. Both 480 × 300, 128 spp previews and 960 × 600, 32 spp final frames equalled the independent CLI import and render byte for byte. Corona also exercised removal, automatic reset to density and exact reselect. HaloClear exercised recovery after an empty density preview.

The private Corona close-up tilts the medium by −24°, 27°, 13° XYZ, moves the camera to Z = 4.9 m, lowers albedo to 0.1 and darkens the background. Stable Metal at 1280 × 800, 256 spp, seed 42 took 2457 ms to render and 2648 ms total. RGB half and geometry EXR checks passed. The piecewise-constant grid remains visible at this magnification.

### Default path comparison

Compared with 8e51f68 using `python3 bench/vdb_scale.py --before OLD/mote-render --before-reader OLD/mote-vdb` and the matching shader sources. One, five and thirteen samples had identical snapshots and first Metal films. For 13 samples the reader took 341 ms and 63.77 MiB versus 352 ms and 61.73 MiB previously. Import took 1294 ms and 96.98 MiB versus 1340 ms and 96.11 MiB. Four-frame spacing gave an identical report after accounting for the added density default, exact snapshots and identical CPU and Metal output on each backend at 1, 8.5 and 49. The fourteenth key still exceeds the aggregate cell cap.

`python3 bench/openvdb.py` and `python3 bench/vdb_motion.py` with and without `--beacon` passed. Raw CPU/Metal relative L2 was 0.00137 on Nimbus, 7.52e−6 on the Cinder sequence and 0.000495 on the Beacon sequence. The second Beacon seed differed by 0.192 on Metal. The dressed shots from `python3 fixtures/cinder.py` and `--beacon` rendered at 8.5, 192 × 120, 64 spp, seed 42 and Stable with relative L2 of 1.82e−6 and 3.29e−6 respectively.

### Eclipse

Run `python3 fixtures/eclipse.py > build/Eclipse.mote` after generating Corona.vdb. The [scene generator](../fixtures/eclipse.py) places the original temperature and masked RGB from an Exact import behind an opaque sphere above the Alpenglow lake. The lighting, 21× volume scale, darkness of the sphere, atmosphere and viewing angle are artistic choices. This is a demonstration of the import and reflection paths, not a physical model of the Sun. Generating the snapshot again with the portable CLI and the copy of Corona.vdb in the private ZIP gave identical bytes.

Registered the generated scene with the 0.31.0 MCP server. At 384 × 216, 32 spp, seed 42 and Stable, changed `/medium/temperature/weighting` from independent to density. The light-only count fell from 25,537 to zero, 7,335 pixels changed and linear RGB relative L2 was 0.948. Geometry data matched across both revisions and the original revisited film was byte-identical. This edit tests final weighting on the retained cells. Reimport to compare conversion decisions.

The private folder includes Eclipse.mote and a 1280 × 720, 768 spp, seed 42, Stable Metal still. The RGB half and geometry EXRs passed readback. The job was suspended during a gallery check and resumed, so its elapsed time is excluded from performance comparisons. Some noise remains around the sail and reflections. No denoising or compositing was applied.

### Preview 56 integration checks

Both `make -j4 test` and the isolated `MACOSX_DEPLOYMENT_TARGET=15.0 make -j4 HAVE_EXR=no test` passed. Room fog linear relative L2 was 4.0e−7. Inspected the sphere and room PNGs and checked the development half-float EXRs. Source licence checks still count five Blender API files. Ran `python3 bench/vdb_light.py --mcp` with an isolated copy of Corona.vdb. Removed the input after registration. Both paged revisions and all four CPU and Metal films matched their CLI controls exactly.

`make check-release-guide` verified the guide inside the app. Reviewed 71 PDF pages, including both contents pages, 52 illustrations, links, bounds and bookmarks. The website passed 51 tests. Checked deployed desktop and mobile search at 1400 and 390 px, keyboard access, the Corona image and the new fragment. Verified redirects and content for 57 site resources, including all 42,219,430 bytes of the PDF against the bundled file.

The arm64 portable build includes OpenVDB, Alembic, the relocated OpenUSD helper and the Finder extension. Verified the portable USD stage, package replays and export checks before private signing qualification. Apple accepted the private submission in 45.74 s. Stapling, Gatekeeper and extracted resource comparisons passed. No public binary release.

With Blender disabled, the signed app passed Nimbus, Cinder, Beacon, Corona and HaloClear. Corona and HaloClear took 181.13 and 25.57 ms to import. The previews and accepted films matched the CLI on both scenes. Repeated all three OpenVDB benchmarks using the portable CLI and extracted reader, including Beacon. Corona's independent import median was 325.34 ms. The dense helper used 33.53 MiB and reproduced every field. Its backend comparison gave the same 1.21e−6 relative L2. Reader notices matched the installed licence directory. The private app also passed Ember and Aurora controls, workspace checks, Finder handoff, Shortcuts and workflow recovery. These automated checks exercise app actions, not spoken Siri.

The extracted gallery passed the forest fog changes, the 1024 spp lake, Drift, queue, image sequence and movie. Stable geometry and RGBA matched the CLI, with identical MCP replay on the three gallery scenes. USD current frame and full-shot export, Finder document opening, map consent and moved PNG checks passed. Added the generated Eclipse scene and PNG beside the signed app. Extracted the final archive afresh and verified the signature, stapled ticket, Gatekeeper, every example and the unchanged app against the tested local copy.

The full development window run, `python3 -u tests/mac_app.py --foreground`, passed. Checked native orbit and hair undo and redo, region resize and cancellation, USD and mesh import, scene drops and saved presets. The scrub test presented 46 distinct previews from 80 updates. Baseline raw, PNG, geometry and EXR matched the CLI. MCP comparisons passed through Galleria.

## Convex fog boundary probes

31 December 2026 · Research for the next milestone. Preview 56 still accepts a single local box. Run `MTL_DEBUG_LAYER=1 python3 bench/fog_boundary.py --clip` and repeat the film measurements with `--cli` pointing to the baseline build. No new scene fields or rendering modes are enabled by these tests.

[The image benchmark](../bench/fog_boundary.py) uses the positive octant cut by x + y + z ≤ 1. Each cell stores its true occupied fraction, one of 0, 1/6, 5/6 and 1. Total occupied volume is 1/6 m³ at every resolution. The test casts near-axial rays at x = 0.217 and y = 0.141 with a unit background and extinction 1.7/m. The independent chord is 0.642 m. A separate point source illuminates a diffuse receiver from 3 m away, with a clear primary ray. Its shadow segment crosses the same column. Both tests use 16 × 16, 8 spp, depth 1, seed 42. The control box spans one metre.

| Grid | Effective length on this column | Relative transmission bias vs the exact tetrahedron |
| --- | ---: | ---: |
| 8³ | 0.625 m | +2.93217% |
| 16³ | 0.625 m | +2.93217% |
| 32³ | 0.65625 m | −2.39339% |
| 64³ | 0.640625 m | +0.23402% |

Through and shadow results agree. Starting inside produces a 0.425 m chord. The camera clipped to 1.622 m gives 0.378 m. Both match the analytic lengths at all four resolutions. Worst absolute linear error against the **cell** integral was 5.2e−8, and CPU vs Metal differed by at most 2.99e−8. Both builds produced the same report. Conserving total volume does not conserve transmission on every ray. The table describes one column and is not a bound on the silhouette.

The [separate compute probe](../bench/convex_span.mm) uses the existing closed convex mesh classifier to generate four outward planes and rejects a missing face. A [shared interval calculation](../bench/convex_span.h) clips rays against those planes. Compare against two endpoints derived algebraically from the line (x + uz, y + vz, z). Include reversed finite shadow segments, starting inside, clipped rays, complete misses, a parallel exterior ray and a coplanar ray. The coplanar control has zero interior length. Repeat with a translated, rotated, reflected and nonuniformly scaled instance.

Both transforms passed 65,538 queries each. Worst error in entry or length was 3.58e−7 m and GPU repeat was byte-identical. The debug-layer run took 677 and 562 µs for the CPU loops, 10 and 64 µs in warm GPU commands. Setup and shader compilation are excluded. This is an interval microbenchmark. It does not measure integrated shading, general near-tangent stability, overlapping hulls or production performance.

## Convex fog

31 December 2026 · Preview 57 development build · Apple M5 Max, macOS 27.4, Xcode 27.3 (27C47), Python 3.13.12. [Design](DESIGN.md#convex-fog) · [scene format and MCP](INTERFACES.md#convex-fog) · [illustrated guide](USER_GUIDE.md#shape-mist-with-a-wedge).

### Chords and transport

Ran `MTL_DEBUG_LAYER=1 python3 tests/interfaces.py --fog-boundary` on the layered build and the isolated macOS 15 target without OpenPBR or OpenEXR. [The test](../tests/convex_fog.py) uses 8 × 8, 8 spp, depth 4, roulette from 5 and seed 42. The reference tetrahedron is the positive octant cut by x + y + z ≤ 1. A unit sky behind 1.7/m absorption should give exp(−1.7L) for length L. The RGB test instead integrates independent absorption and emission, including the zero extinction limit. The camera half axes are 10⁻⁵. Compare the finite pixel bundle to the central ray, separately from the same-sample backend difference.

| Path | Reference L (m) | Median absolute Metal error | Max CPU to Metal difference |
| --- | ---: | ---: | ---: |
| Through | 0.625 | 4.10e−6 | 5.96e−8 |
| Inside | 0.375 | 1.14e−8 | 1.19e−7 |
| Near clip | 0.25 | 6.00e−9 | 0 |
| Eye inside box, outside mesh | 0.125 | 2.63e−6 | 1.19e−7 |
| Grazing hit | 1/4096 | 1.72e−5 | 1.19e−7 |
| Grazing miss | 0 | 0 | 0 |
| Reflected, translated and rotated | 1.875 | 2.76e−6 | 3.35e−8 |
| RGB source | 0.625 | 1.28e−6 | 1.19e−7 |
| Point inside, shadow segment only | 0.375 | 1.14e−8 | 1.19e−7 |
| Smooth glass | 0.375 | 6.63e−6 | 5.96e−8 |
| OpenPBR emissive receiver, layered build | 0.625 | 4.10e−6 | 5.96e−8 |

The reflected case uses centre (16384, −4096, 8192) m, size (1, 2, 3) m, X reflection and 90° around Y. The point test would travel another 0.25 m if the shadow ray ignored its endpoint. Smooth glass displaces 0.25 m from the chord. This fixed 1.01 IOR sample set follows transmission. The existing slab tests cover reflection. The 34-vertex, 64-triangle bipyramid uses the last plane on the exit side. Invalid indices, unreferenced vertices, a dented shell, bad winding, flat, open and oversized inputs and density combinations fail. MCP discovery, resolved mirror default, rejected edits, changed revision, frozen source removal and raw CPU and Metal replay passed.

`MTL_DEBUG_LAYER=1 build/boundaries` tests slopes 2⁻¹² to 2⁻²¹ on CPU with entry 0.25 and length 0.5 m. The coplanar control has zero length. The CPU and Metal single-scatter test uses a parallel sun, unit sky disabled, albedo 0.75 and optical depth 0.5. Expected 0.22744900, both measured 0.22653367 at 32 × 32 and 256 spp within the existing 0.0037 sampling bound. A separate integrated beam enters at x = 0 and exits at z = 0. At 16 × 16, 128 spp, seed 42 and slopes 2⁻¹⁰, 2⁻¹⁴ and 2⁻¹⁷, the largest mean error against 65,536 midpoints across the camera was 2.42e−8. CPU and Metal differed by at most 8.94e−8 per pixel. These tests do not establish a general error bound for nearly parallel directions.

### Matched boundary cost

Ran `MTL_DEBUG_LAYER=1 python3 bench/fog_boundary.py --clip` with the [earlier controls](#convex-fog-boundary-probes). Both transforms passed 65,538 interval queries each with worst endpoint or length error 3.58e−7 m and identical GPU replays. The integrated 16 × 16, 8 spp mesh film had a mean transmission error of 1.85e−8 CPU and 5.11e−9 Metal on the original 0.642 m column. The finite shadow errors were 4.41e−9 and 9.30e−9. The 64³ fractional grid on that column retained +0.23402% bias. The mesh removes the grid approximation for a homogeneous convex shape.

To reproduce the timing separately, preserve the earlier worker, its adjacent source tree and matching generated shader. Run `python3 bench/fog_boundary.py --before DIR/mote-render` with Metal validation off. The [matched comparison](../bench/fog_boundary.py) uses Solstice with nested glass, centre (0, 1.5, −1) m and size (6, 3, 2) m. Use 192 × 120, 64 spp and seed 42, one warm-up and three measured fresh processes per case. Medians include setup in render time. GPU beauty is the sum of shading command durations.

| Shape | CPU render ms | Metal render ms | GPU beauty ms |
| --- | ---: | ---: | ---: |
| Preview 56 box | 2677.678 | 90.550 | 26.527 |
| Current box | 2745.057 | 92.407 | 27.156 |
| Matching 12-triangle cube | 2865.702 | 87.799 | 26.475 |

The old and current box films and geometry were byte-identical within each backend. Cube versus box relative linear RGB L2 was 2.251e−9 CPU and 8.258e−9 Metal. Geometry matched exactly. Repeated runs were byte-identical for each shape. The cube cost about 4.4% more CPU time than the current box. Three runs at this resolution cannot establish a GPU speed advantage. The convex loop costs up to one comparison per face per segment, with an early exit for empty intersections. The fixed inline table adds 1,040 bytes to the light and glass constants, independent of occupancy.

### Preview 57 integration checks

Built the development bundle with `make -j5 WITH_VDB=1 WITH_ALEMBIC=1 WITH_FINDER=1 app-usd`. The [gallery test](MAC.md#convex-fog-check) rendered Sunbreak, Wedge and X-mirrored Wedge at 1024 × 576 and 256 spp. Colour changed, geometry stayed identical, Pyramid reset Mirror and undo restored the earlier shapes. The foreground run with `python3 -u tests/mac_app.py --foreground` passed native view history, scene edits, scrubbing, glass and fog replay. The 80-update scrub displayed 46 distinct previews. The extracted portable app passed the same illustrated gallery and the original stable comparisons to CLI and MCP for Sunbreak, Alpenglow and Drift.

`python3 tests/interfaces.py --minify --stress` passed 32 repeats per filter. The isolated `python3 tests/interfaces.py --hits --stress` passed 64 coincident triangles. `MTL_DEBUG_LAYER=1 python3 tests/interfaces.py --fog` preserved the existing box, global, grid and glass references. Rebuilt `build/mote-usd` and `build/hdMote/hdMote.dylib`, then ran `PXR_PLUGINPATH_NAME="$PWD/build/hdMote" build/mote-usd --check-primvars`. The standalone stage had CPU to Metal L2 9e−8. Hydra beauty with geometry matched the standalone Metal reference to printed precision. This exercises existing surface primvars and edits. No USD volume translation or DCC plug-in is included in this change.

The [documented tetrahedron](INTERFACES.md#convex-fog) in Solstice measured CPU to Metal relative linear RGB L2 2.38e−5 at 96 × 60, 32 spp and seed 42. Extracted the Scene MCPB launcher and ran it on the mirrored Sunbreak wedge. Its 160 × 90, 16 spp Stable output matched the CLI byte for byte. `make check-release-guide` verified the bundled PDF and source-only MCPB launchers. Reviewed 72 PDF pages and checked contents, bookmarks, chapter links and text bounds. Checked all 57 local searchable guide assets by digest. The new topic matched searches for wedge, pyramid, mirror and /medium/boundary in the 70-chapter data. The live site was unchanged.

For the local example, set Sunbreak to Wedge with Mirror X, save a .mote copy and run `build/mote-render render Sunbreak-Wedge.mote --width 1536 --height 864 --seed 42 --spp 2048 --format all --backend metal --output build/wedge`. Reviewed the PNG. All 1,327,104 RGB pixels passed half-float readback against the raw film. Peak linear channel 21536, maximum absolute rounding 7.99609. The render ran during regression tests and is excluded from timing comparisons.

The local portable target uses `MACOSX_DEPLOYMENT_TARGET=15.0`, `HAVE_EXR=no`, the cached standalone USD, VDB and Alembic SDKs and `WITH_FINDER=1`. Verified the 15.0 minimum on the main executable and all three readers, the Finder identity, the embedded guide, ad hoc signature and directory equality after ZIP extraction. This was tested on 27.4. No minimum-OS runtime test, Developer ID signing, notarisation or publication. The supported scope is one static convex shell with uniform coefficients. Arbitrary overlap, concave boundaries and grid clipping remain open.

Both full suites passed. Ran `make -j4 test` with the layered SDK and OpenEXR and `MACOSX_DEPLOYMENT_TARGET=15.0 make -j4 HAVE_EXR=no test` in the isolated tree without the layered SDK. Both ran the licence check, registry inventory, convex fog, glass, traversal and material regression tests. The sphere and indexed room PNGs were byte-identical between builds. Room, thin lens and fog CPU to Metal relative linear L2 were 1.04e−6, 3e−7 and 4e−7 respectively in both builds. The layered build verified the 64,000 and 19,200 pixel RGB half EXRs. No Blender, Houdini or Maya session was used.

## Source release rehearsal

On the development Mac, `python3 tests/source_release.py` prepared Preview 57 from e413e9e as source 126. The seven files included the 70-topic guide manifest, PDF, agent bundles, example, documentation ZIP and checksums. Offline tests simulated two commits in one push, a second run, mismatched draft targets, unknown assets, missing uploads and a late retry. The site imported 57 verified files. Its 52 Node tests and the Python manifest comparison passed. Local Chrome checks at 1200 and 390 points found a simulated new chapter. At 915 points the fallback guide remained searchable with the release endpoint unavailable. These are local checks. Public tag creation, Actions permissions, Vercel caching and downloads still need a live run.

### First public source release

On 31 December 2026 the [first publication run](https://github.com/lucasjbyoung/MoteRenderer/actions/runs/53018902189) created the source 126 draft but its immediate list check failed. The draft later showed the correct target and no assets. Retrying published [source 126](https://github.com/lucasjbyoung/MoteRenderer/releases/tag/v0.1.0-source.126), then stopped at the same check for the new source 127 draft. The public 126 tag matched e413e9e, all seven attachments appeared and the downloaded checksum file matched the local build. Both website endpoints reported source 126. This is consistent with delayed visibility in the release listing.

Chrome showed the 70 chapters of Preview 57 on moterenderer.com. Searching for “Shape mist with a wedge” returned just that chapter. All 53 distinct chapter screenshots matched the site checkout, as did the additional ForestPair image for Preview 58. The PDF linked from the guide matched the local source 126 PDF byte for byte and its SHA-256 matched both website endpoints and the release manifest.

The [release tests](../tests/source_release.py) now freeze the release list while two drafts are created, delay the first upload lookup and asset response, and reject identity changes, unknown files, incomplete digests and permission failures. The [workflow](MAC.md#source-releases) uses the creation response and verifies the draft by ID before publication.

## Two fog regions

Preview 58, 31 December 2026. Apple M5 Max, macOS 27.4, Xcode 27.3, Apple Clang 21 and Python 3.13.12. The [format](INTERFACES.md#two-fog-regions) supports strictly separated uniform regions. The [design](DESIGN.md#two-fog-regions) describes the gap test, two random dimension ranges, independent orientations and extra Metal binding. No grids, temperature, overlap or host transfer for a pair.

### Ordered transport

Ran `MTL_DEBUG_LAYER=1 python3 tests/interfaces.py --fog-pair`. [The tests](../tests/fog_pair.py) use 8 × 8, 8 spp, depth 4, roulette from 5 and seed 42. Integrate the far source and background first, then the near source and its attenuation. The camera points either way and the records are also exchanged without moving the camera. The finite shadow test switches both sources off to isolate a point inside the far region. The glass ball displaces a quarter metre inside the second bank.

| Reference | Largest absolute linear channel error across CPU and Metal |
| --- | ---: |
| Forward or reverse | 1.50e-7 |
| Camera inside second | 1.50e-7 |
| Clipped near plane | 2.09e-7 |
| Two tetrahedra | 9.41e-6 |
| Tetrahedron and turned box | 1.69e-5 |
| Finite point shadow | 7.64e-9 |
| Smooth glass | 1.50e-7 |
| Emissive OpenPBR card | 1.50e-7 |

The tilted faces are compared to a central ray through a narrow bundle. The existing 1e-4 oblique tolerance includes its finite angular width. Other tests include strict gaps, nested and rotated intersections, disjoint boxes with overlapping world bounds, invalid parameters and a frozen MCP session after removing its source. Adding an invalid edit did not consume a revision. Both revisions matched their corresponding CLI raw frames.

A 32 × 32 constant-sky test at 256 spp and depth 1 used two half-metre slabs separated by 0.5 m, extinction 0.4/m and albedo 0.75. The single-scatter integral gave 0.82040022. CPU and Metal both gave 0.82026931. The first implementation changed four of 1,024 red pixels by one FP32 step (5.96e-8) on Metal when swapping the records. Canonical private slot assignment restored byte equality without changing the thresholds or the authored order.

`MTL_DEBUG_LAYER=1 python3 bench/fog_pair.py --phase` exercised different phase functions in the two regions with a directional light at the camera. At 64 × 64, 256 spp, depth 1 and seed 42, the analytic backscatter values for the two directions were 0.35612774 and 0.62661537. CPU gave 0.35572951 and 0.62670346. Metal gave 0.35572952 and 0.62670347. The integral includes the squared transmission of each intervening layer.

### Cost of the second region

`python3 bench/fog_pair.py --before DIR/mote-render` compared the previous worker with its own shaders against the current one. Same total optical depth and gap as the sky test, 192 × 108, 128 spp, depth 1, seed 42. One warm-up then three runs alternating order. Medians exclude startup and shader compilation. Concurrent development work on the Mac can affect timings.

| Case | Previous single (ms) | Current single (ms) | Current pair (ms) |
| --- | ---: | ---: | ---: |
| CPU integration, absorption | 171.88 | 176.19 | 289.68 |
| Metal shading, absorption | 4.75 | 5.57 | 9.15 |
| CPU integration, scattering | 314.81 | 314.34 | 502.53 |
| Metal shading, scattering | 14.01 | 10.39 | 26.93 |

The original single-region films matched the preceding worker byte for byte on each backend. All repeats matched. The absorbing mean was 0.67031926. For scattering the single and split means were 0.82024518 and 0.82011063 on both backends. The second interval uses a separate free flight. Its extra intersection, source evaluation and shadow work cost 2.59 times the single-slab Metal shading time in this test. This ratio is specific to these small, nearly normal rays and this workload.

### Preview 58 integration checks

The [Solstice example](INTERFACES.md#two-fog-regions) at 480 × 300, 64 spp, seed 42 and the default depth took 33,926 ms CPU and 1,426 ms Metal wall time including 511 ms GPU shading. CPU to Metal relative L2 in untransformed linear RGB was 0.00018751. A separate OpenEXR read checked all 144,000 RGB pixels per file against the half conversion of the raw film. The 64 spp preview remains visibly noisy.

The Sunbreak guide test used 1024 × 576 at 256 spp. The wedge and box took 5,543 ms wall and 5,305 ms GPU. Swapping took 5,497 ms wall and 5,252 ms GPU with identical linear film and picking data. Removal and Undo restored the expected records. The stable 64 spp Sunbreak, Alpenglow and Drift images matched app, CLI and MCP. The [illustrated guide](USER_GUIDE.md#split-fog-into-two-regions) has 71 topics and 73 PDF pages. Page titles, outlines, page links, online fragments and word bounds passed. The static website import checked 58 files including the PDF.

Both `make -j4 test` with the layered SDK and OpenEXR and `MACOSX_DEPLOYMENT_TARGET=15.0 make -j4 HAVE_EXR=no test` in the baseline tree passed. Room, thin lens and fog relative linear L2 were 1.04e-6, 3.0e-7 and 4.0e-7 on both builds. The layered run checked 64,000 and 19,200 RGB half pixels. The Metal minification stress test, stable hit stress test and upstream Hydra primvar check passed.

`python3 -u tests/mac_app.py --foreground` passed on the development app. The gallery check also passed after extraction of a local ad hoc build. Under concurrent load the extracted app took 7,775 ms for the two regions and 7,025 ms after swapping them. This was a deployment build targeting macOS 15 on the newer development OS. No Developer ID signature, notarisation or minimum OS run.

The local website passed 53 Node tests. In Chrome at 360, 390, 800, 1024 and 1440 CSS pixels wide, the carousel, workspace tabs and full-size viewer loaded the original forest, particle and lake images. The gallery also opened Aurora. These checks used the local site and a simulated release endpoint.

## Overlapping fog

Preview 59, 31 December 2026. Apple M5 Max, macOS 27.4, Xcode 27.3, Apple Clang 21 and Python 3.13.12. The [three opt-in rules](INTERFACES.md#overlapping-fog) cover two uniform local boxes or convex meshes. The default still requires a gap. See [intervals and lobe selection](DESIGN.md#overlapping-fog). A single grid, heat field or global atmosphere cannot participate in a pair. No DCC volume transfer, spectral scattering or moving boundaries.

### Overlap references

Ran `MTL_DEBUG_LAYER=1 python3 -u tests/interfaces.py --fog-pair` with the layered build and a separate baseline targeting macOS 15. The [independent integrals](../tests/fog_overlap.py) use known chord lengths. For two one-metre slabs displaced half a metre, compare both viewing directions, then start at the midpoint of the overlap, clip both ends, place a point source inside both, or displace a quarter metre with smooth glass. Test an inner rotated box, touching and coincident faces, a clear cutout, zero extinction with emission, a tetrahedron and opposing tetrahedra. Camera checks use 8 × 8 at 8 spp, depth 4, roulette from 5 and seed 42. Swapping inputs with their priority preserved gave identical raw bytes on each backend.

| Path | Largest absolute channel error |
| --- | ---: |
| Coincident or nested boxes | 1.69e-7 |
| Eye inside both | 1.33e-7 |
| Clipped camera | 9.36e-8 |
| Finite point shadow | 1.37e-7 |
| Glass displacement | 2.49e-7 |
| Priority cutout | 0 |
| Tetrahedron and box | 3.33e-5 |
| Opposing tetrahedra | 3.04e-5 |

The sloping probes compare a finite camera bundle with its central ray. They keep the existing 1e-4 tolerance. The [MCP test](../tests/fog_pair.py) checks schema, resolved default, failed atomic edits, edits after source removal, per-revision reports, clear priority and exact raw CLI replay. All three modes produced distinct images.

For single scattering, a directional light behind the camera illuminates two coloured layers with g = 0.45 and −0.25. Integrate the separate HG backscatter sources times the squared transmission to the camera. At 48 × 48, 256 spp, depth 1 and seed 42 the CPU and Metal means agreed to the shown precision.

| Rule | Expected linear RGB | Measured linear RGB |
| --- | --- | --- |
| Add | 0.088037, 0.221230, 0.535059 | 0.088008, 0.221588, 0.536559 |
| First | 0.088037, 0.133633, 0.324652 | 0.088094, 0.133933, 0.325907 |
| Second | 0.061676, 0.265168, 0.616273 | 0.061821, 0.264444, 0.614787 |

Largest mean error was 0.001501. The 0.006 limit covers sampling noise on this control. This tests a fixed seed and one scattering event. It does not establish convergence in dense mixed fog. `MTL_DEBUG_LAYER=1 python3 bench/fog_pair.py --phase` also passed the earlier two-way separated reference.

### Interval cost

`python3 bench/fog_pair.py --overlap --before DIR/mote-render` used the source 130 CLI with its original shaders. Use 192 × 108, 128 spp, depth 1 and seed 42. Each column has optical depth 0.4. Add overlaps two 0.5 m banks by 0.25 m. Priority puts a 0.5 m bank inside a 1 m bank. Use zero albedo or 0.75 and a constant white sky. One warm-up, then median of three alternating runs in milliseconds, excluding process launch and pipeline preparation.

| Path | Previous single | Single | Previous split | Split | Add | Priority |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Absorb, CPU | 282.31 | 248.28 | 622.87 | 427.72 | 743.57 | 507.98 |
| Absorb, Metal shading | 2.61 | 2.94 | 5.94 | 6.25 | 6.65 | 6.40 |
| Scatter, CPU | 423.54 | 512.37 | 759.74 | 973.04 | 1076.49 | 793.98 |
| Scatter, Metal shading | 5.58 | 6.93 | 13.27 | 12.74 | 15.55 | 12.07 |

App builds were running concurrently for that table. Repeating the same benchmark after the builds and regression suites ended gave these medians in milliseconds.

| Path | Previous single | Single | Previous split | Split | Add | Priority |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Absorb, CPU | 144.71 | 144.49 | 245.41 | 251.74 | 311.04 | 287.31 |
| Absorb, Metal shading | 4.01 | 3.93 | 10.62 | 7.53 | 8.25 | 7.80 |
| Scatter, CPU | 278.00 | 257.19 | 455.01 | 446.39 | 505.62 | 520.29 |
| Scatter, Metal shading | 8.46 | 8.50 | 22.34 | 23.32 | 24.93 | 20.64 |

Both earlier controls matched their corresponding new raw films byte for byte. All repeats matched. Absorbing means ranged from 0.67031920 to 0.67031926. The Add and Priority scattering mean was 0.82022532 against 0.82040022 analytically. In the second run Add cost 6.9% more Metal shading time than the current split control for scattering. Absolute timings varied with load, so use comparisons within a run.

### Preview 59 integration checks

The [Solstice overlap example](INTERFACES.md#overlapping-fog) at 480 × 300, 64 spp, seed 42 and default depth took 34,543 ms CPU and 1,737 ms Metal wall time including 890 ms shading. Relative linear RGB L2 was 0.00022797. An independent OpenEXR read matched all 144,000 RGB pixels per file to half conversion of the raw floats. The small glass scene remains noisy at this sample count.

`python3 tests/interfaces.py --minify --stress` and `--hits --stress` passed, including 32 repetitions of both smooth glass filters and 64 coincident triangles. Built the standalone OpenUSD 2605 delegate and ran `PXR_PLUGINPATH_NAME=$PWD/build/hdMote ./build/mote-usd --check-primvars`. Relative linear L2 was 9e-8. Geometry, edits, adaptive statistics, invalid topology, stop and restart passed.

Both `make -j4 test` with OpenPBR and OpenEXR and `MACOSX_DEPLOYMENT_TARGET=15.0 make -j4 HAVE_EXR=no test` in a separate baseline tree passed. The first run caught an outdated single-region schema assertion. The corrected test requires the new field in discovery, checks its absence from a resolved single region and rejects an edit without a second region. Room, thin lens and fog relative linear L2 were 1.04e-6, 3.0e-7 and 4.0e-7 on both builds. The room PNGs matched. The layered build checked 64,000 and 19,200 half RGB pixels in the two EXRs.

`MOTE_GUIDE_GALLERY=1 python3 -u tests/mac_app.py --gallery` passed on the development app and with `--bundle` pointing to the extracted local preview. The original 240 s whole-run deadline expired after ForestMotion during capture. Allow 420 s for the illustrated run including three new 256 spp renders. Each frame retains its 30 s wait limit. Sunbreak at 1024 × 576, 256 spp, with other suites running, measured the following elapsed times.

| App | Add | Wedge priority | Swap priority | Peak child RSS |
| --- | ---: | ---: | ---: | ---: |
| Development | 15.93 s | 13.42 s | 13.72 s | 1,321 MiB |
| Extracted | 16.54 s | 15.20 s | 13.78 s | 1,249 MiB |

Add and priority produced different RGB with unchanged picking. Swap preserved the exact film and picking. Removal cleared the rule and five Undo actions restored the separated pair. The Stable 64 spp gallery frames for Sunbreak, Alpenglow and Drift matched CLI and MCP raw outputs. The extracted app, USD worker and Alembic and OpenVDB helpers target macOS 15.0. The tests ran on 27.4 only.

`make check-release-guide` passed. The 74-page PDF has 72 topics, two contents pages and 28 in-app help links. Checked outlines, page titles, text bounds and contents destinations. Both local app copies include the matching PDF. On the website, 54 Node tests and `python3 tests/current.py` passed. The deployed homepage, static guide, PDF and all 57 WebP files matched the local versions.

`python3 -u tests/mac_app.py --foreground` also passed on the development app, including the Reeds orbit, native Undo and Redo, 33 CLI comparisons and 27 MCP replays. The CLI checks included the upstream USD studio and groom fixtures.

### Grid overlap reference

`MTL_DEBUG_LAYER=1 python3 bench/fog_grid_pair.py` integrates a 9-cell column along world Z from 0 to 1.125 m crossed by a 0.75-density bank from −0.1875 to 0.6875 m. Add both clipped integrals and subtract the displaced density for either priority. The bank ends halfway through cell six. Empty cells displace the uniform bank when the grid wins. Use per-metre absorption (0.5, 0.875, 1.25), no scattering or emission, a white environment and nearly axial rays. The shadow control uses a point source inside the column and a diffuse receiver behind it.

| Varying column | Full ray | Eye at 0.59375 m | Shadow to 0.625 m | Through 0.25 m of glass |
| --- | ---: | ---: | ---: | ---: |
| Add | 1.250000 | 0.773438 | 0.859375 | 0.812500 |
| Grid wins | 0.734375 | 0.328125 | 0.390625 | 0.484375 |
| Uniform bank wins | 0.984375 | 0.585938 | 0.609375 | 0.796875 |

Entries are integrated relative density in metres. At 8 × 8, 8 spp, depth 4, seed 42, the 24 cases produced 120 raw films across CPU and Metal. Independently flatten each case to 21 aligned cells at 0.0625 m spacing. Dense and sparse films matched byte for byte on each backend, including the partial edge tile. With constant density also render two uniform boxes. The maximum absolute error against RGB Beer transmission was 3.54e-7. This verifies [the reference](../bench/fog_grid_pair.py) for proportional absorption. This test predates simultaneous input. See [the implemented traversal budget](DESIGN.md#layered-grid-fog).

## Layered grid fog

Preview 60, 31 December 2026. Apple M5 Max, macOS 27.4, Xcode 27.3, Apple Clang 21 and Python 3.13.12. [Layered mist](USER_GUIDE.md#layer-fog-over-wisps) combines one static density grid with a uniform box or convex region. A priority grid replaces the other bank even in empty cells. Add retains the other bank there. See [CLI and MCP](INTERFACES.md#layered-grid-fog) and [transport](DESIGN.md#layered-grid-fog).

### Independent controls

`MTL_DEBUG_LAYER=1 python3 bench/fog_grid_pair.py` repeated the [column reference](#grid-overlap-reference) with both records active. The 24 cases now cover 216 CPU and Metal raw films at 8 × 8, 8 spp, depth 4, seed 42. The [benchmark](../bench/fog_grid_pair.py) compares live pairs, independently flattened grids and the uniform limit. Through, inside, finite shadow and glass paths stayed within 3.54e-7 of analytic RGB transmission. Dense and sparse versions matched byte for byte within each backend.

Ran `MTL_DEBUG_LAYER=1 python3 -u tests/interfaces.py --fog-pair` in both the layered and baseline builds. The [new controls](../tests/fog_bank.py) use independent RGB absorption and emission, densities 0, 1.5, 0.25 and 2, and two cuts midway through cells. At 8 × 8, 8 spp and depth 4, the largest channel deviation from the slab integrals was 1.27e-7 or less. For the 45° box and tetrahedron we check against the range over the four rays through each pixel’s corners. Maximum excursions beyond that range were 0 and 7.46e-8. The central ray alone missed the slanted chord variation. The absolute tolerance remains 2e-6.

A delta sun behind the camera at 48 × 48, 256 spp, depth 1 and seed 42 tests anisotropies 0.45 and −0.25 with different RGB scattering. The reference integrates both outward and return extinction with each backscatter phase factor. Maximum absolute channel errors in the frame means were 0.00019949 for Add, 0.000052414 for First and 0.000091849 for Second. These are stochastic results. At 40 × 32, 32 spp and depth 4, tilted 6 × 9 × 19 cells, empty tiles, partial tiles, scattering and emission gave identical films after swapping, and after changing storage on each backend. This checks replay, not multi-bounce convergence.

The nested MCP tests remove the original source, create the grid on a chosen revision, read default storage and scale, reject two grids and invalid values, then edit scale and storage. Each frozen revision matched direct CLI pixels and statistics on CPU and Metal. Validation refuses heat, keyed density and a grid attached to a convex boundary.

### Grid pair cost

`python3 bench/fog_grid_pair.py --timing --before DIR/mote-render` used Preview 59 with its matching shader sources. The 160 × 90 probe renders 32 spp, depth 2, seed 42. A 64³ box has density 4 in slices 24 to 39 and zero elsewhere. A uniform bank covers the middle three quarters of its depth. The single-grid controls use automatic storage. Times are median milliseconds across three alternating-order runs after one warm-up per configuration. CPU measures integration and Metal measures GPU shading. All repeats, prior single-grid controls and dense versus sparse pair films matched byte for byte on each backend.

| Path | Prior grid | Grid | Add dense | Add sparse | Grid wins dense | Grid wins sparse | Bank wins dense | Bank wins sparse |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Absorption CPU | 41.13 | 41.00 | 90.39 | 57.18 | 80.46 | 50.96 | 50.00 | 42.98 |
| Absorption Metal | 2.40 | 2.40 | 6.13 | 4.43 | 2.86 | 3.56 | 3.92 | 3.24 |
| Albedo 0.65 CPU | 166.68 | 170.52 | 265.27 | 274.70 | 218.30 | 212.92 | 81.25 | 75.06 |
| Albedo 0.65 Metal | 9.12 | 9.29 | 15.46 | 14.89 | 7.12 | 16.29 | 3.63 | 7.60 |

The grid alone uses 1,048,576 bytes dense or 278,528 bytes sparse, including the tile directory. The bank requires no second grid. These are buffer sizes. Sparse storage can cost more shading time, especially on short rays. The priority choices change the light transport and can remove scattering entirely within a portion of the ray.

`python3 bench/fog_pair.py --overlap --before DIR/mote-render` also reproduced both earlier uniform controls exactly (192 × 108, 128 spp, depth 1, seed 42). The one-box scattering case measured 5.84 ms before and 9.99 ms now on Metal. A follow-up using the same harness with two warm-ups and ten measurements per case gave 7.60 and 12.99 ms. Separated scattering boxes changed from 13.91 to 21.25 ms on the short run and from 16.60 to 15.00 ms on the longer run. Treat the single uniform slowdown as open. The new mixed walk is gated by Metal function constants. These measurements do not establish its cause.

A third comparison isolated the shader change. Copy the current CLI under the Preview 59 shader tree alongside its original worker. With the same scattering scene, alternate the order of those two workers and the new build, skipping two warm-ups and measuring six runs apiece. All three gave identical raw films for each case. The baseline and new one-box command times varied from 7.79 to 17.69 ms and 8.74 to 16.02 ms at 192 × 108. Repeating at 512 × 288 with the same angles produced the following medians in ms.

| 128 spp Metal | Preview 59 | Current CLI with previous shaders | Preview 60 |
| --- | ---: | ---: | ---: |
| Single | 24.130 | 24.671 | 24.399 |
| Separate | 50.456 | 51.434 | 51.382 |
| Add | 52.768 | 52.988 | 52.277 |

The larger comparison did not reproduce the scale of the short-run slowdown. It provides no evidence for assigning the small-frame variance specifically to the shader change. Keep both sizes when investigating this further.

### Preview 60 integration checks

`MTL_DEBUG_LAYER=1 build/boundaries` and the minification and hit stress checks passed, including 32 repetitions for each smooth glass filter and 64 coincident triangles. The standalone OpenUSD 2605 delegate passed `PXR_PLUGINPATH_NAME=$PWD/build/hdMote ./build/mote-usd --check-primvars`. Relative linear CPU and Metal L2 was 9e-8. Geometry, edits, invalid topology, adaptive statistics and restart passed. This exercises existing Hydra translation. The new pair is native to Mote scenes.

Rendered the [documented Solstice scene](INTERFACES.md#layered-grid-fog) with the sparse Wisps grid in the second record. At 480 × 300, 64 spp, seed 42 and default depth, CPU took 37,268 ms and Metal 3,057 ms including 1,818 ms GPU shading under concurrent test load. Relative linear RGB L2 was 0.00020814. Independently decoded OpenEXR RGB values matched half conversion of all 144,000 raw pixels from each backend. At this sample count the glass caustics and shafts remain noisy.

Built the development app using `make -j4 WITH_ALEMBIC=1 WITH_VDB=1 WITH_FINDER=1 app-usd check-release-guide` and a separate portable `app-portable-usd` with the same readers. The ad hoc local archive passed strict signature, extraction and file comparisons. The app, upstream USD worker and both cache readers target macOS 15.0. The tests ran on 27.4 only.

The [illustrated gallery](MAC.md#grid-overlap-check) passed on the development app and its portable counterpart after extraction. Sunbreak at 1024 × 576, 128 spp retained the 172,032-byte sparse Wisps grid. Swapping preserved the raw film and picking, moved the density report to the other record and blocked a second grid. Undo restored the 256 spp single-grid settings. The standard Stable gallery comparisons against CLI and MCP passed for Sunbreak, Alpenglow and Drift. These readings include other test activity and differing pipeline cache state.

| Window | Layered wall ms | GPU ms | Swapped wall ms | GPU ms | Peak child RSS MiB for gallery |
| --- | ---: | ---: | ---: | ---: | ---: |
| Development | 5169 | 2895 | 3451 | 3165 | 1477 |
| Extracted | 4927 | 2798 | 3250 | 2992 | 1432 |

The 75-page guide has 73 topics, two linked contents pages and 29 app help targets. `make check-guide` passed. Checked PDF titles, outlines, text bounds, links and the illustrated mist page. Both app copies include the same PDF. The site passed 55 Node tests and `python3 tests/current.py`. The deployed HTML, JavaScript, PDF and all 58 WebP images match the local files.

`make -j4 test` with OpenPBR and OpenEXR and `MACOSX_DEPLOYMENT_TARGET=15.0 make -j4 HAVE_EXR=no test` in the baseline tree passed. Relative linear L2 on the layered build was 1.04e-6 for Room, 3.0e-7 for Thin lens and 4.0e-7 for Fog. Inspected the previews, room EXR header and the two pixel checks. After correcting the inactive MCP path for an empty grid, reran the paired-fog validation suite separately in each build. Only the grid's density path is flagged, leaving the other bank active and retaining a priority cutout.

Twice the foreground launcher timed out waiting for native Edit menu focus. Ran `python3 -u tests/mac_app.py` directly and gave the isolated window focus at its title, without changing the camera or history. The full check passed, including the Reeds 256 spp orbit, Undo and Redo, preset EXR replay, 33 CLI comparisons and 27 MCP comparisons.

## Animated layered fog

Preview 61, 31 December 2026. Apple M5 Max, macOS 27.4, Xcode 27.3, Apple Clang 21 and Python 3.13.12. [Moving mist](USER_GUIDE.md#move-mist-through-haze), [overlapping thermal emission](INTERFACES.md#animated-layered-fog) and layered OpenVDB sequences use a single animated grid with fixed bounds and one steady region. Two separate grids are still a [research case](#two-grid-reference).

### Motion and emission accuracy

Ran `MTL_DEBUG_LAYER=1 python3 tests/interfaces.py --fog-pair` on the baseline and layered builds. The [independent control](../tests/layered_motion.py) rotates the grid 90 degrees, overlaps the middle half metre and changes the sampled density four ways. Linear keys give 1.75, 1.25, 0.75, 0.25. Hold gives 2, 2, 0, 0. Positive and reversed flow move the active cell out of or into view. At 2 fps, frame 2 and a shutter of ±1 frame, the four midpoints are 1.25, 1.75, 2.25 and 2.75. Each channel uses a separate ordered source integral at each time.

Across Add, First and Second the largest absolute linear RGB error was 5.85e-8. Both pose paths and both authored orders matched byte for byte on each backend. The ordered hot and smoke-free cases reached 1.24e-7 against a 2e-6 limit. Dense and sparse matched exactly. A moving independent emitter lit two cells after half a cell of travel. Baked and live films agreed, including a resumed three-frame Metal range. A changed bank invalidated resume. MCP replay checked defaults, negative wind, nested heat and colour edits, invalid edits and the prior revision after deleting the file.

`MTL_DEBUG_LAYER=1 python3 bench/fog_grid_pair.py` repeated the 216 earlier films including point light and glass. The [Solstice example](INTERFACES.md#animated-layered-fog) rendered on Metal at 480 × 300, 64 spp, seed 42 and four midpoint strata. The raw output remained identical after the distant-ray fix. A run before the fix took 1,638.70 ms and a run after it took 3,360.49 ms alongside the app and test suites. See the isolated medians below for comparisons.

### Motion and heat cost

`python3 bench/layered_fog.py --before DIR/mote-render --vdb` used the Preview 60 CLI and matching shaders. Each variant ran in four new processes per backend, alternating order, retaining the last three for medians. Raw 160 × 100 films, 32 spp, depth 4, seed 42 and no auxiliary passes. Every repeat matched exactly on its own backend. The static pair reproduced Preview 60 byte for byte. Each total includes load, setup, integration and resolve. Integration includes preparing each shutter pose and submitting work. GPU is the reported beauty command time. Subtracting this from integration would also include scheduling and synchronisation.

| Case | CPU total ms | Metal load ms | Metal total ms | Integration ms on Metal | GPU ms | Relative RGB L2 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Preview 60 static | 410.10 | 5.51 | 111.36 | 60.11 | 48.31 | 4.24e-6 |
| Static | 407.16 | 5.51 | 109.70 | 58.40 | 46.06 | 4.24e-6 |
| Keys | 463.80 | 11.35 | 116.22 | 52.15 | 39.69 | 1.24e-7 |
| Wind | 406.97 | 11.00 | 110.85 | 50.93 | 38.65 | 5.37e-7 |
| Four shutter poses | 453.17 | 11.31 | 123.30 | 74.61 | 44.65 | 2.18e-7 |
| Four poses with heat | 622.07 | 13.40 | 136.63 | 88.01 | 58.98 | 2.89e-7 |
| Cinder | 199.29 | 81.76 | 162.88 | 32.83 | 20.66 | 1.23e-5 |
| Cinder with bank | 340.47 | 83.87 | 183.83 | 52.35 | 38.59 | 2.52e-7 |
| Beacon | 269.62 | 164.37 | 256.07 | 37.45 | 24.37 | 1.87e-6 |
| Beacon with bank | 439.51 | 164.46 | 264.57 | 50.82 | 37.41 | 2.42e-7 |

Sparse Wisps uses a 3 × 2 × 1 metre box, scale 1.5, 0.7 per metre grey extinction and a coincident bank at half that rate. Frames 1 and 49 differ by eight Y cells. Frame 25 uses 0.125 m/s for the wind case. Two source keys cost 2,097,152 density bytes. Playhead render data took 275,200 bytes for blended keys, 172,032 with wind and 638,976 with heat. The two five-sample imports at frame 8.5 kept the same 611,520-byte render grid with or without a bank. These counts exclude geometry, the rest of the scene and temporary allocations. A second bank increased shading cost on both imports. The short measurements give no general speedup claim.

### Two-grid reference

`MTL_DEBUG_LAYER=1 python3 bench/two_grids.py` compares [three independent calculations](../bench/two_grids.py). Clip every voxel and sweep the events, sort all plane times and classify interval midpoints, or walk both grids with one live interval per grid. For 512 rays and three rules, including rotated, aligned and nearly coincident fields, the largest absolute difference was 5.56e-17 or less in double precision. Empty cells can still displace the other grid under priority.

A 64³ grid has up to 189 internal face crossings and 190 positive segments. Combining two such grids adds four endpoints. The test reached the 381-interval bound in both directions. Coincident diagonal cells gave 64 intervals. Two full scalar grids alone would take 2 MiB as 32-bit floats. Two four-channel fields would take 8 MiB before sparse metadata or animation keys.

In the proportional absorption case alone a 17-cell common lattice can represent both fields exactly. The 48 CPU and Metal films of that equivalent **single grid** covered the eye inside and outside, shadow and smooth glass, both layouts and all three priorities. Maximum absolute error was 3.45e-7 or less. These checks establish reference values for a future GPU implementation. They do not test two simultaneous device fields, different phase functions or independent clocks.

### Distant fog intersections

The two-grid research exposed a defect in existing single-grid priority. A clear box masks all except 2⁻¹⁴ metres of a cell absorbing at 8,192 per metre. The analytic transmission is exp(−0.5), or 0.60653066. With the camera at 2, 64 and 1,024 metres both renderers originally returned 0.60653067, then 1.0 at 2,048 and 4,096 metres. The near faces rounded to the same distance. Reproduced on both processors before changing the [ray origin](DESIGN.md#distance-precision-for-a-pair).

The corrected CPU and Metal workers returned 0.60653067 at all five distances. The [regression](../tests/layered_motion.py) checks 2, 2,048 and 4,096 metres, both orders, camera rays and a finite normal-incidence point light. At 8 × 8, 8 spp, depth 4 and seed 42 the largest absolute error was 5.30e-8 against the existing 2e-6 tolerance. Moving the origin does not restore precision lost in scene inputs. Very thin shapes at large absolute coordinates still need care.

### Preview 61 integration checks

Rebuilt the development app with `make -j5 WITH_ALEMBIC=1 WITH_VDB=1 WITH_FINDER=1 app-usd check-release-guide`. Rebuilt `app-portable-usd` in a second tree with the same readers and Finder, no layered SDK, `HAVE_EXR=no` and `MACOSX_DEPLOYMENT_TARGET=15.0`. Verified the minimum on Mote and all three helpers, strict ad hoc signatures, the embedded PDF and the extracted archive contents. This tests deployment metadata on the newer system. The public release contains source and documentation only.

The final `MTL_DEBUG_LAYER=1 build/boundaries` run covered the slab, shared edge and adaptive controls. Rebuilt the standalone Hydra delegate and ran `PXR_PLUGINPATH_NAME=$PWD/build/hdMote ./build/mote-usd --check-primvars` including actual Metal frames, live edits and restart. No new host volume translator was tested. Ran `python3 tests/interfaces.py --minify --stress` and `--hits --stress`, including 32 exact repeats of each smooth-glass filter. `MTL_DEBUG_LAYER=1 make test-openvdb` passed, including frozen MCPB replay. Checked the extracted reader with `python3 bench/vdb_motion.py --reader PATH` with and without `--beacon`. Also ran the earlier density key, velocity and heat benchmarks against Preview 60 and the independent source controls before the distance correction.

The illustrated guide now has 74 chapters and two contents pages. `make check-guide` verified the source, chapter metadata, 30 Mac help links and both MCP bundles. Checked the PDF outlines, chapter links, text bounds and Sunbreak capture. Checked all 59 images and the PDF against the guide manifest and deployed files.

Both final suites passed. `make -j4 test` included OpenPBR and OpenEXR. `MACOSX_DEPLOYMENT_TARGET=15.0 make -j4 HAVE_EXR=no test` ran in the baseline tree. Room, thin lens and fog relative linear L2 values were 1.04e-6, 3.0e-7 and 4.0e-7 on both. Inspected the room and sphere controls, the room EXR channel header and both half-float round trips. The source licence check retained five Blender API scripts.

In the [Sunbreak check](MAC.md#animated-layered-fog-check) frame 25 used Sparse Wisps at scale 1.5, two keys, 0.9375 m/s along local Y and 128 spp at 1024 × 576. It changed the still film and preserved picking. Swapping retained every raw byte, removal protected the moving field and undo restored the original keys. Development wall and GPU times were 6,008 and 5,606 ms. The extracted build took 7,375 and 6,954 ms. Separate suites shared the machine during these runs.

Ran `MOTE_GUIDE_GALLERY=1 python3 -u tests/mac_app.py --gallery` and the Cinder and Beacon `--vdb` checks on both builds with their matching CLI trees. Peak child RSS for the illustrated runs was 1,301 and 1,355 MiB respectively. Stable Sunbreak, Alpenglow and Drift matched CLI and MCP. Both five-file OpenVDB sequences preserved temperature and velocity after adding the bank. At time 8.5, 960 × 600 and 32 spp, the development GPU took 690 ms for Cinder and 354 ms for Beacon. The extracted GPU times were 674 and 915 ms. Both sequences changed relative to the single region, replayed exactly on swap and restored all five keys on undo.

Two earlier window runs timed out at the native Edit menu focus check. On the final development build `python3 -u tests/mac_app.py --foreground` ran to completion with the test window left untouched. The unedited Reeds orbit, native undo and redo, field editing, hair history, region drag and return all passed. At 256 spp the Reeds drag took 385 ms, undo 223 ms and redo 221 ms. Verified 33 app to CLI and 27 app to MCP comparisons, plus preset export replay.

## Two static grids

Preview 62, 31 December 2026. Apple M5 Max, macOS 27.4, Xcode 27.3, Apple Clang 21 and Python 3.13.12. [Combine two fog grids](USER_GUIDE.md#combine-two-fog-grids) in the Mac app, [CLI or MCP](INTERFACES.md#two-static-grids). The [shared CPU and Metal walker](DESIGN.md#two-static-grids) preserves both lattices, including different rotations, sparse layouts, RGB scattering and independent heat. Cells are piecewise constant. A convex region must still be uniform. This work covers native snapshots. It does not add simultaneous OpenVDB imports, a host volume translator or two animated grids.

### Accuracy and capacity

Ran `MTL_DEBUG_LAYER=1 python3 -u tests/interfaces.py --fog-pair`. An independent ruler in 1/16 m steps checked two offset grids along local Z and rotated X. Across Add and both priorities, worst linear RGB errors were 1.10e-7 for absorption and manual emission, 3.06e-7 with both heat sources and 2.34e-4 for the mean single scatter under a directional light. The additive scattering error was 9.11e-5. Dense and sparse combinations, including swapped records with reversed priority, matched byte for byte per backend. The eye test includes a zero cell displacing an occupied cell. Frozen MCP edits exercised both temperatures, defaults, zero and invalid scale, track refusal, inactive paths, authored statistics and raw replay.

For the angular test the two coincident slabs have optical depths 0.2 and 0.3, albedos 0.8 and 0.6, and asymmetries 0.55 and −0.35. For each outgoing cosine integrate attenuation over distance exactly, then use 8,192 midpoint samples per hemisphere. At 48 × 48, 256 spp, depth 1 and seed 42 the unit sky target was 0.77388152 including direct transmission. CPU and Metal mean errors were 1.56e-5 and 1.52e-5 or less. A separate unit radiance sun with a 60° half-angle behind the camera gave a target of 0.05893572 and errors below 3.68e-5. These tests exercise the two sampling techniques together.

`MTL_DEBUG_LAYER=1 python3 bench/two_grids.py` checked 1,536 ordered integrals, then 96 films on the live pair and the equivalent single lattice through the box, from inside, on a shadow and across glass. Maximum absolute error was 3.45e-7. Sixteen additional films exercised both orders and directions through the two 64³ grids. The full 381 intervals gave errors below 8.19e-7, including both thermal fields. The measured packed sizes were 2,097,152 and 8,388,608 bytes. Neither figure includes source arrays, acceleration structures, output or process memory.

### Cost of a second field

`python3 bench/layered_fog.py --before OLD/mote-render --vdb` used Preview 61 with its shaders. Render 160 × 100, 32 spp, depth 4, seed 42, one warm-up and three timed trials per case in alternating order. Wisps used Sparse at 1.5 scale. The new Billows box rotated by (13, −27, 8) degrees with g = −0.25. The last row adds density-weighted heat and independent light. Times are medians in milliseconds. Compare storage only between rows with the same light transport.

| Second region | Packed bytes for both | CPU integration | Metal render | GPU beauty | CPU vs Metal linear RGB relative L2 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Uniform, Preview 61 | 172,032 | 348.98 | 74.88 | 15.48 | 4.244e-6 |
| Uniform, Preview 62 | 172,032 | 346.46 | 74.66 | 15.37 | 4.244e-6 |
| Billows, dense | 466,944 | 594.94 | 88.24 | 22.37 | 2.44e-7 |
| Billows, sparse | 419,072 | 612.65 | 92.25 | 25.04 | 2.44e-7 |
| Billows, sparse, both heated | 1,823,232 | 1,281.88 | 105.91 | 43.27 | 7.83e-7 |

The original grid and uniform bank matched Preview 61 exactly on each backend. Dense and sparse Billows also matched exactly. Sparse saved 47,872 bytes here but took longer. In a shared chord the current walker still visits the faces of empty tiles. Emission can require a full walk after a collision. Timings include neither a host application nor a full production shot.

### Sampling two scattering lobes

`python3 bench/phase_sampling.py` compares conditional and full mixture sampling at a fixed collision. It integrates both moments with 128 quadrature nodes and checks both means against the analytic cap integral. For 750 grey cases the median RMS ratio was 0.687. The mixture was over 1% worse in 44 cases, with the largest ratio 1.314 at equal shares, g = 0.85 and 0, half-angle 120°. This deliberately isolated test excludes flight, visibility, indirect light and time.

`python3 bench/grid_sampling.py --before DIR/mote-render` compared a local two-grid prototype that used just the selected lobe with the integrated sampler. Preview 61 cannot render these scenes. Omit the optional worker to measure the current sampler alone. Both benchmarks use NumPy 2.4.4. Run without other GPU work. The 96 × 64 slab uses 256 spp and one bounce. Other scenes use 64 spp and four bounces through oblique Wisps and Billows. Alternate workers, discard the warm-up and compare eight seeds per case. RMS is the square root of the mean unbiased variance over all linear RGB pixels and channels. The last column scales the RMS ratio by the square root of the median GPU beauty time ratio, assuming variance falls inversely with time. It estimates equal GPU time and excludes scene setup.

| Scene | Conditional ms | Mixture ms | Conditional RMS | Mixture RMS | Estimated equal-time RMS ratio |
| --- | ---: | ---: | ---: | ---: | ---: |
| Coloured slab | 14.54 | 16.12 | 0.014806 | 0.008078 | 0.574 |
| Grey, identical phases | 31.38 | 32.04 | 0.045728 | 0.045697 | 1.010 |
| Coloured fog | 35.51 | 34.52 | 0.048192 | 0.045583 | 0.933 |
| Opposing lobes | 32.39 | 33.64 | 0.113605 | 0.109567 | 0.983 |
| Sun, 0.35 radians across | 35.05 | 34.94 | 0.048189 | 0.045547 | 0.944 |

The best reduction was on the coloured slab. The grey control changed little and timing variation can dominate small differences. The new estimator applies to shared collisions in two grids only. Existing uniform and single-grid scenes keep their previous sampling paths.

Two further runs used `--match-ms 75` and `--match-ms 250`. Four independent pilot seeds calibrated the sample count before the eight measurement seeds. Keep counts fixed during measurement to avoid stopping based on the rendered signal. Each pair below lists conditional then mixture. Actual medians can miss the requested time, so the last column still uses the measured time correction.

| Scene | Target ms | Samples per pixel | Median beauty ms | Linear RMS | Corrected ratio |
| --- | ---: | ---: | ---: | ---: | ---: |
| Slab | 75 | 708 / 634 | 88.03 / 78.91 | 0.008826 / 0.005139 | 0.5513 |
| Grey | 75 | 77 / 76 | 69.09 / 65.54 | 0.041669 / 0.041887 | 0.9791 |
| Coloured | 75 | 71 / 74 | 68.51 / 70.69 | 0.045854 / 0.042490 | 0.9413 |
| Opposing | 75 | 59 / 72 | 45.41 / 64.66 | 0.118485 / 0.103588 | 1.0432 |
| Sun | 75 | 78 / 84 | 82.02 / 92.50 | 0.043667 / 0.039843 | 0.9690 |
| Slab | 250 | 2561 / 2562 | 255.19 / 269.52 | 0.004642 / 0.002547 | 0.5638 |
| Grey | 250 | 305 / 376 | 226.07 / 301.01 | 0.020906 / 0.018809 | 1.0382 |
| Coloured | 250 | 277 / 277 | 222.24 / 225.11 | 0.023242 / 0.022028 | 0.9539 |
| Opposing | 250 | 248 / 230 | 177.31 / 172.82 | 0.058018 / 0.058031 | 0.9875 |
| Sun | 250 | 306 / 288 | 262.32 / 258.71 | 0.022096 / 0.021580 | 0.9699 |

Across all three runs the time-adjusted RMS reduction was 43–45% on the slab, 5–7% on the coloured mist and 3–6% under the broad sun. The grey control and opposing lobes changed sign between runs. The measurements do not support a consistent speed or noise advantage in those two cases.

### Two moving grids reference

`MTL_DEBUG_LAYER=1 python3 bench/two_grid_motion.py` bakes each source independently with CLI evaluate. It assembles static pairs at frames 0.25, 0.75, 1.25 and 1.75 at 2 fps. One field travels at +0.5 m/s along Z, the other stays still or travels at −0.5 m/s. Both moving fields lose density across opposite faces. A separate overlap computation checks the transported cells, then integrates nine 1/8 m layers with different coloured emission and extinction. At 8 × 8, 8 spp, depth 4 and seed 42, all 48 CPU and Metal films agreed with their pose integrals within 1.75e-7. The four-pose averages agreed within 1.10e-7 for all three overlap rules. Taking the average of the densities before transport through the pair instead changed the additive result by up to 0.02497 in one channel. Keep this as a regression target when adding native ownership and shutter sampling. The current app and worker still reject density animation on a pair of grids.

### Preview 62 integration checks

Built the optional reader and layered app with `make -j5 WITH_FINDER=1 WITH_VDB=1 WITH_ALEMBIC=1 app-usd build/mote-render build/mote-usd build/boundaries check-release-guide`. The separate portable build targeted macOS 15.0 without layered materials or EXR output. Checked the minimum OS in the app and three reader executables, verified the local ad hoc signatures before and after extraction, compared the extracted tree byte for byte and matched the embedded PDF. These checks ran on macOS 27.4. They do not establish operation on macOS 15.

With Metal validation enabled, the boundary, grid column and OpenVDB suites passed. Ran the two-region benchmarks with and without `--overlap`, the phase check, the previous-worker column timing and the extracted reader on Cinder and Beacon. The two `tests/interfaces.py` stress checks retained 32 exact repeats through smooth glass and stable order on 64 coincident triangles. OpenUSD 26.05 `--check-primvars` produced CPU/Metal relative linear L2 of 9e-8 and Hydra L2 of zero to eight printed decimals. This is a primvar regression control.

For a separate high-sample still, start from Sunbreak with Wisps at scale 1.5, sparse storage, extinction 0.029 per metre and g = 0.25. Add dense Billows at scale 1.35, centre (1, 4, −22), size (72, 11, 34) m, Y rotation 17°, extinction 0.0165 per metre and g = 0.43. Both use albedo 0.82. At 1600 × 900, 2,048 spp, depth 6, seed 42 and no AOVs, Metal took 241.02 s including 238.41 s of beauty commands with concurrent checks. Inspected the PNG and the PIZ half RGB EXR header. All 1,440,000 EXR pixels passed the writer round trip. The backlit branches and mist still show grain. Keep the local scene and render out of the source archive.

The shared guide now contains 75 topics and 77 PDF pages. Checked page bounds, titles, bookmarks, chapter links, contents destinations, the Sunbreak image and 31 app help links. `make check-guide` and `python3 tests/licensing.py` passed, retaining five Blender API scripts. The website passed 57 Node tests and its release metadata test. Compared the deployed HTML, all 60 images, the Drift review example and the PDF against the local files.

Ran `MOTE_GUIDE_GALLERY=1 python3 -u tests/mac_app.py --gallery` plus both Cinder and Beacon `--vdb` checks on the development and extracted apps with matching workers. Sunbreak, Alpenglow and Drift matched the CLI and MCP. The new [Sunbreak edit](MAC.md#two-static-grids-check) changed light while preserving picking. A swap preserved the raw film and geometry. Undo restored the single field. At 1024 × 576 and 128 spp the first dual-grid render took 7,784 ms in development and 4,855 ms after extraction, including 6,241 and 3,650 ms on the GPU. Peak gallery child RSS was 1,579 and 1,518 MiB respectively. Other suites shared the machine so these are functional observations. Both five-file OpenVDB shots retained motion on their original field when paired with a uniform neighbour.

Both full suites passed. Ran `make -j4 test` in the layered tree and `MACOSX_DEPLOYMENT_TARGET=15.0 make -j4 HAVE_EXR=no test` in the separate baseline. The room, thin lens and fog relative linear RGB L2 values were 1.04e-6, 3.0e-7 and 4.0e-7 in both builds. Inspected the room and sphere PNGs, the layered room EXR header and both half-float round trips. `python3 -u tests/mac_app.py --foreground` passed the Reeds native Edit menu, Free view, region, preset and field workflows with 33 app to CLI and 27 app to MCP comparisons.

## Two moving grids

Preview 63, 1 January 2027. Apple M5 Max, macOS 27.4 (26D5036l), Xcode 27.3, Apple Clang 21.0.0 and Python 3.13.12. See [controls](INTERFACES.md#two-moving-grids), [design](DESIGN.md#two-moving-grids) and the [Sunbreak guide](USER_GUIDE.md#animate-two-fog-grids).

Ran `MTL_DEBUG_LAYER=1 python3 tests/interfaces.py --fog-pair`, `--fog-motion` and `--fog-velocity` separately on the layered and baseline builds. The new 4 × 1 × 1 moving grid and 1 × 1 × 2 held grid shared one shutter. Checked either field alone in motion, both together, Add and both priorities on both pose paths. Maximum absolute transmission error was 3.84e-8 rounded up. The heated case transferred independent light through empty smoke, matched the static bake and reversed order exactly, changed at a fractional frame and rejected a changed second track on resume. MCP checked both sets of defaults, invalid owners, atomic edits and exact frozen replay. Eight 64³ keys per box validated and a ninth on the second failed.

`MTL_DEBUG_LAYER=1 python3 bench/two_grid_motion.py` compared twelve native CPU and Metal shutters with the [48 single poses](#two-moving-grids-reference) and independent nine-layer integrals. Two 1 × 1 × 4 boxes, 8 × 8 film, 8 spp, depth 4, seed 42, two fps, four midpoint times. The first bank travelled at +0.5 m/s along Z. The second stayed fixed or travelled at −0.5 m/s. The moving layers reported outflow. Worst absolute channel error was 9.96e-8 against the integral and 7.46e-8 against separately baked frames. Combining densities before transport instead lost up to 0.02497 in a channel.

`python3 bench/two_grid_motion.py --capacity` used two dense Wisps grids with eight offset keys each, opposite uniform velocities, frame 3.5 at 24 fps, four midpoint samples over one frame, 32 × 20, 8 spp, depth 4, seed 42. Source density scalars cost 16 MiB in both cases. A pose used 2 MiB packed without heat and 8 MiB with following temperatures at 1800 and 2200 K. Peak process RSS from macOS time -l was 34.6 and 164.7 MiB on CPU, 57.5 and 197.8 MiB on Metal. The two maximum absolute CPU/Metal differences were both 2.39e-7 rounded up. These fresh workers use uniform wind. Per-cell velocity keys, larger scenes and the app have separate costs.

### Finite receiver flux

The original flat and ball measurements below used the production roulette threshold of 3. See the [subsequent independent review](#preview-63-independent-review) for the isolated-depth baseline now used by default in both scripts.

Ran `MTL_DEBUG_LAYER=1 python3 bench/receiver_flux.py`. A 1.5 m square emitter of radiance 4 faces a 1 m square patch of a diffuse plane with reflectance 0.75 at a distance of 2 m. The pinhole maps equal pixel areas to equal receiver areas. Multiplying mean linear radiance by π and the patch area recovers reflected flux per channel. Seed 42 replayed exactly on each backend. The four-seed mean uses 42, 314, 2718 and 1729, 32 × 32 pixels, 1024 spp per seed.

| Path | Depth | Reference flux | CPU | Metal | Largest relative error | Two-seed relative RMS |
|---|---:|---:|---:|---:|---:|---:|
| Direct | 1 | 1.3424001 | 1.3423456 | 1.3423455 | 0.0041% | 0.181% |
| Vertical glass reflection | 2 | 0.1161426 | 0.1164838 | 0.1164837 | 0.294% | 2.20% |
| Two transmissions | 3 | 1.4473038 | 1.4428556 | 1.4428556 | 0.308% | 8.68% |

Integrate over source minus receiver offsets. Each axis has a trapezoidal weight equal to the overlap of the translated intervals. Split at the corners before Simpson integration. Doubling the subdivisions changed each reference by less than 1e-7. For reflection, unfold the source across x = 1 m and weight by dielectric Fresnel at index 3. Subtract the analytical direct contribution from the measured total. The noise column uses the complete film, including direct illumination, and divides the RMS seed difference by √2 and the first mean. For transmission, invert the lateral shift through 0.5 m of index 1.5 glass. Integrate projected solid angle with both interface transmissions. Refraction can increase the light reaching this particular patch even with Fresnel losses.

These depth limits isolate the intended paths. The reflection uses a smooth dielectric surface with angular losses. A perfect mirror, curved focusing, internal round trips and a dedicated caustic estimator need their own checks.

### Ball lens and photon radius

`MTL_DEBUG_LAYER=1 python3 bench/ball_focus.py` tests a smooth ball of radius 0.45 m centred a metre above the receiver. A square emitter of radiance 4 is 3 m above the plane. The centre of the receiver lies fully in geometric shadow. A small camera footprint extends 2.5 micrometres to either side of the axis. Depth 2 returned black. Depth 3 allows light through both interfaces. The [angular reference](DESIGN.md#focused-light-references) integrates 262,144 midpoints. A 65,536-point calculation agreed within 7e-8. Both backends gave the same measured means and noise below. Settings and seeds match the [flat test](#finite-receiver-flux). Noise uses the axial reference as denominator.

| Index | Emitter side | Reference | CPU and Metal | Gain over unobstructed reference | Two-seed relative RMS |
|---|---:|---:|---:|---:|---:|
| 1.33 | 20 cm | 0.284578 | 0.283768 | 67.15× | 11.13% |
| 1.50 | 20 cm | 0.202044 | 0.201886 | 47.68× | 13.73% |
| 1.50 | 5 cm | 0.096794 | 0.096790 | 364.94× | 20.04% |

These are local radiance ratios relative to the corresponding unobstructed square. The smaller source emits less power and has a lower absolute peak at this probe. Neither the gain nor agreement of the means measures image convergence.

`python3 bench/ball_photons.py` ran a separate NumPy 2.4.4 forward experiment on CPU. Eight PCG64 seeds (42 to 49), each 524,288 paths in eight batches. Seed 42 repeated exactly. Mean incident flux was 0.025367 against 0.025383 for the 20 cm source and 0.001589 against 0.001590 for the 5 cm source. The reference is π times radius squared times source radiance times the solid angle of the emitter at the sphere centre. Tracked transmitted and downward power separately. Each is bounded by the incident estimate.

For the 5 cm source at index 1.5, a 25 mm disk gave 0.04042, 58.25% below the axial value. At 12.5 mm it gave 0.08733, 9.78% low. At 6.25 mm it gave 0.09480, 2.06% low. The corresponding sample standard deviations across seeds were 0.11%, 0.47% and 0.86% of the axial value. A smaller disk resolves the peak at a noise cost. These are differences between a finite-area estimator and a point reference. This is a bounded reference experiment without a spatial index, production photon pass, Metal photon tracer or equal-time comparison.

### Two winds in Sunbreak

For a separate high-sample test start with the [Preview 62 Sunbreak pair](#preview-62-integration-checks). Give Wisps a local Y velocity of +0.9375 m/s and Billows −0.6875 m/s. Both have one key at frame 1. At frame 25 in a 49-frame 24 fps clip the reported shifts were +4 and −3 cells. The first field retained its density, while the second lost 2541.54 of 81247.80 unscaled cell units through the boundary. Use four midpoint slices from −0.5 to +0.5 frames.

Rendered at 1280 × 720, 1024 spp, depth 6, seed 42, Metal, no AOVs, image output. Wall render time was 187.29 s including 186.06 s in beauty command timestamps while other tests used the GPU. This is a functional check. Do not use this timing for speed comparisons. Inspected the PNG and PIZ half RGB EXR header. The writer verified all 921,600 pixels. Grain remains on shaded trunks, branches and in the mist. The app walkthrough uses its own 128 spp shot and different winds.

### Preview 63 integration checks

The guide has 76 topics, 59 illustrated tasks and 17 reference chapters. Ran `make check-guide` and `make -j5 WITH_FINDER=1 WITH_VDB=1 WITH_ALEMBIC=1 app-usd check-release-guide`. Checked 32 app help topics, both contents pages, links, titles, bounds and bookmarks across 78 PDF pages. The current two contents pages now hold 38 entries each. Expand the index before adding another chapter. Both source-only MCP bundles passed the launcher checks. The site passed 58 tests and the metadata check. The deployed guide matched all 63 local asset hashes.

The local portable build targeted macOS 15.0 without EXR writing or OpenPBR. Verified the app and three helper minimum OS entries, the embedded guide, ad hoc signature and a byte-for-byte archive extraction. Actual runs were on macOS 27.4. There was no public Mac binary.

Under Metal validation ran `build/boundaries`, `python3 bench/two_grids.py`, `python3 bench/fog_grid_pair.py` and `make test-openvdb`. The dense 381-interval reverse probes with 2 and 8 MiB packed fields both gave maximum error 6.53e-7 rounded up on both backends. The OpenVDB checks cover the existing single-sequence importer. Combining two cache sequences in one import remains separate.

Ran `MOTE_GUIDE_GALLERY=1 MOTE_CAPTURE=ForestTwoWinds python3 -u tests/mac_app.py --gallery` in development and repeated the illustrated gallery on the extracted app without capture. At frame 25 the two moving layers changed beauty and preserved geometry. Swapping replayed both buffers exactly. Protected removal, clearing one track, reverting to the original single-track form and undo all passed. The new 1024 × 576, 128 spp Sunbreak render took 9.51 s and 14.75 s respectively with concurrent work. Sunbreak, Alpenglow and Drift matched the CLI and MCP workers. Both apps accepted Cinder and Beacon via `tests/mac_app.py --vdb`.

The first suite runs caught the missing guide chapter and an outdated exact list of animation fields. Added the chapter, retained the exact inventory and now check the required keys and full properties on each owner. Repeated `make -j4 test` in the layered tree and `MACOSX_DEPLOYMENT_TARGET=15.0 make -j4 HAVE_EXR=no test` in the isolated baseline. Both passed, including licence checks for the five Blender API scripts. Room, thin lens and fog relative linear L2 were 1.04e-6, 3.0e-7 and 4.0e-7 respectively in each tree. Inspected the two original PNG controls, identical across builds. Both layered EXRs passed the writer checks. The room EXR has a 160 × 120 PIZ data window. `python3 -u tests/mac_app.py --foreground` passed, including the native Reeds Edit menu checks and CLI and MCP comparisons.

### Paired wind timings

After the suites finished, ran `python3 bench/layered_fog.py --before OLD/mote-render --vdb` against b06af3f with its shaders. The 160 × 100 chart uses 32 spp, depth 4, seed 42 and no AOVs. Wisps and rotated Billows each have sparse storage. Winds use ±0.125 m/s along each local Y at frame 25 and 24 fps. Blur divides the same budget across four midpoint poses over two frames. The hot pair adds density-driven colour to Wisps and independent 1900 K emission to Billows. Four draws per backend and case with alternating traversal of the cases, first timings discarded. All repetitions matched byte for byte within each backend. The uniform neighbour control also matched the previous worker exactly.

| Case | CPU integration ms | Metal load ms | Metal render ms | Metal beauty commands ms | Relative RGB L2 |
|---|---:|---:|---:|---:|---:|
| Two stationary fields | 1197.10 | 7.07 | 142.49 | 65.58 | 2.43e-7 |
| Moving Wisps | 1228.54 | 12.02 | 139.69 | 60.30 | 4.87e-7 |
| Opposing winds | 1173.51 | 14.39 | 153.37 | 60.87 | 1.74e-7 |
| Opposing winds with blur | 1203.85 | 14.20 | 146.52 | 49.88 | 3.01e-5 |
| Both heated with blur | 2832.61 | 15.37 | 198.81 | 100.54 | 2.37e-5 |

Reported medians are separate, not additive. Motion changes occupancy and path lengths. The two winds used 1,343,488 bytes of scalar keys. At the playhead the two packed fields used 172,032 and 227,584 bytes without heat, 638,976 and 1,184,256 bytes with it. Host preparation, pipeline setup and readback affect total time. Lower command time for one blurred case does not establish a speedup. Layered Cinder and Beacon relative errors were below 2.52e-7. These keep one imported grid and a uniform neighbour.

Also ran `bench/grid_sampling.py`, `bench/phase_sampling.py`, `bench/fog_grid_pair.py --timing`, `bench/fog_pair.py` with separation, overlap and phase, and both single-field benchmarks with the previous worker. In `bench/fog_motion.py`, Solstice at 480 × 300 and 64 spp took median GPU times of 631.25 ms dense and 881.27 ms sparse over 15 draws. The sparse field used 172,032 to 275,200 bytes versus 1,048,576 dense. In `bench/fog_velocity.py` the single-key wind took 624.28 ms and the two-key wind 605.46 ms on the same chart. The old fade replayed exactly on both backends.

## Preview 63 independent review

1 January 2027. Apple M5 Max, macOS 27.4, Xcode 27.3, Python 3.13.12. [Phase 0](REVIEW_PROTOCOL.md) reviewed source 135 (`055f91e`) against source 134 (`b06af3f`). Claude Code 2.1.358 inspected a source export. T3 Code recorded the baseline as requiring changes. The review covered the moving grid changes, the associated interfaces and the focused-light references. It was a targeted review, with no claim of a complete renderer audit.

### Reference corrections

Ran `MTL_DEBUG_LAYER=1 python3 bench/receiver_flux.py` and `MTL_DEBUG_LAYER=1 python3 bench/ball_focus.py` with both `--roulette 3` and `--roulette 65`. Each camera used 32 × 32 pixels, 1,024 spp and seeds 42, 314, 2718 and 1729. The first seed replayed exactly on each backend. Both scripts now default to 65, above the maximum test depth. The artist default remains 3.

| Probe | Original relative RMS | Isolated relative RMS | Isolated prediction |
|---|---:|---:|---:|
| Flat slab | 8.68% | 7.17% | Spatially varying |
| Ball 1.33, 20 cm | 11.13% | 9.43% | 9.65% |
| Ball 1.50, 20 cm | 13.73% | 11.59% | 11.63% |
| Ball 1.50, 5 cm | 20.04% | 17.13% | 17.11% |

For the ball, a successful path contributes source radiance times reflectance divided by survival probability. At event three survival is 0.75 with production roulette or 1 with termination disabled. The predicted relative RMS for the pixel mean is √((successful contribution / reference − 1) / spp). Two-seed RMS must be within 12% of this value, about five relative standard errors for 1,024 independent Gaussian differences. The four-seed mean must be within six predicted standard errors plus 0.000002 for quadrature. These are regression margins, not confidence guarantees. Replacing the old fixed 3% error allowance makes the axial test stricter while accounting for fewer contributing samples at the edge.

| Offset from axis | Analytic radiance | CPU and Metal, 5 cm source at index 1.50 |
|---|---:|---:|
| 0 mm | 0.0967942 | 0.0967619 |
| 6.25 mm | 0.0927223 | 0.0924983 |
| 12.5 mm | 0.0565036 | 0.0564945 |
| 25 mm | 0.0121408 | 0.0122459 |
| 40 mm | 0.0057498 | 0.0057306 |

The [off-axis integral](DESIGN.md#checking-the-spatial-profile) agreed within 0.000002 between 65,536 and 262,144 midpoints. Depth two stayed black. The flat slab gave 1.444873 against 1.447304. The four receiver strips passed within six empirical standard errors plus 0.000002, capped at 1% of each target. All three flattened films and the reversed reflection failed the spatial checks as intended. These tests cover ideal interfaces and the selected cross-section. Internal reflections, additional source shapes and an equal-budget estimator comparison remain open.

### Grid ordering and editing

`MTL_DEBUG_LAYER=1 python3 tests/interfaces.py --fog-pair` passed with two coincident Wisps grids, extinction 2/m, albedo 0.85, anisotropy 0.45 and velocities ±0.25 m/s. At frames −1 and 1, 2 fps, 16 × 16, 8 spp and seed 42, both backends reproduced their own linear film exactly after swapping and baking. Still renders always use the full pose path. The coincident case now also compares four midpoint shutter samples across frames −1 to 1 with and without a fixed camera track to exercise full evaluation and retiming separately. `build/pose-order` checks the internal order through retiming as density falls from one to zero and returns to a tie. This also catches a stale order when equal films would hide it.

The key editor previously retained a retimed selection when swapping tracks with the same profile. The new gallery check sets the playhead to 25, selects 40 on one Wisps track and swaps to the other with keys at 1 and 30. The expected selection is 1. A duplicate retime must keep the current key and Reset must clear the selection. This checks editor state separately from transport and render replay.

The phase runner's offline tests cover omitted links and private directories, staged versus working files, rejected and empty reports, reuse, corrections and stale evidence. The full suite includes the direct ordering check and both light scripts. The [guide](USER_GUIDE.md) retains 76 chapters. Both contents pages and the two-grid animation page changed. The other 75 rasterised pages matched the previous edition.

### Review corrections

A corrections-only pass identified three weaknesses in the checks. The original export sat inside the checkout and Claude Code detected parent Git metadata. The runner now uses a system temporary directory and checks that Git cannot discover a repository there. The phase base is pinned so later reviews cover the original delta and its fixes. The runner lists omitted files locally. Reviewers only receive the count. These controls do not inspect source for private text.

The initial ordering test target preceded its Make variable dependencies. After moving the rule, `make -n -W src/scene.h build/pose-order` scheduled a rebuild. Removing the pose-order update in a disposable copy made the test fail at frame 1. The unmodified test passed. The probe compiles without the optional material flag. `python3 tests/phase_review.py` exercised both the outside-repository check and a rejected change of comparison base. A separate test commits an intermediate milestone in a temporary repository and checks that the next phase cannot start there.

## Focused light on Metal

1 January 2027. Apple M5 Max, macOS 27.4, Xcode 27.3, Python 3.13.12 and NumPy 2.4.4. [Phase 1](../ROADMAP.md#ten-development-phases) compared the [isolated kernels](DESIGN.md#focused-light-on-metal). For this ball lens, the guide with a separate sequence in each cell gave the lowest spatial and frame-difference errors. It is the first candidate for testing with more interfaces. The production integrator, controls and guide edition are unchanged.

### Independent checks

Ran `make build/focus build/mote-render`, then `MTL_DEBUG_LAYER=1 python3 bench/focus.py`. A lossless mirror at x = 1 m reflected 0.444039 units of power per channel into the unit patch against 0.444063 by virtual-source integration. The four strips from left to right gave 0.302072, 0.383076, 0.484434 and 0.606572 per square metre. Each used 256 pixels, 16,384 samples per pixel and four seeds. This excludes the direct term. The earlier [dielectric reflection](#finite-receiver-flux) loses power at the boundary. The lossless mirror is confined to the study.

The [ball](#ball-lens-and-photon-radius) uses index 1.50, radius 450 mm, a square 50 mm light of radiance 4 and a receiver with reflectance 0.75. A 33 × 33 array at 2.5 mm pitch spans an 82.5 mm square. Move the light along X by −20, −10, 0, 10 and 20 mm. The predicted peak moves the other way from +10 to −10 mm. The X centroid within the finite receiver moves from +7.239 to −7.239 mm. Across all five positions, increasing angular midpoints from 8,192 to 32,768 changed point radiance by at most 5.45e-7. Increasing the area integration from 2 × 2 to 4 × 4 points per pixel changed flux by at most 0.00238%. The centred area integral gave 0.00035450 per channel.

The regular test checks the previous meridian integral, reflected coordinates, a light move and exact return. A reversed moving image fails. At 48 blocks, the four-seed mean error at +20 mm fell from 0.905% with the random guide to 0.625% with cell-local strata. The two-frame residual fell from 2.399% to 1.533%. The regression requires both reductions to exceed 10% at this fixed work count and the latter spatial error to stay below 0.8%. The photon test checks sorted counts and all 1,089 disks against the unsorted paths at radii 0.5, 3.125 and 12.5 mm. It rejects out-of-range pass, sample and radius requests. Also repeated `bench/receiver_flux.py` and `bench/ball_focus.py` with Metal validation and `python3 bench/ball_photons.py`. The independent 6.25 mm fixed disk gave 0.094797 against 0.096794 on axis.

The mirror is a static control. The worker rejects a nonzero light offset for that mode. Ran `python3 tests/focus_timing.py` to exercise both calibration limits, drift rejection and the interpolation model. On this machine a 20 ms target exhausted the 256-pass limit at about 11 ms. The script now checks for distinct counts on opposite sides of the target during calibration, before it records the sweep or renders the production controls.

### Matched time and memory limits

Use `python3 bench/focus_budget.py --ms 2 --batch 65536 --output build/focus.npz` with a quiet GPU. Repeat with 32768 and 16384 and distinct output paths. We called `checked_measure` for each pool, then `report` with a common reference and production run. With `--output`, a sweep rejected by the timing checks saves the measured data with `status="rejected"` and exits before the references. A calibration failure produces no archive. The subsequent [Phase 2 checks](#glass-and-liquid-beams) added a measured checkpoint. Check the exit code and use fresh filenames. The command combines those steps for one pool. Seeds were 42, 314, 2718, 1729, 71, 503, 1427 and 3923. Use one seed across each five-position trajectory. Rebuild guides and photons for every position. Each pool repeated all 80 seed-42 frames exactly. Local archives hold both reference grids, all films and individual costs.

A preliminary 3 ms sweep had inconsistent cost per block. The [review](REVIEW_PROTOCOL.md) found changes of up to 28% between counts. We discarded those estimates, parallelised the bin clear and prefix scan and tested a shorter 2 ms target. The corrected script freezes two measured counts per method before recording errors. Reject the entire set if any pair fails to bracket the target, if median GPU cost per block differs by over 5% within a pair, or if the median of the fixed control in any trajectory differs from its overall median by over 5%. Count the pilot as eight blocks for this check. The control repeats the same 96-block projected ball workload before each group of 16 trials.

A second check found that a different scramble for the light pair still left the upper bits correlated with the direction pair. The original index missed 19 of 35 four-bit projections. At 36 and 59 passes of 65,536 photons and 3.125 mm initial radius, independent light draws reduced noise variance by 5.2% and 8.6% respectively. The [balanced permutation](DESIGN.md#focused-light-on-metal) reduced it by 5.5% and 1.4% and reduced squared temporal error by 7.4% and 2.3%. The effect varied with radius and pass count. We chose the permutation for joint coverage and preservation of both two-dimensional nets. It passes all 35 checks. Reverting the light index in a temporary kernel fails the occupancy test.

After the change we repeated the sweep and retained the first passing set for each pool. The 32,768 pool rejected two sets for control drift. Both other pools passed on the first attempt. The largest pool's repeated control gave 1.216 / 1.219 / 1.225 ms at percentiles 10 / 50 / 90. Its median per-block ratios ranged from 0.987 to 1.037. Scheduling outliers remain. The higher-count per-cell guide took 2.497 to 3.522 ms between percentiles 10 and 90, versus 2.486 to 2.746 ms for the middle disk. Treat close rankings as unresolved.

**What the numbers measure.** Each pair gives counts and median GPU and host times over 40 frames each. Camera blocks contain 256 final draws per point. The learned guides also spend 2,048 pilot draws per point. A merge block here emits 65,536 photons. GPU times include training or clearing, emission, sorting and gathering. Host times cover command encoding through completion. Neither includes compilation, buffer allocation, reference generation or output. Every trial uses the same preallocated Metal buffer pool for its batch size. Only merging uses the photon buffers. The active camera film is 4,356 bytes. The equal pool budget excludes threadgroup storage, driver allocations and process memory.

**Scope.** These timings compare two implementations on 1,089 receiver points. Merging pays five compute encoders per pass and shares the photons between sensors. Camera work scales with the sensor count. Stage times and a receiver-count sweep remain unmeasured. This ranking cannot choose an estimator for a full-resolution frame.

| Method | Blocks | GPU ms | Host ms | Error | Noise | Temporal error |
|---|---:|---:|---:|---:|---:|---:|
| Cosine hemisphere | 118 / 197 | 1.497 / 2.491 | 1.673 / 2.671 | 3.960% | 3.965% | 2.514% |
| Projected ball | 118 / 197 | 1.495 / 2.494 | 1.668 / 2.674 | 1.713% | 1.709% | 1.107% |
| Learned guide | 91 / 154 | 1.461 / 2.478 | 1.640 / 2.639 | 1.167% | 1.167% | 1.473% |
| Stratified projected ball | 102 / 170 | 1.503 / 2.500 | 1.672 / 2.683 | 1.188% | 1.187% | 1.011% |
| Guide with per-cell sequences | 82 / 137 | 1.553 / 2.541 | 1.745 / 2.743 | 0.742% | 0.741% | 0.865% |
| Merge from 6.250 mm | 34 / 57 | 1.495 / 2.475 | 1.726 / 2.728 | 5.544% | 0.747% | 6.758% |
| Merge from 3.125 mm | 35 / 59 | 1.481 / 2.493 | 1.706 / 2.746 | 1.669% | 1.503% | 2.286% |
| Merge from 1.563 mm | 36 / 60 | 1.504 / 2.503 | 1.731 / 2.761 | 2.977% | 2.942% | 4.141% |

The final three columns are **interpolated estimates at 2 ms**. Interpolate squared errors between the two measured medians, then take the square root. At the lower count the per-cell guide gave 0.841% to 0.872% spatial error across seeds. Even at the higher count the best merge radius gave 1.386% to 1.633%.

If squared error falls exactly as the reciprocal of GPU time, the straight line overestimates RMS by 3.01% to 3.50% relative across these intervals. This is a sensitivity check. Pilot work, stratification and smoothing bias can change the curve. The measurements do not resolve the small gap between the learned guide with random draws and the stratified projected ball. Across all three memory limits, the per-cell guide's worst individual trajectory beat the best merged trajectory for both spatial and temporal error, considering both measured counts without interpolation.

| Photons per pass | Shared buffer bytes | Per-cell guide error | Middle disk error | Guide temporal error | Middle disk temporal error |
|---|---:|---:|---:|---:|---:|
| 16,384 | 532,744 | 0.739% | 2.387% | 0.862% | 3.325% |
| 32,768 | 1,057,032 | 0.746% | 1.927% | 0.870% | 2.682% |
| 65,536 | 2,105,608 | 0.742% | 1.669% | 0.865% | 2.286% |

Error uses the sum of squared linear residuals over the five grids divided by summed squared reference values and seed count. Noise uses sample variance across seeds. Subtracting noise variance from mean squared error estimates squared bias. At fixed interpolation weights, delete one complete seed trajectory from both endpoints in turn and estimate the jackknife standard error. Report bias as unresolved unless the squared estimate exceeds twice its standard error. This screen excludes timing uncertainty. At 65,536 photons the widest and middle disks gave relative bias magnitudes of 5.49% and 0.73%. The narrow disk's squared estimate was 2.05e-5 with standard error 1.23e-5. Its bias remains unresolved. Temporal error differences consecutive residuals before normalising against the last four reference grids. It includes changing bias as well as random flicker.

At the higher counts in the largest pool, peak errors for the per-cell guide from leftmost to rightmost light were +0.047%, −0.152%, −0.063%, −0.010% and −0.034%. The middle disk gave −0.392%, −0.391%, −0.385%, −0.381% and −0.414%. Measure at the peak of each reference, keeping the largest absolute deviation. An opposite-sign test guards against cancellation. Relative L2 of the eight-seed means in the tail below 0.01 radiance was 0.784% and 1.280%. Worst centroid offsets were 0.00374 and 0.00192 mm. Maximum flux errors against the area integral were 0.0087% and 0.0169%. The middle disk shrank to 1.584 mm after 59 passes. Its median final pass kept 26,668 paths in the padded grid. Paths outside the grid, misses and zero powers share a separate bin.

At the 256-pass limit, 16,777,216 emitted paths reused the largest pool. With Metal validation enabled, seed 71 and the light at +40 mm, the 12.5 mm initial disk replayed exactly after a 0.5 mm run at −40 mm. Deliberately removing cell-local strata or skipping the last column of bins in temporary copies failed the guide comparison and brute-force disk test respectively.

### Renderer control and limits

The normal CLI rendered the patch at −20, 0 and +20 mm on CPU and Metal at 4,096 spp, depth 3, roulette 65 and the first four seeds. Each backend repeated seed 42 exactly. The four-seed means differed from the area-integrated films by 5.91% to 6.14% in relative linear L2. Flux errors stayed below 0.286%. Paired CPU to Metal L2 over all four seeds was 0.000398 at −20 mm and zero at 0 and +20 mm. Median Metal beauty commands took 170.6 to 172.5 ms. These timings include the actual camera and scene traversal. The compute probes start at known sensor locations and assume the sphere, so their timings cannot establish a production speedup.

This result is specific to an ideal ball and one light over five poses. The study has no general guide construction, occluding geometry, shutter integration, rough transmission, spectral dispersion, multiple internal reflections, volumetric merging or artist controls. Test these paths separately and account for overlap with ordinary paths before incorporating a new estimator in beauty. No commercial renderer, host plug-in or second device was measured.

## Glass and liquid beams

1 January 2027. First [Phase 2](../ROADMAP.md#ten-development-phases) milestone. Apple M5 Max on macOS 27.4, Xcode 27.3 and Python 3.13.12. Built the CLI with the layered SDK and OpenEXR and separately with a macOS 15 deployment target without either. Ran `MTL_DEBUG_LAYER=1 python3 bench/liquid.py` on both. The [parallel-wall reference](DESIGN.md#nested-interiors) is independent of renderer geometry, Fresnel, throughput and absorption functions. A one-seed version runs in `make test`.

**Setup.** Two closed convex boxes. Along the beam axis there are 20 mm of glass on each side of 160 mm of liquid. Absolute indices are 1, 1.52 and 1.33 for air, glass and liquid. The glass absorbs red at 12 per metre, the liquid absorbs green at 3 per metre and blue measures the probability of the selected path after removing the squared index ratio. A narrow pinhole sees a 1 mm wide unit-radiance detector centred on the calculated intercept. Behind a totally reflecting interface, a 1.7 m wide detector checks for leaks. Use 24 × 24, 256 spp, seeds 42, 314, 2718 and 1729 with roulette disabled and depth equal to the prescribed interface count. Use raw linear films. Displacing the narrow target by 3 mm at 65° outside and just below the liquid escape threshold gives black. Both backends replayed seed 42 exactly for the oblique exterior and reflected liquid paths.

**Critical angles.** The 16 cases include incidence from air at 0°, 35° and 65°, an inside view at 32°, plus transmission and reflection 0.05° below and above each of three thresholds. The effective liquid escape angle through the wall uses the index of air because the two planes are parallel. A ray returning to liquid must transmit through the liquid and glass interface twice, so even a perfect reflection at the outer wall gives less than one for that path.

| Beam | Predicted probability | CPU | Metal |
|---|---:|---:|---:|
| Through both walls at 65° | 0.757332 | 0.756966 | 0.756966 |
| Glass to liquid at 60.99498° | 0.227787 | 0.227868 | 0.227870 |
| Glass to air at 41.08951° | 0.223979 | 0.224247 | 0.224238 |
| Liquid through glass to air at 48.70347° | 0.197717 | 0.197342 | 0.197345 |
| Return to liquid at 48.80347° | 0.982468 | 0.982468 | 0.982468 |

All three above-threshold transmissions were exactly black. For a nonzero path use six standard errors of the Bernoulli probability plus 0.0001 for finite angular spread and floating-point arithmetic. The largest absolute error was 0.000654. The paired CPU and Metal guard of 0.0003 is separate from the independent accuracy check.

**Correction.** The unmodified worker at `fe68727` failed the 20 µm distance limit. For the inner transmission at 60.99498°, the last 2 mm of axial separation represents 64.343 mm of liquid along the refracted ray. The normal offset used to avoid self-intersection shortened the inferred distance by 34.18 µm on CPU and 33.74 µm on Metal. Both passed after measuring the last segment to the same analytic light from the physical vertex. Across all beams and both builds the worst remaining glass and liquid errors were 1.21 and 5.44 µm. No change to the limit. Median render times with validation across the 64 primary films per backend were 56.3 ms CPU and 73.3 ms Metal on the layered build and 50.1 and 72.6 ms on the baseline. These are small diagnostic frames including setup. They do not establish a throughput improvement.

**Limits.** The fix applies to the length used for attenuation. It does not move the ray used for visibility. An edge visible only from the offset position retains the original length. The test measures selected smooth paths in a sealed cell. It leaves exact critical incidence, open vessels, contact between separate meshes, rough boundaries, curved liquid surfaces and time-varying waves unverified. No new artist controls or changed guide steps.

**Benchmark safeguards.** Two follow-ups from the focused-light review passed `make test-focus-timing` and a new `python3 bench/focus_budget.py --output build/phase2/beam.npz` run. A 1.5% gain applied only to the Metal samples could pass the independent Monte Carlo tolerances. A paired relative L2 check now rejects it. The 0.002 limit is specific to the same-seed 4,096 spp ball chart. It allows five times the observed 0.000398 edge discrepancy while staying well below the gain test. Both other paired films agreed exactly. It is separate from the per-backend physical checks.

The optional timing command now checks the two executables and asks for a fresh archive in an existing folder. The first checkpoint after valid timings has `status="measured"`. The final archive replaces it with `status="accepted"` only after the references, production controls and metrics pass. A forced renderer interruption and a failed final write preserved the measured checkpoint. A rejected timing set remains labelled `rejected`. Only accepted archives support a published comparison.

**Integration checks.** `MTL_DEBUG_LAYER=1 build/boundaries` passed on both builds. The baseline `python3 tests/interfaces.py --hits --stress` passed 64 coincident triangles. On the layered build, `python3 tests/interfaces.py --interiors` preserved the sphere and mesh revisions through the CLI and MCP. `python3 tests/interfaces.py --minify --stress` kept the flat and smooth glass controls. Rebuilt the upstream delegate and ran `PXR_PLUGINPATH_NAME=$PWD/build/hdMote ./build/mote-usd --check-primvars`. OpenUSD 26.05 rendered on Metal, accepted buffer edits and restarted. CPU and Metal relative linear L2 was 9e-8. `python3 bench/immersed.py --before DIR/build/mote-render` with the original worker and matching shaders kept the earlier control films and geometry exact. All four scenes had zero ID mismatches.

Built `make -j4 WITH_FINDER=1 WITH_ALEMBIC=1 WITH_VDB=1 app-usd check-release-guide`. The `python3 tests/mac_app.py` window run on the local Mac rendered Tidepool, its matched-index edit and Stillwater at 640 × 400, 256 spp in 1.208, 1.387 and 1.832 s respectively. Other checks ran concurrently. All three raw colour films matched the CLI and MCP byte for byte. The packaged shader source matched the shared integrator.

Both the macOS 15.0 deployment build without optional SDKs (`make -j4 HAVE_EXR=no test`) and the layered `make -j4 test` passed on macOS 27.4. Room and sphere PNGs matched across builds. All 19,200 and 64,000 RGB half pixels passed the EXR checks. With an idle GPU, `python3 bench/lights.py` gave CPU/Metal relative L2 of 9e-8 for uniform and 5e-8 for power sampling across 64 lights. At 128 spp the respective RMS relative errors against quadrature were 0.44733 and 0.01105. In `python3 bench/geometry.py` all six 640 × 400, 128 spp pairs had identical beauty and invariant geometry. The median geometry command took 0.082 ms.

A separate rough-interface experiment exposed a pre-existing Metal visibility gap for very narrow oblique beams aimed at the diagonal of a triangulated plane. A black blocker reproduced it without any glass on the previous worker. The sealed-cell probes use an off-diagonal target. Track the blocker separately before relying on diagonal rough-interface results.

## Rough glass and camera visibility

1 January 2027. Apple M5 Max on macOS 27.4, Xcode 27.3 and Python 3.13.12. Built `make build/mote-render build/rough-reference`. Ran `MTL_DEBUG_LAYER=1 python3 bench/rough.py --before OLD/build/mote-render` against `a2d9aa1` with its own shaders. The root test runs the eight single-seed cases with `--check`.

**Setup.** A 24 × 24 pinhole film sees an index 1.5 boundary at the origin. The camera is 0.1 m above the plane. Beam half-spans are 2e-6. Trace one event at 512 spp with roulette disabled, using seeds 42, 314, 2718 and 1729. Two adjacent rectangles at z = −0.25 m measure transmission to either side of the ideal Snell direction. Above the smooth escape angle, split at x = 0.375 m. A third rectangle at z = 0.25 m measures reflection. Each side covers an 8 × 8 m square. Scale transmitted radiance by the squared relative index. Compare the three raw channel means directly to the [independent slope integral](DESIGN.md#rough-glass-and-camera-visibility).

| Incidence | GGX α | Left transmission | Right transmission | Reflection | Full outgoing power |
|---|---:|---:|---:|---:|---:|
| Air 0° | 0.36 | 0.474808 | 0.474808 | 0.033479 | 0.983178 |
| Air 35° | 0.02 | 0.470800 | 0.485999 | 0.043119 | 0.999922 |
| Air 60° | 0.20 | 0.283443 | 0.615301 | 0.072517 | 0.972057 |
| Air 75° | 0.70 | 0.018122 | 0.613870 | 0.044571 | 0.677032 |
| Glass 0° | 0.36 | 0.405139 | 0.405139 | 0.047178 | 0.859176 |
| Glass 39° | 0.25 | 0.469386 | 0.044697 | 0.365910 | 0.881746 |
| Glass 45° | 0.20 | 0.061453 | 0.246820 | 0.591727 | 0.903126 |
| Glass 52° | 0.20 | 0.025548 | 0.118721 | 0.739787 | 0.889263 |

The table gives quadrature targets. The final column integrates the full outgoing hemispheres, including power outside the detectors. Doubling the slope grid from 1,024 × 2,048 to 2,048 × 4,096 changed any integral by at most 8.29e-6. The visible-normal measure integrated to within 2e-6 of one in every case. Test each detector within six standard errors estimated from the per-pixel means plus 2e-5 for quadrature and 1e-4 for the finite camera and single precision. Worst absolute channel error was 0.000757. Worst difference of paired CPU and Metal channel means was 0.0000467 against a separate limit of 0.0003.

**Physical limit.** At 52° from inside, local facets can still transmit even though a smooth boundary would totally reflect. At 75° from air with α = 0.70, the single-scattering model accounts for only 67.70% of incident power. The missing 32.30% cannot be explained by detector size. This is a model limitation. The comparison does not validate multiple scattering, nested rough materials, water motion or an open vessel.

**Opaque control.** Before the fix, the 60° air test measured 0.671180 in the right detector on Metal against 0.615137 on CPU. Replacing the interface with black diffuse material left 101 of 576 pixels illuminated at 60° and 214 at 52° with 64 spp, seed 42 in both Fast and Stable modes. Translating the box 0.137 m in y moved the shared diagonal off the beam and removed the signal. Widening the neighbour search alone still leaked. Compensating the edge arithmetic alone still left 28 lit pixels at 52°. With both changes every pixel was black. A real 2⁻²¹ m opening between two panels passed unit radiance at every pixel and retained the light ID. The search changes camera misses in front of finite lights. It cannot recover a missed foreground object when traversal already returned a more distant triangle.

**Replay.** After rejecting α = 0.019, MCP retained revision zero at 0.2 and accepted revision one at 0.65. Both revisions reproduced their CLI colour and geometry bytes on both backends after source deletion. The edit changed colour and left geometry unchanged. There is no new control or workflow in the app.

## Rough slab

1 January 2027 on the same M5 Max. Ran `MTL_DEBUG_LAYER=1 python3 bench/rough_slab.py` on the layered build and added `--check` for a separate single-seed run without the optional SDKs. A 0.1 m thick solid has index 1.5, GGX α of 0.2 or 0.6 and absorption coefficients of (2, 8, 25) per metre. A unit white environment illuminates both faces. The beam intersects the top face 0.367 m off the centre of a 16 m square. Compare 24 × 24 raw films at 512 spp over seeds 42, 314, 2718 and 1729. Disable roulette. Use the default environment sampling and BSDF-only sampling separately.

The [reference](DESIGN.md#rough-glass-and-camera-visibility) propagates power using 256 and then 512 intervals in the internal direction cosine. Double the slope resolution with the cosine resolution. The worst change of any target between depths 1 and 8 was 0.0000245. The first reflection and direct traversal contribute at depth 2. Depth 3 admits one internal reflection and depth 8 admits up to six. The table shows the red channel with the default sky proposal.

| Incidence | GGX α | Depth | Reference | CPU | Metal |
|---|---:|---:|---:|---:|---:|
| Air 0° | 0.2 | 2 | 0.744637 | 0.744529 | 0.744529 |
| Air 0° | 0.2 | 8 | 0.763990 | 0.763887 | 0.763887 |
| Air 60° | 0.2 | 2 | 0.438967 | 0.439347 | 0.439347 |
| Air 60° | 0.2 | 3 | 0.480670 | 0.481183 | 0.481184 |
| Air 60° | 0.2 | 8 | 0.511824 | 0.512484 | 0.512484 |
| Air 60° | 0.6 | 8 | 0.285618 | 0.286165 | 0.286165 |

Every channel and the same-seed red increments passed six estimated standard errors plus 0.00014. This reserves 0.00004 for the measured quadrature refinement and 0.0001 for finite precision and beam width. No pixel darkened when an internal path became available. Across both sky strategies the four-seed worst channel error was 0.000777. The largest CPU/Metal disagreement in a channel mean was 3.93e-7. The single-seed baseline had a worst channel error of 0.001745. The four-seed median render times were 199.50 ms CPU and 154.72 ms Metal, with 37.81 ms in the Metal beauty command. Other checks were running. These are validation timings.

This verifies repeated macroscopic encounters in one absorbing solid surrounded by air. Each encounter still uses the same single-scattering response. The calculation does not measure an angular exit distribution after multiple crossings, the response of a non-absorbing slab at grazing angles or an interface shared by two rough nested media.

### Integration checks for rough glass

Both the layered `make -j4 test` and clean `MACOSX_DEPLOYMENT_TARGET=15.0 make -j4 HAVE_EXR=no test` passed on macOS 27.4. The two PNG controls matched across builds and 83,200 RGB half pixels passed the EXR checks. The baseline also passed the full four-seed single-interface sweep. The single-interface quadrature outputs at both resolutions remained byte-identical after sharing the slope integration with the slab test.

Ran `MTL_DEBUG_LAYER=1 build/traversal` and `MTL_DEBUG_LAYER=1 build/boundaries`. Retained the subpixel slit, adaptive splits, camera return and shared-edge checks. Ran `python3 tests/interfaces.py` separately with `--interiors`, `--hits --stress` and `--minify --stress`. The rebuilt upstream Hydra delegate rendered, accepted editing and restarted under `PXR_PLUGINPATH_NAME=$PWD/build/hdMote ./build/mote-usd --check-primvars`. All four `python3 bench/immersed.py --before OLD/build/mote-render` comparisons had zero ID mismatches. `python3 bench/lights.py` retained the 64-light checks and `python3 bench/geometry.py` kept six identical beauty pairs with invariant geometry.

Built `make -j4 WITH_FINDER=1 WITH_ALEMBIC=1 WITH_VDB=1 app-usd check-release-guide`. Verified both updated headers in the local app and its Finder extension. Direct window tests stalled waiting for keyboard focus at OrbitHistory. A foreground attempt also failed the first-use timings check under concurrent load. On the completed run of `python3 -u tests/mac_app.py --foreground`, activated the exact isolated test window at OrbitHistory. Native Undo and Redo and the Reeds Free view checks passed. Tidepool, matched glass and Stillwater at 640 × 400, 256 spp took 1.666, 1.417 and 1.737 s during concurrent work. All three app films matched CLI and MCP exactly. These smooth glass scenes check for regressions in the app. The rough-interface charts use the native scene format and command line.

**Cost.** Repeated `python3 bench/rough.py --before OLD/build/mote-render` without other test jobs. Compared Metal beauty commands at 192 × 120, 128 spp, depth 8 and roulette from 3. Alternate worker order, warm with seed 42 and report the median for seeds 43 through 48. Each control film was byte-identical to its earlier counterpart. The separate black blocker tests retained the correction.

| Scene | Previous ms | Current ms |
|---|---:|---:|
| Studio | 9.78 | 11.37 |
| Stillwater | 101.47 | 91.03 |
| Solstice | 97.35 | 97.47 |
| Directly visible light | 1.34 | 2.58 |
| Full film through a narrow opening | 2.24 | 7.90 |

Visible lights can require four extra candidate queries per camera miss. In the opening stress case the neighbouring rays also hit triangles, requiring edge arithmetic. The direction of timing changes on Studio and Stillwater varied between runs. The direct-light cost was present in both runs. Do not infer a general speedup. Compare a conservative early rejection of candidates far outside geometry before expanding this method to other ray classes.

The isolated four-seed repeats retained the worst errors above. The 24 × 24, 512 spp single-interface sweep had median CPU and Metal render times of 84.69 and 100.71 ms, with 24.17 ms of Metal beauty work. Repeated `python3 bench/rough_slab.py` under the same conditions. Median CPU and Metal render times were 149.61 and 113.63 ms, with 36.19 ms of Metal beauty work. Each small film starts its own CLI process.

## Multiple scattering on rough glass

1 January 2027, Apple M5 Max, macOS 27.4, Xcode 27.3, Apple Clang 21, Python 3.13.12. Built `make build/facet-reference build/rough-reference build/facet-stress build/mote-render`. Ran `MTL_DEBUG_LAYER=1 python3 bench/facets.py` and `MTL_DEBUG_LAYER=1 build/facet-stress`. [Multiple](INTERFACES.md#rough-glass) follows a [Smith walk](DESIGN.md#multiple-scattering-on-rough-glass) at a native dielectric boundary against air. Single is still the default. Neither model supports rough boundaries between nested media.

### Direction and energy

Used the same finite split detectors as the single-interface study. Eight 24 × 24 views at 512 spp and seeds 42, 314, 2718 and 1729. Each transmitted detector emits the squared ratio of the outgoing to incoming refractive indices to cancel the radiance factor. Compare raw linear channel means with 2,097,152 independent double-precision paths per case. The reference samples the visible projected disk, tracks ordinary height probabilities and counts exits directly. The renderer uses spherical caps, log heights and direct light sampling.

| Incidence and GGX width | Left transmission, reference / Metal | Right transmission, reference / Metal | Reflection, reference / Metal |
| --- | ---: | ---: | ---: |
| Air, 0°, 0.36 | 0.482521 / 0.482900 | 0.482829 / 0.482200 | 0.034522 / 0.034791 |
| Air, 75°, 0.70 | 0.312032 / 0.311867 | 0.629434 / 0.629369 | 0.057553 / 0.057861 |
| Inside, 39°, 0.25 | 0.478887 / 0.478746 | 0.046885 / 0.046832 | 0.471564 / 0.471825 |
| Inside, 52°, 0.20 | 0.028626 / 0.028646 | 0.124742 / 0.124352 | 0.840567 / 0.841174 |

The largest difference from the independent means was 0.001075 and the largest paired CPU/Metal difference was 0.00004494. Finite detectors miss some exiting paths. Check first collisions separately against the independently integrated correlated slope response. With the narrowest lobe, 512 to 1,024 intervals moved a result by 0.0000656. Increasing both resolutions to 1,024 and 2,048 brought every change below 0.00002. For the 75° case, dividing first-order power by its total puts just 0.029870 in the left detector. The full walk sends more than ten times as much light there.

For the lossless energy check, a two-hemisphere sky supplies unit radiance on the camera side and the squared index ratio on the other. With BSDF sampling alone, every pixel returned one within 0.000002 on CPU and Metal. With sky sampling and MIS the largest deviation of a film mean was 0.000815. The six cases include 89° incidence in both directions at index 1.01 and width 1, and index 3 at width 0.02. Exchanging a point source and the camera at 25°/40° and 70°/15° checked reflection and transmission separately. Divide out the light cosine and the squared index factor on reverse transmission. At 70°/15° the Metal transmission estimates were 0.071927 ± 0.000142 and 0.072419 ± 0.000342 (one standard error). These checks sample a limited set of directions.

### Visibility and long paths

The 70° point source exposed a second Metal shared-edge problem. On the unshifted opaque box, 23 of 576 centre rays previously returned the rear wall at 3.2162 m instead of the front at 0.2924 m. Shifting the beam and light 0.137 m along Y removed the discrepancy. A separate 89° sky control lost light through the seam. The [narrow camera check](DESIGN.md#rough-glass-and-camera-visibility) now recovers the front at every centre sample in both Metal orders. The opaque response agrees with cos(15°) / π within 0.000005. This test does not establish general watertight traversal.

The Metal stress kernel checks direction, exit side, weight, density, light estimates and order. Six indices from 1.01 through 3 in both directions, three widths and five angles from 0° through 89.99° give 180 cases. Four seeds of 262,144 paths each gave 188,743,680 exits with no invalid or unfinished path. Repeating seed 42 reproduced every direction and order byte for byte. Highest mean order 15.45651, maximum 79. Median command time 0.2397 ms per 262,144 paths, excluding scene traversal and host work. This sample cannot prove a worst-case bound.

A deliberate out-of-domain ratio of 1.00001, width 1 and 89.99° incidence produced 261,783 rejected lanes out of 262,144 with the 256-collision guard. An unfinished path must fail the render. The next investigation needs to preserve direct contributions, sample identity and transmission through very long walks. Exactly equal indices require straight transmission and a change of absorption.

### Integration and replay

Ran `make -j4 WITH_FINDER=1 WITH_ALEMBIC=1 WITH_VDB=1 app-usd check-release-guide` and compared the shader header in both the app and the Finder extension against the source. The gallery capture and `python3 tests/mac_app.py --facets` used Alpenglow at 1,024 × 576, 256 spp in Stable mode. With α fixed at 0.2, Multiple changed the raw colour and preserved the geometry. Undo and redo restored the two edits. The saved scene matched an independent two-property MCP edit. Raw app, CLI and MCP colours matched byte for byte. The foreground window suite also passed, including the Reeds Edit menu and Solstice region checks. Two earlier attempts lost the key window. The successful run reactivated the isolated test window for keyboard checks. No assertions were removed.

The MCP tests discover the enum, inspect the resolved default, reject invalid modes and wrong material types, delete the original scene, then replay earlier revisions on CPU and Metal. At zero width both modes produce identical films. The adaptive test uses a constant 0.5 raw roughness texture over zero scalar width. Both the image and sampling moments match constant α = 0.25 exactly, including when the floor uses OpenPBR. Width 0.7 changes the image.

Ran Metal validation on `build/traversal`, `build/boundaries`, `python3 bench/liquid.py`, `python3 bench/rough.py --before OLD/build/mote-render` and `python3 bench/rough_slab.py`. The earlier single-interface and slab tests retained worst absolute channel errors of 0.000757 and 0.000776. Also ran `python3 tests/interfaces.py` separately with `--interiors`, `--hits --stress` and `--minify --stress`, then `PXR_PLUGINPATH_NAME="$PWD/build/hdMote" build/mote-usd --check-primvars`. Hydra edits, restart and EXR checks passed. These tests exercise existing Hydra materials. The new control is native to Mote scenes. Ran `python3 bench/immersed.py --before OLD/build/mote-render`, `python3 bench/lights.py` and `python3 bench/geometry.py`. The two older controls matched the previous worker. An additional direct comparison using the same benchmark draw helper on global and clipped Solstice matched the previous worker too. All four scenes had zero CPU/Metal ID differences. All six geometry pairs kept the same beauty film.

The full `make -j4 test` suite passed with OpenPBR and OpenEXR. A separate tree without the layered SDK passed `MACOSX_DEPLOYMENT_TARGET=15.0 make -j4 HAVE_EXR=no test`. The baseline CLI reports a 15.0 deployment minimum, tested here on macOS 27.4. The two original control PNGs matched byte for byte across builds. The layered EXRs passed checks on 64,000 and 19,200 RGB pixels. Both suites include the shortened multiple scattering test. The illustrated guide has 77 topics and 79 PDF bookmarks. Checked both directories, every chapter return and the online destinations.

### Cost on the lake

After the suites finished, ran `python3 bench/facets.py --lake build/app/examples/Alpenglow.mote`. At 512 × 288, 128 spp, seed 42, Stable, α = 0.2, the median Metal beauty command took **643.40 ms Single** and **716.55 ms Multiple** (+11.4%). Alternated order, discarded one warm pair and measured five more. Within each mode all six raw colour and geometry buffers matched exactly. Geometry also matched across modes. These timings exclude file I/O, scene preparation, geometry and display. The separate 24 × 24 split-detector sweep had median render times of 127.32 ms CPU and 129.81 ms Metal with 30.17 ms of GPU shading. The isolated stress kernel repeated at 0.2810 ms per 262,144 paths.

With Multiple disabled, compared the previous worker and its shaders against this build using `python3 bench/rough.py --before OLD/build/mote-render`. Repeated the cost section separately. Both sweeps gave identical raw colour within every before/after pair. Each column below contains median Metal beauty times over six seeds after one warm pair at 192 × 120, 128 spp, depth 8. The direct light fills the film and the aperture test uses a real slit.

| Control | First sweep, previous / current ms | Repeat, previous / current ms |
| --- | ---: | ---: |
| Studio | 11.30 / 11.29 | 12.90 / 11.48 |
| Stillwater | 96.33 / 100.93 | 96.71 / 105.41 |
| Solstice | 106.77 / 105.24 | 109.43 / 115.86 |
| Slit | 7.90 / 7.61 | 7.81 / 7.97 |
| Direct light | 3.06 / 4.23 | 2.84 / 3.57 |

Stillwater and direct light were slower in both sweeps. The benchmark does not isolate the cause. Profile the camera coverage check and the single-scattering pipeline separately before attempting to reduce the cost. Keep the translated opaque box and real slit as correctness controls.

## Rough nested glass

1 January 2027, Preview 65. Apple M5 Max, macOS 27.4, Xcode 27.3, Python 3.13.12. [Nested](INTERFACES.md#rough-glass-inside-another-material) evaluates a rough dielectric boundary between two solids with different indices. [Stillwater](https://moterenderer.com/guide/#nested-rough) puts the same material in crystal and in air. Single and Multiple keep the isolated response on rough glass. The new mode requires validated containment, full visibility and no fog or maps on the rough surface. An unsupported enclosure fails preflight.

### Transmitted and reflected light

Run `make build/mote-render build/rough-reference build/facet-reference build/facet-stress`, then `MTL_DEBUG_LAYER=1 python3 bench/nested.py`. The [chart](../bench/nested.py) places the camera and detectors inside crystal (1.52) with a second closed cell of liquid (1.33). Reverse the arrangement of the inner faces to start rays inside the liquid. First-hit geometry, both indices, parent and camera medium are checked for every render. The two transmitted channels split at the smooth Snell direction where defined. Beyond the smooth critical angle the split slope is 1.5. A third detector measures reflection. The finite detectors can miss rays.

Each result uses 24 × 24 pixels, 512 spp, seeds 42, 314, 2718 and 1729, Stable order, depth 1, roulette at 65. The independent double-precision projected disk walk takes 2,097,152 paths per case. Its first returns are checked against the correlated slope integral. At normal incidence the 1,024 to 2,048 grid drift was 0.00002672. Increasing the two grids to 2,048 and 4,096 reduced this to 0.00000570. Retained the 0.00002 drift requirement and the original detector test of six combined standard errors plus 0.0001.

| Incident material | Angle | α | Disk transmission, left + right | Metal transmission, left + right | Disk / Metal reflection |
| --- | ---: | ---: | --- | --- | --- |
| Crystal | 0° | 0.35 | 0.49427 + 0.49465 | 0.49407 + 0.49486 | 0.01094 / 0.01093 |
| Crystal | 45° | 0.35 | 0.61204 + 0.26325 | 0.61171 + 0.26324 | 0.12136 / 0.12179 |
| Crystal | 59° | 0.25 | 0.57915 + 0.03409 | 0.57911 + 0.03449 | 0.37970 / 0.37945 |
| Crystal | 65° | 0.25 | 0.00424 + 0.41069 | 0.00422 + 0.41018 | 0.57149 / 0.57207 |
| Liquid | 25° | 0.20 | 0.45081 + 0.54443 | 0.45056 + 0.54476 | 0.00473 / 0.00466 |
| Liquid | 70° | 0.70 | 0.31210 + 0.67497 | 0.31136 + 0.67572 | 0.01246 / 0.01239 |

Maximum absolute difference from the reference was 0.000752. The largest paired CPU and Metal channel difference was 0.00000255. Both builds passed. In the reciprocal point-source check (20° and 60°, α 0.7) the corrected Metal transmission estimates were 0.0084762 and 0.0086478. Their standard errors were 0.0000160 and 0.0003688. The second direction is noisier. Crystal absorbs red at 3 per metre and liquid absorbs green at 2 per metre. Relative to clear blue, the recovered distances differed from the analytic path segments by at most 0.000000096 m across reflection, transmission and both backends.

### Almost equal indices

With both indices set to 1.52, a 45° beam at 32 spp and seed 42 gave byte-identical polished and rough films on each backend, including geometry. The worst absolute channel error versus the two Beer factors and unit blue was 0.00000101. Changing the inner index by one FP32 step in either direction kept the mean error below 0.0002. An earlier implementation reconstructed the sampled half vector from two rounded directions. In the clear 45° control that gave 0.94298 instead of unity. [Keeping the actual facet](DESIGN.md#rough-nested-glass) restored 1.0000001 and 0.9999999 on the two sides.

Run `MTL_DEBUG_LAYER=1 python3 bench/nested.py --stress`. Compare all exits, including those outside the detectors. The twelve tests cover 89.99° and 89.9999°, α 1, in both directions between 1.52 and each of 1.33, 1.51998 and the next higher FP32 index. Each test takes 32,768 Metal paths across four seeds and the same number of independent double-precision paths. All 393,216 Metal paths finished, the longest at 6,577 collisions. The first seed replayed directions and orders byte for byte. The isolated 256-step negative control still rejected 261,783 of 262,144 near-match paths.

For the adjacent higher index at 89.99°, every Metal path exceeded 256 collisions. The reference mean was 3,294.46 collisions versus 3,294.23 on Metal. Truncating the branch draw to 24 bits had produced two rare reflections and shifted the signed mean exit cosine from the reference −0.000433007 to −0.000388918. Comparing the full scrambled integer to the rounded threshold gave −0.000432865. All twelve comparisons of mean order, reflected fraction and signed cosine passed six combined standard errors plus 0.00000001. These are statistical checks. The 16,384-step limit is a guard against a runaway path. Hitting it fails the render. Highly grazing, nearly matched layers can slow a whole group of GPU lanes.

### Shared diagonals after refraction

The open-vessel investigation exposed a problem that also affected sealed cells. A narrow beam can leave a polished surface and miss the shared edge of the next pair of triangles on Metal. The old primary check stopped at the first hit. In a normal-incidence beam through four centred diagonals the CPU measured 0.9080064 first transmission. Metal measured 0.9060950 and 40.0311 mm through 40 mm of glass. The original offset control still passed.

[The extended liquid test](../bench/liquid.py) uses 24 × 24, 256 spp, the same four seeds, a 20 mm wall on either side of 160 mm of water and a detector 20 mm beyond the last wall. With the [secondary check](DESIGN.md#rough-glass-and-camera-visibility), both Fast and Stable Metal gave the CPU mean 0.9080064 at both camera half widths, 0.000002 and 0.0003. The Fresnel target is 0.9085231. The recovered distances were 40.000015 and 160.000060 mm. A secondary-only black panel inside the liquid blocked the beam. A camera-only panel and a 0.002 mm slit between two opaque panels passed the original beam. The recovery uses candidate triangles from nearby directions. It does not guarantee coverage for arbitrary precision, subpixel topology or every oblique secondary path.

### Air gaps and wet walls

Run `MTL_DEBUG_LAYER=1 python3 bench/vessel.py` for the [open vessel study](SHOTS.md#5-participating-media-glass-and-caustics). A camera in glass (1.52) looks towards a water block (1.33) across a real air gap. The detector follows the predicted transmitted beam. Measure the first path only at depth 2, 24 × 24, 256 spp, Stable order, seeds 42, 314, 2718 and 1729. The table removes the radiance factor and uses the clear blue channel. Both coloured channels check the separate absorbing distances. The first column of results is an analytic target for a single interface.

| Angle in glass | Wet wall target | Air gap target | Gap CPU | Gap Metal |
| --- | ---: | ---: | ---: | ---: |
| 0° | 0.995556 | 0.938215 | 0.938330 | 0.938330 |
| 35° | 0.993934 | 0.848014 | 0.847751 | 0.847751 |
| 50° | 0.975834 | 0 | 0 | 0 |

Each row held at 1, 0.1 and 0.01 mm. At 50° the beam is above the 41.1395° glass to air critical angle and below the 61.0450° glass to liquid critical angle. Making the gap thinner cannot correct this in geometric optics. Exact contact between two closed boxes failed validation as intended. This comparison excludes interference, tunnelling and later internal returns. It establishes a test for an open vessel. The released renderer still requires separated or strictly nested solids.

### Open vessel research

A separate experimental worker tested an open rectangular tank. There is one surface where the wall touches the liquid. A ray crosses directly from glass into water. Air above the liquid has its own region, so a camera in the open well sees the dry walls from the correct side. These measurements guide the [next milestone](../ROADMAP.md). The worker is a local experiment with fixed geometry and a single rectangular light. Preview 65 cannot load that tank.

* At 50° the measured first transmission from glass to water was 0.975777 on CPU and Metal. Across 28 probes of the three boundaries the worst absolute probability error was 0.000517. Each used 24 × 24, 256 spp, Stable, seeds 42, 314, 2718 and 1729. The tests cover the critical angles and both sides of the waterline.
* A geometry check identified the correct region for 48 camera positions across four liquid levels. It rejected seven malformed inputs. A further 32 views with nonuniform scale, rotation, reflection and near clipping used seed 42. Maximum absolute probability error was 0.000147. The largest errors in glass and water distance were 0.515 and 1.332 micrometres.
* For a close view along the surface, a row centred on the waterline should average the two sides equally. At 24 × 25, camera half height 0.0002, four seeds and 256 spp, translating the tank eight metres produced an absolute channel error of 0.347. Expressing the geometry, light and camera relative to the waterline before conversion to FP32 reduced the worst centre row error to 0.00252. Rotated and reflected cases with up to 64 m of translation on one axis stayed below 0.004. This approach assumes a single flat surface.
* With a 15 mm pupil radius, move the lens from one radius below the surface to one radius above. For signed height t in radii the submerged fraction is (acos(t) − t √(1 − t²)) / π. Use this to mix the independent air and water signals, once with a detector inside the well and once through the far wall. Across 14 nearly parallel views, 24 × 24, 256 spp and four seeds, the largest absolute channel error was 0.000519. This checks the starting medium of individual rays.

### Nested glass integration and timing

The [Stillwater window check](MAC.md#rough-nested-glass-check) used Stable Metal, 640 × 400, 256 spp, seed 42. Changing Lagoon from polished to Nested with α 0.2 changed the image and kept the geometry buffer identical. Undo and redo restored the setting. Matching the indices of Lagoon and Crystal gave identical rough and polished films when the separate drop in air kept its own material. The app, CLI and MCP produced identical raw colour for the frosted scene and the 1024 × 576 Alpenglow control. The [MCP revision test](../tests/interiors.py) at 96 × 60, 32 spp, seed 42 measured CPU to Metal relative linear RGB L2 of 0.00001123 for the frosted scene. CLI and MCP colour and picking matched exactly within each backend.

Ran the desktop suite with `python3 tests/mac_app.py --foreground`. After the final beam change, rebuilt with `make -j6 WITH_FINDER=1 WITH_ALEMBIC=1 WITH_VDB=1 app-usd check-release-guide`, checked the app and Finder shader headers against the source and repeated `--nested` and `--facets` in the app. Checked the PDF, contents links, screenshots, 78 guide topics and both MCP bundles with the [guide workflow](MAC.md#guide-maintenance). These are local development builds.

The full `make -j4 test` suite passed with the optional material SDK and OpenEXR. A separate baseline passed `MACOSX_DEPLOYMENT_TARGET=15.0 make -j4 HAVE_EXR=no test`. The two preview PNGs were byte-identical across builds. The layered build read back 64,000 and 19,200 half RGB pixels with maximum quantisation errors 0.000975132 and 0.00389194. Both EXRs matched the earlier run byte for byte. The baseline targets macOS 15.0. Both ran on 27.4.

Ran `build/traversal`, `build/boundaries`, `python3 bench/liquid.py`, `python3 bench/vessel.py` and `python3 bench/rough_slab.py` with Metal validation. The shared diagonals, rays through the slit and the air-gap results held on both build configurations. `python3 tests/interfaces.py --hits --stress` passed on both. The layered `--minify --stress` repeated each filtered glass comparison 32 times. `PXR_PLUGINPATH_NAME="$PWD/build/hdMote" build/mote-usd --check-primvars` gave relative linear RGB L2 0.00000000 at printed precision for the Hydra beauty and geometry check. Normal, transform and material edits changed the rendered result.

After the test suites finished, ran `python3 bench/nested.py --stillwater` on its own. At 320 × 200, 128 spp, seed 42, Stable, the median Metal beauty time was **242.60 ms polished** and **344.65 ms Nested** at α 0.2. The extra scattering cost 42% on this scene. One warm pair was excluded. Six further pairs alternated launch order, with exact raw colour and geometry replay for each mode. These are command times, excluding application startup, scene preparation and file output.

The Alpenglow control used `python3 bench/facets.py --lake build/app/examples/Alpenglow.mote` at 512 × 288, 128 spp, seed 42, Stable, α 0.2. Median Metal beauty time was 614.82 ms Single and 689.66 ms Multiple. The geometry was unchanged and both modes replayed exactly. This open lake tests a boundary with air.

Compared the earlier worker and shaders at `b58192d` with this build using `MTL_DEBUG_LAYER=1 python3 bench/rough.py --before OLD/build/mote-render`. All five controls gave identical raw films at 192 × 120, 128 spp, depth 8 and roulette from 3. The table shows median Metal beauty time over seeds 43 to 48 after warming with seed 42.

| Control | Source 140 ms | Preview 65 ms |
| --- | ---: | ---: |
| Studio | 11.02 | 10.71 |
| Stillwater, polished | 98.51 | 113.29 |
| Solstice | 107.61 | 108.74 |
| Slit | 7.97 | 7.33 |
| Direct light | 3.65 | 3.36 |

The 15% difference on polished Stillwater prompted another comparison without the validation layer. Rotated the launch order of three workers over seeds 43 to 58 at the same settings. All films matched within each seed. The medians were 84.56 ms for Source 140, 79.61 ms for an experimental build limited to primary coverage recovery and 81.21 ms for Preview 65. The median of the paired Preview 65 to Source 140 ratios was 1.023. Individual times ranged from 66 to 97 ms. The larger slowdown did not repeat consistently. Kept secondary beam recovery for correctness. Check sustained cost on other GPUs.

`python3 bench/immersed.py --before OLD/build/mote-render` replayed both earlier controls exactly. Four fog cases had no ID mismatches and worst relative linear RGB L2 0.00002032. In `python3 bench/lights.py`, 64 rectangles at 512 spp gave RMS relative L2 0.22464 with uniform selection and 0.00546 with power selection. `python3 bench/geometry.py` recorded 0.101 ms for the optional Metal geometry command with six identical beauty pairs.

## Open glass vessels

2 January 2027, Preview 66. Apple M5 Max, macOS 27.4, Xcode 27.3, Python 3.13.12. [Sounding](INTERFACES.md#open-glass-vessels) brings the [open tank experiment](#open-vessel-research) into the renderer. The liquid touches the walls and floor. Air occupies the opening. See the [closure and coordinate conventions](DESIGN.md#open-vessel-study).

### Wet glass and the waterline

Ran `MTL_DEBUG_LAYER=1 python3 bench/open_vessel.py --full` with and without the layered SDK. Stable, 24 × 24, 256 spp, seeds 42, 314, 2718 and 1729 unless noted. The [independent reference](../bench/liquid.py) conserves tangential optical momentum at parallel planes. Clear blue measures path probability. Red and green absorption recover distance in each medium from channel ratios. The narrow detector moves off the expected beam for the miss controls. Test unchanged air gaps separately with `python3 bench/vessel.py`.

| Probe | Observed worst absolute error | CPU to Metal difference |
| --- | --- | --- |
| 29 beams through the well, rim, free surface, base and sides | 0.000517 probability, 0.553 µm in glass, 6.14 µm in water | 0.00000340 probability |
| 32 fill and clipping cases, 0° and 29°, scaled, rotated and mirrored, seed 42 | 0.000147 probability, 0.464 µm in glass, 1.34 µm in water | Identical probabilities |
| 12 waterline views, 24 × 24 or 24 × 25 | 0.00660 in fully wet or dry rows, 0.00324 in half-covered rows | 0.00218 |
| 15 mm radius lens across the surface, seven offsets with and without a wet wall | 0.000519 RGB | 4.05 × 10⁻¹¹ |

At 50° in glass of index 1.52, a wetted wall against index 1.33 transmitted **0.975777** on both backends. The Fresnel target was **0.975834**. All three [air gaps](#air-gaps-and-wet-walls) gave zero. The suite includes rays 20 µm above and below the waterline and 0.05° either side of each of three critical angles. The waterline tests rotate two axes, reverse handedness and translate by up to 64 m along X. Rows integrate 24 × 256 × 4 samples. The 0.02 coverage tolerance allows six Bernoulli standard errors at half coverage. A single ray exactly on the three-way edge has no unique physical normal.

### Sounding workflow

`python3 tests/interfaces.py --vessel` checks 48 eye positions, free surface IDs and world normals. It rejects hidden or reused tanks, invalid sizes, incompatible material edits, animation and lossy scene export. The MCP test removes the original file, changes all five fields and assigns a new liquid. At 88 × 55, Stable, 32 spp and seed 42, CPU to Metal relative linear RGB L2 was **0.00000365** on the original and **0.00000436** after editing. Both revisions matched CLI colour and geometry bytes on each backend. `python3 tests/interfaces.py --controls` checks the registry against scene fixtures separately.

The [Mac check](MAC.md#open-vessel-check) lowered the fill from 62% to 44%, moving the surface from 1.13048 m to 0.84176 m above the outside bottom. At 704 × 440 and 256 spp, the geometry and raw colour changed, then replayed exactly after undo, redo, save and reopen. App, CLI, MCP and the bundled USD-capable worker agreed on the raw colour. This worker read a native scene. USD interchange of this geometry remains unsupported. At 1024 × 640, 1024 spp, depth 10, roulette 3, Stable and seed 42, both Metal images passed the 655360-pixel colour and geometry EXR checks. The 28.56 s and 31.92 s render times include competing tests.

The model covers one polished rectangular vessel. It does not solve a meniscus, glass wall roughness, an arbitrary liquid mesh, motion, multiple tanks or focused-light sampling. Restoring world normals has a per-pixel cost when geometry passes are requested.

### Open vessel timing and regression

`python3 bench/sounding.py` runs 352 × 220, 128 spp, Stable, seed 42, depth 10, roulette 3 with the geometry pass. Drop the first pair, alternate the two fills and take the median of six Metal beauty times per fill. The single CPU render times cover a different interval and include the geometry pass. At 62% and 44% respectively the first measurements were **344.30 and 354.55 ms** of Metal beauty and **34.41 and 34.87 s** of CPU render time. Each repeated Metal film and geometry buffer matched its first draw exactly. Changing fill gave relative linear RGB L2 **0.302629**.

A repeat including geometry diagnostics measured **106.11 and 108.46 ms** of Metal shading. The device varied substantially across runs. CPU to Metal relative linear RGB L2 stayed **0.000549 and 0.000566**, respectively. Zero object, material, primitive or light ID mismatches at either fill. The 99th percentile pixel RGB distances were 0.00000641 and 0.00000579. The ten largest differences accounted for more than 99.99% of squared error in each image.

To isolate the largest difference, run the same settings on [Sounding](../fixtures/sounding.py) with `--region 81 209 1 1`. The primary hit is the floor on both backends. At 62% the linear RGB distance fell from 0.166853 to 0.020857 and 0.005214 at 128, 1024 and 4096 spp. The first large difference appeared at 88 spp and depth 6. With the tank mesh and its instance removed and the other mesh indices decremented, both Source 142 and the current worker measured a CPU to Metal distance of 2.27 × 10⁻⁸ at 128 spp. This isolates a rare secondary path. Exact cross-backend replay of that path remains unresolved. The small-scene tolerances are unchanged.

`python3 bench/rough.py --before OLD/build/mote-render` used the Source 142 worker with its original shaders. At 192 × 120, 128 spp, depth 8 and roulette 3, every paired raw film matched. In order of Studio, Stillwater, Solstice, Slit and the direct light, six-seed Metal medians in ms were 12.99/11.90, 127.24/139.49, 154.55/145.17, 9.03/11.86 and 3.19/3.12 (old/current). To check the two apparent slowdowns, repeated the same alternating comparison over seeds 43 to 66 after seed 42 for warm-up. Stillwater measured 47.39/47.68 ms and Slit 8.05/8.03 ms. Median paired ratios were 1.007 and 1.013. Absolute timings varied considerably between runs. The large initial slowdowns did not persist.

`python3 bench/immersed.py --before OLD/build/mote-render` passed exact earlier controls with zero CPU/Metal ID mismatches across four fog scenes and worst RGB relative L2 **0.00002032**. Ran `make -j5 test` with optional materials and in a separate baseline tree with `MACOSX_DEPLOYMENT_TARGET=15.0` and `HAVE_EXR=no`. The baseline excludes EXR. Both suites and the Metal hit-order stress passed on macOS 27.4. Also passed Metal validation for traversal, boundaries and facet stress, 32 minification repeats, Hydra `--check-primvars`, Mac desktop, workspace, Stillwater and Sounding checks. The development app included USD, Finder, Alembic and OpenVDB. The guide contains 79 topics, 82 PDF bookmarks and three linked contents pages. No external host or minimum-OS runtime test here.

### Travelling wave reference

`MTL_DEBUG_LAYER=1 python3 bench/water_motion.py` measures the existing mesh animation path separately from Sounding. The [wave](../bench/water_motion.py) has a 1 m wavelength, 45 mm amplitude, phase 1.47 radians and imposed speed 0.25 m per frame. It moves through a one-frame box shutter. A vertical pencil of rays hits a facet a quarter cell from its left edge. A red strip at 2 m above mean height sees reflected light. Two strips 1 m below measure total transmission in green and the portion beyond X = 28 mm in blue. Matching the transmitted detector radiance to the squared index compensates the radiance factor. A separate integral uses the exact wave slope, Snell and Fresnel equations at 65536 midpoints. Doubling the reference samples changed RGB distance by less than 0.00002.

Stable, seed 42, depth 1, 16 × 16 at 1024 spp, index 1.333, 17 deformation keys. The blue reading at the middle instant is zero. The continuous shutter target is **0.308910**. Values below are measured Metal blue.

| Surface samples per wavelength | 4 shutter slices | 16 slices | 64 slices |
| --- | ---: | ---: | ---: |
| 8, face normals | 0.244911 | 0.183681 | 0.183636 |
| 8, interpolated vertex normals | 0.243472 | 0.304605 | 0.289325 |
| 64, interpolated vertex normals | 0.244688 | 0.306006 | 0.305987 |
| Exact slope at each shutter midpoint | 0.244904 | 0.306130 | 0.306130 |

Maximum CPU to Metal RGB distance **1.70 × 10⁻⁷**. Centre geometry stayed byte identical across shutter counts per variant and backend. A second probe closes the volume, sets blue absorption to 1.25 per metre and recovers distance from the blue to green ratio at five frozen times. Maximum absolute error **52.63 µm**, paired difference **0.031 µm**. Both builds gave the same maxima.

More time samples alone did little for the coarse faceted mesh. Interpolated normals helped but shifted detector coverage enough to make the 64-slice result worse than the 16-slice result on that coarse mesh. The next comparison needs independent control of geometric error, shading slope and shutter sampling. These are narrow-beam measurements on a prescribed wave. They do not establish ocean dynamics, water in a moving tank or accuracy on a full animated shot.

## Moving water

Preview 67, 2027-01-02. Apple M5 Max, macOS 27.4 (26D5036l), Xcode 27.3 (27C47). [Breeze](INTERFACES.md#moving-water) puts eight travelling sine components on one indexed lake. Their signed turns over 96 frames are 7, 6, 8, 8, 4, 5, 3 and −3. The authored file is 5,058,630 bytes including the final newline. The lake has 259,325 vertices and 516,096 triangles. The sky, mountains, boat and lights stay fixed. Like Alpenglow, this is an isolated open dielectric interface at IOR 1.333 with direct shadow visibility disabled on the lake. It cannot simulate wakes, displacement by the hull, a volume of water in a tank or focused illumination.

With `MTL_DEBUG_LAYER=1 python3 tests/interfaces.py --waves`, an independent 81-vertex chart checks heights to 0.1 µm and unit normals to 3 × 10⁻⁷ against central differences. Reproject the barycentric contact at both neighbouring times on 768 rays, checking visibility flags and visible coordinates to 0.0001 pixels. The four shutter midpoints and the centre pose give byte-identical films and geometry when replaced with checked ordinary mesh keys on each backend. Retain the redundant camera track to compare both pose evaluation paths. The regression also covers negative frames, subframes, the flat control, rejected edits, range resume and both frozen MCP revisions after deleting the input.

### Lake timings

Run `python3 bench/breeze.py`. Metal, Stable, 192 × 108, 64 spp, frame 47, seed 42, depth 8, linear RGBA and geometry. Alternate order, discard the first pair, then report the median of the next five runs per setting. Each render starts a new worker. Load is a separate counter. GPU work and wall time overlap.

| Shutter | Render ms | Load ms | Acceleration ms | GPU beauty ms |
| --- | ---: | ---: | ---: | ---: |
| Off | 545.823 | 140.280 | 33.695 | 156.360 |
| −0.5 to 0.5 frames, four midpoints | 1356.265 | 143.240 | 207.764 | 138.230 |

Each setting replayed exactly. Shutter changed linear RGB by relative L2 0.52358 while preserving centre geometry. Holding total samples fixed did little to reduce pose and build costs. A single CPU control took 52,316.82 ms and differed from the instantaneous Metal image by relative L2 0.0006743 with zero ID disagreements. This CPU control overlapped other work. Use it for correctness. Frame 1 versus 47 gave 0.38752. A frozen frame 47 and reversed frame 51 both reproduced forward frame 47 exactly. Extending the clip by one frame gave exact equality between frames 1 and 97.

On the [Mac window check](MAC.md#moving-water-check), first render 1799.14 ms, frame 47 at 128 spp Stable 3161.12 ms, scale 1.5 and reverse 3145.91 ms. After undo, redo, save, reopen and a scrub back from 42, the settled frame took 3237.73 ms and matched the edit. The CLI took 3125.57 ms. App, CLI and MCP matched byte for byte in raw colour and geometry.

```sh
python3 fixtures/wild.py Breeze > build/Breeze.mote
build/mote-render sequence build/Breeze.mote --start 1 --end 96 --width 768 --height 432 --backend metal --hit-order stable --spp 128 --seed 42 --depth 8 --roulette 3 --aovs geometry --format all --output build/breeze-frames
build/mote-render export-movie build/breeze-frames --codec h264 --output build/Breeze.mp4
```

The OpenEXR build completed 96 out of 96 frames with no retry, 768 × 432 at 24 fps, fixed seed, shutter off. Median frame render 1138.95 ms, GPU beauty 1033.13 ms. All wrapped fractions matched (frame − 1) / 96. Reading the 96 RGB EXRs with OpenEXR 3.5.5 matched the linear buffers at half precision in every channel. Native H.264 export took 5011.80 ms for 2,500,144 bytes. Independent decoding verified 96 distinct sample times over four seconds. For each decoded frame, the closest of the 96 source images by mean absolute RGB difference on a subsampled lower lake crop was its own frame. Median full-frame error 3.08 on an 8-bit scale. An inspection of frames 1, 49 and 96 confirmed the changing sail reflection. This checks frame order and encoding. Short waves and highlights can still alias.

### Continuous wave probe

A mesh can hide the first crossing even with smooth shading. A separate refinement study on the lake camera found a thin crest at zero-based pixel (454, 266) at Breeze frame 47. The continuous double precision surface first crosses at axial depth 32.504302482 m, exits near 32.51171 m and crosses again near 32.71275 m. Even a 5,279,904-triangle comparison surface returned 32.711929 m. This is a geometric approximation error of about 208 mm. It does not imply incorrect triangle traversal.

Run `make build/wave-probe` then `MTL_DEBUG_LAYER=1 build/wave-probe`. The [experimental solver](../bench/wave.h) clips to the amplitude slab and moves the evaluation origin near the surface. Along a ray let g be the gap, signed positive on the starting side. Bound the magnitude of its second derivative by B = Σ |amplitude| (kx dx + kz dz)². The first positive zero of g + g′ s − B s² / 2 limits the next step in exact arithmetic. The [independent double reference](../bench/wave_reference.h) bisects intervals left first and rejects intervals using the chord error bound B s² / 8. Both start with the same FP32 rays and wave coefficients.

For the unoccluded water field at six phases, x = 400 to 591 and y = 252 to 335, CPU and Metal found the first crossing for all 96,768 rays. Mean 6.86 steps, maximum 41. The 95th percentile axial error was 1.653 µm, maximum 4.658 µm. At the saved crest the quantized double reference gave 32.504294106 m and both probes gave 32.504295349 m. One CPU run took 34.566 ms. Median GPU command time over nine identical replays was 0.1414 ms, excluding compilation, transfer and shading. A further 2,058 rays tested clipping, submerged exits, negative phases, loop closure and shutter times. Maximum error 1.308 µm.

For every second pixel and row, start a reflected ray 20 µm above the independent hit along the normal, a refracted ray the same distance below it and a 5 m shadow segment from the air side toward the normalized direction (0.35, 0.003, −1). Reflections and transmissions run up to 40 m. Both backends matched the double reference on every decided ray. This chosen offset isolates the secondary test from the primary hit error.

| Path | Rays | Hits | Misses | Unresolved | Maximum Metal hit error |
| --- | ---: | ---: | ---: | ---: | ---: |
| Reflection | 24,192 | 979 | 23,212 | 1 | 1.544 µm |
| Refraction into water | 24,192 | 0 | 24,192 | 0 | No second crossing |
| Finite shadow | 24,192 | 22,203 | 1,984 | 5 | 14.058 µm |

These are the original Source 144 measurements. The exact tangent and a horizontal ray over cancelling components both returned unresolved in that version. The latter consumed the 96-step budget. These two were outside the accuracy counts.

### Moving water regression checks

Ran `make -j5 test` with the local material SDK and OpenEXR, and `MACOSX_DEPLOYMENT_TARGET=15.0 make -j5 HAVE_EXR=no test` in a separate build without either SDK. Both passed. These are runs on macOS 27.4. Both also passed `MTL_DEBUG_LAYER=1 python3 bench/water_motion.py` with the [original detector and distance limits](#travelling-wave-reference). The maximum absolute path error remained 52.63 µm. The gallery benchmark and `python3 tests/mac_app.py --gallery` passed with exact app, CLI and MCP replays. `make test-cli-usd` exported the 81-vertex test surface at time 1.5 with a supported rectangular light. Reloading the USDC gave exact positions, normals and both index arrays. Animated export rejected the same clip even with an ordinary camera track and explicit permission for lossy conversion. This check uses upstream OpenUSD, without a DCC.

For the development app use `make -j5 WITH_FINDER=1 WITH_ALEMBIC=1 WITH_VDB=1 check-release-guide` and the same flags with `app-usd`. The bundled PDF matched the repository. A background desktop run timed out waiting for the Edit menu’s key window. Through Launch Services, `python3 tests/mac_app.py --foreground` exercised native undo and redo in the unedited Reeds orbit and after hair edits.

## Grazing wave contacts

2027-01-02. Apple M5 Max, macOS 27.4 (26D5036l), Xcode 27.3 (27C47). The [bounded search](DESIGN.md#grazing-contacts) runs in the benchmark only. The renderer still uses triangles. Run `make build/wave-probe`, then `MTL_DEBUG_LAYER=1 build/wave-probe` for the regression charts and `build/wave-probe --film` separately on an idle GPU for the loop and shutter comparisons.

### First contact

The [original charts](#continuous-wave-probe) exposed one undecided reflection and five undecided shadow segments. The 40 m reflection missed and all five shadows hit. Each CPU and Metal result now agrees with the independent double reference on hit or miss, with zero unresolved rays in the following charts. Each Metal replay gave identical bytes. The last column uses the larger maximum of the two backends.

| Chart | Rays | Retried per backend | Longest retry | Maximum hit error |
| --- | ---: | ---: | ---: | ---: |
| Six primary crops | 96,768 | 15 | 40 | 4.658 µm |
| Reflected | 24,192 | 1 | 94 | 1.543 µm |
| Refracted | 24,192 | 0 | 0 | All missed |
| Finite shadows | 24,192 | 257 | 40 | 5.427 µm |
| Submerged, clipped, loop and shutter controls | 2,060 | 4 | 39 | 2.544 µm |
| Near and far limits | 90 | 72 | 39 | 3.288 µm |
| Horizontal single harmonics | 8,220 | 0 | 0 | 0.308 µm |

Three contacts at pixel (454, 266) in frame 47 and one each at (555, 253) in frame 38 and (419, 258) in frame 80 are tested with both clip limits moved up to four representable floats either side. The latter two came from running the entire loop. A shallow slope amplified height error at 91.48 m. At 54.03 m, rounding up a distance known to be clear could pass the first crossing. Rechecking the signed gap and derivative and rounding advances down fixed these cases. A second check of the remaining interval caught a false miss at the far limit.

The horizontal chart uses an independent double inverse sine at both peaks and troughs, testing both travel directions and nearby representable heights. Separate controls cover the tangent at π/2 and flat water with the far endpoint excluded and the near endpoint included. Two opposite waves cancel along a horizontal ray 1 cm above the surface. It clears 10 m but deliberately reports unresolved over 1,000 m after 96 initial and 224 additional steps. A coplanar ray also stays unresolved. Multi-component tangencies still need an independent solution.

### Motion over 96 frames

The [film benchmark](../bench/wave_film.h) traces 192 × 84 pixel centres at x = 400 to 591 and y = 252 to 335 of the 768 × 432 Breeze camera for frames 1 to 96. Compare 1,548,288 rays against the same FP32 inputs evaluated by double chord subdivision. The Metal triangle control rebuilds Breeze’s grid of 516,096 triangles with interpolated analytic vertex normals. All three methods see only the lake, even behind the boat and shore.

| Method | RMS axial error | Worst axial error | RMS reflected direction error | RMS change in error |
| --- | ---: | ---: | ---: | ---: |
| Metal triangles | 36.834 mm | 1,715.14 mm | 0.0111975 | 0.00787717 |
| Metal continuous | 0.742 µm | 11.915 µm | 7.03 × 10⁻⁸ | 8.23 × 10⁻⁸ |
| CPU continuous | 0.742 µm | 11.915 µm | 7.05 × 10⁻⁸ | 8.25 × 10⁻⁸ |

The direction error is the difference between unit reflected directions. Difference that error across consecutive frames, including 96 to 1, to separate surface error from intentional motion. The mesh exceeded 100 mm of depth error on 11,926 rays. Both continuous probes retried 176 rays each, with a maximum of 53 extra steps. Neither missed a contact. These figures measure a challenging crop and do not predict the error in an entire shaded image.

Alternate the order of the two GPU paths each frame. After a warmup, take the median of nine repeated commands, then the median across frames. Metal triangle tracing took 0.02256 ms per crop and continuous tracing 0.17467 ms. The separate acceleration build took 5.73840 ms, including one instance. Neither tracing time includes compilation, upload, shading or readback. Building once can serve many samples. Avoid extrapolating a speedup from the build time alone.

### Shutter sampling

Across the same loop, sample a regular 12 × 4 subset each frame. For each reflected direction with vertical component y, measure exp(−0.5 ((y − 0.05) / 0.01)²). This smooth directional response isolates temporal sampling from lighting noise. Average uniform midpoints over ±0.5 frames. For the 4,608 measurements, RMS deviations from 128 independent double midpoints were 0.064162 with one Metal sample, 0.004142 with four and 0.000954 with sixteen. The 64 versus 128 midpoint double comparison gave 0.000303. The 128-point reference is itself a numerical approximation. The detector excludes visibility, Fresnel and secondary rays.

For comparison, `python3 bench/breeze.py` measured the existing triangle renderer at frame 47, Stable, 192 × 108, 64 spp, depth 8 and seed 42. Five warm paired runs gave median elapsed times of 424.96 ms for a single pose and 1,079.04 ms with four shutter slices. GPU beauty took 68.57 and 64.51 ms respectively. The single CPU pose took 40,544.47 ms with linear RGB relative L2 of 0.0006743 against Metal and zero pixel ID disagreements. Frozen, reversed and loop replays passed. A full continuous beauty render, finite boundaries, secondary origins and speed under production sampling remain open.

### Scheduling and regression checks

A local scheduling trial dispatched the initial march alone and launched a second Metal kernel across the whole buffer to check status and retry difficult rays. Nine paired timings alternated the order with the single kernel. Both returned identical bytes. For batches of 1, 8 and 96 consecutive crops, median command times were 0.164, 0.296 and 1.806 ms in the single pass versus 0.178, 0.351 and 2.306 ms in two passes. Keep the single pass. The trial did not compact the retry list and the slower variant is outside the source release.

Both `make -j5 test` with OpenEXR and the layered material SDK and `MACOSX_DEPLOYMENT_TARGET=15.0 make -j5 HAVE_EXR=no test` without either passed on macOS 27.4. Both passed `MTL_DEBUG_LAYER=1 python3 tests/interfaces.py --waves` and `MTL_DEBUG_LAYER=1 python3 bench/water_motion.py`. Maximum absolute path error was 52.63 µm. The layered run checked 19,200 RGB half pixels in the room EXR. With `make test-cli-usd`, the single USDC pose retained exact positions and normals and animated export was rejected.

Built the development app with `make -j5 WITH_FINDER=1 WITH_ALEMBIC=1 WITH_VDB=1 app-usd check-release-guide`. The bundled PDF matched. In `MOTE_CAPTURE=LakeWaves python3 tests/mac_app.py --waves`, the wave edit, undo, redo, saved clip and scrub return passed. The 768 × 432 Stable Metal image and geometry at 128 spp and seed 42 matched CLI and MCP output byte for byte.
