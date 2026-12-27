import SwiftUI

// The sheet owns a snapshot of the current edit, independent of the completed film.
final class SceneExport: ObservableObject, Identifiable {
    let title: String
    let scene: Record
    enum Family: String {
        case gltf = "glTF", usd = "USD", obj = "OBJ"
        var formats: [String] {
            switch self {
            case .gltf: return ["glb","gltf"]
            case .usd: return ["usda","usdc"]
            case .obj: return ["obj"]
            }
        }
    }
    let kind: Family
    var family: String { kind.rawValue }
    var fields: [String] {
        [kind == .obj ? "triangles" : "meshes","instances","materials",kind == .usd ? "lights" : "maps"]
    }
    @Published private(set) var format: String
    @Published var allowLossy = false
    @Published private(set) var report: Record?
    @Published private(set) var issue: String?
    @Published private(set) var busy = false

    init(_ shot: Shot, title: String, kind: Family) {
        self.kind = kind
        format = kind.formats[0]
        self.title = title
        scene = shot.scene
    }
    var losses: [String] { report?["losses"] as? [String] ?? [] }
    var blocked: [String] { report?["blocked"] as? [String] ?? [] }
    var ready: Bool { report != nil && blocked.isEmpty && (losses.isEmpty || allowLossy) && !busy }

    func select(_ value:String, in model:Workspace) {
        guard !busy, value != format, kind.formats.contains(value) else { return }
        report = nil
        allowLossy = false
        format = value
        run(in:model)
    }

    func run(in model: Workspace, to url: URL? = nil) {
        guard !busy, url == nil || ready else { return }
        if let url, url.resolvingSymlinksInPath().path.hasPrefix(Bundle.main.bundlePath + "/") {
            issue = "Choose a location outside the Mote app."
            return
        }
        busy = true
        issue = nil
        if url != nil { model.setExportBusy(true) }
        let doc = scene, choice = format, accept = allowLossy
        DispatchQueue.global(qos:.userInitiated).async {
            let result = Result { try Self.convert(doc,format:choice,accept:accept,to:url) }
            DispatchQueue.main.async { [self] in
                busy = false
                if url != nil { model.setExportBusy(false) }
                guard self === model.stageExport else { return }
                switch result {
                case .success(let plan):
                    report = plan
                    if let url {
                        model.lastExport = url
                        model.stageExport = nil
                    }
                case .failure(let failure): issue = failure.localizedDescription
                }
            }
        }
    }
    private static func convert(_ doc:Record,format:String,accept:Bool,to url:URL?) throws -> Record {
        if !Family.usd.formats.contains(format) {
            return try MREngine.exportModel(doc,format:format,allowLossy:accept,folder:url?.path)
        }
        let fm = FileManager.default
        let temp = fm.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try fm.createDirectory(at:temp,withIntermediateDirectories:false)
        defer { try? fm.removeItem(at:temp) }
        let input = temp.appendingPathComponent("input.mote")
        try Workspace.write(type:.mote,doc:doc,image:nil,to:input)
        let plan = temp.appendingPathComponent("plan.json"), log = temp.appendingPathComponent("log")
        try Data().write(to:plan)
        try Data().write(to:log)
        let out = try FileHandle(forWritingTo:plan), err = try FileHandle(forWritingTo:log)
        let process = Process()
        process.executableURL = Workspace.usd
        var args = ["export-scene",input.path,"--format",format]
        if accept { args.append("--allow-lossy") }
        if let url { args += ["--output",url.path] }
        process.arguments = args
        Workspace.isolateUSD(process,in:temp)
        process.standardOutput = out
        process.standardError = err
        try process.run()
        process.waitUntilExit()
        try out.close()
        try err.close()
        guard process.terminationStatus == 0 else {
            let reason = try String(contentsOf:log,encoding:.utf8).trimmingCharacters(in:.whitespacesAndNewlines)
            throw AppError(reason.isEmpty ? "Could not export the scene." : String(reason.suffix(512)))
        }
        guard let summary = try JSONSerialization.jsonObject(with:Data(contentsOf:plan)) as? Record,
              summary["version"] as? Int == 1, summary["format"] as? String == format else {
            throw AppError("The USD helper returned an invalid export report.")
        }
        return summary
    }
}

