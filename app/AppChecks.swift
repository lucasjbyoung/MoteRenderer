import AppKit

// Simulate only the drag session. The pasteboard, window and destination are real.
private final class FileDrag: NSObject, NSDraggingInfo {
    var draggingDestinationWindow: NSWindow?
    var draggingLocation = NSPoint.zero
    let draggingPasteboard = NSPasteboard.withUniqueName()
    var draggingSourceOperationMask: NSDragOperation = .copy
    let draggingSequenceNumber = 1
    let draggingSource: Any? = nil
    let draggedImage: NSImage? = nil
    let draggedImageLocation = NSPoint.zero
    var draggingFormation = NSDraggingFormation.default
    var animatesToDestination = false
    var numberOfValidItemsForDrop = 1
    var springLoadingHighlight = NSSpringLoadingHighlight.none
    func resetSpringLoading() {}
    func slideDraggedImage(to:NSPoint) {}
    func enumerateDraggingItems(options:NSDraggingItemEnumerationOptions = [], for:NSView?, classes:[AnyClass],
                                searchOptions:[NSPasteboard.ReadingOptionKey:Any] = [:],
                                using block:(NSDraggingItem,Int,UnsafeMutablePointer<ObjCBool>) -> Void) {}
}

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
        try await wait(name) { !model.checkingFog && model.phase == "Render complete" && !model.rendering }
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
        try require(model.lastExport == url && (model.lastOutput?.seconds ?? 0)>0,"Failed to time "+name)
    }
    func checkTimings(_ image:MRImage) async throws {
        try require(image.librariesCreated == 1 && image.pipelinesCreated == 2 &&
                    image.libraryMilliseconds > 0 && image.pipelineMilliseconds > 0 &&
                    !image.accelerationReused && image.accelerationWallMilliseconds > 0,"Missing first-use timings")
        let board = NSPasteboard.withUniqueName()
        defer { board.releaseGlobally() }
        let report = TimingReport(model.completed!,device:model.deviceName)
        try require(report.copy(to:board) && board.string(forType:.string) == report.text &&
                    report.text.contains("GPU shading") && report.text.contains("2 new") &&
                    !report.text.contains("Import time") && !report.text.contains(Workspace.opening),"Render timing copy")
        print("TIMINGS",report.text.replacingOccurrences(of:"\n",with:" / "))
        try await settle()
        let visible = Set(NSApp.windows.filter(\.isVisible).map(\.windowNumber))
        click(253,app.window.frame.height-17)
        func panel() -> NSWindow? {
            NSApp.windows.first { $0.isVisible && !visible.contains($0.windowNumber) && $0.frame.height > 160 }
        }
        try await wait("timing popover") { panel() != nil }
        try await settle()
        guard let popover = panel() else { throw AppError("Missing timing popover") }
        try await mark("Timings \(popover.windowNumber)")
        popover.close()
        try await wait("close timings") { panel() == nil }
        try require(model.completed?.image === image,"Timings replaced the image")
    }
    func mark(_ name:String) async throws {
        try await Task.sleep(nanoseconds:130_000_000)
        print("CHECK",name)
        fflush(stdout)
        // Optional screenshots are taken by the local developer, outside CI.
        if let capture = ProcessInfo.processInfo.environment["MOTE_CAPTURE"],
           capture == "1" || capture == name.split(separator:" ").first.map(String.init) {
            try await Task.sleep(nanoseconds:950_000_000)
        }
    }
    func historyKey(_ action:String = "Apply Hair",redo:Bool = false,text:Bool = false) async throws {
        // A render or screenshot can finish after another app becomes key.
        // Assert native menu state only once our test window is active.
        try await focusHistoryWindow()
        guard let menu = NSApp.mainMenu, let edit = menu.item(withTitle:"Edit")?.submenu else {
            throw AppError("Missing Edit menu")
        }
        edit.update()
        let label = (redo ? "Redo " : "Undo ") + action
        if !text {
            try require(edit.item(withTitle:label)?.isEnabled == true,"Unavailable " + label + " menu item (key=\(NSApp.keyWindow === app.window) active=\(NSApp.isActive) title=\(model.undoTitle))")
        }
        let z = redo ? "Z" : "z"
        let event = NSEvent.keyEvent(with:.keyDown,location:.zero,modifierFlags:redo ? [.command,.shift] : .command,
            timestamp:ProcessInfo.processInfo.systemUptime,windowNumber:app.window.windowNumber,context:nil,
            characters:z,charactersIgnoringModifiers:z,isARepeat:false,keyCode:6)!
        try require(menu.performKeyEquivalent(with:event),label+" shortcut")
    }
    func checkViewHistory(_ original:MRImage) async throws {
        // The reported case starts with unedited Reeds. An orbit alone
        // must enable Edit > Undo, even with no scene undo stack.
        let inspector = model.showRight
        model.showRight = false
        model.explore()
        try await wait("initial view") { model.viewImage?.samples == 256 }
        let initial = model.viewImage!, camera = model.viewPose!
        try require(!model.canUndo && !model.canRedo && model.shot.materials.count == 2,"Dirty initial view")
        guard let surface = film(in:app.window.contentView!) else { throw AppError("Missing view") }
        let rect = surface.convert(surface.bounds,to:nil)
        let start = Date()
        for (kind,offset) in [(NSEvent.EventType.leftMouseDown,0.0),(.leftMouseDragged,20.0),
                              (.leftMouseDragged,55.0),(.leftMouseUp,55.0)] {
            let event = NSEvent.mouseEvent(with:kind,location:NSPoint(x:rect.midX+offset,y:rect.midY+offset/2),
                modifierFlags:[],timestamp:ProcessInfo.processInfo.systemUptime,windowNumber:app.window.windowNumber,
                context:nil,eventNumber:0,clickCount:1,pressure:1)!
            NSApp.postEvent(event,atStart:false)
        }
        try await wait("Reeds orbit") { model.canUndoView && model.viewImage !== initial && model.viewImage?.samples == 256 }
        let orbit = model.viewImage!, angle = model.viewPose!
        try require(orbit.rgba != initial.rgba && !model.modified && model.undoAction == nil,"Orbit edited the scene")
        let dragTime = -start.timeIntervalSinceNow
        try await mark("OrbitHistory")
        try await focusHistoryWindow()
        let beginUndo = Date()
        try await historyKey("Orbit")
        try require(!model.canUndo && model.canRedo && !model.modified,"A drag must be one action")
        try await wait("orbit undo") { model.viewImage !== orbit && model.viewImage?.samples == 256 }
        let restored = model.viewImage!
        let undoTime = -beginUndo.timeIntervalSinceNow
        try require(restored.rgba == initial.rgba && restored.geometry == initial.geometry &&
                    NSDictionary(dictionary:camera.camera).isEqual(to:model.viewPose!.camera),"Orbit undo changed the image")
        let beginRedo = Date()
        try await historyKey("Orbit",redo:true)
        try await wait("orbit redo") { model.viewImage !== restored && model.viewImage?.samples == 256 }
        try require(model.viewImage?.rgba == orbit.rgba && model.viewImage?.geometry == orbit.geometry &&
                    NSDictionary(dictionary:angle.camera).isEqual(to:model.viewPose!.camera),"Orbit replay changed the image")
        print(String(format:"Free view Reeds 256 spp drag %.2f ms undo %.2f ms redo %.2f ms",
                     dragTime*1000,undoTime*1000,-beginRedo.timeIntervalSinceNow*1000))
        model.moveView(["pan_x":0.02])
        let pan = model.viewPose!
        for scale in [0.95,0.9,0.85] { model.moveView(["dolly":scale],from:pan,dragging:true) }
        model.endViewGesture()
        try await historyKey("Dolly")
        try require(NSDictionary(dictionary:pan.camera).isEqual(to:model.viewPose!.camera),"Pinch did not coalesce")
        try await historyKey("Pan")
        try await historyKey("Orbit")
        model.resetView()
        try require(model.canRedo && !model.canUndo,"No-op reset cleared redo")
        try await historyKey("Orbit",redo:true)
        model.frameView()
        try require(!model.canRedo,"New framing retained stale redo")
        model.resetView()
        try await historyKey("Reset View")
        try await historyKey("Framing")
        try await wait("rapid view changes") { model.viewImage?.rgba == orbit.rgba && model.viewImage?.samples == 256 }
        try require(model.viewImage?.geometry == orbit.geometry,"Rapid view history lost picking")
        for _ in 0..<35 { model.moveView(["yaw":1.0]) }
        for _ in 0..<32 { model.undo() }
        try require(!model.canUndo && model.canRedo,"View history limit")
        model.leaveView()
        model.showRight = inspector
        try require(!model.canUndo && !model.canRedo && !model.modified && model.frame === original,
                    "View history leaked into scene")
        print("Reeds unedited orbit, native undo, redo and exact view history PASS")
    }
    func focusHistoryWindow() async throws {
        // Capturing a background window works, but native menu validation
        // and the field editor require an active, key test window.
        if NSApp.keyWindow !== app.window || !NSApp.isActive {
            app.window.makeKeyAndOrderFront(nil)
            NSApp.activate()
            try await wait("Edit menu key window") { NSApp.keyWindow === app.window && NSApp.isActive }
        }
    }
    func checkTextHistory() async throws {
        let field = NSTextField(frame:NSRect(x:8,y:8,width:100,height:24))
        app.window.contentView?.addSubview(field)
        defer {
            app.window.makeFirstResponder(nil)
            field.removeFromSuperview()
        }
        guard app.window.makeFirstResponder(field), let editor = app.window.firstResponder as? NSTextView else {
            throw AppError("Missing field editor")
        }
        editor.insertText("12",replacementRange:NSRange(location:0,length:0))
        editor.breakUndoCoalescing()
        try require(editor.string == "12" && editor.undoManager?.canUndo == true,"Field did not register text undo")
        try await historyKey(text:true)
        try require(editor.string.isEmpty && model.undoAction == .applyHair(1),"Text undo reached the scene")
        try await historyKey(redo:true,text:true)
        try require(editor.string == "12" && model.undoAction == .applyHair(1),"Text redo reached the scene")
    }
    func checkHairHistory(_ hair: MRImage, original: MRImage) async throws {
        try require(model.undoAction == .applyHair(1),"Missing hair history")
        try await mark("AppliedHair")
        try await focusHistoryWindow()
        try await checkTextHistory()
        model.explore()
        try await wait("free hair") { model.viewImage?.samples == 32 }
        try require(model.viewImage?.rgba == hair.rgba,"Hair in free view")
        let start = model.viewImage
        model.moveView(["yaw":8])
        try await historyKey("Orbit")
        try require(model.undoAction == .applyHair(1) && !model.canUndo && model.canRedo,
                    "View undo reached scene history")
        try await historyKey("Orbit",redo:true)
        try await wait("orbit hair") { model.viewImage !== start && model.viewImage?.samples == 256 }
        let orbit = model.viewImage, pose = model.viewPose
        try await mark("FreeHair")
        // Click the separate Scene row in the fixed inspector footer.
        // It keeps the orbit and its history, even after view shortcuts.
        let sceneButton = NSPoint(x:app.window.frame.width-56,y:app.window.frame.height-110)
        click(sceneButton.x,sceneButton.y)
        try await wait("free undo") { model.viewImage !== orbit && model.viewImage?.samples == 256 }
        let orange = model.viewImage
        try require(model.exploring && !model.modified && model.viewPose === pose &&
                    model.shot.materials.count == 2 && model.redoAction == .applyHair(1) &&
                    model.completed?.image === hair && orange?.rgba != orbit?.rgba,"Free hair undo")
        click(sceneButton.x,sceneButton.y)
        try await wait("free redo") { model.viewImage !== orange && model.viewImage?.samples == 256 }
        try require(model.viewPose === pose && model.viewImage?.rgba == orbit?.rgba &&
                    model.viewImage?.geometry == orbit?.geometry,"Free hair redo lost pose or image")
        // Exercise a second edit during a pending viewport rebuild.
        model.undoScene()
        model.undoScene(true)
        model.undoScene()
        try await wait("rapid history") { model.viewImage?.rgba == orange?.rgba }
        try require(model.undoTitle == "Undo Orbit","Scene undo discarded orbit history")
        model.resetView()
        try await wait("original pose") { model.viewImage?.samples == 32 }
        try require(model.viewImage?.rgba == original.rgba && model.viewImage?.geometry == original.geometry,
                    "Stale preview after rapid undo")
        model.leaveView(apply:true)
        try require(!model.exploring && model.canRedo && !model.canUndo,"Unmoved camera entered history")
        try await historyKey(redo:true)
        // Cmd-Z followed by Cmd-R in the same event cycle, before the
        // replacement viewport has returned its reference camera.
        model.explore()
        try await wait("reopen free hair") { model.viewImage != nil }
        try await historyKey()
        model.render()
        let restored = try await finished("Immediate render after undo")
        try require(restored.rgba == original.rgba && model.canRedo && !model.canUndo,
                    "Immediate render cleared hair redo")
        try await historyKey(redo:true)
        model.render()
        let replay = try await finished("Restore hair")
        try require(replay.rgba == hair.rgba && replay.geometry == hair.geometry,"Immediate render replay")
        print("Reeds Free view undo, redo, orbit, reset and exact replay PASS")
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
            try require(session.camera == 0 && session.converted?.report["selected"] as? Int == 0,"Fitted view default")
            session.set("view","camera")
            try await wait("First camera") { !session.busy }
            let first = session.converted?.image.rgba
            try require(first != nil && session.converted?.report["camera"] as? String == "Product","Missing product shot")
            session.selectCamera(2)
            try require(session.settings["enclosure"] == nil,"Unexpected FBX option in glTF settings")
            try await wait("Second camera") { !session.busy }
            try require(session.converted?.report["camera"] as? String == "Right card" &&
                        session.converted?.image.rgba != first,"Camera selection failed")
            try await mark("SourceCamera")
            session.selectCamera(3)
            try await wait("Finite clip range") { !session.busy }
            let window = session.converted?.scene["camera"] as? Record
            try require(window?["far_clip"] as? Double == 2.25,"Missing far plane")
            session.set("view","perspective")
            try await wait("Restore fitted view") { !session.busy }
            try require(session.camera == 0 && session.converted?.image.rgba == result.image.rgba,"Camera reset")
            try require(session.settings["uv_transform"] == "source","Incorrect placement default")
            session.set("uv_transform","identity")
            try await wait("Identity placement") { !session.busy }
            try require(session.converted != nil && session.converted?.image.rgba != result.image.rgba,"Missing placement effect")
            session.set("uv_transform","source")
            try await wait("Source placement") { !session.busy }
            try require(session.converted?.image.rgba == result.image.rgba,"Failed to restore placement")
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
        if !SurfaceInput.all.isEmpty && file != "Arcade.obj" {
            try await checkSurface(title)
        }
    }
    func checkSurface(_ title:String) async throws {
        let linked = title == "Cards", index = linked ? 0 : 3
        let original = model.completed!.image
        let before = model.shot.materials[index]
        let label = title+"-surface"
        try require(SurfaceInput.all.count == 41 && !model.live,"OpenPBR registry")
        model.select(.material(index))
        let start = Date()
        model.editInput(index,"base_color",[0.06,0.34,0.78])
        model.editInput(index,"base_metalness",0.25)
        model.editInput(index,"specular_roughness",0.58)
        model.editInput(index,"coat_weight",0.65)
        model.editInput(index,"geometry_thin_walled",true)
        model.editInput(index,"geometry_tangent",[1.0,0.0,0.0])
        // Submitting during validation must render the proposed settings.
        model.render()
        try await wait("validate material") { model.surfaceDraft == nil }
        print(String(format:"Surface %@ validation and debounce %.2f ms",title,-start.timeIntervalSinceNow*1000))
        let changed = try await finished(label)
        try require(changed.rgba != original.rgba,"Material edit did not change film")
        try await save(label,.mote)
        try await save(label,.rgba)
        try await mark(linked ? "Mapped" : "Surface")
        let valid = model.shot.materials[index]
        model.editInput(index,"geometry_tangent",[0.0,0.0,0.0])
        try await wait("reject zero axis") { model.error != nil }
        try require(model.completed?.image === changed && NSDictionary(dictionary:valid).isEqual(to:model.shot.materials[index]),
                    "Rejected input changed document")
        model.error = nil
        model.undo()
        try require(NSDictionary(dictionary:before).isEqual(to:model.shot.materials[index]),"Material undo")
        model.undo(true)
        model.editInput(index,"coat_weight",nil)
        try await wait("reset coat") { model.surfaceDraft == nil }
        let inputs = model.shot.materials[index]["inputs"] as! Record
        try require(inputs["coat_weight"] == nil,"Reset changed other inputs")
        model.undo()
        model.undo()
        model.editInput(index,"coat_weight",0.45)
        model.applyPreset(PresetLibrary.factory[0])
        try await wait("material and preset") { model.surfaceDraft == nil }
        let combined = model.shot.materials[index]["inputs"] as! Record
        try require(combined["coat_weight"] as? Double == 0.45 && model.shot.spp == 8,"Lost concurrent edit")
        model.undo(); model.undo()
        try require(NSDictionary(dictionary:before).isEqual(to:model.shot.materials[index]) && model.shot.spp == 32,
                    "Failed to undo concurrent edits")
        model.panel = .render
    }
    func checkPresets() async throws {
        guard let menu = NSApp.mainMenu, let render = menu.item(withTitle:"Render")?.submenu,
              let help = menu.item(withTitle:"Help")?.submenu else { throw AppError("Missing menus") }
        guard let export = menu.item(withTitle:"File")?.submenu?.item(withTitle:"Export")?.submenu else {
            throw AppError("Missing File → Export")
        }
        export.update()
        try require(export.item(withTitle:"PNG…")?.keyEquivalent == "s" &&
                    (MREngine.hasEXR() ? export.item(withTitle:"OpenEXR…")?.keyEquivalent == "e" :
                                         export.item(withTitle:"OpenEXR…") == nil) &&
                    (export.item(withTitle:"USD Scene…") != nil) == Workspace.hasUSD,"Export shortcuts or availability")
        try require(help.item(withTitle:"Mote User Guide") != nil && help.item(withTitle:"Search Guide Online…") != nil,
                    "Missing guide actions")
        if AppDelegate.guideURL.isFileURL {
            let pdf = try Data(contentsOf:AppDelegate.guideURL,options:.mappedIfSafe)
            try require(pdf.starts(with:Data("%PDF-".utf8)),"Invalid bundled guide")
            print("Bundled guide PASS")
        }
        let starter = model.shot
        let current = model.completed!.image
        var shot = starter
        shot.scene["width"] = 192; shot.scene["height"] = 144
        shot.options.merge(["spp":24,"seed":151,"sampler":"independent","depth":8,"min_spp":3,
                            "noise_permille":50,"pilot_spp":8,"hit_order":"stable","light_sampling":"uniform","roulette":4,
                            "format":"all","aovs":"all","filter":"tent","filter_radius":900,
                            "seed_mode":"per_frame"]) { _,new in new }
        let start = Date()
        let preset = try RenderPreset("Evening review",shot:shot,fixedSize:true)
        try model.presetLibrary.save(preset)
        let file = model.presetLibrary.saved[0].url!
        do {
            try model.presetLibrary.save(preset)
            throw AppError("Accepted duplicate preset")
        } catch let e as AppError { try require(e.message == "That name is in use.","Duplicate preset") }
        let reloaded = try RenderPreset(file:file)
        try require(reloaded.matches(shot),"Preset changed during load")
        model.applyPreset(reloaded)
        try require(reloaded.matches(model.shot) && model.modified,"Failed preset edit")
        print(String(format:"Preset write, read and apply %.2f ms",-start.timeIntervalSinceNow*1000))
        render.update()
        guard let save = render.item(withTitle:"Save Render Preset…"),save.isEnabled,
              let manage = render.item(withTitle:"Manage Render Presets…") else { throw AppError("Missing presets") }
        let key = NSEvent.keyEvent(with:.keyDown,location:.zero,modifierFlags:[.command,.shift],
            timestamp:ProcessInfo.processInfo.systemUptime,windowNumber:app.window.windowNumber,context:nil,
            characters:"P",charactersIgnoringModifiers:"P",isARepeat:false,keyCode:35)!
        try require(menu.performKeyEquivalent(with:key),"Save Render Preset shortcut")
        try await wait("save preset sheet") { model.savingPreset && app.window.attachedSheet?.firstResponder is NSTextView }
        guard let sheet = app.window.attachedSheet, let editor = sheet.firstResponder as? NSTextView else {
            throw AppError("Missing preset name field")
        }
        editor.insertText("Studio proofs",replacementRange:NSRange(location:0,length:0))
        try await settle()
        try await mark("SavePreset \(sheet.windowNumber)")
        let submit = NSEvent.keyEvent(with:.keyDown,location:.zero,modifierFlags:[],
            timestamp:ProcessInfo.processInfo.systemUptime,windowNumber:sheet.windowNumber,context:nil,
            characters:"\r",charactersIgnoringModifiers:"\r",isARepeat:false,keyCode:36)!
        NSApp.postEvent(submit,atStart:false)
        try await wait("save current preset") { !model.savingPreset }
        let reopened = PresetLibrary(folder:model.presetLibrary.folder)
        guard let savedCopy = reopened.saved.first(where:{$0.name == "Studio proofs"}) else { throw AppError("Missing preset") }
        try require(savedCopy.matches(model.shot) && savedCopy.settings["width"] == nil,"Saved settings changed")
        try model.presetLibrary.remove(savedCopy)
        print("Save Render Preset shortcut and disk replay PASS")
        model.presetSheet = false
        try await wait("dismiss save sheet") { app.window.attachedSheet == nil }
        try require(model.canShowPresets,"Stale preset sheet")
        render.update()
        render.performActionForItem(at:render.index(of:manage))
        try await wait("preset sheet") { app.window.attachedSheet?.isVisible == true }
        try await settle()
        try await mark("Presets \(app.window.attachedSheet!.windowNumber)")
        model.presetSheet = false
        try await wait("dismiss preset sheet") { app.window.attachedSheet == nil }
        model.undo()
        try require(!model.modified && model.shot.width == starter.width && model.shot.spp == starter.spp,"Preset undo")
        model.undo(true)
        try require(reloaded.matches(model.shot),"Preset redo")
        let broken = folder.appendingPathComponent("broken.motepreset")
        try Data("{\"version\":1}".utf8).write(to:broken)
        do {
            let invalid = try RenderPreset(file:broken)
            model.applyPreset(invalid)
        } catch { }
        try require(reloaded.matches(model.shot) && model.completed?.image === current,"Bad preset replaced active shot")
        model.render()
        _ = try await finished("Preset")
        model.applyPreset(PresetLibrary.factory[0])
        try require(model.shot.spp == 8 && model.shot.width == 192,"Inherited resolution")
        let images = folder.appendingPathComponent("images-only")
        model.saveSet(to:images)
        try await wait("images without source") { !model.saving }
        try require(model.lastExport == images &&
                    !FileManager.default.fileExists(atPath:images.appendingPathComponent("scene.mote").path),
                    "Render set exposed scene without opt-in")
        model.applyPreset(nil)
        let out = folder.appendingPathComponent("render-set")
        model.saveSet(to:out,includeScene:true)
        try await wait("export render set") { !model.saving }
        try require(model.lastExport == out,"Missing render set")
        let exported = try RenderPreset(file:out.appendingPathComponent("render.motepreset"))
        try require(exported.matches(shot),"Export used pending settings")
        model.saveSet(to:out)
        try await wait("reject existing set") { !model.saving }
        try require(model.error != nil,"Replaced an existing render set")
        model.error = nil
        try require(model.shot.width == starter.width && model.shot.spp == starter.spp,"Reset preset")
        let copy = try RenderPreset(preset.name,shot:model.shot,fixedSize:false)
        try model.presetLibrary.save(copy,replace:true)
        try require(model.presetLibrary.saved.first?.size == "Scene size","Preset overwrite")
        try model.presetLibrary.remove(model.presetLibrary.saved[0])
        try require(!FileManager.default.fileExists(atPath:file.path),"Preset removal")
        model.undo(); model.undo(); model.undo()
        try require(!model.modified && model.shot.spp == starter.spp,"Restore original shot")
    }
    func dropAfterParticles(_ url:URL) async throws -> MRImage {
        try await settle()
        guard let root = app.window.contentView as? SceneDropView,
              let surface = film(in:root) else { throw AppError("Missing drop destination or film") }
        let drag = FileDrag()
        drag.draggingDestinationWindow = app.window
        let board = drag.draggingPasteboard
        defer { board.releaseGlobally() }
        let rect = surface.convert(surface.bounds,to:nil)
        drag.draggingLocation = NSPoint(x:rect.midX,y:rect.midY)
        // A child claiming file drops here would hide the destination over the image.
        var target = root.hitTest(root.convert(drag.draggingLocation,from:nil))
        while let view = target, !view.registeredDraggedTypes.contains(.fileURL) { target = view.superview }
        try require(target === root,"File drop intercepted over the film")
        func put(_ urls:[URL]) throws {
            board.clearContents()
            try require(board.writeObjects(urls.map { $0 as NSURL }),"Write file pasteboard")
        }
        for rejected in [[folder.appendingPathComponent("note.txt")],
                         [URL(string:"https://example.invalid/scene.mote")!]] {
            try put(rejected)
            try require(root.draggingEntered(drag).isEmpty && model.dropURL == nil &&
                        !root.performDragOperation(drag),"Accepted invalid drop")
        }
        try put([url,Workspace.example("Studio")])
        drag.numberOfValidItemsForDrop = 2
        drag.draggingSourceOperationMask = .move
        try require(root.draggingEntered(drag).isEmpty,"Offered to move a scene")
        drag.draggingSourceOperationMask = .copy
        try require(root.draggingEntered(drag) == .copy && drag.numberOfValidItemsForDrop == 1 &&
                    model.dropURL == url,"Missing first-file drop hint")
        try await mark("Drop")
        root.draggingExited(drag)
        try require(model.dropURL == nil && model.exampleName == "Particles" && model.selection == .particle(0)
                    && !model.modified && model.canRedo,"Cancelled drag changed Particles")
        let invalid = folder.appendingPathComponent("Invalid scene.mote")
        try Data("{}".utf8).write(to:invalid)
        try put([invalid])
        let previous = model.completed?.image
        try require(root.draggingEntered(drag) == .copy && root.performDragOperation(drag),"Missing validation")
        try await wait("invalid drop") { model.error != nil }
        try require(model.exampleName == "Particles" && model.completed?.image === previous &&
                    model.canRedo && !model.loading,"Invalid drop replaced the document")
        model.error = nil
        try put([url])
        // A live edit or undo can still be rendering when the user drops a file.
        model.render()
        try require(model.rendering,"Particle render was not active")
        lastSample = 0
        try require(root.draggingEntered(drag) == .copy && root.prepareForDragOperation(drag) &&
                    root.performDragOperation(drag),"Rejected scene over Particles")
        root.draggingEnded(drag)
        board.clearContents()
        try await wait("drop opens scene") { model.source == url && !model.loading }
        let result = try await finished(url.lastPathComponent)
        try require(model.dropURL == nil && model.selection == nil && model.panel == .render &&
                    !model.canUndo && !model.canRedo && model.previous == nil,"Stale particle state")
        try await wait("dropped image presented") { lastSample == result.samples && lastPass == 0 }
        try result.rgba.write(to:folder.appendingPathComponent("drop.rgba"))
        try result.geometry!.write(to:folder.appendingPathComponent("drop.geom"))
        print("Mac scene drop after Particles PASS",url.lastPathComponent,model.shot.time)
        return result
    }

    func trackPresentation() {
        let opened = Date()
        model.presented = { [weak self] n,channel in
            guard let self else { return }
            self.lastSample = n
            self.lastPass = channel
            if self.firstPresentation == nil { self.firstPresentation = Date().timeIntervalSince(opened) }
        }
    }

    func exercise() async throws {
        trackPresentation()
        let galleryCheck = CommandLine.arguments.contains("--gallery")
        for name in (galleryCheck ? Workspace.gallery : [Workspace.opening]) {
            if name != Workspace.opening {
                lastSample = 0
                model.open(Workspace.example(name))
                try await wait("gallery switch") { model.exampleName == name && !model.loading }
            }
            let image = try await finished(name)
            try require(model.exampleName == name && model.firstPreview != nil && image.samples == 256 &&
                        image.width == 1024 && image.height == 576,"Missing example preview")
            try await wait("Metal drawable") { lastSample == image.samples && lastPass == 0 }
            try require(NSImage(contentsOf:Workspace.example(name,ext:"png"))?.size.width == 512,
                        "Missing gallery thumbnail")
            if name == Workspace.opening {
                print(String(format:"First drawable after open %.2f ms",firstPresentation!*1000))
                try require(model.objectName(0) == "Cedar 1","Missing tree labels")
            } else if name == "Drift" {
                try require(model.pointOrder.count == 40000 && model.shot.time == 24,"Particle playhead")
            }
            try await mark(name)
            if name == Workspace.opening {
                if galleryCheck { try await checkVoiceSheet() }
                try await checkTimings(image)
            }
            if galleryCheck {
                // Keep interactive timing separate from strict equal-distance hit replay.
                let live = model.live
                model.live = false
                model.edit(scene:false) {
                    $0.options["spp"] = 64
                    $0.options["hit_order"] = "stable"
                }
                model.render()
                let strict = try await finished(name+" stable")
                try require(strict.samples == 64 && strict.geometry != nil,"Stable gallery passes")
                try strict.rgba.write(to:folder.appendingPathComponent(name+".rgba"))
                try strict.geometry!.write(to:folder.appendingPathComponent(name+".geom"))
                model.live = live
            }
        }
        if galleryCheck {
            try await checkFrameQueue()
            if ProcessInfo.processInfo.environment["MOTE_GUIDE_GALLERY"] == "1" {
                try await checkGuideScenes()
            }
            return
        }
        model.open(Workspace.example("Atelier"))
        let demo = try await finished("Atelier")
        try require(model.exampleName == "Atelier" && model.firstPreview != nil,"Missing Atelier preview")
        try await wait("Atelier drawable") { lastSample == demo.samples }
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
        let reused = try await finished("Studio")
        try require(reused.librariesCreated == 0 && reused.pipelinesCreated == 0 &&
                    reused.libraryMilliseconds == 0 && reused.pipelineMilliseconds == 0 &&
                    !reused.accelerationReused,"Shader reuse across scenes")
        model.live = false
        try await checkPresets()
        model.toggleVisibility(1)
        try require(model.shot.instances[1]["mask"] as? Int == 0,"Visibility edit")
        model.render()
        let hidden = try await finished("Visibility")
        try require(hidden.meshesReused && !hidden.accelerationReused && hidden.rgba != reused.rgba &&
                    TimingReport(model.completed!,device:model.deviceName).text.contains("Instance build"),
                    "Instance update rebuilt meshes or kept stale visibility")
        model.undo()
        try require(model.shot.instances[1]["mask"] == nil && !model.modified,"Visibility undo")
        model.edit { $0.scene["width"] = 640; $0.scene["height"] = 480 }
        model.undo()
        try require(model.shot.width == 160 && !model.modified && model.canRedo,"Undo failed")
        model.undo(true)
        try require(model.shot.width == 640 && model.modified,"Redo failed")
        model.render()
        let studio = try await finished("Baseline")
        if ProcessInfo.processInfo.environment["MOTE_FINISH_CHECK"] == "1" {
            model.finishRender()
            guard let session = model.finishing else { throw AppError("Missing finish sheet") }
            try await wait("display view") { !session.busy && app.window.attachedSheet != nil }
            try require(session.ready && session.files["frame.rgba"] == studio.rgba,session.error ?? "Display changed the film")
            session.settings.denoise = "metal"
            session.settings.exposure = 0.5
            session.settings.mix = 75
            try require(!session.ready,"Stale output enabled")
            session.update()
            try await wait("Metal finish") { !session.busy }
            try require(session.ready && session.files["frame.rgba"] != studio.rgba,session.error ?? "Missing filter effect")
            for (name,data) in session.files { try data.write(to:folder.appendingPathComponent("finish-"+name)) }
            try await settle()
            if let view = app.window.attachedSheet?.contentView,
               let bitmap = view.bitmapImageRepForCachingDisplay(in:view.bounds) {
                view.cacheDisplay(in:view.bounds,to:bitmap)
                try bitmap.representation(using:.png,properties:[:])?.write(to:folder.appendingPathComponent("finish-sheet.png"))
            }
            model.finishing = nil
            try await wait("close finishing sheet") { app.window.attachedSheet == nil }
            try require(model.completed?.image === studio,"Finish replaced the source")
            print("Finish preview, Metal, save data and unchanged source PASS")
        }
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
        // Exercise both buttons on the actual interruption sheet.
        model.render()
        try await wait("render before exploring") { model.preview != nil }
        for choice in [0,1] {
            model.explore()
            try await wait("interruption sheet") { self.app.window.attachedSheet?.isVisible == true }
            guard let prompt = model.interruption else { throw AppError("Expected render confirmation") }
            try await settle()
            prompt.buttons[choice].performClick(nil)
            try await wait("interruption decision") { model.interruption == nil }
            if choice == 0 {
                try require(model.rendering && !model.exploring && model.preview != nil,"Keep Rendering stopped the job")
            }
        }
        let switchTime = Date()
        try await wait("interrupted view") { model.viewImage != nil }
        print(String(format:"Free view after interruption %.2f ms",-switchTime.timeIntervalSinceNow*1000))
        model.leaveView()
        try require(!model.rendering && model.phase == "Cancelled" && model.frame === studio &&
                    model.shot.spp == 65536,"Interrupted render displaced the last film or settings")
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
        try require(!TimingReport(model.completed!,device:model.deviceName).text.contains("GPU"),"CPU reported GPU time")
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
        model.open(Workspace.example("Motion"))
        let start = try await finished("Motion")
        guard let exports = NSApp.mainMenu?.item(withTitle:"File")?.submenu?.item(withTitle:"Export")?.submenu,
              let regionMenu = exports.item(withTitle:"Region")?.submenu else { throw AppError("Missing export groups") }
        exports.update()
        regionMenu.update()
        try require(["PNG…","Linear RGBA32F…","Render Range…","Render Set…"].allSatisfy {
            exports.item(withTitle:$0)?.isEnabled == true
        } && regionMenu.items.count == (MREngine.hasEXR() ? 3 : 2) && regionMenu.items.allSatisfy { !$0.isEnabled },
                    "Full-frame export readiness")
        try await settle()
        let slider = model.testSlider
        try require(slider.width > 50,"Missing slider")
        let window = app.window!
        func point(_ kind:NSEvent.EventType,_ x:Double) {
            let location = NSPoint(x:slider.minX+x,y:window.frame.height-slider.midY)
            let event = NSEvent.mouseEvent(with:kind,location:location,modifierFlags:[],
                timestamp:ProcessInfo.processInfo.systemUptime,windowNumber:window.windowNumber,
                context:nil,eventNumber:0,clickCount:1,pressure:1)!
            NSApp.postEvent(event,atStart:false)
        }
        point(.leftMouseDown,9)
        var live = Set<Data>()
        for i in 1...24 {
            point(.leftMouseDragged,9+(slider.width-18)*Double(i)/32)
            try await Task.sleep(nanoseconds:20_000_000)
            if model.scrubbing, let image = model.scrubImage, image.samples == 2 { live.insert(image.rgba) }
        }
        point(.leftMouseUp,9+(slider.width-18)*0.75)
        try await wait("slider release") { !model.scrubbing && self.model.shot.time > 1 }
        _ = try await finished("Slider release")
        try require(live.count>1 && model.shot.time>30,"No live images during slider drag")
        print("Slider changed on drag",live.count,"images before release at",model.shot.time)
        let beginScrub = Date()
        var previews = Set<Data>()
        var presented = 0
        let original = model.presented
        model.presented = { samples,pass in
            original?(samples,pass)
            if samples == 2 && pass == 0 { presented += 1 }
        }
        for i in 1...80 {
            model.seek(Double(2+i%46),scrubbing:true)
            try require(model.completed == nil && model.frame != nil && model.scrubbing,"Blank or stale film during drag")
            try await Task.sleep(nanoseconds:8_000_000)
            if let image = model.scrubImage, image.samples == 2 {
                try require(image.width <= 480 && image.height <= 480 && image.geometry == nil,"Scrub budget")
                previews.insert(image.rgba)
            }
        }
        exports.update()
        try require(exports.item(withTitle:"PNG…")?.isEnabled == false &&
                    exports.item(withTitle:"Render Range…")?.isEnabled == false,"Stale export during drag")
        model.presented = original
        try require(previews.count >= 2 && presented >= 2,"No live scrub on the Metal drawable")
        print(String(format:"Scrub 80 updates in %.1f ms, %d distinct previews, %d presentations PASS",
                     -beginScrub.timeIntervalSinceNow*1000,previews.count,presented))
        model.seek(11,scrubbing:true)
        model.seek(25,scrubbing:true)
        model.endScrub()
        try require(model.completed == nil && !model.scrubbing,"Stale film on scrub")
        let quarter = try await finished("Motion 25")
        try require(start.rgba != quarter.rgba && model.completed?.shot.time == 25,"Playhead and frame drift")
        try await mark("Motion")
        let dest = folder.appendingPathComponent("motion-range")
        for resume in [false,true] {
            var answer:Result<Record,Error>?
            model.renderRange(["start":1,"end":25,"step":24,"limit":1],to:dest,resume:resume,job:MRJob(),pause:MRJob(),
                              progress:{ _ in },completion:{ answer = $0 })
            try await wait("sequence") { answer != nil }
            let report = try answer!.get()
            try require(report["state"] as? String == (resume ? "complete" : "paused"),"Resume state")
        }
        let film = try Data(contentsOf:dest.appendingPathComponent("frame-25/frame.rgba"))
        let matte = try Data(contentsOf:dest.appendingPathComponent("frame-25/frame.geom"))
        try require(film == quarter.rgba && matte == quarter.geometry,"Resumed frame differs from playhead")
        print("Mac sequence pause, resume, scrub and geometry PASS")
        model.edit { shot in
            var animation = shot.animation!
            animation["shutter"] = ["open":-0.25,"close":0.25,"slices":4,"pattern":"midpoint"] as Record
            shot.scene["animation"] = animation
            shot.options["filter"] = "tent"; shot.options["filter_radius"] = 900
            shot.options["seed_mode"] = "per_frame"; shot.options["aovs"] = "motion"
        }
        model.render()
        let motion = try await finished("Shutter")
        try require(motion.rgba != quarter.rgba && motion.geometry == quarter.geometry,"Shutter picking changed")
        try await save("shutter",.rgba)
        let shutterSet = folder.appendingPathComponent("shutter-set")
        model.saveSet(to:shutterSet)
        try await wait("Motion export") { !model.saving }
        try require(model.lastExport == shutterSet,"Motion export")
        model.open(Workspace.example("Particles"))
        let before = try await finished("Particles")
        try require(model.pointOrder == [1,3,2,0,4] && model.triangleCount == 2,"Point order or count")
        model.pick(5)
        try require(model.selection == .particle(0),"Point picking")
        model.editPoint(0,"radii",0.45)
        model.render()
        let after = try await finished("Particle edit")
        try require(before.rgba != after.rgba && before.geometry != after.geometry,"Particle radius edit")
        model.undo()
        model.render()
        let restored = try await finished("Particle undo")
        try require(before.rgba == restored.rgba && before.geometry == restored.geometry,"Particle undo")
        model.editPrimitive(1,"disc")
        model.render()
        let discs = try await finished("Shared shape")
        try require(before.rgba != discs.rgba && before.geometry != discs.geometry,"Shared shape edit")
        model.undo()
        model.render()
        let spheres = try await finished("Shape undo")
        try require(before.rgba == spheres.rgba && before.geometry == spheres.geometry,"Shape undo")
        let drops = try FileManager.default.contentsOfDirectory(at:folder.appendingPathComponent("Drop scenes"),
                                                                includingPropertiesForKeys:nil,options:.skipsHiddenFiles)
        try require(drops.count == 1,"Expected one scene for drop test")
        if let flag = drops.first {
            let centre = try await dropAfterParticles(flag)
            model.edit { $0.options["aovs"] = "motion" }
            model.seek(2.5)
            let half = try await finished(flag.lastPathComponent + " 2.5")
            try require(centre.rgba != half.rgba && centre.geometry != half.geometry,"Deformed surface did not move")
            let set = folder.appendingPathComponent("pennant-set")
            model.saveSet(to:set)
            try await wait("Deformation export") { !model.saving }
            try require(model.lastExport == set,"Deformation export")
        }
        model.open(Workspace.example("Plume"))
        let feather = try await finished("Plume")
        try require(model.exampleName == "Plume" && model.shot.spp == 32 &&
                    model.segmentCount == 4172 && model.triangleCount == 2,"Strand example")
        try await save("plume",.rgba)
        try feather.geometry!.write(to:folder.appendingPathComponent("plume.geom"))
        model.pick(2)
        try require(model.selection == .object(1),"Strand picking")
        try await mark("Plume")
        model.editStrandWidth(1,1.65)
        model.render()
        let thick = try await finished("Plume width")
        try require(thick.rgba != feather.rgba && thick.geometry != feather.geometry,"Strand width did not change the image")
        try await save("thicker",.mote)
        try await save("thicker",.rgba)
        model.undo()
        model.render()
        let undoWidth = try await finished("Plume undo")
        try require(undoWidth.rgba == feather.rgba && undoWidth.geometry == feather.geometry,"Strand undo")
        model.open(folder.appendingPathComponent("reeds.mote"))
        let reeds = try await finished("Reeds")
        try await checkViewHistory(reeds)
        let pixels = reeds.geometry!.withUnsafeBytes { bytes in
            stride(from:0,to:bytes.count,by:32).filter { offset in
                bytes.loadUnaligned(fromByteOffset:offset+16,as:UInt32.self)==2 &&
                bytes.loadUnaligned(fromByteOffset:offset+24,as:UInt32.self)==4
            }
        }
        try require(!pixels.isEmpty && model.segmentCount == 6,"Missing Reeds geometry")
        try await settle()
        guard let display = self.film(in:app.window.contentView!) else { throw AppError("Missing Reeds view") }
        let region = display.convert(display.bounds,to:nil)
        let pixel = pixels[pixels.count/2]/32
        let u = (Double(pixel%Int(reeds.width))+0.5)/Double(reeds.width)
        let v = (Double(pixel/Int(reeds.width))+0.5)/Double(reeds.height)
        click(region.minX+u*region.width,app.window.frame.height-region.maxY+v*region.height)
        try await wait("Reeds picking") { model.selection == .object(1) }
        try require(model.strandPick?.index == 1 && model.strandPick?.segment == 1 &&
                    model.strandPick?.id == 19 && model.strandPick?.root == [0.5,0.5],"Strand identity and UV")
        try await mark("Reeds")
        model.useHair(1)
        model.render()
        let dyed = try await finished("Reeds hair")
        try require(dyed.rgba != reeds.rgba && model.materialKind(2) == "Hair" &&
                    model.shot.instances[1]["material"] as? Int == 2,"Apply hair to Reeds")
        try await checkHairHistory(dyed,original:reeds)
        try await save("dyed",.mote)
        try await save("dyed",.rgba)
        model.select(.material(2))
        try await historyKey()
        try require(model.selection == nil && model.shot.materials.count == 2,"Undo applied hair")
        model.render()
        let undone = try await finished("Undo hair")
        try require(undone.rgba == reeds.rgba && undone.geometry == reeds.geometry,"Hair undo changed Reeds")
        model.open(Workspace.example("Tresses"))
        _ = try await finished("Tresses")
        try require(model.shot.spp == 32 && model.segmentCount == 16200,"Hair example")
        model.select(.material(0))
        try await mark("Tresses")
        try await save("tresses",.rgba)
        model.select(.object(0))
        try require(model.strandPick == nil,"Stale strand picking")
        model.open(Workspace.example("Tidepool"))
        let glass = try await finished("Tidepool")
        try require(model.shot.spp == 256 && model.objectName(2) == "Pearl","Tidepool example")
        model.select(.material(1))
        try await mark("Tidepool")
        try await save("tidepool",.rgba)
        model.edit { shot in
            var materials = shot.materials
            materials[1]["ior"] = 1.52
            shot.scene["materials"] = materials
        }
        try require(model.interiors == nil,"Stale interior readout after IOR change")
        model.render()
        let matched = try await finished("Matched glass")
        try require(glass.rgba != matched.rgba && glass.geometry == matched.geometry,"Index changed the wrong pass")
        try await save("matched",.rgba)
        try await save("matched",.mote)
        model.open(Workspace.example("Stillwater"))
        _ = try await finished("Stillwater")
        let interfaces = model.interiors?["boundaries"] as? [Record] ?? []
        let lagoon = interfaces.first { $0["instance"] as? Int == 2 }
        try require(model.interiors?["camera_instance"] as? Int == 0 &&
                    lagoon?["outside_instance"] as? Int == 1 &&
                    lagoon?["shape"] as? String == "convex_mesh","Crystal around Lagoon")
        try require(abs((lagoon?["outside_ior"] as? Double ?? 0)-1.52) < 1e-6 &&
                    abs((lagoon?["inside_ior"] as? Double ?? 0)-1.33) < 1e-6,"Stillwater indices")
        model.select(.object(1))
        try await mark("Stillwater")
        try await save("stillwater",.rgba)
        model.open(Workspace.example("Solstice"))
        let mist = try await finished("Solstice")
        model.select(.fog)
        try require(model.fogMode == "Local" && model.mediumStats?["eye_in_fog"] as? Bool == false,"Fog region")
        try await mark("Solstice")
        try await save("solstice",.rgba)
        try await checkRegion(mist)
        model.setFogMode("Global")
        try await wait("global preflight") { !model.checkingFog }
        model.render()
        let atmosphere = try await finished("Global fog")
        try require(model.fogMode == "Global" && model.mediumStats?["eye_in_fog"] as? Bool == true &&
                    model.interiors?["model"] as? String == "containment" &&
                    atmosphere.geometry == mist.geometry && atmosphere.rgba != mist.rgba,"Global around glass")
        model.select(.fog)
        try await mark("GlobalFog")
        try await save("global-fog",.rgba)
        try await save("global-fog",.mote)
        model.undo()
        model.render()
        let local = try await finished("Undo global")
        try require(model.fogMode == "Local" && mist.rgba == local.rgba,"Undo global changed local fog")
        model.select(.fog)
        model.fogField("extinction",0.0)
        model.render()
        try await wait("fog preflight") { !model.checkingFog }
        let clear = try await finished("Clear")
        try require(mist.rgba != clear.rgba && mist.geometry == clear.geometry,"Fog changed the wrong pass")
        try await save("clear",.rgba)
        try await save("clear",.mote)
        model.undo()
        model.render()
        let fogAgain = try await finished("Fog undo")
        try require(mist.rgba == fogAgain.rgba && model.fogMode == "Local","Undo fog changed the film")
        model.select(.fog)
        let channels:[(String,[Double])] = [
            ("absorption",[0.24,0.08,0.02]), ("scattering",[0.02,0.05,0.09]), ("emission",[0.11,0.032,0.008])]
        for (field,rgb) in channels {
            model.fogField(field,rgb)
            try await wait(field) { !model.checkingFog }
            try require(model.fog?[field] as? [Double] == rgb,"Fog coefficient")
        }
        model.render()
        let colour = try await finished("Coloured fog")
        try require(colour.rgba != mist.rgba && colour.geometry == mist.geometry,"RGB fog passes")
        try await mark("ColourFog")
        try await save("colour-fog",.mote)
        try await save("colour-fog",.rgba)
        for _ in channels { model.undo() }
        model.render()
        let restoredFog = try await finished("Restore grey fog")
        try require(restoredFog.rgba == mist.rgba,"RGB fog undo")
        model.select(.fog)
        model.setFogProfile("Bank")
        try await wait("bank") { !model.checkingFog }
        try require(model.fogProfile == "Bank","Density selection")
        model.setFogProfile("Billows")
        try await wait("billows") { !model.checkingFog }
        model.setDensityScale(1.5)
        model.render()
        let shaped = try await finished("Billows")
        try require(shaped.rgba != mist.rgba && shaped.geometry == mist.geometry,"Density changed geometry")
        try require(model.fogProfile == "Billows" && model.fogDensity?["scale"] as? Double == 1.5,"Grid controls")
        try await mark("Density")
        try await save("billows",.mote)
        try await save("billows",.rgba)
        model.setFogProfile("Wisps")
        model.render()
        let wisps = try await finished("Wisps")
        let info = model.mediumStats?["density"] as? Record
        try require(model.fogStorage == "Auto" && info?["layout"] as? String == "dense" &&
                    info?["render_bytes"] as? Int == 1048576 && wisps.rgba != shaped.rgba && wisps.geometry == shaped.geometry,
                    "Automatic tile choice")
        model.setFogStorage("Dense")
        model.render()
        let dense = try await finished("Dense wisps")
        try require((model.mediumStats?["density"] as? Record)?["render_bytes"] as? Int == 1048576 &&
                    dense.rgba == wisps.rgba && dense.geometry == wisps.geometry,"Dense replay")
        model.setFogStorage("Sparse")
        model.render()
        let sparse = try await finished("Sparse wisps")
        try require((model.mediumStats?["density"] as? Record)?["render_bytes"] as? Int == 172032 &&
                    sparse.rgba == dense.rgba && sparse.geometry == dense.geometry,"Sparse replay")
        try await mark("Wisps")
        try await save("wisps",.mote)
        try await save("wisps",.rgba)
        let angles:[Double] = [12,-25,18]
        model.setFogRotation(angles)
        model.render()
        let tilted = try await finished("Rotated fog")
        try require(model.mediumStats?["rotation"] as? [Double] == angles &&
                    tilted.rgba != sparse.rgba && tilted.geometry == sparse.geometry,"Rotated glass scene")
        try await mark("FogRotation")
        try await save("rotated",.mote)
        try await save("rotated",.rgba)
        model.setFogRotation([0,0,0])
        model.render()
        let reset = try await finished("Reset fog rotation")
        try require(model.fog?["rotation"] == nil && reset.rgba == sparse.rgba &&
                    reset.geometry == sparse.geometry,"Rotation reset")
        model.undo()
        try require(model.fogRotation == angles,"Rotation reset undo")
        model.undo()
        try require(model.fogRotation == [0,0,0],"Rotation undo")
        model.undo()
        try require(model.fogStorage == "Dense","Storage undo")
        model.undo()
        try require(model.fogStorage == "Auto","Auto undo")
        model.undo()
        model.setFogProfile("Uniform")
        try await wait("uniform") { !model.checkingFog }
        try require(model.fogDensity == nil,"Uniform retains density")
        model.undo()
        try require(model.fogProfile == "Billows" && model.fogDensity?["scale"] as? Double == 1.5,"Grid undo")
        model.undo()
        model.undo()
        try require(model.fogProfile == "Bank","Profile undo")
        model.undo()
        model.render()
        let uniform = try await finished("Uniform again")
        try require(uniform.rgba == mist.rgba,"Grid removal")
        model.setFogMode("Off")
        try await wait("remove fog") { !model.checkingFog }
        try require(model.fog == nil,"Fog removal")
        model.setFogMode("Local")
        try await wait("add fog") { !model.checkingFog }
        try require(model.fogMode == "Local","Fog creation")
        model.open(Workspace.example("Atmosphere"))
        _ = try await finished("Atmosphere")
        try require(model.fogMode == "Global" && model.interiors?["model"] as? String == "containment" &&
                    (model.interiors?["boundaries"] as? [Record])?.count == 4,"Atmosphere glass pairs")
        model.select(.fog)
        try await mark("Atmosphere")
        try await save("atmosphere",.rgba)
        let layered = folder.appendingPathComponent("glaze.mote")
        if FileManager.default.fileExists(atPath:layered.path) {
            model.open(layered)
            _ = try await finished("Glaze")
            try await save("glaze",.rgba)
        }
        if Workspace.hasUSD {
            model.open(folder.appendingPathComponent("studio.usda"))
            _ = try await finished("USD")
            try require((model.completed?.importSeconds ?? 0) > 0,"Missing USD import time")
            print("USD",TimingReport(model.completed!,device:model.deviceName).text)
            try await save("usd",.rgba)
            model.open(folder.appendingPathComponent("reeds.usda"))
            _ = try await finished("USD Reeds")
            model.pick(2,primitive:6)
            try require(model.strandPick?.id == 45 && model.strandPick?.root == [0.875,0.5],"USD strand metadata")
            try await save("usd-reeds",.rgba)
        }
    }
    func external() async throws {
        guard let session = model.importer else { throw AppError("Expected a scene import session") }
        try await wait("trust prompt") { self.app.window.attachedSheet?.isVisible == true }
        if session.nativeFBX {
            try require(session.started,"Native FBX should preview directly")
        } else {
            try require(session.external && !session.started && !session.busy && session.converted == nil,
                        "Opened an external file without an explicit request")
            session.start()
        }
        try await wait("external preview") { !session.busy }
        guard let first = session.converted else { throw AppError(session.error ?? "Missing external preview") }
        let views = first.report["views"] as! [Record]
        let active = first.report["selected"] as! Int
        print(String(format:"External conversion %.2f ms, %d cameras",first.elapsed*1000,views.count-1))
        try await mark("External")
        if views.count > 2 {
            session.selectCamera(active == 1 ? 2 : 1)
            try await wait("alternate camera") { !session.busy }
            try require(session.converted?.image.rgba != first.image.rgba && session.error == nil,"Camera switch")
            session.reset()
            try await wait("restore camera") { !session.busy }
            try require(session.converted?.image.rgba == first.image.rgba,"Reset external view")
        }
        if session.nativeFBX {
            try require(first.report["reader"] != nil && first.report["blender"] == nil,"Expected native FBX")
            if let boxes = first.report["enclosing_objects"] as? [String], !boxes.isEmpty {
                session.set("enclosure","hide")
                try await wait("hide camera box") { !session.busy }
                try require(session.error == nil && session.converted?.report["visible_triangles"] != nil,"Hide camera box")
                session.set("enclosure","keep")
                try await wait("restore camera box") { !session.busy }
                try require(session.converted?.image.rgba == first.image.rgba,"Restore camera box")
                session.set("enclosure","hide")
                try await wait("repeat hide") { !session.busy }
            }
            session.set("lighting","daylight")
            try await wait("outdoor inspection") { !session.busy }
            try require(session.error == nil && session.converted?.image.rgba != first.image.rgba,"No daylight change")
            try await mark("NativeFBX")
        }
        let lamps = first.report["source_lights"] as? [Record] ?? []
        let sun = lamps.firstIndex { $0["kind"] as? String == "sun" }
        if sun != nil {
            session.set("lighting","source")
            try await wait("source daylight") { !session.busy }
            try require(session.error == nil && session.converted?.image.rgba != first.image.rgba,"No daylight change")
            try await mark("Daylight")
        }
        model.live = false
        model.accept(session)
        _ = try await finished("External fast")
        try require(model.completed?.importSeconds == first.elapsed,"Import time changed on preview edits")
        if let i = sun {
            try require(model.shot.lights.count == lamps.count && model.shot.lights[i]["kind"] as? String == "sun",
                        "Lost source emitters")
            model.select(.light(i))
            try await mark("Sun")
        }
        model.edit(scene:false) { $0.options["hit_order"] = "stable" }
        model.render()
        let image = try await finished("External stable")
        let report = TimingReport(model.completed!,device:model.deviceName)
        try require(report.text.contains("Import time  " + TimingReport.importTime(first.elapsed)) &&
                    !report.text.contains(session.url.lastPathComponent),"Repeat lost import time or disclosed source")
        print("Repeat",report.text)
        try require(model.triangleCount == (session.converted?.report["visible_triangles"] ?? first.report["triangles"]) as? Int && image.geometry != nil,
                    "Lost packed mesh counts or geometry")
        if let count = first.report["segments"] as? Int {
            try require(model.segmentCount == count,"Lost strand segments on import")
        }
        try await save("external",.mote)
        try await save("external",.rgba)
        try image.geometry!.write(to:folder.appendingPathComponent("external.geom"))
        try await mark("ExternalRender")
    }
    func field() async throws {
        guard let first = model.importer else { throw AppError("Expected Field GLB") }
        try await wait("Field preview") { !first.busy && app.window.attachedSheet?.isVisible == true }
        guard let converted = first.converted else { throw AppError(first.error ?? "Field preview") }
        print(String(format:"Field conversion %.2f ms",converted.elapsed*1000))
        model.live = false
        model.accept(first)
        let saved = try await finished("Field")
        try require(model.triangleCount == 1130496 && model.shot.instances.count == 512,"Instance count")
        try await save("Field",.rgba)
        let started = Date()
        model.explore()
        try await wait("Field view") { model.viewImage != nil }
        print(String(format:"Field Explore entry %.2f ms",-started.timeIntervalSinceNow*1000))
        var framing = [Double](), latency = [Double]()
        for n in 0..<10 {
            let before = model.viewImage
            let begin = Date()
            model.moveView(["frame":"scene","yaw":1.0],dragging:true)
            framing.append(-begin.timeIntervalSinceNow*1000)
            try await wait("Field motion") { model.viewImage !== before && model.viewImage?.samples == 2 }
            latency.append(model.viewElapsed*1000)
            try require(model.viewPose != nil,"Field pose "+String(n))
        }
        func median(_ times:[Double]) -> Double { (times.sorted()[4]+times.sorted()[5])/2 }
        print(String(format:"Field frame main thread %.3f ms, 2 spp worker to publication %.2f ms",
                     median(framing),median(latency)))
        try await wait("Field settle") { (model.viewImage?.samples ?? 0) >= 32 }
        try await mark("Field")
        let initial = model.viewImage
        for target in ["scene","object"] {
            model.resetView()
            if target == "object" { model.select(.object(245)); model.frameView() }
            else { model.moveView(["frame":"scene","yaw":11.0]) }
            let view = model.viewPose!.camera
            try JSONSerialization.data(withJSONObject:view).write(to:folder.appendingPathComponent(target+".json"))
        }
        try await wait("Field focus") { model.viewImage !== initial && model.viewImage?.samples == 32 }
        model.leaveView()
        try require(model.completed?.image === saved,"Field changed the render")
    }
    func checkPrint() async throws {
        try await wait("Print document") { model.source?.lastPathComponent == "Print.mote" }
        _ = try await finished("Print")
        let scene = model.shot.scene
        try require((scene["camera"] as? Record)?["far_clip"] as? Double == 1_000_000 &&
                    (scene["textures"] as? [Record])?.count == 3 && model.stageExport == nil &&
                    !model.modified && !model.loading && app.window.attachedSheet == nil,
                    "Opening Print must preserve clipping and three textures without conversion")
        guard let menu = NSApp.mainMenu?.item(withTitle:"File")?.submenu?.item(withTitle:"Export")?.submenu,
              let item = menu.item(withTitle:"USD Scene…") else { throw AppError("Missing USD menu") }
        menu.update()
        try require(item.isEnabled && app.validateMenuItem(item),"USD menu disabled")
        menu.performActionForItem(at:menu.index(of:item))
        guard let session = model.stageExport else { throw AppError("File menu did not start USD export") }
        try await wait("Print preflight") { !session.busy && app.window.attachedSheet?.isVisible == true }
        try require(session.issue == nil && session.blocked.isEmpty && !session.allowLossy &&
                    !session.ready && session.losses.contains(where:{ $0.contains("8-bit PNG") }) &&
                    !app.validateMenuItem(item),session.issue ?? "Missing PNG rounding consent")
        try await settle()
        try await mark("USDExport")
        let target = folder.appendingPathComponent("Print copy")
        session.run(in:model,to:target)
        try require(!session.busy && !FileManager.default.fileExists(atPath:target.path),"Wrote without consent")
        session.allowLossy = true
        try require(session.ready,"Approval did not enable export")
        session.run(in:model,to:target)
        try await wait("Print export") { !session.busy }
        try require(model.lastExport == target && !model.modified,session.issue ?? "Print export failed")
        let moved = folder.appendingPathComponent("Moved Print")
        try FileManager.default.moveItem(at:target,to:moved)
        let maps = try FileManager.default.contentsOfDirectory(atPath:moved.path).filter { $0.hasSuffix(".png") }
        let copy = try Workspace.read(moved.appendingPathComponent("Scene.usda"))
        try MREngine.validate(copy)
        try require(maps.count == 3 && (copy["textures"] as? [Record])?.count == 3,"Moved Print maps")
        print("Print open, File menu, explicit export consent and moved PNGs PASS")
    }
    func packagedPrint() async throws {
        try await wait("dismiss Print export") { app.window.attachedSheet == nil }
        let revision = model.shot.revision
        model.exportUSD()
        guard let session = model.stageExport else { throw AppError("Missing package sheet") }
        try await wait("Print package") { !session.busy && app.window.attachedSheet?.isVisible == true }
        session.allowLossy = true
        session.select("usdz",in:model)
        try await wait("USDZ preflight") { !session.busy }
        try require(!session.ready && !session.allowLossy && session.report?["maps"] as? Int == 3 &&
                    session.report?["files"] as? [String] == ["Scene.usdz"],session.issue ?? "Package approval reset")
        try await settle()
        try await mark("USDPackage")
        session.allowLossy = true
        let dir = folder.appendingPathComponent("Print package")
        session.run(in:model,to:dir)
        try await wait("USDZ export") { !session.busy }
        try require(model.lastExport == dir && model.shot.revision == revision && !model.modified,
                    session.issue ?? "Package changed the master")
        let files = try FileManager.default.contentsOfDirectory(atPath:dir.path)
        let moved = folder.appendingPathComponent("Moved Print.usdz")
        try FileManager.default.moveItem(at:dir.appendingPathComponent("Scene.usdz"),to:moved)
        let copy = try Workspace.read(moved)
        try MREngine.validate(copy)
        try require(files == ["Scene.usdz"] && (copy["textures"] as? [Record])?.count == 3,"Missing packaged maps")
        print("USDZ single file, approval reset and relocated maps PASS")
    }
    func modelRoundTrip() async throws {
        let original = try await finished("Print")
        guard let menu = NSApp.mainMenu?.item(withTitle:"File")?.submenu?.item(withTitle:"Export")?.submenu else { throw AppError("Missing File menu") }
        for ext in ["glb","gltf","obj","ply","stl"] {
            let obj = ext == "obj", mesh = ext == "ply" || ext == "stl"
            let label = mesh ? "PLY or STL Mesh…" : (obj ? "OBJ Scene…" : "glTF Scene…")
            let prior = model.lastOutput
            guard let item = menu.item(withTitle:label) else { throw AppError("Missing " + label) }
            menu.update()
            try require(item.isEnabled && app.validateMenuItem(item),label + " disabled")
            menu.performActionForItem(at:menu.index(of:item))
            guard let session = model.stageExport else { throw AppError("Missing scene export sheet") }
            try await wait(label + " preflight") { !session.busy && app.window.attachedSheet?.isVisible == true }
            try require(session.format == (mesh ? "ply" : (obj ? "obj" : "glb")) && !session.ready && !session.allowLossy &&
                        session.report?["maps"] as? Int == (mesh ? 0 : (obj ? 1 : 3)) && session.blocked.isEmpty &&
                        session.report?["triangles"] as? Int == 8 &&
                        session.losses.contains { $0.localizedCaseInsensitiveContains("lights") } && !app.validateMenuItem(item),
                        session.issue ?? "Missing export report")
            if mesh {
                try require(session.units == "m" && session.upAxis == "y","PLY defaults")
                session.allowLossy = true
                session.scale(units:"cm",axis:"z",in:model)
                try await wait("Mesh scale") { !session.busy }
                try require(!session.allowLossy && session.report?["units"] as? String == "cm" &&
                            session.report?["up_axis"] as? String == "z","Scale did not refresh the plan")
                session.allowLossy = true
                if ext == "stl" { session.select(ext,in:model) }
                else { session.scale(units:"m",axis:"y",in:model) }
                try await wait("Mesh format") { !session.busy }
                try require(!session.allowLossy && session.format == ext && session.blocked.isEmpty &&
                            session.units == (ext == "stl" ? "mm" : "m") && session.upAxis == (ext == "stl" ? "z" : "y"),
                            session.issue ?? "Incorrect mesh output settings")
                if ext == "stl" { try await settle(); try await mark("MeshExport") }
            } else if ext != "gltf" {
                try await settle()
                try await mark(obj ? "OBJExport" : "GLTFExport")
            } else {
                session.allowLossy = true
                session.select(ext,in:model)
                try await wait("glTF format") { !session.busy }
                try require(!session.allowLossy && session.report?["format"] as? String == ext,
                            "Changing format must refresh the plan and clear consent")
            }
            let dir = folder.appendingPathComponent("Copy " + ext)
            session.run(in:model,to:dir)
            try require(!session.busy && !FileManager.default.fileExists(atPath:dir.path),"Wrote without consent")
            session.allowLossy = true
            try require(session.ready && prior?.seconds == model.lastOutput?.seconds,"Approval or prior timing changed")
            if ext == "obj" {
                session.run(in:model,to:folder)
                try await wait("Existing folder") { !session.busy }
                try require(session.issue != nil && prior?.seconds == model.lastOutput?.seconds &&
                            prior?.url == model.lastExport,"Failed export replaced previous result")
            }
            session.run(in:model,to:dir)
            try await wait(label) { !session.busy && app.window.attachedSheet == nil }
            try require(model.lastExport == dir && model.completed?.image === original && !model.modified,
                        session.issue ?? "Changed the source document or render")
            guard let receipt = model.lastOutput, let result = model.completed else { throw AppError("No export timing") }
            let report = TimingReport(result,device:model.deviceName,output:receipt)
            try require(receipt.seconds > 0 && report.text.contains("Export time  " + receipt.duration) &&
                        !report.text.contains(dir.lastPathComponent),"Missing or private timing details")
            print("Export",ext,receipt.duration)
            if obj { try await settle(); try await mark("ExportTime") }
        }
        print("Print glTF, GLB, OBJ, PLY, STL, consent reset, timing and unchanged original PASS")
    }
    func exportMotion() async throws {
        model.open(Workspace.example("Motion"))
        _ = try await finished("Motion")
        model.seek(12.5)
        _ = try await finished("Motion subframe")
        let revision = model.shot.revision
        model.exportUSD()
        guard let session = model.stageExport else { throw AppError("Missing Motion export sheet") }
        try await wait("Current pose") { !session.busy && app.window.attachedSheet?.isVisible == true }
        try require(session.ready && session.hasRange && !session.animated &&
                    session.report?["time"] as? Double == 12.5,"Expected the current playhead by default")
        session.allowLossy = true
        session.setAnimated(true,in:model)
        try await wait("Shot plan") { !session.busy }
        try require(!session.allowLossy && session.ready,session.issue ?? "Missing range plan")
        session.select("usdc",in:model)
        try await wait("Binary animation") { !session.busy }
        let timing = session.report?["animation"] as? Record
        try require(session.ready && session.animated && timing?["start"] as? Int == 1 &&
                    timing?["end"] as? Int == 49 && timing?["fps"] as? [Int] == [24,1],
                    session.issue ?? "Missing Motion range")
        try await settle()
        try await mark("USDAnimation")
        let dir = folder.appendingPathComponent("Motion copy")
        session.run(in:model,to:dir)
        try await wait("Motion export") { !session.busy && app.window.attachedSheet == nil }
        try require(model.lastExport == dir && model.shot.revision == revision && model.shot.time == 12.5,
                    session.issue ?? "Export changed the playhead or scene")
        print("USD current subframe, full shot, approval reset and unchanged playhead PASS")
    }
    func stageRoundTrip() async throws {
        _ = try await finished("Studio")
        model.live = false
        model.edit { shot in
            var materials = shot.materials
            materials[1]["color"] = [0.04,0.32,0.75]
            shot.scene["materials"] = materials
            shot.scene["width"] = 480
            shot.scene["height"] = 360
        }
        let revision = model.shot.revision
        for ext in ["usda","usdc","usdz"] {
            model.exportUSD()
            guard let session = model.stageExport else { throw AppError("Missing USD export sheet") }
            try await wait("USD preflight") { !session.busy && app.window.attachedSheet?.isVisible == true }
            try require(session.ready && !session.allowLossy && session.format == "usda",session.issue ?? "USD strict preflight")
            session.select(ext,in:model)
            try await wait("USD format") { !session.busy }
            try require(session.ready && session.report?["format"] as? String == ext,"USD encoding changed")
            let dir = folder.appendingPathComponent("USD copy " + ext)
            session.run(in:model,to:dir)
            try await wait("USD export") { !session.busy }
            try require(model.lastExport == dir && (model.lastOutput?.seconds ?? 0)>0 && model.stageExport == nil,session.issue ?? "USD export failed")
            try await wait("dismiss USD export") { app.window.attachedSheet == nil }
            try require(model.modified && model.shot.revision == revision,"USD export marked the Mote scene saved")
            let reopened = try Workspace.read(dir.appendingPathComponent("Scene." + ext))
            try MREngine.validate(reopened)
            let copy = Shot(scene:reopened,options:Shot.defaults)
            try require(copy.width == 480 && copy.height == 360 &&
                        (copy.materials[1]["color"] as? [Double])?[2] == 0.75,"USD copy lost pending edits")
        }
        print("USD export strict preflight, edited frame and reopen PASS")
    }
    func checkVolume() async throws {
        guard let session = model.importer, session.nativeVDB else { throw AppError("Expected OpenVDB import") }
        try require(!session.started && session.converted == nil,"Should wait for Load Preview")
        session.start()
        try await wait("Grid preview") { !session.busy && self.app.window.attachedSheet?.isVisible == true }
        let clear = session.url.lastPathComponent == "HaloClear.vdb"
        if clear || session.url.lastPathComponent == "Corona.vdb" {
            session.volumeTab = 1
            let smoke = session.converted
            if clear {
                try require(smoke == nil && session.error != nil,"Empty smoke accepted by default")
                model.accept(session)
                try require(model.importer === session,"Accepted an empty preview")
            } else {
                try require(smoke != nil,"Missing smoke preview")
            }
            session.channel("temperature_grid","temperature",typed:clear)
            session.channel("flame_grid","flame",typed:clear)
            try await wait("Select light grids") { !session.busy }
            session.set("view","front")
            session.volumeValue("strength",4)
            session.set("weighting","independent")
            try await wait("Independent light") { !session.busy }
            guard let light = session.converted, session.error == nil,
                  let count = light.report["light_only_cells"] as? Int,
                  count > 0, !clear || count == 2 else {
                throw AppError(session.error ?? "Lost emission outside density")
            }
            try light.image.rgba.write(to:folder.appendingPathComponent("light-preview.rgba"))
            try require(smoke?.image.rgba != light.image.rgba,"No visible light change")
            print(String(format:"Independent import %.2f ms · %d light-only cells",light.elapsed*1000,count))
            if !clear {
                try await settle()
                try await mark("Corona")
                session.set("weighting","density")
                try await wait("Smoke weighting") { !session.busy }
                try require(session.error == nil && session.converted?.image.rgba != light.image.rgba,"Weighting ignored")
                session.channel("temperature_grid",nil)
                session.set("weighting","independent")
                session.channel("flame_grid",nil)
                try await wait("Clear fields") { !session.busy }
                try require(session.settings["weighting"] == "density" && session.error == nil,"Orphan weighting")
                session.channel("temperature_grid","temperature")
                session.channel("flame_grid","flame")
                session.volumeValue("strength",4)
                session.set("weighting","independent")
                try await wait("Restore light") { !session.busy }
                try require(session.converted?.image.rgba == light.image.rgba,"Changed light on replay")
            }
            model.accept(session)
            _ = try await finished("Independent VDB")
            try require(model.fogHeat != nil && model.completed?.importSeconds != nil,"Missing imported heat")
            try await save("light",.mote)
            try await save("light",.rgba)
            print("Independent OpenVDB preview and render PASS")
            return
        }
        guard let first = session.converted, let size = session.dimensions else {
            throw AppError(session.error ?? "Missing volume preview")
        }
        let beacon = session.url.lastPathComponent == "Beacon-01.vdb"
        if beacon || session.url.lastPathComponent == "Cinder-01.vdb" {
            session.volumeTab = 1
            if beacon {
                try require((first.report["vector_grids"] as? [String]) == ["vel"] &&
                    (first.report["scalar_grids"] as? [String])?.contains("flame") == true,"Missing field menus")
                session.channel("flame_grid","flame")
                session.volumeValue("flame_kelvin",2750)
                session.volumeValue("strength",4)
                try await wait("Flame preview") { !session.busy }
                guard let mask = session.converted, mask.image.rgba != first.image.rgba,
                      (mask.report["peak_flame"] as? Double ?? 0) > 0 else {
                    throw AppError(session.error ?? "Missing flame")
                }
            }
            session.channel("temperature_grid","temperature")
            try await wait("Reject normalized as Kelvin") { !session.busy }
            try require(session.error != nil,"Expected a Kelvin diagnostic")
            session.set("temperature_mode","normalized")
            session.volumeValue("strength",2)
            session.channel("velocity_grid","vel")
            if beacon {
                try require(session.numbers["flame_kelvin"] == nil,"Stale flame temperature")
                session.set("velocity_layout","centered")
                try await wait("Override layout") { !session.busy }
                try require(session.converted?.report["velocity_layout"] as? String == "centered","Layout override")
                session.channel("velocity_grid",nil)
                try require(session.settings["velocity_layout"] == "auto","Stale layout")
                session.channel("velocity_grid","vel")
            }
            let stem = beacon ? "Beacon" : "Cinder"
            session.selectFrames((2...5).map { session.url.deletingLastPathComponent().appendingPathComponent("\(stem)-0\($0).vdb") })
            session.volumeValue("frame_step",4)
            try await wait("Cinder preview") { !session.busy }
            guard let result=session.converted, session.error == nil else {
                throw AppError(session.error ?? "Missing channel preview")
            }
            try require(result.image.rgba != first.image.rgba,"Heat missing")
            let layout = beacon ? "staggered" : "centered"
            try require(result.report["velocity_layout"] as? String == layout,"Auto layout")
            print(String(format:"Import time \(stem) %.2f ms",result.elapsed*1000))
            try await settle()
            try await mark(stem)
            session.volumeTab = 3
            try await mark(stem+"Motion")
            session.volumeTab = 2
            try await mark(stem+"Timing")
            let accepted=ProcessInfo.processInfo.systemUptime
            var firstDrawable:Double?
            let previous=model.presented
            model.presented = { [weak self] samples,pass in
                previous?(samples,pass)
                if firstDrawable == nil && self?.model.source == session.url && pass == 0 && samples > 0 {
                    firstDrawable=ProcessInfo.processInfo.systemUptime-accepted
                }
            }
            defer { model.presented=previous }
            model.accept(session)
            let start = try await finished("Cinder start")
            try await wait("Cinder drawable") { firstDrawable != nil }
            print(String(format:"\(stem) accept to first drawable %.2f ms",firstDrawable!*1000))
            try require(model.densityKeys.count == 5 && model.fogVelocity != nil && model.fogHeat != nil,"Incomplete track")
            model.seek(8.5)
            let middle = try await finished("Cinder middle")
            model.seek(17)
            let end = try await finished("Cinder last")
            try require(middle.rgba != start.rgba && middle.rgba != end.rgba,"Static sequence")
            model.seek(8.5)
            let replay = try await finished("Cinder replay")
            try require(replay.rgba == middle.rgba,"Changed subframe on revisit")
            model.layerFog()
            try await wait("Add bank to VDB sequence") { !model.checkingFog }
            model.render()
            let layered = try await finished("Layered VDB")
            try require(model.secondFog != nil && model.fogHeat != nil && model.densityKeys.count == 5 &&
                        layered.rgba != middle.rgba,"Missing layered heat")
            model.swapFog()
            try await wait("Swap VDB bank") { !model.checkingFog }
            model.render()
            let swapped = try await finished("Swapped VDB")
            try require(model.protectsFogTrack && swapped.rgba == layered.rgba,"Swapped heat replay")
            model.undo()
            model.undo()
            try require(model.secondFog == nil && model.fogHeat != nil && model.shot.time == 8.5,"Restore VDB")
            print("VDB heat, wind, bank and swap PASS")
            model.setFogHeat(nil)
            try await wait("Remove keyed temperature") { !model.checkingFog }
            try require(model.fogHeat == nil && model.densityKeys.last?["temperatures"] == nil,"Orphan key heat")
            model.setFogVelocity(nil)
            try await wait("Remove keyed velocity") { !model.checkingFog }
            try require(model.fogVelocity == nil && model.densityKeys.last?["vectors"] == nil,"Orphan key velocity")
            if beacon { print("Beacon flame and staggered velocity PASS") }
            print("OpenVDB channels, sequence, subframe replay and removal PASS")
            return
        }
        try require(first.report["resolution"] as? [Int] == [64,58,64] && first.elapsed > 0,"Nimbus grid")
        print(String(format:"Import time Nimbus %.2f ms",first.elapsed*1000))
        try await settle()
        try await mark("Volume")
        session.set("sampling","exact")
        try await wait("Exact grid") { !session.busy }
        try require(session.error?.contains("64 cells") == true && session.dimensions == nil,"Expected reduction refusal")
        model.accept(session)
        try require(model.importer === session,"Accepted a stale preview")
        session.reset()
        try await wait("Reset grid") { !session.busy }
        session.set("units","cm")
        try await wait("Grid units") { !session.busy }
        try require(abs((session.dimensions?[1] ?? 0)*100-size[1]) < 0.000001,"Incorrect grid scale")
        session.reset()
        try await wait("Restore volume") { !session.busy }
        try require(session.dimensions == size,"Restore volume")
        model.accept(session)
        _ = try await finished("Nimbus")
        try require(model.completed?.importSeconds != nil,"Missing volume import time")
        print("OpenVDB preview, Exact refusal, scale, reset and render PASS")
    }
    func checkFlag() async throws {
        guard let session = model.importer, session.nativeABC else { throw AppError("Expected Flag import") }
        try await wait("Flag preview") { !session.busy && self.app.window.attachedSheet?.isVisible == true }
        try require(session.dimensions == [1,2,0],"Flag initial size")
        session.sample(0.0625)
        try await wait("Flag fractional pose") { !session.busy }
        try require(session.dimensions == [1,2.25,0],"Flag height")
        try await settle()
        try await mark("Flag")
        session.reset()
        try await wait("Flag reset") { !session.busy }
        try require(session.dimensions == [1,2,0],"Flag reset size")
        model.accept(session)
        _ = try await finished("Flag")
        print("Flag height 2 → 2.25 → 2 m PASS")
    }
    func checkPackage() async throws {
        try require(Workspace.hasUSD && model.importer == nil,"Expected OpenUSD package reader")
        _ = try await finished("Mosaic")
        guard let completed = model.completed, let seconds = completed.importSeconds, seconds > 0 else {
            throw AppError("Missing USDZ import time")
        }
        try require(model.source?.lastPathComponent == "Mosaic.usdz","Wrong USDZ document")
        print(String(format:"Import time Mosaic %.2f ms",seconds*1000))
        try await settle()
        try await mark("Mosaic")
        try await save("mosaic",.mote)
        try await save("mosaic",.rgba)
        print("Native USDZ import and render PASS")
    }
    func checkWavefront() async throws {
        guard let session = model.importer, session.nativeOBJ else { throw AppError("Expected native OBJ") }
        try await wait("Ripple preview") { !session.busy && self.app.window.attachedSheet?.isVisible == true }
        guard let conversion = session.converted else { throw AppError(session.error ?? "Missing preview") }
        try require(conversion.report["reader"] as? String == "OBJ" && conversion.report["packed"] as? Bool == true,
                    "Expected packed OBJ")
        try require(conversion.report["triangles"] as? Int == 655360 && session.dimensions?[1] == 1.2,
                    "Unexpected Ripple dimensions or topology")
        try require((conversion.report["materials"] as? [String]) == ["Ochre","Jade"],"Missing MTL")
        print(String(format:"Import time Ripple %.2f ms",1000*conversion.elapsed))
        try await settle()
        try await mark("Wavefront")
        model.accept(session)
        _ = try await finished("Ripple")
        try await save("mesh",.mote)
        try await save("mesh",.rgba)
        print("Native Wavefront preview and render PASS")
    }
    func checkPolygon() async throws {
        guard let session = model.importer, session.nativePolygon else { throw AppError("Expected native mesh") }
        try await wait("Native mesh") { !session.busy && self.app.window.attachedSheet?.isVisible == true }
        let kind = session.url.pathExtension.uppercased()
        try require(session.converted?.report["reader"] as? String == kind,"Wrong reader")
        try require(session.dimensions?[1] == 0.12,"Wrong model height")
        session.set("units","cm")
        try await wait("Rescale") { !session.busy }
        try require(session.dimensions?[1] != 0.12 && session.error == nil,"Wrong scale")
        session.reset()
        try await wait("Reset scale") { !session.busy }
        session.set("normals","smooth")
        try await wait("Smooth preview") { !session.busy }
        try require(session.dimensions?[1] == 0.12,"Wrong restored height")
        try await settle()
        try await mark("Mesh"+kind)
        model.accept(session)
        _ = try await finished(kind)
        try await save("mesh",.mote)
        try await save("mesh",.rgba)
        print("Native mesh dimensions, scale, smooth and render PASS")
    }
    func checkCache() async throws {
        guard let session = model.importer, session.nativeABC else { throw AppError("Expected native Alembic") }
        try await wait("Sail initial preview") { !session.busy && self.app.window.attachedSheet?.isVisible == true }
        try require(session.converted?.report["seconds"] as? Double == 0,"Wrong start time")
        for t in [1.0,0.5] {
            session.sample(t)
            try await wait("Sail resample") { !session.busy }
            try require(session.converted?.report["seconds"] as? Double == t,"Wrong cache pose")
        }
        try await settle()
        try await mark("Alembic")
        model.accept(session)
        _ = try await finished("Sail")
        try await save("sail",.mote)
        try await save("sail",.rgba)
        print("Alembic sampled preview and render PASS")
        model.open(session.url)
        guard let full = model.importer else { throw AppError("Missing second Alembic sheet") }
        try await wait("Sail pose") { !full.busy }
        full.sample(0.5)
        try await wait("Sail midpoint") { !full.busy }
        full.set("mode","animation")
        try await wait("Sail full shot") { !full.busy }
        try require(full.error == nil && full.converted?.scene["animation"] != nil,full.error ?? "Missing animation")
        print(String(format:"Full shot conversion %.2f ms",(full.converted?.elapsed ?? 0)*1000))
        try await settle()
        try await mark("SailMotion")
        model.accept(full)
        let mid = try await finished("Sail 13")
        try require(model.shot.time == 13,"Cache seconds did not map to playhead")
        try await save("sail-motion",.mote)
        try await save("sail-motion",.rgba)
        model.seek(8,scrubbing:true)
        try await wait("Live Sail") { self.model.scrubImage?.samples == 2 }
        model.seek(25,scrubbing:true)
        model.endScrub()
        let end = try await finished("Sail 25")
        try require(end.rgba != mid.rgba && model.shot.time == 25,"Sail did not advance")
        print("Alembic full shot and scrub PASS")
    }
    func run() async {
        do {
            try require(folder.lastPathComponent.hasPrefix("mote-app-"),"Expected test scratch directory")
            if CommandLine.arguments.contains("--workspace") {
                try await checkWorkspace()
                print("Mote app PASS")
                fflush(stdout)
                NSApp.terminate(nil)
                return
            }
            if CommandLine.arguments.contains("--shortcuts") {
                if CommandLine.arguments.contains("--workflow") { try await checkWorkflowJobs() }
                else if CommandLine.arguments.contains("--voice") { try await checkVoice() }
                else if CommandLine.arguments.contains("--ranges") { try await shortcutRanges() }
                else { try await shortcutFrames() }
                print("Mote shortcuts PASS")
                fflush(stdout)
                NSApp.terminate(nil)
                return
            }
            if CommandLine.arguments.contains("--alembic") || CommandLine.arguments.contains("--polygon")
                || CommandLine.arguments.contains("--package") || CommandLine.arguments.contains("--inspect")
                || CommandLine.arguments.contains("--finder-handoff") || CommandLine.arguments.contains("--gltf-export")
                || CommandLine.arguments.contains("--wavefront") || CommandLine.arguments.contains("--vdb") || CommandLine.arguments.contains("--flag") {
                if CommandLine.arguments.contains("--polygon") { try await checkPolygon() }
                else if CommandLine.arguments.contains("--gltf-export") { try await modelRoundTrip() }
                else if CommandLine.arguments.contains("--finder-handoff") { try await checkHandoff() }
                else if CommandLine.arguments.contains("--inspect") { try await checkInspection() }
                else if CommandLine.arguments.contains("--package") { try await checkPackage() }
                else if CommandLine.arguments.contains("--wavefront") { try await checkWavefront() }
                else if CommandLine.arguments.contains("--vdb") { try await checkVolume() }
                else if CommandLine.arguments.contains("--flag") { try await checkFlag() }
                else { try await checkCache() }
                print("Mote app PASS")
                fflush(stdout)
                NSApp.terminate(nil)
                return
            }
            if CommandLine.arguments.contains("--usd-export") || CommandLine.arguments.contains("--finder-print") {
                if CommandLine.arguments.contains("--usd-export") {
                    try await stageRoundTrip()
                    try await exportMotion()
                    model.open(folder.appendingPathComponent("Print.mote"))
                } else {
                    try require(!CommandLine.arguments.contains(where:{ $0.hasSuffix(".mote") }),
                                "Expected an AppKit document event")
                }
                try await checkPrint()
                if CommandLine.arguments.contains("--usd-export") { try await packagedPrint() }
                print("Mote app PASS")
                fflush(stdout)
                NSApp.terminate(nil)
                return
            }
            if CommandLine.arguments.contains("--fire") || CommandLine.arguments.contains("--facets") || CommandLine.arguments.contains("--nested") || CommandLine.arguments.contains("--vessel") || CommandLine.arguments.contains("--waves") {
                if CommandLine.arguments.contains("--waves") { try await checkWaves() }
                else if CommandLine.arguments.contains("--vessel") { try await checkVessel() }
                else if CommandLine.arguments.contains("--nested") { try await checkNestedGlass() }
                else if CommandLine.arguments.contains("--facets") { try await checkLakeGlass() }
                else { try await checkFireColours() }
                print("Mote app PASS")
                fflush(stdout)
                NSApp.terminate(nil)
                return
            }
            if CommandLine.arguments.contains("--region") {
                model.open(Workspace.example("Solstice"))
                let full = try await finished("Solstice")
                try await checkRegion(full)
                print("Mote app PASS")
                fflush(stdout)
                NSApp.terminate(nil)
                return
            }
            if CommandLine.arguments.contains("--field") || CommandLine.arguments.contains("--exchange") {
                if CommandLine.arguments.contains("--field") { try await field() }
                else { try await external() }
                print("Mote app PASS")
                fflush(stdout)
                NSApp.terminate(nil)
                return
            }
            if let first = model.importer {
                try await wait("launch preview") { app.window.attachedSheet?.isVisible == true && !first.busy }
                try require(first.converted != nil && model.source == nil,"Unexpected launch document")
                model.importer = nil
                print("Cancelled initial model preview")
            }
            try await exercise()
            if CommandLine.arguments.contains("--gallery") {
                print("Mote app PASS")
                fflush(stdout)
                NSApp.terminate(nil)
                return
            }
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
