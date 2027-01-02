# Local development bundle. No host SDK and no changes to /Applications.
APP_DIR = build/Mote.app/Contents
# Unlike clang, this Swift driver otherwise links for the build Mac even
# when the caller supplies an earlier deployment target in the environment.
APP_TARGET = $(if $(MACOSX_DEPLOYMENT_TARGET),-target arm64-apple-macosx$(MACOSX_DEPLOYMENT_TARGET))
APP_OBJ = build/ufbx.o build/app/Bridge.o build/app/snapshot.o build/app/renderer.o $(if $(PBR_SRC),build/pbr-model.o)
APP_HEADERS = $(MODEL_HEADERS) $(CORE) $(PBR_DEPS) src/geometry_output.h src/output.h src/controls.h src/render_options.h src/metal.h app/Bridge.h Makefile app/App.mk
APP_SWIFT = $(wildcard app/*.swift)
APP_SHADERS = $(addprefix src/,trace.h geometry.h transport.h surface_types.h tables.h shading.h path.h fibre.h facets.h integrate.h moments.h path.metal) $(if $(PBR_SRC),src/program.h $(PBR_SHADER))

build/app/Bridge.o: app/Bridge.mm $(APP_HEADERS)
	mkdir -p build/app
	$(CXX) $(FLAGS) $(PBR_FLAGS) -Isrc -c $< -o $@

build/app/%.o: src/%.mm $(APP_HEADERS)
	mkdir -p build/app
	$(CXX) $(FLAGS) $(PBR_FLAGS) -c $< -o $@

build/app/Mote: app/IntentProtocols.json $(APP_SWIFT) $(APP_OBJ) app/Bridge.h app/App.mk
	@# swiftc can leave an executable even after diagnosing an input changed during the build.
	mkdir -p build/app/link
	swiftc $(APP_TARGET) -swift-version 5 -O -whole-module-optimization \
		-Xfrontend -const-gather-protocols-file -Xfrontend app/IntentProtocols.json \
		-emit-const-values-path build/app/link/Mote.swiftconstvalues \
		-import-objc-header app/Bridge.h $(UPDATE_FLAGS) $(APP_SWIFT) $(APP_OBJ) -lc++ $(LIBS) $(MOVIE_LIBS) -o build/app/link/Mote
	mv build/app/link/Mote.swiftconstvalues build/app/
	mv build/app/link/Mote $@

# Enable explicitly for Finder checks. Sparkle rehearsals use their own ID.
INSPECT_SWIFT = app/SceneInspection.swift app/InspectionIdentity.swift app/action/Controller.swift app/action/Handoff.swift

# CodeQL traces Swift compilation. Skip linking, external readers and app packaging.
.PHONY: scan-swift
# Give the extractor a primary file per object and the original header, not a cached PCH.
SCAN_SWIFT_FLAGS = $(APP_TARGET) -swift-version 5 -Onone -emit-object -enable-batch-mode -driver-batch-count 1 -disable-bridging-pch -import-objc-header "$(CURDIR)/app/Bridge.h"
scan-swift:
	mkdir -p build/scan/Mote build/scan/Inspect
	cd build/scan/Mote && swiftc $(SCAN_SWIFT_FLAGS) -module-name Mote $(foreach f,$(APP_SWIFT),"$(CURDIR)/$(f)")
	cd build/scan/Inspect && swiftc $(SCAN_SWIFT_FLAGS) -module-name Inspect -application-extension -parse-as-library $(foreach f,$(INSPECT_SWIFT),"$(CURDIR)/$(f)")

build/app/Inspect: $(INSPECT_SWIFT) $(APP_OBJ) app/Bridge.h app/App.mk
	mkdir -p build/app/link
	swiftc $(APP_TARGET) -swift-version 5 -O -application-extension -parse-as-library -whole-module-optimization -import-objc-header app/Bridge.h $(INSPECT_SWIFT) $(APP_OBJ) -Xlinker -e -Xlinker _NSExtensionMain -lc++ $(LIBS) $(MOVIE_LIBS) -o build/app/link/Inspect
	mv build/app/link/Inspect $@

ifeq ($(WITH_FINDER),1)
app: build/app/Inspect
endif

.PHONY: app app-usd test-app
ifeq ($(WITH_VDB),1)
app: build/mote-vdb
endif
ifeq ($(WITH_ALEMBIC),1)
app: build/mote-abc
endif
app: build/app/Mote build/app/examples.stamp build/app/Mote.icns app/Display.metal $(APP_SHADERS) app/Info.plist
	mkdir -p $(APP_DIR)/MacOS $(APP_DIR)/Resources/Shaders $(APP_DIR)/Resources/Examples
	cp app/Info.plist $(APP_DIR)/
	cp build/app/Mote $(APP_DIR)/MacOS/
	python3 tools/app_intents.py
	cp build/app/Mote.icns LICENSE LICENSES/ufbx.txt $(APP_DIR)/Resources/
	cp app/Display.metal $(APP_SHADERS) $(APP_DIR)/Resources/Shaders/
	cp fixtures/Drift-Review.json build/app/examples/*.mote build/app/examples/*.png $(APP_DIR)/Resources/Examples/
	cp output/pdf/Mote-User-Guide.pdf $(APP_DIR)/Resources/
	rm -rf $(APP_DIR)/PlugIns/Inspect.appex
ifeq ($(WITH_FINDER),1)
	python3 tools/finder_action.py
endif
	rm -f $(APP_DIR)/MacOS/mote-render-usd $(APP_DIR)/MacOS/mote-abc $(APP_DIR)/MacOS/mote-vdb
	rm -rf $(APP_DIR)/Resources/OpenVDB
ifeq ($(WITH_VDB),1)
	cp build/mote-vdb $(APP_DIR)/MacOS/
	cp -R "$(VDB_ROOT)/licenses" $(APP_DIR)/Resources/OpenVDB
endif
	rm -f $(APP_DIR)/Resources/Alembic.txt $(APP_DIR)/Resources/Imath.md $(APP_DIR)/Resources/Alembic-notices.txt
ifeq ($(WITH_ALEMBIC),1)
	cp build/mote-abc $(APP_DIR)/MacOS/
	cp "$(ABC_ROOT)/licenses/Alembic.txt" "$(ABC_ROOT)/licenses/Imath.md" "$(ABC_ROOT)/licenses/Alembic-notices.txt" $(APP_DIR)/Resources/
endif
	codesign --force -s - build/Mote.app

app-usd: app build/mote-render-usd
	cp build/mote-render-usd $(APP_DIR)/MacOS/
	codesign --force -s - build/Mote.app

# Keep the portable helper independent of the developer and host SDKs.
PORTABLE_SDK ?= $(CURDIR)/build/sdk/portable
PORTABLE_PREFIX = $(PORTABLE_SDK)/install
PORTABLE_OUT = build/portable
PORTABLE_FLAGS = -DMOTE_USD -std=c++17 -O2 -ffp-contract=off -DNDEBUG -arch arm64 -mmacosx-version-min=15.0 -isystem "$(PORTABLE_PREFIX)/include" -include "$(PORTABLE_PREFIX)/include/tbb/version.h"
PORTABLE_OBJ = $(addprefix $(PORTABLE_OUT)/,standalone.o translate.o snapshot.o portable.o export.o)
$(PORTABLE_OUT)/standalone.o: usd/standalone.cpp usd/package.h
	$(compile_portable)
$(PORTABLE_OUT)/translate.o: usd/translate.cpp
	$(compile_portable)
$(PORTABLE_OUT)/portable.o: usd/portable.mm
	$(compile_portable)
$(PORTABLE_OUT)/export.o: usd/export.mm
	$(compile_portable)
$(PORTABLE_OUT)/snapshot.o: src/snapshot.mm
	$(compile_portable)

$(PORTABLE_OBJ): $(CORE) src/controls.h src/animation.h usd/translate.h usd/openpbr.h app/App.mk $(PORTABLE_PREFIX)/include/pxr/pxr.h
define compile_portable
	@mkdir -p $(PORTABLE_OUT)
	$(CXX) $(PORTABLE_FLAGS) $(if $(filter %.mm,$<),-fobjc-arc) -MMD -MP -c $< -o $@
endef

-include $(PORTABLE_OBJ:.o=.d)

$(PORTABLE_OUT)/mote-render-usd: $(PORTABLE_OBJ)
	$(CXX) -arch arm64 -mmacosx-version-min=15.0 -Wl,-headerpad_max_install_names $^ -o $@ -L"$(PORTABLE_PREFIX)/lib" -lusd_usdImaging -ltbb -lusd_hd -lusd_hf -lusd_usdGeom -lusd_usd -lusd_sdf -lusd_plug -lusd_vt -lusd_gf -lusd_tf -lusd_arch -framework Metal -framework Foundation -framework CoreGraphics -framework ImageIO -lz $(MOVIE_LIBS)

.PHONY: app-portable-usd test-portable-usd
app-portable-usd: app $(PORTABLE_OUT)/mote-render-usd
	python3 tools/bundle_usd.py "$(PORTABLE_SDK)"

test-portable-usd: app-portable-usd
	python3 tests/portable_usd.py

build/app/examples.stamp: app/examples.py fixtures/wild.py fixtures/atelier.py fixtures/inlay.py fixtures/plume.py fixtures/tresses.py fixtures/studio.mote fixtures/motion.mote fixtures/particles.mote fixtures/tidepool.mote fixtures/stillwater.mote fixtures/solstice.mote fixtures/atmosphere.py fixtures/ember.py fixtures/aurora.py build/mote-render
	mkdir -p build/app/examples
	python3 app/examples.py build/app/examples
	touch $@

build/app/Mote.icns: app/art/Icon.swift
	mkdir -p build/app/Mote.iconset
	swift $< build/app/Mote.iconset
	iconutil -c icns build/app/Mote.iconset -o $@

test-app: app
	python3 tests/mac_app.py

.PHONY: guide guide-frames guide-captures check-guide
# Cache the full-resolution stills separately from the app window captures.
guide-frames: build/mote-render
	@set -e; mkdir -p build/guide-frames; for scene in Sunbreak Alpenglow Drift; do \
		samples=1024; if [ "$$scene" = Sunbreak ]; then samples=2048; fi; \
		python3 fixtures/wild.py "$$scene" >"build/guide-frames/$$scene.mote"; \
		build/mote-render render "build/guide-frames/$$scene.mote" --width 2048 --height 1152 \
			--spp "$$samples" --seed 42 --backend metal --output "build/guide-frames/$$scene"; \
	done

guide-captures:
	MOTE_CAPTURE=1 $(MAKE) test-app
	MOTE_CAPTURE=1 python3 tests/mac_app.py --workspace
	MOTE_CAPTURE=1 MOTE_GUIDE_GALLERY=1 python3 tests/mac_app.py --gallery
	MOTE_CAPTURE=FrostedLagoon python3 tests/mac_app.py --nested
	MOTE_CAPTURE=Waterline python3 tests/mac_app.py --vessel
	MOTE_CAPTURE=LakeWaves python3 tests/mac_app.py --waves
	python3 fixtures/arcade.py build/Arcade.fbx
	BLENDER=/unavailable MOTE_CAPTURE=NativeFBX python3 tests/mac_app.py --exchange build/Arcade.fbx
	$(MAKE) alembic
	$(MAKE) openvdb
	$(MAKE) WITH_ALEMBIC=1 WITH_VDB=1 app-usd build/vdb-fixtures
	build/vdb-fixtures build/guide-cache
	BLENDER=/unavailable MOTE_CAPTURE=Volume python3 tests/mac_app.py --vdb build/guide-cache/Nimbus.vdb
	BLENDER=/unavailable MOTE_CAPTURE=Beacon python3 tests/mac_app.py --vdb build/guide-cache/Beacon-01.vdb
	BLENDER=/unavailable MOTE_CAPTURE=Cinder python3 tests/mac_app.py --vdb build/guide-cache/Cinder-01.vdb
	python3 fixtures/mosaic.py build/guide-cache
	BLENDER=/unavailable MOTE_CAPTURE=Mosaic python3 tests/mac_app.py --package build/guide-cache/Mosaic.usdz
	build/mote-render-usd snapshot build/guide-cache/Mosaic.usdz >build/guide-cache/Mosaic.mote
	BLENDER=/unavailable MOTE_CAPTURE=Inspect python3 tests/mac_app.py --inspect build/guide-cache/Mosaic.mote
	MOTE_CAPTURE=USDExport python3 tests/mac_app.py --usd-export
	MOTE_CAPTURE=USDAnimation python3 tests/mac_app.py --usd-export
	MOTE_CAPTURE=USDPackage python3 tests/mac_app.py --usd-export
	MOTE_CAPTURE=GLTFExport python3 tests/mac_app.py --gltf-export
	MOTE_CAPTURE=OBJExport python3 tests/mac_app.py --gltf-export
	MOTE_CAPTURE=MeshExport python3 tests/mac_app.py --gltf-export
	MOTE_CAPTURE=ExportTime python3 tests/mac_app.py --gltf-export
	BLENDER="$(BLENDER)" python3 tests/alembic_import.py --fixtures build/guide-cache
	BLENDER=/unavailable MOTE_CAPTURE=SailMotion python3 tests/mac_app.py --alembic build/guide-cache/Sail.abc
	BLENDER=/unavailable MOTE_CAPTURE=Flag python3 tests/mac_app.py --flag build/guide-cache/Flag.abc
	python3 fixtures/spiral.py build/guide-cache
	python3 fixtures/ripple.py build/guide-cache
	BLENDER=/unavailable MOTE_CAPTURE=Wavefront python3 tests/mac_app.py --wavefront build/guide-cache/Ripple.obj
	BLENDER=/unavailable MOTE_CAPTURE=MeshPLY python3 tests/mac_app.py --polygon build/guide-cache/Spiral.ply

guide:
	python3 tools/guide.py
	$(MAKE) app

check-guide:
	python3 tests/guide_metadata.py
	python3 tools/guide.py --check
	python3 tools/mcp_bundles.py --check

.PHONY: check-release-guide
check-release-guide: check-guide app
	cmp output/pdf/Mote-User-Guide.pdf $(APP_DIR)/Resources/Mote-User-Guide.pdf
	python3 tests/agent_setup.py

test: check-guide
