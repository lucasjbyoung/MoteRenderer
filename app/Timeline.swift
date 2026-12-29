import SwiftUI

struct ShotTimeline: View {
    @ObservedObject var model: Workspace
    @State private var dragging = false
    var body: some View {
        let clip = model.shot.animation ?? [:]
        let first = clip["start"] as? Int ?? 0
        let last = clip["end"] as? Int ?? first
        let rate = clip["fps"] as? [Int] ?? [24,1]
        let time = model.shot.time
        HStack(spacing:12) {
            HStack(spacing:3) {
                Tool("backward.end.fill","First frame") { model.seek(Double(first)) }
                Tool("chevron.left","Previous frame") { model.seek(ceil(time)-1) }
                Text(String(format:"%.8g",time)).font(.system(size:13,weight:.semibold).monospacedDigit())
                    .foregroundStyle(Theme.accent).frame(minWidth:52)
                Tool("chevron.right","Next frame") { model.seek(floor(time)+1) }
                Tool("forward.end.fill","Last frame") { model.seek(Double(last)) }
            }
            VerticalRule().frame(height:16)
            Text(String(first))
            if first < last {
                Slider(value:Binding(get:{model.shot.time},set:{model.seek($0,scrubbing:dragging)}),
                       in:Double(first)...Double(last),step:1) { editing in
                    dragging = editing
                    if !editing { model.endScrub() }
                }
                    .accessibilityLabel("Current frame")
                    .onGeometryChange(for:CGRect.self) { $0.frame(in:.global) } action: { rect in
                        if model.testing { model.testSlider = rect }
                    }
            } else { Spacer() }
            Text(String(last))
            Text(String(format:"%.6g fps",Double(rate[0])/Double(rate[1]))).foregroundStyle(Theme.muted)
            Button { model.showingRange = true } label: {
                Label("Render Range…",systemImage:"film.stack")
            }.disabled(!model.canRenderRange)
        }
        .disabled(model.saving || model.loading || model.surfaceDraft != nil)
        .font(Theme.label.monospacedDigit()).foregroundStyle(Theme.subtle)
        .padding(.horizontal,17).frame(height:44).background(Theme.bar)
        .sheet(isPresented:$model.showingRange) { FrameRangeSheet(model:model,first:first,last:last) }
    }
}

private struct FrameRangeSheet: View {
    @ObservedObject var model: Workspace
    @Environment(\.dismiss) var dismiss
    let first:Int
    let last:Int
    @State private var start:String
    @State private var end:String
    @State private var stride:String
    @State private var folder:URL?
    @State private var task:MRJob?
    @State private var pause:MRJob?
    @State private var done = 0
    @State private var status = "Choose a new folder or resume an existing range."
    @State private var stopping = false
    init(model:Workspace,first:Int,last:Int) {
        self.model = model
        self.first = first
        self.last = last
        _start = State(initialValue:String(first))
        _end = State(initialValue:String(last))
        _stride = State(initialValue:String(model.shot.animation?["step"] as? Int ?? 1))
    }
    private var range:[Int]? {
        guard let a = Int(start), let b = Int(end), let s = Int(stride),
              first <= a, a <= b, b <= last, (1...2000000).contains(s),
              (b-a)/s < 100000 else { return nil }
        return [a,b,s,(b-a)/s+1]
    }
    private func field(_ label:String,_ value:Binding<String>) -> some View {
        VStack(alignment:.leading,spacing:6) {
            Text(label).font(Theme.label).foregroundStyle(Theme.subtle)
            TextField(label,text:value).textFieldStyle(.roundedBorder).monospacedDigit()
                .labelsHidden().accessibilityLabel(label)
        }
    }
    private func run(resuming:Bool) {
        guard let range, task == nil else { return }
        let panel = NSOpenPanel()
        panel.canChooseDirectories = true; panel.canChooseFiles = false
        panel.prompt = resuming ? "Resume Range" : "Choose Location"
        panel.message = resuming ? "Select the folder containing sequence.json." :
            "Mote will create a new sequence folder inside this location."
        guard panel.runModal() == .OK, let parent = panel.url else { return }
        let url = resuming ? parent : parent.appendingPathComponent("\(model.title) · \(range[0])–\(range[1]) · \(range[2])")
        folder = url
        done = 0; stopping = false
        status = resuming ? "Verifying published frames…" : "Preparing sequence…"
        let job = MRJob(), request = MRJob()
        task = job; pause = request
        let args = ["start":range[0],"end":range[1],"step":range[2]]
        model.renderRange(args,to:url,resume:resuming,job:job,pause:request) { frame,n,total,reused in
            done = n
            if !stopping { status = "\(reused ? "Verified" : "Rendered") frame \(frame)   ·   \(n) of \(total)" }
        } completion: { result in
            task = nil; pause = nil
            switch result {
            case .success(let record):
                status = record["state"] as? String == "complete" ? "Complete   ·   \(done) frames" :
                    "Paused after \(done) frames. Choose Resume and select this folder."
            case .failure(let error):
                status = stopping ? "Stopped. Completed frames are kept." : error.localizedDescription
            }
            stopping = false
        }
    }
    var body: some View {
        let shot = model.shot
        VStack(alignment:.leading,spacing:18) {
            Label("Render Range",systemImage:"film.stack").font(.system(size:19,weight:.semibold))
            Text("\(model.title)   ·   \(shot.width) × \(shot.height)   ·   \(shot.spp) spp   ·   \(shot.backend.uppercased())")
                .font(Theme.label).foregroundStyle(Theme.subtle)
            HStack(spacing:14) {
                field("First frame",$start)
                field("Last frame",$end)
                field("Step",$stride)
            }.disabled(task != nil)
            if let range {
                let bytes = Int64(shot.width)*Int64(shot.height)*Int64(range[3])*16
                let size = ByteCountFormatter.string(fromByteCount:bytes,countStyle:.file)
                Text("\(range[3]) frames   ·   \(size) for raw RGBA alone").font(Theme.label).monospacedDigit()
                ProgressView(value:Double(min(done,range[3])),total:Double(range[3])).tint(Theme.accent)
            } else {
                Text("Use frames \(first) through \(last), a positive step and up to 100,000 frames.").foregroundStyle(.orange)
            }
            Text(status).foregroundStyle(Theme.subtle).fixedSize(horizontal:false,vertical:true)
            if let folder {
                Button { NSWorkspace.shared.activateFileViewerSelecting([folder]) } label: {
                    Label(folder.lastPathComponent,systemImage:"folder").lineLimit(1)
                }.buttonStyle(.link)
            }
            Rule()
            HStack {
                Button("Done") { dismiss() }.keyboardShortcut(.cancelAction).disabled(task != nil)
                Spacer()
                if let task, let pause {
                    Button("Cancel") { stopping = true; status = "Cancelling…"; task.cancel() }
                    Button("Pause After Frame") { stopping = true; status = "Pausing…"; pause.cancel() }.disabled(stopping)
                } else {
                    Button("Resume…") { run(resuming:true) }.disabled(range == nil)
                    Button("Render…") { run(resuming:false) }.disabled(range == nil).keyboardShortcut(.defaultAction)
                }
            }
        }.padding(26).frame(width:480).interactiveDismissDisabled(task != nil)
    }
}

