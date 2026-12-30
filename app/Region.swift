import SwiftUI

// Half-open edges in the base film. Convert window points only at the canvas.
struct FilmBox: Equatable {
    let x, y, width, height: Int
    var coordinates: [Int] { [x,y,width,height] }
    func normalised(_ film: MRImage) -> CGRect {
        let w = Double(film.width), h = Double(film.height)
        return CGRect(x:Double(x)/w,y:Double(y)/h,width:Double(width)/w,height:Double(height)/h)
    }
}

struct RegionDrag {
    let start: CGPoint
    let initial: FilmBox?
    let w, h: Int
    let horizontal, vertical: Int
    let moving: Bool

    init(_ point: CGPoint, image: MRImage, box: FilmBox?, tolerance: CGSize) {
        w = Int(image.width); h = Int(image.height)
        start = CGPoint(x:point.x*Double(w),y:point.y*Double(h))
        initial = box
        guard let box else { horizontal = 0; vertical = 0; moving = false; return }
        let frame = CGRect(x:box.x,y:box.y,width:box.width,height:box.height)
        let dx = tolerance.width*Double(w), dy = tolerance.height*Double(h)
        let near = frame.insetBy(dx:-dx,dy:-dy).contains(start)
        func edge(_ value:Double,_ lo:Double,_ hi:Double,_ radius:Double) -> Int {
            guard near, min(abs(value-lo),abs(value-hi)) <= radius else { return 0 }
            return abs(value-lo) < abs(value-hi) ? -1 : 1
        }
        horizontal = edge(start.x,frame.minX,frame.maxX,dx)
        vertical = edge(start.y,frame.minY,frame.maxY,dy)
        moving = horizontal == 0 && vertical == 0 && frame.contains(start)
    }

    func box(at point: CGPoint) -> FilmBox {
        let u = min(Double(w),max(0,point.x*Double(w)))
        let v = min(Double(h),max(0,point.y*Double(h)))
        if let b = initial {
            if moving {
                return FilmBox(x:min(w-b.width,max(0,b.x+Int((u-start.x).rounded()))),
                               y:min(h-b.height,max(0,b.y+Int((v-start.y).rounded()))),
                               width:b.width,height:b.height)
            }
            if horizontal != 0 || vertical != 0 {
                let x = horizontal < 0 ? min(b.x+b.width-1,Int(u)) : b.x
                let y = vertical < 0 ? min(b.y+b.height-1,Int(v)) : b.y
                let right = horizontal > 0 ? max(x+1,Int(ceil(u))) : b.x+b.width
                let bottom = vertical > 0 ? max(y+1,Int(ceil(v))) : b.y+b.height
                return FilmBox(x:x,y:y,width:right-x,height:bottom-y)
            }
        }
        let x = max(0,min(w-1,Int(min(start.x,u))))
        let y = max(0,min(h-1,Int(min(start.y,v))))
        return FilmBox(x:x,y:y,width:max(1,min(w,Int(ceil(max(start.x,u))))-x),
                       height:max(1,min(h,Int(ceil(max(start.y,v))))-y))
    }
}

struct RegionQuality: Codable, Equatable {
    var custom = false
    var scale = 2, samples = 256, noise = 0
    var factor: Int { custom ? scale : 1 }
    static let storage = "Mote.regionQuality.v1"
    static func load() -> Self {
        guard let data = UserDefaults.standard.data(forKey:storage),
              let q = try? JSONDecoder().decode(Self.self,from:data),
              [1,2,4].contains(q.scale), (1...65536).contains(q.samples),
              (0...1000).contains(q.noise) else { return Self() }
        return q
    }
}

struct RegionSession {
    var context: MRImage?
    var active: Bool { context != nil }
    var box: FilmBox?
    var draft: FilmBox?
    var outline: FilmBox? { draft ?? box }
    var history: [FilmBox?] = []
    var future: [FilmBox?] = []
    var result: ResultFrame?
    var detail = false
    var original = false
    var stale = false
}

