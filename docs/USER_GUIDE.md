# Mote User Guide

2 January 2027 | Preview 67 | Moving water

## Render your first image
<!-- first-render | Start | Sunbreak | Sunbreak opens in the main view. Choose another scene below the image. -->

Follow the morning light through the trees, look for reflections on a mountain lake or scrub through a cloud of 40,000 moving particles.

1. Open **Mote**. **Sunbreak** starts rendering automatically. To build from source on an Apple silicon Mac with Xcode, run **make -j4 app** in the project folder, then **open build/Mote.app**.
2. Try **Alpenglow** for water or **Drift** for particles. Open **Studies** for Studio, Atelier and the other small scenes. Press **Command-R** to render or **Escape** to stop.
3. Choose **Export** and save a PNG. If you start a second render, Export still refers to the last completed image until the replacement finishes.

> In Sunbreak, select Fog and switch to Off to see which shadows come from the trees. Press Command-Z to restore the mist. Command-3 toggles the examples.

## Arrange your workspace
<!-- workspace | Start | Compact | Sunbreak in a small window. The outline and inspector can take turns beside the image. -->

Drag any edge or corner to resize Mote. Changing the window size leaves your render resolution alone.

1. Choose **Window > Window Size** for **Compact**, **Standard** or **Large**. Mote remembers your window between launches.
2. Press **Command-1** for the outline and **Command-2** for the inspector. Below 1,060 points wide, they share the space. Press **Command-3** to hide the examples.
3. Use **File > Open Recent** to reopen a file. **Clear Menu** clears the history, including the list under the scene title. Your files stay on disk.

> Click the question mark beside an inspector section for online help. **Help > Mote User Guide** opens the bundled PDF in a packaged build.

## Open a scene or model
<!-- import | Start | NativeFBX | Arcade.fbx in Native FBX. Hiding a box around the camera lets daylight reach the arches. -->

Choose **File > Open Scene** (Command-O) or drop a trusted file onto the image. A saved **.mote** copy opens without Blender.

1. Mote opens **FBX** directly, along with static 3DS, OBJ with MTL, glTF and GLB. Keep relative textures beside the model. Check the camera and map warnings.
2. For a dark FBX exterior, try **Lighting → Daylight**. If a volume became a solid box, set **Camera box → Hide**. Keep it for real walls. Click **Import Scene**.
3. Open PLY, STL, VDB and supported ABC files directly. For USD, USDA, USDC or USDZ, choose **Open with OpenUSD**. Only BLEND requires Blender for **Load Preview**.

> **Unknown field far_clip** after a double-click can mean Finder opened an older copy. Check **About Mote** in the Mote menu. Open the latest app and use **Command-O**. Keep the camera settings intact.

## Frame a shot in Explore
<!-- explore | Camera | LakeExplore | Alpenglow in Explore. Undo Orbit is in the toolbar when the inspector is hidden. -->

Open **Alpenglow**. Try a new angle on the lake while keeping the last completed camera render available.

1. Press **Command-4**. Choose **Orbit**, **Pan** or **Dolly**, then drag the image. Pinch to dolly. Select an object and press **F** to frame it.
2. Release the drag. **Command-Z** undoes one whole move. **Shift-Command-Z** redoes it. The buttons sit at the top of the inspector or in the toolbar. Explore remembers up to 32 moves.
3. **Reset view** goes back to the render camera while you keep exploring. **Use View** commits the chosen angle as one scene edit. **Return** or Escape leaves without changing the camera.

> Before you move, Undo applies to the scene. After a move, use the inspector’s Scene row for material edits. This keeps the current viewing angle.

## Select and light objects
<!-- selection | Scene | LakeSelection | The Mainsail in Alpenglow is selected. Its material assignment appears in the inspector. -->

In **Alpenglow**, choose **Mainsail** in the outline or click the red sail in a completed frame with geometry passes enabled.

1. In **Render**, enable geometry passes and render again if clicking does nothing. Small objects near an edge may be easier to pick in the outline.
2. Under **Selection**, inspect the material assignment before editing it. A shared material changes every object that uses it. Use **Command-Z** to undo a scene edit outside Explore.
3. Choose a light in the outline. Change its position or output and render again. Enable **Live updates** to restart automatically after a short pause between edits.

> Save Scene As writes a .mote copy with the camera, resolution, lights and materials. Save render settings in a separate preset so you can reuse them on other scenes.

## Organise a scene
<!-- organise | Scene | Organise | Previewing a name change for trees in Sunbreak. The selected rows determine which names change. -->

Press **Command-F** to filter the outline by name, group or type. Use the arrows to sort. The original scene order and animation IDs stay intact.

1. Press **Option-Command-F** for **Find and Replace**. In Sunbreak, find **Cedar** and replace it with **Pine**. Check the preview, then use **Select Matches** or Command-click individual rows.
2. Click **Apply**. To group items, open **Edit > Organise Scene**, filter for Pine and select the matches. Enter **Forest/North** and apply. Expand both folders in Objects.
3. The Action menu can hide objects, scale light power or adjust plain material colours. **Command-Z** undoes the whole batch. Use **File > Save Scene As** to keep the changes.

> Right-click a single item to rename it. Animated channels can override base values. Use Preview 44 or newer for .mote files with custom names and groups.

## Soften reflections on glass
<!-- rough-glass | Materials | LakeGlass | The Alpenglow lake with Roughness α at 0.2 and Scattering set to Multiple. -->

On rough glass or water, light can bounce between tiny facets before leaving the surface. This changes both the brightness and the shape of a reflection.

1. Open **Alpenglow**. Under **Materials**, select **Dielectric 1**, the lake surface. Turn on **Rough surface**. Leave **Roughness α** at 0.2 and render.
2. Switch **Scattering** from **Single** to **Multiple**. Press **Command-R**. Compare the red sail and the streaks of light on the water. Multiple can take longer.
3. Try widths from 0.02 to 1. A roughness texture overrides the field. Turn **Rough surface** off for a polished finish. **File > Save Scene As** keeps the material settings.

> Single and Multiple assume air outside rough glass. Turn fog off. With MCP, set **/materials/0/alpha** to 0.2 and **/materials/0/glass_scattering** to **multiple**.

## Render glass inside glass
<!-- nested-glass | Materials | Stillwater | Stillwater with Lagoon selected. The inspector shows the refractive index on each side of the boundary. -->

The index of refraction (IOR) controls how much light bends. Absorption colours light as it travels inside a material.

1. Open **Stillwater**. After the render, select **Lagoon** under Objects. Look for **Outside** Crystal 1.520 and **Inside** Lagoon 1.330.
2. Set **Index of refraction** to 1.52 and press **Command-R**. That boundary stops bending light. The tint remains. Press **Command-Z** to undo.
3. Select **Render camera** to check **Eye medium**. For a sphere study, open **Tidepool** and change Amber from 1.24 to 1.52.

> Leave gaps between surfaces. Use up to eight spheres or closed convex solids with flat faces (128 glass triangles total). Keep glass smooth when using fog.

## Frost a surface inside glass
<!-- nested-rough | Materials | FrostedLagoon | Stillwater with Lagoon at Roughness α 0.2 and Scattering set to Nested. -->

In **Stillwater**, the liquid inside the crystal and the drop on the right share one material. The same finish looks different where liquid meets crystal and where it meets air.

1. Open **Stillwater**. Under **Materials**, select **Lagoon**. Turn on **Rough surface** and leave **Roughness α** at 0.2.
2. Choose **Nested** under **Scattering**. Press **Command-R**. Compare the edges of the bubbles inside the crystal with the one in the drop.
3. Set **Index of refraction** to 1.52 and render again. The liquid now matches the crystal. Their boundary stops bending and scattering light. The tint remains and the drop still looks frosted.

> Turn fog off. Use closed, separated solids. Choose Nested for each rough glass material and leave textures off those surfaces. In MCP, set **/materials/1/alpha** to 0.2 and **/materials/1/glass_scattering** to **nested** together.

## Fill an open glass vessel
<!-- vessel | Materials | Waterline | Sounding at 44% fill. The measuring marks sit outside the tank. The brass rods behind it bend at the waterline. -->

Change the liquid level without moving the glass. The liquid meets the walls directly, so light passes from glass into liquid in a single step.

1. Open **Sounding** in Studies. Select **Tank** under Objects. In **Open vessel**, change **Fill** from 62% to 44% and press **Command-R**.
2. Follow a brass rod across the waterline. Use the arrow beside **Liquid** to edit the liquid’s index of refraction or absorption. The wall has its own material.
3. Select **Tank** again. Adjust the outside dimensions, **Wall** and **Base** in metres. Fill measures the available height above the inside floor. Press **Command-Z** to undo an edit.

> Use one static vessel with polished materials and local lights. Save as a Mote scene to keep the shared wall. In MCP set **/meshes/0/vessel/fill** to **0.44** in Sounding. The supported range is 0.01 to 0.99.

## Shape light with local fog
<!-- local-fog | Lighting | ForestFog | Sunbreak uses local mist to separate the distant trees from the ferns along the path. -->

Low sunlight passes between the trunks in **Sunbreak**. A box of local fog makes the shafts of light visible.

1. Open **Sunbreak**. Select **Fog** below Render camera. Set **Extinction** from 0.033 to 0 and press **Command-R**. Undo and render again to restore the shafts.
2. Change **Albedo** to 0 for absorption alone. With albedo above 0, positive **Anisotropy** favours forward scattering. Negative values favour backscatter.
3. In another scene, choose **Fog** then **Local**. Move the **Centre** and set the full **Size** in metres. Save a scene copy to keep these settings.

> Use Local for sunlight, coloured fog and smoke grids. Use more samples to reduce grain in the shafts.

