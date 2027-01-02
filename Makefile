CXX = clang++
FLAGS = -std=c++17 -O2 -Wall -Wextra -ffp-contract=off -fobjc-arc
LIBS = -framework Metal -framework Foundation -framework CoreGraphics -framework ImageIO -framework CoreText -lz
HAVE_EXR := $(shell pkg-config --exists OpenEXR 2>/dev/null && echo yes)
ifeq ($(HAVE_EXR),yes)
EXR_FLAGS = -DMOTE_EXR $(shell pkg-config --cflags OpenEXR)
EXR_LIBS = $(shell pkg-config --libs OpenEXR)
FLAGS += $(EXR_FLAGS)
LIBS += $(EXR_LIBS)
endif

build/mote: src/output.h src/main.mm src/trace.h src/render.metal Makefile
	mkdir -p build
	$(CXX) $(FLAGS) src/main.mm -o $@ $(LIBS)

.PHONY: test
test: build/mote build/fibre build/analytic build/traversal build/transport build/boundaries build/surface-test build/environment-test build/mesh build/pose-order build/focus build/rough-reference build/facet-reference build/wave-probe test-interfaces
	python3 tests/licensing.py
	python3 tests/phase_review.py
	./build/pose-order
	python3 bench/receiver_flux.py
	python3 bench/ball_focus.py
	python3 bench/focus.py
	python3 bench/liquid.py --check
	python3 bench/rough.py --check
	python3 bench/facets.py --check
	python3 bench/nested.py --check
	python3 bench/open_vessel.py
	./build/wave-probe
	python3 tests/deliver_preview.py
	python3 tests/material_graph.py
	python3 bench/visibility.py
	./build/analytic
	./build/transport
	./build/surface-test
	./build/environment-test
	./build/traversal
	./build/boundaries
	./build/fibre
	./build/mote --check
	./build/mesh --check

.PHONY: test-focus-timing
test-focus-timing:
	python3 tests/focus_timing.py

