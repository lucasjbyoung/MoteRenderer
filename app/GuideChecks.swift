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
        try await checkJobsSheet()
        try await checkMovie()
        let direct = try await checkDirectSequence()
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
        try require(CheckMoteProgress.workspace(model)?.contains("app range") == true,"Range status")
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
        for index in 0..<13 {
            let raw=try Data(contentsOf:url.appendingPathComponent("frame-\(1+index*3)/frame.png"))
            let image=try Data(contentsOf:direct.appendingPathComponent("Drift.\(1001+index).png"))
            try require(image == raw,"Direct image differs from verified range at \(index)")
        }
        print("Direct image sequence, 13 exact images, playhead, cancellation and collision PASS")
        range.exportMovie()
        guard let movie=range.movie else { throw AppError("No saved movie controls") }
        try require(!movie.needsRender && movie.plan?["ticks"] as? Int==37,"Wrong saved movie")
        movie.codec="prores422"
        movie.run(model,to:folder.appendingPathComponent("Saved.mov"))
        try await wait("Saved movie") { !movie.busy }
        try require(movie.receipt != nil,movie.issue ?? "No saved movie")
        range.movie=nil
        try await checkSequenceExport(range,from:url)
        try await checkMissingFrame(range)
        model.showingRange = false
        try await wait("Dismiss contact sheet") { app.window.attachedSheet == nil }
        print("Drift queue recovered \(partial) frames, 13 total, both review pages PASS")
    }

    private func checkMovie() async throws {
        let time=model.shot.time
        app.exportMovie()
        try await wait("Movie sheet") { app.window.attachedSheet != nil }
        guard let movie=model.movieDelivery else { throw AppError("Missing movie controls") }
        try require(movie.plan?["count"] as? Int==48 && movie.codec=="h264","Wrong movie defaults")
        movie.end="49"
        try require(movie.plan==nil,"Out of bounds movie")
        movie.end="37"; movie.step="3"
        movie.rate="custom"; movie.denominator="0"
        try require(movie.plan==nil,"Invalid playback rate")
        movie.rate="source"; movie.codec="prores4444"
        try require(movie.plan?["duration"] as? [Int]==[37,24],"Wrong movie duration")
        try await Task.sleep(nanoseconds:450_000_000)
        try await mark("Movie")
        let dest=folder.appendingPathComponent("Direct.mov")
        movie.run(model,to:dest)
        try await wait("Cancel movie after frame") { movie.progress>0 || !movie.busy }
        try require(movie.busy,movie.issue ?? "Movie finished before cancellation")
        movie.job?.cancel()
        try await wait("Movie stopped") { !movie.busy }
        try require(!FileManager.default.fileExists(atPath:dest.path) && movie.issue != nil,"Partial movie")
        movie.run(model,to:dest)
        try await wait("Direct movie") { !movie.busy }
        guard let output=movie.receipt else { throw AppError(movie.issue ?? "No movie") }
        let bytes=try Data(contentsOf:dest)
        try require(movie.cached && bytes.count>1000 && bytes[4..<8]==Data("ftyp".utf8),"Missing MOV")
        movie.codec="h264"; movie.rate="24000/1001"; movie.timing="consecutive"
        try require(movie.cached && movie.plan?["duration"] as? [Int]==[13013,24000],"Changed cached timing")
        let copy=folder.appendingPathComponent("Review.mp4")
        movie.run(model,to:copy)
        try await wait("Re-encode") { !movie.busy }
        guard let second=movie.receipt else { throw AppError(movie.issue ?? "No MP4") }
        try require(model.lastExport==copy && model.shot.time==time,"Movie changed playhead")
        movie.run(model,to:copy)
        try require(movie.issue != nil && !movie.busy && model.lastExport==copy,"Overwrote movie")
        movie.end="36"
        try require(!movie.cached,"Stale movie frames")
        model.movieDelivery=nil
        try await wait("Dismiss movie") { app.window.attachedSheet == nil }
        print(String(format:"Movie direct 4444 %.2f ms, cached H.264 %.2f ms, playhead and cancel PASS",
                     output.seconds*1000,second.seconds*1000))
    }

    private func checkDirectSequence() async throws -> URL {
        let time=model.shot.time
        app.exportSequence()
        try await wait("Direct sequence sheet") { app.window.attachedSheet != nil }
        guard let session=model.sequenceDelivery, let window=app.window.attachedSheet else {
            throw AppError("Image Sequence did not open the current shot")
        }
        try require(session.direct && session.source == nil && session.ready && session.range == [1,48,1,48],
                    "Expected Drift defaults without any saved range")
        session.end="49"
        try require(!session.ready && session.issue != nil,"Out-of-shot range accepted")
        session.end="37"; session.step="0"
        try require(!session.ready,"Zero step accepted")
        session.step="3"; session.consecutive=true; session.firstNumber="1001"; session.pattern="Drift.{frame}"
        let names=session.plan?["preview"] as? [Record]
        try require(names?.last?["name"] as? String == "Drift.1013.png","Wrong direct preview")
        try await Task.sleep(nanoseconds:500_000_000)
        try await mark("ImageSequence \(window.windowNumber)")
        let dest=folder.appendingPathComponent("Direct frames")
        let fm=FileManager.default
        session.run(model,to:dest)
        try await wait("First image") { session.completed>0 || !session.busy }
        try require(session.busy && !fm.fileExists(atPath:dest.path),session.issue ?? "Exposed partial sequence")
        session.job?.cancel()
        try await wait("Cancel direct sequence") { !session.busy }
        try require(!fm.fileExists(atPath:dest.path) && session.issue != nil && !model.saving,"Partial output on cancel")
        session.run(model,to:dest)
        try await wait("Direct image sequence") { !session.busy }
        guard let receipt=session.receipt else { throw AppError(session.issue ?? "Missing export receipt") }
        let files=try fm.contentsOfDirectory(atPath:dest.path)
        try require(files.count == 13 && model.lastExport == dest && session.completed == 13,"Unexpected sequence contents")
        print(String(format:"Direct sequence 13 PNG %.2f ms",receipt.seconds*1000))
        session.run(model,to:dest)
        try await wait("Refuse direct collision") { !session.busy }
        try require(session.issue != nil && model.lastExport == dest,"Existing images replaced")
        session.end="1"; session.format="tiff"; session.consecutive=false
        let linear=folder.appendingPathComponent("Direct linear")
        session.run(model,to:linear)
        try await wait("Direct TIFF") { !session.busy }
        let tiff=try Data(contentsOf:linear.appendingPathComponent("Drift.0001.tiff"))
        try require(NSBitmapImageRep(data:tiff)?.pixelsWide == 320 && time == model.shot.time,
                    "Missing direct TIFF or playhead changed")
        model.sequenceDelivery=nil
        try await wait("Dismiss image sequence") { app.window.attachedSheet == nil }
        return dest
    }

    private func checkSequenceExport(_ range:FrameQueue,from url:URL) async throws {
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
        let direct=SequenceDelivery(shot:model.shot,title:model.title)
        direct.end="3"
        let failed=folder.appendingPathComponent("Direct lens failure")
        direct.run(model,to:failed)
        try await wait("Reject failed direct render") { !direct.busy }
        try require(direct.issue?.contains("Frame 2") == true && !FileManager.default.fileExists(atPath:failed.path),
                    "Failed frame lost its reason or published a partial image sequence")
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
        model.setFogShape("Wedge")
        try await wait("wedge") { !model.checkingFog }
        model.render()
        let ridge = try await finished("Forest wedge")
        try require(model.fogShape == "Wedge" && model.mediumStats?["shape"] as? String == "convex_mesh" &&
                    ridge.rgba != forest.rgba && ridge.geometry == forest.geometry,"Wedge fog passes")
        model.setFogMirror("X")
        try await wait("mirror wedge") { !model.checkingFog }
        model.render()
        let reflected = try await finished("Mirrored wedge")
        try await wait("wedge drawable") { lastSample == reflected.samples && lastPass == 0 }
        try require(model.fogMirror == "X" && reflected.rgba != ridge.rgba &&
                    reflected.geometry == ridge.geometry,"Mirrored wedge passes")
        model.select(.fog)
        try await mark("ForestWedge")
        model.setFogShape("Pyramid")
        try await wait("pyramid") { !model.checkingFog }
        try require(model.fogShape == "Pyramid" && model.fogMirror == "None","Pyramid validation")
        model.undo()
        try require(model.fogShape == "Wedge" && model.fogMirror == "X","Restore wedge")
        model.undo()
        model.undo()
        try require(model.fogBoundary == nil && model.fogShape == "Box","Restore fog box")
        print("Convex fog, mirror, unchanged geometry and undo PASS")
        model.splitFog()
        try await wait("split fog") { !model.checkingFog }
        try require(model.secondFog != nil && !model.canSplitFog,"Create two local regions")
        model.setFogShape("Wedge")
        try await wait("near wedge") { !model.checkingFog }
        model.render()
        let pair=try await finished("Two fog regions")
        try require(pair.geometry==forest.geometry && pair.rgba != forest.rgba,"Paired fog passes")
        model.swapFog()
        try await wait("far fog") { !model.checkingFog }
        try require(model.fogShape=="Box" && model.secondFog?["boundary"] != nil,"Swap fog regions")
        model.render()
        let swapped=try await finished("Swapped fog")
        try await wait("split drawable") { lastSample == swapped.samples && lastPass == 0 }
        try require(pair.rgba==swapped.rgba && pair.geometry==swapped.geometry,"Pair order independence")
        model.select(.fog)
        try await mark("ForestPair")
        try require(model.fogOverlap=="Separate" && !model.canAlignFog,"Separated by default")
        model.setFogOverlap("Add")
        try await wait("Add overlap") { !model.checkingFog }
        try require(model.canAlignFog,"Move either bank")
        model.alignFog()
        try await wait("Match centres") { !model.checkingFog }
        try require(!model.canAlignFog && model.fogOverlap=="Add","Overlapping centres")
        model.render()
        let mixed=try await finished("Overlapping fog")
        try await wait("Overlap drawable") { lastSample == mixed.samples && lastPass == 0 }
        try require(mixed.geometry==pair.geometry && mixed.rgba != pair.rgba &&
                    model.mediumStats?["overlap"] as? String == "add","Add both fog banks")
        try await mark("ForestOverlap")
        model.setFogOverlap("Second")
        try await wait("Wedge priority") { !model.checkingFog }
        model.render()
        let priority=try await finished("Priority fog")
        try require(priority.geometry==mixed.geometry && priority.rgba != mixed.rgba,"Priority replaces mist")
        model.swapFog()
        try await wait("Swap priority") { !model.checkingFog }
        try require(model.fogOverlap=="First" && model.fogShape=="Wedge","Keep priority on the wedge")
        model.render()
        let reordered=try await finished("Swapped priority")
        try require(reordered.rgba==priority.rgba && reordered.geometry==priority.geometry,"Priority replay")
        model.removeSecondFog()
        try await wait("Remove overlap") { !model.checkingFog }
        try require(model.fog?["overlap"] == nil && model.secondFog == nil,"Clear overlap on removal")
        for _ in 0..<5 { model.undo() }
        try require(model.fogOverlap=="Separate" && model.fogShape=="Box" &&
                    model.secondFog?["boundary"] != nil,"Restore separated pair")
        print("Overlapping fog, priority swap, removal and undo PASS")
        model.removeSecondFog()
        try await wait("remove second fog") { !model.checkingFog }
        try require(model.secondFog == nil && model.canSplitFog,"Remove second region")
        model.undo()
        try require(model.secondFog != nil,"Restore both regions")
        model.undo()
        model.undo()
        model.undo()
        try require(model.secondFog == nil && model.fogBoundary == nil && model.canSplitFog,"Restore one box")
        print("Fog regions, swapped exact film, geometry, removal and undo PASS")
        model.animateFog()
        try await wait("animate uniform fog") { !model.checkingFog }
        try require(model.fogProfile == "Wisps" && model.densityKeys.count == 2 &&
                    model.densityKeys.last?["offset"] as? [Int] == [0,8,0],"Animate Wisps")
        model.undo()
        try require(model.fogDensity == nil && model.shot.animation == nil,"Undo Animate Wisps")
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
        model.setFogProfile("Wisps")
        try await wait("forest wisps") { !model.checkingFog }
        model.setFogStorage("Sparse")
        model.render()
        let ribbons = try await finished("Forest wisps")
        try await wait("wisps drawable") { lastSample == ribbons.samples && lastPass == 0 }
        try require(model.fogStorage == "Sparse" && ribbons.rgba != shaped.rgba &&
                    ribbons.geometry == forest.geometry &&
                    (model.mediumStats?["density"] as? Record)?["render_bytes"] as? Int == 172032,
                    "Forest wisps grid")
        try await mark("ForestWisps")
        try require(model.canLayerFog,"Static grid accepts a bank")
        model.layerFog()
        try await wait("Layer wisps") { !model.checkingFog }
        try require(!model.canLayerFog && model.fogOverlap=="Add" && model.fogProfile=="Wisps" &&
                    model.secondDensity == nil,"One grid in the pair")
        model.edit(scene:false) { $0.options["spp"]=128 }
        model.render()
        let layered = try await finished("Layered wisps")
        try await wait("Layer drawable") { lastSample == layered.samples && lastPass == 0 }
        try require(layered.geometry==ribbons.geometry && layered.samples==128 &&
                    (model.mediumStats?["density"] as? Record)?["render_bytes"] as? Int == 172032,
                    "Reuse the sparse field")
        try await mark("ForestLayer")
        model.swapFog()
        try await wait("Swap grid") { !model.checkingFog }
        model.setFogProfile("Billows")
        try await wait("Second field") { !model.checkingFog }
        try require(model.fogProfile=="Billows" && model.secondDensity != nil,"Both fields present")
        model.render()
        let dual=try await finished("Two grids")
        try await wait("Two grids drawable") { lastSample == dual.samples && lastPass == 0 }
        try require(dual.rgba != layered.rgba && dual.geometry==layered.geometry,"Two-grid shading")
        try await mark("ForestTwoGrids")
        model.swapFog()
        try await wait("Swap fields") { !model.checkingFog }
        model.render()
        let swappedFields=try await finished("Two grids swapped")
        try require(model.fogProfile=="Wisps" && swappedFields.rgba==dual.rgba &&
                    swappedFields.geometry==dual.geometry,"Swap both grids")
        model.undo()
        model.undo()
        try require(model.fogDensity == nil && model.secondDensity != nil,"Remove just the second field")
        print("Two static grids, swap and undo PASS")
        model.render()
        let swappedGrid=try await finished("Swapped wisps")
        let other=model.mediumStats?["second"] as? Record
        try require(layered.rgba==swappedGrid.rgba && layered.geometry==swappedGrid.geometry &&
                    (other?["density"] as? Record)?["profile"] as? String == "wisps","Grid replay and reports")
        model.undo()
        model.undo()
        model.undo()
        try require(model.canLayerFog && model.fogProfile=="Wisps" && model.shot.spp==256,"Restore one grid")
        print("Static grid, uniform bank, swap, storage and undo PASS")
        model.setFogRotation([0,0,12])
        model.render()
        let slope = try await finished("Forest rotation")
        try await wait("rotated drawable") { lastSample == slope.samples && lastPass == 0 }
        try require(model.fogRotation == [0,0,12] && slope.rgba != ribbons.rgba &&
                    slope.geometry == forest.geometry,"Rotated forest mist")
        try await mark("ForestRotation")
        model.undo()
        model.animateFog()
        try await wait("forest keys") { !model.checkingFog }
        try require(model.densityKeys.count == 2 && model.shot.time == 1,"Missing density keys")
        lastSample = 0
        model.seek(25)
        let lift = try await finished("Forest motion")
        try await wait("moving fog drawable") { lastSample == lift.samples && lastPass == 0 }
        let motion = (model.mediumStats?["density"] as? Record)?["motion"] as? Record
        try require(lift.rgba != ribbons.rgba && lift.geometry == ribbons.geometry &&
                    motion?["mix"] as? Double == 0.5 && motion?["key_bytes"] as? Int == 2097152,
                    "Animated forest mist")
        try await mark("ForestMotion")
        model.enableFogVelocity()
        model.render()
        let moving = try await finished("Matched velocity")
        try require(moving.geometry == lift.geometry && moving.rgba != lift.rgba &&
                    model.fogVelocity?["vector"] as? [Double] == [0,0.9375,0],"Velocity from key offsets")
        model.layerFog()
        try await wait("Moving bank") { !model.checkingFog }
        model.edit(scene:false) { $0.options["spp"]=128 }
        model.render()
        let windBank = try await finished("Layered wind")
        try await wait("Wind bank drawable") { lastSample == windBank.samples && lastPass == 0 }
        try require(model.secondFog != nil && model.fogVelocity != nil && windBank.geometry == lift.geometry &&
                    windBank.rgba != layered.rgba && model.shot.time == 25,"Layered motion")
        try await mark("ForestLayerMotion")
        model.swapFog()
        try await wait("Swapped wind") { !model.checkingFog }
        model.removeSecondFog()
        try require(!model.checkingFog && model.protectsFogTrack,"Protect animated grid")
        model.render()
        let swapWind = try await finished("Swapped wind")
        try require(swapWind.rgba == windBank.rgba && swapWind.geometry == windBank.geometry,
                    "Swap changed density motion")
        // Two Wisps tracks can share a SwiftUI view identity. A retimed key
        // on one must never choose a later key on its neighbour.
        model.setFogProfile("Wisps")
        try await wait("Matching neighbour") { !model.checkingFog }
        model.animateFog()
        try await wait("Matching keys") { !model.checkingFog }
        model.changeDensityKeys([["time":1],["time":30]])
        try await wait("Neighbour key") { !model.checkingFog }
        model.swapFog()
        try await wait("First Wisps") { !model.checkingFog }
        model.changeDensityKeys([["time":1],["time":40]],focus:.key(40))
        try await wait("Retime Wisps") { !model.checkingFog }
        try require(model.fogProfile=="Wisps" && model.selectedDensityKey==40 && model.densityKeyIndex==1,"Retime selection")
        model.swapFog()
        try await wait("Second Wisps") { !model.checkingFog }
        try require(model.fogProfile=="Wisps" && model.densityKeys.last?["time"] as? Int == 30 &&
                    model.shot.time==25 && model.densityKeyIndex==0,"Reset the key at the playhead")
        model.changeDensityKeys([["time":30],["time":30]],focus:.key(30))
        try await wait("Reject duplicate key") { model.error != nil }
        model.error = nil
        try require(model.densityKeyIndex==0 && model.densityKeys.first?["time"] as? Int == 1,
                    "Rejected retime changed the selection")
        model.selectedDensityKey = 30
        model.restore()
        try require(model.selectedDensityKey==nil,"Reset kept a density key")
        model.undo()
        for _ in 0..<6 { model.undo() }
        try require(model.fogDensity==nil && model.protectsFogTrack,"Restore animated neighbour")
        print("Same-profile density key swap PASS")
        model.setFogProfile("Billows")
        try await wait("Moving neighbour") { !model.checkingFog }
        try require(model.densityTrack == nil && model.secondTrack != nil &&
                    model.shot.animation?["density"] == nil,"Keep ownership on adding a grid")
        model.animateFog(drift:true)
        try await wait("Add independent drift") { !model.checkingFog }
        model.setFogVelocity(["vector":[0.0,-0.9375,0]])
        try await wait("Reverse drift") { !model.checkingFog }
        model.render()
        let winds=try await finished("Two winds")
        try await wait("Two winds drawable") { lastSample == winds.samples && lastPass == 0 }
        try require(model.shot.time==25 && model.densityKeys.count==1 && model.protectsFogTrack &&
                    winds.rgba != windBank.rgba && winds.geometry==windBank.geometry,"Two moving grids")
        try await mark("ForestTwoWinds")
        model.swapFog()
        try await wait("Swap moving fields") { !model.checkingFog }
        model.removeSecondFog()
        try require(!model.checkingFog && model.densityKeys.count==2 && model.protectsFogTrack,"Both tracks protected")
        model.render()
        let reversed=try await finished("Swapped winds")
        try require(reversed.rgba==winds.rgba && reversed.geometry==winds.geometry,"Moving fields must swap exactly")
        model.changeDensityKeys([])
        try await wait("Clear one track") { !model.checkingFog }
        model.setFogProfile("Uniform")
        try await wait("Restore one owner") { !model.checkingFog }
        try require(model.shot.animation?["density_pair"] == nil && model.protectsFogTrack &&
                    model.shot.animation?["density"] != nil,"Restore single field format")
        for _ in 0..<6 { model.undo() }
        try require(model.fogDensity==nil && model.protectsFogTrack && model.shot.time==25,"Undo both tracks")
        print("Independent fog tracks, swap, protection and undo PASS")
        for _ in 0..<4 { model.undo() }
        try require(model.secondFog == nil && model.shot.spp == 256 && model.fogVelocity == nil &&
                    model.shot.time == 25,"Velocity undo")
        print("Layered wind, swap, protected keys and undo PASS")
        model.changeDensityKeys(model.densityKeys,interpolation:"hold")
        model.render()
        let held = try await finished("Held forest")
        try require(held.rgba == ribbons.rgba,"Hold must preserve the first field")
        model.addDensityKey()
        try await wait("insert key") { !model.checkingFog }
        try require(model.densityKeys.count == 3,"Missing middle key")
        var keys = model.densityKeys
        keys[1]["time"] = 26.5
        keys[1]["weight"] = 0.6
        model.changeDensityKeys(keys)
        try await wait("edit key") { !model.checkingFog }
        try require(model.densityKeys[1]["time"] as? Double == 26.5,"Key retime")
        model.changeDensityKeys([])
        try await wait("clear fog keys") { !model.checkingFog }
        try require(model.densityTrack == nil && model.shot.time == 25,"Lost timeline")
        for _ in 0..<5 { model.undo() }
        try require(model.shot.animation == nil && model.fogProfile == "Wisps","Fog history")
        print("Density animation, fractional key, hold, clear and undo PASS")
        model.animateFog(drift:true)
        try await wait("forest drift") { !model.checkingFog }
        try require(model.densityKeys.count == 1,"Drift needs one reference key")
        lastSample = 0
        model.seek(25)
        let drift = try await finished("Forest drift")
        try await wait("drift drawable") { lastSample == drift.samples && lastPass == 0 }
        let keyStats = (model.mediumStats?["density"] as? Record)?["motion"] as? Record
        let flow = keyStats?["velocity"] as? Record
        try require(drift.rgba == moving.rgba && drift.geometry == forest.geometry &&
                    flow?["lower_shift"] as? [Double] == [0,4,0] &&
                    flow?["escaped_sum"] as? Double == 0,"Translated single key")
        try await mark("ForestWind")
        model.addFogHeat()
        model.render()
        let hot = try await finished("Forest heat")
        try await wait("temperature drawable") { lastSample == hot.samples && lastPass == 0 }
        let heat = model.mediumStats?["temperature"] as? Record
        try require(hot.rgba != drift.rgba && hot.geometry == drift.geometry &&
                    heat?["mode"] as? String == "density" && heat?["max_kelvin"] as? Int == 2200,
                    "Temperature source or geometry")
        try await mark("ForestHeat")
        model.setFogHeat(["strength":0.0,"kelvin":2200.0,"base_kelvin":1200.0])
        model.render()
        let cold = try await finished("Heat disabled")
        try require(cold.rgba == drift.rgba && cold.geometry == drift.geometry,"Zero heat changed film")
        model.undo()
        try require(model.fogHeat?["strength"] as? Double == 0.25,"Restore thermal emission")
        model.undo()
        try require(model.fogHeat == nil && model.fogVelocity != nil,"Undo thermal emission")
        print("Thermal emission, velocity, zero strength and undo PASS")
        model.setFogVelocity(["vector":[0.0,0.9375,0],"scale":-1.0])
        try await wait("reverse drift") { !model.checkingFog }
        model.setFogVelocity(nil)
        try await wait("remove drift") { !model.checkingFog }
        try require(model.fogVelocity == nil && model.densityKeys.count == 1,"Dropped reference key")
        model.undo()
        try require(model.fogVelocity?["scale"] as? Double == -1,"Reverse velocity undo")
        model.undo()
        model.undo()
        try require(model.shot.animation == nil,"Undo drift")
        print("Velocity alignment, drift, reverse, removal and undo PASS")
        model.undo()
        model.undo()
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
        try await checkLakeGlass()
        print("Gallery guide controls PASS")
    }

    func checkWaves() async throws {
        model.live = false
        trackPresentation()
        model.open(Workspace.example("Breeze"))
        _ = try await finished("Breeze")
        model.edit(scene:false) { $0.options["spp"] = 128; $0.options["hit_order"] = "stable" }
        model.seek(47)
        let original = try await finished("Breeze frame 47")
        model.select(.object(0))
        model.editWaves { $0["scale"] = 1.5; $0["reverse"] = true }
        model.render()
        let changed = try await finished("Breeze reversed")
        try require(original.rgba != changed.rgba && original.geometry != changed.geometry,"Wave edit did not move the surface")
        try await mark("LakeWaves")
        try await save("LakeWaves",.rgba)
        try await save("LakeWaves",.mote)
        try changed.geometry!.write(to:folder.appendingPathComponent("LakeWaves.geom"))
        model.undoScene()
        try require((model.shot.animation?["waves"] as? Record)?["scale"] as? Double == 1,"Undo waves")
        model.undoScene(true)
        try require((model.shot.animation?["waves"] as? Record)?["reverse"] as? Bool == true,"Redo waves")
        model.open(folder.appendingPathComponent("LakeWaves.mote"))
        _ = try await finished("Breeze reopen")
        try require(model.shot.time == 47,"Saved wave playhead")
        model.edit(scene:false) { $0.options["spp"] = 128; $0.options["hit_order"] = "stable" }
        model.seek(42,scrubbing:true)
        model.seek(47,scrubbing:true)
        model.endScrub()
        let reopened = try await finished("Breeze scrub return")
        try require(changed.rgba == reopened.rgba && changed.geometry == reopened.geometry,"Reopened waves changed")
        print("Wave edit, geometry, history, saved clip and scrub replay PASS")
    }

    func checkVessel() async throws {
        model.live = false
        trackPresentation()
        model.open(Workspace.example("Sounding"))
        _ = try await finished("Sounding")
        model.edit(scene:false) { $0.options["spp"] = 256; $0.options["hit_order"] = "stable" }
        model.render()
        let original = try await finished("Sounding original")
        model.select(.object(0))
        try require(model.interiors?["model"] as? String == "vessel","Missing vessel diagnostic")
        model.toggleVisibility(0)
        try require(!BatchPlan(action:.hide).accepts(model.sceneEntries[0]) &&
                    model.shot.instances[0]["mask"] as? Int != 0,"Vessel visibility guard")
        model.editVessel(0,"fill",0.44)
        try require(model.hasVessel && model.polishedDielectric(1) && !model.polishedDielectric(2),
                    "Vessel material choices after edit")
        model.render()
        let changed = try await finished("Sounding 44 percent")
        try require(changed.rgba != original.rgba && changed.geometry != original.geometry,"Missing fill change")
        try await mark("Waterline")
        try await save("Waterline",.rgba)
        try await save("Waterline",.mote)
        model.undoScene()
        try require(model.vessel(0)?["fill"] as? Double == 0.62,"Undo liquid fill")
        model.undoScene(true)
        try require(model.vessel(0)?["fill"] as? Double == 0.44,"Redo liquid fill")
        model.open(folder.appendingPathComponent("Waterline.mote"))
        _ = try await finished("Sounding reopen")
        try require(model.vessel(0)?["fill"] as? Double == 0.44,"Saved vessel")
        model.edit(scene:false) { $0.options["spp"] = 256; $0.options["hit_order"] = "stable" }
        model.render()
        let reopened = try await finished("Sounding replay")
        try require(changed.rgba == reopened.rgba && changed.geometry == reopened.geometry,"Reopened vessel changed")
        print("Vessel fill, geometry, undo, redo and saved scene replay PASS")
    }
    func checkNestedGlass() async throws {
        model.live = false
        trackPresentation()
        model.open(Workspace.example("Stillwater"))
        _ = try await finished("Stillwater")
        model.edit(scene:false) { $0.options["spp"] = 256; $0.options["hit_order"] = "stable" }
        model.render()
        let clear = try await finished("Clear liquid")
        model.select(.material(1))
        model.setGlass(1,alpha:0.2,scattering:"nested")
        model.render()
        let rough = try await finished("Frosted liquid")
        let boundaries = model.interiors?["boundaries"] as? [Record] ?? []
        let lagoon = boundaries.first { $0["instance"] as? Int == 2 }
        try require(lagoon?["outside_instance"] as? Int == 1 && rough.rgba != clear.rgba &&
                    rough.geometry == clear.geometry,"Nested liquid lost its enclosure or its surface")
        try await mark("FrostedLagoon")
        try await save("FrostedLagoon",.rgba)
        try await save("FrostedLagoon",.mote)
        model.undoScene()
        try require(model.shot.materials[1]["alpha"] == nil,"Undo nested glass")
        model.undoScene(true)
        try require(model.shot.materials[1]["glass_scattering"] as? String == "nested","Redo nested glass")
        model.edit { shot in
            // Drop shares Lagoon's material but has air outside it.
            // Keep that surface fixed while matching the enclosed liquid.
            var materials = shot.materials
            var objects = shot.instances
            objects[5]["material"] = materials.count
            materials.append(materials[1])
            shot.scene["instances"] = objects
            materials[1]["ior"] = 1.52
            shot.scene["materials"] = materials
        }
        model.render()
        let matched = try await finished("Matched rough liquid")
        model.setGlass(1,alpha:0)
        model.render()
        let polished = try await finished("Matched polished liquid")
        try require(matched.rgba == polished.rgba && matched.geometry == polished.geometry,
                    "A matched index must transmit straight through rough glass")
        print("Rough liquid containment, history and matched index PASS")
    }

    func checkLakeGlass() async throws {
        model.live = false
        if model.exampleName != "Alpenglow" {
            trackPresentation()
            model.open(Workspace.example("Alpenglow"))
            _ = try await finished("Alpenglow")
        }
        model.edit(scene:false) { $0.options["spp"] = 256; $0.options["hit_order"] = "stable" }
        model.select(.material(0))
        try require(model.materialKind(0) == "Dielectric","Lake material")
        model.setGlass(0,alpha:0.2)
        model.render()
        let single = try await finished("Lake single scattering")
        model.setGlass(0,scattering:"multiple")
        model.render()
        let multi = try await finished("Lake multiple scattering")
        try require(single.rgba != multi.rgba && single.geometry == multi.geometry,"Rough glass film")
        try await mark("LakeGlass")
        try await save("LakeGlass",.rgba)
        try await save("LakeGlass",.mote)
        model.undoScene()
        try require(model.shot.materials[0]["glass_scattering"] == nil,"Undo multiple scattering")
        model.undoScene()
        try require(model.shot.materials[0]["alpha"] == nil,"Undo rough surface")
        model.undoScene(true)
        model.undoScene(true)
        try require(model.shot.materials[0]["glass_scattering"] as? String == "multiple","Redo scattering")
        print("Lake scattering, unchanged geometry and history PASS")
    }
}