extension Workspace {
    var canStartRegion: Bool {
        !exploring && !loading && !saving && surfaceDraft == nil && !checkingFog &&
        Int(frame?.width ?? 0) == shot.width && Int(frame?.height ?? 0) == shot.height
    }
    var regionImage: MRImage? {
        guard region.active && region.draft == nil else { return nil }
        return preview ?? region.result?.image
    }
    var regionProblem: String? {
        guard let box = region.box else { return nil }
        let k = quality.factor
        if max(shot.width,shot.height)*k > 16384 { return "Full projection exceeds 16,384 pixels per side. Reduce the scale." }
        if box.width*box.height*k*k > 33554432 { return "Reduce the region or its scale to fit 32 megapixels." }
        if quality.custom && quality.noise > 0 && shot.animation?["shutter"] != nil {
            return "Use fixed samples with the shutter."
        }
        return nil
    }
    func regionRequest() -> Shot {
        var request = shot
        if region.box != nil && quality.custom {
            request.options["spp"] = quality.samples
            request.options["noise_permille"] = quality.noise
            request.options["min_spp"] = min(quality.samples,shot.options["min_spp"] as? Int ?? 4)
        }
        return request
    }
    func toggleRegion() {
        if region.active {
            let detail = region.detail
            invalidate()
            region = RegionSession()
            markContext()
            if detail { fit() }
            return
        }
        guard canStartRegion, let image = frame else { return }
        let partial = preview != nil
        invalidate()
        region.context = image
        markContext()
        region.stale = partial || completed?.shot.renderRevision != shot.renderRevision
        panel = .render; showRight = true; comparing = false; pass = .beauty
    }
    func setRegion(_ box: FilmBox?, record: Bool = true) {
        guard region.active else { return }
        region.draft = nil
        guard box != region.box else { return }
        if record {
            region.history.append(region.box)
            if region.history.count > 32 { region.history.removeFirst() }
            region.future.removeAll()
        }
        region.box = box
        regionChanged()
    }
    func regionUndo(_ redo: Bool) {
        if redo, let next = region.future.popLast() {
            region.history.append(region.box)
            setRegion(next,record:false)
        } else if !redo, let prior = region.history.popLast() {
            region.future.append(region.box)
            setRegion(prior,record:false)
        }
    }
    func changeQuality(_ edit: (inout RegionQuality) -> Void) {
        var q = quality
        edit(&q)
        guard q != quality else { return }
        quality = q
        if !testing { UserDefaults.standard.set(try? JSONEncoder().encode(q),forKey:RegionQuality.storage) }
        regionChanged()
    }
    func showDetail(_ enabled: Bool) {
        region.detail = enabled && regionImage != nil
        region.original = false
        fit()
    }
    func renderFull() {
        if region.active { toggleRegion() }
        render()
    }
}

