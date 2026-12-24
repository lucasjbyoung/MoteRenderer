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
        if let film = view as? FilmView, film.workspace != nil { return film }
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
    func checkFreeView() async throws {
        let film = model.completed!.image
        let begin = Date()
        app.explore()
        try await wait("free view") { model.viewImage?.samples == 32 }
        let initial = model.viewImage!
        print(String(format:"Free view entry %.2f ms, %lux%lu",-begin.timeIntervalSinceNow*1000,initial.width,initial.height))
        let pose = model.viewPose!
        guard let surface = self.film(in:app.window.contentView!) else { throw AppError("Missing free view") }
        let rect = surface.convert(surface.bounds,to:nil)
        for kind in [NSEvent.EventType.leftMouseDown,.leftMouseDragged,.leftMouseUp] {
            let offset = kind == .leftMouseDown ? 0.0 : 38.0
            let event = NSEvent.mouseEvent(with:kind,location:NSPoint(x:rect.midX+offset,y:rect.midY),
                modifierFlags:[],timestamp:ProcessInfo.processInfo.systemUptime,windowNumber:app.window.windowNumber,
                context:nil,eventNumber:0,clickCount:1,pressure:1)!
            NSApp.postEvent(event,atStart:false)
        }
        try await wait("orbit drag") { model.viewPose !== pose && model.viewImage?.samples == 2 }
        try require(model.viewImage!.rgba != initial.rgba,"Mouse drag did not move the camera")
        var timings = [Double]()
        for i in 1...10 {
            let previous = model.viewImage
            model.moveView(["yaw":Double(i)*2,"pitch":-6],from:pose,dragging:true)
            try await wait("motion") { model.viewImage !== previous }
            timings.append(model.viewElapsed*1000)
        }
        print(String(format:"Free view 2 spp median %.2f ms", (timings.sorted()[4]+timings.sorted()[5])/2))
        let burst = Date()
        for n in 1...15 {
            model.moveView(["yaw":Double(n),"pan_x":0.08,"dolly":0.92],from:pose,dragging:true)
        }
        try await wait("settled view") { model.viewImage?.samples == 32 && model.viewImage !== initial }
        try require(model.viewImage!.rgba != initial.rgba && model.completed?.image === film && !model.modified,
                    "Free view changed the document")
        print(String(format:"Settled Metal preview %.2f ms",model.viewElapsed*1000))
        let geometry = model.viewImage!.geometry
        try await wait("refined view") { model.viewImage?.samples == 256 && lastSample == 256 }
        print(String(format:"Settled Metal preview through 256 spp presentation %.2f ms",-burst.timeIntervalSinceNow*1000))
        try require(geometry != nil && geometry == model.viewImage!.geometry,"Picking data changed during refinement")
        try model.viewImage!.rgba.write(to:folder.appendingPathComponent("explore.rgba"))
        try await mark("Explore")
        model.resetView()
        try await wait("reset view") { model.viewImage?.samples == 32 }
        try require(model.viewImage!.rgba == initial.rgba,"Reset did not reproduce camera")
        let previous = model.viewImage
        model.frameView()
        try await wait("frame vase") { model.viewImage !== previous }
        try require(model.viewImage?.geometry != nil,"No viewport IDs")
        model.leaveView()
        try require(!model.exploring && model.frame === film && !model.canUndo,"Return replaced render")
    }
    func checkImport() async throws {
        let previous = model.completed!.image
        let bad = folder.appendingPathComponent("broken.3ds")
        try Data([77,77,6,0,0,0]).write(to:bad)
        model.open(bad)
        try await wait("invalid 3DS") { model.importer?.error != nil }
        model.importer = nil
        try await wait("hide invalid importer") { app.window.attachedSheet == nil }
        try require(model.completed?.image === previous,"Bad model replaced the active shot")
        try await settle()
        let source = folder.appendingPathComponent("fold.3ds")
        let begin = Date()
        model.open(source)
        guard let session = model.importer else { throw AppError("Missing conversion sheet") }
        var shown: Double?
        session.presented = { if shown == nil { shown = -begin.timeIntervalSinceNow*1000 } }
        try await wait("3DS preview") { !session.busy }
        guard let result = session.converted else { throw AppError(session.error ?? "No preview") }
        print(String(format:"3DS decode %.2f ms, preview ready %.2f ms",result.elapsed*1000,-begin.timeIntervalSinceNow*1000))
        try require(result.image.gpuMilliseconds > 0 && model.completed?.image === previous,"Unconfirmed import")
        try await wait("visible importer") { app.window.attachedSheet?.isVisible == true }
        try await wait("3DS drawable") { shown != nil }
        print(String(format:"3DS drawable %.2f ms",shown!))
        try await mark("Import")
        session.set("units","cm")
        session.set("scale_mode","divide")
        session.set("view","top")
        try await wait("conversion options") { !session.busy }
        try require(session.converted?.report["metres_per_unit"] as? Double == 0.02 &&
                    session.converted?.image.rgba != result.image.rgba,"Stale preview")
        session.relink(0,to:folder.appendingPathComponent("maps/grid.png"))
        try await wait("relink") { !session.busy }
        let maps = session.converted?.report["maps"] as? [Record]
        try require(maps?.first?["status"] as? String == "relinked","Relink failed")
        session.reset()
        try await wait("reset import") { !session.busy }
        model.accept(session)
        let frame = try await finished("Fold")
        try require(frame.width == 960 && model.objectName(0) == "Fold · Grid","3DS object names")
        try await save("fold",.rgba)
        try await save("baked",.mote)
        model.explore()
        try await wait("3DS free view") { model.viewImage?.samples == 32 }
        let start = model.viewPose!
        let opts:Record = ["frame":"selection","target":0,"yaw":25,"pitch":-12,"pan_x":0.03,"pan_y":-0.04,"dolly":0.92]
        model.moveView(opts,from:start)
        let camera = model.viewPose!.camera
        try require(model.shot.camera["eye"] as? [Double] != camera["eye"] as? [Double],"Isolated view")
        model.leaveView(apply:true)
        try require(model.modified && model.canUndo,"Camera was not committed")
        model.render()
        _ = try await finished("Framed")
        try await save("framed",.rgba)
        try await save("framed",.mote)
        model.undo()
        try require(model.shot.camera["eye"] as? [Double] == result.scene["camera"].flatMap { ($0 as? Record)?["eye"] as? [Double] },"Camera undo")
    }
    func checkKnot() async throws {
        try await wait("dismiss Fold") { app.window.attachedSheet == nil }
        try await settle()
        let source = folder.appendingPathComponent("Knot.3ds")
        let before = try Data(contentsOf:source)
        let start = Date()
        model.open(source)
        guard let session = model.importer else { throw AppError("Missing Knot import") }
        var shown: Double?
        session.presented = { if shown == nil { shown = -start.timeIntervalSinceNow*1000 } }
        try await wait("Knot preview") { !session.busy }
        guard let value = session.converted else { throw AppError(session.error ?? "Missing preview") }
        try require(value.report["triangles"] as? Int == 13248,"Knot mesh count")
        try await wait("Knot drawable") { shown != nil }
        print(String(format:"3DS Knot decode %.2f ms, drawable %.2f ms",value.elapsed*1000,shown!))
        try await mark("Knot")
        model.accept(session)
        _ = try await finished("Knot")
        try await save("Knot",.rgba)
        try require(try Data(contentsOf:source) == before,"Modified 3DS source")
    }
    func checkExchange(_ file:String) async throws {
        try await wait("dismiss previous sheet") { app.window.attachedSheet == nil }
        try await settle()
        let url = folder.appendingPathComponent(file)
        let title = url.deletingPathExtension().lastPathComponent
        let previous = model.completed!.image
        let start = Date()
        model.open(url)
        guard let session = model.importer else { throw AppError("Missing importer for "+file) }
        var shown: Double?
        session.presented = { if shown == nil { shown = -start.timeIntervalSinceNow*1000 } }
        try await wait(file+" preview") { !session.busy }
        guard let result = session.converted else { throw AppError(session.error ?? "Preview failed for "+file) }
        try await wait(file+" presentation") { shown != nil }
        print(String(format:"MODEL %@ decode %.2f ms, drawable %.2f ms",file,result.elapsed*1000,shown!))
        try require(result.image.gpuMilliseconds > 0 && model.completed?.image === previous,"Premature replacement")
        try await mark(title)
        switch url.pathExtension {
        case "obj":
            session.set("normals","smooth")
            session.set("colour_space","srgb")
        case "gltf":
            session.relink(0,to:folder.appendingPathComponent("maps/info.png"))
        default:
            session.set("view","camera")
        }
        try await wait(file+" preview edit") { !session.busy }
        try require(session.error == nil && session.converted?.image.rgba != result.image.rgba,"Missing import effect")
        if url.pathExtension == "gltf" && session.settings["shading"] == "openpbr" {
            session.relink(4096,to:folder.appendingPathComponent("maps/grid A.png"))
            try await wait("Packed relink") { !session.busy }
            let linked = session.converted?.image.rgba
            try require(session.error == nil && linked != nil,"Packed link")
            session.set("shading","native")
            try await wait("Native shading") { !session.busy }
            try require(session.error == nil && linked != session.converted?.image.rgba,"Inactive packed link")
            session.set("shading","openpbr")
            try await wait("Restored shading") { !session.busy }
            try require(session.error == nil && linked == session.converted?.image.rgba,"Lost packed link")
        }
        if url.pathExtension == "glb" {
            try require(session.converted?.report["camera"] as? String == "Elevation","Scene camera")
        }
        session.reset()
        try await wait(file+" reset") { !session.busy }
        try require(session.converted?.image.rgba == result.image.rgba,"Import reset changed preview")
        model.accept(session)
        _ = try await finished(title)
        try await save(title,.rgba)
        try await save(title,.mote)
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
        try await checkFreeView()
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
            if let first = model.importer {
                try await wait("launch preview") { app.window.attachedSheet?.isVisible == true && !first.busy }
                try require(first.converted != nil && model.source == nil,"Unexpected launch document")
                model.importer = nil
                print("Cancelled initial model preview")
            }
            try await exercise()
            try await checkImport()
            try await checkKnot()
            for file in ["Arcade.obj","Cards.gltf","Galleria.glb"] { try await checkExchange(file) }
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
