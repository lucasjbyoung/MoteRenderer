import SwiftUI
import UniformTypeIdentifiers

struct FinishSettings: Equatable {
    static let fields = MREngine.finishOptions()
    var view = fields["view"]!["default"] as! String
    var exposure = fields["exposure"]!["default"] as! Double
    var denoise = fields["denoise"]!["default"] as! String
    var mix = fields["mix"]!["default"] as! Double
    var values: Record {
        ["view":view,"exposure":exposure,"denoise":denoise,"mix":Int(mix)]
    }
}

// Always start from the completed scene-linear beauty, including on retry.
final class FinishSession: ObservableObject, Identifiable {
    let source: MRImage
    let title: String
    @Published var settings = FinishSettings()
    @Published private(set) var preview: NSImage?
    @Published private(set) var busy = false
    @Published private(set) var saving = false
    @Published private(set) var error: String?
    private var job: MRJob?
    private var applied: FinishSettings?
    private(set) var files: [String:Data] = [:]
    var ready: Bool { !busy && !saving && settings == applied && preview != nil }

    init(_ source: MRImage, title: String) {
        self.source = source
        self.title = title
    }

    func update() {
        guard !busy && !saving else { return }
        let task = MRJob(), options = settings
        job = task
        busy = true
        error = nil
        DispatchQueue.global(qos:.userInitiated).async { [self] in
            let output = Result { try MREngine.finish(source,settings:options.values,job:task) }
            DispatchQueue.main.async { [self] in
                guard job === task else { return }
                job = nil
                busy = false
                do {
                    let result = try output.get()
                    guard let data = result["frame.png"], let image = NSImage(data:data) else {
                        throw AppError("Couldn’t open the preview.")
                    }
                    applied = options
                    files = result
                    preview = image
                } catch { self.error = error.localizedDescription }
            }
        }
    }

    func cancel() {
        job?.cancel()
        job = nil
        busy = false
    }

    func save(_ ext: String, in model: Workspace) {
        guard ready, let data = files["frame."+ext] else { return }
        let panel = NSSavePanel()
        panel.nameFieldStringValue = title + (ext == "png" ? " Display.png" : " Linear.rgba")
        if ext == "png" { panel.allowedContentTypes = [.png] }
        guard panel.runModal() == .OK, let url = panel.url else { return }
        if url.resolvingSymlinksInPath().path.hasPrefix(Bundle.main.bundlePath + "/") {
            error = "Choose a folder outside the Mote application."
            return
        }
        saving = true
        error = nil
        DispatchQueue.global(qos:.userInitiated).async {
            let started = ExportReceipt.now
            let output = Result { try data.write(to:url,options:.atomic) }
            let receipt = ExportReceipt(url,since:started)
            DispatchQueue.main.async { [self] in
                saving = false
                if case .failure(let problem) = output { error = problem.localizedDescription }
                else if model.finishing === self { model.lastOutput = receipt }
            }
        }
    }
}

struct FinishSheet: View {
    @ObservedObject var session: FinishSession
    @ObservedObject var model: Workspace
    @Environment(\.dismiss) var dismiss
    private let labels = ["agx":"AgX","standard":"Standard","neutral":"Khronos PBR Neutral",
                          "off":"Off","metal":"Metal","cpu":"CPU"]
    private func choices(_ key:String) -> [String] {
        FinishSettings.fields[key]!["enum"] as! [String]
    }
    private func slider(_ title:String,_ key:String,_ value:Binding<Double>,_ step:Double,_ text:String) -> some View {
        let spec = FinishSettings.fields[key]!
        let lo = spec["minimum"] as! Double, hi = spec["maximum"] as! Double
        return VStack(spacing:6) {
            HStack {
                Text(title)
                Spacer()
                Text(text).monospacedDigit().foregroundStyle(Theme.accent)
            }
            Slider(value:value,in:lo...hi,step:step).accessibilityLabel(title)
        }
    }
    private var inspector: some View {
        VStack(alignment:.leading,spacing:18) {
            HStack {
                Text("Display").font(.headline)
                Spacer()
                Text("sRGB").foregroundStyle(Theme.muted)
            }
            Picker("View",selection:$session.settings.view) {
                ForEach(choices("view"),id:\.self) { Text(labels[$0] ?? $0).tag($0) }
            }.labelsHidden().frame(maxWidth:.infinity)
            slider("Exposure","exposure",$session.settings.exposure,0.05,
                   String(format:"%+.2f EV",session.settings.exposure))
            Rule()
            VStack(alignment:.leading,spacing:9) {
                Text("Denoise").font(.headline)
                Picker("Denoise",selection:$session.settings.denoise) {
                    ForEach(choices("denoise"),id:\.self) { Text(labels[$0] ?? $0).tag($0) }
                }.labelsHidden().pickerStyle(.segmented)
            }
            slider("Mix","mix",$session.settings.mix,1,"\(Int(session.settings.mix))%")
                .disabled(session.settings.denoise == "off")
            Text("Denoising affects both exports. The view and exposure apply only to the PNG.")
                .foregroundStyle(Theme.subtle).fixedSize(horizontal:false,vertical:true)
            Spacer(minLength:0)
            HStack {
                Button("Reset") { session.settings = FinishSettings() }.buttonStyle(.plain)
                Spacer()
                Button("Update Preview") { session.update() }
                    .disabled(session.ready).keyboardShortcut(.return,modifiers:[])
            }
        }.padding(20).frame(width:256).disabled(session.busy || session.saving)
    }
    var body: some View {
        VStack(spacing:0) {
            HStack(spacing:10) {
                Image(systemName:"camera.filters").foregroundStyle(Theme.accent)
                Text("Finish Render").font(.headline)
                Text(session.title).lineLimit(1).foregroundStyle(Theme.muted)
                Spacer()
                Text("\(session.source.width) × \(session.source.height)   ·   \(session.source.samples) spp")
                    .monospacedDigit().foregroundStyle(Theme.subtle)
            }.padding(18)
            Rule()
            HStack(spacing:0) {
                ZStack {
                    Theme.canvas
                    if let image = session.preview {
                        Image(nsImage:image).resizable().scaledToFit().padding(16)
                            .accessibilityLabel("Display preview")
                    }
                    if let error = session.error {
                        Text(error).padding(16).well(10).padding(26)
                    } else if session.busy {
                        HStack(spacing:12) {
                            ProgressView().controlSize(.small)
                            Text("Processing in Blender…")
                            Button("Stop") { session.cancel() }
                        }.padding(14).well(10)
                    } else if session.preview == nil {
                        Text("Update the preview to see your changes.").foregroundStyle(Theme.subtle)
                    } else if !session.ready && !session.saving {
                        Text("Preview needs updating").padding(10).well(8)
                            .frame(maxHeight:.infinity,alignment:.bottom).padding(22)
                    }
                }
                VerticalRule()
                inspector
            }.frame(height:432)
            Rule()
            HStack(spacing:12) {
                Button("Done") { dismiss() }.keyboardShortcut(.cancelAction).disabled(session.saving)
                Text("Original render preserved").foregroundStyle(Theme.muted)
                Spacer()
                Button("Save Linear RGBA…") { session.save("rgba",in:model) }.disabled(!session.ready)
                Button("Save PNG…") { session.save("png",in:model) }.disabled(!session.ready).buttonStyle(.borderedProminent)
            }.padding(16)
        }.frame(width:824).font(Theme.body).foregroundStyle(Theme.text).background(Theme.base)
            .interactiveDismissDisabled(session.saving).onDisappear { session.cancel() }
    }
}
