# Meridian

An original animated astronomical clock for Mote. Look for the two engraved compass roses turning with the blue globe, the brass indexes on the outer dial and the way the glass satellite distorts the arch behind it. The garnet folds and the close strand of gold beads make a foreground for the shallow focus. A second lighting study, **Dawn**, moves in close to the dial.

## Build and open

From an Apple Silicon checkout with the [Blender adapter requirements](INTERFACES.md#blender), run

```sh
make build/mote-render
python3 bench/meridian.py
```

The [driver](../bench/meridian.py) creates a new folder under `build/` and prints its location. It builds the [original scene](../fixtures/meridian.py) in an isolated, offline Blender process, saves the editable file, reopens it and exports the actual evaluated mesh and camera data. It then checks three Blender frame numbers against the native renderer and compares both studies through MCP. It does not touch an open artist session. The generator needs Blender. The exported scene files are self-contained.

- **Open Meridian.command** launches the locally installed Blender with Mote registered before the saved `Meridian.blend` loads. The launcher is specific to this checkout and build directory. The Blender file is the animation source. Select the clock components in the named collections, scrub frames 1–96 at 24 fps and use Render Animation for a sequence. Frame 97 is an extra check on the loop. The default file renders at 1600 × 960, 128 samples, seed 42. Change the output destination before rendering another take.
- **Meridian.mote** is the opening pose at 960 × 576 for the standalone Mac app and CLI. Open the snapshot directly. Select Draft while moving objects or changing lights, Balanced for a preview and Final for a longer render. The eye beside an object toggles visibility. Try Explore, or save two renders and use the wipe. The Mote scene is static. Opening the Blender file through a generic converter uses a different material and camera translation.
- **Dawn.mote** is a separate static variant generated from that pose. It has a tighter shifted camera, a warm backlight and homogeneous fog. Glass becomes coloured metal to preserve the original Dawn comparison. Global fog now supports [smooth glass in validated closed solids](INTERFACES.md#global-fog). The Blender file retains the glass scene.

To reproduce the two finished stills and a silent four-second movie, run `python3 bench/meridian.py --stills --movie`. Each flag also works alone. The stills use 1920 × 1152 at 1,024 samples. Each `-full` directory retains unfiltered scene-linear RGBA, pinhole geometry, a preview and optional EXRs. Each `-display` directory contains the AgX PNG with the optional Metal HDR denoiser at 85% for Meridian and 90% for Dawn. Normal app previews use a different display transform. The movie uses Blender's animation command, Mote Metal, 960 × 576 at 128 samples and Blender AgX. Its 96 PNGs are preserved alongside the H.264 playback copy. The optional encoder needs a separate local FFmpeg with libx264. No frame interpolation or post-render motion blur.

## Blender output demo

Run `make build/mote-render` and `python3 bench/blender_output.py`. The [driver](../bench/blender_output.py) creates a new **Meridian Output.blend** and an **Open Meridian Output.command** launcher. Use the launcher so Mote is registered before loading the scene. It shows frame 13 with the rendered camera and Output Properties in an isolated factory session. Choose **Render Animation** in Frame Range or from the Render menu. Look in **Frames** beside the project for 13 AgX PNGs. The setup benchmark uses **Check** instead and leaves **Frames** free.

Settings are 640 × 384, 64 final spp, seed 42, 24 fps, start 1, end 37, step 3. The viewport uses its own 128 spp preview. To compare formats use a new destination and choose Multi-Layer Image for float passes, or Video for a playback copy. Read the [Blender output notes](INTERFACES.md#blender-animation-output) before restarting an interrupted job.

Use `python3 bench/blender_output.py --capture` for the desktop regression. Review the generated BlenderOutput.png, including the viewport and both resolved names. Keep the launcher, project and images under ignored build storage.

Add `--video` to render all 96 frames from the original project through Blender's H.264 encoder at 640 × 384, 64 spp and 24 fps. This writes a four-second silent MP4 in **Playback**. The optional check uses the existing local ffprobe, FFmpeg, NumPy and Pillow to compare 13 matching times against the stepped PNGs. The demo project keeps its own PNG output settings.

## Native shutter study

`python3 bench/meridian.py --native-movie` runs the sharp comparison first, then bakes `Meridian-shutter.mote` with an extra loop handle at time 0. Its `animation.shutter` spans −0.25 to +0.25 frames. Open it in Mote to scrub or render. Set 256 spp, Gaussian with automatic radius, locked seed 42, fixed sampling and Metal to repeat the native film. The script renders to `shutter-film` and encodes `Meridian-shutter.mp4` with local FFmpeg at 24 fps. It uses Mote's PNG preview transform. The Blender movie has its own display settings. Compare linear data before drawing conclusions from a playback copy.

Use `python3 bench/meridian.py --finish-movie` to include a second playback copy, `Meridian-AgX.mp4`. The offline factory Blender worker reads each linear half EXR, applies the existing Metal OIDN colour-only filter at 90% mix, then an AgX display transform with +0.25 stops on sRGB. It retains processed PNGs and per-frame reports in `shutter-display`. Denoising is independent per frame. Inspect small highlights and motion for flicker.

Run `python3 bench/shutter.py "$DIR/Meridian-animated.mote"` for the independent frame 41 timing and replay experiment. This runs straight from the baked keys without launching Blender.

## Particle study

After the animated bake, run `python3 bench/particles.py --meridian "$DIR/Meridian-animated.mote"`. The printed directory includes `Dust.mote`, a still-matching version with the original mesh grains, and `Meridian Motion.mote`. The second shot opens at frame 41 with a 480 × 288 gate and four shutter slices. It replaces 280 mesh grains with actual spherical particles and deterministic drift in metres per second. Keep the original clockwork, lens, material and camera controls. The particle drift does not loop. The [measurements](RESULTS.md#analytic-points) include both this shot and a one-million-instance grid.

After `make app-usd` run `python3 -u tests/mac_app.py --meridian "$PARTICLE_DIR/Meridian Motion.mote"`. This substitutes the lighter particle study for the shearing-plane input to the Mac scrub and export check. The harness uses a temporary copy with the original filename and exercises the [scene drop](RESULTS.md#macbook-air-motion-check) after a particle edit and undo. Compare the opening frame’s linear colour and geometry to the CLI. The subsequent fractional-frame check adds motion vectors.

## Control through MCP

Set `DIR` to the printed folder. Each snapshot is about 9.3 MiB. The following session explicitly increases the default 8 MiB limit and permits the full-resolution film.

```sh
python3 tools/mote_mcp.py --scene "$DIR/Meridian.mote" --scene "$DIR/Dawn.mote" \
  --max-scene-mib 16 --max-pixels 2211840 --enable-finishing
```

Use these [tool arguments](INTERFACES.md#mcp) in a client. Wait for completion and substitute the returned job and revision numbers. The smoke test uses smaller raw comparisons.

| Tool | Arguments or goal |
| --- | --- |
| `mote_describe` | `{"section":"snapshot"}` for camera, medium, lights, materials and geometry |
| `mote_render` | `{"scene":"Meridian","backend":"metal","spp":128,"seed":42,"aovs":"geometry","format":"raw"}` |
| `mote_status` and `mote_output` | Use the returned job. Read `rgba` and `geom` in pages. |
| `mote_edit` | `{"scene":"Dawn","revision":0,"changes":[{"op":"replace","path":"/medium/extinction","value":0.04}]}` |
| `mote_render` and `mote_compare` | Render the original and revised Dawn with identical settings. Compare their linear films using the job IDs. |

Run `python3 bench/meridian.py --animation` to add `Meridian-animated.mote` to the printed directory. The isolated Blender launcher checks every base transform before baking 97 samples per moving object including the loop key. Frames 1 through 96 are deliverable. The driver verifies a stop after 27, a resumed 69 frames and a matching isolated MCP frame 41. Open this file directly in Mote or add `--scene "$DIR/Meridian-animated.mote" --max-scene-mib 64` to the server. Use `mote_render` with `scene` set to `Meridian-animated` and `time` set to 41 or start a [range job](INTERFACES.md#animated-shots). This exporter is specific to Meridian’s single-material rigid objects.

## Reading the image

The scene contains 46 mesh prototypes, 1,372 instances and seven lights. Particle-like glints are small mesh instances. The cloth is a sampled surface with authored folds, without a fabric solver. The clock is decorative, with interpenetrating trim and inset parts. Mechanical clearances, collision dynamics, accurate orbital periods and calibrated photometry are outside this example. The shot exercises reflective conductors, glass absorption, depth of field, area lighting, geometric instancing and subpixel sampling. It makes a useful regression for thin features and moving highlights. It does not establish groom, motion-blur, sparse volume or caustic-solver support.

[Measured runs and limitations](RESULTS.md#meridian) · [Asset provenance](DEPENDENCIES.md#active-build) · [Production targets](SHOTS.md)