## Shape mist with a wedge
<!-- fog-boundary | Lighting | ForestWedge | In Sunbreak, the mirrored wedge puts the deepest mist to the right of the path. -->

Keep a foreground clear or slope the top of the mist across a hillside. A boundary shapes the air without putting a visible surface in the scene.

1. In **Sunbreak**, select **Fog** and open **Boundary**. Choose **Wedge** under **Shape**. Press **Command-R** to render.
2. Set **Mirror** to **X** and render again. The high end changes sides. Try **Pyramid** for mist that narrows towards the top. Change **Orientation** to turn the whole volume.
3. Adjust **Centre** and **Size** under **Fog box**. Save a scene copy. **Command-Z** restores the previous edit. Choose **Box** to return to the full volume.

> Shapes need Uniform density. Save a copy before replacing a grid or custom mesh. An AI agent can supply a closed convex mesh of up to 64 triangles in /medium/boundary.

## Split fog into two regions
<!-- fog-pair | Lighting | ForestPair | Sunbreak has a box of mist and a wedge. The Fog controls now edit the box. -->

Keep a clear strip between two banks of mist. Give each bank its own shape, tint and scattering.

1. Open **Sunbreak** and select **Fog**. Under **Fog regions**, click **Split Fog**. Each half takes 45% of the original depth. The middle 10% stays clear.
2. Choose **Wedge** under **Boundary**. Render with **Command-R**. Click **Swap regions** to edit the other bank. Swapping leaves the rendered image unchanged.
3. Adjust **Extinction** or **Fog colour** and render again. Keep a gap with **Overlap** set to **Separate**. **Remove second** keeps the bank you’re editing. **Command-Z** restores both.

> Start with uniform local fog without heat or animation. For an agent, ask it to inspect /medium/second, reduce its extinction by half and render the new revision with the same seed.

## Mix overlapping fog
<!-- fog-overlap | Lighting | ForestOverlap | In Sunbreak the box and wedge share a centre. Add lets both scatter the sunlight. -->

Let a second bank thicken the mist or use it to cut a clear path through the first.

1. In **Sunbreak → Fog**, click **Split Fog**. Set **Boundary** to **Wedge**, then **Swap regions** to edit the box.
2. Set **Overlap** to **Add** and click **Match centres**. Press **Command-R**. Both banks absorb, scatter and emit light where they meet. Each keeps its own tint and anisotropy.
3. Choose **First** to keep the box in the shared space or **Second** to keep the wedge. **Swap regions** keeps priority on the same shape. Move them apart before choosing **Separate** again.

> For a clear opening, give one region priority and set its extinction, RGB absorption, scattering and emission to zero. An agent can change /medium/overlap to add, first, second or separate.

## Layer fog over wisps
<!-- fog-grid-pair | Lighting | ForestLayer | A uniform bank softens the gaps between the ribbons of mist in Sunbreak at 128 samples per pixel. -->

Give a forest a thin veil of haze while keeping the denser ribbons of mist visible.

1. In **Sunbreak → Fog**, choose **Wisps** under **Density**. Set **Density scale** to 1.5 and **Storage** to **Sparse**. Press **Command-R** for a comparison image.
2. Under **Fog regions**, click **Add bank**. Render again. **Add** fills the gaps with even mist. Click **Swap regions** to edit the new bank. Lower its **Extinction** for a clearer view.
3. Check **Density grid** to see which region holds the wisps. Give that region priority with **First** or **Second**. Even its empty cells now keep the other bank out. **Command-Z** undoes the change.

> Use one box grid and one uniform region. The grid can carry heat and motion. An agent can inspect /medium/second/density after the swap and adjust its scale.

## Move mist through haze
<!-- fog-layer-motion | Lighting | ForestLayerMotion | At frame 25 the wisps have risen four cells through a steady layer of haze in Sunbreak. -->

Keep the background hazy while ribbons of mist move between the trees.

1. In **Sunbreak → Fog**, click **Drift** under **Density**. Set **Storage** to **Sparse**. Enter **25** in **Playhead** and press Return. Click **Add bank** under **Fog regions** and render.
2. Click **Swap regions** to adjust the steady haze. Swap back to change **Velocity scale** or click **Add heat**. An imported OpenVDB sequence keeps its temperature and velocity keys when you add a bank.
3. To remove the steady haze, put the grid first and click **Remove second**. Mote protects the moving grid if it is second. **Command-Z** restores the pair.

> Try asking an agent to reverse /animation/density/velocity/scale and render both revisions at frame 25. The track follows the grid when you swap regions.

## Combine two fog grids
<!-- fog-two-grids | Lighting | ForestTwoGrids | In Sunbreak, Billows fills gaps between the wisps. Each box keeps its own density and orientation. -->

Layer two kinds of mist without flattening them into one field.

1. In **Sunbreak → Fog**, choose **Wisps**, then **Add bank** and **Swap regions**. Choose **Billows** under **Density**. Press **Command-R** to render both grids.
2. Raise **Density scale** or rotate the first box. Click **Swap regions** to edit the other grid. Swapping preserves the image. Each box has its own **Storage** and **Add heat** controls.
3. **Add** combines both fields. **First** or **Second** gives one box priority, even in empty cells. Use **Command-Z** to undo an edit.

> An agent can edit /medium/second/density/scale independently. Click **Drift** to animate the first grid. Leave the other box still or give it its own wind.

## Animate two fog grids
<!-- fog-pair-motion | Lighting | ForestTwoWinds | At frame 25 in Sunbreak, Wisps rise between the trees while Billows drift down. -->

Give two layers of mist different winds. Both use the same timeline and shutter.

1. In **Sunbreak → Fog**, click **Drift**. Set **Playhead** to **25** and press Return. Click **Add bank**, then **Swap regions**. Choose **Billows** under **Density**.
2. Click **Drift** again. Set **Velocity scale** to **-1** and press Return. Check **Moving mist** reads **Both grids**. Press **Command-R** to render.
3. **Swap regions** to edit the rising wisps. **Edit key** follows the playhead on the new layer, even when both use Wisps. **Clear** stops just that layer. **Command-Z** restores its motion.

> Ask an agent to set /animation/density_pair/second/velocity/scale to 0 and compare frame 25 with the previous revision. The other wind keeps blowing.

## Light glass in global fog
<!-- global-fog | Lighting | Atmosphere | The Atmosphere study uses nested glass, fluted brass caps and five area lights in a continuous mist. -->

Global fog fills the air around the bottles. The glass pushes the mist out. Absorption inside each bottle gives the two colours.

1. Choose **Studies > Atmosphere**, then select **Fog**. Raise **Extinction** from **0.042** to **0.14** per metre and press **Command-R**. The rings fade into the mist.
2. Try **Albedo** at **0.8** to scatter more light. Keep area or point lights close to the subject. Sun and sky light cannot travel through an infinite depth of fog.
3. For a daylight comparison, open **Solstice**. Change **Region** from **Local** to **Global** and render. Press **Command-Z** to restore the local box.

> Use smooth, closed glass with full visibility. Save a copy before switching to Global. The change removes local colour, rotation, density and heat. Animated density locks the region.

## Inspect a render region
<!-- render-region | Rendering | LakeRegion | A 320 × 320 detail sits over the sail in Alpenglow. The two sample counts are independent. -->

Use a small area to check glass edges, hair or grain. **Match Final** uses the current frame settings. **Custom** lets you spend more time on just that area.

1. Render **Alpenglow**, press **Command-5** and drag around the sails and waterline. Press **Command-R**. Drag inside to move the box or pull a corner to resize. Undo reverses a drag.
2. Choose **Custom**, **2×** and **512** samples. Leave **Noise** at zero for a fixed count. Render again or enable **Live updates**. A 160 × 160 box now produces 320 × 320 pixels.
3. In **Context**, click the eye to compare. Switch to **Detail** and choose **Actual Pixels** to inspect. Use **Export Region PNG** to save just the box.

> **Done** returns to the original. **Shift-Command-R** renders the full frame. Higher resolution reveals finer detail. More samples reduce noise.

## Colour the fog
<!-- fog-colour | Lighting | ForestTint | Sunbreak with cool scattering and warm emission. The Fog colour controls use linear red, green and blue values. -->

Choose **Sunbreak** and select **Fog** in the scene list. Keep **Local** and the original grey mist. Each row under **Fog colour** adds a separate effect per metre.

1. Set **Absorption** to 0.022, 0.009, 0.002. Press Return after each value. Press **Command-R**. The mist absorbs more red light than blue.
2. Set **Scattering** to 0.002, 0.005, 0.009. Render again to see cooler shafts. Adjust **Anisotropy** to change their brightness as the view turns towards the light.
3. Set **Emission** to 0.002, 0.0006, 0.0002. Render to see a warm glow even in shadow. Save a scene copy to keep the look.

> Setting **Extinction** to zero removes the grey component. The three RGB rows still work. Choose **Off** to remove all fog. Undo restores the previous values.

## Shape fog density
<!-- density | Lighting | ForestDensity | Billows at a density scale of 1.5 gathers mist into pockets between the trees in Sunbreak. -->

Select **Fog** in **Sunbreak**. Keep the region **Local**. The **Density** profile controls where the mist gathers. Leave the colour rows at zero for this comparison.

1. Choose **Bank** and press **Command-R**. Look near the forest floor. The mist gets thinner as it rises.
2. Switch to **Billows**. Set **Density scale** to 1.5, press Return and render. Use **Command-5** to check a small region at **Match Final**.
3. Choose **Uniform** to clear the profile. Undo to restore it. Save a scene copy to keep the shape and scale.

