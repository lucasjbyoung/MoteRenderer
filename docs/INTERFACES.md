# Local renderer interfaces

Use the project root on an Apple Silicon Mac. The core works without Blender, USD or an MCP client. No installer, network listener or automatic DCC registration. The Mac app declares its document type to macOS and uses the standard recent files list. These are development interfaces with no distribution package or compatibility guarantee.

## Export menu and timeline

**File → Export** groups PNG (⌘S), OpenEXR (⌘E in EXR builds), linear RGBA32F, render sets, frame ranges, [image sequences](#image-sequence-export), [movies](#movie-export), regions and 3D exports. USD appears when its helper is installed. Region images require a completed region. The toolbar keeps its shortcuts. **File → Save Scene As** (⇧⌘S) saves an editable .mote. Preset export stays in Manage Render Presets.

Drag an animated shot for a 2 spp preview, up to 480 pixels on the long edge. It skips the shutter, adaptive sampling and auxiliary passes. The playhead can lead the display on a busy scene. Release for the exact frame using the selected settings. The arrow buttons step directly to a full render. A drag never publishes a film to the image exporters. Agents can use `mote_render` with fractional `time`, width, height and samples, or `mote_sequence` for a frame range.

## Render Mote Frame

In the macOS Shortcuts editor connect **Select File** to **Render Mote Frame** and add **Quick Look** or **Save File**. See the [guide](https://moterenderer.com/guide/#shortcuts) and [test procedure](MAC.md#shortcuts-check).

| Field | Behaviour |
| --- | --- |
| Scene | One local .mote snapshot up to 256 MiB. Use Save Scene As after importing other formats. |
| Preset | Draft by default. The picker offers four built-ins and valid [saved presets](#render-presets). Replacing a preset updates the next invocation. A missing name fails. |
| Frame | Optional number within the authored start and end, including subframes. Leave blank for stills. For animation it defaults to the saved time or start. |
| Rendered PNG | One 8-bit sRGB file, named for the scene with the evaluated frame appended for animation. The action always returns the beauty preview, even with raw output or extra passes selected in the preset. |

**macOS output permission.** With the system `shortcuts run` command, look for a separate **Privacy** panel asking whether the shortcut can output one image. Check the filename with Quick Look and choose **Allow Once** for the current run. Until you answer, the shell can wait even after rendering finishes. In the editor you can also click Scene directly, choose a saved .mote file and attach Save File with **Ask Where To Save** on and **Overwrite If File Exists** off.

For example, render Drift with Draft at 22.5. To reproduce it with the CLI, use `render` on the saved scene with `--preset Draft --time 22.5 --format all --aovs none`. For MCP, authorise that scene and any custom preset at server startup. Pass the same scene label, preset, time, format and aovs to `mote_render`, then request the PNG with `mote_output`. The server cannot enumerate the app's preset folder or run Shortcuts. Use the [sequence commands](#animation-queue) or Render Range for resumable work.

## Shortcuts range jobs

Use an animated native snapshot and a saved or built-in preset. Shortcuts keeps the preset's backend, resolution, format and passes. **Start Mote Range** creates a unique `Mote-<UUID>` directory inside a chosen local folder. Use integer Start and End inside the shot. End is inclusive when reached by Step (default 1). Expand for Retries (0–3, default 0) and Keep Going After Errors (default off, up to 32 failures). Confirmation applies above 12 frames or 100 million potential pixel samples including retries. The action returns after setup. Leave the app running to finish.

| Action | Input and result |
| --- | --- |
| Get Mote Render Status | A job from Start, another action or the recent list. Refresh immediately or wait up to 20 seconds. Read State again before assuming completion. |
| Control Mote Render | Pause After Frame or Cancel in the owning app. Resume an unfinished job on the original build and device. Check Status for verification errors after requesting resume. |
| Get Mote Render Frame | An actual completed frame number on the selected step. Returns a verified PNG, or RGBA32F with Raw RGBA on. The preset must have saved that format. |
| Get Mote Contact Sheet | A PNG from the ordinary review reader. Page 1 by default, up to 12 slots per page including unfinished frames. |
| Reveal Mote Render | Selects the output directory in Finder. Keep the range intact for review, image sequences or movies. |

The job exposes Job ID, Scene, Preset, Start, End, Step, State, Frame, Completed, Total, Reused, Failed, Progress (%) and Error. States are running, pausing, paused, cancelling, cancelled, interrupted, failed and complete. Progress counts published frames. Cancellation preserves earlier output. To stop an already returned job, run **Control Mote Render**. Stopping a later shortcut action does not stop the worker.

Each job has a private folder in `~/Library/Application Support/Mote/Shortcut Jobs`. It holds a destination bookmark, job record and, until completion, copies of the scene and preset. To forget a job, quit Mote and remove only its matching ID folder. This loses the ability to resume through Shortcuts. Rendered output remains in the chosen destination. Use local writable directories and keep the same permissions.

For independent automation use the [animation queue](#animation-queue). The matching inputs to CLI `sequence` and MCP `mote_sequence` are scene, preset, start, end, step, retries and keep_going. Use the CLI's own output directory or the MCP session job. An agent cannot browse private Shortcuts jobs, resolve their bookmarks or resume an app job by passing its UUID.

## Render Jobs and workflows

**Render → Render Jobs** (⇧⌘J) lists durable jobs from Mote workflows and Shortcuts. **Drift Review** uses the bundled particle scene, even with a different shot open. **Run Workflow** takes the full current animation and a JSON file. Check the preset, range, dimensions and sample budget in the destination picker. **Start Render** creates a new job in the selected folder. **Done** leaves the job running.

- **Pause** finishes the current frame. **Cancel Job** stops in-flight work. Either keeps published frames. **Pause and Quit** waits for a frame boundary and the final checkpoint. After an unexpected exit, open the same build on the same Mac. **Resume** verifies existing frames before filling gaps. A changed or damaged frame stops recovery. Restore the original or use a new job.
- **Show in Finder** selects the output folder after checking its manifest. **Save Workflow** writes the preset name and range policy. Reusing a workflow resolves the current preset by name. Resume uses the exact saved scene and preset from the original run. Share custom presets separately and check the receiving machine's settings.
- **Range notifications** is off by default. Enable it here and allow macOS notifications if prompted. Both workflow jobs and ordinary **Render Range** runs can send a final status. At 24 frames or more, newly published frames crossing 25%, 50% or 75% also request an update. Verification skips old milestones. Messages contain counts and state only. A force quit can prevent delivery. Turning off the switch stops future requests. System notification settings and Focus affect presentation.
- The list excludes direct exports, **Render Range**, CLI, MCP and host sessions. Resume a regular range with its original folder in **Render Range**. One durable worker can run per Mote process. Pause and cancel from the owning copy.

Use the [Drift Review workflow](../fixtures/Drift-Review.json) with the **Run Mote Workflow** action in Shortcuts. Supply an animated scene, JSON and a folder. It returns the same job entity as **Start Mote Range** and uses the same cost confirmation. Output never comes from the JSON.

```sh
build/mote-render sequence build/app/examples/Drift.mote --workflow fixtures/Drift-Review.json --plan
build/mote-render sequence build/app/examples/Drift.mote --workflow fixtures/Drift-Review.json --output build/drift-review
```

A workflow must contain exactly six fields and fit in 16 KiB. The CLI resolves built-in presets directly. For a custom preset pass its matching file with `--preset`. Explicit render overrides and `--limit` remain available. Combining the workflow with separate range or retry flags is an error.

For MCP use the six fields as arguments of `mote_sequence`, plus an authorised scene. Inspect with `plan` first and omit it to render. For example, with Drift available, request the following plan.

```json
{"scene":"Drift","preset":"Draft","start":1,"end":48,"step":1,"retries":1,"keep_going":false,"plan":true}
```

Use `mote_status`, `mote_pause`, `mote_resume`, `mote_contact_sheet` and `mote_output` with the returned session job. The server cannot authorise notifications or use the desktop's private job store.

## App Shortcuts

Choose **Render → Siri & Shortcuts** (⇧⌘K). Both actions start disabled. The sheet changes each permission immediately. The actions may remain listed when disabled. Both request local device authentication. The [setup guide](https://moterenderer.com/guide/#siri) and [test notes](MAC.md#app-shortcuts-check) distinguish native execution from voice recognition.

- **Preview Mote Favourite**. Choose **Use Current Scene** (⌘Return) in the sheet. The saved version includes the full scene and its current animation time, up to 32 MiB of scene JSON. Leave Free view, exit the region tool and wait for any pending material edits before saving. Choose **Replace** to capture a newer version, or **Remove** to delete the copy. Both ask for confirmation. The preview always uses Draft, 8 spp on Metal, no auxiliary passes, at most 512 pixels along the longest side. It returns an sRGB PNG and a preview for clients that display it. A small film can still be expensive for complex geometry.
- **Check Mote Progress**. Turn on **Allow render status** independently. The result is text and a dialog. A running workspace frame or region reports samples, an app range reports frames, and a Shortcuts range reports state and frame counts. The latest Shortcuts range is summarised when idle. For multiple active ranges select a specific job with **Get Mote Render Status**. Exports have a generic saving message. Use the original job interface for independent CLI, MCP and host renders.
- English phrase templates include “Preview my favourite in Mote”, “Render my preview in Mote”, “Check my render in Mote” and “How is my Mote render going”. Recognition depends on the system and language. These actions cannot replace a favourite, start a batch, resume work, export files or make conversions.

The favourite, thumbnail and status choice live under `~/Library/Application Support/Mote/App Shortcuts`. A copied scene may contain embedded resources. Removing the favourite leaves the source, existing workflow outputs and the status choice alone. The CLI and MCP server have no access through these actions. To reproduce the preview with your own saved shot, use Draft with AOVs off and the same dimensions. For Drift at 22.5 use `render Drift.mote --preset Draft --width 512 --height 288 --time 22.5 --aovs none --format all --output proof` or `mote_render` with the same arguments on an authorised scene.

## Scene inspection

Use **File → Inspect Scene** in the macOS app or **Quick Actions → Inspect in Mote 56** in the [Finder-enabled private preview](MAC.md#finder-quick-action). Select one original local file. The sheet displays the format, size and import route. The initial inspection reads metadata only. Click **Render Preview** for a trusted .mote, PLY or STL up to 8 MiB. The preview reports the original film dimensions, mesh and material counts, actual preview dimensions and elapsed time, including conversion, rendering and display conversion. Animated snapshots use the saved time. PLY and STL use the existing native defaults. **Stop** cancels work. **Render Again** repeats it. **Done** dismisses the inspector without loading a scene. A changed file must be selected again. Other types and larger files use **Open in Mote** for the full workflow.

**Finder handoff.** Launch Preview 56 once. Check **Quick Actions → Customise** for the numbered entry. The **Preview 56** badge above the filename identifies the code running in the panel. **About Mote** only identifies the running app. With **Spiral.ply** or **Spiral.stl**, **Open in Mote** requests the original file in the copy containing the action. Check units, axes and dimensions in the import sheet. **Cancel** keeps the previous render. If the badge is absent, close the older panel and choose the numbered action. **File → Inspect Scene** in the current copy works independently.

This preview uses existing controls. The longest allowed dimensions are 480 × 300, preserving the aspect ratio without enlarging a smaller source. Scale is the minimum of 1, 480 divided by source width and 300 divided by source height. Round each positive dimension to the nearest integer with a minimum of one. For an 800 × 600 scene the corresponding CLI invocation is

```sh
build/mote-render render "Mosaic Study.mote" --width 400 --height 300 --spp 8 --backend metal --seed 42 --aovs none --format raw --output build/inspection
```

With the file registered at startup under a valid scene name, ask for `mote_inspect` to read the snapshot and `mote_render` at those settings. For a model use `mote_import_ply` or `mote_import_stl` with `dry_run` for an import report. Clients can read the linear film. They cannot drive Finder or choose new filesystem paths. The [regression](RESULTS.md#scene-inspection-and-finder) compares each manual preview with both paths.

## Gallery scenes

Launch without a document for **Sunbreak**. Select **Alpenglow** or **Drift** below the film or from the title menu. **Studies** in either location contains the twelve older examples. An explicit document takes priority. Each bundled gallery scene starts at 256 samples per pixel with Fast hit ordering. Choose [Stable](#hit-order) for regression work on overlapping needles. Opening a copy uses the normal document settings. All three are 1024 × 576. Each thumbnail is a smaller render of the same geometry.

In the [illustrated guide](https://moterenderer.com/guide/#first-render), open any of the three renders at 2048 × 1152. Try [changing the forest mist](https://moterenderer.com/guide/#fog-colour), [inspecting the sail](https://moterenderer.com/guide/#render-region) or [scrubbing Drift](https://moterenderer.com/guide/#animation). Run `make guide-frames` to generate all three large PNG and EXR pairs locally. Sunbreak uses 2,048 samples per pixel. The other two use 1,024.

Generate the individual snapshots in a source checkout with Python 3 and the standard library. The example below reproduces the [large forest render](RESULTS.md#preview-32-gallery) and registers all three scenes with the local MCP server.

```sh
make build/mote-render
for name in Sunbreak Alpenglow Drift; do
  python3 fixtures/wild.py "$name" > "build/$name.mote"
done
build/mote-render render build/Sunbreak.mote --width 2048 --height 1152 --spp 2048 --backend metal --seed 42 --output build/sunrise
python3 tools/mote_mcp.py --scene build/Sunbreak.mote --scene build/Alpenglow.mote --scene build/Drift.mote
```

Ask your agent to render Sunbreak at 1024 × 576 with `mote_render`, Metal, 256 spp and seed 42. Set `/medium/extinction` to zero with `mote_edit` and compare at the same settings. For Alpenglow inspect `/materials/0/ior` before changing the interface. For Drift compare frames 1, 24 and 48 using `time`. The [session limits](#mcp) cover all three at the bundled size. To render 2048 × 1152 through MCP, set `--max-pixels 2359296` when starting the server. Keep the existing scene and job limits.

## macOS app

### Workspace, search and support

Use **File → Open Recent** to see up to ten recent documents. Duplicate leaf names show parent folders and each full path is available on hover. Reopening a scene uses the ordinary validation, conversion and unsaved-edit checks. **Clear Menu** clears Mote's recent-document history. Drag a corner or edge to resize. **Window → Window Size** offers Compact, Standard and Large. Below 1060 points the two side panels share a slot. Use ⌘1 or ⌘2 to choose a panel. ⌘3 toggles the examples.

**Edit → Find** (⌘F) searches the outline by partial name, type or group. Sort within folders in scene order, ascending or descending natural name order, or by type. **Find and Replace** (⌥⌘F) previews literal name substitutions. **Organise Scene** edits only selected matching rows. Use Command-click, Shift-click or Select Matches. Check the selection count before applying. Right-click a row to rename or move it. A batch makes one scene undo step. Exit Explore or Render Region and wait for pending validation before bulk editing.

- Use **Move to Group** with a path like `Forest/North`. Each category has a separate hierarchy. **Remove from Group** moves to its root. **Reset Names** restores automatic display names.
- Hide or show whole instances. Show restores the original nonzero mask or 255. Light power actions multiply rectangle emission, sun irradiance or point intensity by 0.5 or 2. Material edits move the base colour of plain diffuse and conductor materials 20% towards black or white. Colour maps, other shader types and particle arrays are excluded. Check animation overrides before rendering a range.
- Every instance, light (including singular `light`) and material accepts optional `label` and `group`. Omission means automatic naming and root placement. Names allow 128 UTF-16 units. Group paths allow up to eight slash-separated components of 64 units each and 256 overall. Use non-empty trimmed text without control characters. Save as .mote and reopen with Preview 46 or newer. Groups have no effect on transforms. Interchange exports do not guarantee any outline metadata.
- **CLI and MCP**. Inspect `mote-render schema` or `mote_describe` with section `snapshot`. In a .mote record set `"label":"Cedar 1","group":"Forest/North"` and run `mote-render validate Scene.mote`. For a revision without those fields pass the following changes to `mote_edit`, then use `mote_inspect` on the returned revision. Use replace for existing fields or remove to reset. Do not change animation IDs.

```json
[{"op":"add","path":"/instances/0/label","value":"Cedar 1"},
 {"op":"add","path":"/instances/0/group","value":"Forest/North"}]
```

**Help → Support & Diagnostics** previews copies of system info, current core render controls and recent full-frame timings, or a session log of up to 100 workspace events. **Copy System Info**, **Copy Render Settings** and **Copy Debug Log** write directly to the local pasteboard. Review the text before sharing. Debug events use elapsed time and predefined states. No Console stream or crash report is collected. **Report a Bug** opens a public GitHub form. **Send Feedback** opens the roadmap. Use the separate private link for suspected security problems. Question marks open online help. The bundled PDF stays available offline.

Build with `make app` and run `open build/Mote.app`. Use `open -a "$PWD/build/Mote.app" fixtures/studio.mote` to open an existing document through macOS. The app has one workspace. The document menu lists recent files and the bundled examples. Drag a supported file from Finder onto the image. A border and filename identify the first file Mote will open. Move out of the window to cancel. Finish any export or open sheet before dropping another scene. The same import and unsaved-edit prompts apply as with ⌘O. A malformed snapshot leaves the previous scene and completed image available.

| Action | Shortcut |
| --- | --- |
| Open a scene | ⌘O |
| Render or restart, cancel | ⌘R, Escape |
| Save Render Preset | ⇧⌘P |
| Toggle outline, inspector, examples | ⌘1, ⌘2, ⌘3 |
| Fit, actual display pixels | ⌘0, ⌘9 |
| Enter or leave Explore, frame object or scene | ⌘4, F |
| Undo, redo view movements or scene edits | ⌘Z, ⇧⌘Z |
| Save scene as, export PNG, export EXR if available | ⇧⌘S, ⌘S, ⌘E |
| Switch light and dark appearance | ⇧⌘L |

### Working with a shot

- **Render** selects Metal or the CPU reference. The display itself requires Metal. The [registry](../src/controls.h) supplies the same seed, sampler, depth, roulette, adaptive and light sampling settings as the CLI. External scenes start at 32 samples per pixel. The bundled still lifes use 1,024 and Studio uses 128. The app enables geometry passes initially. The film keeps the authored frustum when changing resolution. The lock uses the original aspect ratio.
- **Live updates** submits the latest edit after 350 ms of inactivity. Turn it off to make a group of changes before rendering. Undo retains up to 32 edits. Reset restores the original scene and initial settings. The progress count in adaptive mode is a ceiling across pixels. Pilot work contributes time but no beauty samples. The remaining time estimate is for fixed sampling only.
- **Camera** adjusts eye, horizontal field of view, film shift, focus, axial near and far planes and pupil radius. **Selection** edits object translation, material assignment and ray visibility, light position or sun direction, RGB output, sun diameter in degrees, point radius in metres and basic surface properties including diffuse emission. Changes to a shared material affect all its users. The colour picker converts to linear RGB. Glass absorption is per metre. Use the layered build to [edit OpenPBR inputs](#editing-openpbr-materials) and the [MaterialX tools](MATERIALS.md) to author graphs.
- **Image** supports pinch, double click, zoom buttons and dragging a magnified image. Hover to inspect scene-linear RGB. The beauty menu also shows normals, compressed depth and false-colour object and material IDs from the pinhole [geometry passes](#geometry-passes). A click on a finished image with geometry selects the centre-ray object. IDs are local to this scene. Zoom and exposure are display controls. After a second same-size beauty frame, use the split rectangle and drag to compare the previous and current images.
- **Export** writes the last completed beauty, even while a replacement is in progress. PNG uses the standard Reinhard and sRGB preview. EXR uses RGB half and the raw file is little-endian RGBA32F with opaque alpha. Display EV, wipes and auxiliary visualisations stay out of the exports. Click the saved filename to reveal it. A `.mote` copy stores the current [v1 snapshot](#snapshot-v1), including camera and resolution. It omits job settings, history and view state. The purple dot marks unsaved scene edits.
- **Automation** uses that snapshot and the same render settings with the [CLI](#cli) or [MCP](#mcp). Register a saved scene explicitly with `--scene`. The app adds no renderer parameters or network service. MCP works with its own authorised scene catalogue and jobs. It cannot drive a running app window.

### Render Region

With a render visible, choose **Render → Render Region** (⌘5) or the viewfinder. Drag in either direction. Move the box from its centre or resize an edge or corner. Changes and **Clear** have their own Undo and Redo history during the session. Press ⌘R, or enable **Live updates** to rerender after an edit. Escape cancels a render or draft. Use **Done** to leave, or ⇧⌘R to start a full render. Opening a scene, entering Explore, changing frame or changing the base resolution ends the session.

**Match Final** inherits the current shot, sampling and resolution. **Custom** remembers the scale, sample ceiling and noise threshold separately from presets. Choose 1×, 2× or 4× per axis. Noise is in thousandths, with zero for fixed samples. Adaptive rendering inherits pilot and minimum settings, capping the minimum at the region sample limit. Use fixed samples with the shutter. **Context** shows an inlay. After an edit, surrounding pixels may belong to an earlier frame. Use the eye to see the original and **Detail → Actual Pixels** to inspect the new film. Choose a **Region** entry in Export for PNG, linear RGBA or OpenEXR where available. Full-frame export uses the last complete frame.

```sh
build/mote-render render fixtures/solstice.mote --width 480 --height 300 \
  --region 184 64 160 160 --region-scale 2 --spp 512 --seed 42 \
  --aovs geometry --format all --output build/solstice-detail
```

The CLI accepts `--region X Y WIDTH HEIGHT` on `render` and `validate`. Use `mote_describe` section `render_region` and send `region: [184,64,160,160]` and `region_scale: 2` to `mote_validate` or `mote_render`. Choose the usual `spp`, `noise_permille`, `min_spp` and `pilot_spp` controls for this job. The rectangle uses unscaled top-left base pixels and excludes the right and bottom edges. Scale defaults to 1. Scale alone, empty boxes and out-of-bounds requests fail. Each virtual side must fit 16,384 pixels. Base area and scaled selection must each fit 33,554,432 pixels. The MCP session pixel budget applies to the scaled selection.

`region_stats` in validation and job reports gives base dimensions, virtual full dimensions, scaled origin and stored dimensions. In this example `width` and `height` report the 320 × 320 output at (368,128) within 960 × 600. Motion vectors retain virtual full-frame pixel units. Saving an MCP job as a preset keeps the base resolution and omits the box and scale. Single native frames support time and shutter controls. Ranges and host render borders remain separate work. Compare jobs only with corresponding framing. `mote_compare` measures a rectangle within finished images. [Measurements](RESULTS.md#render-region).

### Render presets

The app, CLI and [MCP server](#mcp) share [the same presets](../src/controls.h) and [native validation](../src/preset.h). **Draft** takes 8 samples per pixel, **Balanced** 128 and **Final** 1,024. **Adaptive** has a ceiling of 512 spp, a 16-sample pilot, a 4-sample minimum and a noise target of 35 per mille. All four use Metal, stratification, seed 42, depth 10, roulette from 3, power-weighted light sampling, geometry passes, all available formats and the current scene size. These starting points carry no convergence guarantee.

- Outside Explore, use **Render → Save Render Preset** (⇧⌘P) or **+** to save current settings. Review the filter, radius, seed mode, sampler, lighting, adaptive controls, outputs and backend. **Render → Manage Render Presets** opens the library. See [the illustrated steps](https://moterenderer.com/guide/#presets). Include resolution for a fixed image size. Otherwise the preset keeps the current dimensions. A size change preserves the camera frustum and marks the scene edited. Undo reverses the whole application. **Reset Render Settings** restores the initial options and dimensions while keeping camera, lights and materials.
- **Manage Presets** opens the library. Review settings before applying, import a copy, export a file, replace a saved entry with the current options or delete it. The app keeps up to 64 custom files in `~/Library/Application Support/Mote/Presets/`. Reopening the manager reloads the library and reports skipped files. A saved scene retains its dimensions. Save the job settings separately to reuse them.
- In **Passes**, choose auxiliary data and output formats. **Export → Render Set** creates a new folder with `render.motepreset` and the chosen `frame.*` files from the last completed render. Geometry enables picking. With `format=all`, `aovs=all` and OpenEXR, expect PNG, RGBA, RGB EXR, raw and EXR geometry, and raw and EXR sampling statistics. Without OpenEXR, auxiliary output requires `raw` or `all`. Individual exports remain available. Check **Include the scene and its embedded assets for replay** to add `scene.mote` from that same completed job. The default omits the source. Check rights to any included assets before sharing.

From the repository root, compose, inspect and use a preset as follows.

```sh
build/mote-render preset "Dailies" --preset Adaptive --spp 128 --min-spp 16 --aovs all >build/Dailies.motepreset
build/mote-render preset-check build/Dailies.motepreset
build/mote-render validate fixtures/studio.mote --preset build/Dailies.motepreset
build/mote-render render fixtures/studio.mote --preset build/Dailies.motepreset --spp 64 --output build/review
```

Use a fresh output directory. Explicit flags take precedence regardless of their position. Use `--width` and `--height` together, or `--scene-size` to ignore stored dimensions. Without a base the CLI starts from [render defaults](#render-controls) including `format=images` and `aovs=none`. A version 1 `.motepreset` is a JSON object with exactly `version`, `name` and `settings`. Use a nonempty name of at most 64 UTF-16 units without control characters or surrounding whitespace. New presets include 13 non-size controls. Earlier version 1 files may omit `hit_order` and load as `fast`. The size pair remains optional. The file limit is 16 KiB. The preset cannot set scene paths, output destinations, display exposure or camera transforms.

MCP advertises the catalogue through `mote_info.presets` and the schema via `mote_describe` with `section=preset`. Clients use labels. The operator can pin read-only files at startup using repeated `--preset` flags. Saving is session-only unless the operator grants read, create, replace and delete access to `*.motepreset` files in an existing dedicated directory.

```sh
mkdir -p build/mcp-presets
python3 tools/mote_mcp.py --scene fixtures/studio.mote --preset build/Dailies.motepreset --preset-store build/mcp-presets
```

Example tool arguments in order, using the completed job number returned by `mote_render` in place of `1`.

| Tool | Arguments |
|---|---|
| `mote_preset` | `{"action":"list"}` |
| `mote_preset` | `{"action":"save","name":"Review","base":"Dailies","settings":{"spp":64},"dry_run":true}` |
| `mote_preset` | `{"action":"save","name":"Review","base":"Dailies","settings":{"spp":64}}` |
| `mote_preset` | `{"action":"inspect","name":"Review"}` |
| `mote_validate` | `{"scene":"studio","preset":"Review","scene_size":true,"seed":7}` |
| `mote_render` | `{"scene":"studio","preset":"Review","scene_size":true,"seed":7}` |
| `mote_status` | `{"job":1}` |
| `mote_preset` | `{"action":"save","job":1,"name":"Review","replace":true}` |
| `mote_preset` | `{"action":"remove","name":"Review","dry_run":true}` |

`inspect` returns a portable `document`. Supply that whole object to `save`, or use a new name and partial `settings` over a `base`, completed `job` or MCP defaults. Use `scene_size:true` to omit dimensions. Changing a saved preset requires `replace:true`. Remove `dry_run` from the last call to delete it. Built-ins and pinned files are immutable. Jobs freeze resolved settings and preserve their own scene revision. A later replacement or deletion leaves the job unchanged.

Use one writer per directory. The server loads up to 64 saved files at startup and rejects invalid files, symlinks and duplicate names in the store. It checks for changed file contents before replacement or deletion. There is no live directory synchronisation or interprocess locking. MCP has no automatic access to the app library.

### Editing OpenPBR materials

In a [layered build](MATERIALS.md), choose an OpenPBR material in the outline. Nine groups expose the 41 registered inputs. Enter linear RGB values, use the colour picker, set a scalar or flag, or override a geometric direction with a nonzero vector. Reset an authored literal to use the renderer default. Changes affect all users of the material. A short batch of changes is checked on a worker before it enters the undo history. A render request during validation waits for the result. Invalid edits leave the previous scene and film intact.

Linked inputs display the node name. For Mote’s glTF multiply nodes the base colour, metalness and roughness controls change the texture multiplier. For example, on the Cards fixture use `mote_edit` with `{"op":"replace","path":"/materials/0/nodes/tint/inputs/in2","value":[0.06,0.34,0.78]}` in `changes`. Use `/materials/0/inputs/coat_weight` to add or replace a literal. Other graph connections are read-only in this inspector. Use the [graph tools](MATERIALS.md) for rewiring.

### Explore

Click **Explore** or press ⌘4. During a render, choose **Keep Rendering** or **Stop & Explore**. Stopping discards the unfinished samples. Returning keeps the last completed film. Start a new render to sample again. Choose **Orbit**, **Pan** or **Dolly** and drag the image. Pinch to dolly. The inspector shows a reference to the last completed render, precise steps, eye position and focus. **Reset view** starts again at the render camera. Click an object in the settled preview or outline, then press **F** or double-click to frame it. **Entire scene** fits visible mesh bounds. This uses original mesh points before displacement. No light geometry enters the bounds.

The preview uses Metal even with CPU selected for final rendering. It caps the longer side at 640 pixels, takes two samples per pixel during motion and refines to 256 when stationary. The time in the footer measures the latest update through UI publication. Geometry picking resumes at 32 samples. **Return** or Escape restores the render and image transform. **Use View** applies a moved camera in one undoable edit and respects Live updates. An unchanged view adds no camera edit. **Set & Render** (⌘R) applies it and renders immediately. Exports still use the completed film or the committed camera.

**View history.** Rotate the image and release. Choose **Edit → Undo Orbit** (⌘Z) or **Redo Orbit** (⇧⌘Z). The buttons are at the top of the Explore inspector. Hide the inspector with ⌘2 to move them into the toolbar. Each drag, pinch, fine adjustment, framing action or **Reset view** takes one step if it changes the pose. A new move replaces any undone moves. Explore remembers up to 32 steps until you leave.

**Scene history.** Before the first move, the Edit menu and shortcuts still act on the scene. Once you move, the shortcuts stay with view history until you leave Explore, even if you undo every move. A focused text field keeps its own shortcuts. To restore a material at the current angle, choose **Undo Hair** or **Redo Hair** in the **Scene** row at the bottom of the inspector. Other scene edits use **Undo** and **Redo** in that row. These actions rebuild the preview without clearing view history. **Last render** remains the last completed camera image. With **Live updates** enabled, leaving Explore after a scene change refreshes that image. Otherwise, choose **Render** to update it.

On an unchanged scene, camera motion reuses prepared buffers and resets accumulation. The [benchmarks](RESULTS.md#camera-only-restarts) separate this saving from Metal kernel time. Camera-dependent refinement and displaced geometry require new setup.

### 3D Studio import

Open a trusted `.3ds` file via ⌘O, a file drop or the command below. Review the 480 × 300 preview, mesh counts, warnings, diffuse maps and physical dimensions. File conventions vary. Compare the size in metres against a known measurement since the fitted camera can mask a scale change. Adjust scene settings and use the link button to choose an opaque RGB PNG. **Reset** clears overrides. **Import Scene** accepts the previewed conversion, then renders at 960 × 600 and 32 samples per pixel. Cancel or a failed conversion leaves the previous scene alone. **Reimport 3D Studio** in the title menu starts again from disk. Export a `.mote` copy to preserve the geometry, inline pixels and camera. Source labels, import choices and warnings stay outside snapshot v1.

```sh
python3 fixtures/fold.py build/models
open -a "$PWD/build/Mote.app" build/models/fold.3ds
build/mote-render import-3ds build/models/fold.3ds --report > build/fold-report.json
build/mote-render import-3ds build/models/fold.3ds --view front --relink 0 build/models/maps/grid.png > build/fold.mote
build/mote-render navigate build/fold.mote --frame selection --target 0 --yaw 25 --pitch -12 --pan-x .03 --pan-y -.04 --dolly .92
python3 tools/mote_mcp.py --scene build/models/fold.3ds --texture srgb build/models/maps/grid.png
```

**Conversion.** `validate` and `render` accept `.3ds` directly with defaults. `import-3ds` prints a native snapshot. With `--report` the output has `snapshot` and `report` including effective settings, master scale, metres per unit, bounds, source counts, object and material labels, map statuses, skipped records and warnings. For [MCP](#mcp), `mote_info` identifies the origin as `3ds_snapshot`. Only operator-selected models are available. The session freezes the source and successfully resolved relative images at startup. The 8 MiB converted snapshot limit applies. Changes on disk require restarting the service.

| CLI option | Choices in order, default first | Meaning |
| --- | --- | --- |
| `--units` | `m`, `cm`, `mm`, `in`, `ft` | Source unit in metres |
| `--scale-mode` | `multiply`, `divide`, `ignore` | Apply the file scale directly, apply its reciprocal or use the selected unit alone |
| `--up-axis` | `z`, `y` | Convert Z-up to Y-up or keep Y-up |
| `--coordinates` | `world`, `local` | Keep editor-space positions, or interpret vertices relative to the object basis |
| `--view` | `perspective`, `front`, `top` | Fit a perspective camera from the chosen direction and orient two area lights |
| `--textures` | `relative`, `ignore` | Read contained diffuse PNGs or use untextured colours |
| `--relink INDEX PNG` | Omit or repeat for distinct maps | Substitute an original material's map by zero-based index. Requires relative mode |

**Navigation.** `navigate` reads a `.mote` file and prints `camera` and `settings`. Use the returned camera in the scene before rendering. `--frame keep` preserves the pivot, `scene` fits the scene, and `selection` requires `--target` with a visible zero-based instance. Fitting clears film shift. Yaw (±360°) and pitch (±180°) orbit about camera up then right. Pan X and Y move up to ten frame widths and heights at the pivot, positive to the right and up. Dolly multiplies distance by 0.01–100. The defaults are zero rotation and pan and unit dolly.

**MCP example.** Call `mote_import_3ds` with `{"scene":"fold","view":"front","relink":[{"material":0,"texture":"grid"}],"dry_run":true}`. Omit `dry_run` to publish a revision. Every reconversion starts at the original model. Relinks require operator-supplied sRGB PNG names. Pass the returned revision to `mote_navigate`, for example `{"scene":"fold","revision":1,"frame":"selection","target":0,"yaw":25,"pitch":-12,"pan_x":0.03,"pan_y":-0.04,"dolly":0.92}`. Send its new revision to `mote_render` or use `dry_run` on navigation to inspect the camera only. Revision 0 keeps the default conversion.

**Limits.** Static triangle meshes, one UV set, smoothing masks, per-face diffuse assignments and one diffuse PNG per material. Nonlinear diffuse colours and maps assume sRGB. Unresolved maps fall back to the colour. Automatic paths stay inside the source directory and exclude symlinks, absolute paths and traversal. The importer reports skipped chunks and replaces authored cameras, lights and legacy shading. No keyframe hierarchy, animation, legacy specular or transparency, map transforms or JPEG input. Limits include a 32 MiB source, 100,000 chunks, 4,096 source meshes and materials each, 300,000 vertices, 250,000 triangles, 16,384 material parts, 1,048,576 aggregate texels and the renderer's validation limits. See [design](DESIGN.md#static-3d-studio-conversion) and [fixture coverage](RESULTS.md#explore-and-3d-studio).

### OBJ and glTF import

When comparing the portable app to a layered development build, select `native` in the glTF importer on both or render the same exported native snapshot. Their defaults can produce visibly different materials. See [the Cards comparison](RESULTS.md#portable-motion-check).

Open a trusted `.obj`, `.gltf` or `.glb` with ⌘O or drop it into the window. The sheet shows a 32-sample Metal preview, dimensions in metres, mesh and material counts, triangles including instances, map status and warnings. **Import Scene** uses the previewed data. **Reset** restores conversion defaults. Cancel keeps the current document. If the model opened at launch, cancelling brings up Atelier. **Reimport** in the title menu rereads the original model with fresh defaults. Save a `.mote` copy to keep the converted scene and its image data.

```sh
python3 fixtures/interchange.py build/models
open -a "$PWD/build/Mote.app" build/models/Galleria.glb
build/mote-render import-obj build/models/Arcade.obj --normals authored --report > build/arcade.json
build/mote-render import-gltf build/models/Galleria.glb --view camera > build/elevation.mote
build/mote-render render build/elevation.mote --spp 256 --output build/elevation
build/mote-render validate build/models/Cards.gltf
python3 tools/mote_mcp.py --scene build/models/Arcade.obj --scene build/models/Cards.gltf --scene build/models/Galleria.glb --texture srgb build/models/maps/info.png --texture raw "build/models/maps/grid A.png"
```

`validate` and `render` accept the original files with default settings. Use `import-obj` or `import-gltf` for a custom conversion. Standard output is the native snapshot. Add `--report` for an object containing `snapshot` and `report`. The report includes effective settings, scale, bounds, source labels, geometry counts, material names, dependencies, map slots, warnings and skipped data. Use `build/mote-render schema` or `mote_describe` with `import_obj` or `import_gltf` for choices supported by this build.

| CLI option | MCP field | Meaning |
|---|---|---|
| `--units` | `units` | `m` by default, also `cm`, `mm`, `in` or `ft`. glTF specifies metres. Use an override only to correct a source |
| `--up-axis` | `up_axis` | `y` by default or `z` for Z-up files |
| `--view` | `view` | Fitted `perspective` by default, `front` or `top`. glTF also accepts `camera`. Missing perspective data gives an error |
| `--camera N` | `camera` | glTF and GLB only. With `--view camera`, zero picks the first perspective pose. Positive indices select one of up to 4,096 entries in `report.cameras`. The active index is `report.selected`. Fitted views require zero |
| `--textures` | `textures` | `relative` loads supported local and embedded maps. `ignore` uses constant values |
| `--normals` | `normals` | OBJ only. `authored` keeps explicit normals and uses smoothing groups where absent. `smooth` averages shared vertices and `flat` uses face normals |
| `--colour-space` | `colour_space` | OBJ only. MTL `Kd` defaults to `linear`. Use `srgb` for encoded numbers |
| `--uv-transform` | `uv_transform` | glTF only. `source` applies KHR_texture_transform placement, `identity` keeps the selected UV set and bypasses its transformation |
| `--shading` | `shading` | glTF only. `openpbr` is the default when built. Otherwise `native` approximates constant metalness and roughness. `diffuse` uses base colour only |
| `--relink INDEX FILE.png` | `relink` | Colour slot. Repeat once per zero-based material with a colour map |
| `--relink-packed INDEX FILE.png` | `relink_packed` | glTF OpenPBR only. Replace a packed metallic-roughness map using raw data |

**MCP workflow.** Each `--scene` registers the file stem and freezes its resolved assets. `mote_info` reports `obj_snapshot` and `gltf_snapshot` origins. glTF and GLB use the same tool. Example calls for the catalogue above are

- `mote_import_obj` with `{"scene":"Arcade","normals":"flat","view":"top","dry_run":true}`
- `mote_import_gltf` with `{"scene":"Galleria","view":"camera"}`
- `mote_import_gltf` with `{"scene":"Cards","view":"camera","camera":2,"dry_run":true}`
- On a layered build, `mote_import_gltf` with `{"scene":"Cards","shading":"openpbr","relink":[{"material":0,"texture":"info"}],"relink_packed":[{"material":0,"texture":"grid A"}]}`

Only operator-registered PNG labels for the matching role are offered. `dry_run` returns diagnostics without a revision. Otherwise use the returned revision with `mote_inspect`, `mote_navigate` or `mote_render`. Every import branches from the original file. Revision zero keeps the default conversion. These calls work on the private catalogue, independently of open app windows.

**Large OBJ in Preview 24.** The app opens the native sheet regardless of file size. To opt into external evaluation, select **Use Blender instead** and then **Load Preview**. For native CLI and MCP use `import-obj` and `mote_import_obj` as above. The [Ripple guide](https://moterenderer.com/guide/#wavefront) shows the sheet. Generate the example with `python3 fixtures/ripple.py build/mesh-examples`. In the Mote Scene launcher choose `Ripple.obj`. Only the operator supplies filesystem paths.

The native OBJ source limit is 1 GiB, with 32 million physical lines, 64 KiB per logical line, eight million positions, twelve million positions and normals combined, eight million texture coordinates, eight million smoothing entries and eight million triangles before removing collapsed ones. Limits also apply to polygon complexity, the 512 MiB decoded arrays and the 256 MiB snapshot. Each import must fit memory. The manual MCP option `--max-scene-mib` changes the 8 MiB session budget up to 256 MiB. It applies to converted snapshots, independently of source size. MCP freezes the source and consumed local dependencies at launch, verifies the snapshot by reimporting and allows 180 seconds per OBJ conversion.

In `--report` or MCP read `reader`, `source_bytes`, `packed`, `dimensions_m` and `polygons`. `triangles` counts surviving triangles. `skipped_polygons` counts invalid boundaries, `warped_quads` counts nonplanar quads split on the shorter diagonal after a projected edge crossing, and `discarded_triangles` counts collapsed triangles. Check warnings for possible holes. Invalid indices, malformed numbers, excess work or no surviving faces fail the import. Check the exact `mtllib` filename when a material library is missing. To repair an individual image, use **Relink PNG**.

**Wavefront scope.** Polygonal OBJ supports independent position, UV and normal indices including negative references, simple concave polygons up to 1,024 corners, object or group labels, smoothing groups and material assignments. Put `mtllib` before the faces. MTL handles `Kd`, `map_Kd` relative to the library, quoted filenames and `-clamp on|off`. Use diffuse shading. Free-form geometry, vertex colours, map transforms, opacity, bump and legacy specular parameters are outside this subset.

**glTF 2.0 scope.** Load static triangles, strips and fans from the default scene, transformed nodes, repeated meshes, one UV set, a perspective camera on request, and metallic-roughness factors. Read local `.bin` buffers, GLB chunks, Base64 data and image views. In OpenPBR mode the packed map supplies green roughness and blue metalness. The [design notes](DESIGN.md#model-interchange) describe the approximations. Both formats supply a fitted camera by default and two area lights. The near and optional far planes follow the source unit scale. Orthographic cameras, authored lights, animation, tangent normals, occlusion, emissive and alpha modes, vertex colours and other optional extension semantics are omitted. Unsupported required extensions, sparse accessors, skins and morph targets are rejected. Unsupported image maps may fall back to constants. Inspect warnings and the skipped list before accepting.

**Budgets.** Automatic references must stay below the source directory. Absolute paths, parent traversal, symlinks and network resources are excluded. Use opaque RGB8 PNG or JPEG for source maps and opaque RGB8 PNG for replacements. Allow up to 512 external files of at most 32 MiB each, 64 MiB in total, 1,048,576 decoded texels and 16,384 parts or instances. The glTF and GLB budgets include 32 MiB per source, 64 MiB each for declared buffers and extracted image data, 300,000 vertices, 250,000 unique triangles and four million triangles after instancing. Native scene, graph and MCP limits still apply. The default 8 MiB MCP snapshot limit can be reached much earlier because pixels are serialised to JSON. See [measured coverage](RESULTS.md#obj-and-gltf-interchange).

**Texture placement.** Source applies glTF scale, rotation in radians and offset to active base-colour and metallic-roughness maps. The latter requires OpenPBR. An extension’s `texCoord` overrides the slot index. Choose one shared set between `TEXCOORD_0` and `TEXCOORD_7` per primitive. Independent transforms are allowed. Mixed active sets and a missing selected set fail. Check each map’s `placement` in the import report. With `mote_import_gltf` use `{"scene":"Cards","uv_transform":"identity"}` to create a revision with untransformed coordinates. The source stays available at revision zero. In a layered material with authored placement, inspect nodes `albedo_scale`, `albedo_rotate`, `albedo_offset` and their `packed_` counterparts. `mote_edit` can replace the scale vector, clockwise degrees or converted offset (x, 1−y) in those nodes. Native colour placement is baked into the primitive’s `st` coordinates.

### Native FBX

Drop a trusted ASCII or binary `.fbx` into the Mac app. **Native FBX** starts automatically. Choose **Frame scene** or a perspective camera. Check the metre bounds, materials, lights and missing maps. **Lighting → Daylight** adds a fixed sun and sky in place of source lighting. **Source** supports up to 64 point and directional lights with approximate intensity. The soft **Preview** light is the default. FBX carries static meshes, transforms, material slots, the first UV set and valid corner normals. Mapped uses diffuse colours and supported colour images. Solid removes maps and Clay gives neutral surfaces. A layered build also offers approximate OpenPBR base colour, roughness and metalness. No animation, skinning, shader graphs, transparency, camera shifts, clipping or exact DCC lighting.

A volume can export as an opaque box. **Camera box** appears when the camera is inside a detected local box. Keep preserves geometry. Hide omits the enclosing boxes for that view. The choice resets on camera changes. Check the object warning before hiding real rooms. The preview and saved scene use the visible placements. Bounds and stored mesh counts describe the source. Only simple eight-vertex boxes with six quad sides or triangulated equivalents qualify.

```sh
python3 fixtures/arcade.py build/Arcade.fbx
build/mote-render import-scene build/Arcade.fbx --report >build/Arcade.moteimport
build/mote-render import-scene build/Arcade.moteimport --lighting daylight --enclosure hide >build/Arcade.mote
build/mote-render render build/Arcade.mote --spp 32 --seed 42 --output build/arcade-frame
python3 tools/mote_mcp.py --scene build/Arcade.fbx
```

Direct `validate` and `render` use default import settings. Keep the default `--report` archive for variants. The MCP origin is `fbx_snapshot`. Call `mote_import_scene` with `{"scene":"Arcade","enclosure":"hide","lighting":"daylight","dry_run":true}` to inspect `enclosing_objects`, `missing_maps`, `stored_triangles` and `visible_triangles`. Repeat without `dry_run` to publish a revision. The server reads the original only at startup. Reports list the first 512 placements on large imports. Increase `--max-scene-mib` above 8 for larger snapshots, up to 256. The Scene bundle uses the default budget.

The native reader accepts up to 2 GiB of FBX, 262,144 placements, 4,096 materials and 32 million triangles with sharing. The snapshot still has to fit the 256 MiB JSON and 512 MiB packed array expansion budgets. Use embedded or contained relative opaque RGB8 PNG/JPEG colour maps, up to 32 MiB each, 64 MiB input and 4,194,304 texels total. No absolute file lookup, parent traversal, symlinks or remote textures. Unavailable maps retain constant colours. Large source files can still use several GiB during import. Save a .mote copy for lower-cost reopening.

### Native PLY and STL

Preview 23 and `make app` open trusted static polygon files directly. No external reader is required. Width X, Height Y and Depth Z below the preview refer to the transformed model in metres. Change **Units** and **Up axis** before accepting. The camera automatically reframes, so use these measurements to check physical scale. With either reader, choose **Perspective**, **Front** or **Top**. Expect a neutral diffuse material and two studio lights. The [guide](https://moterenderer.com/guide/#polygon-import) shows both workflows.

| Option | PLY | STL |
|---|---|---|
| Units | `m` by default | `mm` by default |
| Up axis | `y` by default | `z` by default |
| Normals | `authored` vertex normals where present, otherwise flat. Also `smooth` or `flat` | `flat` by default, or `smooth` across exactly equal positions |
| Encoding | PLY 1.0 ASCII and binary, little or big endian | ASCII or little-endian binary |
| Geometry | Indexed polygons with 3–1,024 corners. Primary vertex UVs from u/v, s/t or texture_u/texture_v | Triangle faces with winding from the vertices. Multiple solids become one mesh |

Both readers accept `m`, `cm`, `mm`, `in` and `ft`, plus `y` or `z` up. The defaults are assumptions because the model may use another convention. Smoothing averages adjacent triangle normals by area. It can soften sharp edges. PLY colour and additional properties, face-varying UVs, texture references, point clouds and nonstandard STL colours are unsupported. Look for skipped properties, ignored facet attributes or conflicting normals in the report. Files must be at most 32 MiB with up to 300,000 points and 250,000 triangles. Invalid indices, degenerate triangles and truncated records are errors. For an explicit alternative, click **Use Blender instead** and then **Load Preview**, or use `import-scene` or `--blender-scene` with Blender installed.

```sh
make build/mote-render
python3 fixtures/spiral.py build/mesh-examples
build/mote-render import-ply build/mesh-examples/Spiral.ply --normals smooth --report
build/mote-render import-stl build/mesh-examples/Spiral.stl --normals smooth > build/vase.mote
build/mote-render render build/vase.mote --backend metal --spp 32 --output build/spiral-render
python3 tools/mcp_config.py json --scene build/mesh-examples/Spiral.stl
```

`validate` and `render` on the mesh file use defaults. `--report` returns a snapshot and report with `dimensions_m` (width, height, depth), bounds, encoding, settings, counts and warnings. A plain import writes just the .mote snapshot. For MCP, use a unique file stem per registered scene. The Scene launcher and `--scene` select the native reader. The origin is `ply_snapshot` or `stl_snapshot`. Call `mote_import_stl` with `{"scene":"Spiral","dry_run":true}` to check `dimensions_m.height`. Then send `{"scene":"Spiral","normals":"smooth"}` and pass the returned revision to `mote_render`. Use `mote_import_ply` for the PLY file. Each conversion starts from the session's frozen original. See [controls and timings](RESULTS.md#native-ply-and-stl).

### OpenVDB import

Use a trusted local .vdb file. [Build the optional reader](DEPENDENCIES.md#openvdb-reader) with `make openvdb`, then run `make build/mote-render`. Keep `mote-vdb` next to the CLI or build the Mac app with `WITH_VDB=1`. [Preview 56](https://moterenderer.com/guide/#openvdb) waits for **Load Preview**. The Finder inspector shows file details and opens the app. Neither path requires Blender.

```sh
make build/vdb-fixtures
build/vdb-fixtures build/guide-cache
build/mote-render import-vdb build/guide-cache/Plume.vdb --report
build/mote-render import-vdb build/guide-cache/Plume.vdb --grid "thin smoke" --sampling exact --units cm --up-axis z --view front > build/veil.mote
build/mote-render render build/guide-cache/Nimbus.vdb --backend metal --spp 128 --output build/cloud
python3 tools/mote_mcp.py --scene build/guide-cache/Plume.vdb
```

| Option | Default | Meaning |
|---|---|---|
| `--grid` | `density` | Exact field name, 1–128 UTF-16 units, no control characters. A missing name lists available grids. |
| `--sampling` | `fit` | Average each axis above 64 cells to 64. `exact` rejects reduction. Both store float32 densities in a local box. |
| `--units` | `m` | Metres per source unit using m, cm, mm, in or ft. Applies to position and voxel dimensions. |
| `--up-axis` | `y` | Keep Y up or choose z to map (x,y,z) to (x,z,−y). |
| `--view` | `perspective` | Fit the world bounds from perspective, front or top. |

Plain output is a validated .mote document. With `--report` the result contains `snapshot` and `report`. Check `grids`, `grid`, `settings`, `value_type`, inclusive `index_bounds`, metre `bounds`, `center`, `size`, XYZ `rotation`, `reflected`, `active_voxels`, `active_tiles`, `source_resolution`, `resolution`, `peak`, `reduced` and warnings. An active cell can have zero density. The app shows source occupancy and world dimensions. Open the converted scene and use **Fog** to edit the medium. A hidden box supplies geometry for framing. The camera, lighting and extinction are starting settings chosen by Mote.

For MCP, register a file using `--scene`. If the field has another name, pass `--vdb-grid "thin smoke"` at startup to select that initial field for all registered volumes. The Scene extension uses density as the grid name and supports [optional initial light fields](#openvdb-light). Ask `mote_describe` for `import_vdb`, then call `mote_import_vdb` with `{"scene":"Plume","grid":"thin smoke","sampling":"exact","up_axis":"z","units":"cm","view":"front","dry_run":true}`. Remove dry_run to publish a revision. Every import starts from the frozen source with registry defaults for omitted fields. `mote_inspect` pages the snapshot and `mote_edit` can replace `/medium/density/scale` when present or add it otherwise. The session snapshot cap is separate from the file cap.

Choose standard float or double scalar grids for density, temperature and flame, and a Vec3S or Vec3D grid for velocity. All grids need zero background and zero inactive values. Use a fog or unclassified grid class. Only vectors can also be staggered. Level sets, shear, non-finite samples and nonlinear transforms fail explicitly. Density is in 0–16. Fit conserves integrated density before rounding and can change transmittance along individual rays. See [limits and implementation](DESIGN.md#openvdb-conversion) and [measurements](RESULTS.md#openvdb-channels-and-sequences).

### OpenVDB sequences

In the [app](https://moterenderer.com/guide/#vdb-motion) load a trusted file to discover its grids. In **Fields** choose optional temperature and flame channels. In **Motion** select velocity and check the layout. A unitless heat channel can trigger a Kelvin warning until you select **Normalized**. In **Timing** add samples together in filename order, check **File order** and adjust the rate and spacing. **Clear** returns to the first file. Each selection appends in numeric filename order. The first file stays first, even if later names sort before it. The CLI takes repeated `--next` options in command order.

```sh
build/mote-render import-vdb build/guide-cache/Cinder-01.vdb \
  --temperature-grid temperature --temperature-mode normalized --strength 2 \
  --velocity-grid vel --frame-step 4 --next build/guide-cache/Cinder-02.vdb \
  --next build/guide-cache/Cinder-03.vdb > build/Cinder.mote
build/mote-render evaluate build/Cinder.mote --time 4.5 > build/Cinder-still.mote
```

| Option | Default | Meaning |
|---|---|---|
| `--temperature-grid` | omitted | Aligned scalar grid. Zero is dark. Missing heat in a density cell is zero. |
| `--temperature-mode` | kelvin | Direct 1000–12000 K or normalized for a linear mapping of positive inputs up to 1. |
| `--kelvin-min`, `--kelvin-max` | 1200, 3200 | Increasing integer endpoints in 1000–12000 K for normalized input. |
| `--strength` | 0.25 | [Thermal strength](#thermal-emission), 0–256. |
| `--flame-grid` | omitted | Distinct 0–1 scalar field multiplying thermal light before Fit. Missing mask samples are zero. |
| `--flame-kelvin` | 3000 | Integer 1000–12000 K with a flame mask alone. Omit when using a temperature grid. |
| `--velocity-grid` | omitted | Aligned velocity grid. Missing samples contribute zero. |
| `--velocity-layout` | auto | Follow the grid class per file. Force centered for cell centres or staggered for opposite face averages. |
| `--velocity-units` | world | Source length units per second or index for **source** voxels per second. Local components after conversion must be within ±1 million m/s. |
| `--velocity-scale` | 1 | Signed multiplier in −100 to 100. Zero disables advection. |
| `--start-frame`, `--fps` | 1, 24 | First frame and rate. Accept 24, 25, 30, 48, 50, 60 and 24000, 30000 or 60000 over 1001. Endpoints must be within ±1 million frames. |
| `--duration` | 25 | Single velocity sample only. Count 1–10000 frames including the first. |
| `--frame-step`, `--interpolation` | 1, linear | Sequence only. Space samples by 1–10000 frames. Linear blends the transported keys. Hold transports the preceding sample alone. Both support fractional time. |

For MCP start the server with one `--scene FIRST.vdb` and repeat `--vdb-next FILE.vdb` for each additional sample. Other non-VDB scenes can share the session. All VDB files are frozen at startup. Only the operator chooses paths. The one-file MCPB can use the same channel controls. For large imports select a suitable `--max-scene-mib` at launch. Ask `mote_import_vdb` with `{"scene":"Cinder-01","temperature_grid":"temperature","temperature_mode":"normalized","strength":2,"velocity_grid":"vel","frame_step":4,"dry_run":true}`. Check common `grids`, the first grid's statistics and `frames` for each key time, occupancy, density peak, representative peak kelvin and speed before velocity scale. Omit dry_run to commit the revision.

For the [Beacon example](https://moterenderer.com/guide/#vdb-fields) choose `--flame-grid flame --velocity-grid vel --velocity-layout auto`. Add `--flame-kelvin 2400` for a fixed colour or `--temperature-grid temperature --temperature-mode normalized` for varying heat. MCP uses flame_grid, flame_kelvin and velocity_layout. Use scalar_grids and vector_grids for candidate names common to all files. These lists check metadata only. Each frames entry reports velocity_tag (the file convention) and velocity_layout (the resolved choice) when velocity is selected, and peak_flame over the sampled support when a mask is selected. Fields are baked to cell velocities and linear radiance. Reimport to change the original layout or mask.

All samples share one index transform. By default only smoke emits and active density sets the shared bounds. [Independent light](#openvdb-light) extends the bounds. Faces just outside the smoke can affect the adjacent occupied cell. Empty density samples are valid within a nonempty sequence. Use at most 16 files of 32 MiB each, 128 MiB total, 256 source cells per axis and 524,288 output cells across all keys. The helper also enforces leaf, visit, output and resident memory budgets. Only one sample’s auxiliary trees are decoded at a time. All density trees and the [full client snapshot](RESULTS.md#openvdb-sequence-memory) still need to fit. There is no directory search, sparse streaming, volume export or automatic simulation unit detection.

### OpenVDB light

[Corona walkthrough](https://moterenderer.com/guide/#vdb-light) · Preview 56. In **Fields** choose a temperature or flame grid. **Weighting → Density** is the default. **Independent** integrates linear RGB per metre and includes active cells in all chosen scalar grids across the shot. A density grid must exist but may be empty. Enter field names in Fields before Load Preview for empty smoke. In the example use **Kelvin**, **Front** and **Strength** 4.

```sh
make openvdb
make build/mote-render build/vdb-fixtures
build/vdb-fixtures build/guide-cache
build/mote-render import-vdb build/guide-cache/Corona.vdb --view front \
  --temperature-grid temperature --flame-grid flame --weighting independent --strength 4 > build/Corona.mote
python3 tools/mote_mcp.py --scene build/guide-cache/HaloClear.vdb \
  --vdb-temperature-grid temperature --vdb-flame-grid flame --vdb-weighting independent
```

The MCP server accepts these initial field options with one VDB scene, including a sequence. Use `--vdb-temperature-mode normalized` for unitless heat. Mote Scene can start with independent lighting when you supply an optional temperature name in kelvin or a flame mask name. Leave both blank for the original density import. For custom mapping or sequences, use the manual server. Each `mote_import_vdb` request starts from registry defaults, so repeat all desired fields. Try this dry run, then remove dry_run to keep the new revision.

```json
{"scene":"HaloClear","temperature_grid":"temperature","flame_grid":"flame","weighting":"independent","strength":4,"view":"front","dry_run":true}
```

Expect `report.light_only_cells` to be 2. This counts emitting output cells with zero density **before** Strength. The top level describes the first sample. Check `report.frames` for each key and `report.settings.weighting` for the selection. Runtime `medium_stats` reports the evaluated pose. `active_voxels` still describes the source density tree alone. A temperature with zero flame mask contributes no independent light. An exact, unmasked temperature remains editable. Masking or Fit reduction bakes linear RGB. Reimport to change the original weighting, mask or mixing.

Velocity never expands the box. Light can move through clear cells and leave the domain. Fit rejects a glowing destination that combines contributing cells with different velocities. Supply a smaller span or omit velocity. A larger box also changes the fitted camera and preview extinction. Match these settings for transport comparisons. See [conversion](DESIGN.md#openvdb-light-preservation) and [results](RESULTS.md#openvdb-light).

For a dressed example after generating the caches, run `python3 fixtures/eclipse.py > build/Eclipse.mote` and open [Eclipse](RESULTS.md#eclipse). In MCP register the saved scene, render revision 0, then use `mote_edit` with `{"scene":"Eclipse","changes":[{"op":"replace","path":"/medium/temperature/weighting","value":"density"}]}`. Compare the new revision with the original using matching render settings. This keeps the camera and imported fields fixed while changing final emission.

### Native Alembic

With `make alembic` and `make build/mote-render`, the CLI and server can open trusted Ogawa polygon caches. In Preview 56 or `make WITH_ALEMBIC=1 app`, open or drop a .abc file. **Start**, **Middle** and **End** choose times within the reported interval. Enter a time in seconds and press Return. Change units, up axis, normals and fitted camera before **Import Scene**. **Reset** goes back to the initial pose. Save a .mote copy to keep the selected pose independently of the cache.

```sh
build/mote-render import-abc Sail.abc --report
build/mote-render import-abc Sail.abc --seconds 0.25 --view front --units m --up-axis y --normals authored > build/sail.mote
build/mote-render render build/sail.mote --backend metal --spp 32 --output build/sail-test
python3 tools/mote_mcp.py --scene Sail.abc
```

In Preview 56, select **Full shot** for native animation. This creates editable, self-contained tracks for positions, normals and instance transforms. **Seconds** sets the initial playhead without trimming the clip. The fitted camera and lights use one union of sampled world bounds.

`build/mote-render import-abc Sail.abc --mode animation --seconds 0.5 --fps 24 > build/gust.mote`

`python3 tools/mote_mcp.py --scene Sail.abc --max-scene-mib 32`

- The MCP tool `mote_import_abc` accepts `mode` (`pose` by default or `animation`) and `fps` as a **string**. Choose 24 (default), 25, 30, 48, 50, 60, 24000/1001, 30000/1001 or 60000/1001. Non-default rates require animation. Try `{"scene":"Sail","mode":"animation","fps":"24","seconds":0.5,"dry_run":true}`. Inspect `report.motion`, then repeat without the dry run and use the returned revision with `mote_render` or `mote_sequence`. The standard 8 MiB session is too small for animated Sail with authored normals.
- Frame 1 corresponds to the first cache sample. Fractional keys retain their time and the last sample holds to the next integer. Motion reports include the sample count, track count, exact rate, playhead, last key frame and peak local speed in m/s when supplied. The shutter samples transforms and deformation. Velocities are diagnostic only.
- Full shots require stable visible objects, topology, handedness, normal indexing and UVs. Use Flat to discard normals. Varying transforms in the same chain must share sample times. No animated shear. Limits include 512 distinct times, one million keyed vectors, 262,144 object visits and the same worker limits as poses. Large caches may need a shorter export from the source app.
- Default `validate` and `render` use the earliest sampled time. Static data uses zero. A time outside the overall interval is rejected apart from rounding at endpoints. Reports include `start`, `end` and effective `seconds`, settings, bounds, triangle and hidden counts, names and approximation warnings. Times are seconds, independent of Mote animation frame numbers.
- Units are `m` (default), `cm`, `mm`, `in` or `ft`. Up is `y` (default) or `z`. Normals use `authored` where present or `flat`. Camera is `perspective` (default), `front` or `top`. In single-pose mode the camera and lights are fitted anew to each pose. Expect one clay material.
- Supported data includes fixed triangle and convex quad topology, transforms including mirrored parents, sampled visibility, the primary UV set and authored normals. In single-pose mode positions and translations interpolate linearly. A changing basis or inheritance holds the earlier transform. Normals and UVs use the nearest sample. Neither mode imports velocity-based blur, subdivision, lights, cameras, materials, particles, curves, HDF5 or layered archives are imported.
- Read trusted files only. Limits include 32 MiB input, 64 MiB worker result, 16,384 objects, depth 64, 300,000 points and 250,000 triangles. The worker has a 20 second soft CPU limit and a 30 second wall timeout. These checks do not cap all library allocations. See [reader design](DESIGN.md#alembic-cache-evaluation).
- The MCP origin is `abc_snapshot`. Import preserves native decimal spellings for [fractional-frame replay](RESULTS.md#alembic-motion-and-live-scrubbing). Call `mote_import_abc` with `{"scene":"Sail","dry_run":true}`. Then send `{"scene":"Sail","seconds":0.25,"view":"front"}` and pass the returned revision to `mote_render`. Each variant reads the frozen cache. Revision zero keeps the initial pose. Use `--max-scene-mib` for an expanded snapshot beyond the default 8 MiB.
- For explicit Blender evaluation use **Use Blender instead**, `import-scene` or server `--blender-scene`. A build without the helper offers that route in the app. The native commands do not automatically launch Blender. Test with [Sail and Flag](MAC.md#native-alembic-check).

### Blender scene import

**Open or drop** a trusted `.blend` file. For a USDZ package in Preview 25, use **Preview via Blender** only if you want the optional Blender conversion. Choose **Load Preview**, inspect the evaluated geometry, then **Import Scene**. A fresh background Blender process evaluates the file once. The existing session stays untouched. The preview and final image use Mote. Cancel to retain the current scene.

| Source | Mac app route |
|---|---|
| FBX | [Native](#native-fbx) in both builds |
| VDB | [OpenVDB](#openvdb-import) with the optional native reader, one density field with optional temperature, velocity and [sequences](#openvdb-sequences) |
| ABC | [Native Alembic](#native-alembic) with the helper, optional Blender preview |
| PLY, STL | [Native polygon import](#native-ply-and-stl), optional Blender preview |
| BLEND | Separate Blender installation |
| USDZ | In Preview 25 and current USD builds, choose **Open with OpenUSD** for a [self-contained package](USD.md#usdz-import-work). Blender is optional there. The basic build requires Blender |
| USD, USDA, USDC | Preview 19 onward and [USD builds](USD.md#portable-stage-reader) offer **Open with OpenUSD** and **Preview via Blender** up to 128 MiB per root layer. Larger roots are refused. The basic build still uses Blender |
| OBJ | [Native OBJ/MTL](#obj-and-gltf-import) up to 1 GiB, subject to geometry budgets. Choose **Use Blender instead** for external evaluation |
| 3DS, glTF, GLB | Existing native readers and their [documented budgets](#obj-and-gltf-import) |
| C4D, MAX, archives | No reader. A RAR is a container. Mote does not extract archives |

Requires the [existing GPL adapter](../blender/mote_engine.py) in the checkout alongside `build/` or included in the staged bundle and a separately installed Blender. Tested with 5.3.1 on Apple Silicon. The default executable is `/Applications/Blender.app/Contents/MacOS/Blender`. Set `BLENDER` to an absolute executable path in the launching environment to override. The process uses temporary preferences, factory startup, offline mode and disabled automatic scripts. **Trust the scene and every linked file.** The process is not sandboxed. The native reader’s contained-file rules do not apply to Blender or OpenUSD.

Use the following commands from the project root. The first evaluates the scene once. An optional `.moteimport` archive is plain JSON containing the snapshot and its conversion report. Save a default `--report` conversion before choosing variants to retain the mapped materials.

```sh
build/mote-render import-scene "/path/to/room.blend" --report >build/room.moteimport
build/mote-render import-scene build/room.moteimport --camera 1 --lighting preview --shading solid >build/room.mote
build/mote-render validate build/room.mote --preset Balanced
build/mote-render render build/room.mote --preset Balanced --output build/room-render
```

| Option | Behaviour |
|---|---|
| `--view camera`, `--camera 0` | Use the active perspective camera, otherwise the first by name, otherwise frame all. Positive numbers select named entries in `report.views`. The current index is `report.selected`. The preview film fits within 960 × 960 using the imported render aspect |
| `--view fit` | Fit the full world bounds at 960 × 600. Excludes a positive camera index. This normally shows the outside of an enclosed room |
| `--normals source`, `--normals flat` | Preserve evaluated smooth and split corner normals when available, or shade by the geometric normal. The geometry pass always uses the geometric normal. `normal_parts` counts available parts before the override |
| `--lighting preview` | One soft rectangular light behind the camera’s near plane. An inspection rig independent of the source lights |
| `--lighting daylight` | A fixed blue sky, ground fill and sun replace unsupported World lighting. This is an inspection rig. |
| `--lighting source` | Restore supported square and rectangular lights, normalized points and suns, and a supported World. Fails if no supported lamp or World is present |
| `--shading mapped` | Estimate diffuse and conductor materials. Preserve simple clear dielectrics, supported transparent shadows, and selected linked or packed base-colour and emission inputs as described below |
| `--shading openpbr` | Layered build only. Translate supported Principled inputs and roughness maps. Keep native glass and emitters. Requires a new conversion with at least one eligible surface |
| `--shading solid`, `--shading clay` | Remove maps and mapped glow, or replace all materials with neutral 55% diffuse and restore shadow casting. Geometry is unchanged |

For lighting from the file, choose **Source** in the sheet or pass `--lighting source`. Check `source_lights`, `source_environment`, `glass_parts`, `shadow_bypasses`, `packed_maps`, `emission_maps` and warnings in the report. Counts describe the available conversion before shading overrides. The World uses the [Blender subset](#blender) below. Glass BSDF or fully transmitting nonmetallic Principled with constant IOR and roughness becomes clear dielectric. Only an explicit Is Shadow Ray mix towards white Transparent on that slot disables shadow casting. Tint, absorption and nested interiors are omitted.

For the layered option use **OpenPBR** or `mote_import_scene` with `{"scene":"Room","shading":"openpbr","lighting":"source"}`. The converter records `report.principled` bindings in material order. Recreate old frozen imports from the original files. Start with a default conversion when retaining variants. Check `full_resolution_maps`, missing image names and omitted shader inputs. Warnings cover a subset of top-level connections and at most 256 detailed diagnostics.

Direct packed or linked opaque file images feeding Principled Base Color can retain their original texels with active UVs, flat projection, repeat or extend, nearest or linear sampling and sRGB, Non-Color or Linear Rec.709 interpretation. Limit 16,384 per side and 16,777,216 direct pixels in total. Clip albedo to [0,1]. For other selected flat image branches, Blender’s Cycles can evaluate [temporary UV charts](DESIGN.md#external-scene-evaluation) using input files up to 33,554,432 pixels each. Budget 60 colour and 32 roughness charts at 256² and four emission charts at 1024². Each covers one repeating tile. Check transformed coordinates, groups, custom UVs, nonperiodic patterns and object or view dependencies visually. Original materials and source files remain unchanged.

The converter uses static evaluated mesh triangles, baked world transforms, evaluated corner normals and per-slot assignments. Open [Poly hair](#groom-import-and-picking) keeps local points and an affine instance. It omits animation tracks, legacy curve objects, volumes, general shader translation, lens blur and other light types. It discards collapsed faces using the renderer’s area threshold and reports counts. For an OBJ download with a numeric suffix, the converter can pair a same-stem MTL with an exact unsuffixed `mtllib` reference using temporary aliases. It never renames source files. The source ceiling is 2 GiB, evaluation timeout three minutes, conversion archive and snapshot ceiling 256 MiB each, and combined triangle and strand segment ceiling 16 million including copies. Conversion can exceed memory or snapshot limits first. See [observed costs](RESULTS.md#large-scene-interchange).

**MCP** requires explicit registration. This operator example enables large snapshots for the session.

```sh
python3 tools/mote_mcp.py --blender-scene "/path/to/room.usdc" --max-scene-mib 256
```

Use unique filename stems. Allow time for startup conversion before initialization. `mote_info` reports `blender_snapshot` as the origin. Inspect `mote_describe` with `section=import_scene`. Call `mote_import_scene` with `{"scene":"room","dry_run":true}` to list the cameras and warnings, then `{"scene":"room","camera":1,"shading":"mapped","lighting":"source"}` to make a private revision. Pass that revision to `mote_render`. Each variant starts from the frozen original. Only startup can invoke Blender. The standalone `--scene` option retains its existing native and OpenUSD behaviour. For repeated sessions, save a `.mote` and register that directly.

### Mac package and updates

Packaged builds add **Mote → Check for Updates…** and **Mote → Settings…** (⌘,). Settings includes the installed version, last check, GitHub release notes, channel and automatic preferences. Release includes stable builds. Beta also includes eligible prereleases explicitly marked `beta` in the signed feed. Choose Release again to wait for the next newer stable version. Scheduled checks and automatic installation start off. Manual checks work independently. Disabling scheduled checks also disables future automatic downloads. A download already staged for installation on quit may still install. Channel changes wait until the current session or pending installation is finished.

For an isolated rehearsal, run `python3 tests/updates.py --fetch` from the root on a Mac with Blender. This downloads the [pinned archive](DEPENDENCIES.md#mac-updater-selection) into ignored build storage only when absent. Omit `--fetch` when cached. The test signs disposable builds and feeds using a temporary in-memory key, serves only on loopback, probes updates and closes its own app. There is no production key access or installation.

Run `python3 tests/private_upgrade.py` separately on a visible desktop with that archive cached to exercise [installation](RESULTS.md#private-mac-upgrades). This installs into its own temporary directory with a random test identifier and preset library. It starts ad hoc by default. Add `--relaunch` to let Sparkle reopen the final build. The test waits for a first scheduled check, verifies recovery from missing, partial and altered downloads, then tests valid updates. Never set the application’s production identifier or feed to these temporary values. An authorised signing operator can add `--developer-id "$FINGERPRINT"` to use a Developer ID Application certificate with secure timestamps. Adding `--notarize-with "$PROFILE"` sends the three test apps to Apple using an existing Keychain profile. This is a separate opt-in step. Never supply a password or private key. The test signs its feed and archives with a fresh disposable key and removes the apps when done.

Use `python3 tools/package_mac.py --help` for staging. Supply a trusted HTTPS XML feed URL, the **public** Sparkle key, version, increasing build number and a new output app path. The staging script only makes an ad hoc signed baseline. This profile includes the GPL adapter as source and requires an installed Blender for its optional features. It excludes OpenPBR, OpenEXR and upstream USD. The normal `make app-usd` checkout build retains the local SDK options and has no updater. Complete the [distribution gates](../ROADMAP.md#mac-releases-and-updates) before shipping any build.

### Local builds and checks

`make app-usd` adds the existing local headless USD executable to the bundle. Use Open or drop a trusted `.usd`, `.usda` or `.usdc` stage or `.usdz` package, confirm access to referenced files and export a converted snapshot if needed. The [standalone translation limits](USD.md#translation-contract) apply. The developer helper still depends on the separately built local libraries. [`make app-portable-usd`](USD.md#portable-stage-reader) stages a separate app with a relocatable snapshot reader and schema resources. The CLI and MCP can use that reader from the checkout. `make app` and `make test-app` rebuild the normal bundle without the USD helper.

On an unlocked desktop run `make test-app`. For USD, run `make app-usd` followed by `python3 tests/mac_app.py`. Use `python3 tests/mac_app.py --launch-model` to exercise cancelling the initial GLB preview and returning to Atelier. Use `python3 tests/mac_app.py --field` separately for [instanced framing](RESULTS.md#large-scene-framing). Keep the test window visible and run GUI suites one at a time. `MOTE_CAPTURE=1 python3 tests/mac_app.py` optionally saves 14 window captures in the layered build or 12 in the baseline to ignored `build/app-captures/`. The [test driver](../app/AppChecks.swift) targets its own window in an isolated run, renders the examples and exercises cancellation, edits, failed opens and export. [Python](../tests/mac_app.py) compares results to independent CLI and MCP runs. See [measurements](RESULTS.md#native-macos-workspace).

The app has one render camera and two completed frames. General asset repair, graph editing, multi-document workflows, display colour management beyond sRGB, comprehensive accessibility testing and binary distribution remain open.

## Animated shots

Use the **Motion** example or [its source](../fixtures/motion.mote). The app opens the authored playhead. Step or scrub to replace the current render. The range sheet accepts inclusive endpoints and a positive stride. Render creates a new folder inside the chosen location. To resume choose the actual sequence folder and the same settings and endpoints. Pause finishes the current frame. Cancel interrupts at a batch boundary. Published frames remain available. A playhead move alone does not mark a scene dirty. Saving a scene copy includes the selected time. The inspector edits base values. Tracks override these at render time.

```sh
build/mote-render evaluate fixtures/motion.mote --time 12.5 > build/pose.mote
build/mote-render render fixtures/motion.mote --time 25 --output build/one
build/mote-render sequence fixtures/motion.mote --plan --spp 64 --step 3
build/mote-render sequence fixtures/motion.mote --output build/turn --spp 64 --step 3 --limit 4
build/mote-render sequence fixtures/motion.mote --output build/turn --spp 64 --step 3 --resume
```

- An optional `animation` in v1 requires integer `start` and `end` within ±1,000,000 and a `tracks` array. Optional `step` defaults to 1, `frame` to start, `fps` to [24,1]. Frame rate is metadata expressed as two positive integers. Subframes use double precision. Times on `validate`, `render` and `evaluate` must be in range. Keys may extend beyond the endpoints. `evaluate` produces a single pose without tracks.
- Tracks have a `path`, `keys` of increasing `time` and `value`, and `interpolation` of `linear` or `hold`. Outside its own knots a track holds the nearest value. Numeric array indices start at zero. Use `/instances/@spire/transform` with an instance’s optional unique `id` for a reorder-safe binding. IDs are 1–128 UTF-16 units without controls, slash or tilde. Masks require hold. Numeric bindings and pick buffers are local to the current ordering.
- A transform is three orthogonal basis columns and a position. Author intermediate keys for rotations over 180°. A camera `pose` is right, up, unit back and eye. Camera `eye`, `focus` and `radius` can be keyed separately. Lights accept existing centre (`center`), emission, intensity or irradiance vectors. Basic materials accept `color` and diffuse surfaces accept `emission`. Check `schema` for exact paths. Interpolation preserves scale and translation separately. Shear, singular axes and linear interpolation across a handedness change are rejected. Render validation checks the selected pose. Later frames can still fail physical validation.
- `--plan` reports the range, fps and resolved settings without drawing. `--limit` counts newly rendered frames, up to 100,000 per range. Send SIGUSR1 to pause or SIGINT to cancel. A range has `sequence.json` and `frame-N` folders, including `frame--2` for frame −2. Each contains the selected channels, `result.json` and a SHA-256 manifest. Resume checks the entire scene except playhead, range, settings, executable, relevant shader sources, OS and device, then verifies each existing frame. Preserve outputs unchanged. Use a new destination after changes. App and CLI executables have different identities. Use the originating program for recovery. Private staging directories left by a killed process are ignored.
- MCP exposes `mote_describe` section `sequence`. Use `mote_inspect` with `path` and `time` for evaluated properties, or omit time for authored tracks. `mote_edit` creates revisions. `mote_validate` and `mote_render` accept fractional `time`. `mote_sequence` accepts the render controls plus `start`, `end`, `step`, `limit`, `retries`, `keep_going` and `plan`. For example `{"scene":"motion","start":1,"end":49,"step":3,"limit":4,"format":"raw"}` returns a job. `mote_status` reports completed frames, current frame and sample progress. Use `mote_pause` after setup, `mote_cancel` or `mote_resume` with that job number. Resume keeps the original revision, accepts a new limit and otherwise continues to the end. `mote_output` requires `frame` for sequences and serves published channels even during pause. Use a timed still job for comparison and finishing. Ranges are limited to 67,108,864 aggregate pixels per job plus the normal per-film limit. MCP storage lasts for the server session. Use the CLI or app for durable ranges.

### Animation queue

Try **File → Export → Render Range** in Drift or run this small test from the repository root. Use fresh output names for each run.

```sh
build/mote-render sequence fixtures/motion.mote --output build/queue --spp 16 --step 3 --end 37 --limit 4
build/mote-render contact-sheet build/queue --page 1 --output build/before
build/mote-render sequence fixtures/motion.mote --output build/queue --spp 16 --step 3 --end 37 --resume --retries 1 --keep-going
build/mote-render contact-sheet build/queue --page 2 --output build/after
```

- **Retries per frame** (`--retries`, MCP `retries`) allows 0–3 extra attempts. Default 0. Enable **Continue after errors** (`--keep-going`, MCP `keep_going`, default false) to visit later frames after a render failure. Stop at 32 failures. The final state is `failed` if any failed, with frame numbers, attempts and messages in `failures`. CLI exits 2 for this report. Invalid settings, a conflicting destination or failed verification stop the job directly.
- **Pause After Frame** leaves the current frame to finish. Use **Continue** or **Retry Missing Frames** for that folder. **Resume…** reopens a saved range with the original parameters. Change retry policy without changing the frame identity. A damaged file requires restoration or a fresh folder. A changed scene always requires a new range.
- CLI `queue` lines contain JSON. MCP `mote_status` reports the same counts. Ready (`completed`) includes `reused` plus newly `rendered`. `remaining` excludes failures already recorded on this run. `attempts` includes retries. `eta_ms` estimates time to visit the rest of the range. It is null until two new successes and zero when none remain. Estimates exclude the first success and average up to five recent successful frame times. Retries and complex shots can change the estimate. The raw RGBA figure excludes other files.
- **Contact Sheet** verifies up to 12 published frames on the chosen page and labels gaps. Click the folder name to reveal output. **Save PNG…** saves one page. CLI writes `contact.png` in a new directory. MCP `mote_contact_sheet` takes a sequence `job` and optional `page` starting at 1 and returns the PNG directly. Discover the schema with `mote_describe` section `contact_sheet`. See `sequence.pages` in status. The server only reads its own session. Use a separate output folder for review images.
- This queue handles one shot. After completion choose **Movie** to encode the saved images. [Benchmarks and recovery tests](RESULTS.md#animation-queue).

### Image sequence export

**Current animation.** In the app choose **File → Export → Image Sequence** or **Image Sequence** in the toolbar export menu. The [sheet](https://moterenderer.com/guide/#image-sequence) starts with the shot’s inclusive first and last frame and step. Set the interval, format and numbering. **Render & Export** asks for a new output folder. It renders the beauty images at the shot’s current size, samples and backend, independent of the playhead. The folder appears only after all images succeed. Cancellation discards this run. Use **Render Range** for resumable jobs, review pages and auxiliary output. A still scene offers guidance and access to saved frames.

**Existing frames.** Choose **From Saved Range** in that sheet or **Export Frames** on a complete queue. Select a finished Render Range folder when prompted. Mote verifies all frames before showing the available formats. Choose **Export** to reuse them without rendering. Earlier supported ranges can be read even though resume requires the original build. Both paths offer **Reveal** and elapsed time.

**CLI and MCP.** These remain two explicit operations. Render with `sequence` or `mote_sequence`, then export. Use `--format all` or `"format":"all"` on the render for both PNG and raw film. The following commands reuse the completed range from the queue example.

```sh
build/mote-render export-sequence build/queue
build/mote-render export-sequence build/queue --template 'take.{frame}' --padding 4 \
    --first-number 1001 --format png --output build/take --plan
build/mote-render export-sequence build/queue --template 'take.{frame}' --padding 4 \
    --first-number 1001 --format png --output build/take
```

- Omit `--output` to check without writing. Add `--plan` with a proposed output to check it too. Inspect `formats`, `available` for the requested format, `count`, `fps`, dimensions and `preview`. The default request is PNG even on a raw-only CLI plan. The app selects the first available format.
- Use exactly one `{frame}` in `--template` (default `frame.{frame}`, up to 96 ASCII characters). Other characters can be letters, digits, spaces, underscores, dashes or dots. Omit the extension. Leading or trailing dots or spaces, adjacent dots and directory separators are rejected. Padding is a minimum of 1–8 digits, default 4, excluding a minus sign. Keep original numbers including gaps, or pass `--first-number` from −1,000,000 through 1,000,000 for consecutive numbering in render order. No frames are interpolated.
- Choose `png` (display), `exr` (linear half) or `rgba` (raw float32) for byte copies of existing files. Choose `tiff` for float32 linear RGB from raw film. The fourth component is omitted. No display changes, auxiliary passes or movie are baked in. New EXRs require an EXR-enabled render. A raw-only range can deliver TIFF or RGBA.
- Existing targets, linked frame files, verification failures and gaps stop publication. Resume incomplete renders first. Cancellation between files removes staging on a normal exit. A forced kill can leave a hidden staging directory. Successful writes return ordered `files`, `bytes` and `export_ms` including verification. Keep the original range for other deliveries.

For MCP discover `mote_describe` section `export_sequence`. Call `mote_export_sequence` with a completed session job, for example `{"job":1,"format":"tiff","template":"take.{frame}","padding":4,"first_number":1001}`. Check the plan, then repeat with `"dry_run":false`. Use the returned `export` handle in `mote_export_file`, with `file` from 0 to `count` minus one. Decode each `base64` page in order and use `next` as the next byte offset until null. Each page includes the filename. For more than 100 images the initial response omits `files`. Scene and sequence exports share the limit of 32 exports and 256 MiB per session. MCP time includes the CLI call. It accepts no external output path. Retrieve the files before closing the session.

### Movie export

Choose **File → Export → Movie** on an open animation. The [Mac sheet](https://moterenderer.com/guide/#movie) uses the shot’s resolution, sampling and renderer. Set inclusive bounds, step, format and playback. The first export temporarily renders to a private range. Keep the sheet open to change codec, rate, timing or destination without tracing again. Changing any range field or closing the sheet discards those temporary frames. Use [Render Range](#animation-queue) for durable work. Choose **Movie** on the finished queue or **From Saved Range** in the sheet, even from a still scene.

```sh
build/mote-render export-movie DriftRange --timing timeline
build/mote-render export-movie DriftRange --codec h264 --output review.mp4
build/mote-render export-movie DriftRange --codec prores4444 --timing consecutive \
  --fps-num 24000 --fps-den 1001 --output detail.mov
```

- Omit `--output` or use `--plan` for read-only verification and timing. Use a new filename outside the range. Each run verifies every frame and pins the image digests, even if the range has moved. A plan checks source integrity and dimensions. Codec availability, full image decoding and the final write are tested during encoding.
- `h264` (default) writes MP4 for review. `prores422` and `prores4444` write MOV. Use 4444 for fine saturated detail. All three use opaque 8-bit sRGB preview input, Rec. 709 primaries and matrix. Saved PNG takes precedence. Raw-only input receives the same per-channel Reinhard and sRGB transform once. No sound, transparency, HDR, finishing effects or extra passes. Keep linear films for grading. See [measured errors](RESULTS.md#movie-export).
- Use even dimensions at least 64 on each side, up to 4096 on the long side and 2160 on the short side, with up to 100,000 sampled images. Omit both rate options to inherit the exact source fps pair. For a playback override supply both positive integers up to 1,000,000 for a rate from 1 to 120 fps. Retiming does not change shutter or simulation time.
- `timeline` holds each image until the next, ending one tick beyond the inclusive end. `consecutive` gives each sampled image one tick. For frames 1–37 step 3 at 24 fps this gives 37/24 or 13/24 seconds. There are 13 video samples in both cases. `duration` is an exact [numerator, denominator] pair in seconds. `last_ticks` counts the final hold. `source_fps` and the returned playback rate are independent.
- For MCP, call `mote_describe` with section `export_movie`. After `mote_sequence` completes, preview `mote_export_movie` with `{"job":1,"codec":"prores4444","timing":"consecutive","fps_num":24000,"fps_den":1001}`. Repeat with `"dry_run":false` and fetch `mote_export_file` using the returned `export` handle and `file: 0`. Append decoded base64 pages at `offset` until `next` is null. No external paths. The synchronous call has the existing 90-second timeout and shares the 32-export, 256 MiB session budget. Use the Mac app or CLI for larger deliveries and interactive cancellation.

### Deforming surfaces

[The pennant](../fixtures/pennant.mote) is a shearing plane with independent normal keys. Open it in the Mac app and scrub from 1 to 3. Use the animated shot controls above to render a range. For a numerical example run

```sh
build/mote-render evaluate fixtures/pennant.mote --time 2.5
build/mote-render render fixtures/pennant.mote --time 2 --aovs motion --spp 64 \
  --shutter '{"open":-0.25,"close":0.25,"slices":8,"pattern":"midpoint"}' --output build/pennant
```

- Add a track targeting `/meshes/0/vertices` to animate local positions. Target `/meshes/0/normals/values` for normals. The base array must be unpacked. Each key supplies the complete array of triples with the same length. Corner indices, UVs and topology stay fixed. Interpolation defaults to linear and also supports hold. Supply unit normals and use intermediate keys or hold near a 180° flip. Omit normals to use face normals. If you keep a static normal table, it remains fixed in object space.
- Start `python3 tools/mote_mcp.py --scene fixtures/pennant.mote`. Inspect `/meshes/0/vertices/2` at time 2.5. Replace `/animation/tracks/0/keys/2/value/2` with `[1.55,1,0]`. At frame 2, expect a new forward vector with the same centre hit. Edit `/animation/tracks/1/keys/1/value/0` to `[0,0.6,0.8]` for a lighting change. The geometry pass uses face normals. Motion uses the same triangle coordinates at adjacent frames. Use `mote_describe`, `mote_inspect`, `mote_edit`, `mote_render` or `mote_sequence` as for other tracks.
- [Blender](../blender/mote_engine.py) can capture a short evaluated clip with `mote_engine.deformation_shot(bpy.context, first, last)` after registration. Prepare the simulation cache in the host first. The function returns a JSON-compatible scene and restores the playhead. It samples one frame at a time, including both endpoints, and retains up to four million position or normal triples before omitting constant tracks. It rejects changes to instance identities, transforms, bindings, lighting, camera, topology or UV data. Triangulate before simulation to keep diagonals fixed. Native shots can add separate keyed instance and camera motion after capture.
- Run `make test-blender` to create `Silk.mote` in the printed test directory. The three-frame [cloth test](RESULTS.md#deforming-cloth) uses a simple diffuse surface. Material weave, cloth simulation inside Mote, streaming, velocity extrapolation and changing topology remain open. The Mac shelf and MCP do not run the Blender simulation.

### Point prototypes

Try the **Particles** example or the [octahedron control](../fixtures/particles.mote). Pick a particle from the rendered geometry or choose Particles in the outline. The inspector identifies the stable ID, offers a source row selector and edits the prototype binding, radius, position, velocity, spin and lifetime fields present on that row. Orientation and prototype bases are authored in the scene or through MCP. Optional columns may be added by MCP. Use `mote_describe` with `section` set to `snapshot` to discover the properties of `animation.points`. Render and range settings are unchanged.

- Provide a `prototypes` table of mesh index, material index and optional three-column basis. The parallel `ids`, `indices`, `positions` and `radii` arrays have the same length, up to one million points. IDs are unique uint32. Indices address the prototypes. Radius scales a unit-radius prototype. Colour and emission come from the bound material. Geometry uses the actual triangles of the chosen prototype.
- Set `origin` in frames, defaulting to the animation start. Optional `velocities` in metres per second and `angular_velocities` in radians per second use the rational frame rate. Initial `orientations` are unit XYZW quaternions. Velocity and spin use world axes. Birth times are inclusive and deaths exclusive, in frames. Omitted motion columns mean zero velocity and spin. Omitted orientations and basis mean identity. Missing lifetime limits are unbounded.
- Slots follow ordinary instances in ascending ID order. Unborn and expired entries retain masked slots. `point_stats` on still results reports count, active count, first one-based geometry slot, number of prototypes and native point record bytes. That byte count excludes JSON, GPU storage and geometry. `evaluate` and timed `mote_inspect` expand to instances with IDs such as `point-9`. This prefix is reserved in point scenes. Adding lower IDs can change pick indices. Use stable IDs for correspondence.
- For a test on `particles`, replace `/animation/points/radii/0` with 0.4 and render the returned revision. Replace whole columns together when resizing or reordering. Observe normal scene-size and instanced triangle limits. Simulate in the host. Dormant points still consume instance storage.

With the optional USD helper, start `python3 tools/mote_mcp.py --scene fixtures/swarm.usda`. Inspect `/instances` in `swarm`, edit `/instances/1/mask` from 0 to 255 and render with `aovs=geometry`. The [USD snapshot](USD.md#point-instancers) is frozen at server startup. Native particle controls require a native point array.

### Analytic shapes

A mesh record can consist solely of `{"primitive":"sphere"}` or `{"primitive":"disc"}`. Both have local radius 1 and centre at the origin. The disc lies in XY with normal +Z. An ordinary instance transform or point prototype basis can orient, mirror and scale it. For ellipsoids use nonuniform scales. Discs cannot enclose media or use solid glass. Generated UVs, vertex attributes, subdivision and displacement are unavailable on these shapes. The primitive ID pass reports 1 on either shape.

In the app, **Particles** shows moving spheres and a tilted disc. Pick one and change **Shared shape** to edit all uses of its analytic mesh. Undo restores the previous geometry. In MCP inspect `meshes.items.properties.primitive` under the snapshot properties. Replace the entire `/meshes/1` on the particle fixture with `{"primitive":"sphere"}`, read back the revision and render it. Repeat with `disc`. The original meshed fixture still renders without edits. These records also work directly with `mote-render render` and `sequence`.

### Nested glass

[Tidepool](../fixtures/tidepool.mote) uses absolute `ior`, RGB `absorption` in inverse metres and the existing `primitive` sphere. An omission or zero for dielectric `alpha` selects ideal refraction. No switch or scene version change is needed.

```sh
build/mote-render validate fixtures/stillwater.mote
build/mote-render render fixtures/stillwater.mote --backend metal --spp 256 --seed 42 --aovs geometry --format all --output build/stillwater
build/mote-render render fixtures/tidepool.mote --backend metal --spp 256 --seed 42 --aovs geometry --format all --output build/tidepool
python3 tests/interfaces.py --interiors
python3 bench/interiors.py
```

Pass `--scene fixtures/tidepool.mote` to the MCP server. Use `mote_describe` with `section="snapshot"` and inspect `/materials/1/ior` on scene `tidepool`. Use `mote_edit` to replace the value with 1.52 and render that revision. Matching the surrounding IOR removes the bending at that interface. Change `/materials/1/absorption` to vary the tint. Command-Z in the app reverts a committed edit.

[Stillwater](../fixtures/stillwater.mote) combines a faceted crystal, a teal inclusion and low-index beads. In the app, wait for a completed image and choose Lagoon under Objects. **Outside** identifies the enclosing object and IOR. **Inside** gives the material and IOR. Select **Render camera** to check **Eye medium**. These readouts describe the matching completed scene at the playhead. They are hidden in Explore and after a scene edit until a matching film is available.

Pass `--scene fixtures/stillwater.mote` to the server. Inspect `interior_stats` from `mote_validate` and from `mote_status` after a single render. The same object appears on the CLI validation line and in `result.json`. With `model=containment`, find an entry in `boundaries` by one-based `instance`. Its `material` is also one-based. `shape` is `sphere` or `convex_mesh`. For Lagoon (2), `outside_instance` is Crystal (1), `outside_ior` is 1.52 and `inside_ior` is 1.33. `camera_instance` reports the innermost object at the eye. Zero represents air. When `sampled_origin` is true the actual lens or clipped ray origin may be in a different medium. For an inside view, use `mote_edit` to replace `/camera/eye` with `[-0.49,0.88,0]`, then validate that revision. Expect camera instance 2. No report is emitted without visible native glass.

For a [sealed liquid test](RESULTS.md#glass-and-liquid-beams), run `python3 bench/liquid.py` after building the CLI. A material with `ior=1.33` can model the optical boundary and absorption of clear water. A beam approaching the liquid from glass of index 1.52 reflects completely above about 61.045° from the normal. This case uses two nested closed meshes. It does not simulate motion, suspended particles or a free liquid surface.

For a [single rough interface](RESULTS.md#rough-glass-and-camera-visibility), build `make build/rough-reference build/mote-render` and run `python3 bench/rough.py`. Native dielectric `alpha` is the GGX width. Omit it or set zero for polished glass. Use 0.02 through 1 for rough glass. In MCP, edit `/materials/0/alpha` on a scene whose first material is dielectric. Use `add` if the property is absent, otherwise `replace`. Read the new revision with `mote_inspect` and check `interior_stats` before rendering. Single and Multiple assume an air exterior on rough glass. A rough surface can transmit some light beyond the smooth critical angle.

**Scope.** Use up to eight fully visible glass instances. Keep them polished or choose Nested on each rough material. Analytic spheres need diagonal transforms of equal absolute scale. Closed convex indexed meshes need shared vertices, outward winding and flat faces. The total budget is 128 glass triangles counted across instances. Keep faces free of authored normals, maps, refinement and displacement. Separate solids or enclose one completely inside another. The innermost parent supplies the surrounding IOR and absorption. Within this subset, preflight rejects touching, overlapping or numerically inseparable glass pairs. Keep the camera off the exact boundary. Avoid coplanar contact with opaque surfaces too. Stillwater leaves 0.1 mm above the floor.

Rough Single or Multiple, concave glass, solid OpenPBR interiors and over-budget glass normally select the air-exterior approximation throughout the scene. `model=isolated` includes a `reason`. Avoid nesting when you see this result. Positive absorption still requires closed, consistently wound geometry. With active fog or an explicitly rough Nested boundary, incompatible configurations fail validation. Fog requires supported polished glass.

### Open glass vessels

In **Studies → Sounding**, select **Tank** and set **Open vessel → Fill** to 44%. Select the arrow beside **Liquid** to change its absorption or refractive index. Use **Crystal** to change the glass separately. Undo and redo apply to the saved scene fields. See the [illustrated steps](https://moterenderer.com/guide/#vessel) and [optical measurements](RESULTS.md#open-glass-vessels).

```sh
python3 fixtures/sounding.py > build/Sounding.mote
build/mote-render validate build/Sounding.mote
build/mote-render render build/Sounding.mote --backend metal --hit-order stable --spp 256 --seed 42 --aovs geometry --format all --output build/sounding-render
```

Use this mesh in place of a vertex and index record. All five fields are required.

```json
{"vessel":{"size":[2.4,1.74,1.42],"wall":0.069,"base":0.136,"fill":0.62,"liquid":1}}
```

| Field | Meaning |
| --- | --- |
| `size` | Outside width, height and depth in metres, each from 0.001 to 10000. Origin at bottom centre, local Y up. |
| `wall` | Each side in metres, at least 0.0001 and below half the smaller of width and depth. |
| `base` | Bottom thickness in metres, at least 0.0001 and below the height. |
| `fill` | Fraction of the inside height, 0.01 through 0.99. The plane is at `base + (height - base) * fill` above the outside bottom. It tilts with the vessel. |
| `liquid` | Zero-based material index, distinct from the glass assigned by the instance. Both are polished unmapped dielectrics. Use absolute IOR and absorption per metre. |

Register the generated file with `--scene build/Sounding.mote`. Ask `mote_describe` for section `snapshot`, then call `mote_edit` with the registered scene name and this change on the original revision.

```json
{"scene":"Sounding","changes":[{"op":"replace","path":"/meshes/0/vessel/fill","value":0.44}]}
```

Read the new revision with `mote_inspect` at `/meshes/0/vessel`. Use `mote_validate` and `mote_render` to check `interior_stats`. Model `vessel` reports the local `level` in metres, the central eye’s `camera_instance` and `camera_material` (one-based, zero for air). A lens or near clip checks each sampled starting point. The three boundary records cover one-based primitive IDs 1 to 26 for dry glass, 27 and 28 for the liquid surface and 29 to 38 for wet glass. The last patch has liquid on its outside. Geometry IDs use the glass material on wet and dry walls and the liquid on the free surface.

Use one visible instance in a static scene. Orthogonal transforms may rotate, reflect or scale the vessel. [Precision checks](DESIGN.md#open-vessel-study) reject features too thin for their world placement. Use local lights and opaque surroundings. Leave out other glass, OpenPBR objects, fog, environment maps, refinement and displacement. Save as a Mote scene. Interchange exports refuse the shared boundary. The surface is flat with no meniscus or fluid dynamics. Stable hit order makes exact edge ties repeatable. Avoid placing a camera directly on a boundary.

### Rough glass

In the [Alpenglow example](https://moterenderer.com/guide/#rough-glass), select **Materials → Dielectric 1 → Rough surface**. Leave **Roughness α** at 0.2 and set **Scattering** to **Multiple**. The default **Single** keeps the previous response. Multiple follows reflections and refractions between microscopic facets. It can take longer and change the distribution of highlights as well as the brightness. The entire [walk](DESIGN.md#multiple-scattering-on-rough-glass) counts as one surface event. Multiple has a safety limit of 256 facet interactions per surface. Nested allows up to 16,384. An unfinished path fails the render.

For the CLI, save this material in a scene and use `mote-render render scene.mote --backend metal --spp 128 --output lake`.

```json
{"kind":"dielectric","color":[1,1,1],"ior":1.333,"alpha":0.2,"glass_scattering":"multiple"}
```

In MCP, discover `glass_scattering` with `mote_describe` under snapshot materials. On an unedited Alpenglow use these changes in one `mote_edit` request with the current scene and revision.

```json
[
  {"op":"add","path":"/materials/0/alpha","value":0.2},
  {"op":"add","path":"/materials/0/glass_scattering","value":"multiple"}
]
```

Inspect the returned revision with `mote_inspect`, path `/materials/0/glass_scattering`, view `resolved`. To compare the two responses, replace the value with `single` and render both revisions with the same seed. Polished glass ignores this choice. A roughness map overrides the field. A zero texel stays polished and a positive sampled value gives α = max(0.02, value²). Only native dielectric materials accept this setting. Turn fog off for rough glass.

Run `python3 bench/rough_slab.py` for [a two-sided slab](RESULTS.md#rough-slab). A setting of `depth=2` permits a path to enter and cross the slab once. Use 3 or more to see light that reflects inside before leaving. Increasing depth permits more encounters with geometry. It does not change the single-scattering model at each surface.

#### Rough glass inside another material

On [Stillwater](https://moterenderer.com/guide/#nested-rough), open **Materials → Lagoon** and turn on **Rough surface**. Set **Scattering** to **Nested**. This follows repeated facet interactions using the indices on the two sides of each surface. Matching the two indices removes the bend and the surface scattering. Absorption still changes. At very shallow angles nearly matched indices can take longer to render.

Apply these two edits together to the original Stillwater in MCP. For the CLI, put the same fields on the second material of the snapshot and run `validate` before `render`.

```json
[
  {"op":"add","path":"/materials/1/alpha","value":0.2},
  {"op":"add","path":"/materials/1/glass_scattering","value":"nested"}
]
```

Check `mote_inspect` at `/materials/1/glass_scattering` with view `resolved`. In `mote_validate`, check `interior_stats.boundaries`. Instance 2 has outside instance 1 (crystal), while instance 6 has outside instance 0 (air). Both use Lagoon. Follow the [containment limits](#nested-glass), turn fog off and omit maps from Nested materials. Use constant α from 0.02 to 1. Setting α to zero keeps the saved choice but restores a polished surface.

### Local fog

[Solstice](../fixtures/solstice.mote) contains a single grey scattering box. In the scene list choose **Fog**. Switch **Region** between Off, Local and Global. Local defaults to centre (0, 1, 0) and size (4, 2, 4) metres when adding a new box. Adjust the centre, size and optional [orientation](#fog-rotation) in the selection inspector. Press Return to commit a number, Command-R to render and Command-Z to undo. Save the scene to preserve the atmosphere. Render presets do not replace scene media.

```json
"medium": {
  "center": [0, 1.45, -0.94], "size": [6.6, 2.9, 1.92],
  "extinction": 0.14, "albedo": 0.92, "g": 0.15
}
```

| Snapshot path | Meaning |
| --- | --- |
| `/medium/center` | World-space X, Y, Z in metres. Supply with size. |
| `/medium/size` | Full local X, Y and Z lengths in metres. Keep extents representable in single precision. |
| `/medium/rotation` | Local only. Three angles in degrees around the box centre. Each is in [-360, 360]. Defaults to [0, 0, 0]. |
| `/medium/boundary` | Optional [convex mesh](#convex-fog) in the local box. Omit for a full box. Requires uniform density. |
| `/medium/extinction` | Grey extinction in inverse metres. Set to zero to keep only additional RGB effects and thermal emission. |
| `/medium/albedo` | Scattering fraction of grey extinction from 0 (absorb only) to 1 (scatter only). |
| `/medium/g` | Henyey–Greenstein anisotropy from −0.95 to 0.95. Zero is isotropic, positive is forward. |

For **Local** fog, the **Fog colour** rows are optional linear RGB triples. Each component must be finite and in [0, 1,000,000]. Missing rows default to `[0,0,0]`.

| Snapshot path | Meaning |
| --- | --- |
| `/medium/absorption` | Extra absorption per metre. Positive red removes red light. |
| `/medium/scattering` | Extra scattering per metre. Uses the same `g` as the grey component. |
| `/medium/emission` | Isotropic radiance emitted per metre. Works even when extinction is zero. |

For a separate temperature source see [Thermal emission](#thermal-emission). Uniform heat adds to manual RGB before validation of the combined 1,000,000 per-channel limit.

The local medium report includes these three rows and the sums `total_extinction = extinction + absorption + scattering` and `total_scattering = extinction × albedo + scattering`. **Off** clears the medium. Switching to **Global** removes the boundary, bounds, orientation, RGB rows, density field and temperature settings. Undo restores the prior configuration.

Omit `medium` to turn fog off. Local fog receives sun, environment and finite lights. Active fog with unsupported glass or a solid OpenPBR interior fails validation. Geometry passes ignore fog. The [OpenVDB reader](#openvdb-import) converts grids into local fields. Overlapping volumes and host volume exchange remain open.

### Convex fog

Preview 57 adds an optional invisible boundary to a uniform local medium. Keep the grey coefficients, local RGB terms and optional uniform [temperature](#thermal-emission). Omit `density` and `animation.density`. In the app choose **Fog → Boundary → Shape**. Wedge slopes down towards positive X. Pyramid narrows towards positive Y. The inspector recognises the two built-in meshes and shows **Custom** for other geometry. Choose **Box** to remove the mesh. Replacing a shape resets **Mirror**. Undo restores the old shape and axis.

Here is a complete replacement for the `medium` object in [Solstice](../fixtures/solstice.mote). The four vertices form a tetrahedron. No extra material, instance or surface is required.

```json
{
  "center": [0, 1.5, -1], "size": [6, 3, 2], "rotation": [0, 12, 0],
  "extinction": 0.14, "albedo": 0.92, "g": 0.15,
  "boundary": {
    "vertices": [[0,0,0],[1,0,0],[0,1,0],[0,0,1]],
    "indices": [0,2,1, 0,1,3, 0,3,2, 1,2,3], "mirror": "x"
  }
}
```

- `vertices` holds 4 to 34 shared XYZ positions, each coordinate from 0 to 1 across the local box. The centre is (0.5, 0.5, 0.5). Use every vertex once in the table and reuse its index across adjacent faces.
- `indices` holds 4 to 64 triangles as a flat array of zero-based triples. Wind faces counterclockwise as seen from outside. Each edge must have exactly one reverse. Open, inward, degenerate, concave or numerically thin shells can fail validation. Mote does not repair geometry.
- `mirror` defaults to `none`. Use `x`, `y` or `z` to reflect around the corresponding local midplane before the [orientation](#fog-rotation) is applied. Leave the winding unchanged. A symmetry plane can give the same view.

Run `build/mote-render schema`, `build/mote-render validate shaped.mote` and `build/mote-render render shaped.mote --backend metal --format raw --spp 64 --output build/shaped`. Repeat to a fresh output with `--backend cpu`. For MCP use `mote_describe` with section `snapshot`. On an existing uniform box use `mote_edit` to add the boundary object at `/medium/boundary`. On a grid remove the density field and any associated keys and per-cell heat in the same edit. Read `/medium/boundary` with `mote_inspect` and view `resolved` for the default axis. For example, ask an agent to do the following.

> On the uniform Sunbreak scene, add the tetrahedron above. Validate the revision and render it. Set /medium/boundary/mirror to y in a second revision and render with the same seed. Compare the linear films and confirm the geometry pass is unchanged.

`mote_validate`, `mote_status` and CLI results include `medium_stats.shape = convex_mesh` and `boundary` with `vertices`, `triangles` and `mirror`. Bounds describe the enclosing box. The eye test uses the actual mesh interior and glass displacement. The camera centre may be outside even if a ray enters fog after clipping. Use the [native tests](RESULTS.md#convex-fog) for reference. Non-convex shells, grids inside meshes, more than two regions and host exchange remain open.

### Two fog regions

Preview 58 accepts one optional `medium.second` object. Both records require `center`, `size`, `extinction`, `albedo` and `g`. The optional rotation, absorption, scattering, emission, vertices, triangles and mirror work independently with the same units and defaults as [one convex region](#convex-fog). Each mesh gets up to 64 triangles. Both regions must be local. Use [two grids with independent tracks](#two-moving-grids) or [one animated grid with heat](#animated-layered-fog). With the default **Separate** rule, touching, nested, intersecting or numerically inseparable shapes fail validation. Move them apart or reduce their dimensions. A rotated box can pass even if its world bounding box overlaps the other one.

Replace `medium` in [Solstice](../fixtures/solstice.mote) with this example and save as `banks.mote`.

```json
{
  "center": [0,1.5,1.5], "size": [6,3,1], "rotation": [0,5,0],
  "extinction": 0.14, "albedo": 0.92, "g": 0.15,
  "second": {
    "center": [0,1.5,-1], "size": [6,3,2],
    "extinction": 0.2, "albedo": 0.7, "g": -0.15,
    "absorption": [0.08,0.04,0.01], "emission": [0.01,0.02,0.03]
  }
}
```

Run `build/mote-render validate banks.mote` then `build/mote-render render banks.mote --backend metal --format raw --seed 42 --spp 64 --output build/banks`. Use a fresh folder for a CPU comparison. In the app, **Split Fog** divides the current region along local Z. The positive half is edited first. **Swap regions** brings the other record into the same controls. **Remove second** keeps only the bank currently being edited. Undo restores the previous pair.

With MCP, discover the record through `mote_describe` with section `snapshot`. Use `mote_edit` to add or replace `/medium/second` or change individual fields, for example `/medium/second/absorption/0`. Remove the object and any explicit overlap policy together to return to a single region. Use the returned revision with `mote_inspect` in resolved mode, `mote_validate` and `mote_render`. CLI, validation and job status include `medium_stats.second`. The top-level `eye_in_fog` covers either active region. Read `eye_region` for the camera centre in air (0), the first active bank (1), the second (2) or both in Add (3). Glass displaces both. Clipping and lens samples can start elsewhere. The first record and the nested second report keep their own density and world bounds.

> On banks.mote, inspect both regions, halve /medium/second/extinction and render both revisions with Metal, seed 42 and 64 samples. Compare the raw frames and report the camera region.

### Overlapping fog

Preview 59 adds the optional string `medium.overlap` to a uniform local [pair](#two-fog-regions). It belongs to the outer record and requires `second`. With an explicit rule other than `separate`, regions may touch, intersect, coincide or nest. The shared volume alone changes.

| Scene value | Fog → Fog regions → Overlap | Inside both |
| --- | --- | --- |
| `separate` (default) | Separate | Reject the edit and keep the previous scene |
| `add` | Add | Sum extinction and emission per channel. Keep both scattering lobes |
| `first` | First | Use only the outer record’s optical properties |
| `second` | Second | Use only the nested record’s optical properties |

**Match centres** moves the first bank to the second bank’s centre in metres. Size, orientation and boundary stay unchanged. **Swap regions** exchanges first and second priority to preserve the image. When swapping records manually move the policy to the new outer record and reverse the priority too. Zero all rates and emission on a priority bank to make a clear cutout. Supported smooth glass still displaces both. Moving bounds and host transfer remain unsupported for pairs.

For the CLI, add `"overlap": "add"` beside `"second"` in banks.mote and set the second centre to `[0,1.5,1.5]`. Run the same validate and render commands. Compare with `"first"` and `"second"`. The resolved MCP view supplies `separate` only for a pair. Validation and job status return `medium_stats.overlap` and the active `eye_region` after priority and glass. The nested report describes the second bank on its own.

> On banks.mote use mote_edit to add /medium/overlap with value add and replace /medium/second/center with /medium/center’s three numbers in one revision. Inspect the resolved rule, validate and render. Replace the rule with second in another revision. Compare both films at 64 spp, seed 42. Report eye_region for each.


### Layered grid fog

Preview 60 accepts one [density grid](#fog-density) on either box of a local pair. The other region must be uniform and can use a box or a [convex mesh](#convex-fog). Only a box can hold a grid. The regions can have independent orientations, absorption, scattering, emission and anisotropy. Preview 61 adds keys, velocity and heat to the single grid. Two boxes can instead carry [static fields](#two-static-grids) or [independent animation](#two-moving-grids). A lone grid keeps its existing controls.

In [Sunbreak](USER_GUIDE.md#layer-fog-over-wisps) choose Wisps, then **Add bank**. This copies the grid’s position, dimensions, rotation, albedo and anisotropy into a uniform box. Grey extinction starts at half the grid’s base rate (0.05 per metre if that rate was zero). RGB overrides start at zero. The grid and its storage stay intact. **Swap regions** to edit the other bank. **Density grid** shows the current owner and profile.

For the CLI use the overlapping banks.mote above. Inside `second` add `"density":{"profile":"wisps","scale":1.5,"storage":"sparse"}`. Validate and render into a fresh directory. Read `medium_stats.second.density` for layout and bytes. When the grid is first read `medium_stats.density`. The resolved MCP view defaults scale to 1 and storage to auto. Reports and snapshots preserve the authored order. A zero grid flags only its density path as inactive. The other bank and any priority cutout still apply.

In Add the uniform region remains active across empty cells. With First or Second a winning grid owns its entire box, including gaps. Separate still requires a gap between the shapes. See [transport and limits](DESIGN.md#layered-grid-fog).

> Open the original banks.mote. In one mote_edit add /medium/second/density with {"profile":"wisps"}, add /medium/overlap with "add" and replace /medium/second/center with [0,1.5,1.5]. Inspect /medium/second/density in resolved mode at the returned revision. Validate and render on Metal at 64 spp, seed 42. Starting from that revision, change overlap to second, render again and compare the linear frames.

### Animated layered fog

[Move mist through haze](https://moterenderer.com/guide/#fog-layer-motion) in Preview 61. Keep the same banks.mote with Wisps in the second box and Add overlap. Add this top-level animation object.

```json
"animation": {
  "start": 1, "end": 49, "frame": 25, "fps": [24, 1], "tracks": [],
  "shutter": {"open": -0.5, "close": 0.5, "slices": 4, "pattern": "midpoint"},
  "density": {"keys": [{"time": 1}], "velocity": {"vector": [0, 0.1875, 0]}}
}
```

Run `build/mote-render render banks.mote --backend metal --spp 64 --seed 42 --aovs none --format raw --output build/banks-wind`. Each shutter pose uses its own density field. Velocity is in local metres per second. **Swap regions** keeps the animation on the grid. When the grid comes second, swap before editing it or removing the steady bank. To change to Uniform remove keys and heat first.

Put [temperature](#thermal-emission) on the grid owner. Density weighting needs smoke. Independent weighting also lights clear cells, subject to the other region’s attenuation and the selected priority. An [OpenVDB sequence](#openvdb-sequences) can keep its imported temperature, mask and wind keys. In the app use **Add bank** after accepting the preview. Save a .mote copy to replay without the source files.

> Inspect /medium/second/density and /animation/density in resolved mode with mote_inspect. Use mote_edit to add /animation/density/velocity/scale with -1. Add /medium/second/temperature with {"kelvin":2400,"strength":0.25}. Run mote_validate on the returned revision. With mote_render compare frame 25 to the original at 64 spp, seed 42. Report the grid bytes and compare the raw RGB frames.

### Two static grids

Preview 62 supports `medium.density` and `medium.second.density` in the same snapshot. Start with the [Sunbreak walkthrough](https://moterenderer.com/guide/#fog-two-grids). Each local box keeps its orientation, spectrum, phase anisotropy, [profile, custom values, scale and storage](#fog-density) and optional [temperature](#thermal-emission). Each axis accepts 1 to 64 cells. The fields can have different dimensions. A convex mesh remains uniform. No host-specific volume translation is implied.

For the CLI start from the overlapping banks.mote example, without a density animation. Add `"density":{"profile":"billows"}` to the first region and `"density":{"profile":"wisps","storage":"sparse","scale":1.5}` to the second. Choose `"overlap":"add"`. Use `build/mote-render validate banks.mote`, then `build/mote-render render banks.mote --backend metal --spp 64 --seed 42 --format raw --output build/banks-dual`. Inspect `medium_stats.density` and `medium_stats.second.density` for the separate layout, bytes and eye values. Both storage modes default to auto and scales to 1. A priority box displaces the other even if its selected cell is empty. Sparse storage saves payload for empty tiles. Inside the shared additive chord both sets of cell faces are visited.

> Start the server with `--scene banks.mote`. Use mote_inspect in resolved mode on /medium/second/density. Use mote_edit to add /medium/second/density/scale with 0.4 and /medium/temperature with {"kelvin":1800,"strength":0.1}. Check both fields with mote_validate, then render the original and new revisions with the same seed and compare the linear frames.

For motion on either or both fields see [two moving grids](#two-moving-grids). The OpenVDB reader still imports one field or sequence at a time. See [design](DESIGN.md#two-static-grids) and [tests](RESULTS.md#two-static-grids).

### Two moving grids

[Animate two fog grids](https://moterenderer.com/guide/#fog-pair-motion) in Preview 63. **Moving mist** identifies the active layers. **Swap regions** switches the first box, its settings and the editable track. The key editor selects the last key at or before the playhead, or the first if all keys are later. This also applies when the profiles match. **Clear** removes the first track and keeps the other one. Clear keys and remove heat before changing the first field to Uniform. To remove a moving second region, swap and clear its keys first.

With two grids, replace the animation in the [two-field example](#two-static-grids) with this member. Omit either track to keep that layer still. Omit the entire pair for two still fields. A single grid continues to use `animation.density`, including when it belongs to the second box. Mote refuses an empty pair, both forms together or a pair on a single grid.

```json
"animation": {
  "start": 1, "end": 49, "frame": 25, "fps": [24, 1], "tracks": [],
  "shutter": {"open": -0.5, "close": 0.5, "slices": 4, "pattern": "midpoint"},
  "density_pair": {
    "first": {"keys": [{"time": 1}], "velocity": {"vector": [0, -0.125, 0]}},
    "second": {"keys": [{"time": 1}], "velocity": {"vector": [0, 0.125, 0]}}
  }
}
```

`first` targets `medium.density` and `second` targets `medium.second.density`. Each accepts [density keys](#density-animation), [velocity](#fog-velocity) in local metres per second and its own [heat transport](#thermal-emission). Interpolation defaults to linear, temperature transport to fixed and velocity scale to 1. Each track allows 1 to 256 keys. The two together can store 4,194,304 scalar cells across keys, including held samples. Eight 64³ keys on each grid fill that budget. Temperature, radiance and velocity use additional memory.

Run `build/mote-render evaluate banks.mote --time 25.5 > build/baked.mote` to freeze both layers at a single time. Render the animated original for motion blur. Check `medium_stats.density.motion` and `medium_stats.second.density.motion` in result.json for playhead values in authored order, including velocity shifts and escaped sums. A stationary field omits motion. [Design](DESIGN.md#two-moving-grids) and [comparisons](RESULTS.md#two-moving-grids).

> Start with banks.mote. Use mote_inspect in resolved mode on /animation/density_pair. Use mote_edit to add /animation/density_pair/second/velocity/scale with -1. Use mote_validate and mote_render on both revisions at frame 25, 64 spp, seed 42. Compare linear RGB and report both motion records. Keep the first track unchanged.

### Global fog

[Atmosphere](../fixtures/atmosphere.py) uses two nested pairs of faceted glass solids and five area lights. Open **Studies → Atmosphere** or generate the same scene for the CLI and MCP.

```sh
python3 fixtures/atmosphere.py > build/Atmosphere.mote
build/mote-render validate build/Atmosphere.mote
build/mote-render render build/Atmosphere.mote --backend metal --spp 1024 --seed 42 --output build/atmosphere
python3 tools/mote_mcp.py --scene build/Atmosphere.mote
```

Global uses only `extinction` in inverse metres, scattering `albedo` and anisotropy `g`. An infinite path in positive extinction blocks the sun and sky. Use point or area lights. Both forms of fog are displaced by [supported glass](#nested-glass). A straight shadow path stops at a refracting interface. Expect noise around small, bright emitters.

With Solstice loaded as `solstice`, pass this edit to `mote_edit`. For a different local field, first save a copy and remove any additional local fields in the same edit. A density track requires Local mode.

```json
{"scene":"solstice","revision":0,"changes":[{"op":"remove","path":"/medium/center"},{"op":"remove","path":"/medium/size"}]}
```

Use the returned revision on `mote_inspect` at `/medium`, `mote_validate` and `mote_render`. Check `medium_stats.shape` for `global` and `interior_stats.model` for `containment`. The eye readout describes the centre of the lens. Each ray can start in a different solid at its pupil sample or near plane. Since Preview 56, clipping removes primary global fog before that plane even in scenes without glass. Use zero near clip to retain a flight from the pupil. [Illustrated study](https://moterenderer.com/guide/#global-fog).

```sh
build/mote-render validate fixtures/solstice.mote
build/mote-render render fixtures/solstice.mote --spp 256 --seed 42 --aovs geometry --format all --output build/solstice
python3 tests/interfaces.py --fog
python3 bench/fog.py
python3 bench/fog.py --colour --convergence
```

Register `--scene fixtures/solstice.mote` with the stdio server. Use `mote_describe` with `section="snapshot"` to discover the fields. Call `mote_validate` with `scene="solstice"` and inspect `medium_stats`. It reports shape, active coefficients and whether the eye is in fog at the playhead. The box also reports lower and upper corners. Lens and clipped ray origins may differ from the centre. CLI validation, `result.json` and completed single-frame `mote_status` expose the same report. Use `mote_edit` with this argument object to compare a clear revision to the original.

```json
{"scene":"solstice","changes":[{"op":"replace","path":"/medium/extinction","value":0}]}
```

Render revision 0 and the returned revision using identical size, backend, seed and sample count. Use `format="raw"` for `mote_compare`. Change `/medium/size/2` to 0.5 in another revision to make a thinner bank.

For [the guide example](https://moterenderer.com/guide/#fog-colour), inspect `/medium` with `mote_inspect` in `resolved` view to see defaults. On a fresh Solstice session use `mote_edit` to add the missing fields. Use `replace` for fields already present in the authored scene.

```json
{"scene":"solstice","changes":[{"op":"add","path":"/medium/absorption","value":[0.24,0.08,0.02]},{"op":"add","path":"/medium/scattering","value":[0.02,0.05,0.09]},{"op":"add","path":"/medium/emission","value":[0.11,0.032,0.008]}]}
```

Run `mote_validate` and `mote_render` on the returned revision at 480 × 300, 256 spp and seed 42. Expect `total_extinction` near `[0.40,0.27,0.25]` and `total_scattering` near `[0.1488,0.1788,0.2188]`. To reproduce with the CLI, save the edited scene and substitute its path in the render command above.

### Fog rotation

In **Fog → Orientation**, edit X, Y and Z in degrees. Each turn follows the right-hand rule about a fixed world axis through `center`. Apply X first, then Y, then Z. Positive Z turns +X towards +Y. **Reset** clears only the orientation. The app omits the key after a reset. Save a scene copy for Preview 46 or later.

For the CLI, add `"rotation":[12,-25,18]` inside `medium` in a copy of Solstice. Validate and render that file with the commands above. For MCP, start at revision 0 and send this to `mote_edit`.

```json
{"scene":"solstice","changes":[{"op":"add","path":"/medium/rotation","value":[12,-25,18]},{"op":"add","path":"/medium/density","value":{"profile":"wisps","scale":1.5,"storage":"sparse"}}]}
```

Use `mote_inspect` on `/medium/rotation` and `mote_validate` on the returned revision. Render that revision, then check `medium_stats` in `mote_status` or CLI `result.json`. The reported `rotation` holds the authored angles at FP32 precision. The `lower` and `upper` corners describe an enclosing world box. A camera inside these bounds can still lie outside the tilted volume. Check `eye_in_fog` and `density.eye_density` for the actual local cell, including displacement by glass. The field keeps its original cell order and dimensions. Coefficients stay per metre. To restore the original orientation, remove `/medium/rotation` in a new edit.

Rotation is static. The [density inside the box](#density-animation) can change. There is no host volume exchange yet. See [transport](DESIGN.md#fog-rotation) and [checks](RESULTS.md#fog-rotation).

### Density animation

[Preview 56 walkthrough](https://moterenderer.com/guide/#density-motion). Select a local box in **Fog**. **Animate Wisps** changes Uniform to Wisps at scale 1.5. **Animate density** uses the current grid. A still scene gets frames 1–49 at 24 fps. An existing shot keeps its tracks, range, playhead, rate and shutter. The first and last keys use the source field, with a small positive Y offset at the end. A single-layer grid fades to half instead. A one-frame shot starts with one key.

Set **Playhead** to a frame within the shot, including fractions. **Edit key** selects a key and seeks if it is in range. **Key time** moves that key independently. **Add key** copies the previous sample at a vacant playhead, or the first sample before the track begins. **Delete key** removes one. **Clear** removes the track, retains the timeline and unlocks Profile and Region. Use Undo to reverse a change. The grid scale, storage and orientation stay editable. Save a separate .mote file for Preview 47 or newer.

For a fresh `fixtures/solstice.mote`, register it with MCP as `solstice`. Call `mote_edit` with both additions in a single revision.

```json
{"scene":"solstice","changes":[
  {"op":"add","path":"/medium/density","value":{"profile":"wisps","scale":1.5,"storage":"sparse"}},
  {"op":"add","path":"/animation","value":{"start":1,"end":49,"frame":25,"tracks":[],
    "density":{"keys":[{"time":1},{"time":49,"offset":[0,8,0]}]}}}
]}
```

On an existing shot add just `/animation/density`. Discover the record with `mote_describe` section `snapshot`. Use `mote_inspect` with view `resolved` for defaults. Validate or render the returned revision with `time` set to 25. Read `medium_stats.density.motion` from `mote_validate`, `mote_status` or CLI `result.json`. Expect frame 25, lower 1, upper 49, mix 0.5, interpolation linear, 2 keys and 2097152 key_bytes. The render grid can be smaller. These are playhead values. Each shutter sample evaluates its own field.

| Field in animation.density | Contract |
| --- | --- |
| interpolation | `linear` by default. `hold` uses only the preceding sample until the next exact key. Outside the keys, both modes hold the nearest endpoint. |
| keys | 1–256 samples and at most 4,194,304 cells total, including empty cells. This allows 16 Wisps samples. |
| keys[].time | Required frame number from −1,000,000 to 1,000,000. Strictly increasing, fractional allowed. |
| keys[].weight | 0–1, default 1. Multiplies this key before blending. The shared profile scale applies after blending. |
| keys[].offset | Three integer cell offsets in local X, Y, Z, each −64 to 64. Default [0,0,0]. Crop at the box and fill vacated cells with zero. |
| keys[].values | Optional replacement for a custom grid only. Same resolution, X fastest, each value 0–16. Omission reads the base profile afresh. |

For a saved scene use `build/mote-render validate shot.mote --time 25`, `render` with the same time or `sequence` for a range. `evaluate shot.mote --time 25` emits a static custom grid. By default the keys fade at fixed positions. Add [velocity](#fog-velocity) to move the samples before the fade. There is no host volume import or volume motion pass. See [transport](DESIGN.md#density-animation) and [results](RESULTS.md#density-animation).

### Fog velocity

[Preview 56 walkthrough](https://moterenderer.com/guide/#fog-velocity). Select **Sunbreak → Fog → Density → Drift** for one key at the start of the shot. This keeps the current profile or changes Uniform to Wisps at scale 1.5. The default speed lifts the mist by one eighth of the box height over the shot. In **Fog velocity**, set local X, Y and Z in metres per second. Rotate the box to rotate the flow. Set **Velocity scale** to −1 to reverse the motion or 0 to return to the original key interpolation. **Remove** keeps the keys. **Add velocity** on an existing track matches the offset difference of its first two keys if they differ. Save a separate scene for Preview 48 or later.

Register the original `fixtures/solstice.mote` as `solstice` and send this to `mote_edit`.

```json
{"scene":"solstice","changes":[
  {"op":"add","path":"/medium/density","value":{"profile":"wisps","scale":1.5}},
  {"op":"add","path":"/animation","value":{"start":1,"end":49,"frame":25,"tracks":[],
    "density":{"keys":[{"time":1}],"velocity":{"vector":[0,0.18125,0]}}}}
]}
```

For an existing density track add just `/animation/density/velocity`. Discover the fields with `mote_describe` section `snapshot` or `build/mote-render schema`. Inspect defaults with `mote_inspect` view `resolved`. Use these optional fields together or separately.

| Field | Meaning |
| --- | --- |
| vector | Local XYZ, default [0,0,0]. Components from −1,000,000 to 1,000,000 m/s. |
| vectors | One additional XYZ per cell, including empty cells, X fastest. Same component bounds. Addresses the grid after key offsets. A key can replace this field with its own `vectors` array. Author in the snapshot or edit individual vectors via MCP. The app shows the count and preserves the field during uniform edits. |
| scale | Multiplier on the sum of uniform and per-cell velocities, −100 to 100, default 1. Independent of density scale. |

Validate or render the returned revision at `time` 25 or use `build/mote-render validate shot.mote --time 25`. Read `medium_stats.density.motion.velocity` in validation, job status or the CLI result. Expect `lower_seconds` 1 and `lower_shift` [0,4,0] at the default 24 fps. Lower and upper times are signed seconds from the contributing keys. Shifts show the uniform component in cells. The record includes vector, scale, vector_count and vector_bytes. **Left the box** measures escaped_sum as a fraction of source_sum, before density scale. These sums exclude cells already cropped by a key offset.

Linear moves both fields independently before mixing. Hold moves only the preceding key. Outside the key interval the nearest key keeps travelling. A still shutter uses the playhead, a moving shutter evaluates every pose separately. Cells leave through the boundary with no inflow. Convergent flow above 16 in a destination cell before density scale fails at that pose. Check the whole range. `evaluate` bakes a static field and `sequence --resume` rejects changed velocities. See [method](DESIGN.md#fog-velocity) and [measurements](RESULTS.md#fog-velocity).

### Independent thermal emission

[Preview 56 walkthrough](https://moterenderer.com/guide/#independent-light). In **Studies → Aurora → Fog → Thermal emission**, **Weighting** chooses how a cell produces light. The existing **Density** response multiplies the source by final smoke density. **Independent** integrates the source per physical metre, including at zero density. Both attenuate incoming light and light generated inside the cell with the actual extinction. Manual `medium.emission` stays density weighted. In a box without a grid the two choices are identical and the app hides this menu.

Generate `python3 fixtures/aurora.py > build/Aurora.mote` and run `build/mote-render validate build/Aurora.mote`. Register the file with `python3 tools/mote_mcp.py --scene build/Aurora.mote`. Ask your agent to “Render Aurora at seed 42 with Stable hit order. Change only thermal weighting to density, render at the same settings and compare both linear films and geometry.” Use `mote_describe` with section `snapshot` for the enum and `mote_inspect` with view `resolved` for its default. Call `mote_edit` on the original Aurora with these arguments.

```json
{"scene":"Aurora","changes":[
  {"op":"replace","path":"/medium/temperature/weighting","value":"density"}
]}
```

Use the returned revision with `mote_validate` and `mote_render`. Render the original revision for comparison. In an existing temperature object without this field use `add` with `"independent"`. The same field works in CLI scene JSON. Omitting it restores `"density"`. Save scenes containing the field for Preview 56 or later.

- Read `medium_stats.temperature.weighting` and `light_only_cells` in validation, job status or `result.json`. The count includes zero-density cells with positive thermal RGB after strength. A dark colour or strength zero contributes no light. `medium_stats.density.active_cells` counts smoke alone. `directory_bytes` plus `payload_bytes` gives `render_bytes`.
- Weighting is separate from the temperature source. **Uniform** can light every cell. **Density** as a source still uses final density to select kelvin, so its cold endpoint also matters in clear air. **Grid** follows the supplied values or baked RGB. For a shape such as Aurora, set unused temperatures to zero.
- With `temperature_transport` set to `follow`, independent RGB follows moving cells by their translated volume fractions. A density key’s `weight` and grid `scale` affect smoke only. Time interpolation still blends the sources. Collisions add their light. The resulting RGB in a baked cell must fit [0, 1000000] before strength. Check the whole shot.
- Choose [Independent during OpenVDB import](#openvdb-light) to retain light outside smoke. Changing weighting after conversion cannot recover discarded heat or undo mixing. See [transport](DESIGN.md#independent-thermal-emission) and [measurements](RESULTS.md#independent-thermal-emission).

### Fire colour ramps

[Ember walkthrough](https://moterenderer.com/guide/#fire-colour) · Preview 56. Choose **Studies → Ember**, select **Fog** and change **Fire colour**. Blackbody is the default. Copper, Iris and Lagoon copy editable stops into the scene. **Custom** means the values differ from the presets. Select a dot or choose a stop by number. **+** inserts the midpoint of the widest interval with its interpolated colour. **−** deletes the selected point down to two. Enter linear RGB, including values above one, and kelvin. Use **Strength** to scale all stops. The preview strip limits each swatch to display range. Judge brightness on the render.

Create a scene with `python3 fixtures/ember.py > build/Ember.mote`. Register the file with `python3 tools/mote_mcp.py --scene build/Ember.mote`. Discover the same stops through `mote_describe` section `snapshot` or `build/mote-render schema`. The presets are under `snapshot.properties.medium.properties.temperature.properties.colour_ramp.x-mote-presets`. The app and CLI store the numbers, so a saved look has no dependency on preset names.

Call `mote_edit` with this example for a three-stop custom ramp.

```json
{"scene":"Ember","changes":[
  {"op":"add","path":"/medium/temperature/colour_ramp","value":[
    {"kelvin":1200,"rgb":[0,0,0]},
    {"kelvin":2300,"rgb":[0.02,0.14,0.45]},
    {"kelvin":3300,"rgb":[1.5,3.0,2.6]}
  ]}
]}
```

Use the returned revision in `mote_inspect` at `/medium/temperature`, `mote_validate` and `mote_render`. Change one channel with a replace at `/medium/temperature/colour_ramp/1/rgb/2`. Remove the entire `colour_ramp` property to recover Blackbody. The same object in a .mote scene works with `build/mote-render render build/Ember.mote --backend metal --spp 256 --seed 42 --format raw --output build/fire`.

- Supply 2–16 stops in strictly increasing order after FP32 conversion. Each requires a temperature of 1000–12000 K and three linear Rec.709 values in [0, 1000000]. Interpolate RGB linearly between stops. Positive temperatures outside the ramp use its nearest end. A zero cell remains dark. The RGB values give emitted radiance per metre at unit density and strength. A uniform source including manual emission must fit the existing 1000000 per-channel limit.
- The ramp replaces the blackbody response. It works with uniform heat, density mapping and explicit temperatures. `medium_stats.temperature.response` is `blackbody`, `ramp` or `baked`. `stops` counts authored stops. The 3000 K reference applies to Blackbody. The hottest cell need not be the brightest.
- On original temperature keys, colour is evaluated before mass or volume weighting. Try the Cinder sequence. If the base field or a key contains precomputed `radiance`, the app shows **Baked RGB**. This includes flame masks, resampled heat and evaluated follow tracks. Adding a ramp then fails, even at zero strength. Keep the source scene or reimport the original temperatures without a mask at their full resolution when available. See [transport](DESIGN.md#fire-colour-ramps) and [measurements](RESULTS.md#fire-colour-ramps).

### Thermal emission

[Light fog with heat](https://moterenderer.com/guide/#thermal) in Preview 56. Select **Fog → Add heat** on a local box. Choose **Uniform** for a single temperature. With a density profile, **Density** starts at 1200 K and reaches 2200 K at unit density. The energy of a blackbody rises steeply with temperature. Lower **Strength** to retain highlight detail. Setting strength to zero preserves manual RGB emission. **Remove** drops the optional temperature object. Save a new copy for Preview 49 or later.

To reproduce the moving Solstice example, register `fixtures/solstice.mote` as `solstice` and call `mote_edit`.

```json
{"scene":"solstice","changes":[
  {"op":"add","path":"/medium/density","value":{"profile":"wisps","scale":1.5}},
  {"op":"add","path":"/medium/temperature","value":{"base_kelvin":1200,"kelvin":2200,"strength":0.25}},
  {"op":"add","path":"/animation","value":{"start":1,"end":49,"frame":25,"tracks":[],
    "density":{"keys":[{"time":1}],"velocity":{"vector":[0,0.18125,0]}}}}
]}
```

Discover `medium.temperature` with `build/mote-render schema` or `mote_describe` section `snapshot`. Inspect the returned revision with `mote_inspect` view `resolved`. Omitting the object keeps the original path. An empty object enables uniform heat. All modes accept `strength` from 0 to 256, default 0.25. For Blackbody it sets the added linear luminance per metre at 3000 K and unit density before attenuation. It multiplies custom and baked RGB directly.

| Mode | Fields and units |
| --- | --- |
| uniform | `kelvin` from 1000 to 12000, default 2200. The colour is constant. Density scales the source by default. |
| density | Add `base_kelvin` in the same range. Temperature varies linearly from this value to `kelvin` across `density_range`, default [0,1]. The two density bounds must increase within [0,256]. Values outside clamp to the nearer endpoint. Reverse the temperatures to make thin regions hotter. The ramp reads the final scaled, moving density at each shutter time. |
| grid | Supply `values` and optionally `strength`. Include one temperature per density cell, X fastest, even in empty cells. Use 0 for no heat or 1000 to 12000 K. A fixed map rotates with the box and stays in place when density moves. Author it in the snapshot or replace individual cells through MCP, e.g. `/medium/temperature/values/7`. The app preserves the map and lets you change its strength and, for editable temperatures, the [colour response](#fire-colour-ramps). |

For animated grids `animation.density.temperature_transport` defaults to `fixed`. Select `follow` to transport cell temperatures with density and blend the resulting linear light. Keys may supply `temperatures` to override the base grid. Mixed grids can have an additional `radiance` array of nonnegative RGB triples, one per cell before strength. This is the light source before weighting and strength. The associated K values are representative. To edit the Kelvin values directly, remove the radiance array in the same edit. When present on a key, radiance needs that key’s temperatures.

Use `mote_validate` and `mote_render` at time 25 or `build/mote-render validate shot.mote --time 25`. Read `medium_stats.temperature` for the mode, strength, reference and occupied nonzero temperature range (`min_kelvin`, `max_kelvin`, both zero if none). `source_rgb` is the thermal source before weighting at the highest reported temperature. `extra_bytes` is already included in density `render_bytes`. The existing `emission` readout stays manual. A zero strength or an entirely cold fixed temperature map is reported as inactive. Both ramp and grid need a density field. The [RGB approximation](DESIGN.md#thermal-emission) has no spectral transport, fluid solver or host volume import.

### Fog density

A local box has **Uniform** density by default. **Bank** uses 64 layers that thin towards local positive Y. **Billows** uses a 64 × 48 × 24 grid of overlapping lobes. **Wisps** bakes three curved ribbons into 64³ cells. In Solstice choose **Fog → Density → Profile** and change **Density scale**. Press Return, then Command-R. Switching to Uniform removes the field and keeps the end temperature of any ramp as uniform heat. A fixed temperature map locks the profile until you remove the map. Command-Z restores the previous configuration. The box centre and size position the whole grid in world space. [Illustrated example](https://moterenderer.com/guide/#density).

Use `mote_describe` with section `snapshot`. On the original Solstice revision call `mote_edit` with the following arguments.

```json
{"scene":"solstice","changes":[{"op":"add","path":"/medium/density","value":{"profile":"billows","scale":1.5}}]}
```

Call `mote_validate` then `mote_render` with the returned revision. Inspect `medium_stats.density` in validation, `mote_status` or CLI `result.json`. It contains `profile`, `scale`, `resolution`, `active_cells` (positive scaled densities), `bytes` (the FP32 field alone) and `eye_density` at the camera centre after displacement by glass. Uniform has zero stored cells and unit density within the box. `total_extinction` and `total_scattering` are per unit density. Each cell multiplies those coefficients and emission by the same factor. Scale defaults to 1 and accepts 0 through 16. At zero the field stays editable and contributes no light or attenuation.

#### Sparse fog storage

Use **Fog → Density → Storage** and render. **Render grid** shows the layout and its size on the completed full frame. Hover for the active tile count. The CLI reads the same scene fields. For MCP, add a density object on Solstice revision 0 using `mote_edit`.

```json
{"scene":"solstice","changes":[{"op":"add","path":"/medium/density","value":{"profile":"wisps","scale":1.5,"storage":"sparse"}}]}
```

Use the returned revision for `mote_validate`, `mote_render` and `mote_inspect`. Replace `/medium/density/storage` with `"dense"` or `"auto"` and compare using the same settings. Omission resolves to `"auto"`. On a saved file run `build/mote-render validate FILE.mote`. Check `medium_stats.density` on validation or the completed job.

| Report | Meaning |
| --- | --- |
| `storage`, `layout` | Requested policy and actual representation. Uniform has no grid. |
| `active_tiles`, `tile_count` | Tiles with any positive density or independent light and total 4³ tiles, including partial edges. |
| `bytes`, `render_bytes` | Original dense field and working field in bytes. Sparse needs four bytes per directory entry plus 256 bytes per active tile, or 1024 per active tile with a nonzero-strength temperature ramp, grid or independent source. The host scene, temporary packing and Metal allocator overhead are separate. |

Auto requires at least 4,096 cells, at most a quarter of tiles occupied and fewer packed bytes. An empty field meeting these conditions qualifies directly. Other fields also require zero scattering, a pinhole, at least 32 cells along the dominant camera axis and estimated travel of at most one transverse cell per axis across the depth of the box. This heuristic can miss faster layouts. Compare GPU shading on your scene. Forced Sparse may be larger or slower. All three use the same cell values, clipping and sample coordinates. Changing profiles keeps storage until Uniform removes the field. Use Preview 46 or newer for Wisps and explicit storage. [Walkthrough](https://moterenderer.com/guide/#sparse-fog).

For a custom grid, put this field inside `medium` or supply the inner object as the value of the edit above.

```json
{"density":{"profile":"custom","resolution":[2,1,2],"values":[0,3,0,1]}}
```

Only `custom` accepts `resolution` and `values`. Both are required. Use 1 to 64 cells per axis and exactly X × Y × Z values between 0 and 16. Start at the lower corner. X changes fastest, then Y, then Z. The example has an empty left half. Its right half has density 3 at low Z and 1 at high Z. Use `mote_inspect` on `/medium/density/values` for paged reads. Replace `/medium/density/values/1` on that revision to edit the second cell. The app loads custom data, adjusts scale and saves the result. Changing profiles replaces custom cells. Use the CLI or MCP to author cells.

Run `python3 tests/interfaces.py --fog` and `python3 bench/density.py`. [Transport and limitations](DESIGN.md#density-grids) include hard cell edges, at most [two boxes with independent motion](#two-moving-grids) and [bounded OpenVDB import](#openvdb-import).

### Tapered strands

Open **Plume** on the Mac. The feather has 411 strands and 4,172 segments across four meshes. Pick a group on the image or select **Lagoon** in the outline. Set **Width scale** to 1.65, render and undo with ⌘Z. The scale applies to all instances of that group. The status bar shows the instanced segment count and the tooltip includes triangles. Save a scene to keep the edit.

```sh
python3 fixtures/plume.py > build/Plume.mote
build/mote-render render build/Plume.mote --spp 32 --aovs geometry --format all --output build/feather
python3 tools/mote_mcp.py --scene fixtures/whiskers.mote
```

A strand mesh contains only `strands`. Each count consumes at least two consecutive local XYZ centres in metres, root to tip. Every pair of neighbours within one polyline makes one round-ended segment. Counts must consume the entire array. Supply one diameter for the group or one per point. For example, the second strand below has a constant diameter of 0.01 m.

```json
{"strands":{"counts":[3,2],"points":[[0,0,0],[0,1,0],[0.2,2,0],[1,0,0],[1,1,0]],
            "widths":[0.04,0.025,0.002,0.01,0.01],"width_scale":1}}
```

Diameters range from 1e-7 to 1e5 m before the optional multiplier (0.01 to 10, default 1). Coordinates have magnitude at most 1e6 per component. Consecutive centres must be at least 1e-7 m apart in FP32. Use a local origin near fine geometry. The limits are 1,048,576 segments per group and 16,000,000 instanced triangles and segments combined. The MCP session size limit applies independently.

Use `mote_describe` with `section=snapshot` and follow `properties.meshes.items.properties.strands`. On [Whiskers](../fixtures/whiskers.mote) inspect `/meshes/0/strands` with `mote_inspect` and `view=resolved` for defaults. Pass the following arguments to `mote_edit`. Read the returned revision with `mote_inspect` and give the same revision to `mote_render` with `aovs=geometry`. Replace points, counts and widths together when their lengths change.

```json
{"scene":"whiskers","changes":[{"op":"add","path":"/meshes/0/strands/width_scale","value":1.65}]}
```

The geometry pass identifies the instance and the one-based segment within the whole mesh in source order. IDs are local to this snapshot. Use [hair](#hair-material), diffuse, conductor or a compatible layered surface. Solid glass, interiors, explicit OpenPBR opacity inputs, mesh UVs, subdivision and displacement are unsupported. Individual segments overlap at bends. A near plane or a ray starting inside a joint can expose an internal surface. No curved spline segments, animated control points or minimum pixel width yet. See [measurement limits](RESULTS.md#tapered-strands).

### Groom import and picking

After rendering [Reeds](../fixtures/reeds.mote) with geometry enabled, click an orange stem in the Mac app. **Selection** shows the strand and segment within that strand, both counted from one. The stems have source IDs 45, 19 and 71 from left to right. Width scale still edits the group. Selecting an object in the outline clears the individual hit.

```sh
build/mote-render strand fixtures/reeds.mote --instance 2 --primitive 4
python3 fixtures/plume.py --roots > build/Quill.mote
build/mote-render render build/Quill.mote --spp 32 --aovs geometry --format all --output build/quill
python3 tools/mote_mcp.py --scene fixtures/reeds.mote --scene build/Quill.mote
```

Use `mote_describe` with `section=strand`. Call `mote_strand` with `{"scene":"reeds","instance":2,"primitive":4}`. Use one-based IDs from the same revision's geometry pass. The CLI and MCP return zero-based array indices for mesh, strand and local segment. This hit returns `{"mesh":1,"strand":1,"segment":1,"id":19,"root_uv":[0.5,0.5]}`. A missing ID or UV stays absent. Background, non-strand instances and out-of-range IDs fail. Render the edited revision for fresh hits after topology edits.

Two optional arrays live in each `strands` object. Supply one entry per strand, in source order within the mesh.

- `ids` holds distinct signed 32-bit integers. Changing an ID has no effect on traversal or colour. A source ID can repeat in another group. Keep the instance and mesh with it.
- `root_uvs` holds finite UV pairs, each component between −1,000,000 and 1,000,000. Bind the `st` set for a colour, roughness or emission texture on a compatible material. The sample stays constant along the strand. There is no surface parameterisation for a tangent-space normal map. Quill uses a two-row colour ramp across the feather.

Use `mote_inspect` for either array. For example, pass `{"scene":"Quill","changes":[{"op":"replace","path":"/meshes/1/strands/root_uvs/0","value":[0.4,0.75]}]}` to `mote_edit`. Inspect and render the returned revision. Change counts, IDs, UVs, widths and points atomically when changing lengths.

[OpenUSD](USD.md#linear-basiscurves) supplies diameters and optional uniform `primvars:id` and `primvars:st`. In Blender 5.3.1 use a Hair Curves object (`CURVES`) with open Poly splines and a positive point-domain `radius`. The evaluated render engine and [file converter](#blender-scene-import) double radii to get local diameters. A curve-domain integer `id` and float pair `surface_uv_coordinate` carry identity and root UVs. IDs must be unique across the source object. Curves group by material slot, preserving order within each group. Non-Poly or cyclic hair and missing radii are errors. Legacy curve objects and particle hair are outside this path.

Use `--scene fixtures/reeds.usda` with the optional USD reader, or `--blender-scene "$RUN/Reeds.blend"` with the trusted fixture from `make test-blender`. For Blender use `mote_import_scene` with `scene=Reeds` and `lighting=source`, then pass the returned revision to `mote_strand` or `mote_render`. Imports freeze the evaluated geometry. The Blender converter reports strand and segment totals separately from triangles. See [test evidence](RESULTS.md#linear-groom-exchange).

### Hair material

Open **Tresses** to compare Amber, Pearl and Ink under the same four lights. Pick a material in the outline. In **Selection**, try changing Amber’s melanin from 0.7 to 2. Press Return and render. Undo and render again. For an existing strand object such as [Reeds](../fixtures/reeds.mote), choose **Apply Hair** under **Strands**. This creates a material for just that instance and preserves a basic root colour map. The previous material remains available. While this is the most recent edit, the same button offers **Undo Apply Hair**. After undo it offers **Redo Apply Hair**. [Reeds](RESULTS.md#reeds-joint-shading) is a geometry test with three intentionally wide polylines. Apply Hair changes their illumination and preserves the number of strands, their diameters and their angular silhouettes. A later edit to a shared material affects every instance that uses it.

Use `{"kind":"hair","color":[1,1,1]}` in a snapshot. Bind it to an open linear strand mesh. Omitted optional fields take the following values.

| Field | Default | Range and meaning |
| --- | --- | --- |
| `color` | Required | Linear RGB in [0, 1], dye transmission across one diameter. White leaves the pigment unchanged. |
| `melanin` | 0.5 | 0–10 relative pigment concentration. Zero removes pigment. |
| `redness` | 0.1 | 0–1 fraction of pheomelanin. Inactive at zero melanin. |
| `longitudinal_roughness` | 0.3 | 0.08–1, **Along strand** in the Mac inspector |
| `azimuthal_roughness` | 0.3 | 0.05–1, **Around strand** |
| `cuticle_tilt` | 2 | −10 to 10 degrees, signed relative to root-to-tip order |
| `ior` | 1.55 | 1.01–3, with air outside |
| `absorption` | [0, 0, 0] | Additional nonnegative RGB extinction per metre. A thicker strand absorbs more. |
| `maps.color` | Omitted | Zero-based texture index. Multiplies dye by one colour per strand using `root_uvs` and `st`. |

```sh
python3 fixtures/tresses.py > build/Tresses.mote
build/mote-render validate build/Tresses.mote
build/mote-render render build/Tresses.mote --backend metal --spp 32 --seed 42 --format all --aovs geometry --output build/tresses-first
python3 tools/mote_mcp.py --scene build/Tresses.mote
```

`mote_describe` with `section=snapshot` and CLI `schema` share `properties.materials.items`. Inspect `/materials/0` with `view=resolved` to include defaults. On a server started with `--scene fixtures/reeds.mote`, use this `mote_edit` payload to change the orange stems. For a shared material, replace `/materials` with a copy including the new entry and point just one `/instances/N/material` at its index in the same edit.

```json
{"scene":"reeds","changes":[{"op":"replace","path":"/materials/1","value":{"kind":"hair","color":[1,1,1],"melanin":0.25,"redness":0.8,"cuticle_tilt":3}}]}
```

Use the returned revision in `mote_inspect`, `mote_validate` and `mote_render`. Use `add` for omitted fields and `replace` for authored values. Compare the returned raw film with the CLI rendering of the exported snapshot. [Tests](../tests/hair.py) vary each field independently. The hair material rejects GGX alpha, emission, normal maps, roughness maps and non-strand assignments. Host curve readers bring in geometry and supported attributes. They do not translate native host hair shaders. [Scattering assumptions](DESIGN.md#fibre-scattering) and [measured limits](RESULTS.md#fibre-scattering) apply to CPU and Metal.


### Moving water

In **Studies → Breeze**, select **Lake surface** to edit the eight components under **Waves**. Set **Height scale** to 0 for flat water. **Reverse** changes only wave travel. The shot runs from 1 to 96 at 24 fps. Frame 97 would repeat the opening pose. Leave it out of a loop.

To judge motion blur, compare frames 46 to 48 with the shutter off and with four midpoint slices from −0.5 to +0.5 frames. Motion vectors describe the moving mesh. A highlight or the image of the stationary boat can cross several triangles in one frame. The app, CLI and MCP all use the same mesh. The [continuous surface comparison](RESULTS.md#grazing-wave-contacts) is a separate benchmark.

```sh
python3 fixtures/wild.py Breeze > build/Breeze.mote
build/mote-render validate build/Breeze.mote
build/mote-render evaluate build/Breeze.mote --time 47 > build/Still.mote
build/mote-render render build/Breeze.mote --time 47 --backend metal --hit-order stable --spp 64 --seed 42 --aovs motion --format raw --output build/breeze-47
```

For an existing flat mesh, add a `waves` object to `animation`. A one-component example using mesh zero follows.

```json
{
  "start": 1, "end": 96, "fps": [24, 1], "tracks": [],
  "waves": {
    "mesh": 0, "period": 96, "scale": 1, "reverse": false,
    "terms": [{"kx": 1.6, "kz": -11, "amplitude": 0.0016, "cycles": 7, "phase": 0}]
  }
}
```

| Field | Units and limits |
| --- | --- |
| `mesh` | Zero-based index of one flat, indexed XZ mesh facing local +Y. Up to 262,144 vertices and 524,288 triangles. Coordinates within ±10,000 local metres. No authored normals, refinement or competing mesh animation. All instances share the deformation. |
| `period` | 1 to 1,000,000 whole frames from the shot start, independent of output step. |
| `scale`, `reverse` | Height multiplier from 0 to 10, default 1. Boolean direction switch, default false. |
| `terms` | One to eight components. `kx` and `kz` are signed angular frequencies from −1000 to 1000 rad/m. At least one must be nonzero. Wavelength is 2π divided by the length of this pair. |
| Per component | `amplitude` from 0 to 10 m before scaling, `cycles` from −1024 to 1024 whole turns per loop, optional `phase` from −1000 to 1000 radians, default 0. Zero cycles freezes one term. |

With Mote Scene, use `mote_describe` with section `snapshot` and `mote_inspect` with view `resolved` at `/animation/waves`. For Breeze pass the following changes to `mote_edit` with the current scene and revision. Use `add` for absent optional fields.

```json
[
  {"op":"replace","path":"/animation/waves/reverse","value":true},
  {"op":"replace","path":"/animation/waves/scale","value":1.5},
  {"op":"replace","path":"/animation/waves/terms/0/cycles","value":-7}
]
```

Read `wave_stats` in `mote_validate` and the completed still’s `mote_status`. Check the mesh, counts, settings, terms, wrapped fraction and sampled local vertex range `min_y` to `max_y`. These bounds describe the playhead. Inspect at a time or use `evaluate` to freeze positions and normals. Keep the original scene to edit the waves.

The [wave equation](DESIGN.md#moving-water) drives triangle geometry. Short waves can disappear between vertices and a grazing ray can miss a narrow crest. Motion vectors track surface points. Reflections move independently. The boat and lighting are fixed. No wake, fluid simulation, moving fill in Sounding or animated USD export. See [measured limits](RESULTS.md#moving-water).

### Shutter and reconstruction

```sh
build/mote-render render fixtures/motion.mote --time 13 --spp 128 --format all \
  --filter gaussian --filter-radius 1500 --aovs motion --seed-mode per_frame \
  --shutter '{"open":-0.25,"close":0.25,"slices":8,"pattern":"stratified"}' --output build/shutter
```

The Mac Render inspector exposes timing for animated shots and pixel filters for all renders. Set `animation.shutter` on a scene, or override it with `--shutter` on `render`, `validate` or `sequence`. Use the same JSON object as `shutter` on `mote_render`, `mote_validate` or `mote_sequence`. Alternatively write an immutable revision with `mote_edit` at `/animation/shutter`. The registry exposes both that path and the sequence override. Presets store reconstruction and seed policy. Shutter timing belongs to the shot.

- Open and close are offsets from the playhead in frames, each in [−10, 10] with open ≤ close. An absent shutter or two zeroes reproduces instantaneous rendering. Equal nonzero offsets sample one shifted instant. Eight slices by default, range 1–256, capped by spp. `stratified` shares one seeded random time across the film per stratum. `midpoint` trades stochastic time noise for possible strobing. A short budget can leave distinct steps on fast motion. The whole path sees one pose. There is no extra exposure gain. Keys beyond the delivery range provide shutter handles.
- An active shutter needs fixed sampling. Select `none`, `geometry` or `motion`. Adaptive allocation, sampling statistics and `all` are rejected because paths grouped at a shared time are correlated. Picks, normals, depth and motion use the sharp playhead. The free camera is an instantaneous navigation preview. Model imports and direct Blender renders do not acquire shutter controls.
- `filter` is `box` (default), `tent` or `gaussian`. `filter_radius` is 0 for automatic or 1–4000 thousandths of a pixel. Automatic radii are 0.5, 1 and 1.5 pixels respectively. Box and tent use independent axis support. Gaussian uses a circular cutoff at three standard deviations. Radius affects pixel integration only. `seed_mode` is `locked` or `per_frame`. The latter derives `effective_seed` from the signed integer floor of the playhead and the authored seed. Static scenes preserve the authored seed.
- For an animated scene choose `aovs` equal to `motion`. It includes geometry plus `frame.motion` in raw mode and `frame.motion.exr` with OpenEXR images. Fetch `motion` or `motion.exr` with `mote_output`. Each top-first 20-byte little-endian record contains four float32 values (previous X/Y then next X/Y in pixels) and uint32 validity bits (1 previous, 2 next). Positive X points right and Y down. Time offsets are ±1 frame regardless of output stride. Missing frames, masked objects, lights, background and projections outside the camera frustum give zero and clear the corresponding bit. A valid projection can still be occluded. The pass rejects refined or displaced meshes. `all` retains its previous geometry plus sampling meaning.

## CLI

```sh
make build/mote-render
./build/mote-render info
./build/mote-render schema
./build/mote-render validate fixtures/studio.mote
./build/mote-render render fixtures/studio.mote --backend metal --seed 42 --spp 128 --width 640 --height 480 --format all --output build/my-studio
make test-interfaces
```

Run the binary from any directory in the source checkout. Metal sources are resolved relative to the executable. The defaults are Metal, seed 42, 32 samples per pixel, the authored film and images. The CPU backend needs no GPU work. Choose `--light-sampling power` (default, includes 1/8 uniform probability) or `--light-sampling uniform`. By default both stratify the first light choice. `--sampler independent` switches film and first light sampling to independent jitter. `--depth` sets the maximum scattering events (1–64, default 10). `--roulette` sets the first event eligible for path termination (1–65, default 3, above depth disables roulette). Shortening depth can lose energy. The [Atelier comparison](RESULTS.md#control-coverage) uses both samplers.

`schema` prints control version 1, the render properties, snapshot JSON schema and pixel ceiling. Option names use dashes on the CLI and underscores in JSON. `validate` accepts all the render settings except the output directory and checks the scene and settings before device creation. Use `info` for device and build capabilities, then verify actual rendering separately. All effective render options appear in result.json. A successful render publishes a **new** directory containing result.json plus the requested files. Existing output is never replaced. Both dimensions must be overridden together. The original camera frustum remains fixed, so preserve its aspect for square pixels. Maximum 16,384 per side, 33,554,432 pixels, 65,536 spp, unsigned 32-bit seed. Output progress reports completed and total samples. SIGINT and SIGTERM are checked between submissions and before publication. A forced kill can leave a hidden staging directory. Exit zero indicates success. Errors go to stderr.

| Format | Files |
|---|---|
| images | frame.png Reinhard + sRGB preview and, if built with OpenEXR, frame.exr RGB half linear |
| raw | frame.rgba little-endian float32 RGBA, top row first, alpha 1, linear RGB in sRGB primaries, no header |
| all | Both sets |

Build `make build/mote-render-usd` with the separate [headless SDK](USD.md) for the same options on .usd, .usda, .usdc or [self-contained .usdz](USD.md#usdz-import-work). The initial USD film is 160 × 120. Only this standalone loader performs [stage units and up-axis conversion](USD.md#translation-contract). Use trusted stages. Asset resolution is outside the snapshot interface. Verify with `make test-cli-usd`. The Blender worker and MCP render jobs use the host-free executable. `./build/mote-render-usd snapshot fixtures/lens-zup-cm.usda` writes the converted static snapshot as JSON to stdout. The conversion retains evaluated geometry, material values, camera and emitters. It drops USD identity, history, layers and authored structure.

### Finish a render

Choose **File → Finish with Blender…** or open the **Export** menu after a render. This starts a separate offline Blender process with [the same installation requirements as scene import](#blender-scene-import). Changes take effect on **Update Preview**. **Reset** restores the controls. Save an 8-bit sRGB PNG or top-first linear float32 RGBA. The main viewer, previous render, normal exports and render presets keep their original behaviour.

```sh
build/mote-render render fixtures/studio.mote --spp 32 --format raw --output build/original
build/mote-render finish build/original --view agx --exposure 0.5 --denoise metal --mix 75 --output build/display
build/mote-render compare build/original build/display
python3 tools/mote_mcp.py --enable-finishing
```

| CLI and MCP control | Default | Behaviour |
|---|---|---|
| `view` | `agx` | AgX, `standard` or `neutral` (Khronos PBR Neutral) on Blender’s sRGB display |
| `exposure` | 0 | −10 to +10 stops before the view, PNG only |
| `denoise` | `off` | `metal` or `cpu` for OIDN RT HDR with colour only. Failure on the chosen device fails the job |
| `mix` | 100 | Integer percent denoised colour, inactive when off. Applies to both outputs |

Use `mote_describe` with `{"section":"finish"}` when enabled. After rendering `raw` or `all`, call `mote_finish` with e.g. `{"job":1,"denoise":"metal","mix":75,"exposure":0.5}`. Use the returned **new** job number for `mote_status`, `mote_cancel`, `mote_output` (`rgba` or `png`) or `mote_compare`. A finish job cannot feed another finish or a render preset. Reapply the settings to the original. Every job counts towards the session cap. No source path can be passed. A completed report includes dimensions, resolved settings, view, versions and stage times. CLI output contains `frame.rgba`, `frame.png` and `result.json`. Run `make test-finish` for the optional checks.

The source uses linear Rec.709 primaries. Denoising clamps negative RGB inputs to zero for filtering. View and exposure leave the linear RGB and alpha untouched. With denoising off, the complete linear output is byte-identical. The PNG is opaque RGB. There is no temporal processing, albedo or normal guidance, arbitrary colour configuration or per-pass processing.

### Performance and linear comparison

Use `build/mote-render schema` or `mote_describe` sections `performance` and `comparison`. No profiling switch is needed. Completed native result.json and `mote_status` include `performance`. The wall stages `load_ms`, `setup_ms`, `integration_ms` and `resolve_ms` add to `render_ms`. Integration includes lazy pipeline setup and batch completion checks. Resolve includes the optional geometry pass. `write_ms` is separate and excludes metadata serialization, final publication and process overhead.

Click the elapsed time in the Mac app’s status bar after a render. **Copy** copies the reported timings, backend, device for Metal renders, dimensions and sample budget. No paths or scene names are included. The first preview appears only for an intermediate image. The total includes queue delays through publication. GPU shading measures the beauty commands only.

On Metal inspect `performance.metal`. The nested `shaders` record gives host wall times `library_ms` and `pipeline_ms` and object counts `libraries` and `pipelines`. These include reading shader sources, creating libraries, selecting and specialising functions and creating compute pipelines. A new object can still benefit from the system cache. `acceleration_wall_ms` covers geometry validation, uploads, acceleration builds and waits. It includes the GPU work measured by `acceleration_ms`. These measurements overlap the wall stages. Use [the Studio benchmark](RESULTS.md#metal-startup-timings) to separate first use from repeat renders.

`acceleration_commands` counts completed build command buffers. `meshes_reused` and `acceleration_reused` distinguish three paths in a persistent renderer. Fresh CLI and MCP jobs each start a new process.

| Meshes reused | Acceleration reused | Build work | Mac timing panel |
| --- | --- | --- | --- |
| No | No | One or more mesh batches, then instances | Acceleration build |
| Yes | No | One instance build | Instance build |
| Yes | Yes | No build commands | Acceleration build shown as Reused |

The remaining Metal times use command-buffer timestamps inside the wall stages. Beauty includes pilot sampling and queue compaction. Displacement includes the final device evaluations. Acceleration reuse reports zero build time and scratch allocation for that draw. Acceleration bytes, build scratch peak and atlas texel bytes are partial counters with different lifetimes. They cannot establish the total memory peak. Base jobs using sample tracking report `mapped.anisotropic` and `mapped.glass_footprints`. Layered jobs use the `layered` object and additionally report `procedural`. The flags identify the shader selected for the entire scene. They do not count individual ray events.

To measure the three-light OpenPBR scene over stdio run [the quality benchmark](../bench/quality.py) with `python3 bench/quality.py`. Add `--large` to save a 960 × 600 preview and linear files under the printed build directory and verify a standalone replay. See [the measured sample budgets](RESULTS.md#studio-convergence-over-mcp).

For a local CLI example, from the repository root with fresh output directories run

```sh
build/mote-render render fixtures/studio.mote --backend cpu --format raw --output build/ref
build/mote-render render fixtures/studio.mote --backend metal --format raw --output build/candidate
build/mote-render compare build/ref build/candidate
build/mote-render compare build/ref build/candidate --region 30 20 80 50
```

In MCP use `mote_compare` with `{"reference":1,"candidate":2,"region":[30,20,80,50]}` after both jobs finish. Only jobs in this server session are selectable. Use `raw` or `all` on both jobs. Resolution must match. Omit region to compare the complete frame. A region starts at zero-based top-left X and Y and has positive width and height in pixels.

The [native comparison](../src/comparison.h) reads linear float32 RGB before display conversion, one row at a time. It reports overall and per-channel RMS error, mean signed candidate minus reference bias by channel, number of pixels with any numeric RGB difference, and the first absolute peak in film order with full-frame coordinates. A match has a null peak location. Relative L2 divides the RGB difference norm by the reference norm. For a black reference it is zero for a match and null otherwise. The inputs must have opaque alpha. It does not compare EXRs, AOVs or raw bytes. Use a byte comparison as a separate replay check.

### Adaptive sampling and statistics

```sh
./build/mote-render render fixtures/studio.mote --spp 256 --min-spp 16 --pilot-spp 16 --noise-permille 40 --aovs all --format all --output build/measured
python3 bench/adaptive.py
```

The default noise target is zero, giving fixed sampling. For adaptation, spp is the maximum number of **beauty** samples per pixel. The minimum must be no larger. The separate pilot estimates the sample count needed for a luminance standard error target of noise_permille / 1000 times max(mean, 0.01). Example 40 means 4%. The estimate can miss rare paths, colour noise and high-frequency detail. A target is not a guarantee. The pilot is skipped if minimum equals maximum. See [measured trade-offs](RESULTS.md#adaptive-sampling-and-statistics).

Use `--aovs sampling` for per-pixel statistics or `--aovs all` to include geometry too. These are independent of `--format`. Raw output includes frame.stats, top row first, little-endian 16-byte records, Python struct `<I3f`. With OpenEXR the image set includes frame.sampling.exr. The channels in raw order are samples (uint32 beauty count), luminance (float32 average), variance (float32 sample variance using N − 1) and standardError (float32 square root of variance / N). Variance and error are zero with a single sample and unreliable for small N. For stratified sampling they are diagnostic estimates. They do not bound bias or account for sample correlation.

Adaptive or measured jobs return sample_stats in result.json and completed MCP status. It reports minimum, maximum, mean, beauty_paths and pilot_paths. Progress follows the scheduled maximum, so a pixel may have finished earlier. Discarded pilot work counts toward time. Use fixed sampling for deterministic reference costs.

### Geometry passes

```sh
./build/mote-render render fixtures/studio.mote --aovs geometry --format all --output build/passes
exrheader build/passes/frame.geometry.exr
```

Default `--aovs none`. With `geometry`, raw and all include `frame.geom`. With OpenEXR, images and all include `frame.geometry.exr` alongside the usual beauty. Without OpenEXR, choose raw or all. The standalone USD CLI also accepts this option. The [Hydra delegate](USD.md#hydra-settings-and-outputs) also accepts each output separately.

Each top-first pixel has a 32-byte little-endian record, Python struct `<4f4I`. No header. Resolution is in result.json. EXR stores the same fields in [typed channels](https://openexr.com/en/latest/ReadingAndWritingImageFiles.html).

| Raw order | Native EXR | Meaning |
|---|---|---|
| float32 × 1 | Z | Positive axial camera depth in metres |
| float32 × 3 | N.X, N.Y, N.Z | Exterior world geometric normal, Mote Y up. Rectangles use their emitting normal even when viewed from behind |
| uint32 × 4 | id.instance, id.material, id.primitive, id.light | One-based instance, material, mesh-local triangle and finite light indices. Points of positive radius use outward sphere normals. Suns and zero-size points have no geometry ID. Zero for absent values |

A miss is all zeros. The first visible boundary includes glass and opaque lamp backs. One ray passes through each pixel centre and the pupil centre, preserving film shift. The pass ignores stochastic fog, focus blur and jitter, so it can differ from the beauty at edges. IDs are local to the current snapshot. No stable mapping across edits, coverage masks or Cryptomatte.

### Snapshot v1

[Studio](../fixtures/studio.mote) is an authored JSON example in right-handed metres, Y up. Limit 256 MiB and 16 million stored triangles. Unrefined triangle snapshots may reach 32 million triangles counting placements. Strands, point expansion and refinement keep the earlier 16 million limit. Only use unique keys. Width and height specify the film. Camera eye is a point, forward a unit vector, right and up orthogonal vectors spanning half the film at unit distance. Optional shift is an XY pair in these half-spans. Optional radius is the pupil radius in metres with positive axial focus for nonzero radius. The defaults give a centered pinhole. Optional `camera.near_clip` and `camera.far_clip` are distances along the optical axis in metres, zero through 1,000,000. Each defaults to zero, which disables that plane. An enabled far plane must be beyond the near plane. The range applies to the first camera intersection and pinhole geometry passes. Depth is still measured from the eye. The near plane starts primary fog flights and determines supported glass membership. Shadow and bounced rays keep their own distances. Use `light` for one analytic emitter or `lights` for an array of 1–64. The environment can accompany either or provide all the illumination. A rectangle has a center, orthogonal half edges u and v, and RGB emission towards u cross v. Optional medium takes extinction per metre, scattering albedo and g. See [global fog](#global-fog) for lighting and glass limits.

Use zero-based local triangle indices and an array of positions per mesh. Instances reference mesh and material by index. Optional integer mask ranges from 0 to 255, default 255. Zero hides the instance. All nonzero legacy values enable the separate ray visibility settings. Their optional transform contains three basis columns then a translation, identity by default. Materials carry kind and RGB color. Diffuse uses albedo. Conductor uses F0 and requires alpha in [0.02, 1]. Dielectric requires ior in [1.01, 3] and accepts alpha zero for ideal glass or the same range for roughness. Glass defaults to clear. The optional dielectric field `"absorption": [9, 1.25, 3.5]` gives the three nonnegative absorption coefficients per metre. Transmittance is exp(−coefficient × distance) per channel. The required color field remains unused on glass. For nonzero absorption each indexed edge must have one oppositely directed mate within the same mesh. Use outward winding and share indices across seams. For triangle shells keep the camera in air and avoid intersecting or nested shells. See the [sphere exception](#nested-glass). See [transport limits](DESIGN.md).

Dense position, normal, texture tile RGB, UV and index arrays can alternatively use `{"count":N,"zlib":"…"}`. Count vectors for float32 triples (positions, normals or tile RGB) and pairs (UVs), or individual uint32 indices. Encode contiguous little-endian bytes with zlib then base64. Only tile pixels may add `"encoding":"rgb8"` for normalized unsigned bytes or `"encoding":"rgb16f"` for IEEE half. Both still count as 12 bytes per RGB texel towards the unpacked limit. For indices alone, optional `"delta":true` stores the difference from the preceding index modulo 2³², starting from zero. The aggregate unpacked stream budget is 512 MiB per snapshot. These arrays are lossless at the renderer’s precision and use the same mesh checks. Replace the complete packed object to edit it, or supply a normal JSON array instead. Use `mote_inspect` in snapshot mode to retrieve large blocks.

### Ray visibility

Each instance accepts a `visibility` object with three optional booleans, all true by default. Camera includes the geometry pass. Shadow applies to analytic light and environment connections. On ideal glass, turning it off replaces direct refractive caustics with a straight connection. Primary refraction remains visible. Secondary includes indirect surfaces and ideal glass bounces. Keep secondary visibility on for camera-visible solid dielectrics. The object-wide mask takes precedence. To leave only the cast shadow, add `{"camera":false,"secondary":false}` at `/instances/1/visibility` with `mote_edit`. Use `replace` when that field is present. Read the three defaults with `mote_inspect` in resolved mode, and check both beauty and geometry. In Blender use **Object Properties → Mote Ray Visibility**. Settings apply to that evaluated object's mesh instances, including all material slots.

For [MaterialX looks](MATERIALS.md#visibility-assignments) use `mote_materialx` actions `looks`, `inspect`, `apply` and `export`. Set `visibility_only` to true on look export for any material type. The optional XML workflow requires the layered build. Native visibility is also in the base renderer. The [transport tests](RESULTS.md#ray-visibility-and-filename-tokens) distinguish direct connections from bounced rays. Class exclusions are artistic changes to transport. A mesh that is invisible to the camera can still occlude lights.

### Analytic lights and mesh emission

```json
{
  "lights": [
    {"kind":"sun","direction":[0,1,0],"irradiance":[3,2.8,2.5],"angle":0.0092},
    {"kind":"point","center":[0,2,1],"intensity":[2,1,0.5],"radius":0.05}
  ]
}
```

Omit `kind` for a rectangle. A point’s `intensity` is W/sr, `radius` is metres up to 10⁶. A sun’s unit `direction` points **towards** the light. Its `irradiance` is W/m² at normal incidence and `angle` is full diameter in radians up to π. Size defaults to zero for sharp shadows. Positive values start at 10⁻⁶. Increasing size softens shadows at fixed power or irradiance. Finite suns can overlap the environment. The light table is separate from diffuse mesh emission.

For a diffuse material, optional `"emission":[2,1,0.5]` supplies two-sided scene-linear radiance, default black. An optional `"maps":{"emission":0}` multiplies the authored radiance by texture 0. Use `"space":"hdr"` for linear texture values above one. Light from these meshes is sampled only when a path hits them.

Use `mote_describe` with `section=snapshot` for the schemas. After `mote_import_scene` with `lighting=source` inspect `/lights`, edit paths such as `/lights/0/angle` or `/materials/0/emission` through `mote_edit` and pass the revision to `mote_render`. Edit the three direction components together to preserve unit length. MCP omits World pixels from the import summary. Inspect `/environment/pixels` on the source revision or retrieve the snapshot in pages.

### Environment lighting

```json
{"width":1,"height":1,"pixels":[[0.4,0.55,0.8]],"intensity":1.5,"rotation":0,"sampling":"luminance"}
```

Use this record as the optional root `environment`. A 1 × 1 map is constant. Supply nonnegative scene-linear RGB in sRGB primaries, row-major from the north pole (+Y). Image centre looks down −Z, one quarter to its right looks toward +X. Intensity multiplies all rays (default 1). Rotation in degrees (−360 to 360, default 0) moves the centre toward +X for positive angles. Use luminance (default), uniform or bsdf for [sampling](DESIGN.md#infinite-environment). This is independent of rectangle selection. Maximum 4096 columns, 2048 rows and 1,048,576 total texels. Piecewise constant cells, no filtering, portals, visibility switches or separate backplate.

With OpenEXR, `./build/mote-render environment SKY.exr` prints one descriptor for a single flat scanline file. Require RGB float or half, full resolution, equal zero-origin display and data windows. Treat untagged maps as native orientation. A latlong envmap tag selects 180° to face +Z. Reject other envmap tags. Samples occupy cells, so duplicated endpoint rows or columns in some OpenEXR panoramas are approximate. No colour transform, negative values, exposure metadata or alpha processing. Other channels are ignored.

Launch `python3 tools/mote_mcp.py --environment SKY.exr` to populate `mote_info.environments`. Repeat for more maps with distinct stems. Use `{"op":"add","path":"/environment","environment":"SKY"}` in a `mote_edit` change and optionally remove the old light in the same revision. Replace existing maps with replace. The same session byte limits as PNG apply. The map stays fixed at launch. Clients can also author, inspect, page and edit the numeric fields and individual pixels.

### Layered surfaces

See [OpenPBR and MaterialX](MATERIALS.md) for the optional open_pbr_surface material variant, all 41 parameters, typed patterns, HDR texture import, Blender panel and XML interchange. The CLI info line reports openpbr=1 when compiled. The same revision, validation, cancellation, output and replay protocol applies. A mesh with surface emission can light a scene by itself. The baseline material constraints below still apply to their original kinds.

For [stock XML graphs](MATERIALS.md#stock-graphs), send `mote_materialx` with `action` set to `library` and `category` set to `randomcolor`, `randomfloat`, `UsdTransform2d` or `open_pbr_anisotropy`. Use `inspect` for source XML, then `apply` with `dry_run` to validate against a particular revision. For the axes probe supply `bindings` of `[{"node":"bands","index":0}]` with a raw texture in that slot. The swatch probe needs a UV mesh and no images. Reapply edited source XML to change the original seed or bounds. Use `mote_inspect` on the resulting revision to see the lowered nodes. Export preserves the evaluated graph and can fold away the original controls.

### Surface attributes and textures

For OpenPBR shaders, `mote_describe` section `openpbr` lists `texture_derivatives` and `looks.filename_tokens.variant_scope`. Both `mote_validate` and completed `mote_status` can return [footprint_stats](MATERIALS.md#texture-derivatives) alongside `refinement_stats`. Check `fallback` after editing a coordinate graph, or after applying XML. A supported material can include a lookup that still uses the mesh footprint. Change `/textures/0/filter` with `mote_edit` to compare linear and mipmapped reconstruction.

To check [piecewise mappings](RESULTS.md#piecewise-texture-coordinates), inspect `texture_derivatives.nonlinear` and `limits`, then change a linked ramp, mask or endpoint in `/materials/0/nodes`. In the [ease chart](../tests/piecewise.py) replace `/materials/0/nodes/upper/inputs/in2` from 0.75 to 0.55. Render both revisions with `format` set to `raw` and compare the jobs with `mote_compare`. Use `mote_materialx` to export, then apply with its returned bindings. Recheck `footprint_stats` and linear colour. Equivalent XML may use more instructions.

The v1 additions are optional. See [Weave](../fixtures/weave.py) for a self-contained example. Mesh `normals` has nonzero object-space triples in `values` and one index per triangle corner in `indices`. Each `uv_sets` entry has a unique `name`, UV pairs in `values` and the same corner indexing convention. Index arrays are independent of positions, so seams do not break the shell. Geometry passes still report world geometric normals. For [smooth glass](RESULTS.md#smooth-glass-texture-filtering), edit the mesh normal values and select a mipmapped texture filter on the receiver. Propagation is automatic for ideal native glass. An active tangent normal map stops propagation at that surface. Set its strength to zero to disable it. Inspect `glass_footprints` under the applicable Metal [pipeline profile](#performance-and-linear-comparison).

A root `textures` array holds images. Each has width, height and tiles. Each tile has a number and a flat array of RGB triples named pixels, bottom row first, components in [0,1] except for HDR. Use 1001 for a single image. UDIM uses 1001 + U + 10V, U from 0 to 9, maximum tile 1999. All tiles of one texture share dimensions.

| Setting | Choices and effect |
|---|---|
| space | linear (default, Rec.709 primaries), srgb (decode before filtering), raw (data) or hdr (linear up to 65504 for graphs) |
| wrap | repeat (default), clamp or udim. When sampling an existing tile, bilinear taps enter available neighbours and clamp at missing edges |
| missing | Linear or raw RGB for a missing centre tile. Default black |
| filter | trilinear (default), linear (bilinear at level zero), nearest, anisotropic2, anisotropic4, anisotropic8 or anisotropic16. The suffix limits major-axis samples, including ideal native glass with flat or interpolated normals |
| bias | −16 to +16 in mip levels, default 0. Positive selects coarser levels |

Optional material `maps` selects one `uv_set` (default st) and at least one texture by zero-based index. `color` multiplies diffuse albedo, conductor F0 or [hair dye](#hair-material). `roughness` replaces the metal or glass alpha using the square of the selected raw channel, clamped to at least 0.02 except zero for ideal glass. Set `roughness_channel` to red (default), green or blue. The conductor still requires a constant alpha. `normal` is a raw tangent-space RGB map. With `normal_y` positive (default), green points along increasing V. Choose negative for inverted green. This is separate from mirrored UVs and object transforms. `strength` scales tangent XY from 0 to 8 (default 1). Use a zero strength to disable. Normal and roughness require raw data. These selectors require the corresponding map. Surface textures are fully resident, without alpha or external paths in snapshots. [HDR inputs](MATERIALS.md#images-and-roles) require a graph.

### Operator PNG import

`./build/mote-render texture IMAGE.png --space srgb` prints a single texture object for insertion in the textures array. Use an opaque 8-bit RGB PNG, up to 1,048,576 pixels. Choose srgb (default), linear or raw explicitly according to the samples. Embedded colour tags do not select a transform. The [supported Preview Surface connections](USD.md#preview-surface-image-connections) can also import local PNGs.

For MCP, generate the fixtures in a fresh directory and pass the inputs at startup.

```sh
python3 fixtures/weave.py > build/weave.mote
python3 fixtures/print_tile.py build/print-example
python3 tools/mote_mcp.py --scene build/weave.mote --texture srgb build/print-example/color.png
```

Use `mote_describe` for the schema. Inspect `/meshes/0/uv_sets`, page `/textures/0/tiles/0/pixels`, or use `mote_edit` on `/materials/0/maps/uv_set`, `/materials/0/maps/strength` and `/textures/0/bias`. Validate each revision and render it by number. Repeat `--texture SPACE FILE` at launch to freeze images under unique filename stems. Clients submit names or pixel values, never file paths. Use `mote_info.textures` to discover names. For example pass this to `mote_edit` to replace the first image.

```json
{"scene":"weave","changes":[{"op":"replace","path":"/textures/0","texture":"color"}]}
```

Use add at `/textures` to create a one-image array, or add at `/textures/-` to append. Choose either texture or value for each change. The converted image, the sum of images inserted per request and the resulting scene must each fit the 8 MiB snapshot limit. A later edit can change the role, filtering or individual texels.

## Blender

For a real frame sequence see [Meridian](MERIDIAN.md). Blender evaluates its own frames. Its Meridian fixture also bakes rigid keys to a [native range job](#animated-shots). General model import still captures a pose.

Built and tested with arm64 Blender 5.3.1, build 6dba84d904e6, Python 3.13.13 and NumPy 2.3.4. Use an isolated session, then select **Mote** in Render Properties. Use supported normalized point or sun lamps, full-spread area lights or a supported World. Set Samples, Viewport Samples and Seed in the Mote Metal panel. A nonzero Final Noise Target enables adaptive sampling on final and batch renders and reveals minimum and pilot settings. The viewport retains its own fixed budget. Use Rendered shading in perspective view and Render Image for the final.

```sh
make build/mote-render
/Applications/Blender.app/Contents/MacOS/Blender --factory-startup --offline-mode --python blender/mote_engine.py
make test-blender
make test-blender-ui
```

The tests create their own scenes. The UI test needs a desktop and exits its own Blender instance. The other test saves a local .blend and runs the equivalent of the following from the project root with a new background process. Register the engine before loading a file that uses it.

```sh
/Applications/Blender.app/Contents/MacOS/Blender --factory-startup --offline-mode --background --python-exit-code 1 --python blender/mote_engine.py /path/to/scene.blend -E MOTE -o /path/to/image#### -f 1
```

- In the Blender render engine, explicit Point Cloud objects use one shared analytic sphere. Per-point radius, optional unique integer `id` ordering, material slots, object transforms and ray visibility are evaluated at the current frame. Supply positive radii. One million evaluated points maximum, subject to snapshot size and device limits. Each point becomes an ordinary instance. No velocity shutter or arbitrary attribute shading. The separate static file exchange preview still skips point clouds.
- Evaluated mesh triangles, material groups and instance transforms come from the dependency graph. Scene unit scale multiplies geometry and positions. Blender XYZ becomes Mote X,Z,−Y. The final camera uses Blender's projection including pixel aspect and shift. Round depth of field uses focal length in metres divided by twice the f-stop for radius. Focus uses axial distance. Final rendering and scene conversion carry the near and far planes in metres. The live Blender viewport still uses unlimited primary rays. No motion blur, panorama, orthographic, border, transparent film or stereo.
- Use no World for black, or an active World Output with a Background and constant strength. A constant colour or an opaque Closest equirectangular Environment Texture without vector mapping is supported. The image centre is +X in Blender. Use nonnegative linear samples within the environment and JSON limits. Volume links are unsupported. Normalized points use colour times exposure-scaled power divided by 4π. Normalized suns use the scaled colour as irradiance and retain their angular diameter. Temperature tint applies when enabled. Plain square and rectangular area emitters use RGB times energy times two to the exposure power divided by π and, with Normalize, by physical area. Constant emission nodes multiply that result. This defines Mote's mapping. No exact Cycles shader or photometric match is claimed.
- Zero-roughness Diffuse, Glass and opaque matte or fully metallic Principled endpoints only. Principled base color maps to Lambert or conductor F0. GGX alpha uses squared roughness with a 0.02 minimum except ideal glass. Specular layers, other Principled controls, general node evaluation and per-ray visibility controls are incomplete or absent. Use only the documented subset.
- The adapter exports UV layers and evaluated smooth/custom corner normals. Supported image connections are a flat Image Texture to base colour, a greyscale Non-Color image to metal/glass roughness, or a Non-Color image through tangent Normal Map with constant strength. Use the active render UV or one explicit UV Map node shared across maps. Closest selects point sampling, Linear selects Mote trilinear. Repeat and Extend are supported. Use opaque RGBA images up to one megapixel per image in [0,1], within the aggregate JSON limit. The adapter reads Blender's pixel buffer. Verify colour per source. No Blender tiled image, animation, general colour conversion, mapping node or full Principled equivalence.
- To tint glass, connect a constant Glass BSDF to Surface and a constant Volume Absorption node to Volume. Use white Glass Color. Mote maps [Volume Absorption](https://docs.blender.org/manual/en/latest/render/shader_nodes/shader/volume_coefficients.html) to (1 − Color) × Density divided by metres per Blender unit. Give the full closed boundary one material slot. Other volume networks are rejected.
- **Sampling Passes** adds Mote Samples, Mote Luminance, Mote Variance and Mote Std Error to Blender final and batch. Choose 32-bit multilayer EXR to preserve values.
- Enable **Geometry Passes** for the final or batch result. In Blender 5.3 choose Multi-Layer Image and 32-bit OpenEXR to preserve all six extra passes. Mote Depth uses metres, Mote Normal is in Blender XYZ, and Mote Instance, Material, Primitive and Light are scalar indices. Blender stores these channels as floats. Values above 2²⁴ are rejected. IDs refer to exported tables and material groups, independent of Blender pass indices. Viewport remains beauty-only.
- Final and batch return full linear float RGBA to Combined, flipped to Blender row order. Final checks for cancellation while waiting. Blender controls the saved image. Viewport previews are pinhole, capped at 640 pixels on the long edge, with Reinhard followed by Blender viewport display conversion. No matched AgX preview. The adapter writes a full snapshot per submission, reuses a Metal worker across viewport edits and skips superseded results. [Window redraws](RESULTS.md#blender-viewport-presentation) can continue briefly after the worker completes. They reuse the display texture without rendering additional samples. New geometry rebuilds acceleration structures. Preview data crosses disk and CPU memory. No progressive viewport refinement or zero-copy texture sharing.

### Blender animation output

With the [session adapter](#blender) selected, use **Output Properties** for the frame range, step, frame rate, resolution, percentage, path, format, colour and encoding. **Frame Range** shows the count, resulting size, rate and first and last filenames. Blender resolves the names. For frames 3–13 with step 3 the final sampled frame is 12. The preview shows planned names, including ones Blender might skip. A disabled Output checkbox or unsupported border, multiview, transparency or host motion blur disables the panel shortcut. Set the project up for an opaque, single perspective view. See the [illustrated example](USER_GUIDE.md#render-animation-in-blender).

Use **Render Animation** in the panel or the Render menu. Mote reports frame and sample progress during tracing and returns linear buffers to Blender. Use **Mote Metal → Geometry Passes** or **Sampling Passes** and a 32-bit Multi-Layer Image for the extra channels. Blender's view settings or output override control a display PNG. Blender handles a Video output, including its container and codec. For a continuous movie use step 1. In our stepped H.264 test Blender encoded one image per tick. It did not hold skipped frames.

**Batch example.** Run from the checkout with a trusted, saved project configured for PNG. Flags after the project override the saved properties for this run. Place `-a` last. The [Blender output manual](https://docs.blender.org/manual/en/5.2/render/output/properties/output.html) describes naming and saving. Our [local evidence](RESULTS.md#blender-animation-output) is for 5.3.1.

```sh
B=/Applications/Blender.app/Contents/MacOS/Blender
"$B" --background --factory-startup --offline-mode --disable-autoexec \
  --python-exit-code 1 --python blender/mote_engine.py "/path/to/scene.blend" \
  -E MOTE -o '//Frames/Shot_####' -s 3 -e 13 -j 3 -a
```

For image sequences use a fresh folder. Disable Overwrite to skip existing files and enable Placeholders if needed. After cancelling, inspect earlier files before retrying. Remove or move empty and incomplete frames first. Change the destination after changing settings. Use Mote's [native queue](#animation-queue) for content-verified resume. A Blender movie is a single encode and has no per-frame restart.

**Inspect saved settings with an agent.** Run `build/mote-render import-scene /path/to/scene.blend --report` or start the MCP server with `--blender-scene /path/to/scene.blend` for a supported trusted scene. Ask for `mote_import_scene` with `{"scene":"scene","dry_run":true}`. The field `report.blender_output` records the saved playhead, subframe, start, end, step, last sampled frame, count, fps and fps_base, scaled width and height, percentage, save and extension switches, media type, file format and colour policy. The rate is `fps / fps_base`. Image output reports depth, overwrite and placeholder flags. Video reports container and codec. Linear formats report a colour space, other formats a view and exposure. The report excludes the destination, filenames and machine state. It describes the original Blender settings, independent of Mote's snapshot dimensions and subsequent edits.

The server imports one frozen pose. It cannot drive an artist's Blender session or write to Blender's output path. Use a baked animated scene such as [Meridian](MERIDIAN.md#control-through-mcp) for `mote_sequence`, `mote_resume`, `mote_export_sequence` and `mote_export_movie` inside MCP.

## Output timing

The [status bar](USER_GUIDE.md#find-the-export-time) shows the latest successful write beside the folder. Click to reveal the file or directory. Control-click for **Copy Export Time** or **Copy Save Time**. After rendering, the stopwatch popover and its **Copy** action include the file duration separately from render and import times. No filename or path enters the timing text. A new scene clears the previous receipt. Cancelled preflight and failed writes leave it unchanged.

App scene export measures the worker from conversion through verification and publication, excluding the time spent reviewing the sheet and picking a destination. USD includes the helper process. Image, render set and .mote saves measure writing their output. CLI `export-scene` prints successful export time to stderr, keeping the JSON report on stdout. MCP `mote_export_scene` returns `export_ms` only on successful publication. This measures the command and file registration in the server. Retrieval time is separate. The three measurements cover different work.

## Mesh export

**File → Export → PLY or STL Mesh** and **Export → PLY or STL mesh** open the [same sheet](MAC.md#mesh-export-and-timing-check). Review the triangle and vertex counts, dimensions in output axes and losses before accepting the changes. Changing units or up axis refreshes the report and clears approval. Switching format also resets units and up axis.

```sh
make build/mote-render
build/mote-render export-scene fixtures/motion.mote --format stl --time 12.5 --units mm --up-axis z
# After reviewing the plan
build/mote-render export-scene fixtures/motion.mote --format stl --time 12.5 --units mm --up-axis z --allow-lossy --output build/pose-stl
build/mote-render import-stl build/pose-stl/Scene.stl --units mm --up-axis z > build/pose-stl.mote
```

| Format | Defaults | Data |
| --- | --- | --- |
| `ply` | `m`, `y` | Binary little-endian indexed triangles. Split vertex rows at normal and UV seams. Preserve authored normals and one selected UV set when available. Missing UVs in mixed meshes become zero. |
| `stl` | `mm`, `z` | Binary triangles, orientation following the original winding, geometric facet normals and zero attribute bytes. No UVs or vertex normals. |

Choose `m`, `cm`, `mm`, `in` or `ft` and `y` or `z`. Match those settings when reopening. `size_xyz` is the axis-aligned extent in the selected units and output axes. `file_bytes` is the planned length. `instances` counts visible input placements, which are combined into one mesh. STL vertex count uses distinct output positions, though each facet carries three coordinates. These options apply only to mesh export.

Each file represents one evaluated pose. Materials, textures, camera, lights, animation and object boundaries are lost. Keep a .mote master. Reject volumes, strands and unbaked refinement or displacement. The native readers limit publication to 250,000 triangles after expansion and 300,000 output vertices. Check for closed surfaces, intersections and consistent winding before 3D printing. Mote checks staged import and orientation, without repairing topology.

For MCP, discover `mote_describe` section `export_scene`. Try `mote_export_scene` with `{"scene":"motion","format":"ply","units":"cm","up_axis":"z","time":12.5}` on a registered animated scene. Use a specific revision to include edits. Omit `time` for a static scene. Review `blocked`, `losses`, `notes` and `size_xyz` first. After approval repeat with `"allow_lossy":true,"dry_run":false`. Read `export_ms` and fetch `file` 0 with `mote_export_file` using the returned `export` ID. Follow `next` for remaining bytes. See the [checks and measurements](RESULTS.md#binary-mesh-export).

## OBJ scene export

Use **File → Export → OBJ Scene** or **Export → OBJ scene** for a static triangle mesh. Finish edits and commit the Explore camera before opening an export sheet. The [sheet](MAC.md#obj-export-check) freezes the scene, lists counts and names the changes. Approval applies to this copy. **Export Folder** needs an unused name in an existing folder. Mote leaves the original document and completed image intact.

```sh
make build/mote-render
build/mote-render export-scene fixtures/motion.mote --format obj --time 12.5
# After checking the report
build/mote-render export-scene fixtures/motion.mote --format obj --time 12.5 --allow-lossy --output build/pose-obj
build/mote-render import-obj build/pose-obj/Scene.obj --units m --up-axis y --textures relative --colour-space linear >build/pose-back.mote
```

- **Geometry.** One current or requested pose. Object per visible placement, baked in world coordinates. Metres and Y up are conventions to choose in the other reader. OBJ has no standard unit field. Each object has one material. Corner normals and a single selected UV set follow independent indices. Negative scales reverse winding. Smoothing groups are off. Expect new camera framing, a new studio rig and possibly small float differences on reimport.
- **Appearance.** Keep `Scene.obj`, `Scene.mtl` and every `Map_N.png` in one folder. The MTL file carries linear `Kd` and optional relative `map_Kd` with 8-bit sRGB PNG. Receivers can interpret tints, wrapping and shading differently. Metal and glass become diffuse. Emission, normal and roughness maps, masks, animation, cameras, lights and sky do not transfer. Every export requires explicit approval. Use the editable master for rendering.
- **Limits.** Reject non-triangle shapes, layered materials, hair, volumes, unbaked refinement or displacement, HDR and tiled colour maps. Up to 16,384 objects, 4,096 materials, 2 million triangles and 3 million position, normal and UV rows combined after expansion. Up to 511 colour maps totalling 1,048,576 texels and 256 MiB of OBJ text. Staged outputs must also pass [native import](#obj-and-gltf-import). No Blender or USD installation is required.
- **MCP.** Inspect `mote_describe` section `export_scene`. Call `mote_export_scene` with `{"scene":"motion","revision":0,"format":"obj","time":12.5}` for a registered motion scene. Omit `time` on static inputs. Check `blocked`, `losses`, `notes`, `files` and counts. After approval repeat with `"allow_lossy":true,"dry_run":false` and the same revision. Fetch each zero-based file index with `mote_export_file`, following `next` until null. Preserve names. [Export session limits](#usd-scene-export) apply across formats.

See [measurements and independent reader checks](RESULTS.md#static-obj-export).

## glTF scene export

**File → Export → glTF Scene** and the toolbar export menu open the [same panel](MAC.md#gltf-export-check) on the current edit. Commit an Explore pose first. The output is a new folder. GLB contains a single `Scene.glb` with embedded images. For separate glTF keep `Scene.gltf`, `Scene.bin` and any `Map_N.png` files together. Changing format clears approval. No Blender, network, OpenUSD or GPU is required for this conversion.

```sh
make build/mote-render
build/mote-render export-scene fixtures/motion.mote --format gltf --time 12.5
# Only after approving the plan
build/mote-render export-scene fixtures/motion.mote --format gltf --time 12.5 --allow-lossy --output build/pose-copy
build/mote-render import-gltf build/pose-copy/Scene.gltf --view camera --shading native > build/reopened.mote
```

The baseline CLI defaults to GLB. The development USD CLI and MCP with a USD helper keep their USDA default. Specify the format explicitly for portable requests. **MCP** exposes both export tools even without the USD helper. Request `mote_describe` section `export_scene` and `mote_export_scene` with `{"scene":"motion","revision":0,"format":"gltf","time":12.5}`. Check `blocked`, `losses`, `notes`, `files`, `maps` and counts. Only after approval repeat with `"allow_lossy":true,"dry_run":false`. Use the [same paged retrieval](#usd-scene-export) for every manifest entry. No server path argument is accepted.

- One evaluated pose, Y up in metres. Perspective camera with aspect from its gate. Near zero becomes a positive clip distance. Film shift, depth of field, animation, ray masks, lighting and sky can be lost. The app reports changes before writing. Sampling and pixel dimensions remain with the master.
- Indexed triangles, corner normals, one UV set, repeated placements and material variants. Up to 16,384 placements, 4 million placed triangles, 250,000 triangles across distinct mesh/material pairs, 300,000 vertices after seam splits and 4,095 materials. Root limit 32 MiB. Up to 510 maps totalling 1,048,576 texels. The [import limits](#obj-and-gltf-import) also apply.
- Opaque metallic-roughness factors, tinted colour, tangent-space normal scale, packed roughness and constant emission up to one. PNG colour is sRGB. Normal and roughness channels are raw. Glass becomes opaque only with approval. No implicit shader baking. Unsupported shapes, shear, volumes, displacement, layered surfaces and emission maps block publication.
- On reimport use the camera view. Mote adds a studio rig, fits a new film size and ignores normal and emission inputs. Packed roughness needs the layered reader. Check [measured coverage](RESULTS.md#static-gltf-export) separately from application-specific material appearance.

## USD scene export

Opening a .mote document retains its embedded texture data. **File → Export → USD Scene** runs a separate loss check for the copy. For Print, the panel lists three PNGs and requires **Accept the listed changes for this USD copy** before **Export Folder** becomes available. Cancelling preserves the original. For unexpected `far_clip` errors from Finder, check the active build using the [document check](MAC.md#finder-document-check).

Use the optional development CLI or the [portable helper](USD.md#portable-stage-reader). Both accept a .mote snapshot. Run once without `--output` for a version 1 JSON plan. Choose a **new** directory in an existing parent to write the files. Existing destinations are refused.

```sh
make build/mote-render build/mote-render-usd
build/mote-render-usd export-scene fixtures/studio.mote
build/mote-render-usd export-scene fixtures/studio.mote --format usdc --output build/copy-usdc
build/mote-render-usd snapshot build/copy-usdc/Scene.usdc >build/reloaded.mote
build/mote-render-usd export-scene fixtures/motion.mote --time 2.5
build/mote-render-usd export-scene fixtures/motion.mote --animated --format usdc
build/mote-render-usd export-scene fixtures/motion.mote --animated --format usdc --output build/shot-usdc
build/mote-render-usd export-scene fixtures/motion.mote --animated --format usdz --output build/packed-shot
python3 tools/mote_mcp.py --scene fixtures/studio.mote
```

With either helper available, call `mote_describe` with `{"section":"export_scene"}`. Try this workflow in the session above.

1. Call `mote_export_scene` with `{"scene":"studio","format":"usdc"}`. Defaults are USDA, revision 0, `dry_run: true` and `allow_lossy: false`. Use a revision ID to include edits. Omit `time` for the saved frame. Only animated inputs accept a frame override.
2. Check `ready`, `blocked`, `losses`, `notes`, counts and `files`. Blocked scenes require editing. If the user accepts specific losses, request `allow_lossy: true` or pass `--allow-lossy` on the CLI. See [conversion details](USD.md#static-scene-export).
3. Repeat with the same scene, revision and options plus `"dry_run":false`. On success the result adds a numeric `export` ID and total `bytes`. The client cannot choose a server destination.
4. For each index in `files`, call `mote_export_file`. For the first file of export 1 use `{"export":1,"file":0,"offset":0}`. Decode `base64`, append bytes and pass `next` as the next byte offset until null. Check `size`, preserve each `name` in a new client folder and move the entire folder together. Each page carries at most 48 KiB before encoding. Session storage expires at shutdown and is capped at 32 exports and 256 MiB in aggregate.

**One package.** For [USDZ](USD.md#usdz-export) pass `{"scene":"studio","format":"usdz"}` to `mote_export_scene`. The plan lists only `Scene.usdz` in `files`. The `maps` count describes the embedded PNGs. Review losses before requesting `dry_run: false`. Fetch file 0 until `next` is null. Keep the bytes in order, including the final page. A revision remains frozen even if you later edit the source. With no USD helper the server omits all three USD formats.

**Full shot.** In Preview 56 choose **Studies → Motion**, then **File → Export → USD Scene → Full shot**. A format or scope change clears approval. The default is **Current frame**. The full-shot option appears only for animated documents. Reopening the result with OpenUSD in Mote reads a static start pose. Keep the editable master.

With a USD helper, `mote_describe` and tool discovery expose the boolean `animated` (default false). Start the server with `--scene fixtures/motion.mote`. Try `{"scene":"motion","format":"usdc","animated":true}` and check `animation.start`, `end`, `step`, the `fps` numerator and denominator, `tracks`, `keys` and `vectors`. A full shot has `time: null`. The `time` override and `animated: true` are exclusive. A single-frame USD report has `animation: null`. Keep the same revision and use the retrieval steps above. [Supported tracks and limits](USD.md#animated-scene-export) apply at preflight and delivery.

The portable helper in the checkout also works without the full development USD CLI. The operator still builds the ordinary `build/mote-render` for the MCP server. The .mcpb launchers reuse that checkout.

## MCP

See the [agent guide](https://moterenderer.com/guide/#agent-setup) and [local client recipes](USER_GUIDE.md#connect-an-ai-agent). Use `python3 tools/mcp_config.py --help` for JSON, TOML and command generators. The two [MCP bundles](../mcp/launch.py) are Python launchers for a trusted local checkout. The examples bundle registers Studio and Tidepool. The other bundle accepts a trusted .mote, .glb, .gltf, .obj, .ply, .stl, .fbx with supported local colour maps or .abc with the [native Alembic helper](#native-alembic). It also accepts .usd, .usda, .usdc and .usdz with a built USD reader. The 8 MiB snapshot budget applies to both bundles. Use the manual launch for larger snapshots. Neither bundle grants a preset store, unrestricted paths or host access.

The [prompts capability](https://modelcontextprotocol.io/specification/2025-11-25/server/prompts) supplies `first-light`, `compare-samples`, `glass-study` and `preset-review`. Use `prompts/list` then `prompts/get` with a name and exactly one string argument, `scene`. The server rejects unknown scenes. Retrieving a prompt produces a user message without editing a scene or starting work. Clients without prompt support can use the [same requests in chat](USER_GUIDE.md#ask-for-a-useful-render).

Launch `python3 tools/mote_mcp.py` as a child of a local MCP client. For clients with another working directory, use the absolute path to the script. Default scene name is studio. Repeating `--scene /path/to/name.mote` replaces the catalog at startup. Each input is frozen in a session directory, addressed by its filename stem. Scene and output paths are never accepted from the client. No shell access, live host control or network listener.

With the optional upstream CLI or the checkout’s portable reader, the operator can select trusted .usd, .usda, .usdc or .usdz files **at launch**. Use `python3 tools/mote_mcp.py --scene build/tiles/Mosaic.usdz` to register the [packaged example](USD.md#usdz-import-work). `mote_info` reports `usdz_snapshot` for packages and `usd_snapshot` for loose stages. Use `--blender-scene` only to request external evaluation. USD asset resolution can read referenced resources. Trust the entire composition and resolver environment before selecting it. Only this startup step launches the USD executable. It has a 60-second conversion timeout per stage. The converted snapshot must fit the snapshot limit (8 MiB by default). A failed import stops startup. Clients receive the evaluated [supported subset](USD.md#translation-contract) in metres and Y up. In this case authored inspection means the converted snapshot, without original USD paths or nodes. Edits never write back to USD. Do not use this path to evaluate MaterialX.

```sh
make build/mote-render build/mote-render-usd
python3 tools/mote_mcp.py --scene fixtures/studio.mote --scene fixtures/lens-zup-cm.usda
```

Use scene names studio and lens-zup-cm in that session. The latter exposes `/lights/0/emission` and `/camera/focus`. The build string reports the host-free render worker. The origins map distinguishes a native mote scene from a usd_snapshot import.

Implements the [2025-11-25 lifecycle](https://modelcontextprotocol.io/specification/2025-11-25/basic/lifecycle), [stdio transport](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports) and [tool calls](https://modelcontextprotocol.io/specification/2025-11-25/server/tools) using the Python standard library. Each line is one UTF-8 JSON-RPC message. Complete initialization before tools/list and tools/call. No subscriptions, durable tasks or HTTP.

Server 0.31.0 exposes eighteen baseline tools and adds `mote_import_vdb`, `mote_import_abc`, `mote_import_ply`, `mote_import_stl`, `mote_import_3ds`, `mote_import_obj`, `mote_import_gltf` and `mote_import_scene` individually when a source of the corresponding type is registered. With the layered build and project-local MaterialX environment it also advertises the MaterialX tool. Successful non-binary replies include structuredContent and equivalent JSON text. Errors from operations use isError and text. The snapshot schema describes field structure and material variants. Native validation also checks physical and cross-field constraints, such as lens focus, geometry, limits and medium compatibility.

| Tool | Arguments and result |
|---|---|
| mote_info | Build capabilities, scene names and origins, frozen texture and environment names, preset catalogue, session limits, revision list and schema version |
| mote_describe | Optional section all, render, render_region, sequence, contact_sheet, export_sequence, preset, snapshot, comparison, performance, import_abc, import_ply, import_stl, import_3ds, import_obj, import_gltf, import_scene, export_scene, navigate, strand, or finish and openpbr when available. Returns machine-readable fields, types, choices, bounds, defaults and descriptions including units |
| mote_inspect | scene, optional revision, path, view, offset and limit. Default view authored preserves omitted fields. resolved fills optional camera, material and instance defaults. [snapshot](#saving-a-revision) returns exact .mote bytes. Omit path for root. Follow next for arrays, default 64 and maximum 1,024 items per page. Large items return a hint to select a narrower path |
| mote_edit | scene, optional revision and dry_run, and 1–256 ordered changes. Check the whole edited copy. On success return a new revision, or null for a dry run |
| mote_strand | scene, optional revision, instance and primitive from the geometry pass. Returns [strand identity and root UV](#groom-import-and-picking) |
| mote_navigate | scene, optional revision, dry_run, frame, target, yaw, pitch, pan_x, pan_y, dolly. Returns effective settings and camera, publishing a revision unless previewing |
| mote_finish | Optional. job, view, exposure, denoise and mix. Start a separate [processing job](#finish-a-render) |
| mote_import_scene | Optional. scene, camera, view, lighting, shading, normals and dry_run. Returns [frozen Blender conversion](#blender-scene-import) metadata, [saved BLEND output settings](#blender-animation-output) and optional revision |
| mote_import_ply, mote_import_stl | Optional. scene, units, up_axis, normals, view and dry_run. Returns a [mesh report](#native-ply-and-stl) with dimensions in metres and optional revision |
| mote_import_vdb | Optional. scene, grid, units, up_axis, sampling, view, [temperature, velocity and timing controls](#openvdb-sequences) and dry_run. Returns a [volume report](#openvdb-import) and optionally a new revision. |
| mote_import_abc | Optional. scene, mode, fps, seconds, units, up_axis, normals, view and dry_run. Returns a [pose or motion report](#native-alembic) and optional revision |
| mote_import_3ds | Optional. scene, units, scale_mode, up_axis, coordinates, view, textures, relink and dry_run. Returns a [conversion report](#3d-studio-import) and optional revision |
| mote_export_scene | [PLY or STL](#mesh-export) with optional units and up_axis, [OBJ and MTL](#obj-scene-export), [glTF and GLB](#gltf-scene-export) or [USD](#usd-scene-export) from scene, optional revision, format, time, dry_run and allow_lossy. USD formats need a helper |
| mote_export_file | Read a published file by export, file index and optional byte offset. Returns name, size, base64 and next |
| mote_import_obj | Optional. scene, units, up_axis, view, textures, normals, colour_space, relink and dry_run. Returns an [OBJ report](#obj-and-gltf-import) and optional revision |
| mote_import_gltf | Optional. scene, units, up_axis, view, textures, shading, uv_transform, relink, relink_packed and dry_run. Returns a [glTF or GLB report](#obj-and-gltf-import) and optional revision |
| mote_materialx | Optional. scene and action library, looks, inspect, apply or export. Select one terminal or a [look](MATERIALS.md#looks-and-collections) with geometry mappings. Discover categories and definitions, bind labelled textures, validate XML and edit a private revision. [Examples and limits](MATERIALS.md#materialx-workflow-over-mcp) |
| mote_preset | action list, inspect, save or remove. [Use a document, settings, base or completed job](#render-presets). Supports dry_run and explicit replacement |
| mote_validate | scene, optional revision, preset, scene_size, render settings and [region with optional scale](#render-region). Returns validity, native report, resolved render settings and common inactive controls with reasons |
| mote_render | Same arguments as validate. Starts a job tied to that immutable revision and returns its number and settings |
| mote_sequence | scene, optional revision, render settings and [sequence options](#animated-shots). Set plan to preview the inclusive range |
| mote_pause | job. Pause a sequence at a frame boundary |
| mote_resume | job and optional limit, retries and keep_going. Verify and continue with the original settings |
| mote_export_movie | Completed sequence job, codec, timing and rational playback rate. [Preview or encode a movie](#movie-export) and retrieve file 0. |
| mote_export_sequence | Completed job and [naming and format controls](#image-sequence-export). Preview by default or set dry_run false for a session export |
| mote_contact_sheet | job and optional page. Review up to 12 frames as one [PNG](#animation-queue) |
| mote_status | job, returns samples or frame counts, state, settings, queue estimate, failures, available diagnostics and outputs |
| mote_compare | reference and candidate job numbers, optional region. Returns [linear RGB error metrics](#performance-and-linear-comparison) |
| mote_cancel | job, stops a running render. Completed jobs remain available |
| mote_output | job, format and frame for sequences. png returns an MCP image. rgba, exr, geom, geometry.exr, stats and sampling.exr return base64 chunks in JSON text. Supply the returned next byte offset until null |

### Hit order

Choose **Render → Hit order → Stable**, add `--hit-order stable` to `render` or pass `"hit_order":"stable"` to `mote_render`. Use this when the nearest triangle might be ambiguous, for example when checking a large import against a saved reference. Stable resolves equal-distance triangle intersections by the lowest instance ID and then primitive ID. The default `fast` accepts the hardware choice. The CPU reference always uses snapshot order. `mote_validate` reports the option as inactive for CPU jobs. Both modes use the same sampling dimensions.

This applies to the final beauty, sampling and geometry passes. Import and Explore previews use Fast. The extra traversal can increase GPU time. Check [measured trade-offs](RESULTS.md#stable-metal-hit-order) before choosing a preset. IDs belong to one snapshot. Stable does not guarantee identical arithmetic between CPU and GPU or across different scenes, compilers or devices.

### Render controls

Every entry below is accepted by both `mote_validate` and `mote_render`. The service manages the output directory. MCP defaults to all formats so a client can retrieve either a preview or linear data. The standalone CLI defaults to images.

| Name | Values | MCP default |
|---|---|---|
| backend | metal or cpu | metal |
| width, height | 1–16,384 each, supply both, subject to pixel limit | authored film |
| spp | 1–65,536 samples per pixel | 32 |
| seed | 0–4,294,967,295 | 42 |
| sampler | stratified or independent | stratified |
| hit_order | fast or stable (Metal) | fast |
| light_sampling | power or uniform | power |
| depth | 1–64 scattering events | 10 |
| roulette | 1–65 first event | 3 |
| noise_permille | 0–1000, zero for fixed sampling | 0 |
| min_spp | 1–65,536 beauty samples when adaptive | 4 |
| pilot_spp | 4–256 separate pilot samples | 16 |
| aovs | none, geometry, sampling or all | none |
| format | images, raw or all | all |

### Saving a revision

Use `mote_inspect` with `{"scene":"studio","revision":1,"view":"snapshot","offset":0}` to retrieve the entire snapshot for CLI replay. Omit path and limit. Decode the base64 field of each structured reply separately, append the bytes and request the next byte offset on the same scene and revision until next is null. Verify the final length against size. Each block holds up to 48 KiB of raw data. The client chooses where to save this file. The server exposes no filesystem path or write command.

This captures geometry, materials, texture pixels, filtering and the environment, including resources already bound in that revision. It omits unused operator assets, editable USD layers, source MaterialX formatting, render overrides and job outputs. Retain the selected render settings separately. For an example of paged transfer see [the test client](../tests/mcp_client.py) and [the patina benchmark](../bench/patina.py). Retrieve the snapshot before closing the session.

### Editing a snapshot

Revision 0 is the frozen source and is always selected when revision is omitted. Every successful edit branches from the selected revision. Pass the returned number on subsequent calls. To undo, select the parent. Paths traverse object keys or zero-based array indices. Use add for a missing key or to insert an array member, including `/-` to append. Use replace for an existing value. Use remove without a value to delete an item or reset an optional field. Array indices can shift. Update dependent bindings in the same transaction. Invalid edits leave all revisions intact.

For example, call `mote_describe` and inspect `/materials/1` on studio. Pass these arguments to `mote_edit` first with dry_run true, then false to publish the private revision.

```json
{
  "scene": "studio",
  "dry_run": true,
  "changes": [
    {"op": "replace", "path": "/materials/1/color", "value": [0.08, 0.64, 0.25]},
    {"op": "replace", "path": "/light/emission", "value": [18, 15, 12]},
    {"op": "add", "path": "/camera/radius", "value": 0.05},
    {"op": "add", "path": "/camera/focus", "value": 3}
  ]
}
```

If the result is revision 1, use the following arguments for `mote_validate` and then `mote_render`. Poll `mote_status` with the returned job number and request `mote_output` with that number and format png or rgba.

```json
{"scene":"studio","revision":1,"backend":"metal","width":640,"height":480,"spp":128,"seed":42,"sampler":"stratified","light_sampling":"power","depth":16,"roulette":4,"aovs":"geometry","format":"all"}
```

One active job per session, up to 32 submissions and 32 published revisions across all scenes, 8 MiB per snapshot by default. The operator can select `--max-scene-mib` from 1 to 256 at startup. The default cap is 1,048,576 pixels per film. The operator can pass `--max-pixels` at startup up to 33,554,432. Budget for film, stored outputs and whole inline PNG responses first. Edits check the native scene, while validation and submission also enforce the session film limit. Supply a smaller width and height together if needed. CPU time depends on geometry and samples. No external resource manager. Progress is polled. Job cancellation is explicit because the submission request has already completed. Retrieve results before closing stdin. EOF stops active work and removes all private revisions and results. The [subprocess client](../tests/interfaces.py) exercises this protocol locally. No external client configuration was changed. See [remaining control work](PARITY.md#control-contract-for-new-work) for asset, graph, host, persistence and workflow gaps.

## Atelier in Blender

```sh
make build/mote-render
python3 blender/atelier.py
```

This optional demonstration creates a uniquely named directory under build/. It generates the original Atelier mesh data, renders the native reference, builds Atelier.blend in an isolated factory session, reopens it with Mote registered and verifies the Blender EXR against the raw reference. Add `--tinted` for the jade bowl. Append `--test-ui` to the Python command to run a separate camera viewport and screenshot check that exits automatically. The script prints the path to **Open Atelier.command** on success. Run that local launcher to open the editable scene with Mote registered and Rendered shading selected. It uses absolute paths specific to this checkout. Regenerate after moving the checkout. F12 requests a 960 × 600, 512 spp final. The preview uses 96 spp and the viewport projection. The final additionally uses the camera's thin lens. The demonstration script only translates this authored fixture. No general-purpose .mote importer is installed.

## Mesh detail and look selection

[Material authoring](MATERIALS.md#displacement-and-subdivision) lists the eleven refinement controls and three displacement fields. The base CLI and MCP accept linear and Loop subdivision without the optional SDK. Displacement requires the layered build. Scene inputs and revisions store the control mesh and graph so a replay can change the refinement level.

1. Generate `build/panel.mote` with `python3 fixtures/relief.py > build/panel.mote`. Start the local service with `python3 tools/mote_mcp.py --scene build/panel.mote --scene fixtures/studio.mote`.
2. Use `mote_describe` with section `snapshot` for mesh and material records. `limits.refinement` reports 1,048,576 stored triangles, 16 million instanced triangles, 4,194,304 source vertices across realised copies and 4,194,304 triangle units weighted by one plus the number of UV sets. These expansion limits apply to scenes requesting refinement or displacement. Uniform counts are checked before expansion. Adaptive counts are checked before each split pass. The optional sampled displacement target has a 32 million point budget per snapshot.
3. Use `mote_materialx` with `scene` set to `panel`, `action` set to `library` and `category` set to `displacement` for the source NodeDefs. Apply the contents of [relief.mtlx](../fixtures/relief.mtlx) to index 1 with action `apply`. Retain the returned revision. Check `/materials/1/displacement` and `/meshes/1/refinement` with `mote_inspect`, view `resolved`.
4. Pass the revision to `mote_edit`. Use `replace` for an authored field or `add` for an implicit default. A single changes array can update both the height limit and material scale. Invalid data and dry runs do not create revisions. Use `remove` on optional fields to restore defaults or render the earlier revision.
5. To request adaptive detail, replace `/meshes/1/refinement` with `{"levels":7,"strategy":"adaptive","min_levels":4,"target_edge_pixels":2,"target_displacement_error":0.002,"max_displacement":0.1}`. Use `mote_validate` for a CPU geometry preflight and `mote_render` with `aovs` set to `geometry`. The completed `mote_status` and CLI result.json include `refinement_stats` with vertices, triangles, instanced_triangles, displaced_instances, max_levels, peak_metres and prepare_ms. Validation returns the same fields in `refinement_stats` using the requested width and height. CLI validation also prints that JSON after the human-readable report. `adaptive_meshes` counts source meshes, `transition_faces` counts one- and two-edge splits across passes, `capped_edges` counts remaining requests at the limit and `probe_points` counts CPU offset samples. `tessellate_ms` includes probes and topology. `displace_ms` includes final evaluation and reconciliation. Peak measures the largest final individual corner offset. Time includes setup and any first-use compilation during displacement, excluding acceleration structure construction. Read linear RGBA and geometry via `mote_output`.
6. For looks, send the contents of [editions.mtlx](../fixtures/editions.mtlx) as XML with action `looks`, scene `studio`. Use `inspect` or `apply` with `"look":"colours","variants":[{"set":"colour","variant":"teal"}],"assignment_order":"materialx"`. Omit index and terminal. The [selection rules](MATERIALS.md#inherited-looks-and-variants) also apply to the XML CLI. Export a resolved look with action `export` and a new look name.

Blender provides a mesh panel for the same registry and reads displacement from the OpenPBR text block. MCP controls frozen snapshots, without live Blender or USD edits. The [interface regression](../tests/refinement.py) exercises both material variants, defaults, selection, invalid input, readback and raw replay.
