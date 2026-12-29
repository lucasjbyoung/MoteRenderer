import SwiftUI

// Review a saved range independently of the open document. Verify it once
// before preview and again during publication, keeping name edits inexpensive.
final class SequenceDelivery: ObservableObject, Identifiable {
    let source:URL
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

    init(_ source:URL) { self.source = source }
    var formats:[String] { info?["formats"] as? [String] ?? [] }
    var busy:Bool { job != nil }
    var ready:Bool { !busy && plan?["available"] as? Bool == true }
    var options:Record {
        var result:Record = ["template":pattern,"padding":padding,"format":format]
        if consecutive, let value=Int(firstNumber) { result["first_number"] = value }
        return result
    }
    private func refresh() {
        guard let info, !busy else { return }
        plan = nil; issue = nil; receipt = nil
        if consecutive && !(-1_000_000...1_000_000).contains(Int(firstNumber) ?? Int.max) {
            issue = "Use a first number between −1,000,000 and 1,000,000."
            return
        }
        do { plan = try MREngine.imageNames(info,options:options) }
        catch { issue = error.localizedDescription }
    }
    func run(_ model:Workspace,to destination:URL? = nil) {
        guard !busy && (destination == nil || ready) else { return }
        if let destination, destination.resolvingSymlinksInPath().path.hasPrefix(Bundle.main.bundlePath + "/") {
            issue = "Choose a destination outside the Mote app."
            return
        }
        let ticket=MRJob(), args=options, expected=info?["identity"] as? String
        job=ticket; completed=0; total=0; issue=nil; receipt=nil
        if destination != nil { model.setExportBusy(true) }
        DispatchQueue.global(qos:.userInitiated).async { [self] in
            let start=ExportReceipt.now
            let result=Result {
                try MREngine.exportSequence(source.path,options:args,destination:destination?.path,
                                            identity:expected,job:ticket) { done,count in
                    DispatchQueue.main.async { [self] in
                        completed=done; total=count
                    }
                }
            }
            let output=destination.map { ExportReceipt($0,since:start,action:"Sequence export") }
            DispatchQueue.main.async { [self] in
                job=nil
                if destination != nil { model.setExportBusy(false) }
                switch result {
                case .success(let report):
                    if let output {
                        receipt=output
                        model.lastOutput=output
                    } else {
                        info=report
                        format=formats.first ?? "png"
                    }
                case .failure(let problem):
                    issue=problem.localizedDescription
                }
            }
        }
    }
    func chooseDestination(_ model:Workspace) {
        let panel=NSSavePanel()
        panel.title="Export Image Sequence"
        panel.prompt="Export"
        panel.message="Name a new folder outside the saved range. Existing folders are never replaced."
        panel.nameFieldStringValue="Rendered frames"
        panel.directoryURL=source.deletingLastPathComponent()
        guard panel.runModal() == .OK, let url=panel.url else { return }
        run(model,to:url)
    }
}

struct SequenceDeliverySheet: View {
    let model:Workspace
    @ObservedObject var session:SequenceDelivery
    let close:()->Void
    private func label(_ format:String) -> String {
        switch format {
        case "png": return "PNG · sRGB"
        case "tiff": return "TIFF · Linear RGB 32-bit"
        case "exr": return "EXR · Linear RGB 16-bit"
        default: return "Raw · Linear RGBA 32-bit"
        }
    }
    private var controls:some View {
        VStack(alignment:.leading,spacing:14) {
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
                        Text("\(plan["count"] as? Int ?? 0) files").foregroundStyle(Theme.accent)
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
            Text("Use {frame} once. Mote adds the extension. Only formats available for every frame are shown.")
                .font(Theme.label).foregroundStyle(Theme.subtle).fixedSize(horizontal:false,vertical:true)
        }.disabled(session.busy)
    }
    var body:some View {
        VStack(alignment:.leading,spacing:16) {
            Label("Export Image Sequence",systemImage:"photo.stack")
                .font(.system(size:19,weight:.semibold))
            HStack {
                Label(session.source.lastPathComponent,systemImage:"folder").lineLimit(1).truncationMode(.middle)
                Spacer()
                if let info=session.info {
                    Text("\(info["width"] as? Int ?? 0) × \(info["height"] as? Int ?? 0) px")
                }
            }.foregroundStyle(Theme.subtle)
            Rule()
            if session.info != nil { controls }
            if session.busy {
                Text(session.info == nil ? "Verifying saved frames…" : "Exporting images…")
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
                    Button(session.receipt == nil ? "Back" : "Done",action:close).keyboardShortcut(.cancelAction)
                    Spacer()
                    if session.info == nil {
                        Button("Check Again") { session.run(model) }
                    } else {
                        Button("Export…") { session.chooseDestination(model) }
                            .keyboardShortcut(.defaultAction).disabled(!session.ready)
                    }
                }
            }
        }.padding(24).frame(width:548).interactiveDismissDisabled(session.busy)
    }
}