struct RegionInspector: View {
    @ObservedObject var model: Workspace
    var q: RegionQuality { model.quality }
    var body: some View {
        InspectorGroup(title:"Render Region",icon:"viewfinder",topic:"render-region") {
            if let b = model.region.box {
                HStack {
                    Text("\(b.width*q.factor) × \(b.height*q.factor) px")
                        .font(Theme.body.monospacedDigit()).foregroundStyle(Theme.accent)
                    Spacer()
                    Button("Clear") { model.setRegion(nil) }.buttonStyle(.link)
                }
                SettingRow(title:"Quality") {
                    Choices(label:"Region quality",selected:q.custom ? "Custom" : "Match Final",
                            names:["Match Final","Custom"]) { name in
                        model.changeQuality { $0.custom = name == "Custom" }
                    }
                }
                if q.custom {
                    SettingRow(title:"Resolution") {
                        HStack(spacing:3) {
                            ForEach([1,2,4],id:\.self) { k in
                                Button { model.changeQuality { $0.scale = k } } label: {
                                    Text("\(k)×").font(Theme.label).frame(width:41,height:26)
                                        .foregroundStyle(q.scale == k ? Theme.accent : Theme.subtle)
                                        .background(q.scale == k ? Theme.selected : Theme.field,in:RoundedRectangle(cornerRadius:6))
                                }.buttonStyle(.plain)
                            }
                        }
                    }
                    SettingRow(title:q.noise == 0 ? "Samples" : "Sample limit") {
                        ValueField(title:"Region samples",value:Double(q.samples),range:1...65536) { v in
                            model.changeQuality { $0.samples = Int(v) }
                        }.frame(width:82)
                    }
                    SettingRow(title:"Noise · ‰") {
                        ValueField(title:"Noise per thousand, 0 for fixed",value:Double(q.noise),range:0...1000) { v in
                            model.changeQuality { $0.noise = Int(v) }
                        }.frame(width:82)
                    }.help("Zero uses fixed samples. Adaptive sampling inherits the minimum and pilot from the full render.")
                }
                if let problem = model.regionProblem {
                    Text(problem).font(Theme.label).foregroundStyle(Theme.gold).fixedSize(horizontal:false,vertical:true)
                }
                if model.region.result != nil {
                    Button("Export Region PNG…") { model.export(.png,regionOnly:true) }
                        .disabled(model.rendering || model.saving)
                }
            } else {
                Text("Drag over the image to frame a detail. Use the edges to resize it or drag inside to move it.")
                    .font(Theme.body).foregroundStyle(Theme.subtle).fixedSize(horizontal:false,vertical:true)
            }
            Button("Render Full Frame") { model.renderFull() }.disabled(model.rendering)
        }
    }
}

struct RegionOverlay: View {
    @ObservedObject var model: Workspace
    let image: MRImage
    let size: CGSize
    var body: some View {
        if let box = model.region.outline {
            let r = box.normalised(image)
            let z = max(1,model.zoom)
            let w = size.width*r.width*z, h = size.height*r.height*z
            let cx = size.width*(0.5+(r.midX-0.5)*z)+model.pan.width
            let cy = size.height*(0.5+(r.midY-0.5)*z)+model.pan.height
            let area = CGRect(x:cx-w/2,y:cy-h/2,width:w,height:h)
            ZStack {
                Path { path in
                    path.addRect(CGRect(origin:.zero,size:size))
                    path.addRect(area)
                }.fill(.black.opacity(0.38),style:FillStyle(eoFill:true))
                Rectangle().stroke(.black.opacity(0.5),lineWidth:3)
                    .overlay(Rectangle().stroke(Color(red:0.75,green:0.68,blue:1),lineWidth:1.5))
                    .frame(width:w,height:h).position(x:cx,y:cy)
                ForEach(0..<4,id:\.self) { i in
                    RoundedRectangle(cornerRadius:2).fill(.white).frame(width:7,height:7)
                        .shadow(radius:2).position(x:i%2 == 0 ? area.minX : area.maxX,
                                                  y:i<2 ? area.minY : area.maxY)
                }
                let k = model.quality.factor
                Text("\(box.width*k) × \(box.height*k)  ·  \(k)×")
                    .font(Theme.section.monospacedDigit()).foregroundStyle(.white)
                    .padding(.horizontal,9).padding(.vertical,5)
                    .background(.black.opacity(0.76),in:RoundedRectangle(cornerRadius:6))
                    .position(x:max(60,min(size.width-60,cx)),y:max(14,min(size.height-14,
                              area.minY>35 ? area.minY-20 : area.maxY+20)))
            }
        }
    }
}

struct RegionControls: View {
    @ObservedObject var model: Workspace
    var body: some View {
        Tool("viewfinder","Close Render Region (⌘5)",on:true) { model.toggleRegion() }
        Button("Context") { model.showDetail(false) }
            .foregroundStyle(!model.region.detail ? Theme.accent : Theme.subtle)
        Button("Detail") { model.showDetail(true) }
            .foregroundStyle(model.region.detail ? Theme.accent : Theme.subtle)
            .disabled(model.regionImage == nil)
        Tool("eye","Show original image",on:model.region.original) {
            model.region.original.toggle()
        }.disabled(model.regionImage == nil || model.region.detail)
        Spacer(minLength:0)
        Button("Done") { model.toggleRegion() }.foregroundStyle(Theme.accent)
    }
}
