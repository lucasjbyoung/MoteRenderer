import SwiftUI
import UniformTypeIdentifiers

// Main-thread state for the range sheet. Only the engine owns frame verification.
final class FrameQueue: ObservableObject {
    @Published var start = "" { didSet { if start != oldValue { clear() } } }
    @Published var end = "" { didSet { if end != oldValue { clear() } } }
    @Published var stride = "" { didSet { if stride != oldValue { clear() } } }
    @Published var retries = 0
    @Published var keepGoing = false
    @Published var movie:MovieDelivery?
    @Published var delivery:SequenceDelivery?
    @Published private(set) var folder:URL?
    @Published private(set) var status = ""
    @Published private(set) var record:Record = [:]
    @Published private(set) var running = false
    @Published private(set) var stopping = false
    @Published private(set) var reviewing = false
    @Published private(set) var page = 1
    @Published private(set) var sheet:Data?
    @Published private var rangeError:String?
    @Published private var reviewError:String?
    var error:String? { reviewError ?? (sheet == nil ? rangeError : nil) }
    private var job:MRJob?
    private var pause:MRJob?
    private var first = 0, last = 0
    private var validFolder = false
    var busy:Bool { running || reviewing }
    var range:[Int]? {
        Self.range(start,end,stride,first:first,last:last)
    }
    static func range(_ start:String,_ end:String,_ stride:String,first:Int,last:Int)->[Int]? {
        guard let a = Int(start), let b = Int(end), let s = Int(stride),
              first <= a, a <= b, b <= last, (1...2000000).contains(s),
              (b-a)/s < 100000 else { return nil }
        return [a,b,s,(b-a)/s+1]
    }
    var count:Int { range?[3] ?? 0 }
    var pages:Int { (count+11)/12 }
    var done:Int { record["completed"] as? Int ?? 0 }
    var failed:Int { record["failed"] as? Int ?? 0 }
    var canReview:Bool { !busy && validFolder && folder != nil }
    var canResume:Bool { canReview && done < count }
    var eta:String {
        guard running && !stopping else { return "—" }
        guard let ms = record["eta_ms"] as? Double else { return "Learning…" }
        let seconds = Int(ceil(min(ms/1000,31_536_000)))
        if seconds < 60 { return "~\(seconds)s" }
        if seconds < 3600 { return "~\(seconds/60)m \(seconds%60)s" }
        return "~\(seconds/3600)h \(seconds/60%60)m"
    }

    private func clear() {
        folder = nil; validFolder = false; record = [:]; rangeError = nil; reviewError = nil; sheet = nil; page = 1
        status = "Choose a new folder or resume a saved range."
    }
    func prepare(_ shot:Shot) {
        guard !busy else { return }
        delivery=nil
        first = shot.animation?["start"] as? Int ?? 0
        last = shot.animation?["end"] as? Int ?? first
        start = String(first); end = String(last)
        stride = String(shot.animation?["step"] as? Int ?? 1)
        clear()
    }
    func exportMovie() {
        guard canReview, done == count, let folder else { return }
        movie=MovieDelivery(folder:folder)
    }
    func exportSequence(_ model:Workspace) {
        guard canReview, done == count, let folder else { return }
        let next=SequenceDelivery(folder)
        delivery=next
        next.run(model)
    }
    func stop(afterFrame:Bool) {
        stopping = true
        status = afterFrame ? "Pausing after this frame…" : "Cancelling…"
        if afterFrame { pause?.cancel() } else { job?.cancel() }
    }
    func run(_ model:Workspace, at url:URL, resume:Bool) {
        guard let range, !busy else { return }
        clear()
        running = true; stopping = false
        status = resume ? "Verifying saved frames…" : "Preparing sequence…"
        let ticket = MRJob(), request = MRJob(), runID = UUID()
        job = ticket; pause = request
        let args:Record = ["start":range[0],"end":range[1],"step":range[2],
                           "retries":retries,"keep_going":keepGoing]
        model.renderRange(args,to:url,resume:resume,job:ticket,pause:request) { [self] update in
            folder = url; validFolder = true; record = update
            if stopping { return }
            let frame = update["frame"] as? Int ?? 0
            switch update["event"] as? String {
            case "rendering": status = "Rendering frame \(frame)"
            case "retrying": status = "Retrying frame \(frame)  ·  attempt \(update["attempt"] as? Int ?? 1)"
            case "failed": status = "Frame \(frame) failed"
            case "published":
                status = "Saved frame \(frame)"
                JobNotice.progress(runID,done:done,total:count)?.post()
            default: status = "Verified \(done) saved frames"
            }
        } completion: { [self] result in
            running = false; job = nil; pause = nil
            defer { stopping = false }
            switch result {
            case .success(let report):
                record = report
                let state = ShortcutRange.State(rawValue:report["state"] as? String ?? "") ?? .failed
                JobNotice.finished(runID,state,done:done,total:count).post()
                if let failures = report["failures"] as? [Record], let failure = failures.first {
                    let frames = failures.compactMap { ($0["frame"] as? Int).map(String.init) }
                    status = failed == 1 ? "One failed frame" : "\(failed) failed frames"
                    rangeError = "Frame \(frames.joined(separator:", ")) · \(failure["error"] as? String ?? "Render failed")"
                } else {
                    status = done == count ? "Range complete" : "Paused  ·  saved frames are safe"
                }
            case .failure(let problem):
                JobNotice.finished(runID,stopping ? .cancelled : .failed,done:done,total:count).post()
                if stopping { status = "Stopped  ·  saved frames are safe" }
                else { status = "Unable to finish this range"; rangeError = problem.localizedDescription }
            }
        }
    }
    func review(_ number:Int) {
        guard canReview, let folder, number >= 1, number <= pages else { return }
        reviewing = true; reviewError = nil
        DispatchQueue.global(qos:.userInitiated).async {
            let output = Result { try MREngine.contactSheet(folder.path,page:number) }
            DispatchQueue.main.async { [self] in
                reviewing = false
                switch output {
                case .success(let data): sheet = data; page = number
                case .failure(let problem): reviewError = problem.localizedDescription; sheet = nil
                }
            }
        }
    }
    func back() { sheet = nil; reviewError = nil }
    func savePage() {
        guard let sheet, !busy else { return }
        let panel = NSSavePanel()
        panel.allowedContentTypes = [.png]
        panel.nameFieldStringValue = "Contact sheet \(page).png"
        guard panel.runModal() == .OK, let url = panel.url else { return }
        do { try sheet.write(to:url,options:.atomic) }
        catch { reviewError = error.localizedDescription }
    }
}

