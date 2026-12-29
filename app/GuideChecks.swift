import AppKit

// Only the isolated --gallery check can request these extra guide captures.
// The reference films have already been saved for CLI and MCP comparison.
extension AppChecks {
    func checkFrameQueue() async throws {
        let live = model.live
        model.live = false
        defer { model.live = live }
        model.edit {
            $0.scene["width"] = 320; $0.scene["height"] = 180
            $0.options["spp"] = 64
        }
        let range = model.frameQueue
        let url = folder.appendingPathComponent("Drift review")
        model.showingRange = true
        try await wait("Range controls") { app.window.attachedSheet != nil }
        guard let window = app.window.attachedSheet else { throw AppError("Missing range sheet") }
        range.start = "1"; range.end = "37"; range.stride = "3"
        range.retries = 1; range.keepGoing = true
        try require(range.count == 13 && range.pages == 2,"Frame pagination")
        range.run(model,at:url,resume:false)
        try await wait("Warm range") { range.done >= 2 || !range.busy }
        try require(range.busy && range.record["eta_ms"] as? Double != nil,"Missing estimate")
        range.stop(afterFrame:true)
        try await wait("Pause") { !range.busy }
        try require(range.canResume && range.failed == 0,"No partial range")
        let partial = range.done
        range.run(model,at:url,resume:true)
        try await wait("Resume") { !range.busy }
        try require(range.done == 13 && range.record["reused"] as? Int == partial &&
                    range.record["retries"] as? Int == 1 && range.error == nil,"Unexpected resume")
        try await Task.sleep(nanoseconds:450_000_000)
        try await mark("RangeQueue \(window.windowNumber)")
        range.review(1)
        try await wait("Contact sheet") { !range.busy }
        guard let png = range.sheet, let image = NSBitmapImageRep(data:png) else { throw AppError("Missing contact sheet") }
        try require(image.pixelsWide == 1232 && image.pixelsHigh == 760,"Review page size")
        try await Task.sleep(nanoseconds:450_000_000)
        try await mark("ContactSheet \(window.windowNumber)")
        range.review(2)
        try await wait("Last page") { !range.busy }
        try require(range.page == 2 && range.sheet != nil && range.sheet != png,"Missing last page")
        range.back()
        try await checkSequenceExport(range,from:url,window:window)
        try await checkMissingFrame(range)
        model.showingRange = false
        try await wait("Dismiss contact sheet") { app.window.attachedSheet == nil }
        print("Drift queue recovered \(partial) frames, 13 total, both review pages PASS")
    }

    private func checkSequenceExport(_ range:FrameQueue,from url:URL,window:NSWindow) async throws {
        range.exportSequence(model)
        guard let export=range.delivery else { throw AppError("Missing sequence export sheet") }
        defer { range.delivery=nil }
        try await wait("Verify image sequence") { !export.busy }
        try require(export.ready && export.formats.contains("tiff"),export.issue ?? "Missing linear export")
        export.pattern="../{frame}"
        try require(!export.ready && export.issue != nil,"Unsafe template accepted")
        export.pattern="Drift.{frame}"; export.consecutive=true; export.firstNumber="1001"
        let names=export.plan?["preview"] as? [Record]
        try require(names?.last?["name"] as? String == "Drift.1013.png","Unexpected sequence preview")
        try await Task.sleep(nanoseconds:500_000_000)
        try await mark("ImageSequence \(window.windowNumber)")
        let dest=folder.appendingPathComponent("Drift frames")
        export.run(model,to:dest)
        try await wait("Publish image sequence") { !export.busy }
        let original=try Data(contentsOf:url.appendingPathComponent("frame-37/frame.png"))
        let saved=try Data(contentsOf:dest.appendingPathComponent("Drift.1013.png"))
        try require(saved == original && model.lastExport == dest && (export.receipt?.seconds ?? 0)>0,
                    "Frame mapping or export receipt")
        export.run(model,to:dest)
        try await wait("Refuse existing folder") { !export.busy }
        try require(export.issue != nil && model.lastExport == dest,"Existing sequence replaced")
        export.format="tiff"; export.consecutive=false
        let linear=folder.appendingPathComponent("Linear frames")
        export.run(model,to:linear)
        try await wait("Publish linear sequence") { !export.busy }
        let image=try Data(contentsOf:linear.appendingPathComponent("Drift.0037.tiff"))
        try require(NSBitmapImageRep(data:image)?.pixelsWide == 320 && model.lastExport == linear,
                    export.issue ?? "Missing linear file")
        print("Sequence preview, renumber, collision and linear export PASS")
    }

    private func checkMissingFrame(_ range:FrameQueue) async throws {
        // Drift has a nonzero pupil. Only the second focus key is physically invalid.
        model.edit { shot in
            var animation = shot.animation!
            let keys:[Record] = [["time":1,"value":5],["time":2,"value":0],["time":3,"value":5]]
            animation["tracks"] = [["path":"/camera/focus","keys":keys] as Record]
            shot.scene["animation"] = animation
        }
        defer { model.undo() }
        range.end = "3"; range.stride = "1"
        let url = folder.appendingPathComponent("Lens failure")
        range.run(model,at:url,resume:false)
        try await wait("Failed frame") { !range.busy }
        try require(range.canResume && range.done == 2 && range.failed == 1 &&
                    range.record["attempts"] as? Int == 4,"Unexpected retry count")
        let reason = range.error
        try require(reason?.contains("Frame 2") == true && reason?.contains("Invalid lens") == true,
                    "Missing frame diagnosis")
        range.review(1)
        try await wait("Partial review") { !range.busy }
        try require(range.sheet != nil && range.error == nil,"Partial review failed")
        range.back()
        try require(range.error == reason,"Review discarded the frame diagnosis")
        range.run(model,at:url,resume:true)
        try await wait("Retry missing") { !range.busy }
        try require(range.record["reused"] as? Int == 2 && range.record["attempts"] as? Int == 2 &&
                    range.error == reason,"Failed frame retry replaced a good frame")
        print("Partial contact sheet, preserved diagnosis and retry PASS")
    }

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
