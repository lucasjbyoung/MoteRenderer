import AppKit

// Only the isolated --gallery check can request these extra guide captures.
// The reference films have already been saved for CLI and MCP comparison.
extension AppChecks {
    func checkGuideScenes() async throws {
        let live = model.live, quality = model.quality
        defer { model.live = live; model.quality = quality }
        model.live = false
        func openExample(_ name:String) async throws -> MRImage {
            lastSample = 0
            model.open(Workspace.example(name))
            try await wait("guide scene") { model.exampleName == name && !model.loading }
            let image = try await finished(name)
            try await wait("guide drawable") { lastSample == image.samples && lastPass == 0 }
            try require(image.samples == 256 && image.width == 1024 && image.height == 576,"Guide camera")
            return image
        }

        let forest = try await openExample("Sunbreak")
        model.select(.fog)
        try require(model.fogMode == "Local","Forest mist")
        try await mark("ForestFog")
        for (key,rgb) in [("absorption",[0.022,0.009,0.002]),("scattering",[0.002,0.005,0.009]),
                          ("emission",[0.002,0.0006,0.0002])] {
            model.fogField(key,rgb)
            try await wait(key) { !model.checkingFog }
            try require(model.fog?[key] as? [Double] == rgb,"Guide fog values")
        }
        model.render()
        let colour = try await finished("Forest colour")
        try require(colour.rgba != forest.rgba && colour.geometry == forest.geometry,"Forest colour passes")
        try await mark("ForestTint")
        for _ in 0..<3 { model.undo() }
        model.select(.fog)
        model.setFogProfile("Billows")
        try await wait("forest density") { !model.checkingFog }
        model.setDensityScale(1.5)
        try await wait("forest scale") { !model.checkingFog }
        model.render()
        let shaped = try await finished("Forest density")
        try require(model.fogProfile == "Billows" && shaped.rgba != forest.rgba &&
                    shaped.geometry == forest.geometry,"Forest grid passes")
        try await mark("ForestDensity")
        model.setFogMode("Off")
        try await wait("forest clearing") { !model.checkingFog }
        model.render()
        let clear = try await finished("Forest clarity")
        try require(clear.rgba != shaped.rgba && model.canCompare,"Forest comparison")
        model.comparing = true
        model.panel = .render
        try await mark("ForestCompare")
        model.comparing = false

        let lake = try await openExample("Alpenglow")
        guard let sail = model.shot.instances.indices.first(where:{ model.objectName($0) == "Mainsail" }) else {
            throw AppError("Missing mainsail")
        }
        model.select(.object(sail))
        try await mark("LakeSelection")
        model.panel = .render
        model.showRight = false
        model.explore()
        try await wait("lake explore") { model.viewImage?.samples == 256 }
        let initial = model.viewImage
        model.moveView(["yaw":0.1])
        try await wait("lake orbit") { model.canUndoView && model.viewImage !== initial && model.viewImage?.samples == 256 }
        try require(model.viewUndoTitle == "Undo Orbit","Lake orbit history")
        try await mark("LakeExplore")
        model.leaveView()
        model.showRight = true
        model.panel = .render
        try await settle()
        model.showPresets(save:true)
        try await wait("save preset sheet") { model.savingPreset && app.window.attachedSheet?.firstResponder is NSTextView }
        guard let sheet = app.window.attachedSheet, let editor = sheet.firstResponder as? NSTextView else {
            throw AppError("Missing preset name field")
        }
        editor.insertText("Lake proofs",replacementRange:NSRange(location:0,length:0))
        try await settle()
        try await mark("LakeSavePreset \(sheet.windowNumber)")
        let submit = NSEvent.keyEvent(with:.keyDown,location:.zero,modifierFlags:[],
            timestamp:ProcessInfo.processInfo.systemUptime,windowNumber:sheet.windowNumber,context:nil,
            characters:"\r",charactersIgnoringModifiers:"\r",isARepeat:false,keyCode:36)!
        NSApp.postEvent(submit,atStart:false)
        try await wait("save current preset") { !model.savingPreset }
        try require(model.presetLibrary.saved.contains { $0.name == "Lake proofs" && $0.matches(model.shot) },
                    "Missing lake preset")
        try await settle()
        try await mark("LakePresets \(sheet.windowNumber)")
        model.presetSheet = false
        try await wait("dismiss lake presets") { app.window.attachedSheet == nil }
        try await save("Lake",.png)
        try await mark("LakeExportTime")
        model.fit()
        model.toggleRegion()
        model.setRegion(FilmBox(x:600,y:202,width:160,height:160))
        model.changeQuality { $0.custom = true; $0.samples = 512; $0.scale = 2; $0.noise = 0 }
        model.render()
        try await wait("lake detail") { !model.rendering && model.region.result != nil }
        guard let region = model.region.result?.image else { throw AppError("Missing lake detail") }
        try require(region.width == 320 && region.height == 320 && region.samples == 512 &&
                    model.frame === lake,"Lake detail changed full film")
        try await mark("LakeRegion")
        model.toggleRegion()
        model.edit(scene:false) { $0.options["spp"] = 1024 }
        model.render()
        try await wait("lake sampling") { model.rendering && model.preview != nil && model.samples >= 64 }
        try await mark("LakeProgress")
        _ = try await finished("Lake final")
        print("Gallery guide controls PASS")
    }
}