> Scale multiplies absorption, scattering and emission together. Changing profiles replaces **Custom** cells. See [Choose fog storage](https://moterenderer.com/guide/#sparse-fog) for grid sizes.

## Choose fog storage
<!-- sparse-fog | Lighting | ForestWisps | Ribbons of mist in Sunbreak. The render grid readout shows the storage used for this image. -->

In **Sunbreak**, select **Fog**. Keep the region **Local**. The **Wisps** profile creates three winding ribbons of mist. Use Preview 45 or newer for scenes with Wisps or a storage override.

1. Choose **Wisps** and set **Density scale** to 1.5. Press Return, then **Command-R**. With **Storage** on **Auto**, the completed **Render grid** reads Dense at 1024 KiB.
2. Choose **Sparse** and render again. Expect the same image with a 168 KiB grid. Hover over the size to see how many tiles contain fog.
3. Compare **GPU shading** in Timings. Leave **Auto** selected for most shots. **Dense** can be faster for scattered light and wide camera angles. Save a scene copy to keep your choice.

> Sparse skips empty groups of 4 × 4 × 4 cells. The size covers the render grid alone. Editing still uses the original cells.

## Rotate a fog box
<!-- fog-rotation | Lighting | ForestRotation | A 12-degree turn around Z tilts the ribbons of mist in Sunbreak. The trees and camera stay in place. -->

Use **Fog → Orientation** to follow a hillside or angle a shaft of mist across a window. The box turns around its centre and the density turns with it.

1. Open **Sunbreak** and select **Fog**. Choose **Local** and **Wisps**, set **Density scale** to 1.5 and render. For the grid size shown here, choose **Sparse**.
2. In **Orientation**, set the third field (Z) to **12**. Press Return and **Command-R**. Compare the angle of the mist between the trees.
3. Click **Reset** in Orientation to clear all three angles. **Command-Z** restores the turn. Choose **Save Scene As** to keep a separate copy.

> Enter degrees from -360 to 360. Mote applies X, then Y, then Z around fixed world axes. A positive Z angle turns X towards Y. Open scenes with rotation in Preview 46 or newer.

## Animate fog density
<!-- density-motion | Lighting | ForestMotion | Frame 25 in Sunbreak. The mist is halfway between two Wisps grids, with eight cells of upward offset on the last key. -->

Fade fog in a fixed box. Mote blends density before tracing light, including at the sample times inside an open shutter.

1. Open **Sunbreak**, select **Fog** and click **Animate Wisps** under Density. With a profile already selected, click **Animate density**. A still scene gets keys at frames 1 and 49.
2. Enter **25** in **Playhead**. Press Return. Look for **50%** under **At playhead**. Switch from **Linear** to **Hold** and render to see only the earlier key.
3. Switch back, click **Add key** and set **Weight** to 0.25. Press Return and **Command-R**. **Edit key** selects a key. Set **Offset** in whole cells along the box axes. Save a scene copy.

> Add key copies the preceding key. Clear removes all density keys and keeps the timeline. Use Preview 47 or later. Offsets crop at the edges. They do not simulate wind.

## Move fog with velocity
<!-- fog-velocity | Lighting | ForestWind | Sunbreak at frame 25. The ribbons have risen four cells since frame 1. The camera and trees are stationary. -->

Use **Drift** for a moving bank of mist. One density key supplies the starting shape. Velocity sets its speed and direction in metres per second.

1. Open **Sunbreak** and select **Fog → Density → Drift**. Uniform fog switches to Wisps. Enter **25** in Playhead and press Return. The local Y speed is **0.9375 m/s**.
2. Check **Shift · cells** for 0, 4, 0. Set **Velocity scale** to **−1** to reverse the rise, or **0** to freeze motion from velocity. Press Return and **Command-R**.
3. Change the X, Y and Z speeds to steer the mist. **Left the box** shows how much has escaped. Click **Remove** to keep the key without velocity. **Command-Z** restores the motion.

> Rotation turns the flow with the box. For existing keys choose Add velocity. It matches the first two offsets when they differ. Save a copy for Preview 48 or later.

## Light fog with heat
<!-- thermal | Lighting | ForestHeat | Sunbreak at frame 25. The denser parts of the moving mist glow more brightly. -->

Use **Thermal emission** for glowing gas. With **Blackbody**, temperature in kelvin changes both colour and brightness. Strength adjusts brightness independently.

1. In **Sunbreak** select **Fog → Density → Drift**. Set **Playhead** to 25. Click **Add heat**. A grid starts in **Density** mode. A uniform box uses one temperature.
2. Set **Start · K** to **1200** and **End · K** to **2200**. Press Return. **Start density** and **End density** set where the glow changes. Denser mist keeps the end temperature.
3. Try **Strength** at **0.25**, then **0**. Press **Command-R** to compare. Zero keeps your manual RGB emission. **Remove** clears the heat settings. **Command-Z** restores them.

> Strength refers to 3000 K. The range and swatch show occupied temperatures and the hottest hue. Fixed cell temperatures from a scene stay in place as density moves. Save for Preview 49 or later.

## Design a fire colour ramp
<!-- fire-colour | Lighting | FireColour | Ember with the Lagoon ramp. The blue flame lights the polished copper bowl. -->

Choose **Blackbody** for a physically based glow or map temperature to your own colours. Smoke density and absorption stay the same.

1. Open **Studies → Ember**. Select **Fog**. Under **Thermal emission**, change **Fire colour** to **Lagoon**, **Iris** or **Copper**. Press **Command-R**.
2. Click a dot or choose a **Stop**. Enter kelvin and linear **Red**, **Green** and **Blue** values. Values above 1 add light. **+** splits the widest interval. **−** removes the selected stop.
3. Set **Strength** for brightness. Save a scene copy for Preview 54 or later. Choose **Blackbody** to remove the ramp or **Command-Z** to undo an edit.

> Baked RGB means the source colours have already been mixed. Change Strength or reopen the original temperatures. Ask an agent to try the Iris ramp and compare it with Blackbody at the same seed.

## Emit light without smoke
<!-- independent-light | Lighting | Aurora | Aurora above the lake. Every cell in the box has zero smoke density. -->

Use **Independent** for a glow that stays visible in clear air. Smoke still absorbs light wherever it crosses the view.

1. Open **Studies → Aurora** and select **Fog**. Under **Thermal emission**, check how many cells emit without smoke.
2. Change **Weighting** to **Density** and press **Command-R**. The curtains of light and their reflections disappear. The stars remain.
3. Choose **Independent** and render again. Adjust **Strength** for brightness or edit **Fire colour** to change the palette. Save a copy for Preview 55 or later.

> The source still matters. A density ramp uses smoke to choose the temperature. Uniform heat can light the entire box. Aurora uses a temperature map to draw the curtains.

## Set the camera and render controls
<!-- inspector | Rendering | reference -->

Choose **Render** for image size and sampling. Choose **Camera** for framing and focus. Enter a value and press Return. Each question mark opens the relevant online chapter.

### Engine and resolution
Use **Metal GPU** on a supported Mac. **CPU** provides a reference image. Turn off **Live updates** to make several edits before pressing Command-R. Resolution changes the output pixel count. Lock the aspect ratio to scale both dimensions together. Zoom changes only the display.

### Framing and focus
**Position** moves the eye in scene coordinates. A wider **Horizontal FOV** shows more of the scene. **Shift X** and **Shift Y** move the framing without tilting the camera. To orbit and adopt a new angle, use **Explore** and **Use View**.

A **Pupil radius** of zero gives a pinhole camera. Set **Focus distance** in metres before increasing the radius for depth of field. A larger pupil makes out-of-focus areas softer and may need more samples. The near and far clips cut off primary visibility. Zero disables a plane. A nonzero far clip must be beyond the near clip.

### Light paths
**Max depth** caps the path length. Too small a value can make glass or indirect lighting look dark. **Roulette start** sets when probabilistic termination can begin. **Stable** hit order resolves equal-distance triangles consistently on Metal. Try it for overlapping surfaces or exact replays.

> For repeatable tests, keep the same scene, size, engine, seed and sample settings. Copy those controls from **Help > Copy Render Settings**.

## Balance quality and time
<!-- sampling | Rendering | LakeProgress | The status bar shows samples accumulating on the lake in Alpenglow. -->

Samples per pixel (spp) control how many camera samples contribute to the image. Dark reflections and indirect light often need more samples.

1. Start with **Draft** at 8 spp while composing, then **Balanced** at 128. Choose **Final** at 1,024 spp for a longer check. Compare the same crop at the same resolution.
2. Try **Adaptive** to spend more samples on noisy pixels. A separate pilot estimates the budget. The maximum sample count is a ceiling. Check fine highlights before relying on the result.
3. Keep **Metal** for interactive work. Use **CPU** as a reference. If coincident triangles flicker, try **Stable** hit order on Metal. This can take longer.

> Keep seed and sampler fixed while comparing one setting. Change the seed to see which speckles move. A higher sample count cannot repair an incorrect material assignment.

## Save a render preset
<!-- presets | Rendering | LakeSavePreset | The save sheet summarises the current render job and offers a fixed resolution. -->

Use a named preset for a review pass, a final image or a repeatable test.

1. Set the engine, sampling, light paths, filter and output passes. Outside Explore choose **Render > Save Render Preset** (Shift-Command-P), or click **+** beside the current preset.
2. Enter a unique name. Tick **Include resolution** for an exact output size. Leave it off to keep each scene’s own width and height. Choose **Save Preset**.
3. Open another scene and choose the saved name in **Render**. Check the settings and render. **Command-Z** reverses the application in one step.

> Presets keep render settings. The camera, materials, animation and lights belong to the scene. Display zoom, window layout and temporary Explore moves stay out of the preset.

## Share and restore settings
<!-- library | Rendering | LakePresets | The preset library separates built-in settings from presets saved on this Mac. -->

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
<!-- animation | Motion | Drift | Drift at frame 24. The timeline beneath the viewer controls 40,000 moving particles. -->

Check a few frames before committing a long sequence.

1. Open **Drift**. Drag the slider through frames 1–48 for quick previews without shutter blur. Fast drags can skip frames. Release at frame 24 to render with your settings.
2. To test motion blur, enable **Shutter** and use fixed sampling. Compare the same frame with the shutter off. Check that the sample budget is large enough for the requested time slices.
3. Choose **File → Export → Render Range**. Start and end are inclusive. A step of 2 renders every other frame. Choose a destination for the new sequence folder.

> Pause finishes the current frame. To resume, choose the sequence folder itself and keep the scene, endpoints and settings unchanged. Completed frames remain available after cancellation.

## Animate a lake
<!-- waves | Motion | LakeWaves | Breeze at frame 47. The Waves inspector shows a height scale of 1.5 and reversed travel. -->

In **Breeze**, the boat stays still while eight waves move across the lake. Motion vectors follow the water. The sail’s reflection can move much farther, so judge blur in the rendered frames.

1. Choose **Studies → Breeze** and select **Lake surface** under Objects. Drag the timeline to frame 47. Set **Height scale** to 1.5 and turn on **Reverse**. Press **Command-R**.
2. Set **Loop · frames** to 48 for two loops in the 96-frame shot. Pick a **Component** and change its amplitude in metres. A negative cycle count reverses just that wave. Set height scale to zero for calm water.
3. Compare frames 46 to 48 with **Shutter** off, then on with fixed sampling. Export frames 1 to 96 at 24 fps for four seconds of motion. Save as a Mote scene to keep the wave settings.

> These waves move mesh vertices. Very fine ripples need a dense grid. They do not simulate wakes. With MCP, inspect **/animation/waves**, then set **/animation/waves/scale** and check **wave_stats** with **mote_validate**.

## Manage the render queue
<!-- frame-queue | Motion | RangeQueue | Drift after a pause and restart. Ready includes the frames Mote verified and reused. -->

Render a shot in stages and keep the frames that finished successfully.

1. Open **Drift** and choose **File → Export → Render Range**. Try frames 1 to 37 with a step of 3. **Retries per frame** gives each frame up to three extra attempts. The default is zero.
2. Choose **Render…** and a new folder. **Time left** starts after two new frames. Use **Pause After Frame** to stop safely, then **Continue** to finish. Click the folder name to reveal it in Finder.
3. Turn on **Continue after errors** to skip failed frames. Use **Retry Missing Frames** to fill gaps. Mote stops after 32 failures or a verification error. Keep all saved frame files intact.

> To return later, use **Resume…** in the same build with the original scene, range and settings. Choose the sequence folder containing sequence.json. Use a new folder if you change the shot.

## Review a contact sheet
<!-- contact-sheet | Motion | ContactSheet | Frames 1 to 34 of Drift at a step of 3. Frame 37 appears on the second page. -->

Check motion, lighting and missing frames together without rendering the shot again.

1. Pause a range or wait for it to finish. Choose **Contact Sheet**. Mote checks each saved frame on the page before showing its thumbnail. A gap reads **Not rendered**.
2. Use the arrows to move through pages of up to 12 pictures. Check the frame numbers under the thumbnails. Choose **Save PNG…** to share the current page outside the sequence folder.
3. Choose **Back** to return to the queue. Continue a paused render or retry missing frames. If verification fails, restore the original files or render to a new folder.

> For an AI review, ask your agent to check **mote_status** for the sequence job, then call **mote_contact_sheet** with that job number and page 1. Ask it to list any missing frames.

## Export an image sequence
<!-- image-sequence | Motion | ImageSequence | Drift frames 1, 4 and 37 become Drift.1001.png, Drift.1002.png and Drift.1013.png. -->

Render the open animation straight to numbered images. Mote uses your current resolution, renderer and sample count.

1. Open **Drift** and choose **File → Export → Image Sequence**. Set **First frame** to 1, **Last frame** to 37 and **Step** to 3. You’ll get 13 images.

2. Choose **PNG** for viewing or **TIFF** for 32-bit linear RGB. Enter **Drift.{frame}** with padding 4. Keep **Source frames** or choose **Consecutive** and start at **1001**.

3. Check the names, click **Render & Export** and name a new folder. Click **Reveal** when it finishes. For pause and resume, use **Render Range** instead.

> Already rendered the frames? Choose **From Saved Range** or click **Export Frames** in the queue. Agents can run **mote_sequence**, then **mote_export_sequence** and **mote_export_file**.

## Export a movie
<!-- movie | Motion | Movie | Drift plays 13 images over 37 frames. ProRes 4444 preserves fine colour detail in the particles. -->

Open **Drift** and choose **File → Export → Movie**. Use **From Saved Range** to reuse a completed render.

1. Set frames **1** to **37** and **Step** to **3**. At 24 fps, **Preserve timeline** holds each image until the next for a total of 1.542 s. **Consecutive** shows each once in 0.542 s.

2. Choose **H.264** for a small MP4, **ProRes 422** for editing or **ProRes 4444** for fine colour detail. Movies use the sRGB preview, without sound or transparency.

3. Click **Render & Export** and name a new file. Keep the sheet open to change format or playback rate and **Export** again without rendering.

> For an AI workflow, ask for a **mote_export_movie** plan on a completed job. Check the duration before encoding. Fetch file 0 with **mote_export_file**.

## Compare and export
<!-- export | Output | ForestCompare | The split in Sunbreak compares a bank of mist with a clear view between the trees. -->

Separate display changes from the pixels you save.

1. Render **Sunbreak** with fog, switch **Fog** to **Off** and render again. Select **Beauty** and use the split comparison. Drag the divider. Use **Command-9** for actual pixels and **Command-0** to fit.
2. Choose **Export**. PNG is the display preview. OpenEXR, when available, preserves linear RGB as half floats. A raw RGBA file stores linear 32-bit floats. Viewer exposure and the split stay out of these files.
3. Use **Render Set** to keep the completed image, its render preset and selected passes together. Include the scene only if you want an editable copy in the folder.

> Export uses the last completed frame and its job settings. If a new setting seems missing, render to completion before exporting again.

## Diagnose a render
<!-- diagnostics | Output | Timings | Click the elapsed time to inspect the completed render’s timings. -->

When comparing performance, keep the scene, device, resolution and render settings fixed.

1. Look for **Import time** at the top right of the import window. After rendering, click the elapsed time in the status bar. **Copy** includes import time for imported scenes.
2. Import time covers conversion, separate from rendering. It stays on repeats and clears when you reopen a saved .mote. Compare first preview, total and GPU times separately.
3. A repeat may reuse pipelines or geometry. Record both runs. The portable preview omits OpenEXR and layered OpenPBR. Try PNG or a native scene first.

> For a reproducible report, include the build, Mac model, scene, settings, expected result and actual result. A screenshot of the relevant controls helps.

## Export a USD scene
<!-- usd-export | Output | USDPackage | Print in the USD export sheet. One Scene.usdz file will carry all three PNG maps. -->

Choose **File → Export → USD Scene** in a USD build. The copy includes current edits before rendering. In Explore, choose **Use View** first.

1. Choose **USDZ** for one file, **USDA** for text or **USDC** for binary. The current frame is selected by default. Check the warnings. Fog and hair block export.
2. Opening **Print.mote** keeps its textures intact. USD export asks to round them to 8-bit PNG. Tick **Accept the listed changes for this USD copy** to enable **Export Folder**.
3. Name a new folder. Move **Scene.usdz** alone and reopen it with **Open with OpenUSD**. For USDA or USDC, keep the layer beside its PNGs.

> Keep your .mote master. USDZ allows 511 PNG maps and 128 MiB including the layer. Ask your agent to preflight **mote_export_scene** with **format** set to **usdz**. After export, retrieve file 0 with **mote_export_file**.

## Export an animated USD shot
<!-- animated-usd | Output | USDAnimation | Full shot exports all 49 frames of Motion in one USDC file. The playhead stays at 12.5. -->

Give another artist one scene they can scrub. To save rendered pictures instead, use **Render Range**.

1. Choose **Studies → Motion**. Scrub to a frame and open **File → Export → USD Scene**. Choose **USDA** for text, **USDC** for binary or **USDZ** to pack the shot and its maps together.
2. Switch from **Current frame** to **Full shot**. Look for **Frames 1–49** and **24 fps**. Review any warnings, then choose **Export Folder**. Keep the layer and any maps together.
3. In an animation-aware USD viewer, compare frames 1, 13 and 25. The object turns as the light changes. Reopening in Mote shows the start pose. Edit the original **.mote** to keep the timeline.

> Ask your agent to preflight **mote_export_scene** with **animated** set to true. Omit **time**. Held changes, particle motion and changing aperture radius need another workflow.

## Export GLB or glTF
<!-- gltf-export | Output | GLTFExport | Print has two meshes and three maps. Review the lighting and UV changes before exporting. -->

Choose **File → Export → glTF Scene** to share the current frame. Save a .mote master first if you want to keep editing.

1. Choose **GLB** for one file with embedded maps. Choose **glTF** for editable JSON, a binary buffer and separate PNG maps. Both use metres.
2. Review the warnings. Lights and sky stay in Mote. Only one UV set travels with each mesh. Tick **Accept the listed changes** and choose **Export Folder**. Give it a new name.
3. Share **Scene.glb** alone or keep **Scene.gltf**, **Scene.bin** and all maps together. Reopen the copy with the camera view. Expect different lighting. Mote skips normal maps on import.

> Ask an agent to preflight **mote_export_scene** with **format** set to **glb** or **gltf**. After approval, retrieve every file with **mote_export_file**.

## Export OBJ and MTL
<!-- obj-export | Output | OBJExport | Print exports eight triangles, two materials and a colour map. The original scene stays open. -->

Use **File → Export → OBJ Scene** to move a static mesh into another app. Save a .mote master to keep your camera, lighting and animation.

1. Check the triangle count. Each visible placement becomes a separate object. Mote writes one UV set per mesh. Metal and glass become opaque diffuse colours.
2. Review the changes, tick **Accept the listed changes** and choose **Export Folder**. Pick a new name. Strands and volumes need conversion before export.
3. Move **Scene.obj**, **Scene.mtl** and any PNGs together. Open the OBJ in metres with Y up. If the model looks grey, check the MTL and colour maps are still beside it.

> Ask an agent to preflight **mote_export_scene** with **format** set to **obj**. After approval, retrieve all files with **mote_export_file**.

## Export PLY or STL
<!-- mesh-export | Output | MeshExport | STL uses millimetres and Z up by default. The dimensions show the axes in the exported file. -->

Choose **File → Export → PLY or STL Mesh** for one static mesh. Materials, textures, cameras and lights stay in Mote.

1. Choose **PLY** for indexed triangles, vertex normals and one UV set. Choose **STL** for triangle facets. Check that the mesh is watertight in your slicer before printing.
2. Set **Units** and **Up axis** for the receiving app. Check X × Y × Z. Spiral is 0.12 m tall along Y in the default PLY and 120 mm along Z in the default STL.
3. Review the warnings, accept the changes and choose **Export Folder**. Open **Scene.ply** or **Scene.stl** with the same units and up axis. Changing format resets both settings.

> Ask an agent to preflight **mote_export_scene** with **format**, **units** and **up_axis**. Check **size_xyz** before accepting. Retrieve the file with **mote_export_file**.

## Find the export time
<!-- export-time | Output | LakeExportTime | After the sheet closes, the folder button shows the last successful export time for this scene. -->

Use **File → Export** for images, regions, render sets, frame ranges and 3D files. Look for **Export** beside the folder icon at the bottom of the window.

1. Export a scene, mesh or image. The timer starts after you confirm the destination. Scene export includes writing and reopening the copy for verification.
2. Click the folder button to reveal the result in Finder. Control-click it and choose **Copy Export Time** for the duration alone. Saving a .mote master shows **Save**.
3. With a completed render, click the stopwatch and choose **Copy** to include file and render times. The report leaves out filenames and paths.

> A cancelled or failed export keeps the previous result. A successful save or export replaces it. Opening another scene clears it.

## Get help and send feedback
<!-- support | Start | Support | Review system details, settings and the recent debug log before sharing a report. -->

Use **Help > Support & Diagnostics** to check the information you want to share. Choose **Refresh** for an updated snapshot.

1. Choose **System Info** for the build, Mac and GPU details. **Render Settings** includes current controls and timings for the last completed full image.
2. **Debug Log** shows up to 100 recent workspace events. Copy a report here or directly from **Help**. Mote drops the log when you quit.
3. **Report a Bug** opens a public GitHub form. Describe the steps and attach only what you want to publish. **Send Feedback** opens the public roadmap for ideas and votes.

> Mote sends no report automatically. Remove private details from your description and attachments. For security problems use **Help > Report a Security Issue**.

## Reuse a preset in automation
<!-- automation | Pipeline | DriftRender | Drift at 2048 × 1152, 1,024 spp and seed 42. The preset you supply controls the output settings. -->

A .motepreset file works in the app, CLI and MCP server. From the source tree, run **python3 fixtures/wild.py Drift > build/Drift.mote** after building Mote.

1. Export a preset to **build/review.motepreset**. Check the file with **build/mote-render preset-check build/review.motepreset**. Use the same renderer features on both machines.
2. Render with **build/mote-render render build/Drift.mote --preset build/review.motepreset --output build/proof**. Use a new output folder. Explicit command-line settings override preset values.
3. Start **python3 tools/mote_mcp.py --scene build/Drift.mote --preset build/review.motepreset**. In your MCP client, list presets with **mote_preset** and submit the scene and preset labels with **mote_render**.

> MCP runs its own authorised scene catalogue. Changes in the app are available to automation after you export the updated files and register them with the server.

## Import an OpenVDB cloud
<!-- openvdb | Pipeline | Volume | Nimbus.vdb in the import window. Fit reduces two axes and keeps the cloud’s physical dimensions. -->

Bring one float or double grid into **Fog**. Use trusted .vdb files up to 32 MiB with a zero background and density from 0 to 16. No Blender installation is needed.

1. Open **Nimbus.vdb**. Leave **Density grid** at **density** and click **Load Preview**. For another file, type the exact name or select it from **Grids** after loading.
2. Check **Units** and **Up axis**. **Fit** averages 103 × 58 × 72 cells down to 64 × 58 × 64. **Exact** stops if any axis exceeds 64. Click **Reset** to return to Fit.
3. Choose **Import Scene**, then **Fog**. Change **Density scale** and press **Command-R**. Use **File → Save Scene As** to keep the result without the VDB file.

> Input spans up to 256 cells per axis. Use Fields to add temperature and velocity. For MCP run make openvdb, register --scene Nimbus.vdb and ask for mote_import_vdb with dry_run true.

## Animate an OpenVDB sequence
<!-- vdb-motion | Pipeline | Cinder | Cinder uses a normalized temperature grid and a velocity grid in world units per second. -->

Open **Cinder-01.vdb** and choose **Load Preview**. This example uses five files. Mote keeps the camera and fog box fixed as the smoke moves.

1. In **Fields**, set **Temperature** to **temperature**. Choose **Normalized** for this 0–1 simulation, then set **Strength** to 2. For a Kelvin grid use **Kelvin**. Zero stays dark.
2. In **Motion**, set **Velocity** to **vel**. Leave **Layout** on **Auto** and **Units** on **World / s**. Use **Voxels / s** for speeds in grid coordinates.
3. In **Timing**, click **Add frames…** and select Cinder-02 through 05 together. Check **File order**. Set **Frame spacing** to 4, choose **Import Scene** and scrub frames 1–17.

> Use up to 16 files with matching transforms. Try **Fog → Add bank** after import. For MCP, register the first file with --scene and repeat --vdb-next for the others. Ask mote_import_vdb for temperature_grid, velocity_grid and frame_step.

## Shape fire with a flame mask
<!-- vdb-fields | Pipeline | Beacon | Beacon uses temperature for colour and a separate flame grid to control which parts of the smoke glow. -->

Open **Beacon.mote** for the finished shot. To try the controls, open **Beacon-01.vdb** instead and click **Load Preview**.

1. In **Fields**, set **Flame** to **flame** and **Strength** to 2. Try **Flame K** at 2400 and 4000 to compare a warmer and a cooler glow. Zero mask means dark smoke.
2. Set **Temperature** to **temperature** and **Input** to **Normalized**. This replaces Flame K. Keep the mask or turn it off to compare. By default only smoke emits.
3. In **Motion**, choose **vel**. **Auto** shows **Using face averages** for Beacon. Choose **Faces** or **Cell centres** manually only to correct a wrongly labelled file.

> MCP accepts flame_grid, flame_kelvin and velocity_layout in mote_import_vdb. Use flame_kelvin only without a temperature grid. Reimport to change the mask after saving.

## Import light outside smoke
<!-- vdb-light | Pipeline | Corona | Corona.vdb with a flame mask and 25,537 cells that glow without smoke. -->

Choose **Independent** during import to keep light beyond the smoke. Changing the setting after import cannot bring back discarded cells.

1. Open **Corona.vdb** and click **Load Preview**. In **Grid**, set the camera to **Front**. In **Fields**, choose **temperature** for Temperature and **flame** for Flame.
2. Set **Strength** to 4. Switch **Weighting** from **Density** to **Independent**. Check the light-only count for the first sample, then click **Import Scene**.
3. For **HaloClear.vdb** the density grid is empty. Before loading, type **temperature** and **flame** in Fields. Choose **Independent**, then click **Load Preview**.

> For MCP use weighting independent in mote_import_vdb. Check light_only_cells. If Fit merges different speeds in a glowing cell, remove velocity or supply a smaller grid.

## Open an Alembic cache
<!-- alembic | Pipeline | Flag | Flag.abc at 0.0625 seconds. The middle field beneath the preview shows Height Y at 2.25 metres. -->

Mote reads trusted **Ogawa .abc** polygon caches without Blender. Import a single pose to check a cloth fold or a moving shape.

1. Drop **Flag.abc** onto Mote. Enter **0.0625** in **Seconds** and press Return. Below the preview, **Height Y** should read **2.25 m**. Click **Reset** to return to 2 m.
2. With **Sail.abc**, try **Start**, **Middle** and **End**. Choose **Import Scene** and save a .mote copy. It keeps the pose and fitted camera. For motion, use **Full shot** instead.
3. For an agent, build with **make alembic** and **make build/mote-render**. Register **--scene Sail.abc** on the MCP server. Ask it to call **mote_import_abc** with **seconds** set to 0.25 and render the returned revision.

> Use fixed triangle or convex quad meshes up to 32 MiB. If a file needs another reader, choose **Use Blender instead** and review the separate preview before importing.

## Animate an Alembic cache
<!-- alembic-motion | Motion | SailMotion | Sail at half a second. The playhead starts at frame 13 of 25 at 24 fps. -->

Bring the whole movement into one .mote file. The camera stays fixed as the cloth moves. Mote applies clay shading.

1. Drop **Sail.abc** onto Mote. Set **Import** to **Full shot**, choose **24 fps** and click **Middle**. **Seconds** sets the starting view. It keeps the full range.
2. Choose **Import Scene**. Drag the timeline, then release to render. Use **File → Save Scene As** to keep the shot or **File → Export → Render Range** for images.
3. For MCP, start with **--scene Sail.abc --max-scene-mib 32**. Ask for **mote_import_abc** with mode **animation**, fps **"24"** and seconds **0.5**. Render the new revision.

> Frame 1 is the first sample. A fractional last sample holds to the next frame. Use fixed topology and UVs. Choose **Flat** if normal indices change.

## Open PLY and STL models
<!-- polygon-import | Pipeline | MeshPLY | Spiral.ply with Smooth normals. Width, Height and Depth appear beneath the image, in metres. -->

Open a trusted polygon mesh without Blender. Mote fits the camera to the model, so check its dimensions before you import it.

1. Drop **Spiral.ply** onto the image. PLY starts in metres with Y up. Below the preview, look for **Height Y** between **Width X** and **Depth Z**. This vase is **0.12 m** tall.
2. Try **Spiral.stl**. STL starts in millimetres with Z up. The height should still be 0.12 m. Change **Units** to match your file. If the object lies on its side, change **Up axis**.
3. Compare **Flat** and **Smooth** normals, then choose **Import Scene**. In an agent session, register each file under a different name and use **mote_import_ply** or **mote_import_stl**. Read **dimensions_m** in the report.

> Native import uses neutral shading and studio lights. Point clouds, textures and colour data are outside this workflow. For another conversion, choose **Use Blender instead** and then **Load Preview**.

## Open a large OBJ
<!-- wavefront | Pipeline | Wavefront | Ripple.obj in Native OBJ. The gold bands come from the companion Ripple.mtl file. -->

Mote reads static OBJ meshes directly, including files over 32 MiB. Try the fluted lantern with Blender closed.

1. Keep **Ripple.obj** and **Ripple.mtl** together. Open the OBJ. Look for **Native OBJ**, 655,360 triangles and two materials. Check **Height Y** below the preview. It should read **1.2 m**.
2. If the model looks grey, match the MTL filename to the OBJ’s **mtllib** line. Check the warnings for missing maps or omitted polygons. Choose **Import Scene** and save a **.mote** copy to reopen it without the source files.
3. To try it with an agent, select the OBJ in **Mote Scene**. Ask for **mote_import_obj** with **dry_run** enabled. Check the dimensions and warnings before creating a revision.

> The source limit is 1 GiB. Geometry and memory limits can apply sooner. If the converted scene exceeds 8 MiB, start the MCP server manually with a larger **--max-scene-mib**.

## Open a USDZ package
<!-- usdz | Pipeline | Mosaic | Mosaic.usdz in Mote. The patterned floor uses three maps stored inside the package. -->

A USDZ file can carry a scene and its textures together. Mote opens supported packages with Blender closed.

1. Open **Mosaic.usdz** and choose **Open with OpenUSD**. Look for teal, orange and gold arches. Check the diamond pattern on the floor.
2. Click the timer after rendering to see **Import time**. Save a **.mote** copy in a different folder and reopen it. The snapshot keeps the textures even if you move the package.
3. In **Mote Scene**, select the package and a checkout with the USD reader. Ask your agent to check **mote_info** for **usdz_snapshot** and call **mote_render** for a preview.

> Use trusted, self-contained packages up to 128 MiB with opaque RGB PNG or JPEG maps. If a layer or texture is missing, ask for a new package with all its dependencies inside.

## Inspect a scene from Finder
<!-- finder | Pipeline | Inspect | The same inspector in Mote’s File menu. Mosaic Study renders at 400 × 300 without replacing the open scene. -->

Launch your copy of Mote once. Private previews show the same build number in the Finder action and above the filename in the inspector.

1. Control-click one trusted file in Finder. Choose **Quick Actions → Inspect in Mote** for your build. If missing, enable it in **Customise**.
2. Try **Mosaic Study.mote** or **Spiral.ply**. Click **Render Preview** for an 8 spp Metal image. **Render Again** repeats it. **Stop** cancels the render.
3. Choose **Done** to keep your scene. For **Spiral.ply**, click **Open in Mote** to review scale and axes. Choose **Import Scene** to continue or **Cancel** to keep your work.

> No badge? Use **File → Inspect Scene** in the current app. Preview .mote, PLY and STL up to 8 MiB. Other files show details and an open button.

## Render with Shortcuts
<!-- shortcuts | Automation | reference -->

Turn a saved scene into a PNG without changing the shot you have open. Try a small render first. You can see the image before deciding where to keep it.

### Choose the scene
Open Mote once. In Apple Shortcuts on your Mac, create a shortcut and add **Select File**. Leave multiple selection off. Add **Render Mote Frame** and use the selected file for **Scene**.

Start with **Drift.mote** from the preview folder. For another format, import the model in Mote and choose **File > Save Scene As**. The shortcut reads the saved copy, so save any edits first.

### Set the look and time
Choose **Draft** for an 8-sample preview or select a preset saved with **Render > Save Render Preset**. Include a resolution when you save it to make a smaller image. Otherwise the render uses the scene size.

Expand the action to set **Frame**. Leave it blank for a still or the animation’s saved time. Try **22.5** and **31** on Drift to see the particles move. A frame outside the shot stops the shortcut.

### See or save the result
Add **Quick Look** after the render. Run the shortcut and choose one file. To keep the image, pass the rendered PNG to **Save File** and choose a destination there. Check before replacing an existing file.

The output is an 8-bit sRGB preview. For linear files, extra passes or several frames, use **Start Mote Range**. If a preset is missing, choose another in the action. Mote checks its name again on each run.

> Save a preset at 256 × 144 for quick reviews. Run the shortcut again after changing the preset and check the new image size. A shortcut can take too long with a large scene or a high sample count.

## Automate an animation range
<!-- shortcut-ranges | Automation | reference -->

Render a shot while you work. Shortcuts receives a job as soon as Mote sets up the range. Keep Mote running. A finished shortcut can still have a render in progress.

### Start a small job
In Shortcuts add **Start Mote Range**. Choose **Drift.mote**, frames **1** to **7**, **Draft** and a local destination folder. Expand the action and set **Step** to **2** for frames 1, 3, 5 and 7. Each run creates a new folder named Mote- followed by the job ID.

### Check the result
Pass the job to **Get Mote Render Status**. Set **Wait Up To** to 20 seconds. Check **State**, **Completed**, **Total** and **Error**. Run Status again if needed. In a separate shortcut, pick the same job by scene, range and short ID.

Pass the updated job to **Get Mote Contact Sheet**, then **Quick Look**. Each page shows up to 12 frames. For one finished image use **Get Mote Render Frame** with a frame number. Choose PNG or turn on **Raw RGBA** if the preset saved it. **Reveal Mote Render** selects the output folder in Finder.

### Stop and continue
In **Control Mote Render** choose **Pause After Frame** or **Cancel**. Both keep finished frames. After quitting Mote mid-render, look for **interrupted**. Select **Resume** on the same Mac and build. Mote verifies the range and fills the gaps.

> Keep the output folder intact. Mote saves private copies of the scene and preset until the job completes. If a frame has changed, restore the original or start a fresh job.

## Resume jobs and reuse a workflow
<!-- jobs | Automation | Jobs | Two Drift jobs in Mote with frame counts, a paused range and a completed review. -->

Keep working while Mote renders a shot. Open **Render > Render Jobs** (Shift-Command-J) to manage workflows and ranges started in Shortcuts.

1. Choose **Drift Review**, pick a local folder and click **Start Render** for 48 frames. Optional **Range notifications** report progress and final status.
2. **Pause** or **Pause and Quit** finishes the current frame. **Resume** checks saved frames and fills gaps in this build. **Show in Finder** locates the output.
3. Choose **Save Workflow** or [download Drift Review](https://moterenderer.com/guide/Drift-Review.json). Open a compatible shot and choose **Run Workflow**. In Shortcuts, use **Run Mote Workflow** with the scene, JSON and destination.

> A workflow stores the preset name and range settings. Send custom presets separately. Resume uses the original copy. Keep the job folder intact.

## Set up Siri and Shortcuts
<!-- siri | Automation | Voice | The saved Sunbreak preview and the separate render status switch in Mote. -->

Save one favourite for a quick render, or ask how a render is going. Each action is off until you enable it in Mote. Keep your Mac unlocked.

1. Open **Sunbreak**. Choose **Render > Siri & Shortcuts** (Shift-Command-K). Click **Use Current Scene** to keep a private copy including the current frame. Later edits leave the copy unchanged.
2. In Shortcuts, run **Preview Mote Favourite**. Expect a fresh Draft PNG up to 512 pixels on its longest edge. With Siri enabled in English, try “Preview my favourite in Mote”.
3. Turn on **Allow render status**. Run **Check Mote Progress** or try “Check my render in Mote”. For individual jobs, choose **Get Mote Render Status** in Shortcuts.

> **Remove** deletes the favourite copy. Turn off the status switch separately. The actions can remain visible while disabled. If Siri misses a phrase, try the action in Shortcuts.

## Connect an AI agent
<!-- agent-setup | AI agents | reference -->

Mote can render on behalf of an assistant through the Model Context Protocol (MCP). A local client starts the server over standard input and output (stdio). The server calls the command-line renderer. You can leave the Mote app closed.

### Build once on an Apple silicon Mac

Use a trusted checkout, Xcode with its command line tools and Python 3. Run these commands from the Mote project folder. The example session includes Studio and Tidepool.

```sh
make build/mote-render
build/mote-render info
build/mote-render validate fixtures/tidepool.mote
python3 tools/mcp_config.py json
```

### Connect the client

The last line prints a complete JSON example with absolute paths. It makes no changes. In a client with existing servers, merge only the **mote** entry under **mcpServers**. Keep the command separate from each argument. Save, restart the server and enable its tools in a new conversation.

### Check the connection

Ask the assistant to call **mote_info** and report the registered scenes. Expect **studio** and **tidepool**. Ask it to validate studio and return an 8 spp preview. A server sitting quietly in Terminal is waiting for protocol messages.

> The renderer runs locally. A connected AI provider may receive scene data, file names, tool responses and images. Start with the supplied examples. Review client permissions before sharing private work.

## Install an MCP bundle
<!-- mcp-bundles | AI agents | reference -->

A desktop extension (.mcpb) can fill in the launch command for you. Use one of these two Python launchers in a client that accepts local MCP bundles. Build Mote first. Both launchers run code from the project folder you select.

### Try the examples

[Download Mote Examples](https://raw.githubusercontent.com/lucasjbyoung/MoteRenderer/main/mcp/Mote-Examples.mcpb) to register **studio** and **tidepool**. The first is a fast light check. The second demonstrates nested glass and changes to the index of refraction.

### Share one scene

[Download Mote Scene](https://raw.githubusercontent.com/lucasjbyoung/MoteRenderer/main/mcp/Mote-Scene.mcpb) for one trusted **.mote**, **.fbx**, **.glb**, **.gltf**, **.obj**, **.ply**, **.stl**, **.vdb**, **.abc**, **.usd**, **.usda**, **.usdc** or **.usdz** file. Run **make openvdb** for VDB, **make alembic** for ABC or **make build/mote-render-usd** for USD. For light without smoke, enter a VDB temperature grid in kelvin or a flame mask grid. Otherwise leave both blank. Reconnect after changes. Launch manually above 8 MiB.

### Install in Claude Desktop

Open **Settings → Extensions**. Drag the downloaded file into Settings, review the launcher and confirm installation if your policy allows local extensions. Choose the Mote source folder containing **tools** and **build**, then select a scene if prompted. Enable the extension and call **mote_info**.

The bundles use /usr/bin/python3 from the Mac developer tools. They contain the launch script, an Apache licence and the manifest. You can inspect all three before installing.

```sh
unzip -l mcp/Mote-Examples.mcpb
unzip -p mcp/Mote-Scene.mcpb manifest.json
```

> These are unsigned source launchers. If a client or administrator blocks installation, follow the approved manual configuration workflow. [Claude extension instructions](https://www.anthropic.com/engineering/desktop-extensions) · [MCPB specification](https://github.com/modelcontextprotocol/mcpb/blob/main/MANIFEST.md)

## Ask for a useful render
<!-- agent-prompts | AI agents | reference -->

Clients that expose MCP prompts can discover these four templates with **prompts/list**. Pick a prompt and enter the registered scene name. You can also paste the requests below into a chat with Mote enabled.

### first-light  /  studio

Call mote_info and validate studio. Render a 320 × 240 Metal frame at 32 spp with seed 42. Wait for completion. Show the PNG and tell me the actual resolution, sample count and GPU time.

### glass-study  /  tidepool

Inspect the Amber material at /materials/1/ior. Keep the original at 1.24. Create a revision at 1.52. Render both at 128 spp using seed 42 and format all. Show both PNGs. Compare the raw RGB results and explain the change.

### compare-samples  /  tidepool

Render the same camera at 16 and 128 spp. Use identical dimensions, backend and seed. Use format all and wait for each job. Run mote_compare with the second image as a noisy reference. Report the error and elapsed time.

### preset-review  /  studio

Show the available presets. Validate studio with Balanced. Tell me which settings the preset changes and which dimensions come from the scene. Leave all presets untouched.

> Selecting a prompt returns text. The agent still needs to call the tools. Keep the original revision number and both job numbers for comparisons. [MCP prompt protocol](https://modelcontextprotocol.io/specification/2025-11-25/server/prompts)

## Codex and ChatGPT
<!-- codex | AI clients | reference -->

Choose a surface that can run commands on the Mac holding the project. A remote connector that asks for a URL cannot launch a local Python file.

### Codex CLI and IDE

Run the first command from the Mote folder. Review and run the **codex mcp add** line it prints. Use the second command to confirm registration. Open the MCP panel or use **/mcp** in a new Codex session to inspect the enabled tools.

```sh
python3 tools/mcp_config.py codex
codex mcp get mote
```

Alternatively, print the configuration below and merge its **[mcp_servers.mote]** section into the appropriate config.toml. Use one registration method per host.

```sh
python3 tools/mcp_config.py toml
```

### ChatGPT desktop with a local Codex host

In builds with **Settings → MCP servers**, check whether the shared Codex configuration already lists Mote. Otherwise add a stdio server called mote. Copy the command and arguments printed by **python3 tools/mcp_config.py json**. Ask for mote_info before rendering.

### ChatGPT web and remote apps

The standard web connector expects a remote server. Mote currently provides local stdio only. Use a supported local host for this workflow. A localhost address or a path to the Python file is not a connector URL.

> [OpenAI local host setup](https://developers.openai.com/codex/mcp) · [ChatGPT remote connector requirements](https://help.openai.com/en/articles/12584461-developer-mode-and-full-mcp-connectors-in-chatgpt-beta)

## Claude Desktop and Code
<!-- claude | AI clients | reference -->

Choose an extension or a manual local server. Avoid running both for the same scene catalogue.

### Claude Desktop

Use the [MCP bundles](https://moterenderer.com/guide/#mcp-bundles) for guided setup. For manual configuration, open the developer settings and choose the configuration editor. Merge the generated entry into **claude_desktop_config.json**, save and fully quit and reopen Claude.

```sh
python3 tools/mcp_config.py json
```

### Claude Code

Generate a registration command from Mote. Review it, switch to the working project and run the printed line there. The **local** scope keeps this registration in that project for the current user.

```sh
python3 tools/mcp_config.py claude-code
claude mcp get mote
```

Start Claude Code in that project. Check **/mcp** and approve the trusted local server. Ask for **first-light** on studio or paste the prompt from the guide. If the source folder moves, replace the absolute paths and restart.

### Share a different file

The following prints a configuration for one scene. Choose a trusted .mote, .fbx, .obj, .ply, .stl, .vdb, .abc, .usd, .usda, .usdc or .usdz file. Repeat **--scene** for additional files with distinct stems.

```sh
python3 tools/mcp_config.py json --scene fixtures/tidepool.mote
```

> [Claude Desktop setup](https://modelcontextprotocol.io/quickstart/user) · [Claude Code stdio and scopes](https://code.claude.com/docs/en/mcp)

## GitHub Copilot and VS Code
<!-- copilot | AI clients | reference -->

Check which configuration your installed Copilot client uses. Both workflows below start the server on the machine running the agent.

### Copilot CLI

Generate and review the command, then run the printed **copilot mcp add** line. Open Copilot in a new session and inspect **/mcp**. Allow the Mote tools you want to use.

```sh
python3 tools/mcp_config.py copilot
```

### VS Code with the Copilot harness

Use the MCP configuration picker to open the Copilot user configuration, normally **~/.copilot/mcp-config.json**. Merge the generated **mcpServers** entry. Check that the Mote server starts and its tools are selected in chat.

```sh
python3 tools/mcp_config.py json
```

### VS Code with the older Local harness

When the editor opens **.vscode/mcp.json** with a top-level **servers** key instead, use this output. Run **MCP: List Servers**, select Mote and start it. Check the server log if no tools appear.

```sh
python3 tools/mcp_config.py vscode-local
```

> In a remote workspace, check which computer runs the server. A Linux container cannot launch this Apple silicon renderer. [VS Code configuration](https://code.visualstudio.com/docs/agents/reference/mcp-configuration) · [Copilot CLI](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-mcp-servers)

## Cursor, Windsurf and Zed
<!-- editors | AI clients | reference -->

Keep the generated configuration private to this machine. Absolute paths are specific to the Mac where you built Mote.

### Cursor

Choose the local MCP server settings or open **.cursor/mcp.json** in a trusted project. Merge the **mote** entry from the following JSON into **mcpServers**. Reload the MCP server and confirm that the agent can list mote_info.

```sh
python3 tools/mcp_config.py json
```

### Windsurf and Devin Local

In Windsurf builds with Cascade, open the MCP configuration editor from the tools panel. In builds using Devin Local, open the local MCP configuration under **~/.config/devin/mcp_config.json**. Where the file uses **mcpServers**, merge the same JSON entry, save and refresh. Check the tools list in a new chat.

### Zed

Open your user settings JSON. Zed names the top-level collection **context_servers**. Merge this version and check the server indicator in the Agent panel. Ask Zed Agent to list the available Mote scenes.

```sh
python3 tools/mcp_config.py zed
```

> [Cursor setup](https://cursor.com/docs/context/mcp) · [Windsurf and Devin configuration](https://docs.windsurf.com/windsurf/cascade/mcp) · [Zed Agent](https://zed.dev/docs/ai/mcp)

## Gemini CLI and Antigravity
<!-- gemini | AI clients | reference -->

Use a local session on the Mac where you built Mote. Server paths in a cloud session or a different development machine point to that other environment.

### Gemini CLI

Generate a JSON entry. Open **~/.gemini/settings.json**, preserve the existing settings and merge the **mote** server into **mcpServers**. Restart Gemini CLI. Use the second command to check discovery.

```sh
python3 tools/mcp_config.py json
gemini mcp list
```

### Google Antigravity

Open the MCP server settings for the app or IDE you are using. Choose the raw **mcp_config.json** editor, add the same server entry and refresh. If your layout hides MCP tools, switch to a layout that shows installed MCP servers. Confirm the server is enabled for this agent.

### Run an edit without changing the original

Ask the agent to **inspect /materials/1/ior on tidepool**. Expect 1.24. Ask it to create a new revision with the value 1.52, then inspect the same field on both revisions. Revision zero must still show 1.24.

> Keep tool approvals on while trying a new configuration. [Gemini CLI MCP guide](https://geminicli.com/docs/tools/mcp-server/) · [Antigravity MCP configuration](https://antigravity.google/docs/mcp)

## Other local AI clients
<!-- other-clients | AI clients | reference -->

Use the same launch details in clients that support local stdio servers. Check whether your particular client, model and account enable tool use.

```sh
python3 tools/mcp_config.py json
```

### JetBrains AI Assistant

Open **Settings → Tools → AI Assistant → Model Context Protocol**. Add a local server, paste the JSON and apply the change. Select the server and check its tools. [JetBrains setup](https://www.jetbrains.com/help/ai-assistant/mcp.html)

### Cline and Roo Code

In the extension’s MCP panel, choose the server configuration editor. Merge the **mote** entry into **mcpServers**. Save and restart the server. Use the extension’s own settings file, separate from the Copilot configuration. [Cline](https://docs.cline.bot/mcp/configuring-mcp-servers) · [Roo Code](https://docs.roocode.com/features/mcp/using-mcp-in-roo)

### LM Studio

Open **Program → Install → Edit mcp.json**. Merge the generated entry and select a model with tool support. Start with mote_info and a small render. A text-only model may need a vision-capable client to discuss the image. [LM Studio](https://lmstudio.ai/docs/app/mcp)

### URL-only clients

If the client asks only for a remote MCP URL, this local server cannot connect directly. That includes the documented Perplexity Mac connector.

> Do not expose the renderer over an unauthenticated public endpoint. [Perplexity requirements](https://www.perplexity.ai/help-center/en/articles/11502712-local-and-remote-mcps-for-perplexity)

## Troubleshoot an agent session
<!-- mcp-checks | AI agents | reference -->

The scene list is set at launch. A client restart discards temporary revisions and render jobs. Download outputs before disconnecting.

### The server will not start

Check the generated paths and rebuild after moving the checkout. Run this smoke test from the repository root. It extracts both bundles in temporary folders, starts each server, retrieves prompts and renders a small PNG.

```sh
make build/mote-render
python3 tests/agent_setup.py
```

If the tests pass, compare the client log to the generated command. Leave Python and the arguments in separate fields. Look for stale project paths, denied local execution or a protocol version mismatch.

### A scene or tool is missing

Ask for **mote_info**. With no scene arguments the script opens only studio. Both sample scenes are registered by the configuration helper. Model imports, MaterialX and finishing tools depend on the build and launch options. Restart after changing them.

### A preview fails

The default limit is 1,048,576 pixels. Request both width and height, such as 320 × 240. For comparison use **format all**, run one job at a time and poll **mote_status**. Ask for **mote_output** with the completed job number and format png.

> A preset store is optional. Grant access only to a dedicated directory if you want durable writes. For large scenes and optional imports see the [MCP reference](https://github.com/lucasjbyoung/MoteRenderer/blob/main/docs/INTERFACES.md#mcp).

## Use Mote in Blender
<!-- blender | 3D software | reference -->

Mote has a local render engine adapter tested with Blender 5.3.1 on Apple silicon. A session started this way does not permanently install the adapter.

### Start an isolated session

From the Mote project folder, run the following commands. Adjust the Blender application path if needed. Open a trusted .blend in the new window.

```sh
make build/mote-render
B=/Applications/Blender.app/Contents/MacOS/Blender
"$B" --factory-startup --offline-mode --disable-autoexec \
  --python blender/mote_engine.py
```

### Render a test frame

Choose **Mote** under Render Properties. Start with a camera, a rectangular area light and a simple Principled material. Switch a 3D view to Rendered, then render a frame with F12. Check framing, materials and lights against the viewport before starting a sequence.

### Work in the Mac app or with an agent

Drop a .blend onto Mote and choose **Load Preview**. Inspect the camera, scale, shading and lights. Choose **Import Scene**. To let an agent inspect a saved Blender pose, add the following two arguments to a manual server launch.

```text
--blender-scene "/path/to/scene.blend"
```

Ask the agent to call **mote_import_scene** with **dry_run** enabled and summarise **report.blender_output**. It can check the saved range, rate, size, format and colour settings. The destination stays private.

> Import captures one pose. Render animated host frames in Blender. Scene conversion has limits on node graphs, geometry and lighting. [Blender adapter and tests](https://github.com/lucasjbyoung/MoteRenderer/blob/main/docs/INTERFACES.md#blender)

## Render animation in Blender
<!-- blender-animation | 3D software | BlenderOutput | Meridian in Blender. Mote previews the first and last filenames under Frame Range. Blender writes the files. -->

Build Mote and run **python3 bench/blender_output.py**. Double-click **Open Meridian Output.command** in the printed folder to load the animated clock.

1. In **Output Properties**, set **Frame Start** to 1, **End** to 37 and **Step** to 3. Check for 13 frames at 24 fps and a size of 640 × 384.
2. Under **Output**, choose **Image** and **PNG**. The example uses **//Frames/Meridian-####**. Blender creates the Frames folder beside the saved project and pads each number to four digits.
3. Click **Render Animation** under Frame Range. Look for Meridian-0001.png, Meridian-0004.png and so on through Meridian-0037.png. For extra passes, enable them in **Mote Metal** and choose **Multi-Layer Image** and 32-bit OpenEXR in a new folder.

> Leave Overwrite off to skip existing images after a stop. Check for empty or damaged files before restarting. For video, Blender plays each rendered frame once. Use Step 1 to keep the full running time.

## Bring a shot from Maya
<!-- maya | 3D software | reference -->

Use file exchange for now. A native Maya plug-in, interactive Maya render view and Maya batch rendering are still unverified.

### Prepare a small export

In Maya, enable the USD exporter available for your installation. Frame a simple mesh, choose a frame and use **File → Export Selection** or export the scene as USD. Include the camera if you want to preserve framing. Keep referenced layers and textures together.

### Choose the reader

Open the .usda, .usdc, .usd or self-contained .usdz file in Mote. Choose **Open with OpenUSD** for a static snapshot without Blender. Use a root layer up to 128 MiB. Missing layers can prevent import. Try a simple mesh with a perspective camera, rectangle light and USD Preview Surface first.

For CLI rendering, build the standalone SDK first. MCP also accepts trusted USD via **--scene** with this CLI or the portable reader built in the checkout. It freezes the composed stage at launch.

```sh
make build/mote-render-usd
build/mote-render-usd render "/path/to/shot.usdc" --output build/maya-shot
```

### Verify a frame

Check stage units, up axis and camera selection. Inspect normals, material groups, maps and a known-size object before judging the look. A renderer-specific shader may need rebuilding in a supported material.

> This workflow uses the exported file. The Mote build does not load Maya’s USD libraries. [Maya export options](https://help.autodesk.com/view/MAYAUL/2027/ENU/?guid=GUID-3A763D43-E626-4832-9824-57AAA9BC0A00) · [Mote USD setup](https://github.com/lucasjbyoung/MoteRenderer/blob/main/docs/USD.md)

## Houdini and Solaris
<!-- houdini | 3D software | reference -->

Mote has been tested with upstream OpenUSD and Hydra. A build against Houdini 22.0.508 passed compilation and linking. A Solaris viewport or husk render still needs a suitable host licence and an in-host test.

### Check your licence first

SideFX excludes third-party rendering in Apprentice. Do not install the upstream delegate into Houdini or use scene export as a workaround for licence restrictions. Ask SideFX which terms cover your intended use of a custom renderer.

### Exchange a permitted USD stage

When your licence and project allow external rendering, prepare the stage in Solaris. Inspect the camera, lights and asset paths. Use a USD ROP to write the stage and collect referenced layers and maps. Keep the original directory relationships.

### Inspect in standalone Mote

Open the permitted stage in a USD-enabled Mote build. Check the framing and a simple material before tackling a complex network. A manual MCP session can register that stage with the optional headless helper.

```sh
make build/mote-render-usd
python3 tools/mote_mcp.py --scene "/path/to/shot.usda"
```

> Never mix upstream and host-specific USD libraries. [Apprentice restrictions](https://www.sidefx.com/faq/question/apprentice-restrictions/) · [SideFX USD ROP](https://www.sidefx.com/docs/houdini/nodes/out/usd.html) · [Mote host gates](https://github.com/lucasjbyoung/MoteRenderer/blob/main/ROADMAP.md)

## 3ds Max and other modellers
<!-- max | 3D software | reference -->

Mote reads legacy 3D Studio **.3ds** files. A **.max** project needs an export from 3ds Max. There is no native Max plug-in in this build.

### Choose an exchange format

Export **FBX** with meshes, UVs, normals and a perspective camera. Mote reads ASCII and binary FBX without Blender. Embed PNG or JPEG colour maps or reference them inside the model folder. Absolute paths from another computer will not resolve.

### Inspect the import

Check scale and framing. Mote imports a static pose with simplified surfaces. Skinning, animation and opacity do not carry over. Use **Daylight** for outdoor checks. Try OBJ with MTL or GLB if the exporter loses material links.

### Share a model with an agent

Start the server with a trusted file. Ask the agent to call **mote_import_scene** with **dry_run** enabled, report missing maps and check for boxes around the camera. Ask for a daylight preview before choosing what to hide.

```sh
python3 tools/mote_mcp.py --scene "/path/to/model.fbx" --max-scene-mib 128
```

> Native import covers subsets of each format. Compare silhouette, UV seams and scale first. [Autodesk OBJ export](https://help.autodesk.com/cloudhelp/2026/ENU/3DSMax-Interoperability/files/GUID-9419957A-B1BE-46BD-B8BB-07155B00167E.htm) · [Mote exchange reference](https://github.com/lucasjbyoung/MoteRenderer/blob/main/docs/INTERFACES.md#obj-and-gltf-import)
