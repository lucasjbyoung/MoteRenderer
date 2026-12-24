import SwiftUI
import MetalKit

struct StudioConversion {
    let scene: Record
    let report: Record
    let image: MRImage
    let elapsed: Double
}

// No edits to the current document until the user accepts the exact preview.
final class StudioImport: ObservableObject, Identifiable {
    let url: URL
    static let registry = MREngine.importOptions()
    @Published private(set) var settings = registry.compactMapValues { $0["default"] as? String }
    @Published private(set) var links: [NSNumber:String] = [:]
    @Published private(set) var converted: StudioConversion?
    @Published private(set) var busy = false
    @Published private(set) var error: String?
    var presented: (() -> Void)?
    private let queue = DispatchQueue(label:"Mote.Import",qos:.userInitiated)
    private let engine = MREngine()
    private var generation = 0
    private var work: DispatchWorkItem?
    init(url: URL) { self.url = url; refresh() }

    func set(_ key: String,_ value:String) {
        settings[key] = value
        refresh()
    }
    func relink(_ material:Int,to replacement:URL?) {
        links[NSNumber(value:material)] = replacement?.path
        refresh()
    }
    func choose(_ material:Int) {
        let panel = NSOpenPanel()
        panel.prompt = "Relink"
        panel.allowedContentTypes = [.png]
        panel.allowsMultipleSelection = false
        if panel.runModal() == .OK, let file = panel.url { relink(material,to:file) }
    }
    func reset() {
        settings = Self.registry.compactMapValues { $0["default"] as? String }
        links = [:]
        refresh()
    }
    private func refresh() {
        generation += 1
        work?.cancel()
        let token = generation, params = settings, files = settings["textures"] == "relative" ? links : [:]
        busy = true; error = nil
        let pending = DispatchWorkItem { [weak self] in
            guard let self else { return }
            let start = Date()
            do {
                let output = try MREngine.convert3DS(self.url.path,settings:params,links:files)
                guard let scene = output["snapshot"] as? Record, let report = output["report"] as? Record else {
                    throw AppError("The 3DS model could not be converted.")
                }
                let elapsed = -start.timeIntervalSinceNow
                var settings = Shot.defaults
                settings["width"] = 480; settings["height"] = 300
                let session = try MRViewport(scene:scene,settings:settings)
                let image = try self.engine.preview(session,pose:session.initial,samples:32)
                DispatchQueue.main.async {
                    guard self.generation == token else { return }
                    self.converted = StudioConversion(scene:scene,report:report,image:image,elapsed:elapsed)
                    self.busy = false
                }
            } catch {
                DispatchQueue.main.async {
                    guard self.generation == token else { return }
                    self.error = error.localizedDescription; self.busy = false
                }
            }
        }
        work = pending
        queue.async(execute:pending)
    }
}