struct SceneExportSheet: View {
    @ObservedObject var model: Workspace
    @ObservedObject var session: SceneExport
    private func chooseFolder() {
        let panel = NSSavePanel()
        panel.title = "Export \(session.family) scene"
        panel.prompt = "Export"
        panel.message = "Choose a name for a new folder. Existing folders are never replaced."
        panel.nameFieldStringValue = session.title + " – " + session.family
        if panel.runModal() == .OK, let url = panel.url { session.run(in:model,to:url) }
    }
    var body: some View {
        VStack(alignment:.leading,spacing:0) {
            HStack(spacing:12) {
                Image(systemName:"cube.transparent").font(.system(size:22)).foregroundStyle(Theme.accent)
                    .frame(width:38,height:38).background(Theme.selected,in:RoundedRectangle(cornerRadius:10))
                VStack(alignment:.leading,spacing:3) {
                    Text("Export \(session.family) scene").font(.system(size:16,weight:.semibold))
                    Text(session.title).font(Theme.label).foregroundStyle(Theme.subtle).lineLimit(1)
                }
                Spacer()
                if session.busy { ProgressView().controlSize(.small) }
            }.padding(20).background(Theme.bar)
            Rule()
            VStack(alignment:.leading,spacing:16) {
                if session.kind != .obj {
                    Picker("Format",selection:Binding(get:{ session.format },set:{ session.select($0,in:model) })) {
                        if session.kind == .gltf {
                            Text("GLB · Single file").tag("glb")
                            Text("glTF · Separate files").tag("gltf")
                        } else {
                            Text("USDA · Text").tag("usda")
                            Text("USDC · Binary").tag("usdc")
                        }
                    }.pickerStyle(.segmented).labelsHidden().disabled(session.busy)
                }
                if let report = session.report {
                    HStack(spacing:0) {
                        ForEach(session.fields,id:\.self) { key in
                            VStack(spacing:4) {
                                Text(String(report[key] as? Int ?? 0)).font(.system(size:18,weight:.medium)).monospacedDigit()
                                Text(key.capitalized).font(Theme.label).foregroundStyle(Theme.subtle)
                            }.frame(maxWidth:.infinity)
                        }
                    }.padding(.vertical,13).background(Theme.field,in:RoundedRectangle(cornerRadius:9))
                    let maps = report["maps"] as? Int ?? ((report["files"] as? [String] ?? []).count - 1)
                    let detail = session.format == "obj" ? "Scene.mtl" + (maps > 0 ? " + PNG maps" : "") :
                        session.format == "glb" ? (maps > 0 ? "Maps embedded" : "Self-contained") :
                        (session.format == "gltf" ? "Scene.bin" + (maps > 0 ? " + PNG maps" : "") : "\(maps) PNG maps")
                    let frame = (report["time"] as? NSNumber).map { " · Frame " + $0.stringValue } ?? ""
                    Label("Scene.\(session.format) · \(detail)" + frame,systemImage:"folder")
                        .font(Theme.label).foregroundStyle(Theme.accent)
                    ScrollView {
                        VStack(alignment:.leading,spacing:9) {
                            ForEach(session.blocked + session.losses,id:\.self) { message in
                                Label(message,systemImage:"exclamationmark.triangle").foregroundStyle(Theme.gold)
                            }
                            ForEach(report["notes"] as? [String] ?? [],id:\.self) { note in
                                Label(note,systemImage:"info.circle").foregroundStyle(Theme.subtle)
                            }
                        }.frame(maxWidth:.infinity,alignment:.leading).fixedSize(horizontal:false,vertical:true)
                    }.frame(height:session.kind == .usd ? 124 : (session.kind == .obj ? 196 : 172))
                    if !session.losses.isEmpty && session.blocked.isEmpty {
                        VStack(alignment:.leading,spacing:6) {
                            Toggle("Accept the listed changes for this \(session.family) copy",isOn:$session.allowLossy)
                                .toggleStyle(.checkbox).disabled(session.busy)
                            if maps > 0 {
                                Text("Export writes 8-bit PNG maps. Opening or saving the .mote scene keeps the original textures.")
                                    .font(Theme.label).foregroundStyle(Theme.subtle)
                                    .fixedSize(horizontal:false,vertical:true)
                            }
                        }
                    }
                } else if session.issue == nil {
                    Text("Checking the current scene…").frame(height:100)
                }
                if let issue = session.issue { Text(issue).foregroundStyle(Theme.gold).lineLimit(4) }
            }.font(Theme.body).padding(20)
            Rule()
            HStack {
                if !session.blocked.isEmpty { Text("Cannot export this scene").foregroundStyle(Theme.gold) }
                else if session.ready { Label("Ready to export",systemImage:"checkmark.circle").foregroundStyle(Theme.green) }
                Spacer()
                Button("Cancel") { model.stageExport = nil }.keyboardShortcut(.cancelAction).disabled(model.saving)
                Button("Export Folder…",action:chooseFolder).keyboardShortcut(.defaultAction)
                    .buttonStyle(.borderedProminent).disabled(!session.ready)
            }.padding(16).background(Theme.bar)
        }.frame(width:490).background(Theme.base).foregroundStyle(Theme.text)
            .interactiveDismissDisabled(model.saving)
    }
}
