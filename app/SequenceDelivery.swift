import SwiftUI

// Image Sequence opens on the current shot. A saved range has its own
// session so returning to the shot preserves its frame and naming choices.
final class SequenceDelivery: ObservableObject, Identifiable {
    let source:URL?
    let shot:Shot?
    let title:String
    @Published var start="" { didSet { refresh() } }
    @Published var end="" { didSet { refresh() } }
    @Published var step="1" { didSet { refresh() } }
    @Published private(set) var frame:Int?
    @Published private(set) var info:Record?
    @Published private(set) var plan:Record?
    @Published private(set) var issue:String?
    @Published private(set) var job:MRJob?
    @Published private(set) var completed = 0
    @Published private(set) var total = 0
    @Published private(set) var receipt:ExportReceipt?
    @Published var pattern = "frame.{frame}" { didSet { refresh() } }
    @Published var padding = 4 { didSet { refresh() } }
    @Published var consecutive = false { didSet { refresh() } }
    @Published var firstNumber = "1" { didSet { refresh() } }
    @Published var format = "png" { didSet { refresh() } }

    init(_ source:URL) {
        self.source=source; title=source.lastPathComponent; shot=nil
    }
    init(shot:Shot,title:String) {
        self.shot=shot; self.title=title; source=nil
        guard let animation=shot.animation else { return }
        start=String(animation["start"] as? Int ?? 0)
        end=String(animation["end"] as? Int ?? 0)
        step=String(animation["step"] as? Int ?? 1)
        let formats = MREngine.hasEXR() ? ["png","tiff","exr","rgba"] : ["png","tiff","rgba"]
        info=["width":shot.width,"height":shot.height,"formats":formats]
        refresh()
    }
    var range:[Int]? {
        guard let animation=shot?.animation, let first=animation["start"] as? Int,
              let last=animation["end"] as? Int else { return nil }
        return FrameQueue.range(start,end,step,first:first,last:last)
    }
    var direct:Bool { shot != nil }
    var still:Bool { direct && shot?.animation == nil }
    var formats:[String] { info?["formats"] as? [String] ?? [] }
    var busy:Bool { job != nil }
    var ready:Bool { !busy && plan?["available"] as? Bool == true }
    var options:Record {
        var result:Record = ["template":pattern,"padding":padding,"format":format]
        if consecutive, let value=Int(firstNumber) { result["first_number"] = value }
        return result
    }
    private func refresh() {
        guard var info, !busy else { return }
        plan = nil; issue = nil; receipt = nil
        if let animation=shot?.animation {
            guard let range else {
                let lo=animation["start"] as? Int ?? 0, hi=animation["end"] as? Int ?? 0
                issue="Use frames \(lo)–\(hi) in order, a positive step and up to 100,000 images."
                return
            }
            info["start"]=range[0]; info["end"]=range[1]; info["step"]=range[2]; info["count"]=range[3]
        }
        if consecutive && !(-1_000_000...1_000_000).contains(Int(firstNumber) ?? Int.max) {
            issue = "Use a first number between −1,000,000 and 1,000,000."
            return
        }
        do { plan = try MREngine.imageNames(info,options:options) }
        catch { issue = error.localizedDescription }
    }
    func run(_ model:Workspace,to destination:URL? = nil) {
        guard !busy && (destination == nil || ready) else { return }
        if direct && (destination == nil || !model.canRenderRange || range == nil) { return }
        if let destination, destination.resolvingSymlinksInPath().path.hasPrefix(Bundle.main.bundlePath + "/") {
            issue = "Choose a destination outside the Mote app."
            return
        }
        let ticket=MRJob(), begin=ExportReceipt.now
        let bounds:Record?=range.map { ["start":$0[0],"end":$0[1],"step":$0[2]] }
        job=ticket; completed=0; total=0; frame=nil; issue=nil; receipt=nil
        model.exportImages(shot:shot,range:bounds,source:source,identity:info?["identity"] as? String,
                           options:options,to:destination,job:ticket) { [self] current,done,count in
            frame=current; completed=done; total=count
        } completion: { [self] result in
            job=nil
            switch result {
            case .success(let report):
                if let destination {
                    let output=ExportReceipt(destination,since:begin,action:"Sequence export")
                    receipt=output
                    model.lastOutput=output
                } else {
                    info=report
                    format=formats.first ?? "png"
                }
            case .failure(let problem):
                issue=ticket.cancelled ? "Cancelled. No new folder was saved." : problem.localizedDescription
            }
        }
    }
    func chooseDestination(_ model:Workspace) {
        let panel=NSSavePanel()
        panel.title="Export Image Sequence"
        panel.prompt=direct ? "Render & Export" : "Export"
        panel.message=direct ? "Name a new folder for your images. Mote will create it when rendering finishes." :
            "Name a new folder outside the saved range. Existing folders are never replaced."
        panel.nameFieldStringValue=direct ? "\(title) frames" : "Rendered frames"
        if let source { panel.directoryURL=source.deletingLastPathComponent() }
        guard panel.runModal() == .OK, let url=panel.url else { return }
        run(model,to:url)
    }
}

