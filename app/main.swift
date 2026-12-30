import SwiftUI

final class AppDelegate: NSObject, NSApplicationDelegate, NSWindowDelegate, NSMenuItemValidation {
    let model = Workspace()
    #if MOTE_SPARKLE
    @MainActor lazy var updates = UpdateCenter(model:model)
    #endif
    var window: NSWindow!
    let recentMenu = NSMenu(title:"Open Recent")
    var pending: URL?
    var inspection: SceneInspection?

    private var launched = false
    func applicationWillFinishLaunching(_ notification:Notification) {
        JobAlerts.shared.install()
    }
    func applicationDidFinishLaunching(_ notification:Notification) {
        launched = true
        // A background action must not show a window or auto-render the gallery.
        let checkingAction = model.testing && CommandLine.arguments.contains("--shortcuts")
        if pending != nil || NSApp.isActive || (model.testing && !checkingAction) || argumentScene != nil {
            showWorkspace()
        }
        if checkingAction, let path = ProcessInfo.processInfo.environment["MOTE_APP_CHECKS"] {
            Task { @MainActor in await AppChecks(app:self,folder:URL(fileURLWithPath:path)).run() }
        }
    }
    private var argumentScene: URL? {
        CommandLine.arguments.dropFirst().map { URL(fileURLWithPath:$0) }.first {
            Workspace.sceneExtensions.contains($0.pathExtension.lowercased())
        }
    }
    func applicationDidBecomeActive(_ notification:Notification) {
        if launched { showWorkspace() }
    }
    func applicationShouldHandleReopen(_ sender:NSApplication,hasVisibleWindows:Bool) -> Bool {
        if launched { showWorkspace() }
        return true
    }
    private func showWorkspace() {
        guard window == nil else { return }
        NSApp.appearance = NSAppearance(named:.darkAqua)
        menus()
        let space = NSScreen.main?.visibleFrame.size ?? NSSize(width:1440,height:900)
        let size = NSSize(width:min(1410,space.width-40),height:min(910,space.height-32))
        window = NSWindow(contentRect:NSRect(origin:.zero,size:size),
            styleMask:[.titled,.fullSizeContentView,.closable,.miniaturizable,.resizable],backing:.buffered,defer:false)
        window.titlebarAppearsTransparent = true
        window.titleVisibility = .hidden
        window.title = "Mote"
        window.isMovableByWindowBackground = true
        window.minSize = NSSize(width:840,height:560)
        window.isReleasedWhenClosed = false
        window.collectionBehavior = [.fullScreenPrimary]
        window.delegate = self
        model.documentWindow = window
        window.contentView = SceneDropView(model:model,size:size)
        window.center()
        if !model.testing { window.setFrameAutosaveName("MoteWorkspace") }
        adaptWorkspace()
        window.makeKeyAndOrderFront(nil)
        alignTitlebar()
        NSApp.activate()
        if model.testing || CommandLine.arguments.contains("--app-test") {
            print("WINDOW \(window.windowNumber)")
            fflush(stdout)
        }
        #if MOTE_SPARKLE
        #if MOTE_UPDATE_CHECKS
        if model.testing && Bundle.main.bundleIdentifier == "com.moterenderer.Mote.Rehearsal" {
            UserDefaults.standard.removePersistentDomain(forName:"com.moterenderer.Mote.Rehearsal")
        }
        #endif
        updates.start()
        #if MOTE_PRIVATE_UPGRADE
        if model.testing || privateUpgradeRestart {
            Task { @MainActor in await privateUpgrade(model,updates) }
            return
        }
        #endif
        #if MOTE_UPDATE_CHECKS
        if model.testing {
            Task { @MainActor in await updates.rehearse(window:window) }
            return
        }
        #endif
        #endif
        model.open(pending ?? argumentScene ?? Workspace.example(Workspace.opening))
        pending = nil
        if model.testing, let path = ProcessInfo.processInfo.environment["MOTE_APP_CHECKS"] {
            Task { @MainActor in await AppChecks(app:self,folder:URL(fileURLWithPath:path)).run() }
        }
    }
    // Keep AppKit's own close, minimise and full screen controls in the header.
    func alignTitlebar() {
        guard let window, !window.styleMask.contains(.fullScreen),
              let button = window.standardWindowButton(.closeButton),
              let bar = button.superview?.superview,
              bar.superview === window.contentView?.superview,
              bar.frame.height < 56 else { return }
        bar.setFrameOrigin(NSPoint(x:6,y:window.frame.height-28-bar.frame.height/2))
    }
    func windowDidResize(_ notification: Notification) { alignTitlebar(); adaptWorkspace() }
    func windowDidExitFullScreen(_ notification: Notification) { alignTitlebar() }
    func application(_ application:NSApplication,open urls:[URL]) {
        guard let url = urls.first else { return }
        if window == nil { pending = url; if launched { showWorkspace() } }
        else { window.makeKeyAndOrderFront(nil); model.open(url) }
    }
    func windowShouldClose(_ sender:NSWindow) -> Bool {
        NSApp.terminate(nil)
        return false
    }
    func applicationShouldTerminate(_ sender:NSApplication) -> NSApplication.TerminateReply {
        if (model.saving || model.finishing?.saving == true || model.finishing?.busy == true) && !model.testing {
            let a = NSAlert()
            a.messageText = "Wait for the export to finish before quitting."
            a.runModal()
            return .terminateCancel
        }
        if (model.modified || model.surfaceDraft != nil) && !model.testing {
            let a = NSAlert()
            a.messageText = "Discard unsaved scene edits and quit?"
            a.addButton(withTitle:"Cancel")
            a.addButton(withTitle:"Discard and Quit")
            guard a.runModal() == .alertSecondButtonReturn else { return .terminateCancel }
        }
        if !model.testing, let id = ShortcutRanges.current {
            let a = NSAlert()
            a.messageText = "Pause the render job before quitting?"
            a.informativeText = "Mote will finish the current frame. Resume later from Render → Render Jobs in this build."
            a.addButton(withTitle:"Keep Rendering")
            a.addButton(withTitle:"Pause and Quit")
            guard a.runModal() == .alertSecondButtonReturn else { return .terminateCancel }
            do {
                try ShortcutRanges.pauseForQuit(id) { [self] in
                    model.invalidate()
                    sender.reply(toApplicationShouldTerminate:true)
                }
                return .terminateLater
            } catch {
                NSAlert(error:error).runModal()
                return .terminateCancel
            }
        }
        model.invalidate()
        return .terminateNow
    }
    func menus() {
        let bar = NSMenu()
        func menu(_ name:String) -> NSMenu {
            let group = NSMenuItem(title:name,action:nil,keyEquivalent:"")
            bar.addItem(group)
            let list = NSMenu(title:name)
            group.submenu = list
            return list
        }
        let app = menu("Mote")
        var about = "About Mote"
        if let edition = InspectionIdentity.edition(of:.main) {
            about += " · " + edition
        }
        app.addItem(withTitle:about,action:#selector(NSApplication.orderFrontStandardAboutPanel(_:)),keyEquivalent:"")
        #if MOTE_SPARKLE
        app.addItem(withTitle:"Check for Updates…",action:#selector(checkUpdates),keyEquivalent:"")
        app.addItem(.separator())
        app.addItem(withTitle:"Settings…",action:#selector(updateSettings),keyEquivalent:",")
        #endif
        app.addItem(.separator())
        app.addItem(withTitle:"Hide Mote",action:#selector(NSApplication.hide(_:)),keyEquivalent:"h")
        app.addItem(withTitle:"Quit Mote",action:#selector(NSApplication.terminate(_:)),keyEquivalent:"q")
        let file = menu("File")
        file.addItem(withTitle:"Open Scene…",action:#selector(openScene),keyEquivalent:"o")
        recentMenu.delegate = self
        file.addItem(withTitle:"Open Recent",action:nil,keyEquivalent:"").submenu = recentMenu
        file.addItem(withTitle:"Inspect Scene…",action:#selector(chooseInspection),keyEquivalent:"").target = self
        file.addItem(withTitle:"Save Scene As…",action:#selector(saveScene),keyEquivalent:"S")
        file.addItem(.separator())
        file.addItem(withTitle:"Finish with Blender…",action:#selector(finish),keyEquivalent:"")
        let export = NSMenu(title:"Export")
        file.addItem(withTitle:"Export",action:nil,keyEquivalent:"").submenu = export
        export.addItem(withTitle:"PNG…",action:#selector(png),keyEquivalent:"s")
        if MREngine.hasEXR() { export.addItem(withTitle:"OpenEXR…",action:#selector(exr),keyEquivalent:"e") }
        export.addItem(withTitle:"Linear RGBA32F…",action:#selector(rgba),keyEquivalent:"")
        export.addItem(withTitle:"Render Set…",action:#selector(exportSet),keyEquivalent:"")
        export.addItem(withTitle:"Render Range…",action:#selector(exportRange),keyEquivalent:"")
        export.addItem(withTitle:"Image Sequence…",action:#selector(exportSequence),keyEquivalent:"")
        export.addItem(withTitle:"Movie…",action:#selector(exportMovie),keyEquivalent:"")
        let region = NSMenu(title:"Region")
        export.addItem(withTitle:"Region",action:nil,keyEquivalent:"").submenu = region
        for type in [Output.png,.exr,.rgba] where type != .exr || MREngine.hasEXR() {
            let item = region.addItem(withTitle:type.label+"…",action:#selector(exportRegion(_:)),keyEquivalent:"")
            item.representedObject = type.rawValue
        }
        export.addItem(.separator())
        export.addItem(withTitle:"glTF Scene…",action:#selector(exportGLTF),keyEquivalent:"")
        export.addItem(withTitle:"OBJ Scene…",action:#selector(exportOBJ),keyEquivalent:"")
        if Workspace.hasUSD { export.addItem(withTitle:"USD Scene…",action:#selector(exportUSD),keyEquivalent:"") }
        export.addItem(withTitle:"PLY or STL Mesh…",action:#selector(exportMesh),keyEquivalent:"")
        file.addItem(.separator())
        file.addItem(withTitle:"Close",action:#selector(NSWindow.performClose(_:)),keyEquivalent:"w")
        let edit = menu("Edit")
        edit.addItem(withTitle:"Undo",action:#selector(undoEdit),keyEquivalent:"z").target = self
        edit.addItem(withTitle:"Redo",action:#selector(redoEdit),keyEquivalent:"Z").target = self
        edit.addItem(.separator())
        edit.addItem(withTitle:"Cut",action:#selector(NSText.cut(_:)),keyEquivalent:"x")
        edit.addItem(withTitle:"Copy",action:#selector(NSText.copy(_:)),keyEquivalent:"c")
        edit.addItem(withTitle:"Paste",action:#selector(NSText.paste(_:)),keyEquivalent:"v")
        edit.addItem(withTitle:"Select All",action:#selector(NSText.selectAll(_:)),keyEquivalent:"a")
        edit.addItem(.separator())
        edit.addItem(withTitle:"Find…",action:#selector(findScene),keyEquivalent:"f").target = self
        let replace = edit.addItem(withTitle:"Find and Replace…",action:#selector(replaceScene),keyEquivalent:"f")
        replace.keyEquivalentModifierMask = [.command,.option]; replace.target = self
        edit.addItem(withTitle:"Organise Scene…",action:#selector(organiseScene),keyEquivalent:"").target = self
        let view = menu("View")
        view.addItem(withTitle:"Actual Pixels",action:#selector(pixels),keyEquivalent:"9")
        view.addItem(withTitle:"Fit Image",action:#selector(fit),keyEquivalent:"0")
        view.addItem(withTitle:"Toggle Scene Outline",action:#selector(left),keyEquivalent:"1")
        view.addItem(withTitle:"Toggle Inspector",action:#selector(right),keyEquivalent:"2")
        view.addItem(withTitle:"Toggle Examples",action:#selector(examples),keyEquivalent:"3")
        view.addItem(withTitle:"Toggle Free View",action:#selector(explore),keyEquivalent:"4")
        let frame = view.addItem(withTitle:"Frame Selection or Scene",action:#selector(frameView),keyEquivalent:"f")
        frame.keyEquivalentModifierMask = []; frame.target = self
        view.addItem(.separator())
        view.addItem(withTitle:"Switch Light / Dark Appearance",action:#selector(appearance),keyEquivalent:"L")
        let render = menu("Render")
        render.addItem(withTitle:"Render",action:#selector(start),keyEquivalent:"r")
        render.addItem(withTitle:"Render Region",action:#selector(toggleRegion),keyEquivalent:"5").target = self
        render.addItem(withTitle:"Render Full Frame",action:#selector(fullFrame),keyEquivalent:"R").target = self
        let stop = render.addItem(withTitle:"Cancel Render",action:#selector(cancel),keyEquivalent:"\u{1b}")
        stop.keyEquivalentModifierMask = []
        render.addItem(.separator())
        render.addItem(withTitle:"Save Render Preset…",action:#selector(savePreset),keyEquivalent:"P").target = self
        render.addItem(withTitle:"Manage Render Presets…",action:#selector(managePresets),keyEquivalent:"").target = self
        render.addItem(.separator())
        render.addItem(withTitle:"Render Jobs…",action:#selector(renderJobs),keyEquivalent:"J").target = self
        render.addItem(withTitle:"Siri & Shortcuts…",action:#selector(voiceSettings),keyEquivalent:"K").target = self
        let windows = menu("Window")
        windows.addItem(withTitle:"Minimize",action:#selector(NSWindow.performMiniaturize(_:)),keyEquivalent:"m")
        windows.addItem(withTitle:"Zoom",action:#selector(NSWindow.performZoom(_:)),keyEquivalent:"")
        let sizes = NSMenu(title:"Window Size")
        windows.addItem(withTitle:"Window Size",action:nil,keyEquivalent:"").submenu = sizes
        for preset in WorkspaceSize.allCases {
            sizes.addItem(withTitle:preset.rawValue,action:#selector(resizeWorkspace(_:)),keyEquivalent:"").target = self
        }
        NSApp.windowsMenu = windows
        let help = menu("Help")
        help.addItem(withTitle:"Mote User Guide",action:#selector(userGuide),keyEquivalent:"?").target = self
        help.addItem(withTitle:"Search Guide Online…",action:#selector(searchGuide),keyEquivalent:"").target = self
        help.addItem(.separator())
        for destination in SupportDestination.allCases {
            help.addItem(withTitle:destination.rawValue,action:#selector(openSupport(_:)),keyEquivalent:"").target = self
        }
        help.addItem(.separator())
        help.addItem(withTitle:"Support & Diagnostics…",action:#selector(showSupport),keyEquivalent:"").target = self
        for report in SupportReport.allCases {
            help.addItem(withTitle:report.command,action:#selector(copyReport(_:)),keyEquivalent:"").target = self
        }
        NSApp.mainMenu = bar
        NSApp.helpMenu = help
    }
    #if MOTE_SPARKLE
    @MainActor @objc func checkUpdates() { updates.check() }
    @MainActor @objc func updateSettings() { updates.showSettings() }
    #endif
    func validateMenuItem(_ item:NSMenuItem) -> Bool {
        if item.action == #selector(clearRecentScenes) { return !model.recents.isEmpty }
        if item.action == #selector(reopenScene(_:)) { return !model.saving && !model.loading && window.attachedSheet == nil }
        if item.action == #selector(resizeWorkspace(_:)) { return !window.styleMask.contains(.fullScreen) && window.attachedSheet == nil }
        if item.action == #selector(findScene) { return model.source != nil && window.attachedSheet == nil }
        if item.action == #selector(replaceScene) || item.action == #selector(organiseScene) {
            return model.canOrganise && window.attachedSheet == nil
        }
        if item.action == #selector(showSupport) { return window.attachedSheet == nil }
        if item.action == #selector(renderJobs) { return window.attachedSheet == nil && !model.jobsSheet }
        if item.action == #selector(voiceSettings) { return window.attachedSheet == nil && !model.voiceSheet }
        if item.action == #selector(chooseInspection) { return window.attachedSheet == nil && inspection == nil }
        if item.action == #selector(savePreset) || item.action == #selector(managePresets) {
            return model.canShowPresets && window.attachedSheet == nil
        }
        #if MOTE_SPARKLE
        if item.action == #selector(checkUpdates) { return updates.canCheck }
        #endif
        if item.action == #selector(undoEdit) || item.action == #selector(redoEdit) {
            let redo = item.action == #selector(redoEdit)
            if let text = NSApp.keyWindow?.firstResponder as? NSTextView {
                let manager = text.undoManager
                item.title = redo ? manager?.redoMenuItemTitle ?? "Redo" : manager?.undoMenuItemTitle ?? "Undo"
                return (redo ? manager?.canRedo : manager?.canUndo) == true
            }
            item.title = redo ? model.redoTitle : model.undoTitle
            return NSApp.keyWindow === window && window.attachedSheet == nil && (redo ? model.canRedo : model.canUndo)
        }
        if item.action == #selector(toggleRegion) {
            item.state = model.region.active ? .on : .off
            return model.region.active || model.canStartRegion
        }
        if item.action == #selector(fullFrame) { return !model.rendering && model.source != nil && !model.loading }
        if item.action == #selector(exportSequence) || item.action == #selector(exportMovie) { return !model.saving && !model.loading && window.attachedSheet == nil }
        if item.action == #selector(exportRange) { return model.canRenderRange && window.attachedSheet == nil }
        if item.action == #selector(exportRegion(_:)) {
            return model.region.result != nil && !model.saving && window.attachedSheet == nil
        }
        if item.action == #selector(png) || item.action == #selector(exr) || item.action == #selector(rgba) ||
           item.action == #selector(exportSet) {
            return model.completed != nil && !model.saving && window.attachedSheet == nil
        }
        if item.action == #selector(exportGLTF) || item.action == #selector(exportOBJ) || item.action == #selector(exportMesh) {
            return model.canExportScene && window.attachedSheet == nil
        }
        if item.action == #selector(exportUSD) { return model.canExportUSD && window.attachedSheet == nil }
        if item.action == #selector(finish) { return model.canFinish && window.attachedSheet == nil }
        if item.action == #selector(frameView) {
            return model.exploring && !(window.firstResponder is NSTextView) && window.attachedSheet == nil
        }
        return true
    }
    @objc func openScene() { model.choose() }
    @objc func renderJobs() { model.jobsSheet = true }
    @objc func voiceSettings() { model.voiceSheet = true }
    @objc func savePreset() { model.showPresets(save:true) }
    @objc func managePresets() { model.showPresets(save:false) }
    static let guideSite = URL(string:"https://moterenderer.com/guide/")!
    static var guideURL: URL {
        Bundle.main.url(forResource:"Mote-User-Guide",withExtension:"pdf")
            ?? guideSite.appendingPathComponent("Mote-User-Guide.pdf")
    }
    @objc func userGuide() { NSWorkspace.shared.open(Self.guideURL) }
    @objc func searchGuide() { NSWorkspace.shared.open(Self.guideSite) }
    @objc func exportGLTF() { model.exportScene(.gltf) }
    @objc func exportOBJ() { model.exportScene(.obj) }
    @objc func exportMesh() { model.exportScene(.mesh) }
    @objc func exportUSD() { model.exportUSD() }
    @objc func saveScene() { if model.source != nil { model.export(.mote) } }
    @objc func finish() { model.finishRender() }
    @objc func rgba() { if model.completed != nil { model.export(.rgba) } }
    @objc func exportSet() { if model.completed != nil { model.exportSet() } }
    @objc func exportMovie() { model.chooseMovie() }
    @objc func exportSequence() { model.chooseSequence() }
    @objc func exportRange() { if model.canRenderRange { model.showingRange = true } }
    @objc func exportRegion(_ sender:NSMenuItem) {
        guard let raw = sender.representedObject as? String, let type = Output(rawValue:raw),
              type != .mote, model.region.result != nil else { return }
        model.export(type,regionOnly:true)
    }
    @objc func png() { if model.completed != nil { model.export(.png) } }
    @objc func exr() { if model.completed != nil { model.export(.exr) } }
    // NSWindow claims the standard undo: selector even with an empty
    // undo manager. Route scene history explicitly, preserving text edits.
    @objc func undoEdit() { history(redo:false) }
    @objc func redoEdit() { history(redo:true) }
    private func history(redo:Bool) {
        if let text = NSApp.keyWindow?.firstResponder as? NSTextView {
            if redo { text.undoManager?.redo() } else { text.undoManager?.undo() }
        } else if NSApp.keyWindow === window && window.attachedSheet == nil {
            model.undo(redo)
        }
    }
    @objc func explore() { if model.exploring { model.leaveView() } else { model.explore() } }
    @objc func frameView() { if model.exploring { model.frameView() } }
    @objc func pixels() { if !model.exploring { model.zoomPixels() } }
    @objc func fit() { model.fit() }
    @objc func left() { model.toggleLeft() }
    @objc func right() { model.toggleRight() }
    @objc func examples() { model.showExamples.toggle() }
    @objc func appearance() {
        NSApp.appearance = NSAppearance(named:NSApp.appearance?.name == .darkAqua ? .aqua : .darkAqua)
    }
    @objc func toggleRegion() { model.toggleRegion() }
    @objc func fullFrame() { model.renderFull() }
    @objc func start() { model.render() }
    @objc func cancel() { model.cancel() }
}

let application = NSApplication.shared
let delegate = AppDelegate()
application.setActivationPolicy(.regular)
application.delegate = delegate
application.run()
