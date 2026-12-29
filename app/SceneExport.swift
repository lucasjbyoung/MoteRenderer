import SwiftUI

// The sheet owns a snapshot of the current edit, independent of the completed film.
final class SceneExport: ObservableObject, Identifiable {
    let title: String
    let scene: Record
    enum Family: String {
        case gltf = "glTF", usd = "USD", obj = "OBJ", mesh = "Mesh"
        var formats: [String] {
            switch self {
            case .gltf: return ["glb","gltf"]
            case .usd: return ["usda","usdc","usdz"]
            case .obj: return ["obj"]
            case .mesh: return ["ply","stl"]
            }
        }
    }
    let kind: Family
    var family: String { kind == .mesh ? format.uppercased() : kind.rawValue }
    var fields: [String] {
        if kind == .mesh { return ["triangles","vertices","instances"] }
        return [kind == .obj ? "triangles" : "meshes","instances","materials",kind == .usd ? "lights" : "maps"]
    }
    @Published private(set) var format: String
    @Published private(set) var units = ""
    @Published private(set) var upAxis = ""
    @Published private(set) var animated = false
    var hasRange: Bool { kind == .usd && scene["animation"] != nil }
    @Published var allowLossy = false
    func choices(_ name:String) -> [String] {
        MREngine.importOptions(file:"Scene." + format)[name]?["enum"] as? [String] ?? []
    }
    private func resetScale() {
        if kind == .mesh {
            units = choices("units").first ?? ""
            upAxis = choices("up_axis").first ?? ""
        }
    }
    @Published private(set) var report: Record?
    @Published private(set) var issue: String?
    @Published private(set) var busy = false

    init(_ shot: Shot, title: String, kind: Family) {
        self.kind = kind
        format = kind.formats[0]
        self.title = title
        scene = shot.scene
        resetScale()
    }
    var losses: [String] { report?["losses"] as? [String] ?? [] }
    var blocked: [String] { report?["blocked"] as? [String] ?? [] }
    var ready: Bool { report != nil && blocked.isEmpty && (losses.isEmpty || allowLossy) && !busy }