extension AppChecks {
    func checkFireColours() async throws {
        trackPresentation()
        model.live=false
        model.open(Workspace.example("Ember"))
        let original=try await finished("Ember")
        try require(model.fireStops.isEmpty && !model.bakedFire,"Expected blackbody on launch")
        model.select(.fog)
        try await save("ember",.rgba)
        guard let lagoon=FireStop.presets["Lagoon"],let (i,knot)=FireStop.insertion(lagoon) else {
            throw AppError("Missing fire colour presets")
        }
        lastSample=0
        model.setFireStops(lagoon)
        model.render()
        let tinted=try await finished("Lagoon")
        try await wait("Lagoon drawable") { lastSample == tinted.samples && lastPass == 0 }
        try require(tinted.rgba != original.rgba && tinted.geometry == original.geometry &&
                    FireStop.name(model.fireStops) == "Lagoon","Fire colour or geometry")
        try await mark("FireColour")
        try await save("lagoon",.rgba)
        try await save("lagoon",.mote)
        var custom=lagoon
        custom.insert(knot,at:i)
        custom[i].rgb=[4,0,0.04]
        model.setFireStops(custom)
        model.render()
        let edited=try await finished("Edited fire")
        try require(edited.rgba != tinted.rgba && FireStop.name(model.fireStops) == "Custom","Edit stop")
        model.undo()
        try require(model.fireStops == lagoon,"Undo fire edit")
        model.undo(true)
        try require(model.fireStops == custom,"Redo fire edit")
        custom.remove(at:i)
        model.setFireStops(custom)
        model.render()
        let restored=try await finished("Removed stop")
        try require(restored.rgba == tinted.rgba,"Delete stop replay")
        model.setFireStops([])
        model.render()
        let reset=try await finished("Restore blackbody")
        try require(reset.rgba == original.rgba,"Blackbody replay")
        model.open(folder.appendingPathComponent("lagoon.mote"))
        _ = try await finished("Reopened Lagoon")
        try require(FireStop.name(model.fireStops) == "Lagoon","Reopen saved ramp")
        model.edit(scene:false) { $0.options["spp"]=256 }
        model.render()
        let replay=try await finished("Reopened at 256 spp")
        try require(replay.rgba == tinted.rgba && replay.geometry == tinted.geometry,"Saved ramp changed film")
        print("Fire colour, stop insertion, undo, redo, removal, blackbody and reopen PASS")
        model.open(Workspace.example("Aurora"))
        let sky=try await finished("Aurora")
        model.select(.fog)
        let report=model.mediumStats?["temperature"] as? Record
        let density=model.mediumStats?["density"] as? Record
        try require(model.independentHeat && (report?["light_only_cells"] as? Int ?? 0)>0 &&
                    density?["active_cells"] as? Int == 0,"Expected light without smoke")
        try await wait("Aurora displayed") { lastSample == sky.samples && lastPass == 0 }
        try await mark("Aurora")
        model.edit(scene:false) {
            $0.options["hit_order"]="stable"
            $0.options["spp"]=64
        }
        model.render()
        let stable=try await finished("Aurora stable")
        try await save("aurora",.rgba)
        try require(stable.geometry != nil,"Missing Aurora geometry")
        try stable.geometry!.write(to:folder.appendingPathComponent("aurora.geom"))
        model.setIndependentHeat(false)
        model.render()
        let dim=try await finished("Aurora density")
        try require(!model.independentHeat && dim.rgba != stable.rgba &&
                    dim.geometry == stable.geometry,"Weighting changed geometry or failed to disable the curtain")
        try await save("night",.rgba)
        model.undo()
        try require(model.independentHeat,"Undo thermal weighting")
        model.render()
        let again=try await finished("Aurora undo")
        try require(again.rgba == stable.rgba && again.geometry == stable.geometry,"Independent light replay")
        print("Aurora light-only field, density switch and undo PASS")
    }
}
