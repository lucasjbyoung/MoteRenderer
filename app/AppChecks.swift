import AppKit

// Exercise the real window, worker and Metal drawable in an isolated launch.
// The harness supplies an empty scratch directory and an original USD fixture.
@MainActor final class AppChecks {
    let app: AppDelegate
    let folder: URL
    var model: Workspace { app.model }
    var lastPass: UInt32?
    var lastSample = 0
    var firstPresentation: Double?
    init(app: AppDelegate, folder: URL) { self.app = app; self.folder = folder }
    func require(_ condition:Bool,_ context:String) throws {
        if !condition { throw AppError(context) }
    }
    func wait(_ reason:String,until ready:()->Bool) async throws {
        let deadline = Date().addingTimeInterval(30)
        while !ready() {
            if let error = model.error { throw AppError(reason+" • "+error) }
            try require(Date() < deadline,"Timed out waiting for "+reason)
            try await Task.sleep(nanoseconds:5_000_000)
        }
    }
    func click(_ x:Double,_ y:Double) {
        let window = app.window!
        for kind in [NSEvent.EventType.leftMouseDown,.leftMouseUp] {
            let event = NSEvent.mouseEvent(with:kind,location:NSPoint(x:x,y:window.frame.height-y),
                modifierFlags:[],timestamp:ProcessInfo.processInfo.systemUptime,windowNumber:window.windowNumber,
                context:nil,eventNumber:0,clickCount:1,pressure:1)!
            NSApp.postEvent(event,atStart:false)
        }
    }
    func film(in view:NSView) -> FilmView? {
        if let film = view as? FilmView { return film }
        for child in view.subviews {
            if let match = film(in:child) { return match }
        }
        return nil
    }
    func settle() async throws {
        try await Task.sleep(nanoseconds:120_000_000)
        app.window.contentView?.layoutSubtreeIfNeeded()
    }
    func finished(_ name:String) async throws -> MRImage {
        try await wait(name) { model.phase == "Render complete" && !model.rendering }
        guard let result = model.completed else { throw AppError("Missing frame "+name) }
        let image = result.image
        try require(image.samples == result.shot.spp && image.width == result.shot.width &&
                    image.height == result.shot.height,"Unexpected frame size")
        if result.shot.backend == "metal" { try require(image.gpuMilliseconds > 0,"No GPU timing") }
        let first = (model.firstPreview ?? 0)*1000
        print(String(format:"RENDER %@ %lux%lu %lu spp preview %.2f ms GPU %.2f ms total %.2f ms",
                     name,image.width,image.height,image.samples,first,image.gpuMilliseconds,result.elapsed*1000))
        return image
    }
    func save(_ name:String,_ type:Output) async throws {
        let url = folder.appendingPathComponent(name+"."+type.rawValue)
        model.save(type,to:url)
        try await wait("export "+name) { !model.saving }
        try require(model.lastExport == url,"Failed to export "+name)
    }
    func mark(_ name:String) async throws {
        try await Task.sleep(nanoseconds:130_000_000)
        print("CHECK",name)
        fflush(stdout)
        // Optional screenshots are taken by the local developer, outside CI.
        if ProcessInfo.processInfo.environment["MOTE_CAPTURE"] == "1" {
            try await Task.sleep(nanoseconds:950_000_000)
        }
    }
    func exercise() async throws {
        let opened = Date()
        model.presented = { [weak self] n,channel in
            guard let self else { return }
            self.lastSample = n
            self.lastPass = channel
            if self.firstPresentation == nil { self.firstPresentation = Date().timeIntervalSince(opened) }
        }
        let demo = try await finished("Atelier")
        try require(model.exampleName == "Atelier" && model.firstPreview != nil,"Missing example preview")
        try await wait("Metal drawable") { lastSample == demo.samples }
        print(String(format:"First drawable after open %.2f ms",firstPresentation!*1000))
        try await mark("Atelier")
        try await save("atelier",.rgba)
        // Exercise actual hit testing on the header and the scene outline.
        click(201,28)
        try await wait("collapse sidebar") { !model.showLeft }
        try await settle()
        click(201,28)
        try await wait("open sidebar") { model.showLeft }
        try await settle()
        click(85,126)
        try await wait("camera inspector") { model.panel == .camera }
        // Click the vase at its projected centre, independent of window size.
        try await settle()
        guard let surface = film(in:app.window.contentView!) else { throw AppError("Missing image view") }
        let rect = surface.convert(surface.bounds,to:nil)
        click(rect.minX+0.37*rect.width,app.window.frame.height-rect.midY)
        try await wait("vase picking") { model.selection == .object(5) }
        try await mark("Selection")
        model.pass = .normals
        try await wait("normals") { lastPass == 1 }
        model.zoomPixels()
        app.appearance()
        try await mark("Light")
        for layer in [Pass.depth,.objects,.materials,.beauty] {
            model.pass = layer
            try await wait(layer.title) { lastPass == UInt32(layer.rawValue) }
        }
        app.appearance()
        model.fit()
        model.open(Workspace.example("Studio"))
        _ = try await finished("Studio")
        model.live = false
        model.toggleVisibility(1)
        try require(model.shot.instances[1]["mask"] as? Int == 0,"Visibility edit")
        model.undo()
        try require(model.shot.instances[1]["mask"] == nil && !model.modified,"Visibility undo")
        model.edit { $0.scene["width"] = 640; $0.scene["height"] = 480 }
        model.undo()
        try require(model.shot.width == 160 && !model.modified && model.canRedo,"Undo failed")
        model.undo(true)
        try require(model.shot.width == 640 && model.modified,"Redo failed")
        model.render()
        let studio = try await finished("Baseline")
        try await save("baseline",.rgba)
        try await save("baseline",.png)
        if MREngine.hasEXR() { try await save("baseline",.exr) }
        try studio.geometry!.write(to:folder.appendingPathComponent("baseline.geom"))
        model.edit(scene:false) { $0.options["spp"] = 65536 }
        model.render()
        try await wait("partial render") { model.preview != nil && model.samples > 0 }
        try await mark("Progress")
        let stop = Date()
        model.cancel()
        try await wait("cancellation") { !model.rendering }
        try require(model.phase == "Cancelled" && model.frame === studio,"Partial image replaced completed frame")
        print(String(format:"Cancelled after %d spp in %.2f ms",model.samples,-stop.timeIntervalSinceNow*1000))
        // Replace an active render with two edits inside the debounce interval.
        model.render()
        try await wait("second partial render") { model.preview != nil }
        model.live = true
        let changed = Date()
        model.edit(scene:false) { $0.options["spp"] = 32 }
        model.edit { shot in
            var camera = shot.camera
            camera["shift"] = [0.21,-0.12]
            shot.scene["camera"] = camera
        }
        let edited = try await finished("Edit")
        print(String(format:"Edit through completion %.2f ms",-changed.timeIntervalSinceNow*1000))
        try require(model.canCompare && model.previous?.image === studio && edited.rgba != studio.rgba,"History mismatch")
        model.comparing = true
        model.exposure = 0.7
        try await mark("Compare")
        try await save("edited",.mote)
        try await save("edited",.rgba)
        try require(!model.modified,"Save did not clear unsaved state")
        let editedURL = folder.appendingPathComponent("edited.mote")
        model.open(editedURL)
        let replay = try await finished("Reopen")
        try require(replay.rgba == edited.rgba && replay.geometry == edited.geometry,"Reopen changed the film")
        let bad = folder.appendingPathComponent("broken.mote")
        try Data("{}".utf8).write(to:bad)
        model.open(bad)
        try await wait("invalid scene") { model.error != nil }
        try require(model.source == editedURL && model.completed?.image === replay,"Invalid open replaced the document")
        model.error = nil
        model.live = false
        model.edit {
            $0.options["backend"] = "cpu"; $0.options["spp"] = 4
            $0.scene["width"] = 160; $0.scene["height"] = 120
        }
        model.render()
        _ = try await finished("CPU")
        try await save("cpu",.rgba)
        model.edit(scene:false) {
            $0.options["backend"] = "metal"; $0.options["aovs"] = "none"
            $0.options["spp"] = 64; $0.options["seed"] = 97
            $0.options["noise_permille"] = 50; $0.options["sampler"] = "independent"
        }
        model.render()
        let adaptive = try await finished("Adaptive")
        try require(adaptive.geometry == nil,"Unexpected geometry film")
        try await save("adaptive",.rgba)
        for name in ["Inlay","Jade","Orbit"] {
            model.open(Workspace.example(name))
            _ = try await finished(name)
        }
        let layered = folder.appendingPathComponent("glaze.mote")
        if FileManager.default.fileExists(atPath:layered.path) {
            model.open(layered)
            _ = try await finished("Glaze")
            try await save("glaze",.rgba)
        }
        if Workspace.hasUSD {
            model.open(folder.appendingPathComponent("studio.usda"))
            _ = try await finished("USD")
            try await save("usd",.rgba)
        }
    }
    func run() async {
        do {
            try require(folder.lastPathComponent.hasPrefix("mote-app-"),"Expected test scratch directory")
            try await exercise()
            print("Mote app PASS")
            fflush(stdout)
            NSApp.terminate(nil)
        } catch {
            print("App check failed",error.localizedDescription)
            fflush(stdout)
            exit(1)
        }
    }
}
