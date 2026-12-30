import AppIntents
import AppKit

extension AppChecks {
    // The background harness launches a new process for each half. Its inputs
    // and preferences live in the same isolated test directory as the presets.
    func checkVoice() async throws {
        let library = VoiceLibrary(), status = CheckMoteProgress()
        func url(_ name:String) -> URL { folder.appendingPathComponent(name) }
        func reject(_ name:String,_ operation:() async throws -> Void) async throws {
            do { try await operation() }
            catch { print("Voice rejected",name); return }
            throw AppError("Unexpected success for " + name)
        }
        func check(_ label:String,_ favourite:Favourite) async throws {
            let start = ProcessInfo.processInfo.systemUptime
            let intent = PreviewMoteFavourite()
            guard let file = try await intent.perform().value else { throw AppError("Missing preview file") }
            let ms = (ProcessInfo.processInfo.systemUptime - start) * 1000
            try require(file.type == .png && file.data == favourite.proof,"Preview replay changed")
            try file.data.write(to:url(label+".png"),options:.withoutOverwriting)
            let progress = Progress(totalUnitCount:0)
            _ = try await Favourite.render(favourite.scene,progress:progress) { image in
                try image.rgba.write(to:url(label+".rgba"),options:.withoutOverwriting)
                print("Voice \(label) \(image.width)x\(image.height) \(image.samples) spp \(String(format:"%.2f",ms)) ms")
            }
            try require(progress.isFinished,"Missing preview progress")
        }
        if !CommandLine.arguments.contains("--restart") {
            try require(!library.statusAllowed && !FileManager.default.fileExists(atPath:library.file.path),"Dirty library")
            try await reject("empty favourite") { _ = try await PreviewMoteFavourite().perform() }
            try await reject("status off") { _ = try await status.perform() }
            try library.allowStatus(true)
            let text = try await status.perform().value
            try require(text?.hasPrefix("No app") == true,"Unexpected background work")
            let small = try await Favourite.prepare(Workspace.snapshot(Data(contentsOf:url("Studio.mote"))),name:"Studio")
            try library.change(small,replacing:nil)
            try await check("small",small)
            let doc = try Workspace.snapshot(Data(contentsOf:url("Drift.mote")))
            let drift = try await Favourite.prepare(doc,name:"Drift")
            try await reject("unapproved replacement") { try library.change(drift,replacing:nil) }
            try library.change(drift,replacing:small.id)
            try await reject("stale removal") { try library.change(nil,replacing:small.id) }
            try await reject("invalid scene") { _ = try await Favourite.prepare([:],name:"Broken") }
            try require(try library.read()?.id == drift.id,"Lost saved favourite")
            try await check("drift",drift)
        } else {
            guard let saved = try library.read() else { throw AppError("Lost favourite on restart") }
            try require(library.statusAllowed && saved.name == "Drift","Saved choices")
            try await check("restart",saved)
            try library.change(nil,replacing:saved.id)
            try await reject("removed favourite") { _ = try await PreviewMoteFavourite().perform() }
            try require(library.statusAllowed,"Removing a favourite disabled status")
            try library.allowStatus(false)
            try await reject("revoked status") { _ = try await status.perform() }
        }
        try require(app.window == nil && !model.rendering && model.source == nil,"Voice action created a workspace")
        print("Voice actions without workspace PASS")
    }

    func checkVoiceSheet() async throws {
        let library = VoiceLibrary()
        try require(try library.read() == nil && !library.statusAllowed,"Expected isolated voice preferences")
        let original = model.completed?.image.rgba
        // Route directly through the menu and the sheet, independent of
        // whichever app owns the user's keyboard during a background launch.
        guard let menu = NSApp.mainMenu, let render = menu.item(withTitle:"Render")?.submenu,
              let item = render.item(withTitle:"Siri & Shortcuts…"), item.isEnabled else {
            throw AppError("Missing Siri & Shortcuts menu")
        }
        let key = NSEvent.keyEvent(with:.keyDown,location:.zero,modifierFlags:[.command,.shift],
            timestamp:ProcessInfo.processInfo.systemUptime,windowNumber:app.window.windowNumber,context:nil,
            characters:"K",charactersIgnoringModifiers:"K",isARepeat:false,keyCode:40)!
        try require(menu.performKeyEquivalent(with:key),"Siri & Shortcuts shortcut")
        try await wait("voice controls") { model.voiceSheet && app.window.attachedSheet != nil }
        try await settle()
        guard let sheet = app.window.attachedSheet else { throw AppError("Missing automation controls") }
        let save = NSEvent.keyEvent(with:.keyDown,location:.zero,modifierFlags:.command,
            timestamp:ProcessInfo.processInfo.systemUptime,windowNumber:sheet.windowNumber,context:nil,
            characters:"\r",charactersIgnoringModifiers:"\r",isARepeat:false,keyCode:36)!
        if !sheet.performKeyEquivalent(with:save) {
            NSApp.postEvent(save,atStart:false)
        }
        try await wait("keyboard favourite") { FileManager.default.fileExists(atPath:library.file.path) }
        guard let favourite = try library.read(), favourite.name == Workspace.opening else {
            throw AppError("Missing gallery favourite")
        }
        try await settle()
        try await mark("Voice \(sheet.windowNumber)")
        let preview = try await PreviewMoteFavourite().perform().value
        try require(preview?.data == favourite.proof && !library.statusAllowed,"Favourite proof or privacy changed")
        model.voiceSheet = false
        try await wait("close voice controls") { app.window.attachedSheet == nil }
        try library.change(nil,replacing:favourite.id)
        try require(original != nil && model.completed?.image.rgba == original && !model.modified,"Voice action changed scene")
        print("Keyboard favourite and unchanged workspace PASS")
    }
}
