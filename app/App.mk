# Local development bundle. No host SDK and no changes to /Applications.
APP_DIR = build/Mote.app/Contents
# Unlike clang, this Swift driver otherwise links for the build Mac even
# when the caller supplies an earlier deployment target in the environment.
APP_TARGET = $(if $(MACOSX_DEPLOYMENT_TARGET),-target arm64-apple-macosx$(MACOSX_DEPLOYMENT_TARGET))
APP_OBJ = build/ufbx.o build/app/Bridge.o build/app/snapshot.o build/app/renderer.o $(if $(PBR_SRC),build/pbr-model.o)
APP_HEADERS = $(MODEL_HEADERS) $(CORE) $(PBR_DEPS) src/geometry_output.h src/output.h src/controls.h src/render_options.h src/metal.h app/Bridge.h Makefile app/App.mk
APP_SWIFT = $(wildcard app/*.swift)
APP_SHADERS = $(addprefix src/,trace.h geometry.h transport.h surface_types.h tables.h shading.h path.h fibre.h integrate.h moments.h path.metal) $(if $(PBR_SRC),src/program.h $(PBR_SHADER))

build/app/Bridge.o: app/Bridge.mm $(APP_HEADERS)
	mkdir -p build/app
	$(CXX) $(FLAGS) $(PBR_FLAGS) -Isrc -c $< -o $@

build/app/%.o: src/%.mm $(APP_HEADERS)
	mkdir -p build/app
	$(CXX) $(FLAGS) $(PBR_FLAGS) -c $< -o $@

build/app/Mote: $(APP_SWIFT) $(APP_OBJ) app/Bridge.h app/App.mk
	@# swiftc can leave an executable even after diagnosing an input changed during the build.
	mkdir -p build/app/link
	swiftc $(APP_TARGET) -swift-version 5 -O -whole-module-optimization -import-objc-header app/Bridge.h $(UPDATE_FLAGS) $(APP_SWIFT) $(APP_OBJ) -lc++ $(LIBS) -o build/app/link/Mote
	mv build/app/link/Mote $@

.PHONY: app app-usd test-app
app: build/app/Mote build/app/examples.stamp build/app/Mote.icns app/Display.metal $(APP_SHADERS) app/Info.plist
	mkdir -p $(APP_DIR)/MacOS $(APP_DIR)/Resources/Shaders $(APP_DIR)/Resources/Examples
	cp app/Info.plist $(APP_DIR)/
	cp build/app/Mote $(APP_DIR)/MacOS/
	cp build/app/Mote.icns LICENSE LICENSES/ufbx.txt $(APP_DIR)/Resources/
	cp app/Display.metal $(APP_SHADERS) $(APP_DIR)/Resources/Shaders/
	cp build/app/examples/*.mote build/app/examples/*.png $(APP_DIR)/Resources/Examples/
	cp output/pdf/Mote-User-Guide.pdf $(APP_DIR)/Resources/
	rm -f $(APP_DIR)/MacOS/mote-render-usd
	codesign --force -s - build/Mote.app

app-usd: app build/mote-render-usd
	cp build/mote-render-usd $(APP_DIR)/MacOS/
	codesign --force -s - build/Mote.app

build/app/examples.stamp: app/examples.py fixtures/atelier.py fixtures/inlay.py fixtures/plume.py fixtures/tresses.py fixtures/studio.mote fixtures/motion.mote fixtures/particles.mote fixtures/tidepool.mote fixtures/stillwater.mote fixtures/solstice.mote build/mote-render
	mkdir -p build/app/examples
	python3 app/examples.py build/app/examples
	touch $@

build/app/Mote.icns: app/art/Icon.swift
	mkdir -p build/app/Mote.iconset
	swift $< build/app/Mote.iconset
	iconutil -c icns build/app/Mote.iconset -o $@

test-app: app
	python3 tests/mac_app.py

.PHONY: guide guide-captures check-guide
guide-captures:
	MOTE_CAPTURE=1 $(MAKE) test-app
	python3 fixtures/arcade.py build/Arcade.fbx
	BLENDER=/unavailable MOTE_CAPTURE=NativeFBX python3 tests/mac_app.py --exchange build/Arcade.fbx

guide:
	python3 tools/guide.py
	$(MAKE) app

check-guide:
	python3 tools/guide.py --check
	python3 tools/mcp_bundles.py --check

.PHONY: check-release-guide
check-release-guide: check-guide app
	cmp output/pdf/Mote-User-Guide.pdf $(APP_DIR)/Resources/Mote-User-Guide.pdf
	python3 tests/agent_setup.py

test: check-guide
