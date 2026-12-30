import AppKit

extension AppChecks {
    func checkWorkspace() async throws {
        let image = try await finished("Sunbreak")
        let window = app.window!
        guard let main = NSApp.mainMenu,let help = main.item(withTitle:"Help")?.submenu,
              let file = main.item(withTitle:"File")?.submenu,
              let sizes = main.item(withTitle:"Window")?.submenu?.item(withTitle:"Window Size")?.submenu,
              let edit = main.item(withTitle:"Edit")?.submenu else { throw AppError("Missing workspace menus") }
        for title in SupportReport.allCases.map(\.command) + SupportDestination.allCases.map(\.rawValue) {
            try require(help.item(withTitle:title)?.target === app,"Missing help command " + title)
        }
        try require(edit.item(withTitle:"Find…")?.keyEquivalent == "f" &&
                    edit.item(withTitle:"Find and Replace…")?.keyEquivalentModifierMask == [.command,.option],"Find shortcuts")
        try require(file.item(withTitle:"Open Recent")?.submenu === app.recentMenu,"Missing recents")
        let secret = "Private-Folder"
        model.recents = ["A","B"].map { folder.appendingPathComponent(secret+"/"+$0+"/Scene.mote") }
        app.menuNeedsUpdate(app.recentMenu)
        let recents = app.recentMenu.items
        try require(recents.count == 4 && recents[0].title != recents[1].title &&
                    recents[0].representedObject as? URL == model.recents.first,"Duplicate recent documents")
        app.clearRecentScenes()
        try require(model.recents.isEmpty,"Test recents were not cleared")
        model.activity.record(secret)
        let board = NSPasteboard.withUniqueName()
        defer { board.releaseGlobally() }
        let bounded = ActivityLog()
        for _ in 0..<110 { bounded.record("Rendering") }
        try require(bounded.events.count == 100,"Unbounded debug log")
        for mode in SupportReport.allCases {
            let text = mode.text(model)
            try require(!text.contains(secret) && !text.contains("Sunbreak") && !text.contains("/") &&
                        SupportReport.copy(text,to:board) && board.string(forType:.string) == text,"Private copy or pasted path")
        }
        try require(SupportReport.log.text(model).contains("Render complete") &&
                    SupportReport.settings.text(model).contains("GPU shading"),"Missing render information")
        app.showSupport()
        try await wait("support") { window.attachedSheet != nil }
        try await settle()
        try await mark("Support \(window.attachedSheet!.windowNumber)")
        model.supportSheet = false
        try await wait("dismiss support") { window.attachedSheet == nil }

        let original = window.frame
        window.setContentSize(window.minSize)
        try await settle()
        try require(window.frame.width == 840 && window.frame.height == 560 && model.compact &&
                    model.rightVisible && !model.leftVisible,"Minimum workspace")
        try await mark("Compact")
        app.findScene()
        try await wait("focus outline") { model.leftVisible && !model.rightVisible && window.firstResponder is NSTextView }
        window.makeFirstResponder(nil)
        app.resizeWorkspace(sizes.item(withTitle:"Standard")!)
        try await settle()
        try require(!model.compact && model.rightVisible && model.leftVisible,"Restore panels")
        window.setFrame(original,display:true)
        model.findRequest = 0
        model.live = false
        let started = ExportReceipt.now
        let objects = model.sceneEntries.filter { $0.kind == .object }
        let trees = objects.filter { $0.matches("cedar ") }
        let lookup = (ExportReceipt.now-started)*1000
        try require(objects.count == 4205 && trees.count > 10,"Forest outline")
        let ids = model.shot.instances.map { $0["id"] as? String }
        let group = BatchPlan(action:.folder,group:"Forest/North")
        let t = ExportReceipt.now
        try model.apply(group,to:trees)
        let tagged = model.sceneEntries.filter { $0.group == group.group }
        let full = SceneTree.rows(tagged,kind:.object,order:.name,closed:[])
        let closed = SceneTree.rows(tagged,kind:.object,order:.name,closed:["Objects/Forest/North"])
        let grouped = (ExportReceipt.now-t)*1000
        try require(tagged.count == trees.count && full.count == tagged.count+2 && closed.count == 2 &&
                    full[2].title == "Cedar 1" && full[3].title == "Cedar 2","Nested tree order")
        let rename = BatchPlan(find:"cedar",replacement:"Pine")
        var sensitive = rename
        sensitive.exactCase = true
        try require(!sensitive.accepts(trees[0]) && rename.accepts(trees[0]),"Case-sensitive replacement")
        model.organiser = OrganiserRequest(scope:.object,filter:"Forest",focused:tagged[0].id,plan:rename)
        try await wait("organise sheet") { window.attachedSheet != nil }
        try await settle()
        try await mark("Organise \(window.attachedSheet!.windowNumber)")
        model.organiser = nil
        try await wait("dismiss organiser") { window.attachedSheet == nil }
        let start = ExportReceipt.now
        try model.apply(rename,to:tagged)
        let renamed = (ExportReceipt.now-start)*1000
        try require(model.modified && model.objectName(0) == "Pine 1" && model.shot.instances.map { $0["id"] as? String } == ids,
                    "Rename damaged identities")
        model.undo()
        try require(model.objectName(0) == "Cedar 1","Batch undo")
        model.undo(true)
        try require(model.objectName(0) == "Pine 1" && model.completed?.image === image &&
                    model.phase == "Render complete" && !model.rendering,"Unexpected redraw")
        let version = model.shot.revision
        do { try model.apply(BatchPlan(action:.folder,group:"wrong//path"),to:tagged) } catch {}
        try require(model.shot.revision == version && !BatchEdit.validName(" bad"),"Invalid metadata committed")
        try await save("Forest",.mote)
        let saved = try Workspace.read(folder.appendingPathComponent("Forest.mote"))
        let records = saved["instances"] as! [Record]
        try require(records[0]["label"] as? String == "Pine 1" && records[0]["group"] as? String == group.group &&
                    !model.modified,"Saved names or paths")
        let targets = model.sceneEntries.filter { $0.matches("Pine ") && $0.kind == .object }
        try model.apply(BatchPlan(action:.hide),to:targets)
        try require(model.shot.instances[0]["mask"] as? Int == 0,"Hide objects")
        model.undo()
        try require(!model.modified,"Hidden items undo")
        let materialEntries = model.sceneEntries.filter { $0.kind == .material }
        let firstMaterial = materialEntries[0], secondMaterial = materialEntries[1]
        try model.apply(BatchPlan(find:firstMaterial.name,replacement:secondMaterial.name),to:[firstMaterial])
        try require(model.materialName(0) == model.materialName(1) && firstMaterial.id != secondMaterial.id,
                    "Equal material names must keep separate identities")
        model.undo()
        let lamps = model.sceneEntries.filter { $0.kind == .light }
        let materials = model.sceneEntries.filter { BatchPlan(action:.darken).accepts($0) }
        try require(!lamps.isEmpty && !materials.isEmpty,"Missing test lights or materials")
        let lights = model.shot.lights, surfaces = model.shot.materials
        try model.apply(BatchPlan(action:.dim),to:lamps)
        try require(!NSArray(array:lights).isEqual(to:model.shot.lights),"Light power unchanged")
        model.undo()
        try model.apply(BatchPlan(action:.darken),to:materials)
        try require(!NSArray(array:surfaces).isEqual(to:model.shot.materials),"Materials unchanged")
        model.undo()
        try require(!model.modified && model.completed?.image === image,"History or film changed")
        print(String(format:"Workspace checks PASS · %d objects · %d trees · search %.2f ms · group and sort %.2f ms · rename %.2f ms",
                     objects.count,trees.count,lookup,grouped,renamed))
    }
}
