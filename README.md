# Mote Renderer

**An open-source, physically based renderer for Apple silicon Macs.**

[Website](https://moterenderer.com/) · [Build the Mac app](#standalone-macos-app) · [Search the guide](https://moterenderer.com/guide/) · [PDF](output/pdf/Mote-User-Guide.pdf) · [CLI](#render-a-scene) · [MCP](#use-mote-with-an-ai-agent) · [Public roadmap](https://theroadmapai.com/r/moterenderer) · [Discord](https://discord.gg/2DFGsdUHxH)

[![Sunbreak. Low sunlight catches the mist between cedars and ferns beside a forest path.](https://moterenderer.com/guide/SunbreakRender.webp)](https://moterenderer.com/guide/SunbreakRender.webp)
*Sunbreak · Rendered in Mote on Metal · 2048 × 1152 · 2,048 samples per pixel*

I’m [Lucas Young](https://lucasyoung.com/). I grew up in New Zealand and worked as a data wrangler and rotoscope artist at Weta Digital. These days I make films and write software.

I started Mote as a hobby project because I wanted to see if I could build a production-quality render plug-in for professional 3D applications without the cost of another renderer licence. I wanted it to feel at home on the Mac and make full use of the GPU already inside it.

Say you’re lighting a shot and want to check a reflection as the camera moves. In Mote you can scrub through the shot, stop on a frame and draw a box around the reflection to render just that detail at higher quality.

[![Sunbreak in Mote for macOS at frame 25 with two moving layers of mist and the Fog inspector.](https://moterenderer.com/guide/ForestTwoWinds.webp)](https://moterenderer.com/guide/#fog-pair-motion)

## Where things stand

**Mote is in development.** Each commit on `main` gets a [source release](https://github.com/lucasjbyoung/MoteRenderer/releases) with matching documentation, a PDF guide and source-only MCP launchers. [Build it on your Mac](#standalone-macos-app). The first public Mac release is still ahead. Production quality is the goal, and the [test results](docs/RESULTS.md) show what I’ve verified so far.

The standalone app, command line and [MCP server](#use-mote-with-an-ai-agent) share a host-independent rendering core. The Metal path tracer and CPU reference use the same scene data and light transport code.

| Integration | Current status |
| --- | --- |
| [Blender](docs/INTERFACES.md#blender) | [Render Animation](docs/INTERFACES.md#blender-animation-output) with native Output Properties in Blender 5.3.1. Tested locally on Apple silicon. |
| [OpenUSD / Hydra](docs/USD.md) | Tested with upstream OpenUSD 26.05, including `usdview` and `usdrecord`. |
| [Houdini / Solaris](docs/USER_GUIDE.md#houdini-and-solaris) | An earlier delegate compiled against Houdini 22.0.508. In-host rendering still needs testing with an eligible licence. |
| [Maya](docs/USER_GUIDE.md#bring-a-shot-from-maya) | Scene exchange is documented. Native integration needs a matching installation and devkit. |

## Feedback

[Join the Mote Renderer Discord](https://discord.gg/2DFGsdUHxH) to share a render, ask a question or follow the latest previews.

What would make your next shot easier? [Suggest an idea or vote on the public roadmap](https://theroadmapai.com/r/moterenderer). The [engineering roadmap](ROADMAP.md) covers implementation details, tests and known limits.

[Report a bug on GitHub](https://github.com/lucasjbyoung/MoteRenderer/issues/new/choose). A small example that shows what went wrong is especially useful for rendering issues. I handle code changes and fixes here, so pull requests are disabled. See [how to help](CONTRIBUTING.md) and [how to report a security issue privately](SECURITY.md).

## Scenes to try

| [![A red sail and the mountains reflected in the lake at sunset](https://moterenderer.com/guide/AlpenglowRender.webp)](https://moterenderer.com/guide/AlpenglowRender.webp) | [![Copper and cyan trails of moving particles in shallow focus](https://moterenderer.com/guide/DriftRender.webp)](https://moterenderer.com/guide/DriftRender.webp) |
| --- | --- |
| **Alpenglow** · [Inspect the sail and reflection](https://moterenderer.com/guide/#render-region) | **Drift** · [Explore particle motion](https://moterenderer.com/guide/#animation) |
| [![Alpenglow in Explore with the camera orbit and pan tools](https://moterenderer.com/guide/LakeExplore.webp)](https://moterenderer.com/guide/#explore) | [![Drift at frame 24 with 40,000 moving particles and the timeline visible](https://moterenderer.com/guide/Drift.webp)](https://moterenderer.com/guide/#animation) |

All three full-size images are original Mote renders. [See the render settings, timings and known limitations](docs/RESULTS.md#window-and-large-frames).

**[Animate the lake](https://moterenderer.com/guide/#waves)** · In **Studies → Breeze**, select **Lake surface** and scrub to frame 47. Watch the sail’s reflection break up as you change the wave height. Set the loop to 48 frames to play it twice in four seconds. The boat stays still. [See measurements and limits](docs/RESULTS.md#moving-water).

[![Breeze at frame 47 with the wave controls and timeline visible](https://moterenderer.com/guide/LakeWaves.webp)](https://moterenderer.com/guide/#waves)

At a shallow angle, a triangle mesh can miss the nearest ripple. A [CPU and Metal experiment](docs/RESULTS.md#grazing-wave-contacts) checks the first contact and the reflected direction across all 96 frames. Breeze still renders the mesh.

**[Render the examples](docs/INTERFACES.md#gallery-scenes)** · Sunbreak opens on a forest trail in morning mist. Alpenglow puts a red sail on a rippled mountain lake. Drift follows 40,000 animated particles. [Build the app](#standalone-macos-app) or generate the same three editable scenes with Python. All run locally without a host app, an asset download or an account.

The [production backlog](docs/PARITY.md) lists remaining artist controls, how to test each family and the MCP coverage required as it lands. The [vendor matrix](docs/FEATURES.md) separates documented Redshift, RenderMan, V-Ray, Arnold and OctaneRender capabilities from Mote measurements. See the [animation and production shot specification](docs/SHOTS.md) for the proposed build order.

Try [Meridian](docs/MERIDIAN.md), an original animated Blender clock and two standalone Mote scenes. With Blender installed and `build/mote-render` built, run `python3 bench/meridian.py`. The printed folder contains the Blender launcher and both snapshots. Add `--stills` for finished images or `--movie` for the Blender frame range and optional local FFmpeg playback copy. Add `--animation` to bake 510 transform tracks, render 96 frames with a restart and compare selected frames with Blender and MCP.

**[Render an animation in Blender](https://moterenderer.com/guide/#blender-animation)** with `python3 bench/blender_output.py` after building `build/mote-render`. Run the generated **Open Meridian Output.command**. Under **Output Properties → Frame Range**, check the first and last filenames and click **Render Animation**. Blender controls timing, paths, colour and encoding. The [13-frame demo](docs/MERIDIAN.md#blender-output-demo) uses a fresh folder and leaves your preferences alone.

With an operator-selected `--blender-scene` file, ask MCP for `mote_import_scene` with `dry_run: true`. The new `report.blender_output` summarises saved animation settings without the destination. Blender renders host frames. Use a [native animated snapshot](docs/INTERFACES.md#animated-shots) for private, resumable MCP rendering.

Try [Particles](docs/INTERFACES.md#point-prototypes) to pick moving instances or **Motion** in the Mac app or open [motion.mote](fixtures/motion.mote). Scrub the timeline and choose **Render Range**. The [sequence guide](docs/INTERFACES.md#animated-shots) covers fractional frames, MCP and whole-frame recovery. Enable **Shutter** for whole-scene temporal sampling and choose **Motion** under Passes for projected vectors. See [limits and controls](docs/INTERFACES.md#shutter-and-reconstruction). Generate the four-second native film with `python3 bench/meridian.py --native-movie` using local Blender and FFmpeg.

**[Render Region](https://moterenderer.com/guide/#render-region)** lets you check a highlight, glass edge or strand before rendering the entire image. Press **⌘5**, drag a box on a render and press **⌘R**. **Match Final** uses the full frame’s settings. **Custom** adds 1×, 2× or 4× resolution and separate sample and noise controls. Inspect the result at actual pixels in **Detail**. The original stays available for comparison and export.

Open **Studies → Aurora** and select **Fog** to [light the sky without adding smoke](https://moterenderer.com/guide/#independent-light). Under **Thermal emission**, switch **Weighting** from **Independent** to **Density** and render again. The northern lights and their reflection vanish. The stars are separate geometry. [Build the scene](fixtures/aurora.py) or try the [CLI and MCP comparison](docs/INTERFACES.md#independent-thermal-emission).

[![Aurora over a mountain lake in Mote, with the temperature map and light-only cell count in the inspector.](https://moterenderer.com/guide/Aurora.webp)](https://moterenderer.com/guide/#independent-light)

Open **Studies → Ember** and select **Fog** to [design a fire colour ramp](https://moterenderer.com/guide/#fire-colour). Choose **Blackbody** for a temperature-driven glow or try **Copper**, **Lagoon** and **Iris**. Move between stops and set the brightness of each RGB channel in linear light.

[![Ember in Mote with blue flames, a copper bowl and four editable colour stops.](https://moterenderer.com/guide/FireColour.webp)](https://moterenderer.com/guide/#fire-colour)

Open **Studies → Atmosphere** to light faceted glass in [global fog](docs/INTERFACES.md#global-fog). Adjust **Fog → Extinction** to see the brass rings disappear into the mist. The solid glass displaces the fog. Use nearby area or point lights. Sun and sky light need a finite box.

[![The Atmosphere study shows two tinted glass bottles with brass caps, illuminated arches and the global fog inspector.](https://moterenderer.com/guide/Atmosphere.webp)](https://moterenderer.com/guide/#global-fog)

**[Animate two fog grids](docs/USER_GUIDE.md#animate-two-fog-grids)** in Preview 63. Let mist rise through a steady cloud bank or send two winds in opposite directions. In **Sunbreak → Fog**, give each layer its own **Drift** and use **Swap regions** to switch between them. [CLI and MCP](docs/INTERFACES.md#two-moving-grids) expose each track, including temperature transport, velocity and interpolation. Both layers share a shutter. [Measurements and limits](docs/RESULTS.md#two-moving-grids).

**[Combine two fog grids](docs/USER_GUIDE.md#combine-two-fog-grids)** in Preview 62. Open **Sunbreak → Fog**, choose **Wisps**, click **Add bank** and **Swap regions**, then choose **Billows**. Turn the second field or light it from within. [CPU, Metal, CLI and MCP](docs/INTERFACES.md#two-static-grids) support both grids with independent storage and heat. [Results and limits](docs/RESULTS.md#two-static-grids).

**[Move mist through haze](docs/USER_GUIDE.md#move-mist-through-haze)** in Preview 61. In **Sunbreak → Fog** click **Drift**, go to frame 25 and choose **Add bank**. Change the wind while keeping the distant trees in haze. You can also bring an OpenVDB fire sequence into a smoky room. [CPU, Metal, CLI and MCP](docs/INTERFACES.md#animated-layered-fog) share the same motion, heat and overlap controls. [See the checks](docs/RESULTS.md#animated-layered-fog).

**[Layer fog over wisps](docs/USER_GUIDE.md#layer-fog-over-wisps)** in Preview 60. Open **Sunbreak → Fog**, choose **Wisps** and click **Add bank**. A thin haze fills the spaces between the wisps. **Swap regions** lets you adjust that haze without changing the ribbons. The [CLI and MCP](docs/INTERFACES.md#layered-grid-fog) accept a static density grid in either region on CPU and Metal.

**[Mix overlapping fog](docs/USER_GUIDE.md#mix-overlapping-fog)** in Preview 59. Set **Overlap** to **Add** to combine a layer of haze with a denser patch of mist. Choose **First** or **Second** to let one bank replace the other where they meet. A clear priority region cuts a hole in the fog. The [CLI and MCP](docs/INTERFACES.md#overlapping-fog) use the same `/medium/overlap` setting.

**[Split fog into two regions](docs/USER_GUIDE.md#split-fog-into-two-regions)**. In **Sunbreak → Fog → Fog regions** click **Split Fog**. Shape the near bank into a wedge and use **Swap regions** to tint the far bank. Keep a clear gap in **Separate** mode. Each region has independent RGB absorption, scattering and emission. [Scene format, CLI and MCP](docs/INTERFACES.md#two-fog-regions) cover both boxes and convex meshes. For animated smoke or heat put a density grid in one of the boxes.

**[Shape mist with a wedge](docs/USER_GUIDE.md#shape-mist-with-a-wedge)**. In **Sunbreak → Fog → Boundary**, choose **Wedge** and render. Set **Mirror** to **X** to raise the mist on the opposite side of the path. Try **Pyramid** to taper it towards the top. For a custom shape, use [one closed convex mesh](docs/INTERFACES.md#convex-fog) in the scene file or edit it with MCP. The boundary affects light and leaves the geometry passes alone. Use **Box** for density grids.

Open [Solstice](fixtures/solstice.mote) for [local fog](docs/INTERFACES.md#local-fog). Light passes through slats around a blue glass sphere. Choose **Fog** in the scene list, change **Extinction** from 0.14 to 0 and re-render to see which shadows remain on the surfaces. [Illustrated guide](https://moterenderer.com/guide/#local-fog).

To [colour the fog](https://moterenderer.com/guide/#fog-colour), adjust **Absorption**, **Scattering** and **Emission** under **Fog colour**. These RGB values add to the grey fog. Set **Extinction** to zero to see their contribution alone. Choose **Off** to remove the whole medium. The Mac app, CLI and MCP share the same [local box model](docs/DESIGN.md#rgb-fog).

To [shape the mist](https://moterenderer.com/guide/#density), choose **Bank**, **Billows** or **Wisps** in **Fog → Density**. Bank thins towards the top. Billows creates pockets of mist. Wisps adds three winding ribbons. **Uniform** restores constant density. Mote also reads [custom density grids](docs/INTERFACES.md#fog-density) from scene files.

**[Import a glow beyond the smoke](https://moterenderer.com/guide/#vdb-light)** in Preview 56. Open Corona.vdb, select the temperature and flame grids and switch **Fields → Weighting** from **Density** to **Independent**. The ring extends beyond the plume. For an empty density grid, enter the names before loading. [CLI and MCP examples](docs/INTERFACES.md#openvdb-light) · [measurements](docs/RESULTS.md#openvdb-light).

Try the [Eclipse study](fixtures/eclipse.py) for a view of the imported light reflected in a mountain lake. After [building the reader](docs/INTERFACES.md#openvdb-light) and generating the example grids, run `python3 fixtures/eclipse.py > build/Eclipse.mote` and open the scene in Mote. Compare the two weighting settings under **Fog → Thermal emission**. [Render checks](docs/RESULTS.md#eclipse).

**[Shape fire with a mask](https://moterenderer.com/guide/#vdb-fields)** in Preview 56. Open Beacon.mote for a plume with sparks. The five source files use **flame** to control where smoke glows and **temperature** to vary its colour. In **Motion**, Auto recognises face velocities. [See the measurements and limits](docs/RESULTS.md#staggered-velocity-and-flame-masks).

**[Animate smoke and heat](https://moterenderer.com/guide/#vdb-motion)** in Preview 56. Open the first Cinder file, choose **Load Preview** and select **temperature** in **Fields** and **vel** in **Motion**. Set the temperature input to **Normalized**. In **Timing** add the next four files and set **Frame spacing** to 4. Scrub 17 frames or save the whole sequence as one editable Mote scene.

**[Import an OpenVDB cloud](https://moterenderer.com/guide/#openvdb)** in Preview 56. Drop a trusted .vdb file into Mote, select a density grid and choose **Load Preview**. Check the source and output sizes before importing. **Fit** averages large axes to 64 cells. **Exact** refuses that reduction. The result is an editable local fog box with a fitted camera and studio lighting. No Blender installation is required. [Supported inputs and limits](docs/INTERFACES.md#openvdb-import).

**[Light fog with heat](https://moterenderer.com/guide/#thermal)** in Preview 56. In **Sunbreak** choose **Fog → Density → Drift**, set frame 25 and click **Add heat**. The denser parts of the mist now glow. Change the two temperatures in kelvin to control colour and brightness. Set **Strength** to zero for a direct comparison. [Uniform heat, density ramps and fixed temperature grids](docs/INTERFACES.md#thermal-emission) work on CPU and Metal.

For the **Ember** study, run `python3 fixtures/ember.py > build/Ember.mote` after building. Open it in Mote or run `build/mote-render render build/Ember.mote --backend metal --spp 128 --output build/ember-render` with a fresh output directory. The sculpted plume in a copper bowl uses a 64³ density field. Compare 3240 K with 2600 K at the same strength.

**[Move fog with velocity](https://moterenderer.com/guide/#fog-velocity)** in Preview 56. Open **Sunbreak → Fog → Density → Drift**. At frame 25, the mist has risen four cells. Try a negative velocity scale to make it descend. Track how much mist leaves the box, or use [CLI and MCP](docs/INTERFACES.md#fog-velocity) to give every source cell its own velocity in metres per second.

**[Animate the mist](https://moterenderer.com/guide/#density-motion)** in Preview 56. Open **Sunbreak → Fog → Animate Wisps**, then scrub to frame 25. Switch between **Linear** and **Hold**, change the strength at a key and render a range. Each shutter sample sees its own field. Use [`animation.density`](docs/INTERFACES.md#density-animation) from the CLI or MCP to supply custom grids. Mote supports one fixed box. Host volume exchange remains planned.

**[Rotate a fog box](https://moterenderer.com/guide/#fog-rotation)** in Preview 56. Try **Sunbreak → Fog → Density → Wisps** at scale 1.5. Enter 12 in **Orientation**’s Z field to slope the mist across the trees. The camera and lighting stay put. The first turn can take longer while Metal prepares a shader. [CLI and MCP](docs/INTERFACES.md#fog-rotation) use the same angles in degrees.

**[Compare fog storage](https://moterenderer.com/guide/#sparse-fog)** in Preview 56. Auto keeps dense storage for scattered lighting and wide shots. Sparse skips empty 4 × 4 × 4 tiles. In **Studies → Solstice** with **Wisps**, it reduces the render grid from 1024 to 168 KiB. The [benchmark](docs/RESULTS.md#sparse-fog) found a speed benefit on narrow views of thin layers and a slowdown on Solstice. The original cells stay editable.

Open [Stillwater](fixtures/stillwater.mote) for a [nested glass study](docs/INTERFACES.md#nested-glass). Select **Lagoon** under Objects after the render. The inspector shows Crystal outside (1.520) and Lagoon inside (1.330). Match their indices to remove the bend while keeping the tint. Try [Tidepool](fixtures/tidepool.mote) for the same experiment with spheres. [Illustrated steps](https://moterenderer.com/guide/#nested-glass).

**[Fill a glass tank](https://moterenderer.com/guide/#vessel)** in Preview 66. Open **Studies → Sounding**, select **Tank** and lower **Fill** from 62% to 44%. Watch the bend in the brass rods move down with the waterline. Glass meets liquid directly below the surface. At 50° inside the glass, the [optical test](docs/RESULTS.md#open-glass-vessels) measured 97.58% transmission into water. Even a tiny air gap would reflect the entire beam. Try the same edit from the [CLI or MCP](docs/INTERFACES.md#open-glass-vessels). This first version supports one static rectangular tank with polished materials.

The [sealed cell](docs/RESULTS.md#glass-and-liquid-beams) still checks how far light travels through glass and liquid, including rays reflected back into the glass.

[Rough glass](docs/RESULTS.md#rough-glass-and-camera-visibility) can transmit light even at angles where a polished surface would reflect it all. A [frosted slab](docs/RESULTS.md#rough-slab) tests internal reflections and coloured absorption. To see what happens when light bounces between microscopic facets, open [Alpenglow](https://moterenderer.com/guide/#rough-glass), select **Dielectric 1**, turn on **Rough surface** and choose **Multiple**. This [recovers light](docs/RESULTS.md#multiple-scattering-on-rough-glass) that Single, the default, loses on very rough surfaces. Use Single or Multiple for glass or water against air.

For [a frosted surface inside crystal](https://moterenderer.com/guide/#nested-rough), open Stillwater and select **Lagoon** under Materials. Turn on **Rough surface** and set **Scattering** to **Nested**. The drop in air and the liquid in crystal share a material. Compare how the same finish bends light in different surroundings. [CPU and Metal checks](docs/RESULTS.md#rough-nested-glass) cover index matching, absorption and light travelling in both directions.

Open **Tresses** to try the [hair material](docs/INTERFACES.md#hair-material). Pick **Amber** under Materials, change Melanin to 2 and render. The same controls are available through the scene format, CLI and MCP. Use **Apply Hair** on imported linear strands. **Undo Apply Hair** restores the previous material. In [Free view](docs/INTERFACES.md#explore), choose **Undo Hair** in the inspector’s **Scene** row to restore the material at the current angle. The [CPU and Metal measurements](docs/RESULTS.md#fibre-scattering) include a white furnace, backlighting and the remaining noise on dense grooms.

Open **Plume** to try [tapered strands](docs/INTERFACES.md#tapered-strands). Select **Lagoon** in the outline, change **Width scale** to 1.65 and render again. The 411 strands use existing metal and diffuse surfaces. For a root-textured variation, run `python3 fixtures/plume.py --roots > build/Quill.mote`. Open it and click a coloured strand after rendering to inspect the source ID and UV.

[Reeds](fixtures/reeds.mote) also comes as [USD BasisCurves](fixtures/reeds.usda). Mote reads open linear curves through [OpenUSD and Hydra](docs/USD.md#linear-basiscurves) and evaluated Poly hair through [Blender](docs/INTERFACES.md#groom-import-and-picking). The CLI and MCP can trace a geometry hit back to its source strand. Cubic bases and animated control points are still planned.

The [cloth study](docs/INTERFACES.md#deforming-surfaces) captures evaluated Blender meshes for native animation with deformation blur, motion vectors and CLI or MCP replay.

The Particles shelf uses [analytic spheres and discs](docs/INTERFACES.md#analytic-shapes). These work in mixed triangle scenes on CPU and Metal. The Blender render engine reads evaluated point clouds and the USD build can open [Beads](fixtures/beads.usda).

Open the [Swarm USD scene](fixtures/swarm.usda) with a USD-enabled build for a [point instancer](docs/USD.md#point-instancers) with shared geometry and masked IDs.

Render on the Mac in the [standalone app](#standalone-macos-app) or [from the CLI](#render-a-scene). Both use the same renderer and scene snapshots.

## Use Mote with an AI agent

[Search the User Guide](https://moterenderer.com/guide/#agent-setup) · [PDF in this repository](output/pdf/Mote-User-Guide.pdf) · [Client instructions](docs/USER_GUIDE.md#connect-an-ai-agent) · [MCP tools](docs/INTERFACES.md#mcp)

From a trusted checkout on Apple silicon with Xcode and Python 3, build the local renderer. Choose **one** registration route. The configuration helper prints commands or JSON and leaves your client settings alone.

```sh
make build/mote-render
python3 tools/mcp_config.py json
```

To try [moving water with MCP](docs/INTERFACES.md#moving-water), run `python3 fixtures/wild.py Breeze > build/Breeze.mote` and share that file through Mote Scene. Ask your agent to “Render frame 47, reverse just the waves in a new revision and render frame 51. Compare the two linear frames with identical settings and the shutter off.”

- **OpenVDB** with an empty density grid needs a starting light field. In Mote Scene, set the optional kelvin or flame grid name. For a manual server launch add `--vdb-temperature-grid temperature --vdb-weighting independent` to a single VDB scene. Ask `mote_import_vdb` for `temperature_grid` set to `temperature`, `weighting` set to `independent` and `dry_run` true. Check `report.light_only_cells` before importing.
- **Claude Desktop** can install [Mote Examples](https://raw.githubusercontent.com/lucasjbyoung/MoteRenderer/main/mcp/Mote-Examples.mcpb) or [Mote Scene](https://raw.githubusercontent.com/lucasjbyoung/MoteRenderer/main/mcp/Mote-Scene.mcpb). Open Settings → Extensions, review the .mcpb file and choose this built source folder. Examples shares Studio and Tidepool. Scene shares one trusted .mote, .fbx, .glb, .gltf, .obj, .ply, .stl, .vdb, Ogawa .abc, .usd, .usda, .usdc or .usdz file. Build `make openvdb` for VDB, `make alembic` for ABC or the [OpenUSD reader](docs/USD.md#portable-stage-reader) for USD and USDZ. These unsigned [source launchers](mcp/launch.py) run your local checkout.
- **Codex or Claude Code** users can run `python3 tools/mcp_config.py codex` or `python3 tools/mcp_config.py claude-code` and then run the printed command. Restart the client. For Codex TOML use `python3 tools/mcp_config.py toml`.
- **Other stdio clients** can merge the JSON entry under `mcpServers`. See [Copilot and VS Code](https://moterenderer.com/guide/#copilot), [Cursor, Windsurf and Zed](https://moterenderer.com/guide/#editors), [Gemini CLI and Antigravity](https://moterenderer.com/guide/#gemini) or [other clients](https://moterenderer.com/guide/#other-clients). For one project use `python3 tools/mcp_config.py json --scene /path/to/shot.mote`.

**Try this prompt** after enabling the server.

> Call mote_info, validate studio, render a 320 × 240 Metal preview with 32 spp and seed 42, wait for completion, then show the PNG and report the GPU time.

For the glass study, run `python3 tools/mcp_config.py json --scene fixtures/stillwater.mote` and register the printed configuration. Ask your agent to run `mote_validate` on `stillwater` and explain `interior_stats` for Lagoon (instance 2) and the camera before rendering.

For Solstice, use `python3 tools/mcp_config.py json --scene fixtures/solstice.mote`. Ask your agent to compare the original to a revision with `/medium/extinction` set to 0. Read `medium_stats` with `mote_validate` or `mote_status` and compare the geometry IDs and linear RGB. For a warm glow, ask it to use `mote_edit` to add `[0.11,0.032,0.008]` at `/medium/emission` on the original and render both versions at seed 42. [Fog controls and example edits](docs/INTERFACES.md#local-fog).

To shape the fog, ask your agent to add `{"profile":"wisps","scale":1.5,"storage":"sparse"}` at `/medium/density` using `mote_edit`. Inspect `medium_stats.density` on the new revision and render with the original seed. The [MCP example](docs/INTERFACES.md#fog-density) also shows how to supply individual cells.

With an editable temperature field, try “Compare Blackbody and the Lagoon preset from the colour_ramp schema. Render the same frame twice with seed 42. Show me the RGB difference and keep the original revision.” The [fire colour reference](docs/INTERFACES.md#fire-colour-ramps) includes a complete MCP edit.

Try asking your agent “In Solstice, add Wisps at density scale 1.5. Map densities 0 to 1 to 1200 to 2200 K with strength 0.25. Show me the occupied temperature range and render a before and after with the same seed. Keep the manual emission unchanged.” See the [MCP example](docs/INTERFACES.md#thermal-emission).

For moving fog, try this prompt on the original Solstice scene. “Give the Wisps profile a density scale of 1.5. Add a [velocity track](docs/INTERFACES.md#fog-velocity) with one key at frame 1, local Y speed 0.18125 m/s and a 49-frame shot at 24 fps. Render frames 1, 25 and 49 with seed 42. Compare the Y shifts with 0, 4 and 8 cells and report any escaped density.”

To check the blue sphere alone, ask the agent to call `mote_describe` with section `render_region`, then `mote_validate` and `mote_render` with `{"scene":"solstice","width":480,"height":300,"region":[184,64,160,160],"region_scale":2,"spp":512,"seed":42}`. Poll `mote_status` and check that the result is 320 × 320 within a 960 × 600 projection. [CLI and MCP details](docs/INTERFACES.md#render-region).

Explore [four prompts](https://moterenderer.com/guide/#agent-prompts) or start the child process directly with `python3 tools/mote_mcp.py --scene fixtures/studio.mote --scene fixtures/tidepool.mote`. The server runs locally over stdio. Your AI provider may receive tool results and images. Register trusted files only. A session operates on snapshots separately from the open app. Run `python3 tests/agent_setup.py` to test the two bundles and the generated command.

See [Blender setup](https://moterenderer.com/guide/#blender), [Maya exchange](https://moterenderer.com/guide/#maya), [Houdini licence and USD notes](https://moterenderer.com/guide/#houdini) and [3ds Max and other modellers](https://moterenderer.com/guide/#max).

## Standalone macOS app

**[Arrange the workspace](https://moterenderer.com/guide/#workspace)** in Preview 56. Resize from an edge or choose **Window → Window Size**. Use **File → Open Recent** for a list of scenes and **⌘F** to filter the outline. Choose a question mark in the inspector for help with that section.

**[Organise a scene](https://moterenderer.com/guide/#organise)** with **Edit → Organise Scene**. Nest groups using paths such as `Forest/North`. Use **⌥⌘F** to preview name changes. Select matches to rename, move, hide or show objects, scale lights or adjust plain material colours in a single undoable edit. Names and groups stay in the .mote file. Use Preview 46 or newer to open scenes with these optional fields.

**[Support & Diagnostics](https://moterenderer.com/guide/#support)** in Help shows the system summary, render settings, timings and recent workspace events. Copy only what you want to share. Help opens the GitHub bug form, the public feedback roadmap or the private security form without attaching diagnostics.

[Search the illustrated User Guide](https://moterenderer.com/guide/) · [Download the PDF for this checkout](output/pdf/Mote-User-Guide.pdf) · [Read the source](docs/USER_GUIDE.md)

Choose **Help → Mote User Guide** for the PDF. **Render → Save Render Preset** (⇧⌘P) saves current render settings with optional resolution. Use **Manage Render Presets** to apply, import, export or replace them. Save camera, light and material edits with the scene. See [guide maintenance](docs/MAC.md#guide-maintenance) to build an offline copy.

**[Render with Shortcuts](https://moterenderer.com/guide/#shortcuts)** in Preview 56. Connect **Select File → Render Mote Frame → Quick Look**. Choose a saved `.mote` file and **Draft** or a named preset. Leave Frame blank to use the saved time, or try 22.5 on Drift. Send the PNG to **Save File** to keep it. See the [single-frame limits and checks](docs/MAC.md#shortcuts-check).

**[Automate an animation range](https://moterenderer.com/guide/#shortcut-ranges)** with **Start Mote Range**. Try Drift frames 1 to 7 with Step 2 and a local folder. Pass the job to **Get Mote Render Status** or **Get Mote Contact Sheet**. You can pause, cancel, resume, retrieve a finished frame and reveal the output in Finder. Keep the same build and device to [resume unfinished work](docs/INTERFACES.md#shortcuts-range-jobs).

**[Render Jobs](https://moterenderer.com/guide/#jobs)** (⇧⌘J) keeps track of workflows and Shortcuts ranges. Try **Drift Review** to run the included 48-frame particle shot. Pause after a frame, resume after relaunch and enable optional macOS notifications. [Download the reusable workflow](https://moterenderer.com/guide/Drift-Review.json) or use the [repository copy](fixtures/Drift-Review.json). For CLI and MCP see [workflow settings](docs/INTERFACES.md#render-jobs-and-workflows).

**[Set up Siri and Shortcuts](https://moterenderer.com/guide/#siri)** in **Render → Siri & Shortcuts** (⇧⌘K). Save one private scene copy for a quick preview or allow render status separately. In Shortcuts try **Preview Mote Favourite** and **Check Mote Progress**. Both actions request local authentication. See [voice testing and limits](docs/MAC.md#app-shortcuts-check) before relying on spoken invocation.

[Inspect a scene](https://moterenderer.com/guide/#finder) before you replace your current work. **File → Inspect Scene** accepts one supported model or scene. For .mote, PLY and STL files up to 8 MiB choose **Render Preview** for a small Metal render. **Done** keeps the current scene. **Open in Mote** runs the usual open or import flow. The optional [Finder action](docs/MAC.md#finder-quick-action) uses the same inspector. Build it with `make WITH_FINDER=1 app`. Launch Preview 56 once. Use **Quick Actions → Inspect in Mote 56**. Enable the numbered entry in **Customise** if needed. Check the **Preview 56** badge above the filename, especially if Finder still offers an older unnumbered action. With **Spiral.ply**, choose **Open in Mote** to review the mesh import. Cancel to keep your current scene.

The first app or CLI build retrieves two [pinned ufbx sources](docs/DEPENDENCIES.md#fbx-reader) from GitHub and verifies SHA-256. For an offline build, prepare `build/ufbx` with `python3 tools/fetch_ufbx.py` while online or copy both matching files there. The installed app needs no download for FBX.

From the repository root on an Apple Silicon Mac with Xcode, Python 3 and Metal ray tracing, run

```sh
make -j4 app
open build/Mote.app
```

Mote opens **Sunbreak** and starts rendering. Click the elapsed time in the status bar to [inspect and copy the timings](docs/INTERFACES.md#performance-and-linear-comparison) for the finished frame. Pick an object in the finished image, then change a material or camera setting. After the next render, click the split rectangle beside **Beauty** and drag the divider to compare images. Select **Beauty** to switch passes. Collapse the outline, inspector or examples strip to make room for the image. The twelve earlier examples, including Atelier and Studio, are under **Studies**.

For repeatable renders of overlapping surfaces, set **Render → Hit order → Stable**. This spends extra GPU time resolving equal-distance intersections. The default is **Fast**. The same [setting](docs/INTERFACES.md#hit-order) works in presets, on the CLI and through MCP.

Select **Explore** (⌘4) to orbit, pan and dolly. After a drag, press ⌘Z to undo the whole move or ⇧⌘Z to redo it. Press **F** to frame the selected object or the scene. **Return** or Escape restores your render. **Use View** makes the new angle an undoable camera edit. For static geometry, Explore [keeps mesh and texture buffers on the GPU](docs/RESULTS.md#camera-only-restarts) while you move. Moving or hiding objects [reuses unchanged meshes](docs/RESULTS.md#metal-mesh-builds).

Drop a `.mote` scene onto the rendered image or use **File → Open Scene…** (⌘O). The border and filename show which file will open. Drag it back out to cancel. You can also preview a static [3D Studio model](docs/INTERFACES.md#3d-studio-import), [Wavefront OBJ with MTL, glTF or GLB](docs/INTERFACES.md#obj-and-gltf-import). Check the size, up axis, camera and texture links before selecting **Import Scene**. Try the original Galleria sculpture and choose **From scene** in the camera menu to see its elevation.

```sh
python3 fixtures/interchange.py build/models
open -a "$PWD/build/Mote.app" build/models/Galleria.glb
```

**[Native FBX](docs/INTERFACES.md#native-fbx)** opens directly in the app, CLI and MCP without Blender. Drop a trusted static .fbx, choose a camera and check missing colour maps. For outdoor scenes try **Lighting → Daylight**. If a volume exported as an opaque box around the camera, choose **Camera box → Hide** before **Import Scene**. Keep real walls. Save as .mote to reuse the conversion.

```sh
python3 fixtures/arcade.py build/Arcade.fbx
build/mote-render import-scene build/Arcade.fbx --enclosure hide --lighting daylight >build/Arcade.mote
python3 tools/mote_mcp.py --scene build/Arcade.fbx
```

Ask the agent to run `mote_import_scene` with `scene` set to `Arcade`, `enclosure` to `hide`, `lighting` to `daylight` and `dry_run` to true. Inspect the report, then apply the same settings with `dry_run` false and render the returned revision. The default session budget is 8 MiB per snapshot. Set `--max-scene-mib 128` at startup for larger trusted inputs.

**[Portable USD import](docs/USD.md#portable-stage-reader)** in Preview 19 and later opens trusted .usd, .usda and .usdc stages directly. Keep layers and textures together. Choose **Open with OpenUSD** to freeze the supported scene at default time. The same reader works with `python3 tools/mote_mcp.py --scene fixtures/studio.usda` in a checkout built with `make app-portable-usd`. The dedicated development CLI takes precedence when installed.

**[Open a USDZ package](https://moterenderer.com/guide/#usdz)** in Preview 25 or a current OpenUSD build. Choose **Open with OpenUSD** to load the supported layers and maps together without Blender. Try the original Mosaic example below after [building the standalone SDK](docs/USD.md). A saved .mote keeps the patterned floor even if the package moves.

```sh
make build/mote-render build/mote-render-usd
python3 fixtures/mosaic.py build/tiles
build/mote-render-usd snapshot build/tiles/Mosaic.usdz > build/tiles/Mosaic.mote
python3 tools/mcp_config.py json --scene build/tiles/Mosaic.usdz
```

Ask the agent to check `mote_info` for the `usdz_snapshot` origin, then `mote_render` scene `Mosaic`. The [package limits](docs/USD.md#usdz-import-work) include 128 MiB, self-contained dependencies and opaque RGB maps. Use trusted files only. Blender remains optional for other conversions and required to load .blend.

Private previews since 21 register .mote scenes with Finder. Check **About Mote · Preview 56** in the Mote menu when several copies are installed. If double-clicking a scene reports `Unknown field far_clip`, open the current app and use **File → Open Scene**. Keep the camera values in the scene.

**Preview 56** groups image, region, render set, range, image sequence, movie, scene and mesh output under **File → Export**. The toolbar stays available. Drag the timeline for low-cost previews with a 480-pixel maximum edge. Release to render the selected frame with your full settings. Only completed renders can be exported as images.

**[Manage a render queue](https://moterenderer.com/guide/#frame-queue)** from **File → Export → Render Range**. Pause after any frame, pick up where you left off and retry missing frames. **Time left** learns from new frames. Open a [contact sheet](https://moterenderer.com/guide/#contact-sheet) to spot gaps and save a page as PNG. For an agent, ask it to plan a shot with `mote_sequence`, check `mote_status`, show page 1 with `mote_contact_sheet` and use `mote_resume` for missing frames. [CLI examples and limits](docs/INTERFACES.md#animation-queue).

**[Export an image sequence](https://moterenderer.com/guide/#image-sequence)** from the open animation. In Drift choose **File → Export → Image Sequence**, set the range, format and filename, then **Render & Export** to a new folder. For an existing render, choose **From Saved Range** or **Export Frames** on a completed queue. For an agent, render a job with `mote_sequence` and check the names with `mote_export_sequence` using `template` set to `Drift.{frame}` and `first_number` set to 1001. After checking the names, set `dry_run` to false and fetch each file with `mote_export_file`. [CLI and MCP reference](docs/INTERFACES.md#image-sequence-export).

**[Export a movie](https://moterenderer.com/guide/#movie)** from **File → Export → Movie**. In Drift try frames 1–37 step 3. Choose H.264 MP4 for review or ProRes 422 or 4444 MOV for editing. Keep the sheet open to reuse rendered images, or choose **From Saved Range**. For MCP, preview with `mote_export_movie` on a completed sequence job. Set `dry_run` to false to encode and retrieve file 0 with `mote_export_file`. [Playback rates, timing and CLI](docs/INTERFACES.md#movie-export).

**[Find the export time](https://moterenderer.com/guide/#export-time)** beside the folder icon in the bottom status bar. Control-click for **Copy Export Time** or click to reveal the result in Finder. The last successful output stays visible after its sheet closes. The stopwatch shows render timing separately.

**[Export PLY or STL](https://moterenderer.com/guide/#mesh-export)** with **File → Export → PLY or STL Mesh**. Review the dimensions, units, up axis and changes before writing a static mesh. Defaults match the Mote importers. PLY uses metres and Y up. STL uses millimetres and Z up. Keep the .mote master for materials, cameras, lights and animation.

```sh
make build/mote-render
build/mote-render export-scene fixtures/studio.mote --format ply --units m --up-axis y
# After reviewing the plan
build/mote-render export-scene fixtures/studio.mote --format ply --units m --up-axis y --allow-lossy --output build/Studio-PLY
```

For MCP, call `mote_export_scene` with `{"scene":"studio","format":"stl","units":"mm","up_axis":"z"}`. Review `size_xyz`, `blocked` and `losses`. On approval add `"dry_run":false,"allow_lossy":true`. Read `export_ms` and fetch `Scene.stl` via `mote_export_file` with the returned `export` ID and `file` 0. See the [mesh limits](docs/INTERFACES.md#mesh-export).

**[Export OBJ and MTL](https://moterenderer.com/guide/#obj-export)** with **File → Export → OBJ Scene**. Use this for static triangle meshes with one UV set, corner normals and diffuse colour. Move Scene.obj, Scene.mtl and the PNGs together. Each placement becomes a separate object. The original camera, lighting and animation stay in the .mote master. Review the [loss report and limits](docs/INTERFACES.md#obj-scene-export) before accepting.

```sh
build/mote-render export-scene fixtures/studio.mote --format obj
# After reviewing the plan, choose an unused folder name
build/mote-render export-scene fixtures/studio.mote --format obj --allow-lossy --output build/Studio-OBJ
```

For MCP, call `mote_export_scene` with `{"scene":"studio","format":"obj"}`. After approval, repeat with `"allow_lossy":true` and `"dry_run":false`. Fetch each file by index with `mote_export_file` and keep its name.

**[Export GLB or glTF](https://moterenderer.com/guide/#gltf-export)** in Preview 56 with **File → Export → glTF Scene**. Share a single GLB or a glTF folder with a binary buffer and separate PNG maps. Both preserve one evaluated frame. Review the omissions first. Mote leaves out lights and sky, and the receiving app supplies its own lighting. Save your editable .mote master separately. No Blender or USD SDK is required.

```sh
make build/mote-render
build/mote-render export-scene fixtures/studio.mote --format glb
# After reviewing the report, choose a fresh folder.
build/mote-render export-scene fixtures/studio.mote --format glb --allow-lossy --output build/Studio-GLB
```

For MCP, ask for `mote_export_scene` with `{"scene":"studio","format":"glb"}`. After accepting the listed changes, repeat with `allow_lossy` true and `dry_run` false. Fetch the resulting files via `mote_export_file`. See the [format limits and retrieval steps](docs/INTERFACES.md#gltf-scene-export).

**[Export a USD scene](https://moterenderer.com/guide/#usd-export)** with **File → Export → USD Scene**. Choose USDA text, USDC binary or **USDZ · Package**. Preview 56 can put the frame or full shot and supported textures in one [movable USDZ file](docs/USD.md#usdz-export). Supported scenes include triangle meshes, a perspective camera, simple materials, relative PNG maps and rectangle lights. Try **Studies → Motion** and select **Full shot** to [export animation](docs/USD.md#animated-scene-export) with camera movement, transforms, deforming meshes and lighting. Keep the .mote master to edit the timeline. Mote reopens a static pose. Opening Print.mote preserves the embedded textures. Only USD export asks for approval to round the maps to 8-bit PNG. Hair and fog block this first version.

```sh
make build/mote-render-usd
build/mote-render-usd export-scene fixtures/studio.mote
build/mote-render-usd export-scene fixtures/studio.mote --format usdc --output build/Studio-copy
build/mote-render-usd export-scene fixtures/motion.mote --animated --format usdc
build/mote-render-usd export-scene fixtures/motion.mote --animated --format usdz --output build/Motion-copy
```

For MCP, start the server with `--scene fixtures/motion.mote`. Preflight `mote_export_scene` with `{"scene":"motion","format":"usdz","animated":true}`. Check the range, frame rate and any losses, then follow the [file retrieval steps](docs/INTERFACES.md#usd-scene-export).

With the USD helper in your checkout, ask your agent to run `mote_export_scene` on a named scene or revision, review the plan, repeat with `dry_run: false` and retrieve every file with `mote_export_file`. See [CLI and MCP examples](docs/INTERFACES.md#usd-scene-export) and [remaining formats](ROADMAP.md#scene-export-and-interchange).

[OpenVDB density](docs/INTERFACES.md#openvdb-import) uses an optional reader. The [sparse transfer](docs/RESULTS.md#sparse-openvdb-transfer) skips empty cells on the way into Mote. Saved scenes and MCP revisions still carry complete grids. To build the reader and generate the original Nimbus and Corona examples, run

```sh
make openvdb
make WITH_VDB=1 app build/mote-render build/vdb-fixtures
build/vdb-fixtures build/guide-cache
build/mote-render import-vdb build/guide-cache/Nimbus.vdb > build/Nimbus.mote
python3 tools/mote_mcp.py --scene build/guide-cache/Nimbus.vdb
```

Try asking an agent “Use `mote_import_vdb` on Nimbus with `dry_run` true. Tell me which grids are available and whether Fit reduces the density field. Render a 256 × 160 Metal preview at 128 samples.” Use `--vdb-grid NAME` on the server for a different starting field. Temperature and velocity are opt-in. For a [sequence](docs/INTERFACES.md#openvdb-sequences), pass each additional file in sample order at startup.

```sh
python3 tools/mote_mcp.py --scene build/guide-cache/Cinder-01.vdb \
  --vdb-next build/guide-cache/Cinder-02.vdb --vdb-next build/guide-cache/Cinder-03.vdb
```

For a ready-to-render example after generating the fixtures, run `python3 fixtures/cinder.py > build/Cinder.mote`. Open it in Mote or render with `build/mote-render render build/Cinder.mote --scene-size --spp 512 --output build/cinder-still`. This version combines the five samples with a darker rig, 240 ember particles, depth of field and a half-frame shutter.

For Beacon, generate the finished scene with `python3 fixtures/cinder.py --beacon > build/Beacon.mote`. To test the source fields, register Beacon-01.vdb in place of Cinder-01.vdb and add the four remaining Beacon files with `--vdb-next`. Ask “Use mote_import_vdb on Beacon-01 with flame_grid flame, temperature_grid temperature, temperature_mode normalized, velocity_grid vel, velocity_layout auto and frame_step 4. Check each frame’s velocity_layout and peak_flame before rendering frame 8.5.” [Channel options](docs/INTERFACES.md#openvdb-sequences).

Try “Use mote_import_vdb on Cinder-01. Set temperature_grid to temperature, temperature_mode to normalized, strength to 2, velocity_grid to vel and frame_step to 4. Check the frame report, then render the new revision at frame 4.5.” The Scene extension selects one file. Use the command above for a sequence.

[Open an Alembic cache](https://moterenderer.com/guide/#alembic) in Preview 22 or later without Blender. Choose a time in seconds or try **Start**, **Middle** and **End**. Import one clay pose with a fitted camera and lights. Use trusted Ogawa polygon meshes with fixed topology, triangles or convex quads, up to 32 MiB. In Preview 56 select **Full shot** for a [self-contained animation](docs/INTERFACES.md#native-alembic). Choose a frame rate and initial time. The first sample maps to frame 1. A one-second cache at 24 fps ends at frame 25.

```sh
make alembic
make build/mote-render
make WITH_ALEMBIC=1 app
build/mote-render import-abc Sail.abc --seconds 0.25 --report
build/mote-render import-abc Sail.abc --mode animation --fps 24 --seconds 0.5 > build/gust.mote
python3 tools/mcp_config.py json --scene Sail.abc
python3 tools/mote_mcp.py --scene Sail.abc --max-scene-mib 32
```

Replace `Sail.abc` with a local file. Ask an agent to call `mote_import_abc` on `Sail` with `dry_run` enabled, check the time range and repeat with `seconds` set to 0.25. Render the returned revision. For the whole shot, configure the client with the final server command above. Ask for `mote_import_abc` with `{"scene":"Sail","mode":"animation","fps":"24","seconds":0.5}`, then render the revision at frames 1, 13 and 25. The standard 8 MiB MCP limit fits the pose, while this shot with normals needs a larger session. See [measurements](docs/RESULTS.md#alembic-motion-and-live-scrubbing). For the sample files, see [fixture generation](docs/MAC.md#native-alembic-check).

[Open PLY and STL models](https://moterenderer.com/guide/#polygon-import) in Preview 23 without Blender. Look below the preview image for **Width X**, **Height Y** and **Depth Z**. The values are in metres after unit and axis conversion. On Flag.abc, entering 0.0625 seconds gives a height of 2.25 m. Reset returns it to 2 m.

```sh
make build/mote-render
python3 fixtures/spiral.py build/mesh-examples
build/mote-render import-ply build/mesh-examples/Spiral.ply --normals smooth --report
build/mote-render import-stl build/mesh-examples/Spiral.stl --normals smooth > build/spiral.mote
python3 tools/mcp_config.py json --scene build/mesh-examples/Spiral.ply
```

Spiral is the same 0.12 m vase in both files. The PLY uses metres and Y up, the STL millimetres and Z up. Set **Units** and **Up axis** to match other sources. Check the [native mesh limits](docs/INTERFACES.md#native-ply-and-stl), including neutral materials, skipped colours and no point clouds. Ask an agent to call `mote_import_ply` or `mote_import_stl` with `dry_run` enabled. Check `dimensions_m.height`, select `smooth` or `flat` normals, then render the returned revision after a committed import.

[Open a large OBJ](https://moterenderer.com/guide/#wavefront) directly in Preview 24. Leave the MTL and local images beside the model, with names and subfolders matching the references. In **Native OBJ**, look for a 1.2 m lantern with gold bands in the Ripple example. The [native limits](docs/INTERFACES.md#obj-and-gltf-import) include 1 GiB of OBJ text and eight million triangles. Dense files can hit the memory or snapshot budget first. Check for skipped polygons, collapsed triangles and unresolved maps before accepting.

```sh
python3 fixtures/ripple.py build/mesh-examples
build/mote-render import-obj build/mesh-examples/Ripple.obj > build/ripple.mote
python3 tools/mcp_config.py json --scene build/mesh-examples/Ripple.obj
```

Ask the agent to run `mote_import_obj` with `{"scene":"Ripple","dry_run":true}`. Review `dimensions_m`, `triangles` and `warnings`. Request `normals: "flat"` with `dry_run` off to create a new revision, then render it with `mote_render`. The 8 MiB MCP default measures the converted snapshot. [Ripple](docs/RESULTS.md#streaming-wavefront-obj) fits that budget. For larger snapshots, launch `python3 tools/mote_mcp.py --max-scene-mib 160 --scene /path/to/scene.obj` with a limit appropriate to your machine, up to 256 MiB.

For the optional [Blender import routes](docs/INTERFACES.md#blender-scene-import), Mote can preview **BLEND, OBJ, Alembic, PLY, STL, USD, USDA, USDC and USDZ** using a separately installed Blender. Choose **Load Preview** only for trusted sources. Select the camera, materials and lighting, then click **Import Scene**. **Normals → Source** retains split and smooth corner normals. Use **Flat** to inspect the underlying facets. **Preview** supplies a soft light. Choose **Source** to render supported area, sun and point lights and the World. **Mapped** keeps supported linked and packed colour images at source size. In layered builds, **OpenPBR** also maps supported Principled surfaces and roughness. Check the counts and warnings. On the [interior test](docs/RESULTS.md#source-images-and-principled-materials), Mapped was faster and closer to the reference. [Window glass and packed emission](docs/RESULTS.md#source-daylight-and-glazing) can now bring daylight and a photographed backdrop into an interior. This path evaluates a static mesh snapshot. It approximates complex shaders and lighting. Its output is a normal Mote scene, ready to render without Blender.

```sh
build/mote-render import-scene "/path/to/room.blend" --lighting source >build/room.mote
build/mote-render render build/room.mote --preset Balanced --output build/room-render
```

The Galleria fixture command also generates `Arcade.obj` and its material library. For a 3DS example, run `python3 fixtures/knot.py build/models` and open `build/models/Knot.3ds`.

The app, CLI and MCP share [import controls and reports](docs/INTERFACES.md#obj-and-gltf-import). The model importers supply two studio lights. OBJ and 3DS use diffuse materials. For glTF and GLB, select **From scene**, then choose a named perspective shot under **Source view**. Check the [near and far planes](docs/RESULTS.md#camera-selection-and-clipping) in the Camera inspector. Use **UV transform → Source** to preserve [texture placement](docs/RESULTS.md#gltf-texture-placement) or **Identity** to inspect the selected UVs. A [layered build](docs/MATERIALS.md) maps base colour, metalness and roughness to OpenPBR. The baseline approximates glTF materials with diffuse or conductor shading. The native 3DS, OBJ and glTF importers omit animation and source lighting.

In the **Render** inspector, choose **Draft**, **Balanced**, **Adaptive** or **Final**. See [Atelier render times and image error](docs/RESULTS.md#atelier-render-presets) for a full-resolution comparison. Click **+** to save your settings, or open **Manage Presets** to exchange [`.motepreset` files](docs/INTERFACES.md#render-presets) with the CLI and MCP. Use **Export → Render Set** to save a finished frame with the settings that produced it. Tick the scene option for a self-contained replay with embedded assets.

With the layered build, select a material in the outline to edit [OpenPBR inputs](docs/INTERFACES.md#editing-openpbr-materials). On a textured glTF model, try changing the base colour to tint the map while keeping the texture connected.

For imported scenes, click the elapsed time after rendering to recover **Import time**. This measures conversion separately from rendering. Use **Export** for a scene copy, PNG preview, linear RGBA32F or OpenEXR when built with it. With the [standalone OpenUSD SDK](docs/USD.md), `make app-usd` adds trusted USD stage import. See the [keyboard shortcuts and limitations](docs/INTERFACES.md#macos-app) and [render comparisons](docs/RESULTS.md#native-macos-workspace).

After rendering, choose **Export → Finish with Blender…** for [AgX, Standard or Khronos PBR Neutral](docs/INTERFACES.md#finish-a-render), exposure and optional CPU or Metal denoising. Save a display PNG or a separate linear frame. The original render stays intact. Requires Blender 5.3.1 as tested. CLI and opt-in MCP jobs provide the same controls.

Local development builds update by rebuilding from source. The optional [Mac package](docs/INTERFACES.md#mac-package-and-updates) uses Sparkle 2 for manual checks, optional automatic installation and Release or Beta channels. [Private tests](docs/RESULTS.md#sparkle-relaunch-and-recovery) verified a first scheduled check, recovery from a partial download, installation on quit and a Sparkle-driven relaunch. See the [Mac build matrix](docs/MAC.md) for included features, the optional macOS 15 deployment target and the operating system actually tested. There is no live feed or published binary.

## Licensing

Copyright 2026 Mote Renderer contributors. The original renderer core and supporting source, including the CPU and Metal backends, macOS app, CLI, MCP server and OpenUSD/Hydra integration, are licensed under the [Apache License, Version 2.0](LICENSE) (`Apache-2.0`).

The FBX reader uses [ufbx under the MIT option](LICENSES/ufbx.txt). Include its notice with app and CLI distributions. Include [Alembic and Imath licences and notices](docs/DEPENDENCIES.md#native-alembic-evaluation) with the optional Ogawa helper. Distribute the [OpenVDB reader notices](docs/DEPENDENCIES.md#openvdb-reader) alongside `mote-vdb`.

The following five scripts use Blender’s Python API and are licensed separately under the [GNU General Public License, version 3 or later](LICENSES/GPL-3.0-or-later.txt) (`GPL-3.0-or-later`).

- [Render engine](blender/mote_engine.py) and [Atelier and Meridian Blender builder](blender/atelier.py)
- [Integration tests](tests/blender.py) and [viewport tests](tests/atelier_view.py)
- [Cycles comparison](bench/cycles.py)

The Blender adapter exchanges scene data and rendered frames with the standalone executable. Third-party libraries, SDKs and external assets retain their own terms. See [dependency and licence notes](docs/DEPENDENCIES.md).

## OpenPBR and MaterialX

The [optional layered build](docs/MATERIALS.md) renders all 41 OpenPBR Surface sockets and a bounded set of MaterialX graphs on CPU and Metal. Use the project-local Python 3.13 bootstrap once on a fresh checkout. The ordinary build below works independently. Read [dependencies](docs/DEPENDENCIES.md) before fetching.

```sh
python3.13 tools/setup_pbr.py
make -j4 build/mote-render
build/pbr/env/bin/python tools/materialx_io.py apply fixtures/porcelain.mtlx --scene fixtures/studio.mote --index 1 > build/bowl.mote
./build/mote-render render build/bowl.mote --output build/bowl
python3 bench/atelier.py --glaze
python3 bench/quality.py --large
python3 bench/filtering.py
python3 bench/footprints.py
python3 bench/stock.py
python3 bench/smooth_glass.py
python3 bench/patina.py
python3 bench/detail.py
python3 bench/tessellation.py
python3 bench/visibility.py
python3 bench/looks.py
```

Use [mote_materialx](docs/MATERIALS.md#materialx-workflow-over-mcp) for discovery, inspection, validated import and export. Apply [named looks](docs/MATERIALS.md#looks-and-collections) as one revision and use [explicit colour transforms](docs/MATERIALS.md#colour-and-placement) for incoming components. Use [filename tokens](docs/MATERIALS.md#filename-tokens) to bind different swatches for shading and displacement. The CLI and MCP report which [UV transformations](docs/MATERIALS.md#texture-derivatives) drive mip selection, including [ramps, masks, varying bounds and conditional branches](docs/RESULTS.md#piecewise-texture-coordinates). The filter follows [reflection and transmission through ideal native glass](docs/RESULTS.md#smooth-glass-texture-filtering) with flat or interpolated normals. Blender has an opt-in Mote OpenPBR material panel and [tested viewport updates](docs/RESULTS.md#blender-viewport-presentation). Use `--standard-surface convert` on the XML CLI or `standard_surface` set to `convert` via MCP for approximate Standard Surface translation. The upstream Hydra plugin can render [authored networks and external MaterialX layers](docs/USD.md#openpbr-networks). See [measurements and limitations](docs/RESULTS.md#openpbr-and-materialx) before comparing results.

The [stock graph examples](docs/MATERIALS.md#stock-graphs) test anisotropic roughness and texture placement, plus a palette with 32 seeded colours. The XML bridge accepts 72 tested signatures across 45 expanded categories. The [measurements](docs/RESULTS.md#stock-materialx-graphs) distinguish SDK checks from rendered results.

[Subdivision and displacement](docs/MATERIALS.md#displacement-and-subdivision) support linear and Loop refinement, explicit edge-length targets and signed normal or tangent-space offsets. For [adaptive linear tessellation](docs/RESULTS.md#adaptive-tessellation), combine world length, projected pixels and a sampled displacement error. Inspect unresolved edges with `mote_validate` and `mote_status`. Try the [relief study](fixtures/relief.py) and [MaterialX graph](fixtures/relief.mtlx) on CPU or Metal. Use [inherited looks and variants](docs/MATERIALS.md#inherited-looks-and-variants) to switch finishes over the CLI or MCP. Read the [quality and cost measurements](docs/RESULTS.md#displacement-and-subdivision) before selecting a tessellation level.

The CLI and MCP share [per-instance ray visibility](docs/INTERFACES.md#ray-visibility). MaterialX looks can assign it independently of materials. Try the [texture variant example](docs/MATERIALS.md#filename-tokens) for per-instance textures selected by geometry and look, without resolving file paths.

## Render a scene

Use an arm64 Mac with Xcode selected. From the project root, choose a fresh output directory for each run.

```sh
make build/mote-render
./build/mote-render info
./build/mote-render schema
./build/mote-render validate fixtures/studio.mote
./build/mote-render render fixtures/studio.mote --backend metal --spp 128 --width 640 --height 480 --output build/studio
open build/studio/frame.png
```

For [depth, world normals and integer ID passes](docs/INTERFACES.md#geometry-passes), add `--aovs geometry`. Use `--format all` to get raw data alongside the images. Blender exposes the same option as **Geometry Passes** for final renders.

[Adaptive sampling](docs/INTERFACES.md#adaptive-sampling-and-statistics) is opt-in. Add `--spp 256 --noise-permille 40 --min-spp 16 --pilot-spp 16 --aovs all` to request a 4% pilot target and both auxiliary sets. The pilot has a cost and can miss bright paths. See the [measured comparison](docs/RESULTS.md#adaptive-sampling-and-statistics) before choosing a budget.

For the larger three-light still life, generate the original mesh data locally and render it with the same executable.

```sh
python3 fixtures/atelier.py > build/atelier.mote
./build/mote-render render build/atelier.mote --spp 512 --output build/still-life
python3 bench/atelier.py --compare-samplers
python3 bench/lights.py
python3 bench/geometry.py
```

For a textured version of the still life with a two-tile patterned vase and smooth spheres, use the [surface and texture controls](docs/INTERFACES.md#surface-attributes-and-textures).

```sh
python3 fixtures/inlay.py > build/inlay.mote
./build/mote-render render build/inlay.mote --spp 512 --aovs geometry --output build/inlay
python3 bench/textures.py
python3 bench/environment.py
python3 bench/adaptive.py
```

For thickness-dependent jade glass, run `python3 fixtures/atelier.py --tinted > build/jade.mote` and render that file. The [boundary tests](tests/boundaries.mm) check thin glass, near-camera visibility, shadow gaps and translated geometry. The default power-weighted light sampler can be compared with `--light-sampling uniform`.

To generate a ready-to-open **Blender demonstration**, run `python3 blender/atelier.py` and use the printed Open Atelier.command launcher. It loads the engine before opening the saved .blend. Append `--tinted` to the Python command for the absorbing bowl.

Use [performance reports and linear comparisons](docs/INTERFACES.md#performance-and-linear-comparison) to measure setup, GPU commands and image differences with `mote_status` and `mote_compare`. See [CLI, Blender and MCP](docs/INTERFACES.md) for formats, host limits and exact commands. Load `blender/mote_engine.py` using Blender's `--python` switch to register Mote in one session. Start `python3 tools/mote_mcp.py` from a local MCP client. Its [twelve core tools and optional model, scene and MaterialX tools](docs/INTERFACES.md#mcp) expose all 15 standalone render settings and let clients inspect and edit private revisions of named snapshots. For example, set `--depth 16 --roulette 4 --sampler independent` in the CLI or pass the equivalent settings to `mote_validate` and `mote_render`. With the optional USD build the operator can [freeze trusted USD stages at startup](docs/INTERFACES.md#mcp). Use [operator PNG import](docs/INTERFACES.md#operator-png-import) to freeze named files for texture edits. Live host control and USD layer editing remain open.

## Regression tests

The [focused light experiment](docs/RESULTS.md#focused-light-on-metal) compares two ways to render the bright pattern cast by a glass ball as a light moves. The regular tests include the mirror, energy and replay checks. To repeat the timing study with NumPy, run `make build/focus build/mote-render test-focus-timing` and then `python3 bench/focus_budget.py` on an idle Metal GPU. Both prototypes run separately from the app and its beauty pass.

The [ten development phases](ROADMAP.md#ten-development-phases) each finish with an [independent code review](docs/REVIEW_PROTOCOL.md) and a maintainer check against measurements and regression tests. These review tools are optional for building and using Mote.

The development suite runs on an Apple M5 Max with macOS 27.4 and Xcode 27.3. [8 GiB MacBook Air M2 checks](docs/RESULTS.md#macbook-air-repeat-launches) on macOS 27.4 covered the standalone Studio render, Metal replay, laptop layout and Atelier completion on earlier builds. The [notarised motion preview](docs/RESULTS.md#private-motion-archive) passed its extracted-app tests on the M5 Max and [private delivery](docs/MAC.md#private-preview-delivery) completed. [Air preview 5](docs/RESULTS.md#macbook-air-motion-check) rendered Meridian Motion in 4.64 s and 4.48 s. The tester confirmed the [preview 6 Finder drop fix](docs/RESULTS.md#private-preview-6) on the Air. The [Preview 15 Air test](docs/RESULTS.md#macbook-air-region-check) recorded 1.93 s for a Match Final region around the Solstice sphere and 8.32 s for the full frame. Run from the repository root. The mesh GPU code explicitly requires Metal ray tracing.

```sh
make test
make test-blender
make test-blender-ui
./build/mesh --preview
./build/mesh --lens
./build/mesh --fog
open build/preview.png
```

- `build/mote --cpu`, `--metal` or `--check` preserves the original sphere regression (build/mote.*). This legacy scene truncates conductor paths.
- `build/mesh` accepts the same backend switches for the indexed room (build/room.*). `make build/mesh && ./build/mesh --cpu` needs no GPU dispatch. Preview modes render 640 × 480 at 256 samples per pixel on Metal into separate preview, lens and fog files. Sources compile at runtime.
- PNG is per-channel Reinhard followed by sRGB. When pkg-config finds OpenEXR, each save also writes and verifies a linear RGB half EXR, sRGB primaries. PNG-only runs leave existing EXRs untouched. Use `make -B test` after dependency changes.
- Up to 64 [rectangles, points and suns](docs/INTERFACES.md#analytic-lights-and-mesh-emission), diffuse mesh emission and one [HDR environment](docs/INTERFACES.md#environment-lighting), flat or smooth shading normals, RGB single-scatter GGX surfaces, bounded paths. Noise, grazing-ray sensitivity, incomplete color management and limitations on glass and media remain. See [design](docs/DESIGN.md).

## Optional OpenUSD

Use the separate, project-local SDKs described in [integration and reproduction](docs/USD.md). Never add their libraries or plugins to a DCC search path.

```sh
make test-usd
make test-cli-usd
make test-viewer
make test-record
./build/mote-usd --metal fixtures/studio.usda
./build/mote-usd --cpu fixtures/studio.usda
```

The headless test compares CPU, Metal and Hydra color before display conversion, checks [six geometry outputs, four statistics and nine sampling controls](docs/USD.md#hydra-settings-and-outputs), applies session-only edits and checks cancellation and teardown. A [generated Preview Surface fixture](fixtures/print_tile.py) exercises three PNG inputs through usdrecord. Hydra expects static, triangulated, metre-scale, Y-up inputs including [shifted perspective and focus](fixtures/lens.usda). The standalone `mote-render-usd` also converts [Z up and centimetres](fixtures/lens-zup-cm.usda). [The optional layered suite](docs/RESULTS.md#openpbr-and-materialx) separates XML and graph validation from rendered comparisons. The current shader subset supports both green conventions and a selectable RGB roughness channel. See [measured runs](docs/RESULTS.md), [comparison](docs/FEATURES.md), [dependencies](docs/DEPENDENCIES.md), [roadmap](ROADMAP.md) and [agent instructions](AGENTS.md).
