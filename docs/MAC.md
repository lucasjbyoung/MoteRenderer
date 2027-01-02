# Mac build and distribution checks

The [development app](../README.md) and the [optional package](INTERFACES.md#mac-package-and-updates) use the same renderer. The package exercises a smaller set of features so it can move away from the build machine. No public binary or production update feed is configured.

## Source releases

The [workflow](../.github/workflows/source-release.yml) runs on main pushes and manual recovery on main. It walks first-parent history after Preview 56 in order, including every commit in a multi-commit push. The number in `v0.1.0-source.N` counts first-parent commits. It is independent of guide editions, app versions and Sparkle channels. Use one main commit per tested change. Follow the [source publication checks](../AGENTS.md#source-publication) for both repositories. A local commit triggers no release until it reaches GitHub.

Before committing, update the affected Markdown, screenshots, PDF and MCP bundles together. Run `make check-guide` and the renderer tests. After committing, run `python3 tests/source_release.py` in a full checkout. To inspect the files locally, use `python3 tools/source_release.py --output build/release/NAME` with a new output directory. The script reads committed files only. Unchanged guide content can retain its reviewed edition. The documentation ZIP and website manifest always identify the exact source revision.

GitHub supplies the source archives. The workflow stages seven attachments in a draft, verifies their SHA-256 digests and publishes it. It keeps the release ID returned at creation because the repository listing can lag behind. It allows up to 31 seconds of backoff each for a missing upload target and for asset digests to appear. An unexpected ID, tag, commit or extra attachment stops publication.

After a failure, check the draft and the run log. Re-run the failed job once the cause is resolved. It checks existing release tags, resumes matching drafts and leaves published releases alone. Keep the workflow limited to the built-in repository token. No private website credentials, Mac app, installer, signing key, notarisation or Sparkle feed belong in this job.

The moterenderer.com site reads `mote-release.json` via its public release endpoint and refreshes the source link, searchable chapters, PDF and example links. Allow for the one-minute site cache. Refresh the static website assets from `build/guide` for changed screenshots and the offline fallback. Check that the website source number matches the latest release, test search and deep links and compare the downloaded PDF digest with the manifest. Record live checks separately from local rehearsals.

## What the builds contain

| Capability | Local checkout | Portable test package |
| --- | --- | --- |
| CPU reference, Metal rendering and progressive preview | Yes | Yes |
| [OpenVDB](#openvdb-check) | Optional `make openvdb`, then `make WITH_VDB=1 app` | Preview 56, density, temperature, flame masks, centred and staggered velocity and sequences |
| [Independent emission](#independent-emission-check) | CPU and Metal | Preview 56, Aurora, light in zero-density cells and smoke attenuation |
| [Fire colour](#fire-colour-check) | CPU and Metal | Preview 56, Ember, Blackbody and editable linear RGB stops |
| [Thermal emission](#thermal-emission-check) | CPU and Metal | Preview 56, uniform heat, density remapping and fixed map playback |
| [Fog velocity](#fog-velocity-check) | CPU and Metal | Preview 56, local XYZ speeds, signed scale and cell shift |
| [Density animation](#density-animation-check) | CPU and Metal | Preview 56, fixed cells with linear or held keys |
| [Fog rotation](#fog-rotation-check) | CPU and Metal | Preview 56, fixed world XYZ degrees |
| [Local fog and density storage](#sparse-fog-check) | CPU and Metal | Preview 56, Wisps and Auto, Dense or Sparse |
| [Render Mote Frame](#shortcuts-check) | App Intents, Xcode metadata extraction | Preview 56, one PNG |
| [Favourite preview and status](#app-shortcuts-check) | App Shortcuts, separate opt-ins | Preview 56, Preview 42 voice checks confirmed by tester |
| [Shortcuts range jobs](#shortcuts-range-check) | App Intents, local job store | Preview 56, six range actions |
| [Render Jobs](#render-jobs-check) | App Intents and local notifications | Preview 56, Run Mote Workflow |
| [Movie export](#movie-check) | System AVFoundation | Preview 56, H.264, ProRes 422 and 4444 |
| [Numbered image sequences](#image-sequence-check) | Native, no SDK | Preview 56, existing EXRs can be copied |
| [Animation queue](#animation-queue-check), estimates, retries and contact sheets | Native | Preview 56 |
| [Sunbreak, Alpenglow and Drift](INTERFACES.md#gallery-scenes) and twelve Studies | Bundled | Bundled |
| Mote snapshot, static 3DS, [FBX](INTERFACES.md#native-fbx), glTF and GLB | Native readers | Same readers |
| [Wavefront OBJ with MTL](INTERFACES.md#obj-and-gltf-import) | Native streaming reader | Preview 24 opens large files directly. Optional Blender evaluation |
| [Alembic polygon pose or shot](INTERFACES.md#native-alembic) | Optional `make alembic` then `make WITH_ALEMBIC=1 app` | Preview 56 includes the reader and **Full shot**. Blender remains optional for other caches |
| [PLY and STL meshes](INTERFACES.md#native-ply-and-stl) | Included in `make app` | Native since Preview 23. Optional Blender evaluation |
| [Self-contained USDZ](USD.md#usdz-import-work) | `make app-usd` or `make app-portable-usd` | Preview 25 includes the reader. Optional Blender evaluation |
| [BLEND](INTERFACES.md#blender-scene-import) | Separate Blender installation and checkout adapter | Separate Blender installation and bundled GPL adapter source |
| [Linear strands](INTERFACES.md#groom-import-and-picking), width edits, source IDs and root UVs | Native, optional OpenUSD or Blender Poly hair | Native, packaged OpenUSD or separately installed Blender |
| [Hair material](INTERFACES.md#hair-material), pigment, dye, roughness, cuticle, IOR, absorption and undo | CPU and Metal | CPU and Metal |
| Direct stage loading for trusted USD, USDA and USDC | `make app-usd` with local SDK or [`make app-portable-usd`](USD.md#portable-stage-reader) | Separate reader since private Preview 19. The Sparkle rehearsal remains separate |
| [Export PLY and STL](INTERFACES.md#mesh-export) | Native, no SDK | Preview 56, one binary mesh with unit and axis choices |
| [Export OBJ and MTL](INTERFACES.md#obj-scene-export) | Native, no SDK | Preview 56, static triangle meshes and diffuse colour |
| [Export GLB or glTF](INTERFACES.md#gltf-scene-export) | Native, no SDK | Preview 56, one evaluated frame |
| [Export USDA, USDC or USDZ](USD.md#usdz-export) | `make app-usd` or `make app-portable-usd` | Preview 56, current frame or [full shot](USD.md#animated-scene-export) |
| OpenPBR and supported MaterialX graphs | Optional layered build | Excluded |
| PNG, linear RGBA32F, geometry and sampling data | Yes | Yes |
| OpenEXR including geometry or sampling channels | Optional local libraries | Excluded |
| AgX, Standard, Neutral and optional HDR denoising | Installed Blender | Installed Blender |
| CLI, MCP, live Blender engine and Hydra plugins | Separate targets | Outside the app |
| Release and Beta checks | Rebuild from source | Sparkle 2, private test feed only |

Rows describe the compiled paths. Consult [import limits](INTERFACES.md#obj-and-gltf-import), [Blender conversion limits](INTERFACES.md#blender-scene-import) and [measured results](RESULTS.md#private-mac-upgrades) for actual coverage. A reader accepting a file does not guarantee its materials, lighting or animation match the source. Only open trusted scenes with an external converter.

## Hardware and operating system

| Machine | OS | Evidence |
| --- | --- | --- |
| Apple M5 Max, 128 GiB | macOS 27.4 | Development suite with Xcode 27.3, native window tests, [portable upgrades](RESULTS.md#sparkle-relaunch-and-recovery) and Studio check |
| Apple M2 MacBook Air, 8 GiB | macOS 27.4 | [Studio checks](RESULTS.md#macbook-air-studio-check) and [two timed launches](RESULTS.md#macbook-air-repeat-launches). Exact in-process Metal replay, smooth view, controls visible at 1710 × 1107 points and a reported 73 s Atelier render. [Meridian Motion](RESULTS.md#macbook-air-motion-check) took 4.64 s then 4.48 s |

The Air used two private, notarised diagnostic builds of the portable baseline with the updater omitted. Both opened Studio and ran CPU and Metal checks automatically. A [third private preview](RESULTS.md#metal-mesh-builds) opens Atelier normally and includes Galleria and Field as separate GLB examples. It also omits the updater. Its extracted archive passed checks on the M5 Max. Preview 5 passed the motion exercises on the Air. File → Open Scene worked when a drop over Particles failed. The tester confirmed the [preview 6 drop fix](RESULTS.md#private-preview-6) on the Air. [Preview 7](RESULTS.md#private-preview-7) adds Plume to the shelf and includes Whiskers as a separate snapshot. The [width exercise](INTERFACES.md#tapered-strands) awaits an Air run. Isolated mesh performance, installation environment, offline behaviour, larger imports, general export, Blender and updates remain unverified there.

[Preview 8](RESULTS.md#private-preview-8) was confirmed working on the Air. [Preview 9](RESULTS.md#air-reeds-retest) added Tresses and Apply Hair. The Air report identified missing Undo in Explore and a shading discontinuity at Reeds joints. [Preview 10](RESULTS.md#private-preview-10) fixed the joints and scene undo. The Air retest exposed a separate gap when rotating unedited Reeds. [Preview 11](RESULTS.md#private-preview-11) adds view history. Air confirmation is pending.

The app needs a Metal display even when using the CPU reference. The mesh GPU backend requires Metal ray tracing. The optional package was checked for arm64. Ordinary SDK-free and updater-linked executables on this Mac reported a minimum macOS version of 27.4. A separate [compatibility build](RESULTS.md#mac-deployment-targets) targets 15.0. Runtime checks on macOS 15 and additional GPU generations remain open. The packaging script checks the arm64 load command against an explicit target and sets `LSMinimumSystemVersion`. The test feeds use the same minimum version. Recheck the effective deployment target for each candidate, including nested code.

Use a fresh source tree for each deployment target to avoid cached objects from another target. These commands exercise the baseline without optional libraries.

```sh
export MACOSX_DEPLOYMENT_TARGET=15.0
make -j4 HAVE_EXR=no app test
python3 tests/mac_app.py
```

The optional update checks below also inherit the environment setting. Run them individually on a desktop with the [pinned Sparkle archive](DEPENDENCIES.md#mac-updater-selection). The first check uses Blender for finishing.

```sh
python3 tests/updates.py
python3 tests/private_upgrade.py --relaunch
```

Inspect an app by setting `APP` to its absolute path.

```sh
vtool -show-build "$APP/Contents/MacOS/Mote"
otool -L "$APP/Contents/MacOS/Mote"
codesign --verify --strict --deep "$APP"
xcrun stapler validate "$APP"
spctl --assess --type execute -vv "$APP"
```

Run the last two checks on a notarised candidate. The development app is signed ad hoc and can link libraries in its original build environment.

## Private preview delivery

Test locally by default. Keep the checked app and sample scenes together under `build/`. If `git config --local --get mote.taildropNode >/dev/null` finds no pairing, finish with the local app path. When switching back to local testing, stop any active retry and remove the pairing. Leave any unsent archives local.

The [delivery helper](../tools/deliver_preview.py) uses the installed Tailscale CLI on the packaging Mac. It is independent of the renderer and Sparkle. Use it for finished private app previews only. Regular compiles, test runs and public builds never start a transfer.

With the owner's authorisation, run `python3 tools/deliver_preview.py --pair "$MACHINE"` once using the exact Tailscale machine name. The helper saves the device ID in this checkout's local Git configuration. To remove the pairing, run `git config --local --unset mote.taildropNode`.

Only in a paired checkout, set `ZIP` to the finished preview archive. After checking the extracted app, run

```sh
python3 tools/deliver_preview.py --send "$ZIP"
```

Use `--check` in place of `--send` for a dry run. The helper verifies the private app identifier, native document registration, signature, stapled ticket and Gatekeeper decision on a temporary copy. It sends that same ZIP to the paired Mac on the same account using its current eligible Taildrop IPv4 address. If the Mac is unavailable, keep the verified archive and retry when it reconnects. A replacement machine needs a new pairing. A completed transfer still needs a launch and render check on the receiving Mac.

The offline tests in `make test` use simulated peers and require no Tailscale installation. Run them separately with `python3 tests/deliver_preview.py`.

## Remaining release evidence

1. On a clean Apple Silicon Mac without this checkout, Homebrew or developer SDKs, check launch from the delivered archive with the normal download attributes. Record OS, GPU and display size. Disconnect networking and render Studio with both backends. Reopen a saved snapshot and fixed-size preset. Compare linear beauty and geometry to the same build, settings and hardware reference. Exercise cancellation, a missing map, file relinking, Explore and export.
2. Verify clear errors for missing optional components. On a second system with a supported Blender installation, check trusted conversion and the finish pass. Confirm the bundled script is used. Verify the notices in the actual archive. Review the licensing and redistribution obligations of every additional library before changing this package profile.
3. Rehearse migration with different renderer revisions and real settings. Test the scheduled interval, cancellation and restart deferral with an edit, active render and export. Verify the new process and the restored project. Repeat the [private upgrade checks](INTERFACES.md#mac-package-and-updates) before candidate approval.
4. Public distribution requires a release decision, a persistent update signing key under the maintainer’s control, a signed HTTPS feed, release notices and a reviewed build number. Keep GitHub binaries separate from source pushes. Test the exact downloadable archive before adding its entry to the feed. Preserve the last known working asset and publish a higher build for any fix.

The disposable clients use random identifiers and temporary keys. Never ship them or reuse the private fixture version numbers as evidence of an actual public release.

## Portable USD check

Use the [separate SDK and relocation tests](USD.md#portable-stage-reader). On a visible desktop, run `python3 tests/mac_app.py --bundle /path/to/Mote.app` on the private candidate and the extracted app. The original `fixtures/studio.usda` and its binary crate must render identically. The `Cobalt.usd` test layer in [the regression](../tests/portable_usd.py) changes only the pyramid material. Use **Open with OpenUSD** for all three files and compare the orange and blue pyramid. Preserve the layer and crate together. Reopen a saved .mote with the layers absent. Verify **Import time** under the elapsed timer, including on repeat renders. No external Blender, development libraries or host USD plug-ins should be loaded.

## Finder Quick Action

Preview 56 includes a sandboxed [Action extension](https://developer.apple.com/documentation/appkit/app-extensions) with one [Finder Quick Action](https://support.apple.com/guide/mac-help/perform-quick-actions-in-the-finder-on-mac-mchl97ff9142/mac). The File menu route is compiled into the app regardless of the build flag. Enable the extension explicitly when building a local candidate. Keep separate product identifiers for development, private testing and the updater rehearsal.

```sh
make -j4 WITH_FINDER=1 app
swift tests/finder_action.swift build/Mote.app
BLENDER=/unavailable python3 tests/finder_handoff.py build/Mote.app
python3 tests/mac_app.py --inspect "/path/to/Mosaic Study.mote"
```

The app test uses the 800 × 600 Mosaic snapshot from [the package fixture](USD.md#usdz-import-work). Run `build/mote-render-usd snapshot build/tiles/Mosaic.usdz > "build/tiles/Mosaic Study.mote"` after generating the fixture. The file is self-contained. For a portable candidate use `WITH_FINDER=1 WITH_ALEMBIC=1 app-portable-usd`. Repeat the Swift test on the signed and extracted apps and run the app test with `--bundle` pointing at the extracted copy. Verify activation with actual file providers as well as synthetic one, many and mixed selections. Never force-enable the extension or change the default app.

[Assemble](../tools/finder_action.py) the viewer under Contents/PlugIns. When changing the private parent identifier or version call `tools.finder_action.configure(app)` **after** writing the parent metadata. This synchronises versions and generates the action identifier, display name and Finder label. Use the stable `.SceneInspector` suffix for private previews and `.Inspect` for development. Keep the [build](https://developer.apple.com/help/glossary/build-string/) and [visible version](https://developer.apple.com/help/glossary/version-number/) identical in parent and child. Preview 56 uses build 50 and version 0.1.50. Sign the action with [its entitlements](../app/action/Inspect.entitlements), hardened runtime and the same identity as the parent before signing the enclosing bundle. Retain the [native document registration](#finder-document-check) separately. The action does not need a Finder Sync entitlement, a writable folder or an App Group.

**Document handoff.** Repeat [the handoff test](../tests/finder_handoff.py) with the extracted app path. Run on a desktop with other Mote copies closed. The test signs an isolated [sender](../tests/finder_sender.swift) locally with the action’s read-only entitlements, starts the specified Mote with Studio and passes Spiral PLY and STL files through the production [handoff code](../app/action/Handoff.swift). Check actual file arrival, native import sheet, reader, dimensions, cancellation and preserved Studio frame. A Launch Services callback alone cannot establish successful import. The test supplies the action URL and identifier from the package and uses two files inside the sender. Only the desktop test exercises the actual Finder provider and its security scope.

**Side-by-side test.** Keep the older private builds available. Inspect the active and duplicate records with `pluginkit -m -v -A -D -i com.moterenderer.Mote.PrivateAir.SceneInspector` and compare with the old `com.moterenderer.Mote.PrivateAir.Inspect`. Record the containing app and both version strings. A matching registration does not show which code ran. Use the badge inside the inspector for that check. Take the guide capture from a candidate with the private metadata, before bundling the reviewed PDF.

**Desktop test.** Launch the signed app, check About Mote, then Control-click one Mosaic Study.mote file in Finder. Choose **Quick Actions → Inspect in Mote 56** and confirm the **Preview 56** badge. The plain **Inspect in Mote** entry can still point at an earlier build. If missing, inspect the customisation list without changing the user’s choices. On macOS 27.4, General → Login Items & Extensions → By Category → Finder lists the action names. By App may only show identical Mote rows. Check the preview, stop, repeat, Done and an Open in Mote request for Spiral.ply. Test with the app both running and closed. Confirm a dirty scene is protected. Check aliases, several selected files and mixed types. Verify that the action did not write adjacent files or change the source. The File menu uses the same sheet and engine but cannot verify the Finder host, sandbox access or extension discovery.

## Finder document check

When preparing the private Air copy, call `tools.deliver_preview.prepare_private_preview(info, 31)` on the original plist with the relevant build number before configuring the action and signing. This keeps the `com.moterenderer.scene` editor and exported `mote` extension. The [handler rank](https://developer.apple.com/library/archive/documentation/General/Reference/InfoPlistKeyReference/Articles/CoreFoundationKeys.html) describes the app as the creator of its own format. Preview 27 also keeps imported type descriptions and 13 Viewer declarations at [rank None](https://developer.apple.com/documentation/bundleresources/information-property-list/cfbundledocumenttypes/lshandlerrank). Verify that every identifier in the action catalogue has a receiver. The action looks up [all copies of the app](https://developer.apple.com/documentation/appkit/nsworkspace/urlsforapplications%28withbundleidentifier%3A%29), matches its enclosing path and disables [running app substitution](https://developer.apple.com/documentation/appkit/nsworkspace/openconfiguration/allowsrunningapplicationsubstitution). Do not reuse the plist stripping step from the isolated Sparkle rehearsal.

```sh
python3 tests/deliver_preview.py
python3 tests/mac_app.py --bundle build/portable/Mote.app --finder-print
```

Repeat with the extracted app and add `--print-file "/path/to/Print.mote"` to use an exact copy of the enclosed example. Default fixture generation uses the bundled helper to freeze the original Print stage and removes the source assets before launch. The harness uses `open -n -W -a` with the selected bundle and a real document event. It checks the 1,000,000 m far plane, three embedded textures, render completion, menu action, blocked write before approval, successful export after approval and a reopened moved folder. It also compares the original file bytes.

A targeted launch cannot establish the user's default. On the test Mac, launch the new app once, check **About Mote · Preview 26** in the Mote menu, quit it, double-click the file and check the menu again. If another version wins, use [Finder → Open With](https://support.apple.com/guide/mac-help/choose-an-app-to-open-a-file-on-mac-mh35597/mac) to select the current copy for this file. Keep a separate record of which version handled the double-click.

## Mesh export and timing check

Run the [combined export check](#obj-export-check) and capture `MOTE_CAPTURE=MeshExport` and `MOTE_CAPTURE=ExportTime` separately with `python3 tests/mac_app.py --gltf-export`. The test changes both mesh scale and format, verifies approval resets and deliberately tries an existing folder. Check the last successful time after the sheet closes, its presence in diagnostics and the absence of filenames in copied text. Test USD independently with `--usd-export`.

On the test Mac, [export Ripple as OBJ](USER_GUIDE.md#export-obj-and-mtl) and use **Copy Export Time** on the folder button. Import Spiral.ply and [export binary PLY and STL](USER_GUIDE.md#export-ply-or-stl). Verify 15,360 triangles, 7,682 vertices, Y size 0.12 m for PLY and Z size 120 mm for STL. Move and open the copies. Check the height, consent reset and cancellation. Verify the actual folder picker and context menu on the desktop.

## OBJ export check

Run `make -j5 WITH_ALEMBIC=1 WITH_FINDER=1 app-usd check-release-guide` in one invocation. A separate `make check-release-guide` stages the base app again, removing the optional USD helper. Run `MOTE_CAPTURE=OBJExport python3 tests/mac_app.py --gltf-export`. The combined native export test opens three File menu entries, blocks writes until approval and byte-compares all five formats with the CLI after moving the copies. Use `--bundle /path/to/Mote.app --print-file /path/to/Print.mote` to check the extracted preview without generating the fixture.

On the test Mac open Print and use **File → Export → OBJ Scene**. Expect 8 triangles, 2 instances, 2 materials and 1 map. Accept the changes, choose a new folder and move all three files. Reopen Scene.obj with relative textures. Check the patterned floor, pyramid, and ability to cancel. Export Ripple and time the save, then check the gold bands and 655,360 triangles on reimport. Confirm Reeds blocks export. See the [illustrated steps](USER_GUIDE.md#export-obj-and-mtl).

## glTF export check

Run `MOTE_CAPTURE=GLTFExport python3 tests/mac_app.py --gltf-export` on a visible desktop with a USD-enabled build to prepare Print. With a saved Print fixture, add `--print-file /path/to/Print.mote` and use any app build. Repeat with `--bundle /path/to/Mote.app`. The test opens the actual File menu and sheet, switches encodings, checks approval reset, writes GLB, glTF, OBJ, PLY and STL, moves the folders and compares every file to the CLI. The native save panel still needs a manual check.

On the test Mac open Print, inspect the counts and choose **Export Folder** after accepting the changes. Move the glTF folder. Open its Scene.gltf and the single Scene.glb separately using the same camera and shading. Check that Reeds blocks export. See the [illustrated steps](USER_GUIDE.md#export-glb-or-gltf).

## USD export check

In a USD build, open **File → Export → USD Scene** with a dirty shot. The action is available before a new render. In Explore, commit the camera first. Export a copy into a new folder, confirm the document is still dirty and reopen the exported layer from a moved folder. Try a mapped scene requiring consent and Reeds for a hard stop. Check that a cancelled picker leaves the sheet usable. [Guide task](https://moterenderer.com/guide/#usd-export) on page 20.

Choose **Studies → Motion**. At 12.5, open **File → Export → USD Scene**. Check the default frame, then **Full shot**, **USDC**, frames 1–49 and 24 fps. Export to a new folder. The receipt should persist, with no change to the master or playhead. Open the result in a time-aware stage reader and inspect frames 1, 13, 25 and 49. Mote itself reopens a static start pose. On Drift, confirm that particle motion blocks a full shot even with loss consent. Use `MOTE_CAPTURE=USDAnimation python3 tests/mac_app.py --usd-export` to capture the full-shot sheet.

Run `MOTE_CAPTURE=USDExport python3 tests/mac_app.py --bundle build/portable/Mote.app --usd-export` to test all three Studio encodings at 480 × 360 after edits, then capture the real Print sheet before accepting the PNG conversion. This supplies test destinations directly. Exercise the native name and location picker separately. Repeat the window check and [file comparisons](USD.md#static-scene-export) on the extracted candidate.

In Preview 56 repeat the export test with `MOTE_CAPTURE=USDPackage` to capture the Print package sheet. Switch from USDA after selecting the loss checkbox. Approval must clear. Check three embedded PNG maps and the 128 MiB notice, accept the rounding, then export. Move only Scene.usdz into an empty folder and open with OpenUSD. Keep CLI and MCP [package checks](USD.md#usdz-export) separate from the native sheet and interactive save panel.

## Native package checks

Generate Mosaic with the [upstream SDK](USD.md#usdz-import-work). Use the USD build on a visible desktop. Run `BLENDER=/unavailable python3 tests/mac_app.py --package build/tiles/Mosaic.usdz`. Repeat with `--bundle` pointing at the extracted private app. The test copies the package, removes the temporary source after import and compares a saved copy with the CLI. For the manual check use [Open a USDZ package](https://moterenderer.com/guide/#usdz), record **Import time** separately and repeat with Command-R. Confirm the three arches and tiled floor survive reopening a saved copy from another directory.

## Native mesh checks

```sh
make app
python3 tests/interfaces.py --polygons
BLENDER=/unavailable python3 tests/interfaces.py --large-obj
python3 fixtures/ripple.py build/mesh-examples
BLENDER=/unavailable python3 tests/mac_app.py --wavefront build/mesh-examples/Ripple.obj
python3 fixtures/spiral.py build/mesh-examples
BLENDER=/unavailable python3 tests/mac_app.py --polygon build/mesh-examples/Spiral.ply
BLENDER=/unavailable python3 tests/mac_app.py --polygon build/mesh-examples/Spiral.stl
python3 bench/polygons.py
make test-exchange
```

Keep [Ripple.obj and its MTL](../fixtures/ripple.py) together. Confirm **Native OBJ**, 655,360 triangles, two materials, **Height Y** 1.2 m. Record **Import time** before choosing **Import Scene** and the first and repeat render times. Check the gold bands and teal flutes after saving and reopening a separate .mote. Reopen the OBJ, change the normals and cancel. The current document should survive unchanged. Capture the sheet with `MOTE_CAPTURE=Wavefront`. Verify the saved mesh and linear film against the CLI. See [the guide](https://moterenderer.com/guide/#wavefront).

The two [Spiral files](../fixtures/spiral.py) have 15,360 triangles. Below the image and counts, check **Width X**, **Height Y** and **Depth Z** before choosing **Import Scene**. Height is 0.12 m for both. Change **Units** and check that the measurement changes even when the fitted camera keeps the vase centred. Reset, compare Flat and Smooth normals and match the two smooth renders. The exchange test independently writes both formats with a factory Blender instance. Supply `--bundle` to test a packaged app.

With the [Ogawa build and fixtures](#native-alembic-check), run `BLENDER=/unavailable python3 tests/mac_app.py --flag build/guide-cache/Flag.abc`. Check **Height Y** at the first sample (2 m), after entering 0.0625 s (2.25 m) and after Reset (2 m). Preview 22 shows height as the middle number of **Size · X, Y, Z**. Preview 23 labels the values separately.

## Native Alembic check

Build [the pinned dependencies](DEPENDENCIES.md#native-alembic-evaluation) under `build/`. The factory Blender writer is for generating test files. Reading an existing supported cache needs only the built helper. Use the configured `BLENDER` path for a non-default writer location.

```sh
make alembic
make test-alembic
python3 tests/alembic_import.py --fixtures build/guide-cache
BLENDER=/unavailable python3 tests/interfaces.py --alembic --existing build/guide-cache
make WITH_ALEMBIC=1 app
BLENDER=/unavailable python3 tests/mac_app.py --alembic build/guide-cache/Sail.abc
```

For motion coverage, generate fresh fixtures including Fin, Hidden and Changing. Run `python3 bench/alembic_motion.py build/guide-cache/Sail.abc` for the [frozen cache comparison](RESULTS.md#alembic-motion-and-live-scrubbing). The Sail window check accepts a single pose first, then opens **Full shot** at 0.5 seconds and compares the saved frame 13 with the CLI. Use `MOTE_CAPTURE=SailMotion` to refresh the guide. For a manual test open Sail, choose Full shot, 24 fps and Middle. Scrub to frame 25, release and choose **File → Export → Render Range**. In the default app suite check the native slider drag, actual 2 spp presentations and resumed full-quality frame 25. Test the PNG shortcut and region availability independently of the scene export sheets.

Keep `WITH_ALEMBIC=1` on subsequent app targets, including `app-portable-usd` with the portable SDK. A plain `make app` removes optional helpers from the development bundle. Check `mote-abc` with `otool -L` for system dependencies only, compare the three notice files in Resources with `build/sdk/alembic/install/licenses` and sign both helpers before signing the app. Exercise the relocated package with `--bundle` and the Sail test. Check **Import time**, shape changes, fractional time entry, flat normals and reopening the saved .mote on the Air. Verify fallback in a build without the helper. Keep the Sparkle rehearsal separate.

## Native FBX check

Look for **Import time** in the top right of the preview. After importing, click the elapsed time in the status bar and check the same value in the report. Generate the original guide scene with `python3 fixtures/arcade.py build/Arcade.fbx`. Run `BLENDER=/unavailable MOTE_CAPTURE=NativeFBX python3 tests/mac_app.py --exchange build/Arcade.fbx` after building the app. The importer starts directly. Check Keep, Hide, restoration, Daylight, Import Scene and stable IDs against the CLI. Include `Contents/Resources/ufbx.txt` in the signed bundle. The large commercial test remains private.

## Gallery checks

Run `python3 bench/gallery.py` after building the CLI. Run `MOTE_CAPTURE=1 python3 tests/mac_app.py --gallery` on an unlocked desktop, separately from the full window test. Repeat with `--bundle` pointing to the signed and extracted app. The [check](RESULTS.md#preview-32-gallery) waits for the Metal drawable on each 256 spp image, checks the thumbnails, then renders at 64 spp with Stable hit ordering and compares linear RGB, alpha and geometry against CLI and MCP. Use `python3 tests/mac_app.py --gallery --launch-model` separately to cover the initial preview cancellation path.

On an 8 GiB machine, launch without a document. Check that Sunbreak starts rendering automatically and copy the timings. Switch to Alpenglow and check the boat reflection, then compare Drift at frames 1, 24 and 48. Check that Studies opens Studio. Record the screen size, memory and first versus repeat timing separately.

## Animation queue check

In Drift set 320 × 180 and 64 spp. Choose **File → Export → Render Range**, set 1 through 37 in steps of 3, one retry and **Continue after errors**. Render into a fresh folder. Watch **Time left** after two new frames. For a slower check increase samples before starting. Choose **Pause After Frame**. Verify gaps on a contact sheet, then **Back → Continue**. Expect 13 ready and the paused count reused. Click the folder name to reveal it. Save the first page outside the range. The last page should contain just frame 37.

Run `python3 tests/interfaces.py --queue` and `python3 bench/queue.py` after the app has generated Drift. The [gallery check](#gallery-checks) also exercises the native queue, pause, resume and both pages. Its three-frame fault test keys focus to zero at frame 2 with a nonzero aperture. Check that **Back** restores the frame number and reason and that **Retry Missing Frames** reuses the other two frames. Use `MOTE_CAPTURE=1 python3 tests/mac_app.py --gallery` for RangeQueue and ContactSheet. Compare against [the results](RESULTS.md#animation-queue). Check actual Finder reveal and save panel selection separately.

## Image sequence check

1. Open Drift. Choose **File → Export → Image Sequence**. Confirm the sheet opens directly on frames 1 through 48 with step 1 and the current size and sample count. Repeat via the toolbar.
2. Set first 1, last 37 and step 3. Choose PNG, **Drift.{frame}** and padding 4. **Source frames** shows 1, 4 and 37. Switch to **Consecutive** at 1001. Check that the last name is Drift.1013.png.
3. Choose **Render & Export**. Name a new folder and confirm **Reveal** opens a flat set of 13 images. Check the playhead, export time and duplicate destination protection. Cancel another run after the first image and check for partial output.
4. Use **From Saved Range** to reuse an existing completed Render Range folder. Compare PNGs with the original frames. Check **TIFF** with raw film. On a still scene verify the guidance and explicit saved range option.

Run `python3 tests/interfaces.py --image-sequence` and `python3 bench/image_sequence.py` after generating Drift. Repeat with a clean portable CLI. Use `MOTE_CAPTURE=ImageSequence python3 tests/mac_app.py --gallery` to capture the sheet. Run the extracted app check separately. These tests drive the export session and use explicit destinations. The native file and folder pickers need a separate desktop check.

## Movie check

1. Open Drift. Choose **File → Export → Movie**. Check the same sheet opens from the toolbar. Set 1–37 step 3 and keep the source rate of 24 fps. Expect 13 images and 1.542 s. **Consecutive** should show 0.542 s.
2. Render **H.264** to a new MP4. Check the time and playhead. Keep the sheet open, choose **ProRes 4444** and export a new MOV. The button should say **Export**. Changing the range should restore **Render & Export**.
3. Open **From Saved Range** or use **Movie** on a completed queue. Choose **ProRes 422**. Check the result in a player. Cancel a separate encode and verify that the original frames are intact.

Run `python3 tests/interfaces.py --movie` for independent file timing and MCP retrieval. Run `python3 bench/movie.py` with local FFmpeg, ffprobe, Pillow and NumPy. Repeat both with the clean build and use `MOTE_CAPTURE=Movie python3 tests/mac_app.py --gallery` for the [illustrated sheet](https://moterenderer.com/guide/#movie). Keep the [decoded comparisons](RESULTS.md#movie-export) separate from linear film regression checks.

## Shortcuts check

Run `python3 tests/shortcuts.py` from the root after building the app and CLI. Repeat with `--bundle` and the extracted preview. This exercises the packaged action directly under Launch Services with an isolated preset directory. It checks the embedded catalogue, calls the Swift action and compares output to the CLI and MCP. A passing result still needs an editor test for discovery, permissions and file handoff.

1. Launch Preview 56 once. Save a render preset called Review with resolution set to 256 × 144. Leave an edited scene open.
2. In Shortcuts create **Select File → Render Mote Frame → Quick Look**. Choose **Draft** and select the supplied **Drift.mote**. With Frame empty, check the image for frame 24 and verify your open scene stays unchanged.
3. Select **Review**, expand the action and try **22.5**, then **31**. Compare the two PNGs. Use **Save File** to choose a new location and verify the dimensions. Enter **49** to check the range error.
4. Quit Mote and repeat with Frame **31**. Check for an unwanted window or gallery render. Open a scene from Finder afterwards. Record Shortcuts permission prompts and cancellation separately. Avoid replacing existing work.

If a system runner appears to wait after rendering, check the [one-image output permission](INTERFACES.md#render-mote-frame). Test with **Allow Once**. Measure rendering separately from the time spent in privacy and folder panels.

Use the range actions for background work. Verify the actions in the editor again after changing the bundle ID or upgrading a private build.

## Shortcuts range check

Run `python3 tests/shortcut_ranges.py` on the development app, then repeat with `--bundle` on the portable and extracted copies. The isolated launcher owns only its scratch library. Exercise another process holding the lock and an unlocked interrupted record separately. Check refusal of changed frames before continuing with restored originals. See [parameters and job retention](INTERFACES.md#shortcuts-range-jobs).

1. Open Preview 56. In Apple Shortcuts choose **Start Mote Range**, Drift.mote, 1 to 7, Draft, Step 2 and a local folder. Add **Get Mote Render Status**, wait up to 20 seconds, then **Get Mote Contact Sheet** and **Quick Look**. Check four slots.
2. In a second shortcut choose the same job and **Get Mote Render Frame** for frame 5. Compare with the published PNG. **Reveal Mote Render** should select its parent range. Check the source scene and any open document remain unchanged.
3. Run a longer shot and check confirmation. Try **Pause After Frame**, then **Resume**, **Cancel** and another resume. Quit during work, reopen and look for **interrupted**. Verify completed frames are reused. Check the system folder picker and any privacy prompts separately.
4. When convenient on a test machine, allow ordinary sleep during a render, wake and check progress and frame integrity. Avoid changing power settings or forcing another user's Mac to sleep. Check protected folders separately from read-only test directories.

## Workspace checks

Run `python3 tests/interfaces.py --outline` on both builds. Use `MOTE_CAPTURE=1 python3 tests/mac_app.py --workspace` on the development desktop. Repeat with `--bundle` on the extracted signed app. Keep a private pasteboard, test-only recents and temporary save folder. The test uses Sunbreak, the 840 × 560 minimum, native focus, one nested group of 254 trees, colour and power actions, two same-name materials, save and readback. Check the smaller window, organiser and support images in the guide.

Open Preview 56 and drag a corner, then use **Window → Window Size**. Try ⌘1 and ⌘2 below 1060 points and widen again. Test duplicate recent names, ⌘F, ⌥⌘F, Command-click and Shift-click, the undo title, save and reopen. Verify topic links and compare the report previews with copied text. Check both appearances, a second screen and relaunch. Use a synthetic history for Clear Menu. Keep the user's history and clipboard intact during automated checks. Never submit a test report.

## Render Jobs check

1. Run `python3 tests/workflows.py` from the root with the packaged app and CLI. Repeat with `--bundle` and optionally `--cli` for the portable and extracted builds. Add `--full` to repeat at the original 1024 × 576 resolution. Keep the temporary test store isolated. The suspension and termination apply only to a child launched by this test. Keep a separate physical sleep and wake test.
2. Run `MOTE_CAPTURE=Jobs python3 tests/mac_app.py --gallery` on the desktop. Inspect the paused and complete rows. Check the current scene after closing and compare the original gallery films. Run the Shortcuts range and voice regressions as well.
3. Launch Preview 56. Press ⇧⌘J and choose **Drift Review**. Check 48 frames, Draft and the destination before starting. Try **Pause**, **Resume**, then quit while running. Choose **Pause and Quit**. Reopen this build and finish the same job. Verify frame reuse and **Show in Finder**. If notifications are wanted, enable them explicitly and check a final message without filenames. Check opt-out. Never change notification or energy settings in automated tests.
4. Save the workflow. With Drift open use **Run Workflow** on the JSON. In Shortcuts pass the scene, saved JSON and a separate folder to **Run Mote Workflow**. Confirm the cost and inspect the job with **Get Mote Render Status**. Compare with the [CLI and MCP example](INTERFACES.md#render-jobs-and-workflows). The guide JSON is a Mote settings file. Open it through Mote or its Shortcuts action.

## App Shortcuts check

In the development, portable and signed extracted apps, run `python3 tests/voice_shortcuts.py` with `--bundle` as appropriate. The two isolated launches exercise the Swift actions, disable both independently and compare PNG and raw linear film to CLI and MCP. Repeat `python3 tests/shortcut_ranges.py` for status during recovery. Use `MOTE_CAPTURE=Voice python3 tests/mac_app.py --gallery` for the actual sheet, full-scene proof and keyboard shortcuts. The catalogue verifier checks the two tiles, parameterless actions, local authentication, four English phrases and return types. These checks do not measure speech recognition.

1. In Preview 56, open Sunbreak, press ⇧⌘K, then ⌘Return. Check the thumbnail and keep the scene open. Run **Preview Mote Favourite** in Apple Shortcuts. Compare the image with the saved thumbnail and check the workspace still shows the original film.
2. Try **Replace** with Drift at a different frame. Cancel and verify the old favourite, then confirm and check the new one. Turn on **Allow render status**. During a range run **Check Mote Progress**. Check counts and make sure the response omits scene names and paths.
3. On a Mac with Siri already enabled in English, try the [four phrases](INTERFACES.md#app-shortcuts) and record the recognised action, result and any permission prompts. Check VoiceOver labels, keyboard navigation, an unsupported language and a locked Mac separately. Leave system preferences alone.
4. Choose **Remove** and turn off **Allow render status**. Confirm each action explains how to opt in again. Avoid changing an artist’s existing choices when testing. Use the isolated launcher for unattended work.

## OpenVDB check

Use the [pinned SDK and notices](DEPENDENCIES.md#openvdb-reader). Keep `WITH_VDB=1` on later app builds. The default build removes this helper and its notices. Sign `Contents/MacOS/mote-vdb` before signing the parent. Verify the seven notice files in `Contents/Resources/OpenVDB` after extraction.

```sh
make openvdb
make test-openvdb
make WITH_VDB=1 WITH_ALEMBIC=1 WITH_FINDER=1 app-usd
build/vdb-fixtures build/guide-cache
BLENDER=/unavailable MOTE_CAPTURE=Volume python3 tests/mac_app.py --vdb build/guide-cache/Nimbus.vdb
BLENDER=/unavailable MOTE_CAPTURE=1 python3 tests/mac_app.py --vdb build/guide-cache/Cinder-01.vdb
python3 bench/openvdb.py
python3 bench/vdb_motion.py
BLENDER=/unavailable MOTE_CAPTURE=1 python3 tests/mac_app.py --vdb build/guide-cache/Beacon-01.vdb
python3 bench/vdb_motion.py --beacon
python3 fixtures/cinder.py --beacon > build/Beacon.mote
```

Repeat with `--bundle` pointing to the extracted app and benchmark with `--reader` pointing to its mote-vdb. Use the [illustrated steps](https://moterenderer.com/guide/#openvdb) and check the Load Preview gate, the two resolutions, Exact rejection, centimetres, Reset, import time and render. Open the generated Plume.vdb and switch to **thin smoke**. Check **Fog** edits after Save Scene As and reopen the copy with the original file moved. For the agent test keep the standalone CLI and the Scene extension together.

**[Cinder sequence](https://moterenderer.com/guide/#vdb-motion).** After Load Preview, choose Fields, temperature, Normalized, Strength 2, then Motion → vel. Timing → Add frames selects 02–05 together. Set spacing 4. Check five samples on 1–17, seek 8.5, 17, 8.5 and compare the repeated linear films. Remove heat and velocity and confirm the key overrides are cleared. The test supplies URLs directly to the selection handler. The file picker and the import sheet are separate checks.

**[Corona and HaloClear](https://moterenderer.com/guide/#vdb-light).** Run `MOTE_CAPTURE=Corona python3 tests/mac_app.py --vdb build/guide-cache/Corona.vdb` and repeat with `HaloClear.vdb`. Repeat both on the extracted app. Check the independent preview, the count above the tip, Density comparison and exact reselect. The empty grid must fail with defaults, allow field names before the first valid preview and show two light-only cells after retry. Compare both import previews and accepted frames against the CLI. Use `python3 bench/vdb_light.py` and repeat with the extracted reader and portable CLI.

**[Beacon mask](https://moterenderer.com/guide/#vdb-fields).** Check that the scalar list includes flame and the vector list includes vel. Render flame alone at 2750 K and strength 4. Add temperature in Normalized mode, check Flame K disappears, then use strength 2. Override the layout with Cell centres, turn velocity off and reselect vel. Auto should resolve to face averages. Repeat the Cinder shot checks with Beacon-02 through 05. Verify the app and extracted helper separately.

## Independent emission check

Run `MOTE_CAPTURE=1 python3 -u tests/mac_app.py --fire` and repeat with `--bundle` on the extracted app without capturing. This covers both Ember and [Aurora](https://moterenderer.com/guide/#independent-light). Open **Studies → Aurora → Fog**. Check **Thermal emission → Weighting** shows **Independent** and 53,295 cells emit without smoke. Switch to **Density**, render and check the illuminated curtains disappear. Undo, render again and compare linear RGBA and geometry at 800 × 450, Stable, 64 spp. Compare the two modes with the CLI and MCP. The Weighting menu needs a density grid. A box without a grid has unit density.

For the guide keep Aurora, FireColour and ForestHeat current together. Review the custom ramp, the density controls in Ember, the forest inspector and both states of the Help button. The private folder includes the original editable scene and a 1600 × 900 still. The lake is a reflective surface and the palette is an artistic mapping.

## Fire colour check

Run `MOTE_CAPTURE=FireColour python3 -u tests/mac_app.py --fire` and repeat with `--bundle` on the extracted preview. Use the matching CLI tree. The focused test opens Ember at 576 × 576, 256 spp, checks Lagoon against an independent MCP edit, inserts and changes a stop, undoes, redoes, deletes, restores Blackbody and reopens the saved ramp. Verify the [illustrated controls](https://moterenderer.com/guide/#fire-colour) in the 270-point inspector. Check baked fields in Beacon and editable temperatures in Cinder separately.

## Thermal emission check

On Sunbreak select Fog → Density → Drift. Set Playhead to 25 and press Return. Click Add heat. Check the 1200 to 2200 K range, the amber swatch and Strength 0.25. Compare 0, Undo and Remove. Change the end temperature while leaving strength fixed. Save a copy and reopen it. In a local box without a density field, Add heat should offer a single temperature. A scene with per-cell values keeps its grid during strength edits.

Run `MOTE_GUIDE_GALLERY=1 MOTE_CAPTURE=1 python3 tests/mac_app.py --gallery` for ForestHeat. Repeat with `--bundle` on the extracted app. Verify changed colour, unchanged geometry and exact raw replay at zero strength. See [field syntax](INTERFACES.md#thermal-emission) and [measurements](RESULTS.md#thermal-emission).

## Fog velocity check

In Sunbreak select Fog → Density → Drift. Set Playhead to 25 and press Return. Render with Command-R. Check Y at 0.9375 m/s and a four-cell rise. Set Velocity scale to −1 to sink, then 0 to freeze. Remove velocity and undo. Save a separate scene, reopen and verify the direction and shift. Compare with Animate Wisps using Add velocity at frame 25. A matched pair of keys and a single moving key should agree here. The uncorrected fade should look different.

Run `MOTE_GUIDE_GALLERY=1 MOTE_CAPTURE=1 python3 tests/mac_app.py --gallery` for ForestWind. Repeat the gallery against the extracted bundle. Keep the raw colour and geometry checks on the matched pair, the fresh drift, reverse, Remove and Undo. See the [supplied vector field contract](INTERFACES.md#fog-velocity) and [results](RESULTS.md#fog-velocity).

## Density animation check

Open Sunbreak, select Fog and click Animate Wisps. Choose Sparse for the illustrated example. At frame 25 the playhead should show 1 → 49 at 50%. Change to Hold, render and compare with frame 1. Switch to Linear. Add a key at 25, set Weight to 0.25 and press Return. Test changing Key time to 26.5, deleting the key and undoing the deletion. Save a copy and reopen it. Clear should unlock Region and Profile while retaining the timeline.

Use `MOTE_GUIDE_GALLERY=1 MOTE_CAPTURE=1 python3 tests/mac_app.py --gallery` for ForestMotion. Compare the raw held frame to static Wisps, check the changed interpolated film, geometry, fractional retiming, clear and undo. Repeat against the extracted app. The [interface reference](INTERFACES.md#density-animation) covers custom grids and limits.

## Two fog regions check

Run `MOTE_GUIDE_GALLERY=1 MOTE_CAPTURE=ForestPair python3 -u tests/mac_app.py --gallery`. The guide test splits a fresh Sunbreak box and sets Wedge on the positive local Z half. It compares the 256 spp film and picking data before and after **Swap regions**, then removes the second region and checks Undo back to the original box. Repeat on the extracted build. Review [the illustrated steps](USER_GUIDE.md#split-fog-into-two-regions). Heat and density animation require one bank. Use `MTL_DEBUG_LAYER=1 python3 tests/interfaces.py --fog-pair` for the transport and MCP checks.

## Overlapping fog check

Use `MOTE_GUIDE_GALLERY=1 MOTE_CAPTURE=ForestOverlap python3 -u tests/mac_app.py --gallery` for [Sunbreak](USER_GUIDE.md#mix-overlapping-fog). Start from the swapped separated pair. Choose Add and Match centres, then Second. Compare the mixed and priority films, unchanged picking, priority swap replay and Undo after removing the other region. Repeat on the extracted app. Keep the preceding CLI and its shaders for `python3 bench/fog_pair.py --overlap --before DIR/mote-render`. Run the two-region tests above with both builds.

## Grid overlap check

Run `MOTE_GUIDE_GALLERY=1 MOTE_CAPTURE=ForestLayer python3 -u tests/mac_app.py --gallery`. Check [Sunbreak](USER_GUIDE.md#layer-fog-over-wisps) after the Sparse Wisps shot. Add bank preserves the 172032-byte grid. Compare both orders at 128 spp, verify picking against the single grid and confirm the nested profile after Swap regions. A second grid must be refused. Undo through the swap, sample change and new bank. Repeat with the extracted app using `--bundle`. The illustrated gallery allows 480 seconds overall including the two additional frames. Individual render deadlines are unchanged.

### Animated layered fog check

Use `MOTE_GUIDE_GALLERY=1 MOTE_CAPTURE=ForestLayerMotion python3 -u tests/mac_app.py --gallery`. Check Sunbreak at frame 25 with Sparse Wisps and wind. Add a bank, render at 128 spp and swap. Check for an unchanged film and picking, protected removal of the moving grid, and undo through wind. Run `python3 tests/mac_app.py --vdb build/guide-cache/Cinder-01.vdb` and repeat with Beacon-01.vdb. Add and swap at 8.5, check exact replay and undo both edits before removing the channels. Repeat with the extracted app via `--bundle`.

### Two static grids check

Run `MOTE_GUIDE_GALLERY=1 MOTE_CAPTURE=ForestTwoGrids python3 -u tests/mac_app.py --gallery`. After the layered Sunbreak check, swap the uniform bank to the first position and choose Billows. Check the [two profiles](USER_GUIDE.md#combine-two-fog-grids), available motion controls, changed radiance, unchanged geometry, exact swap and undo back to one grid. Repeat with `--bundle` against the extracted app in its matching build tree. For CLI and MCP run `MTL_DEBUG_LAYER=1 python3 tests/interfaces.py --fog-pair`.

### Two moving grids check

Run `MOTE_GUIDE_GALLERY=1 MOTE_CAPTURE=ForestTwoWinds python3 -u tests/mac_app.py --gallery`. At frame 25 give the first box Billows and a downward drift while the second keeps two rising Wisps keys. Verify **Moving mist** shows **Both grids**. Check changed colour, unchanged geometry, exact replay after swapping, protection against removal, clearing one track, restoration of the single-grid file format and undo. Repeat with the extracted app via `--bundle`. Retain the Cinder and Beacon checks for the original one-grid importer. See the [artist walkthrough](USER_GUIDE.md#animate-two-fog-grids).

## Convex fog check

Run `MOTE_GUIDE_GALLERY=1 MOTE_CAPTURE=ForestWedge python3 -u tests/mac_app.py --gallery`. Repeat with `--bundle` and the matching CLI tree for an extracted app. In **Sunbreak** select **Fog → Boundary**. Compare the full box, Wedge and Wedge mirrored on X at 1024 × 576 and 256 spp. Require changed linear colour, unchanged geometry and the completed drawable. Check Pyramid resets the mirror and undo restores both the mirrored wedge and the initial box. With a grid selected the shape control is unavailable. Choose Uniform to enable it. Choosing Box re-enables the grid controls. See [controls and limits](INTERFACES.md#convex-fog).

## Fog rotation check

Open Sunbreak and select Fog. Keep Local, choose Wisps, set Density scale to 1.5 and render. Under Orientation, set Z to 12, press Return and render again. Look for tilted ribbons at a fixed camera. Orientation → Reset clears only those angles. Undo and save a copy. Reopen the copy and check the fields. Try Solstice with [12, -25, 18] in the glass scene. Switching to Global in a compatible scene removes the orientation.

Use `MOTE_GUIDE_GALLERY=1 MOTE_CAPTURE=1 python3 tests/mac_app.py --gallery` for ForestRotation and `MOTE_CAPTURE=FogRotation make test-app` for Solstice. Check profile, reset, Undo, geometry, saved scene and app, CLI and MCP film replay. Time the first turn and repeat after relaunch. Report first preview and GPU shading separately because the first turn may compile a pipeline. See [measured results](RESULTS.md#fog-rotation).

## Global fog check

Open **Studies → Atmosphere**. Select Fog. Check **Global**, Extinction 0.042, Albedo 0.42 and Anisotropy 0.22. Increase extinction, render and undo. Open Solstice, change Local to Global, render and undo. The light shafts should return with the first image. Run `MOTE_CAPTURE=Atmosphere python3 tests/mac_app.py` with the development bundle and repeat the window check with the extracted app. Keep the 1024-sample study separate from the 256-sample Solstice comparison.

## Sparse fog check

Open Studies → Solstice, select Fog and switch Density to Wisps. Set the scale to 1.5, press Return and render. Auto should report Dense · 1024.0 KiB for this shot. Select Sparse and render again. Expect 168.0 KiB and 608 of 4096 tiles in the tooltip. Check the glass and mist at Match Final. Compare GPU shading in Timings. Undo should restore the prior storage option. Save a copy with Sparse, reopen and inspect the controls. Repeat in Sunbreak. The size is the field buffer only.

Run `MOTE_CAPTURE=Wisps python3 tests/mac_app.py` for the Solstice inspector capture, exact film, geometry and Undo checks. The test waits for pending fog validation before accepting a completed frame. Use `MOTE_GUIDE_GALLERY=1 MOTE_CAPTURE=1 python3 tests/mac_app.py --gallery` for the illustrated Sunbreak walkthrough. Use `python3 bench/sparse.py` to compare layouts. For an older CLI, keep its matching shader resources and pass `--before /path/to/mote-render`. See [results and limitations](RESULTS.md#sparse-fog).

## Edit menu focus in desktop checks

Run the extracted app with the test script from its matching build tree. For a portable preview use `python3 -u "$BASELINE/tests/mac_app.py" --bundle "$APP" --foreground`. The script selects Glaze and material edits from the adjacent CLI’s `openpbr` flag. Passing `--bundle` alone changes the app, leaving the comparison CLI and MCP in the script’s tree. Mixing a layered CLI with the portable app causes a misleading “Unknown field inputs” failure.

The Reeds test needs the isolated Mote window active when it validates the native Edit menu. Run one window suite at a time on an unlocked desktop. After building the development app with its USD helper, `python3 -u tests/mac_app.py --foreground` launches through Launch Services. If the log reaches OrbitHistory but the suite is waiting for the Edit menu key window, give that exact test window keyboard focus. Leave the camera and history controls untouched. Activating a button or cancelling a sheet can race the test. A visible Undo button alone does not verify menu shortcuts. Look for the unedited orbit and Free view replay passes plus the final app and MCP comparisons. [Preview 53 results](RESULTS.md#preview-53-integration-checks).

## Rough glass check

Run `MOTE_CAPTURE=LakeGlass python3 tests/mac_app.py --facets`. The test opens Alpenglow, sets Roughness α to 0.2 on the lake and compares Single and Multiple at 1,024 × 576, 256 spp in Stable mode. Check the [inspector](https://moterenderer.com/guide/#rough-glass) and sail reflection. Keep the raw film change, identical geometry, saved scene, two undo and redo steps, CLI and MCP replay. The gallery suite includes this check. Use `python3 bench/facets.py --lake build/app/examples/Alpenglow.mote` for isolated timings at half the dimensions.

## Moving water check

Run `MOTE_CAPTURE=LakeWaves python3 tests/mac_app.py --waves` on a visible desktop. Open **Studies → Breeze**, select **Lake surface** and go to frame 47. Set **Height scale** to 1.5 and enable **Reverse**. Test undo and redo, save, reopen, scrub to 42 then back to 47. Compare the settled 768 × 432, 128 spp Stable linear film and geometry with the CLI and MCP. Check that all eight components remain editable and the guide opens at [Animate a lake](USER_GUIDE.md#animate-a-lake). Use frames 1 through 96 at 24 fps for the four-second loop. Keep the local movie out of Git. See [measurements](RESULTS.md#moving-water).

## Open vessel check

Run `MOTE_CAPTURE=Waterline python3 tests/mac_app.py --vessel` on the development app with the optional USD worker. In **Studies → Sounding**, select **Tank**, change **Fill** from 62% to 44% and render. Check the surface readout of 0.8418 m, the change in the brass rods, the liquid material shortcut and the 256 spp capture. Keep the tank visible. Check undo, redo, save and reopen. The test compares linear colour and geometry before and after reopening, then checks raw colour against the CLI, MCP and the bundled helper when present. Use [the guide](https://moterenderer.com/guide/#vessel) for the illustrated steps.

## Rough nested glass check

Run `MOTE_CAPTURE=FrostedLagoon python3 tests/mac_app.py --nested`. In [Stillwater](https://moterenderer.com/guide/#nested-rough) compare polished Lagoon with Nested at α 0.2, Stable Metal, 640 × 400, 256 spp, seed 42. Check Crystal outside Lagoon, unchanged geometry, undo, redo and exact CLI and MCP replay. For the equal-index comparison the test gives Drop its own copy of Lagoon so the separate air boundary stays fixed. Run `python3 bench/nested.py --stillwater` on a quiet GPU for the smaller timing comparison.

## Guide maintenance

[User Guide](USER_GUIDE.md) is the single authoring source for the [searchable guide](https://moterenderer.com/guide/) and PDF. Update affected steps, captions and edition date with every user-facing change. Use one plain-text comment below each heading for the permanent fragment, category, capture name and alt text. Use three fields for reference pages and four for illustrations. Omit markup and double hyphens inside the fields. Check the format with `make check-guide`. Maintain the original fixture allowlist in [the builder](../tools/guide.py). Use three numbered steps and a tip for illustrated topics. For agent or host pages use a reference tag, subheadings, paragraphs, code blocks and a closing tip. Check long headings and page breaks when extending the current layout. Preview 66 has three contents pages with 35 rendering, 14 production and 30 connections topics. Each allows 40 chapters with 20 rows per column at the tightest spacing. Each topic returns to its own directory page. Preserve the embedded JPEGs and binary PDF streams when adding captures. Check the PDF destinations again after every addition.

1. On a visible Mac with the [headless USD SDK](USD.md#reproduce-locally) and optional documentation tools in [dependencies](DEPENDENCIES.md), run `make guide-frames` on Metal for large stills, then `make guide-captures`. The frame target writes seed 42 renders to `build/guide-frames` at 2048 × 1152. Use the reviewed originals when the scenes and render settings are unchanged. The second target runs the isolated app test with window captures, the native FBX check, the [USD export sheet](#usd-export-check) and [Sail import](#native-alembic-check). Capture [Flag and Spiral](#native-mesh-checks) for the labelled dimensions. It builds the optional Ogawa dependencies and needs the factory Blender writer for the generated Sail example. Keep private scenes and user settings out of the images. Review the selected screenshots in `build/app-captures`.
2. Rebuild source launchers with `python3 tools/mcp_bundles.py`. Verify the manifests and use `make guide` then `make check-release-guide`. Inspect every page with Poppler, check links and exercise the app. The bundle picks up `output/pdf/Mote-User-Guide.pdf` before signing. The PDF is tracked in Git so a clean build always includes it. No guide toolchain or download is required to compile. Confirm the PDF in the extracted signed bundle.
3. Refresh the separate website checkout with `python3 tools/guide.py` there, pointing at the renderer’s `build/guide` when necessary. Check the hashes, desktop and mobile search, deep links, PDF and the deployed revision. Commit the reviewed PDF, guide source, digest record and the two MCPB files to the renderer repository. Keep raw captures and the app private.

For just the gallery windows, run `MOTE_GUIDE_GALLERY=1 MOTE_CAPTURE=1 python3 tests/mac_app.py --gallery` after building the app. Check that Sunbreak shows mist, coloured coefficients, a scaled grid and a split comparison. Confirm the mainsail selection, Undo Orbit, both Lake proofs sheets, the 320 × 320 detail, export time and live progress in Alpenglow. Read the playhead on Drift. Keep original film output separate from screenshots. Use the three published Render WebPs and Sunbreak window for the README. Check that all four load through GitHub’s image proxy before sharing the link.

For each release, refresh the date, preview or release number, captures, instructions and both published editions. Run `MOTE_CAPTURE=Region python3 tests/mac_app.py --region` for the focused [region](INTERFACES.md#render-region) crop and Undo test. Keep the test window active for the native Edit menu. If a background terminal cannot activate it, use `python3 tests/mac_app.py --foreground` for the same isolated run through Launch Services. Use direct launch for timed captures. Check [Solstice](INTERFACES.md#local-fog) with zero grey extinction, Undo and the Fog box controls. Run the full `python3 tests/mac_app.py` for [RGB fog](RESULTS.md#rgb-fog). Compare the saved scene to an independent MCP edit and CLI replay. Recapture **Fog colour** when those rows change. Check **Density** with Billows at 1.5, Uniform, Undo and a saved scene compared to the MCP revision. See [grid controls](INTERFACES.md#fog-density). Check the [glass inspector](INTERFACES.md#nested-glass) against the CLI report, including visibility after an edit. `make test` checks chapter structure, rebuilds the MCPB archives in memory and verifies SHA-256 for the PDF, guide source, builder and agent files using `docs/guide.lock.json`. The packaging script runs this check and compares the bundled copy. A stale set fails before signing. Visual accuracy still requires reviewing new captures. The website and desktop app ship independently.
