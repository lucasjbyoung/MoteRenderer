import AppKit

extension AppChecks {
    func checkRegion(_ full: MRImage) async throws {
        let live = model.live, quality = model.quality
        model.live = false
        model.fit()
        model.toggleRegion()
        try await settle()
        try require(model.region.active && model.region.box == nil,"Open region")
        guard let view = film(in:app.window.contentView!) else { throw AppError("Region canvas") }
        // Exercise AppKit event routing, with the film fitted to the actual window.
        func drag(_ x:Double,_ y:Double,_ u:Double,_ v:Double) {
            let rect = view.convert(view.bounds,to:nil)
            for (kind,i,j) in [(NSEvent.EventType.leftMouseDown,x,y),(.leftMouseDragged,u,v),(.leftMouseUp,u,v)] {
                let p = NSPoint(x:rect.minX+i*rect.width/480,y:rect.maxY-j*rect.height/300)
                let event = NSEvent.mouseEvent(with:kind,location:p,modifierFlags:[],
                    timestamp:ProcessInfo.processInfo.systemUptime,windowNumber:app.window.windowNumber,
                    context:nil,eventNumber:0,clickCount:1,pressure:1)!
                NSApp.postEvent(event,atStart:false)
            }
        }
        drag(343.7,223.7,184.3,64.3)
        let expected = FilmBox(x:184,y:64,width:160,height:160)
        try await wait("region drag") { model.region.box != nil }
        try require(model.region.box == expected,"Region conversion \(String(describing:model.region.box))")
        drag(240,120,248,126)
        try await wait("move region") { model.region.box?.x == 192 }
        drag(352,230,360.5,240.5)
        try await wait("resize region") { model.region.box?.width == 169 }
        try await historyKey("Region")
        try await historyKey("Region")
        try require(model.region.box == expected && model.completed?.image === full,"Undo region")
        model.setRegion(nil)
        try await historyKey("Region")
        try await historyKey("Region",redo:true)
        try require(model.region.box == nil,"Redo clear")
        try await historyKey("Region")
        model.render()
        try await wait("match final") { !model.rendering && model.region.result != nil }
        let matched = model.region.result!.image
        func rows(_ data:Data, stride:Int) -> Data {
            var out = Data()
            for row in 64..<224 {
                let start = (row*480+184)*stride
                out.append(data.subdata(in:start..<start+160*stride))
            }
            return out
        }
        try require(matched.rgba == rows(full.rgba,stride:16) &&
                    matched.geometry == rows(full.geometry!,stride:32),"Region differs from full render")
        model.changeQuality { $0.custom = true; $0.samples = 512; $0.scale = 2 }
        model.render()
        try await wait("2x detail") { !model.rendering && model.region.result != nil }
        guard let result = model.region.result else { throw AppError("Missing detail") }
        try require(result.image.width == 320 && result.image.height == 320 && result.image.samples == 512 &&
                    model.shot.spp == 256 && model.frame === full,"Region changed the final settings or film")
        print(String(format:"RENDER Region 320x320 512 spp GPU %.2f ms total %.2f ms",
                     result.image.gpuMilliseconds,result.elapsed*1000))
        try await settle()
        try await mark("Region")
        let url = folder.appendingPathComponent("region.rgba")
        model.save(.rgba,to:url,regionOnly:true)
        try await wait("save region") { !model.saving }
        let bytes = try Data(contentsOf:url)
        try require(bytes == result.image.rgba,"Exported wrong film")
        model.showDetail(true)
        try await settle()
        model.zoomPixels()
        try await settle()
        try require(model.frame === result.image && model.zoom == model.pixelZoom,"Detail view")
        model.showDetail(false)
        model.live = true
        model.changeQuality { $0.custom = false }
        try await wait("live match") { !model.rendering && model.region.result?.image.rgba == matched.rgba }
        model.live = false
        model.changeQuality { $0.custom = true; $0.samples = 65536 }
        model.render()
        model.toggleRegion()
        try require(!model.rendering && !model.region.active && model.completed?.image === full &&
                    model.frame === full && model.shot.spp == 256,"Stale region after closing")
        model.quality = quality
        model.live = live
        print("Region drag, resize, undo, raw replay, detail, live and cancellation PASS")
    }
}
