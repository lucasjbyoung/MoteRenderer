import SwiftUI
import UniformTypeIdentifiers

// Keep a direct render only for the lifetime of this sheet. Changing the rate,
// codec or destination can retry an encode without touching the renderer.
private final class MovieFrames {
    let folder:URL
    init() throws {
        folder=FileManager.default.temporaryDirectory.appendingPathComponent("Mote-Movie-"+UUID().uuidString)
        try FileManager.default.createDirectory(at:folder,withIntermediateDirectories:false,
                                                attributes:[.posixPermissions:0o700])
    }
    var range:URL { folder.appendingPathComponent("Range") }
    deinit {
        let url=folder
        DispatchQueue.global(qos:.utility).async { try? FileManager.default.removeItem(at:url) }
    }
}

final class MovieDelivery: ObservableObject, Identifiable {
    let shot:Shot?
    let title:String
    let source:URL?
    private var info:Record?
    private var frames:MovieFrames?
    @Published var start="" { didSet { if start != oldValue { resetRange() } } }
    @Published var end="" { didSet { if end != oldValue { resetRange() } } }
    @Published var step="" { didSet { if step != oldValue { resetRange() } } }
    @Published var codec="h264" { didSet { refresh() } }
    @Published var timing="timeline" { didSet { refresh() } }
    @Published var rate="source" { didSet { refresh() } }
    @Published var numerator="24" { didSet { refresh() } }
    @Published var denominator="1" { didSet { refresh() } }
    @Published private(set) var plan:Record?
    @Published private(set) var issue:String?
    @Published private(set) var job:MRJob?
    @Published private(set) var status=""
    @Published private(set) var progress=0.0
    @Published private(set) var receipt:ExportReceipt?
    init(shot:Shot,title:String) {
        self.shot=shot; self.title=title; source=nil
        guard let clip=shot.animation else { return }
        start=String(clip["start"] as? Int ?? 0)
        end=String(clip["end"] as? Int ?? 0)
        step=String(clip["step"] as? Int ?? 1)
        info=["width":shot.width,"height":shot.height,"fps":clip["fps"] ?? [24,1]]
        refresh()
    }
    init(folder:URL) {
        source=folder; title=folder.lastPathComponent; shot=nil
        do {
            let meta=try MREngine.movieSource(folder.path)
            info=meta
            start=String(meta["start"] as? Int ?? 0)
            end=String(meta["end"] as? Int ?? 0)
            step=String(meta["step"] as? Int ?? 1)
            refresh()
        } catch { issue=error.localizedDescription }
    }
    var busy:Bool { job != nil }
    var still:Bool { shot != nil && shot?.animation == nil }
    var cached:Bool { frames != nil }
    var needsRender:Bool { source == nil && !cached }
    var sourceRate:String {
        guard let fps=info?["fps"] as? [Int],fps.count==2 else { return "" }
        return fps[1]==1 ? "\(fps[0])" : "\(fps[0])/\(fps[1])"
    }
    var options:Record {
        var args:Record=["codec":codec,"timing":timing]
        if rate != "source" {
            let values=rate.split(separator:"/")
            if rate != "custom" && values.count != 2 { return ["fps_num":0] }
            args["fps_num"]=Int(rate=="custom" ? numerator : String(values[0])) ?? 0
            args["fps_den"]=Int(rate=="custom" ? denominator : String(values[1])) ?? 0
        }
        return args
    }
    private func resetRange() { frames=nil; refresh() }
    private func refresh() {
        guard var meta=info,!busy else { return }
        issue=nil; receipt=nil; plan=nil
        if let clip=shot?.animation {
            let first=clip["start"] as? Int ?? 0, last=clip["end"] as? Int ?? 0
            guard let bounds=FrameQueue.range(start,end,step,first:first,last:last) else {
                issue="Use frames \(first)–\(last) in order, a positive step and up to 100,000 images."
                return
            }
            meta["start"]=bounds[0]; meta["end"]=bounds[1]; meta["step"]=bounds[2]
        }
        do { plan=try MREngine.moviePlan(meta,options:options) }
        catch { issue=error.localizedDescription }
    }
    func chooseDestination(_ model:Workspace) {
        guard let ext=plan?["container"] as? String else { return }
        let panel=NSSavePanel()
        panel.allowedContentTypes=[ext=="mp4" ? .mpeg4Movie : .quickTimeMovie]
        panel.prompt=needsRender ? "Render & Export" : "Export"
        panel.nameFieldStringValue=title+"."+ext
        panel.message="Choose a new filename. Mote keeps existing movies intact."
        if let source { panel.directoryURL=source.deletingLastPathComponent() }
        guard panel.runModal() == .OK, let destination=panel.url else { return }
        run(model,to:destination)
    }
    func run(_ model:Workspace,to destination:URL) {
        guard let plan,!busy,!model.saving,!model.loading,!needsRender || model.canRenderRange else { return }
        receipt=nil
        guard !FileManager.default.fileExists(atPath:destination.path),
              !destination.resolvingSymlinksInPath().path.hasPrefix(Bundle.main.bundlePath+"/") else {
            issue="Choose a new filename outside the Mote app."
            return
        }
        let ticket=MRJob(),begin=ExportReceipt.now
        job=ticket; progress=0; issue=nil; receipt=nil
        if let folder=source ?? frames?.range {
            encode(model,folder,destination,ticket,begin)
            return
        }
        guard var request=shot else { job=nil; return }
        let scratch:MovieFrames
        do { scratch=try MovieFrames() }
        catch { failed(error); return }
        request.options["format"]="images"; request.options["aovs"]="none"
        status="Preparing animation…"
        let bounds=plan.filter { ["start","end","step"].contains($0.key) }
        model.renderRange(bounds,to:scratch.range,resume:false,job:ticket,pause:MRJob(),movieShot:request) { [self] update in
            let done=update["completed"] as? Int ?? 0, count=plan["count"] as? Int ?? 1
            progress=Double(done)/Double(count)
            if let frame=update["frame"] as? Int { status="Rendering frame \(frame)   ·   \(done) of \(count) ready" }
        } completion: { [self] result in
            do {
                let report=try result.get()
                if let failure=(report["failures"] as? [Record])?.first {
                    throw AppError("Frame \(failure["frame"] as? Int ?? 0) · \(failure["error"] as? String ?? "Render failed")")
                }
                guard report["state"] as? String=="complete" else { throw AppError("The movie range is incomplete.") }
                frames=scratch
                encode(model,scratch.range,destination,ticket,begin)
            } catch { failed(error) }
        }
    }
    private func encode(_ model:Workspace,_ folder:URL,_ url:URL,_ ticket:MRJob,_ begin:Double) {
        status="Checking frames…"; progress=0
        model.encodeMovie(from:folder,options:options,to:url,identity:info?["identity"] as? String,job:ticket) { [self] i,n in
            progress=Double(i)/Double(2*n)
            status=i<=n ? "Checking image \(i) of \(n)" : "Encoding image \(i-n) of \(n)"
        } completion: { [self] result in
            switch result {
            case .success:
                job=nil
                let output=ExportReceipt(url,since:begin,action:"Movie export")
                receipt=output; model.lastOutput=output
            case .failure(let error): failed(error)
            }
        }
    }
    private func failed(_ error:Error) {
        issue=job?.cancelled == true ? "Cancelled. No movie was saved." : error.localizedDescription
        job=nil
    }
}