struct SequenceExportSheet: View {
    @ObservedObject var model:Workspace
    let session:SequenceDelivery
    @State private var saved:SequenceDelivery?
    private func chooseSaved() {
        let panel=NSOpenPanel()
        panel.canChooseFiles=false; panel.canChooseDirectories=true
        panel.prompt="Use Saved Range"
        panel.message="Choose the folder Mote created with Render Range."
        guard panel.runModal() == .OK, let url=panel.url else { return }
        let delivery=SequenceDelivery(url)
        saved=delivery
        delivery.run(model)
    }
    var body:some View {
        if let saved {
            SequenceDeliverySheet(model:model,session:saved) {
                if saved.receipt != nil { model.sequenceDelivery=nil }
                else { self.saved=nil }
            }
        } else {
            SequenceDeliverySheet(model:model,session:session,chooseSaved:chooseSaved) {
                model.sequenceDelivery=nil
            }
        }
    }
}

struct SequenceDeliverySheet: View {
    @ObservedObject var model:Workspace
    @ObservedObject var session:SequenceDelivery
    var chooseSaved:(()->Void)? = nil
    let close:()->Void
    private func label(_ format:String) -> String {
        switch format {
        case "png": return "PNG · sRGB"
        case "tiff": return "TIFF · Linear RGB 32-bit"
        case "exr": return "EXR · Linear RGB 16-bit"
        default: return "Raw · Linear RGBA 32-bit"
        }
    }
    private func field(_ label:String,_ value:Binding<String>)->some View {
        VStack(alignment:.leading,spacing:5) {
            Text(label).font(Theme.label).foregroundStyle(Theme.subtle)
            TextField(label,text:value).monospacedDigit().textFieldStyle(.roundedBorder).accessibilityLabel(label)
        }
    }
    private var controls:some View {
        VStack(alignment:.leading,spacing:14) {
            if session.direct {
                HStack(spacing:16) {
                    field("First frame",$session.start)
                    field("Last frame",$session.end)
                    field("Step",$session.step)
                }
            }
            HStack {
                Text("Image format")
                Spacer()
                Picker("Image format",selection:$session.format) {
                    ForEach(session.formats,id:\.self) { Text(label($0)).tag($0) }
                }.labelsHidden().frame(width:245)
            }
            HStack(alignment:.bottom,spacing:16) {
                VStack(alignment:.leading,spacing:5) {
                    Text("Filename template").font(Theme.label).foregroundStyle(Theme.subtle)
                    TextField("frame.{frame}",text:$session.pattern).font(.body.monospaced())
                        .textFieldStyle(.roundedBorder).accessibilityLabel("Filename template")
                }
                Picker("Padding",selection:$session.padding) {
                    ForEach(1...8,id:\.self) { Text(String($0)).tag($0) }
                }.fixedSize()
            }
            HStack(spacing:14) {
                Picker("Numbering",selection:$session.consecutive) {
                    Text("Source frames").tag(false)
                    Text("Consecutive").tag(true)
                }.pickerStyle(.segmented).labelsHidden()
                Text("Start at").foregroundStyle(Theme.subtle)
                TextField("First number",text:$session.firstNumber)
                    .textFieldStyle(.roundedBorder).monospacedDigit().frame(width:86)
                    .disabled(!session.consecutive)
            }
            if let plan=session.plan, let rows=plan["preview"] as? [Record] {
                VStack(alignment:.leading,spacing:10) {
                    HStack {
                        Text("Filename preview").font(.headline)
                        Spacer()
                        let count=plan["count"] as? Int ?? 0
                        Text(count == 1 ? "1 file" : "\(count) files").foregroundStyle(Theme.accent)
                    }
                    ForEach(rows.indices,id:\.self) { i in
                        HStack {
                            Text("Frame \(String(rows[i]["frame"] as? Int ?? 0))")
                                .foregroundStyle(Theme.muted).frame(width:112,alignment:.leading)
                            Image(systemName:"arrow.right").foregroundStyle(Theme.muted)
                            let file=rows[i]["name"] as? String ?? ""
                            Text(file).font(.body.monospaced()).lineLimit(1).truncationMode(.middle).help(file)
                        }
                    }
                }.padding(16).background(Theme.canvas,in:RoundedRectangle(cornerRadius:12))
            }
            Text(session.direct ? "Mote adds the extension. For pause, resume and contact sheets, use Render Range." :
                "Use {frame} once. Mote adds the extension. Only formats available for every frame are shown.")
                .font(Theme.label).foregroundStyle(Theme.subtle).fixedSize(horizontal:false,vertical:true)
        }.disabled(session.busy)
    }
    var body:some View {
        VStack(alignment:.leading,spacing:16) {
            Label("Export Image Sequence",systemImage:"photo.stack")
                .font(.system(size:19,weight:.semibold))
            HStack {
                Label(session.title,systemImage:session.direct ? "film" : "folder").lineLimit(1).truncationMode(.middle)
                if let shot=session.shot, !session.still {
                    Text("·  \(shot.spp) spp  ·  \(shot.backend.uppercased())")
                }
                Spacer()
                if let info=session.info {
                    Text("\(info["width"] as? Int ?? 0) × \(info["height"] as? Int ?? 0) px")
                }
            }.foregroundStyle(Theme.subtle)
            Rule()
            if session.still {
                Text("This scene has no animation.").font(.headline)
                Text("Open an animated scene such as Drift to render a sequence. For a single image, choose File → Export → PNG.")
                    .fixedSize(horizontal:false,vertical:true).foregroundStyle(Theme.subtle)
            } else if session.info != nil { controls }
            if session.busy {
                if let frame=session.frame {
                    Text("Rendering frame \(frame)   ·   \(session.completed) of \(session.total) ready").monospacedDigit()
                } else {
                    Text(session.direct ? "Preparing render…" : session.info == nil ? "Verifying saved frames…" : "Exporting images…")
                }
                if session.total > 0 {
                    ProgressView(value:Double(session.completed),total:Double(session.total)).tint(Theme.accent)
                } else { ProgressView().controlSize(.small) }
            }
            if let issue=session.issue {
                Text(issue).font(Theme.label).foregroundStyle(Theme.gold).fixedSize(horizontal:false,vertical:true)
            }
            if let output=session.receipt {
                Button { NSWorkspace.shared.activateFileViewerSelecting([output.url]) } label: {
                    Label("Reveal \(output.url.lastPathComponent)  ·  \(output.duration)",systemImage:"checkmark.circle")
                        .lineLimit(1).truncationMode(.middle)
                }.buttonStyle(.link)
            }
            Rule()
            HStack {
                if let job=session.job {
                    Spacer()
                    Button("Cancel") { job.cancel() }.keyboardShortcut(.cancelAction)
                } else {
                    Button(session.receipt != nil || session.still ? "Done" : session.direct ? "Cancel" : "Back",action:close)
                        .keyboardShortcut(.cancelAction)
                    Spacer()
                    if let chooseSaved { Button("From Saved Range…",action:chooseSaved) }
                    if session.direct && !session.still {
                        Button(model.rendering ? "Rendering preview…" : "Render & Export…") { session.chooseDestination(model) }
                            .keyboardShortcut(.defaultAction).disabled(!session.ready || !model.canRenderRange)
                    } else if !session.direct && session.info == nil {
                        Button("Check Again") { session.run(model) }
                    } else if !session.direct {
                        Button("Export…") { session.chooseDestination(model) }
                            .keyboardShortcut(.defaultAction).disabled(!session.ready)
                    }
                }
            }
        }.padding(24).frame(width:548).interactiveDismissDisabled(session.busy)
    }
}