struct FrameRangeSheet: View {
    @ObservedObject var model:Workspace
    @ObservedObject var queue:FrameQueue
    @Environment(\.dismiss) private var dismiss
    private func choose(resume:Bool) {
        guard let range = queue.range else { return }
        let panel = NSOpenPanel()
        panel.canChooseDirectories = true; panel.canChooseFiles = false
        panel.prompt = resume ? "Resume Range" : "Choose Location"
        panel.message = resume ? "Choose the original folder containing sequence.json." :
            "Mote will create a new sequence folder inside this location."
        guard panel.runModal() == .OK, let parent = panel.url else { return }
        let url = resume ? parent : parent.appendingPathComponent("\(model.title) · \(range[0])–\(range[1]) · \(range[2])")
        queue.run(model,at:url,resume:resume)
    }
    private func field(_ label:String,_ value:Binding<String>) -> some View {
        VStack(alignment:.leading,spacing:5) {
            Text(label).font(Theme.label).foregroundStyle(Theme.subtle)
            TextField(label,text:value).textFieldStyle(.roundedBorder).monospacedDigit()
                .labelsHidden().accessibilityLabel(label)
        }
    }
    private func metric(_ label:String,_ value:String,_ color:Color = Theme.text) -> some View {
        VStack(alignment:.leading,spacing:5) {
            Text(label).font(Theme.label).foregroundStyle(Theme.subtle)
            Text(value).font(.system(size:17,weight:.semibold).monospacedDigit()).foregroundStyle(color)
        }.frame(maxWidth:.infinity,alignment:.leading)
    }
    private var setup:some View {
        VStack(alignment:.leading,spacing:16) {
            HStack(spacing:14) {
                field("First frame",$queue.start)
                field("Last frame",$queue.end)
                field("Step",$queue.stride)
            }
            HStack {
                Picker("Retries per frame",selection:$queue.retries) {
                    ForEach(0...3,id:\.self) { n in Text(String(n)).tag(n) }
                }.fixedSize()
                Spacer()
                Toggle("Continue after errors",isOn:$queue.keepGoing)
                    .help("Skip failed frames after retries. Stop after 32 failures or any verification error.")
            }
        }.disabled(queue.busy)
    }
    @ViewBuilder private var tracking:some View {
        if queue.count > 0 {
            VStack(alignment:.leading,spacing:13) {
                HStack {
                    metric("Ready","\(queue.done) / \(queue.count)",Theme.accent)
                    metric("Reused",String(queue.record["reused"] as? Int ?? 0))
                    metric("Failed",String(queue.failed),queue.failed>0 ? Theme.gold : Theme.text)
                    metric("Time left",queue.eta)
                }
                ProgressView(value:Double(queue.done),total:Double(queue.count)).tint(Theme.accent)
                HStack {
                    if queue.busy { ProgressView().controlSize(.small) }
                    Text(queue.reviewing ? "Verifying contact sheet…" : queue.status).lineLimit(1)
                    Spacer()
                    let size = Int64(model.shot.width)*Int64(model.shot.height)*Int64(queue.count)*16
                    Text("\(ByteCountFormatter.string(fromByteCount:size,countStyle:.file)) raw RGBA")
                        .foregroundStyle(Theme.muted)
                }.font(Theme.label)
            }.padding(16).background(Theme.canvas,in:RoundedRectangle(cornerRadius:12))
        } else {
            Text("Use whole frames within the shot, a positive step and up to 100,000 frames.").foregroundStyle(Theme.gold)
        }
        if let folder = queue.folder {
            HStack {
                Button { NSWorkspace.shared.activateFileViewerSelecting([folder]) } label: {
                    Label(folder.lastPathComponent,systemImage:"folder").lineLimit(1).truncationMode(.middle)
                }.buttonStyle(.link).help("Reveal in Finder")
                Spacer()
                Button("Contact Sheet") { queue.review(1) }.disabled(!queue.canReview)
                if queue.done == queue.count && queue.count > 0 {
                    Button("Export Frames…") { queue.exportSequence(model) }.disabled(!queue.canReview)
                    Button("Movie…") { queue.exportMovie() }.disabled(!queue.canReview)
                }
            }
        }
    }
    private var actions:some View {
        HStack {
            Button("Done") { dismiss() }.keyboardShortcut(.cancelAction).disabled(queue.busy)
            Spacer()
            if queue.running {
                Button("Cancel") { queue.stop(afterFrame:false) }
                Button("Pause After Frame") { queue.stop(afterFrame:true) }.disabled(queue.stopping)
            } else {
                if queue.canResume, let folder = queue.folder {
                    Button(queue.failed > 0 ? "Retry Missing Frames" : "Continue") {
                        queue.run(model,at:folder,resume:true)
                    }.keyboardShortcut(.defaultAction)
                } else {
                    Button("Resume…") { choose(resume:true) }.disabled(queue.range == nil)
                }
                Button("Render…") { choose(resume:false) }.disabled(queue.range == nil)
            }
        }.disabled(queue.reviewing)
    }
    private func review(_ image:NSImage) -> some View {
        VStack(spacing:14) {
            Image(nsImage:image).resizable().scaledToFit().frame(maxWidth:728,maxHeight:422)
                .accessibilityLabel("Contact sheet, page \(queue.page) of \(queue.pages)")
            HStack {
                Button("Back") { queue.back() }.keyboardShortcut(.cancelAction)
                Spacer()
                Button { queue.review(queue.page-1) } label: { Image(systemName:"chevron.left") }
                    .disabled(queue.page==1).accessibilityLabel("Previous page")
                Text("Page \(queue.page) of \(queue.pages)").font(Theme.label.monospacedDigit())
                Button { queue.review(queue.page+1) } label: { Image(systemName:"chevron.right") }
                    .disabled(queue.page==queue.pages).accessibilityLabel("Next page")
                Spacer()
                Button("Save PNG…") { queue.savePage() }.keyboardShortcut(.defaultAction)
            }.disabled(queue.busy)
        }
    }
    var body:some View {
        if let movie=queue.movie {
            MovieSheet(model:model,session:movie) { queue.movie=nil }
        } else if let delivery=queue.delivery {
            SequenceDeliverySheet(model:model,session:delivery) { queue.delivery=nil }
        } else { rangeControls }
    }
    private var rangeControls:some View {
        VStack(alignment:.leading,spacing:16) {
            Label(queue.sheet == nil ? "Render Range" : "Contact Sheet",systemImage:"film.stack")
                .font(.system(size:19,weight:.semibold))
            let shot = model.shot
            Text("\(model.title)   ·   \(shot.width) × \(shot.height)   ·   \(shot.spp) spp   ·   \(shot.backend.uppercased())")
                .font(Theme.label).foregroundStyle(Theme.subtle)
            if let data = queue.sheet, let image = NSImage(data:data) { review(image) }
            else { setup; tracking }
            if let error = queue.error {
                Text(error).font(Theme.label).foregroundStyle(Theme.gold).lineLimit(4).help(error)
            }
            if queue.sheet == nil { Rule(); actions }
        }.padding(24).frame(width:queue.sheet == nil ? 552 : 776)
            .interactiveDismissDisabled(queue.busy)
    }
}