    func select(_ value:String, in model:Workspace) {
        guard !busy, value != format, kind.formats.contains(value) else { return }
        report = nil
        allowLossy = false
        format = value
        resetScale()
        run(in:model)
    }
    func setAnimated(_ value:Bool,in model:Workspace) {
        guard hasRange, !busy, animated != value else { return }
        animated = value
        report = nil
        allowLossy = false
        run(in:model)
    }
    func scale(units next:String,axis:String,in model:Workspace) {
        guard kind == .mesh, !busy, choices("units").contains(next), choices("up_axis").contains(axis),
              next != units || axis != upAxis else { return }
        units = next
        upAxis = axis
        allowLossy = false
        report = nil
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
        let doc = scene, choice = format, accept = allowLossy, length = units, axis = upAxis, range = animated
        DispatchQueue.global(qos:.userInitiated).async {
            let started = ExportReceipt.now
            let result = Result { try Self.convert(doc,format:choice,units:length,axis:axis,animated:range,accept:accept,to:url) }
            let receipt = url.map { ExportReceipt($0,since:started) }
            DispatchQueue.main.async { [self] in
                busy = false
                if url != nil { model.setExportBusy(false) }
                guard self === model.stageExport else { return }
                switch result {
                case .success(let plan):
                    report = plan
                    if let receipt {
                        model.lastOutput = receipt
                        model.stageExport = nil
                    }
                case .failure(let failure): issue = failure.localizedDescription
                }
            }
        }
    }
    private static func convert(_ doc:Record,format:String,units:String,axis:String,animated:Bool,accept:Bool,to url:URL?) throws -> Record {
        if !Family.usd.formats.contains(format) {
            return try MREngine.exportModel(doc,format:format,units:units,upAxis:axis,allowLossy:accept,folder:url?.path)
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
        if animated { args.append("--animated") }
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
              summary["version"] as? Int == 1, summary["format"] as? String == format,
              (summary["animated"] as? Bool ?? false) == animated else {
            throw AppError("The USD helper returned an invalid export report.")
        }
        return summary
    }
}

struct SceneExportSheet: View {
    @ObservedObject var model: Workspace
    @ObservedObject var session: SceneExport
    private var scaleControls: some View {
        HStack(spacing:16) {
            Picker("Units",selection:Binding(get:{ session.units },set:{
                session.scale(units:$0,axis:session.upAxis,in:model)
            })) {
                ForEach(session.choices("units"),id:\.self) { unit in
                    Text(["m":"Metres","cm":"Centimetres","mm":"Millimetres","in":"Inches","ft":"Feet"][unit] ?? unit).tag(unit)
                }
            }
            Picker("Up axis",selection:Binding(get:{ session.upAxis },set:{
                session.scale(units:session.units,axis:$0,in:model)
            })) {
                Text("Y").tag("y")
                Text("Z").tag("z")
            }.pickerStyle(.segmented).frame(width:146)
        }.disabled(session.busy)
    }
    private func fileDetails(_ report:Record,maps:Int) -> String {
        switch session.format {
        case "ply","stl":
            guard let xyz = report["size_xyz"] as? [NSNumber], xyz.count == 3 else { return "Binary mesh" }
            let span = xyz.map { String(format:"%.5g",$0.doubleValue) }.joined(separator:" × ")
            return "X × Y × Z   " + span + " " + session.units
        case "obj": return "Scene.mtl" + (maps > 0 ? " + PNG maps" : "")
        case "glb": return maps > 0 ? "Maps embedded" : "Self-contained"
        case "gltf": return "Scene.bin" + (maps > 0 ? " + PNG maps" : "")
        default:
            if let shot = report["animation"] as? Record, let fps = shot["fps"] as? [Int], fps.count == 2,
               let start = shot["start"] as? Int, let end = shot["end"] as? Int {
                let rate = fps[1] == 1 ? "\(fps[0])" : "\(fps[0])/\(fps[1])"
                let mapsText = maps == 0 ? "" : " · \(maps) PNG maps"
                return "Frames \(start)–\(end) · \(rate) fps" + mapsText
            }
            if session.format == "usdz" {
                return maps == 0 ? "Self-contained" : "\(maps) embedded PNG " + (maps == 1 ? "map" : "maps")
            }
            return "\(maps) PNG maps"
        }
    }
    private var title: String {
        "Export " + session.family + (session.kind == .mesh ? " mesh" : " scene")
    }
    private func chooseFolder() {
        let panel = NSSavePanel()
        panel.title = title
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
                    Text(title).font(.system(size:16,weight:.semibold))
                    Text(session.title).font(Theme.label).foregroundStyle(Theme.subtle).lineLimit(1)
                }
                Spacer()
                if session.busy { ProgressView().controlSize(.small) }
            }.padding(20).background(Theme.bar)
            Rule()
            VStack(alignment:.leading,spacing:16) {
                if session.kind != .obj {
                    Picker("Format",selection:Binding(get:{ session.format },set:{ session.select($0,in:model) })) {
                        if session.kind == .mesh {
                            Text("PLY · Indexed mesh").tag("ply")
                            Text("STL · Facets").tag("stl")
                        } else if session.kind == .gltf {
                            Text("GLB · Single file").tag("glb")
                            Text("glTF · Separate files").tag("gltf")
                        } else {
                            Text("USDA · Text").tag("usda")
                            Text("USDC · Binary").tag("usdc")
                            Text("USDZ · Package").tag("usdz")
                        }
                    }.pickerStyle(.segmented).labelsHidden().disabled(session.busy)
                }
                if session.hasRange {
                    Picker("Animation",selection:Binding(get:{ session.animated },set:{ session.setAnimated($0,in:model) })) {
                        Text("Current frame").tag(false)
                        Text("Full shot").tag(true)
                    }.pickerStyle(.segmented).disabled(session.busy)
                }
                if session.kind == .mesh { scaleControls }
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
                    let detail = fileDetails(report,maps:maps)
                    let frame = (report["time"] as? NSNumber).map { " · Frame " + $0.stringValue } ?? ""
                    Label("Scene.\(session.format) · \(detail)" + frame,systemImage:"folder").fixedSize(horizontal:false,vertical:true)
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
