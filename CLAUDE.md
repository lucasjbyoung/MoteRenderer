# Mote

Follow [AGENTS.md](AGENTS.md) as the shared contributor guide. Update the same roadmap and test record. Follow the [feature, quality and MCP coverage requirements](docs/PARITY.md) for every new artist control.

For the standalone Hydra and viewer builds see [USD integration](docs/USD.md). The [roadmap](ROADMAP.md) records host gates and the [results](docs/RESULTS.md) distinguish headless, viewport and recorder evidence.

See [local CLI, MCP and Blender](docs/INTERFACES.md) for the shared snapshot and worker protocol. Keep Blender tests in isolated factory sessions. Follow the source publication instructions in AGENTS.md for [MoteRenderer](https://github.com/lucasjbyoung/MoteRenderer). Keep website and community launch work separate.

For the [optional material build](docs/MATERIALS.md), preserve both the baseline build and layered tests. Read [dependency decisions](docs/DEPENDENCIES.md) before using the local bootstrap. With the SDKs present run `make test` including the furnace and MCP cases, `python3 bench/atelier.py --glaze` including repeated large frames, and the individual [integration targets](docs/USD.md#openpbr-networks). Keep all generated SDKs, shaders, external data and results under ignored build/. Never conflate XML acceptance, native validation, actual renders and visual parity.

Keep the [shared-edge and slab checks](docs/RESULTS.md#openpbr-boundaries-and-shared-edges) when changing traversal or transport. For MaterialX assignment, colour and resource edits verify [look replay](docs/MATERIALS.md#looks-and-collections) and use `python3 bench/patina.py` for paged MCP snapshot transfer and independent film comparison. The optional [external material audit](docs/PARITY.md#openpbr-shader-playground) uses only the pinned text set. Keep external assets and derived images private.

For [mesh refinement](docs/DESIGN.md#mesh-refinement) and [look variants](docs/MATERIALS.md#inherited-looks-and-variants), run `python3 tests/interfaces.py --detail`, `build/boundaries`, `python3 bench/detail.py` and `python3 bench/tessellation.py` after building. Retain the baseline without the layered SDK. Check [displacement results](docs/RESULTS.md#displacement-and-subdivision) and distinguish exact shared-edge coverage from unique face ID replay. Retain the 97 × 97 axial probes, all eight edge masks, real slit, camera return, maximum-level diagnostics and linear comparisons with the dense oblique frame. The test-record and test-viewer targets include the relief stage.

For [ray visibility](docs/INTERFACES.md#ray-visibility) and [filename tokens](docs/MATERIALS.md#filename-tokens), keep `python3 bench/visibility.py`, `python3 tests/interfaces.py --visibility` and `python3 tests/interfaces.py --tokens` in the checks. The latter needs the layered SDK. Keep both direct sampling techniques on the same visibility class. Verify explicit resource keys and flattened XML replay without opening filenames.

For [texture derivatives](docs/MATERIALS.md#texture-derivatives), run `python3 tests/interfaces.py --footprints` and `python3 bench/footprints.py` on the layered build. Keep the analytic lookup separate from supersampled image quality. Preserve explicit fallback reporting and the shared colour and displacement example in `fixtures/shader_tokens.mtlx`.

Keep `python3 tests/interfaces.py --minify` and `python3 tests/interfaces.py --performance` in the baseline. Exercise [comparison](docs/INTERFACES.md#performance-and-linear-comparison) with raw frames and MCP job handles. Compare command times to logs within printed precision. Keep the two-interface checker and independent slab and reflection controls. Avoid relinking the CLI while interface tests are running.