struct ShutterControls: View {
    @ObservedObject var model: Workspace
    private var settings:Record? { model.shot.animation?["shutter"] as? Record }
    private func update(_ value:Record?) {
        model.edit { shot in
            guard var clip = shot.animation else { return }
            clip["shutter"] = value
            shot.scene["animation"] = clip
        }
    }
    private func set(_ key:String,_ value:Any) {
        guard var window = settings else { return }
        window[key] = value
        update(window)
    }
    var body: some View {
        InspectorGroup(title:"Shutter",icon:"camera.aperture") {
            SettingRow(title:"Motion blur") {
                Toggle("Motion blur",isOn:Binding(get:{ settings != nil },set:{
                    update($0 ? ["open":-0.25,"close":0.25,"slices":8,"pattern":"stratified"] : nil)
                })).labelsHidden().toggleStyle(.switch).controlSize(.small)
            }
            if let window = settings {
                let open = (window["open"] as? NSNumber)?.doubleValue ?? 0
                let close = (window["close"] as? NSNumber)?.doubleValue ?? 0
                let jitter = window["pattern"] as? String != "midpoint"
                SettingRow(title:"Open · frames") {
                    ValueField(title:"Open",value:open,digits:3,range:(-10)...close) { set("open",$0) }.frame(width:85)
                }
                SettingRow(title:"Close · frames") {
                    ValueField(title:"Close",value:close,digits:3,range:open...10) { set("close",$0) }.frame(width:85)
                }
                SettingRow(title:"Time slices") {
                    ValueField(title:"Slices",value:Double(window["slices"] as? Int ?? 8),range:1...256) {
                        set("slices",Int($0))
                    }.frame(width:85)
                }
                SettingRow(title:"Timing") {
                    Choices(label:"Shutter sampling",selected:jitter ? "Stratified" : "Midpoint",
                            names:["Stratified","Midpoint"]) { set("pattern",$0.lowercased()) }
                }
                let incompatible = model.shot.adaptive || ["sampling","all"].contains(model.shot.options["aovs"] as? String ?? "")
                if incompatible {
                    Text("Choose fixed sampling and Geometry or None for motion blur.").font(Theme.label).foregroundStyle(Theme.gold)
                } else {
                    Text(String(format:"%.1f°   ·   %d effective slices",(close-open)*360,
                                close == open ? 1 : min(model.shot.spp,window["slices"] as? Int ?? 8)))
                        .font(Theme.label.monospacedDigit()).foregroundStyle(Theme.muted)
                }
            }
        }
    }
}