struct ImportSheet: View {
    @ObservedObject var session: StudioImport
    @ObservedObject var model: Workspace
    var report: Record { session.converted?.report ?? [:] }
    var body: some View {
        VStack(spacing:0) {
            HStack(spacing:11) {
                Image(systemName:"shippingbox").font(.system(size:19)).foregroundStyle(Theme.accent)
                VStack(alignment:.leading,spacing:2) {
                    Text("Import 3D Studio").font(.system(size:15,weight:.semibold))
                    Text(session.url.lastPathComponent).foregroundStyle(Theme.muted).lineLimit(1)
                }
                Spacer()
                if session.busy { ProgressView().controlSize(.small) }
                else if let value = session.converted {
                    Text(String(format:"%.0f ms import",value.elapsed*1000)).foregroundStyle(Theme.muted).font(Theme.label)
                }
            }.padding(.horizontal,22).frame(height:64).background(Theme.bar)
            Rule()
            HStack(alignment:.top,spacing:0) {
                VStack(alignment:.leading,spacing:12) {
                    ZStack {
                        Theme.canvas
                        if let image = session.converted?.image {
                            StillFrame(image:image,presented:session.presented).opacity(session.busy || session.error != nil ? 0.45 : 1)
                        }
                        if session.busy { ProgressView().controlSize(.small) }
                        else if session.error != nil {
                            Image(systemName:"exclamationmark.triangle").font(.largeTitle).foregroundStyle(Theme.gold)
                        }
                    }.frame(width:416,height:260).clipShape(RoundedRectangle(cornerRadius:9))
                    HStack {
                        Label("\(report["meshes"] as? Int ?? 0) meshes",systemImage:"cube")
                        Spacer()
                        Text("\(report["triangles"] as? Int ?? 0) triangles")
                        Spacer()
                        Text("\((report["materials"] as? [String])?.count ?? 0) materials")
                    }.font(Theme.label).foregroundStyle(Theme.subtle)
                    if let bounds = report["bounds"] as? [[Double]], bounds.count == 2,
                       let scale = report["master_scale"] as? Double {
                        HStack {
                            Text("Size  ·  X, Y, Z")
                            Text(zip(bounds[1],bounds[0]).map { String(format:"%.4g",$0-$1) }
                                .joined(separator:" × ")+" m").foregroundStyle(Theme.subtle)
                            Spacer()
                            Text(String(format:"File scale  %.4g",scale))
                        }.lineLimit(1).minimumScaleFactor(0.75).font(Theme.label.monospacedDigit()).foregroundStyle(Theme.muted)
                    }
                    Rule()
                    ScrollView {
                        VStack(alignment:.leading,spacing:7) {
                            if let error = session.error {
                                Text(error).foregroundStyle(Theme.gold)
                            } else {
                                ForEach(report["warnings"] as? [String] ?? [],id:\.self) { warning in
                                    Text(warning).foregroundStyle(Theme.subtle)
                                }
                                if let skipped = report["skipped"] as? Record {
                                    let codes = (skipped["chunks"] as? [String] ?? []).joined(separator:", ")
                                    if !codes.isEmpty { Text("Skipped chunks  \(codes)").foregroundStyle(Theme.muted) }
                                }
                            }
                        }.font(.system(size:12)).frame(maxWidth:.infinity,alignment:.leading).textSelection(.enabled)
                    }
                }.padding(19)
                VerticalRule()
                VStack(alignment:.leading,spacing:14) {
                    Text("Scene settings").font(.headline)
                    choice("units","Units",["Metres","Centimetres","Millimetres","Inches","Feet"])
                    choice("scale_mode","File scale",["Multiply","Divide","Ignore"])
                    choice("up_axis","Up axis",["Z up","Y up"])
                    choice("coordinates","Vertices",["World space","Local space"])
                    choice("view","Camera",["Perspective","Front","Top"])
                    Rule()
                    choice("textures","Textures",["Relative PNGs","Ignore"])
                    ScrollView {
                        VStack(alignment:.leading,spacing:10) {
                            let maps = report["maps"] as? [Record] ?? []
                            if maps.isEmpty { Text("No diffuse maps").foregroundStyle(Theme.muted) }
                            ForEach(maps.indices,id:\.self) { i in
                                let asset = maps[i]
                                let key = asset["material"] as? Int ?? 0
                                let replacement = session.links[NSNumber(value:key)]
                                let status = asset["status"] as? String ?? ""
                                HStack(spacing:6) {
                                    Circle().fill(asset["index"] == nil ? Theme.gold : Theme.green).frame(width:6,height:6)
                                    VStack(alignment:.leading,spacing:3) {
                                        Text(replacement.map { URL(fileURLWithPath:$0).lastPathComponent } ??
                                             (asset["reference"] as? String ?? "Map")).lineLimit(1).truncationMode(.middle)
                                        Text(status.capitalized).foregroundStyle(Theme.muted).font(.caption)
                                    }
                                    Spacer(minLength:0)
                                    if replacement != nil {
                                        Tool("arrow.counterclockwise","Reset map",size:12) { session.relink(key,to:nil) }
                                    }
                                    Tool("link","Relink PNG",size:12) { session.choose(key) }
                                }.disabled(session.settings["textures"] == "ignore")
                            }
                        }.frame(maxWidth:.infinity,alignment:.leading).font(Theme.label)
                    }
                }.frame(width:248).padding(19)
            }.frame(height:497)
            Rule()
            HStack(spacing:12) {
                Button("Reset") { session.reset() }.buttonStyle(.plain).foregroundStyle(Theme.subtle)
                Spacer()
                Button("Cancel") { model.importer = nil }.keyboardShortcut(.cancelAction)
                Button("Import Scene") { model.accept(session) }.keyboardShortcut(.defaultAction)
                    .disabled(session.busy || session.error != nil || session.converted == nil)
            }.padding(.horizontal,20).frame(height:54).background(Theme.bar)
        }.font(Theme.body).foregroundStyle(Theme.text).background(Theme.base).tint(Theme.accent)
    }
    func choice(_ key:String,_ title:String,_ labels:[String]) -> some View {
        let spec = StudioImport.registry[key]!
        let values = spec["enum"] as! [String]
        let selected = values.firstIndex(of:session.settings[key] ?? "") ?? 0
        return SettingRow(title:title) {
            Choices(label:title,selected:labels[selected],names:labels) { choice in
                if let i = labels.firstIndex(of:choice) { session.set(key,values[i]) }
            }
        }.help(spec["description"] as? String ?? title)
    }
}
