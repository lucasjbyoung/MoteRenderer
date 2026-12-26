# Mote User Guide

26 December 2026 | macOS | Apple silicon

## Render your first image
<!-- first-render | Start | Atelier | Atelier opens with a lit still life, the scene outline and render settings. -->

Start with a built-in example to get a finished image before importing your own work.

1. Open **Mote**. Atelier starts rendering automatically. To build from source on an Apple silicon Mac with Xcode, run **make -j4 app** in the project folder, then **open build/Mote.app**.
2. Choose **Studio** in the examples strip for a quick test. The picture refines as samples accumulate. Press **Command-R** to render again or **Escape** to stop.
3. Choose **Export** and save a PNG. If you start a second render, Export still refers to the last completed image until the replacement finishes.

> Press Command-1 for the outline, Command-2 for the inspector and Command-3 for examples. Use Help to reopen this guide.

## Open a scene or model
<!-- import | Start | Import | The 3D Studio import preview lets you check a model before replacing your scene. -->

Open a native scene directly. For an imported model, check its scale, camera and materials before spending time on a final render.

1. Choose **File > Open Scene** (Command-O) or drop a file onto the image. Check the filename in the drop hint. Drag back out to cancel.
2. Use **.mote** for an editable Mote snapshot. Static 3DS, OBJ with MTL, glTF and GLB have native readers. Keep external textures beside the model and check missing-file warnings.
3. BLEND, FBX and Alembic require a separate Blender install. Choose **Load Preview** only for a trusted scene. For USD, USDA or USDC use the optional OpenUSD build or the Blender import path.

> Imported materials can differ from the source. Check one familiar object before accepting the conversion. A .mote copy keeps your original file intact.

## Frame a shot in Explore
<!-- explore | Camera | OrbitHistory | Undo Orbit is in the toolbar when the inspector is hidden. -->

Try a new angle while keeping the last completed camera render available.

1. Press **Command-4**. Choose **Orbit**, **Pan** or **Dolly**, then drag the image. Pinch to dolly. Select an object and press **F** to frame it.
2. Release the drag. **Command-Z** undoes one whole move. **Shift-Command-Z** redoes it. The buttons sit at the top of the inspector or in the toolbar. Explore remembers up to 32 moves.
3. **Reset view** goes back to the render camera while you keep exploring. **Use View** commits the chosen angle as one scene edit. **Return** or Escape leaves without changing the camera.

> Before you move, Undo applies to the scene. After a move, use the inspector’s Scene row for material edits. This keeps the current viewing angle.

## Select and light objects
<!-- selection | Scene | Selection | A centre-ray pick selects an object and reveals its settings in the inspector. -->

Select from the outline or click a finished image with geometry passes enabled.

1. In **Render**, enable geometry passes and render again if clicking does nothing. Small objects near an edge may be easier to pick in the outline.
2. Under **Selection**, inspect the material assignment before editing it. A shared material changes every object that uses it. Use **Command-Z** to undo a scene edit outside Explore.
3. Choose a light in the outline. Change its position or output and render again. Enable **Live updates** to restart automatically after a short pause between edits.

> Save Scene As writes a .mote copy with the camera, resolution, lights and materials. Save render settings in a separate preset so you can reuse them on other scenes.

## Balance quality and time
<!-- sampling | Rendering | Progress | The status bar reports progress while a new frame accumulates. -->

Samples per pixel (spp) control how many camera samples contribute to the image. Dark reflections and indirect light often need more samples.

1. Start with **Draft** at 8 spp while composing, then **Balanced** at 128. Choose **Final** at 1,024 spp for a longer check. Compare the same crop at the same resolution.
2. Try **Adaptive** to spend more samples on noisy pixels. A separate pilot estimates the budget. The maximum sample count is a ceiling. Check fine highlights before relying on the result.
3. Keep **Metal** for interactive work. Use **CPU** as a reference. If coincident triangles flicker, try **Stable** hit order on Metal. This can take longer.

> Keep seed and sampler fixed while comparing one setting. Change the seed to see which speckles move. A higher sample count cannot repair an incorrect material assignment.

## Save a render preset
<!-- presets | Rendering | SavePreset | The save sheet summarises the current render job and offers a fixed resolution. -->

Use a named preset for a review pass, a final image or a repeatable test.

1. Set the engine, sampling, light paths, filter and output passes. Outside Explore choose **Render > Save Render Preset** (Shift-Command-P), or click **+** beside the current preset.
2. Enter a unique name. Tick **Include resolution** for an exact output size. Leave it off to keep each scene’s own width and height. Choose **Save Preset**.
3. Open another scene and choose the saved name in **Render**. Check the settings and render. **Command-Z** reverses the application in one step.

> Presets keep render settings. The camera, materials, animation and lights belong to the scene. Display zoom, window layout and temporary Explore moves stay out of the preset.

## Share and restore settings
<!-- library | Rendering | Presets | The preset library separates built-in settings from presets saved on this Mac. -->

Use the library to compare settings or move a rendering recipe to another Mac.

