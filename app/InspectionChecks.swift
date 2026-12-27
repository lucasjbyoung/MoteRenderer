import AppKit

extension AppChecks {
    func checkInspection() async throws {
        let first = try await finished("Studio")
        try require(Set(InspectionFile.formats.keys) == Set(Workspace.sceneExtensions),"Inspection format drift")
        let menu = NSApp.mainMenu?.item(withTitle:"File")?.submenu
        menu?.update()
        try require(menu?.item(withTitle:"Inspect Scene…")?.isEnabled == true,"Missing Inspect Scene")
        for name in ["directory.mote","alias.mote","wrong.txt"] {
            let file = folder.appendingPathComponent(name)
            try require((try? InspectionFile(file)) == nil,"Unexpected input \(name)")
        }
        try require((try? InspectionFile(URL(string:"https://example.invalid/input.mote")!)) == nil,"Remote URL")
        for name in ["large.mote","Cards.gltf","Mosaic.usdz"] {
            let file = try InspectionFile(folder.appendingPathComponent(name))
            try require(!file.previewable,"Expected full app for \(name)")
        }
        let bad = folder.appendingPathComponent("broken.mote")
        let old = try InspectionFile(bad)
        try Data("{}".utf8).write(to:bad)
        try require((try? old.recheck()) == nil,"Stale input accepted")
        let broken = SceneInspection()
        broken.select(bad)
        broken.render()
        try await wait("invalid inspection") { !broken.busy }
        try require(broken.message != nil && broken.preview == nil,"Expected an error")
        broken.close()

        for name in ["Mosaic Study.mote","Spiral.ply","Spiral.stl"] {
            let source = folder.appendingPathComponent(name)
            app.inspect(source)
            try await wait("inspection sheet") { app.window.attachedSheet != nil }
            guard let session = app.inspection, let sheet = app.window.attachedSheet else {
                throw AppError("Missing inspection session")
            }
            try require(session.file?.previewable == true && session.preview == nil,"Unexpected automatic render")
            session.render()
            session.stop()
            try require(!session.busy && session.preview == nil,"Cancellation")
            session.render()
            try await wait("Metal inspection") { !session.busy }
            guard let result = session.preview else { throw AppError(session.message ?? "Inspection failed") }
            let image = result.image
            try require(image.samples == 8 && image.width <= 480 && image.height <= 300 &&
                        image.gpuMilliseconds > 0 && result.meshes > 0 && result.materials > 0,"Preview details")
            print(String(format:"RENDER Inspect %@ %lux%lu in %.2f ms GPU %.2f ms",name,image.width,image.height,
                         result.seconds*1000,image.gpuMilliseconds))
            let key = source.pathExtension
            try image.rgba.write(to:folder.appendingPathComponent("inspect-"+key+".rgba"))
            if key == "mote" {
                try await mark("Inspect \(sheet.windowNumber)")
                session.render()
                try await wait("inspection repeat") { !session.busy }
                try require(session.preview?.image.rgba == image.rgba,"Inspection replay")
            }
            app.finishInspection(open:false)
            try await wait("close inspection") { app.inspection == nil && app.window.attachedSheet == nil }
            try require(session.closed && model.completed?.image === first && !model.modified,"Inspection changed scene")
        }
        let selected = folder.appendingPathComponent("Mosaic Study.mote")
        app.inspect(selected)
        try await wait("inspection reopen") { app.window.attachedSheet != nil }
        app.finishInspection(open:true)
        try await wait("open inspected scene") { model.source == selected && !model.loading }
        _ = try await finished("Mosaic Study")
        print("Inspection stopped, replayed, closed and opened PASS")
    }
}