build/wave-probe: bench/wave.mm bench/wave.h bench/wave_retry.h bench/wave_film.h bench/wave.metal bench/wave_reference.h src/metal.h $(wildcard src/*.h) Makefile
	mkdir -p build
	$(CXX) $(FLAGS) $< -o $@ -framework Metal -framework Foundation

build/facet-stress: bench/facet_stress.mm bench/facet_stress.metal src/metal.h $(wildcard src/*.h) Makefile
	mkdir -p build
	$(CXX) $(FLAGS) $< -o $@ -framework Metal -framework Foundation

build/facet-reference: bench/facet_reference.cpp
	mkdir -p build
	$(CXX) -std=c++17 -O3 -ffp-contract=off -Wall -Wextra $< -o $@

build/rough-reference: bench/rough_reference.cpp
	mkdir -p build
	$(CXX) -std=c++17 -O3 -ffp-contract=off -Wall -Wextra $< -o $@

build/analytic: tests/analytic.cpp src/trace.h Makefile
	mkdir -p build
	$(CXX) $(FLAGS) $< -o $@

build/focus: bench/focus.mm bench/focus.h bench/focus.metal bench/focus_reference.h src/metal.h $(wildcard src/*.h) Makefile
	mkdir -p build
	$(CXX) $(FLAGS) $< -o $@ -framework Metal -framework Foundation

build/traversal: tests/traversal.mm src/environment.h src/attributes.h src/surface_types.h src/metal.h src/scene.h src/interiors.h src/geometry.h src/geometry.metal src/trace.h src/transport.h Makefile
	mkdir -p build
	$(CXX) $(FLAGS) $< -o $@ -framework Metal -framework Foundation

# Optional OpenPBR sources require a separate python3 tools/setup_pbr.py step.
PBR_ROOT = build/pbr
ifneq ($(wildcard $(PBR_ROOT)/adobe/openpbr.h),)
PBR_FLAGS = -DMOTE_PBR -isystem $(PBR_ROOT) -isystem $(PBR_ROOT)/adobe -isystem $(PBR_ROOT)/glm-1.0.1
PBR_SRC = src/pbr.cpp
.PHONY: test-pbr-energy
test: test-pbr-energy
test-pbr-energy: build/pbr-energy
	./build/pbr-energy
build/pbr-energy: tests/pbr_energy.cpp $(PBR_ROOT)/noise.h src/pbr.cpp src/pbr_fields.h src/pbr_fields.def src/patterns.h src/renderer.h src/fibre.h src/facets.h src/integrate.h src/program.h Makefile
	$(CXX) -std=c++17 -O2 -Wall -Wextra -ffp-contract=off $(PBR_FLAGS) $< -o $@
PBR_USD = build/pbr-bridge.o build/pbr-model.o
PBR_SHADER = build/pbr/pbr.metal
PBR_DEPS = $(PBR_SRC) src/graph_reader.h src/pbr_controls.h src/pbr_fields.def src/pbr_fields.h src/patterns.h $(PBR_ROOT)/pbr.metal
$(PBR_ROOT)/noise.h: tools/noise_header.py $(PBR_ROOT)/env/bin/python
	$(PBR_ROOT)/env/bin/python tools/noise_header.py > $@.tmp
	mv $@.tmp $@
$(PBR_ROOT)/pbr.metal: src/pbr.cpp $(PBR_ROOT)/noise.h src/patterns.h src/pbr_fields.def src/pbr_fields.h src/integrate.h $(PBR_ROOT)/adobe/openpbr.h Makefile
	echo '#undef vec' > $@.tmp
	$(CXX) -E -P -CC -D__METAL_VERSION__=310 -DOPENPBR_LANGUAGE_TARGET_MSL=1 -I$(PBR_ROOT) -I$(PBR_ROOT)/adobe $< >> $@.tmp
	echo '#define vec float3' >> $@.tmp
	mv $@.tmp $@
endif


SHADING = src/fibre.h src/facets.h src/integrate.h src/moments.h src/program.h src/surface_types.h src/tables.h src/shading.h
CORE = src/packed_arrays.h $(SHADING) src/temperature.h src/refine.h src/material_network.h src/environment.h src/sky_input.h src/image.h src/attributes.h src/renderer.h src/scene.h src/interiors.h src/geometry.h src/trace.h src/transport.h src/path.h
METAL = src/renderer.mm src/metal.h src/path.metal

build/pose-order: tests/pose_order.mm src/animation.h src/particles.h src/exposure.h src/controls.h src/snapshot.mm $(CORE) Makefile
	mkdir -p build
	$(CXX) $(FLAGS) $< src/snapshot.mm -o $@ $(LIBS)

build/mesh: src/mesh.mm src/output.h src/fixture.h $(CORE) $(METAL) Makefile
	mkdir -p build
	$(CXX) $(FLAGS) src/mesh.mm src/renderer.mm -o $@ $(LIBS)

build/fibre: tests/fibre.cpp $(CORE) Makefile
	mkdir -p build
	$(CXX) $(FLAGS) $< -o $@

build/environment-test: tests/environment.cpp $(CORE) Makefile
	mkdir -p build
	$(CXX) $(FLAGS) $< -o $@

build/surface-test: tests/surface.cpp $(CORE) Makefile
	mkdir -p build
	$(CXX) $(FLAGS) $< -o $@

build/transport: tests/transport.cpp src/fixture.h $(CORE) Makefile
	mkdir -p build
	$(CXX) $(FLAGS) $< -o $@

build/boundaries: tests/boundaries.mm src/fixture.h $(CORE) $(METAL) Makefile
	mkdir -p build
	$(CXX) $(FLAGS) $< src/renderer.mm -o $@ -framework Metal -framework Foundation

build/pbr-energy: $(CORE) $(PBR_DEPS)

build/pbr-model.o: $(PBR_DEPS) $(CORE) Makefile
	$(CXX) -std=c++17 -O2 -Wall -Wextra -ffp-contract=off $(PBR_FLAGS) -c src/pbr.cpp -o $@

build/pbr-bridge.o: $(PBR_DEPS) $(CORE) src/particles.h src/animation.h src/exposure.h src/snapshot.mm src/controls.h Makefile
	$(CXX) $(FLAGS) $(PBR_FLAGS) -c src/snapshot.mm -o $@

# Optional standalone upstream OpenUSD build. Never set this to a DCC SDK.
USD_ROOT ?= $(CURDIR)/build/sdk/local
TBB_ROOT ?= /opt/homebrew/opt/tbb
USD_FLAGS = $(if $(PBR_SRC),-DMOTE_PBR) -std=c++17 -O2 -Wall -Wextra -ffp-contract=off -DNDEBUG -isystem $(USD_ROOT)/include -isystem $(TBB_ROOT)/include -include $(TBB_ROOT)/include/tbb/version.h
USD_LIBS = -L$(USD_ROOT)/lib -Wl,-rpath,$(USD_ROOT)/lib -L$(TBB_ROOT)/lib -ltbb -lusd_hd -lusd_hf -lusd_usdGeom -lusd_usd -lusd_sdf -lusd_plug -lusd_vt -lusd_gf -lusd_tf -lusd_arch -framework Metal -framework Foundation -framework CoreGraphics -framework ImageIO

build/usd-standalone.o: usd/package.h

build/usd-%.o: usd/%.cpp usd/translate.h usd/openpbr.h $(CORE) $(PBR_DEPS) Makefile
	mkdir -p build
	$(CXX) $(USD_FLAGS) $(if $(filter usd/translate.cpp,$<),$(EXR_FLAGS)) -c $< -o $@

build/usd-renderer.o: $(PBR_DEPS) $(CORE) $(METAL) Makefile
	mkdir -p build
	$(CXX) -std=c++17 -O2 -Wall -Wextra -ffp-contract=off -fobjc-arc $(PBR_FLAGS) -c src/renderer.mm -o $@

build/hdMote/hdMote.dylib: build/usd-delegate.o build/usd-translate.o build/usd-renderer.o $(PBR_USD) usd/plugInfo.json
	mkdir -p build/hdMote/resources
	cp usd/plugInfo.json build/hdMote/
	cp src/trace.h src/geometry.h src/transport.h $(SHADING) src/path.h src/path.metal $(PBR_SHADER) build/hdMote/resources/
	$(CXX) -dynamiclib -lz $(filter %.o,$^) -o $@ $(USD_LIBS) $(EXR_LIBS) -framework Foundation

build/mote-usd: build/usd-cli.o build/usd-translate.o build/usd-renderer.o $(PBR_USD) usd/output.mm src/output.h
	$(CXX) $(FLAGS) $(filter %.o,$^) usd/output.mm -o $@ -lusd_usdImaging $(USD_LIBS) $(LIBS)

ifneq ($(wildcard build/pbr/local/usdMtlx.dylib),)
MX_RUN = PXR_PLUGINPATH_NAME="$(CURDIR)/build/pbr/local"
endif
ifneq ($(wildcard build/pbr/view/usdMtlx.dylib),)
MX_VIEW = :$(CURDIR)/build/pbr/view
endif
.PHONY: test-usd
test-usd: build/mote-usd build/hdMote/hdMote.dylib
ifneq ($(PBR_SRC),)
ifneq ($(MX_RUN),)
	$(MX_RUN) $(USD_ROOT)/bin/usdchecker fixtures/enamel.usda
	$(MX_RUN) $(USD_ROOT)/bin/usdchecker fixtures/relief.usda
	$(MX_RUN) $(USD_ROOT)/bin/usdchecker fixtures/porcelain.usda
endif
	PXR_PLUGINPATH_NAME=$(CURDIR)/build/hdMote ./build/mote-usd --check-enamel
	PXR_PLUGINPATH_NAME=$(CURDIR)/build/hdMote ./build/mote-usd --check-relief
endif
	$(USD_ROOT)/bin/usdchecker fixtures/studio.usda
	$(USD_ROOT)/bin/usdchecker fixtures/two-lights.usda
	$(USD_ROOT)/bin/usdchecker fixtures/lens.usda
	$(USD_ROOT)/bin/usdchecker fixtures/primvars.usda
	$(USD_ROOT)/bin/usdchecker fixtures/dome.usda
	$(USD_ROOT)/bin/usdchecker fixtures/swarm.usda
	$(USD_ROOT)/bin/usdchecker fixtures/beads.usda
	$(USD_ROOT)/bin/usdchecker fixtures/reeds.usda
	PXR_PLUGINPATH_NAME=$(CURDIR)/build/hdMote ./build/mote-usd --check-reeds
	PXR_PLUGINPATH_NAME=$(CURDIR)/build/hdMote ./build/mote-usd --check-primvars
	PXR_PLUGINPATH_NAME=$(CURDIR)/build/hdMote ./build/mote-usd --check-lens
	PXR_PLUGINPATH_NAME=$(CURDIR)/build/hdMote ./build/mote-usd --check-pair
	PXR_PLUGINPATH_NAME=$(CURDIR)/build/hdMote ./build/mote-usd --check

build/score: bench/score.cpp build/usd-translate.o build/usd-renderer.o $(PBR_USD) usd/output.mm src/output.h
	$(CXX) $(USD_FLAGS) $(FLAGS) bench/score.cpp $(filter %.o,$^) usd/output.mm -o $@ -lusd_usdImaging $(USD_LIBS) $(LIBS)

# Distinct ABI for upstream Python-enabled usdview, isolated from the headless plugin.
VIEW_ROOT = $(CURDIR)/build/sdk/view
VIEW_ENV = $(CURDIR)/build/sdk/viewenv
VIEW_PYTHON = $(VIEW_ENV)/bin/python
VIEW_FLAGS = $(subst $(USD_ROOT),$(VIEW_ROOT),$(USD_FLAGS)) -isystem $(shell $(VIEW_PYTHON) -c 'import sysconfig;print(sysconfig.get_path("include"))')
build/view-%.o: usd/%.cpp usd/translate.h usd/openpbr.h $(CORE) $(PBR_DEPS) Makefile
	mkdir -p build
	$(CXX) $(VIEW_FLAGS) $(if $(filter usd/translate.cpp,$<),$(EXR_FLAGS)) -c $< -o $@

build/viewPlugin/hdMote.dylib: build/view-delegate.o build/view-translate.o build/usd-renderer.o $(PBR_USD) usd/plugInfo.json
	mkdir -p build/viewPlugin/resources
	cp usd/plugInfo.json build/viewPlugin/
	cp src/trace.h src/geometry.h src/transport.h $(SHADING) src/path.h src/path.metal $(PBR_SHADER) build/viewPlugin/resources/
	$(CXX) -dynamiclib -lz $(filter %.o,$^) -o $@ $(subst $(USD_ROOT),$(VIEW_ROOT),$(USD_LIBS)) $(EXR_LIBS) -lusd_python -lusd_boost $(shell $(VIEW_PYTHON) -c 'import sysconfig,os; print(os.path.join(sysconfig.get_config_var("LIBDIR"),sysconfig.get_config_var("LDLIBRARY")))')

VIEW_RUN = HOME="$(CURDIR)/build/viewHome" DYLD_LIBRARY_PATH="$(VIEW_ROOT)/lib" \
	PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$(VIEW_ROOT)/lib/python" \
	PXR_PLUGINPATH_NAME="$(CURDIR)/build/viewPlugin$(MX_VIEW)" $(VIEW_PYTHON)
.PHONY: test-viewer test-record
test-viewer: build/viewPlugin/hdMote.dylib
	mkdir -p build/viewHome
	$(VIEW_RUN) $(VIEW_ROOT)/bin/testusdview --renderer Mote --camera /Studio/Camera \
		--testScript usd/viewer-test.py fixtures/studio.usda
	$(VIEW_RUN) $(VIEW_ROOT)/bin/testusdview --renderer Mote --camera /Studio/Camera \
		--testScript usd/viewer-test.py fixtures/swarm.usda
	$(VIEW_RUN) $(VIEW_ROOT)/bin/testusdview --renderer Mote --camera /Studio/Camera \
		--testScript usd/viewer-test.py fixtures/beads.usda
	$(VIEW_RUN) $(VIEW_ROOT)/bin/testusdview --renderer Mote --camera /Studio/Camera \
		--testScript usd/viewer-test.py fixtures/reeds.usda

ifneq ($(PBR_SRC),)
	$(VIEW_RUN) $(VIEW_ROOT)/bin/testusdview --renderer Mote --camera /Studio/Camera \
		--testScript usd/viewer-test.py fixtures/enamel.usda
	$(VIEW_RUN) $(VIEW_ROOT)/bin/testusdview --renderer Mote --camera /Studio/Camera \
		--testScript usd/viewer-test.py fixtures/relief.usda
endif

build/record-test: tests/record.cpp Makefile
	mkdir -p build
	$(CXX) $(FLAGS) $< -o $@ $(shell pkg-config --libs OpenEXR)

ifeq ($(HAVE_EXR),yes)
test-record: test-usd build/viewPlugin/hdMote.dylib build/record-test build/mote-render-usd
	mkdir -p build/viewHome
	$(VIEW_RUN) $(VIEW_ROOT)/bin/usdrecord --renderer Mote --camera /Studio/Camera \
		--imageWidth 160 --colorCorrectionMode disabled --disableCameraLight \
		fixtures/studio.usda build/usdrecord.exr
	./build/record-test
ifneq ($(PBR_SRC),)
	$(VIEW_RUN) $(VIEW_ROOT)/bin/usdrecord --renderer Mote --camera /Studio/Camera \
		--imageWidth 160 --colorCorrectionMode disabled --disableCameraLight \
		fixtures/enamel.usda build/usdrecord-enamel.exr
	./build/record-test build/usd-enamel.exr build/usdrecord-enamel.exr
	$(VIEW_RUN) $(VIEW_ROOT)/bin/usdrecord --renderer Mote --camera /Studio/Camera \
		--imageWidth 160 --colorCorrectionMode disabled --disableCameraLight \
		fixtures/relief.usda build/usdrecord-relief.exr
	./build/record-test build/usd-relief.exr build/usdrecord-relief.exr
ifneq ($(MX_VIEW),)
	$(VIEW_RUN) $(VIEW_ROOT)/bin/usdrecord --renderer Mote --camera /Studio/Camera \
		--imageWidth 160 --colorCorrectionMode disabled --disableCameraLight \
		fixtures/porcelain.usda build/usdrecord-porcelain.exr
	./build/record-test build/usd-enamel.exr build/usdrecord-porcelain.exr
endif
endif
	$(VIEW_RUN) $(VIEW_ROOT)/bin/usdrecord --renderer Mote --camera /Studio/Camera \
		--imageWidth 160 --colorCorrectionMode disabled --disableCameraLight \
		fixtures/lens.usda build/usdrecord-lens.exr
	./build/record-test build/usd-lens.exr build/usdrecord-lens.exr
	@set -e; folder=$$(mktemp -d build/print-XXXXXX); \
	./build/mote-render-usd render fixtures/swarm.usda --output $$folder/swarm; \
	$(VIEW_RUN) $(VIEW_ROOT)/bin/usdrecord --renderer Mote --camera /Studio/Camera \
	    --imageWidth 160 --colorCorrectionMode disabled --disableCameraLight \
	    fixtures/swarm.usda $$folder/swarm.exr; \
	./build/record-test $$folder/swarm/frame.exr $$folder/swarm.exr; \
	./build/mote-render-usd render fixtures/beads.usda --output $$folder/beads; \
	$(VIEW_RUN) $(VIEW_ROOT)/bin/usdrecord --renderer Mote --camera /Studio/Camera \
	    --imageWidth 160 --colorCorrectionMode disabled --disableCameraLight \
	    fixtures/beads.usda $$folder/beads.exr; \
	./build/record-test $$folder/beads/frame.exr $$folder/beads.exr; \
	./build/mote-render-usd render fixtures/reeds.usda --output $$folder/reeds; \
	$(VIEW_RUN) $(VIEW_ROOT)/bin/usdrecord --renderer Mote --camera /Studio/Camera \
	    --imageWidth 160 --colorCorrectionMode disabled --disableCameraLight \
	    fixtures/reeds.usda $$folder/reeds.exr; \
	./build/record-test $$folder/reeds/frame.exr $$folder/reeds.exr; \
	python3 fixtures/print_tile.py $$folder/assets; \
	$(USD_ROOT)/bin/usdchecker $$folder/assets/print.usda; \
	./build/mote-render-usd render $$folder/assets/print.usda --output $$folder/direct; \
	$(VIEW_RUN) $(VIEW_ROOT)/bin/usdrecord --renderer Mote --camera /Studio/Camera \
	    --imageWidth 160 --colorCorrectionMode disabled --disableCameraLight \
	    $$folder/assets/print.usda $$folder/record.exr; \
	./build/record-test $$folder/direct/frame.exr $$folder/record.exr; \
	python3 tests/dome.py $$folder/assets $$folder/direct/frame.exr; \
	$(USD_ROOT)/bin/usdchecker $$folder/assets/hdr.usda; \
	./build/mote-render-usd render $$folder/assets/hdr.usda --output $$folder/dome; \
	$(VIEW_RUN) $(VIEW_ROOT)/bin/usdrecord --renderer Mote --camera /Studio/Camera \
	    --imageWidth 160 --colorCorrectionMode disabled --disableCameraLight \
	    $$folder/assets/hdr.usda $$folder/dome.exr; \
	./build/record-test $$folder/dome/frame.exr $$folder/dome.exr
else
test-record:
	@echo "test-record requires OpenEXR and pkg-config" >&2
	@exit 1
endif

# Only the scene reader links ufbx. Validate cached inputs even for offline builds.
.PHONY: check-ufbx
check-ufbx:
	python3 tools/fetch_ufbx.py

build/ufbx/ufbx.c build/ufbx/ufbx.h: | check-ufbx

build/ufbx.o: build/ufbx/ufbx.c build/ufbx/ufbx.h Makefile
	clang -std=c99 -O2 -ffp-contract=off -DUFBX_REAL_IS_FLOAT -c $< -o $@

MODEL_HEADERS = src/movie.h src/scene_export.h src/model_export.h src/gltf_export.h src/obj_export.h src/polygon_export.h src/polygon_import.h src/alembic_import.h src/vdb_import.h src/cache_reader.h src/fbx_import.h build/ufbx/ufbx.h src/particles.h src/motion.h src/exposure.h src/animation.h src/sequence.h src/contact_sheet.h src/image_sequence.h src/frame_job.h src/finish.h src/scene_import.h src/preset.h src/studio_reader.h src/studio_io.h src/navigation.h src/model_io.h src/wavefront.h src/gltf_data.h src/gltf_material.h src/gltf_scene.h src/import_model.h src/image.h
MOVIE_LIBS = -framework AVFoundation -framework CoreVideo -framework CoreMedia
CLI_SRC = $(MODEL_HEADERS) src/render_options.h src/controls.h src/comparison.h src/geometry_output.h src/cli.mm src/snapshot.mm src/output.h $(CORE) $(METAL) Makefile
build/mote-render: build/ufbx.o $(CLI_SRC) $(PBR_DEPS)
	mkdir -p build
	$(CXX) $(FLAGS) $(PBR_FLAGS) src/cli.mm src/snapshot.mm src/renderer.mm build/ufbx.o $(PBR_SRC) -o $@ $(LIBS) $(MOVIE_LIBS)

build/usd-export.o: usd/export.mm $(CLI_SRC) $(PBR_DEPS)
	mkdir -p build
	$(CXX) $(USD_FLAGS) -fobjc-arc -c $< -o $@

build/mote-render-usd: build/usd-export.o build/ufbx.o $(CLI_SRC) $(if $(PBR_SRC),build/pbr-model.o) build/usd-standalone.o build/usd-translate.o build/usd-renderer.o
	$(CXX) $(FLAGS) $(PBR_FLAGS) -DMOTE_USD src/cli.mm src/snapshot.mm $(filter %.o,$^) -o $@ -lusd_usdImaging $(USD_LIBS) $(LIBS) $(MOVIE_LIBS)

BLENDER ?= /Applications/Blender.app/Contents/MacOS/Blender
VDB_SDK ?= $(CURDIR)/build/sdk/vdb
VDB_ROOT = $(VDB_SDK)/install
VDB_LIBS = $(VDB_ROOT)/lib/libopenvdb.a $(VDB_ROOT)/lib/libtbb.a $(VDB_ROOT)/lib/libzstd.a
VDB_FLAGS = -std=c++20 -O2 -ffp-contract=off -DNDEBUG -arch arm64 -mmacosx-version-min=15.0 -isystem "$(VDB_ROOT)/include"
.PHONY: openvdb test-openvdb
openvdb:
	bash tools/build_openvdb.sh
	$(MAKE) build/mote-vdb

build/mote-vdb: src/vdb_reader.mm src/temperature.h src/trace.h $(VDB_LIBS)
	$(CXX) $(VDB_FLAGS) -fobjc-arc $< $(VDB_LIBS) -framework Foundation -lz -o $@

build/vdb-fixtures: fixtures/volume.cpp $(VDB_LIBS)
	$(CXX) $(VDB_FLAGS) $^ -lz -o $@

test-openvdb: build/mote-render build/mote-vdb build/vdb-fixtures
	BLENDER=/unavailable python3 tests/interfaces.py --vdb

ABC_SDK ?= $(CURDIR)/build/sdk/alembic
ABC_ROOT = $(ABC_SDK)/install
.PHONY: alembic test-alembic
alembic:
	bash tools/build_alembic.sh
	$(MAKE) build/mote-abc

build/mote-abc: src/alembic_reader.mm $(ABC_ROOT)/lib/libAlembic.a $(ABC_ROOT)/lib/libImath-3_2.a
	mkdir -p build
	$(CXX) -std=c++17 -fobjc-arc -O2 -ffp-contract=off -Wall -arch arm64 -mmacosx-version-min=15.0 \
		-isystem "$(ABC_ROOT)/include" -isystem "$(ABC_ROOT)/include/Imath" $^ -framework Foundation -o $@

test-alembic: build/mote-render build/mote-abc
	BLENDER="$(BLENDER)" python3 tests/interfaces.py --alembic

.PHONY: test-blender test-blender-animation test-blender-ui test-exchange test-finish
test-finish: build/mote-render
	BLENDER="$(BLENDER)" python3 tests/interfaces.py --finish

test-exchange: build/mote-render
	BLENDER="$(BLENDER)" python3 tests/interfaces.py --exchange

ifeq ($(HAVE_EXR),yes)
build/pass-test: tests/passes.cpp Makefile
	mkdir -p build
	$(CXX) $(FLAGS) $< -o $@ $(shell pkg-config --libs OpenEXR)
test-blender test-blender-animation: build/pass-test
endif
test-blender: build/mote-render test-blender-animation
	BLENDER="$(BLENDER)" MOTE_VERIFY_EXR="$(HAVE_EXR)" python3 tests/run_blender.py

test-blender-animation: build/mote-render
	BLENDER="$(BLENDER)" MOTE_VERIFY_EXR="$(HAVE_EXR)" python3 tests/blender_animation.py

test-blender-ui: build/mote-render
	BLENDER="$(BLENDER)" python3 tests/run_blender.py --gui

.PHONY: test-interfaces test-cli-usd
test-interfaces: build/mote-render
	python3 tests/agent_setup.py
	python3 tests/interfaces.py

test-cli-usd: build/mote-render build/mote-render-usd
	$(MX_RUN) python3 tests/interfaces.py --usd

include app/App.mk