1. Open **Render > Manage Render Presets**. Select a name to inspect the engine, seed, filter, adaptive settings and output. The checkmark identifies a match for the current job.
2. Select a personal preset and use **Export** to save a .motepreset file. On the other Mac choose **Import**, review the summary and choose **Apply Preset**.
3. Use **Replace** to update a saved preset with current settings. **Reset Render Settings** returns to the original job settings and dimensions for this scene.

> If a name is already in use, choose a different name or deliberately replace that personal preset. An imported file may require features missing from your build.

## Work with strands and hair
<!-- hair | Scene | Tresses | Tresses shows three different hair materials under the same lights. -->

Compare a material change on the same geometry and camera.

1. Open **Tresses** and choose **Amber** under Materials. Set Melanin to **2**, press Return, then render. Compare with the starting value of 0.7.
2. On an imported linear strand object, select **Apply Hair** under Strands. This changes how the existing strands scatter light. It preserves their number, thickness and silhouette.
3. To restore the previous material, choose **Undo Apply Hair**. If you are orbiting in Explore, use **Undo Hair** in the inspector’s Scene row. The angle stays fixed.

> A thick test strand stays thick. To change its diameter, select the object and adjust Strand width scale. This affects all instances of that strand group.

## Review edits from a new angle
<!-- scene-history | Camera | FreeHair | The view buttons sit above Last render. Undo Hair sits in the Scene row at the bottom. -->

Check a material in silhouette or against the light without changing your shot.

1. Apply Hair to a strand group, let the render finish, then choose **Explore** and orbit. The **Last render** thumbnail stays at the original angle.
2. Press **Command-2** if the inspector is hidden. Click **Undo Hair** in its Scene row. Compare the earlier material at the same angle. Choose **Redo Hair** to put it back.
3. Use **Undo Orbit** at the top to step back through camera moves. **Return** leaves Explore. If Live updates is off, choose **Render** to refresh the main image after a material change.

> View changes disappear on Return. Scene edits survive. Use the scene Undo action before leaving if you only wanted to compare a change.

## Render an animation
<!-- animation | Motion | Motion | Motion shows the timeline beneath the viewer and the active frame. -->

Check a few frames before committing a long sequence.

1. Open **Motion**. Step or scrub the timeline. Try frame 25 and compare it with the first frame. Animated tracks take precedence over the edited base values.
2. To test motion blur, enable **Shutter** and use fixed sampling. Compare the same frame with the shutter off. Check that the sample budget is large enough for the requested time slices.
3. Choose **Render Range**. Start and end are inclusive. A step of 2 renders every other frame. Choose a destination for the new sequence folder.

> Pause finishes the current frame. To resume, choose the sequence folder itself and keep the scene, endpoints and settings unchanged. Completed frames remain available after cancellation.

## Compare and export
<!-- export | Output | Compare | Drag the split on two same-size beauty renders to compare them. -->

Separate display changes from the pixels you save.

1. Render twice at the same dimensions, select **Beauty** and use the split comparison. Drag the divider. Use **Command-9** for actual pixels and **Command-0** to fit.
2. Choose **Export**. PNG is the display preview. OpenEXR, when available, preserves linear RGB as half floats. A raw RGBA file stores linear 32-bit floats. Viewer exposure and the split stay out of these files.
3. Use **Render Set** to keep the completed image, its render preset and selected passes together. Include the scene only if you want an editable copy in the folder.

> Export uses the last completed frame and its job settings. If a new setting seems missing, render to completion before exporting again.

## Diagnose a render
<!-- diagnostics | Output | Timings | Click the elapsed time to inspect the completed render’s timings. -->

When comparing performance, keep the scene, device, resolution and render settings fixed.

1. Click the elapsed time in the status bar. Compare the **first preview** with the total elapsed time. GPU time covers device work and can be shorter than the time you waited.
2. Repeat the render. A warm run may reuse pipelines or geometry. Keep the first and repeat timings separate. For memory pressure, reduce resolution or remove unneeded passes.
3. If an output option is unavailable, check the build. The portable app omits OpenEXR, direct USD loading and layered OpenPBR. Try PNG or a native scene first.

> For a reproducible report, include the build, Mac model, scene, settings, expected result and actual result. A screenshot of the relevant controls helps.

## Reuse a preset in automation
<!-- automation | Pipeline | Plume | Plume is an original Mote scene that can be rendered in the app or from a saved snapshot. -->

A .motepreset file works in the app, the command-line renderer and the MCP server. These commands assume a source build and the project directory.

1. Export a preset to **build/review.motepreset**. Check the file with **build/mote-render preset-check build/review.motepreset**. Use the same renderer features on both machines.
2. Render with **build/mote-render render fixtures/studio.mote --preset build/review.motepreset --output build/proof**. Use a new output folder. Explicit command-line settings override preset values.
3. Start **python3 tools/mote_mcp.py --scene fixtures/studio.mote --preset build/review.motepreset**. In your MCP client, list presets with **mote_preset** and submit the scene and preset labels with **mote_render**.

> MCP runs its own authorised scene catalogue. Changes in the app are available to automation after you export the updated files and register them with the server.