struct MovieExportSheet:View {
    @ObservedObject var model:Workspace
    let session:MovieDelivery
    @State private var saved:MovieDelivery?
    private func chooseSaved() {
        let panel=NSOpenPanel()
        panel.canChooseFiles=false; panel.canChooseDirectories=true
        panel.prompt="Use Saved Range"
        panel.message="Choose the folder Mote created with Render Range."
        guard panel.runModal() == .OK,let folder=panel.url else { return }
        saved=MovieDelivery(folder:folder)
    }
    var body:some View {
        if let saved {
            MovieSheet(model:model,session:saved) { self.saved=nil }
        } else {
            MovieSheet(model:model,session:session,chooseSaved:chooseSaved) { model.movieDelivery=nil }
        }
    }
}

struct MovieSheet:View {
    @ObservedObject var model:Workspace
    @ObservedObject var session:MovieDelivery
    var chooseSaved:(()->Void)?=nil
    let close:()->Void
    private func field(_ label:String,_ value:Binding<String>)->some View {
        VStack(alignment:.leading,spacing:5) {
            Text(label).font(Theme.label).foregroundStyle(Theme.subtle)
            TextField(label,text:value).monospacedDigit().textFieldStyle(.roundedBorder).accessibilityLabel(label)
        }
    }
    private var controls:some View {
        VStack(alignment:.leading,spacing:15) {
            if session.shot != nil {
                HStack(spacing:16) {
                    field("First frame",$session.start)
                    field("Last frame",$session.end)
                    field("Step",$session.step)
                }
            } else {
                Text("Frames \(session.start)–\(session.end)   ·   Step \(session.step)")
            }
            HStack(spacing:16) {
                VStack(alignment:.leading,spacing:5) {
                    Text("Format").font(Theme.label).foregroundStyle(Theme.subtle)
                    Picker("Format",selection:$session.codec) {
                        Text("H.264  ·  MP4").tag("h264")
                        Text("ProRes 422  ·  MOV").tag("prores422")
                        Text("ProRes 4444  ·  MOV").tag("prores4444")
                    }.labelsHidden()
                }
                VStack(alignment:.leading,spacing:5) {
                    Text("Playback rate").font(Theme.label).foregroundStyle(Theme.subtle)
                    Picker("Playback rate",selection:$session.rate) {
                        Text("Source  ·  \(session.sourceRate) fps").tag("source")
                        Divider()
                        ForEach(["24000/1001","24/1","25/1","30000/1001","30/1","50/1","60000/1001","60/1"],id:\.self) { rate in
                            Text((rate.hasSuffix("/1") ? String(rate.dropLast(2)) : rate)+" fps")
                                .tag(rate)
                        }
                        Text("Custom…").tag("custom")
                    }.labelsHidden()
                }
            }
            if session.rate=="custom" {
                HStack(spacing:16) {
                    field("Numerator",$session.numerator)
                    field("Denominator",$session.denominator)
                }
            }
            Picker("Timing",selection:$session.timing) {
                Text("Preserve timeline").tag("timeline")
                Text("Consecutive").tag("consecutive")
            }.pickerStyle(.segmented).labelsHidden()
            if let plan=session.plan,let duration=plan["duration"] as? [Int] {
                let seconds=Double(duration[0])/Double(duration[1])
                VStack(alignment:.leading,spacing:10) {
                    HStack {
                        let count=plan["count"] as? Int ?? 0
                        Label(count == 1 ? "1 image" : "\(count) images",systemImage:"film")
                        Spacer()
                        Text("\(plan["width"] as? Int ?? 0) × \(plan["height"] as? Int ?? 0) px")
                        Spacer()
                        Text(String(format:"%.3f s",seconds)).font(.headline.monospacedDigit()).foregroundStyle(Theme.accent)
                            .help("\(duration[0]) / \(duration[1]) seconds")
                    }
                    Text(session.timing=="timeline" ? "Hold each image until the next. Include the last frame." :
                         "Play each rendered image once. Skip gaps between frames.")
                        .font(Theme.label).foregroundStyle(Theme.subtle)
                }.padding(16).background(Theme.canvas,in:RoundedRectangle(cornerRadius:12))
            }
            Text("sRGB preview   ·   Rec. 709 primaries   ·   No audio or transparency")
                .font(Theme.label).foregroundStyle(Theme.subtle)
        }.disabled(session.busy)
    }
    var body:some View {
        VStack(alignment:.leading,spacing:16) {
            Label("Export Movie",systemImage:"film").font(.system(size:19,weight:.semibold))
            HStack {
                Label(session.title,systemImage:session.source == nil ? "cube" : "folder").lineLimit(1)
                Spacer()
                if let shot=session.shot,!session.still {
                    Text("\(shot.spp) spp   ·   \(shot.backend.uppercased())")
                }
            }.foregroundStyle(Theme.subtle)
            Rule()
            if session.still {
                Text("Open an animated scene such as Drift or use a saved range.").foregroundStyle(Theme.subtle)
            } else if !session.sourceRate.isEmpty { controls }
            if let issue=session.issue {
                Text(issue).foregroundStyle(Theme.gold).font(Theme.label).fixedSize(horizontal:false,vertical:true)
            }
            if session.busy {
                ProgressView(value:session.progress).tint(Theme.accent)
                Text(session.status).font(Theme.label.monospacedDigit())
            } else {
                if let output=session.receipt {
                    Button { NSWorkspace.shared.activateFileViewerSelecting([output.url]) } label: {
                        Label("Reveal \(output.url.lastPathComponent)  ·  \(output.duration)",systemImage:"checkmark.circle")
                            .lineLimit(1).truncationMode(.middle)
                    }.buttonStyle(.link)
                }
                if session.cached {
                    Text("Keep this window open to export another version without rendering again.")
                        .font(Theme.label).foregroundStyle(Theme.subtle)
                }
            }
            Rule()
            HStack {
                if let ticket=session.job {
                    Spacer()
                    Button("Cancel") { ticket.cancel() }.keyboardShortcut(.cancelAction)
                } else {
                    Button(session.source != nil ? "Back" : session.receipt != nil || session.still ? "Done" : "Cancel",action:close)
                        .keyboardShortcut(.cancelAction)
                    Spacer()
                    if let chooseSaved { Button("From Saved Range…",action:chooseSaved) }
                    if !session.still {
                        let waiting=session.needsRender && model.rendering
                        Button(waiting ? "Rendering preview…" : session.needsRender ? "Render & Export…" : "Export…") {
                            session.chooseDestination(model)
                        }.keyboardShortcut(.defaultAction)
                            .disabled(session.plan == nil || model.saving || (session.needsRender && !model.canRenderRange))
                    }
                }
            }
        }.padding(24).frame(width:536).interactiveDismissDisabled(session.busy)
    }
}
