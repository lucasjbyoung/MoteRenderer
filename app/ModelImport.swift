import SwiftUI
import MetalKit
import UniformTypeIdentifiers

struct ModelConversion {
    let scene: Record
    let report: Record
    let image: MRImage
    let elapsed: Double
}

// No edits to the current document until the user accepts the exact preview.
final class ModelImport: ObservableObject, Identifiable {
    let url: URL
    static let formats = ["3ds":"3D Studio","obj":"Wavefront OBJ","gltf":"glTF","glb":"Binary glTF",
                          "ply":"Stanford PLY","stl":"STL","vdb":"OpenVDB"]
    static let bridgeFormats = ["blend":"Blender","fbx":"FBX","abc":"Alembic","usd":"USD","usda":"USD ASCII","usdc":"USD Crate","usdz":"USDZ"]
    static let extensions = (Array(formats.keys) + bridgeFormats.keys).sorted()
    let external: Bool
    var nativePolygon: Bool { !external && ["ply","stl"].contains(url.pathExtension.lowercased()) }
    var dimensions: [Double]? {
        guard let converted, error == nil, !busy,
              let bounds = converted.report["bounds"] as? [[Double]], bounds.count == 2,
              bounds.allSatisfy({ $0.count == 3 }) else { return nil }
        return zip(bounds[1],bounds[0]).map { $0 - $1 }
    }
    var nativeOBJ: Bool { !external && url.pathExtension.lowercased() == "obj" }
    var nativeVDB: Bool { !external && url.pathExtension.lowercased() == "vdb" }
    var nativeABC: Bool { !external && url.pathExtension.lowercased() == "abc" }
    @Published private(set) var seconds: Double?
    func sample(_ time: Double) {
        guard nativeABC, time.isFinite, !busy else { return }
        seconds = time
        refresh()
    }
    var nativeFBX: Bool { url.pathExtension.lowercased() == "fbx" }
    @Published private(set) var started = false
    @Published private(set) var camera = 0
    // Only the worker reads or writes this evaluated source. No reopening
    // references when the user switches cameras or chooses clay shading.
    private var frozen: Record?
    private let ticket = MRJob()
    let registry: [String:[AnyHashable:Any]]
    var format: String {
        let ext = url.pathExtension.lowercased()
        return Self.formats[ext] ?? Self.bridgeFormats[ext] ?? "Model"
    }
    @Published private(set) var settings: [String:String]
    @Published private(set) var links: [NSNumber:String] = [:]
    @Published private(set) var converted: ModelConversion?
    @Published private(set) var busy = false
    @Published private(set) var error: String?
    var presented: (() -> Void)?
    private let queue = DispatchQueue(label:"Mote.Import",qos:.userInitiated)
    private let engine = MREngine()
    private var generation = 0
    private var work: DispatchWorkItem?
    private var conversionTime: TimeInterval?
    init(url: URL, external:Bool = false) {
        self.url = url
        self.external = external
        let fields = external ? MREngine.sceneOptions() : MREngine.importOptions(file:url.path)
        registry = fields
        settings = fields.compactMapValues { $0["default"] as? String }
        if (!external && !nativeVDB) || nativeFBX { start() }
    }
    func start() {
        started = true
        refresh()
    }
    func cancel() {
        generation += 1
        ticket.cancel()
        work?.cancel()
    }
    func selectCamera(_ index:Int) {
        if nativeFBX { settings["enclosure"] = "keep" }
        settings["view"] = index == 0 && external ? "fit" : "camera"
        camera = max(0,index)
        refresh()
    }

    @Published var volumeTab = 0
    @Published private(set) var frames:[URL] = []
    @Published private(set) var numbers:[String:Double] = [:]
    func addFrames() {
        let panel = NSOpenPanel()
        panel.directoryURL = url.deletingLastPathComponent()
        panel.allowedContentTypes = [.init(filenameExtension:"vdb")!]
        panel.allowsMultipleSelection = true
        panel.prompt = "Add frames"
        if panel.runModal() == .OK {
            selectFrames(frames + panel.urls.sorted { $0.lastPathComponent.localizedStandardCompare($1.lastPathComponent) == .orderedAscending })
        }
    }
    func selectFrames(_ files:[URL]) {
        guard files.count <= 15 else {
            error = "Select at most 15 additional frames."
            return
        }
        frames = files
        numbers["duration"] = nil
        if files.isEmpty {
            numbers["frame_step"] = nil
            settings["interpolation"] = "linear"
            if settings["velocity_grid"] == nil { clearTiming() }
        }
        if started { refresh() }
    }
    private func clearTiming() {
        numbers["start_frame"] = nil
        settings["fps"] = "24"
    }
    func channel(_ key:String,_ name:String?, typed:Bool = false) {
        settings[key] = name
        if settings["temperature_grid"] == nil {
            settings["temperature_mode"] = "kelvin"
            numbers["kelvin_min"] = nil
            numbers["kelvin_max"] = nil
            if settings["flame_grid"] == nil {
                numbers["strength"] = nil
                settings["weighting"] = "density"
            }
        }
        if settings["temperature_grid"] != nil || settings["flame_grid"] == nil {
            numbers["flame_kelvin"] = nil
        }
        if key == "velocity_grid" && name == nil {
            settings["velocity_units"] = "world"
            settings["velocity_layout"] = "auto"
            numbers["velocity_scale"] = nil
            numbers["duration"] = nil
            if frames.isEmpty { clearTiming() }
        }
        if started && !typed { refresh() }
    }
    func volumeValue(_ key:String,_ value:Double) {
        numbers[key] = value
        if started { refresh() }
    }
    func set(_ key: String,_ value:String) {
        if key == "temperature_mode" && value == "kelvin" {
            numbers["kelvin_min"] = nil
            numbers["kelvin_max"] = nil
        }
        if key == "view" { camera = 0 }
        if key == "mode" && value == "pose" { settings["fps"] = "24" }
        settings[key] = value
        if started { refresh() }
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
        settings = registry.compactMapValues { $0["default"] as? String }
        links = [:]; camera = 0; seconds = nil
        frames = []; numbers = [:]; volumeTab = 0
        refresh()
    }
    private func refresh() {
        generation += 1
        work?.cancel()
        let token = generation, params = settings, selected = camera, time = seconds
        let paths = frames.map(\.path), values = numbers
        // Keep replacements when switching modes, but only send active slots.
        let files = links.filter { key,_ in
            params["textures"] == "relative" && (key.intValue < 4096 || params["shading"] == "openpbr")
        }
        busy = true; error = nil
        let pending = DispatchWorkItem { [weak self] in
            guard let self else { return }
            let start = ProcessInfo.processInfo.systemUptime
            do {
                let output: Record
                if self.external {
                    if self.frozen == nil { self.frozen = try MREngine.sceneSource(self.url.path,job:self.ticket) }
                    var options:Record = params
                    options["camera"] = selected
                    output = try MREngine.sceneVariant(self.frozen!,settings:options)
                } else {
                    var options:Record = params
                    if selected != 0 { options["camera"] = selected }
                    if let time { options["seconds"] = time }
                    for (key,value) in values { options[key] = value }
                    output = try MREngine.convertModel(self.url.path,settings:options,links:files,frames:paths,job:self.ticket)
                }
                guard let scene = output["snapshot"] as? Record, let report = output["report"] as? Record else {
                    throw AppError("The model could not be converted.")
                }
                // Subsequent variants reuse the same frozen conversion.
                let elapsed = self.conversionTime ?? (ProcessInfo.processInfo.systemUptime - start)
                if self.external { self.conversionTime = elapsed }
                var settings = Shot.defaults
                let aspect = Double(scene["width"] as? Int ?? 960) / Double(scene["height"] as? Int ?? 600)
                settings["width"] = max(1,Int(min(480,300*aspect).rounded()))
                settings["height"] = max(1,Int(min(300,480/aspect).rounded()))
                let session = try MRViewport(scene:scene,settings:settings)
                let image = try self.engine.preview(session,pose:session.initial,samples:self.nativeVDB ? 128 : 32)
                DispatchQueue.main.async {
                    guard self.generation == token else { return }
                    self.converted = ModelConversion(scene:scene,report:report,image:image,elapsed:elapsed)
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
    @ObservedObject var session: ModelImport
    @ObservedObject var model: Workspace
    var report: Record { session.converted?.report ?? [:] }
    var body: some View {
        VStack(spacing:0) {
            HStack(spacing:11) {
                Image(systemName:"shippingbox").font(.system(size:19)).foregroundStyle(Theme.accent)
                VStack(alignment:.leading,spacing:2) {
                    Text("Import "+session.format).font(.system(size:15,weight:.semibold))
                    Text(session.url.lastPathComponent).foregroundStyle(Theme.muted).lineLimit(1)
                }
                Spacer()
                if session.busy { ProgressView().controlSize(.small) }
                else if let value = session.converted {
                    Label("Import time  " + TimingReport.importTime(value.elapsed),systemImage:"timer")
                        .font(Theme.body).monospacedDigit().foregroundStyle(Theme.accent)
                        .padding(.horizontal,10).padding(.vertical,6)
                        .background(Theme.accent.opacity(0.12),in:RoundedRectangle(cornerRadius:7))
                        .fixedSize().help("Conversion only. After rendering, click the timer to see this time again.")
                }
            }.padding(.horizontal,22).frame(height:64).background(Theme.bar)
            Rule()
            HStack(alignment:.top,spacing:0) {
                VStack(alignment:.leading,spacing:12) {
                    ZStack {
                        Theme.canvas
                        if !session.started {
                            VStack(spacing:12) {
                                Image(systemName:"cube.transparent").font(.system(size:38,weight:.light))
                                Text(session.nativeVDB ? "Preview a volume" : "Preview a static scene").font(.headline)
                                Text(session.nativeVDB ? "Load a scalar grid as fog with studio lighting." : "Load the scene, then choose a camera and lighting.")
                                    .font(.callout).foregroundStyle(Theme.subtle)
                            }.foregroundStyle(.white).padding(16)
                        } else if let image = session.converted?.image {
                            StillFrame(image:image,presented:session.presented)
                                .aspectRatio(CGFloat(image.width)/CGFloat(image.height),contentMode:.fit)
                                .opacity(session.busy || session.error != nil ? 0.45 : 1)
                        }
                        if session.busy { ProgressView().controlSize(.small) }
                        else if session.error != nil {
                            Image(systemName:"exclamationmark.triangle").font(.largeTitle).foregroundStyle(Theme.gold)
                        }
                    }.frame(width:416,height:260).clipShape(RoundedRectangle(cornerRadius:9))
                    if !session.started {
                        Label("Only open files from sources you trust.",systemImage:"lock.shield")
                            .font(Theme.label).foregroundStyle(Theme.subtle)
                    } else {
                        if session.nativeVDB {
                            volumeStats
                        } else {
                        HStack {
                            let meshes = report["meshes"] as? Int ?? 0
                            let triangles = (report["visible_triangles"] ?? report["instanced_triangles"] ?? report["triangles"]) as? Int ?? 0
                            let materials = (report["materials"] as? [String])?.count ?? 0
                            if let strands = report["strands"] as? Int, strands > 0 {
                                Label(strands == 1 ? "1 strand" : "\(strands.formatted()) strands",systemImage:"scribble.variable")
                            } else {
                                Label(meshes == 1 ? "1 mesh" : "\(meshes) meshes",systemImage:"cube")
                            }
                            Spacer()
                            if triangles == 0, let segments = report["segments"] as? Int, segments > 0 {
                                Text(segments == 1 ? "1 segment" : "\(segments.formatted()) segments")
                            } else {
                                Text(triangles == 1 ? "1 triangle" : "\(triangles) triangles")
                            }
                            Spacer()
                            Text(materials == 1 ? "1 material" : "\(materials) materials")
                        }.font(Theme.label).foregroundStyle(Theme.subtle)
                        }
                        if let size = session.dimensions {
                            HStack(spacing:8) {
                                dimension("Width",axis:"X",metres:size[0])
                                dimension("Height",axis:"Y",metres:size[1])
                                dimension("Depth",axis:"Z",metres:size[2])
                            }
                        }
                        Rule()
                        ScrollView {
                            VStack(alignment:.leading,spacing:7) {
                                if let error = session.error {
                                    Text(error).foregroundStyle(Theme.gold)
                                } else {
                                    if let scale = report["master_scale"] as? Double {
                                        Text(String(format:"File scale  %.4g",scale)).foregroundStyle(Theme.subtle)
                                    }
                                    ForEach(report["warnings"] as? [String] ?? [],id:\.self) { warning in
                                        Text(warning).foregroundStyle(Theme.subtle)
                                    }
                                    if let skipped = report["skipped"] as? Record {
                                        ForEach(["chunks","statements","extensions"],id:\.self) { key in
                                            if let items = skipped[key] as? [String], !items.isEmpty {
                                                Text("Skipped "+key+"  "+items.joined(separator:", ")).foregroundStyle(Theme.muted)
                                            }
                                        }
                                    }
                                }
                            }.font(.system(size:12)).frame(maxWidth:.infinity,alignment:.leading).textSelection(.enabled)
                        }
                    }
                    Spacer(minLength:0)
                }.padding(19)
                VerticalRule()
                VStack(alignment:.leading,spacing:session.nativeABC ? 10 : 14) {
                    if session.nativeVDB {
                        volumeOptions
                    } else if session.nativePolygon {
                        polygonOptions
                    } else if session.nativeABC {
                        alembicOptions
                    } else if session.external {
                        externalOptions
                    } else {
                        if session.nativeOBJ {
                            Label("Native OBJ",systemImage:"cube").font(.headline)
                        } else {
                            Text("Scene settings").font(.headline)
                        }
                        choice("units","Units",["Metres","Centimetres","Millimetres","Inches","Feet"])
                        if session.registry["scale_mode"] != nil {
                            choice("scale_mode","File scale",["Multiply","Divide","Ignore"])
                            choice("up_axis","Up axis",["Z up","Y up"])
                            choice("coordinates","Vertices",["World space","Local space"])
                        } else {
                            choice("up_axis","Up axis",["Y up","Z up"])
                        }
                        if session.registry["normals"] != nil {
                            choice("normals","Normals",["As authored","Smooth","Flat"])
                            choice("colour_space","MTL colour",["Linear","sRGB"])
                        }
                        if let modes = session.registry["shading"]?["enum"] as? [String] {
                            choice("shading","Shading",modes.map { $0 == "openpbr" ? "OpenPBR" : $0.capitalized })
                            choice("view","Camera",["Perspective","Front","Top","From scene"])
                            if session.settings["view"] == "camera", let views = report["cameras"] as? [Record], !views.isEmpty {
                                sourceCamera(views)
                            }
                            choice("uv_transform","UV transform",["Source","Identity"])
                        } else {
                            choice("view","Camera",["Perspective","Front","Top"])
                        }
                        Rule()
                        choice("textures","Textures",[session.format == "3D Studio" ? "Relative PNGs" : "Resolve maps","Ignore"])
                        ScrollView {
                            VStack(alignment:.leading,spacing:10) {
                                let maps = report["maps"] as? [Record] ?? []
                                if maps.isEmpty { Text("No image maps").foregroundStyle(Theme.muted) }
                                ForEach(maps.indices,id:\.self) { i in
                                    let asset = maps[i]
                                    let key = (asset["key"] ?? asset["material"]) as? Int ?? 0
                                    let replacement = session.links[NSNumber(value:key)]
                                    let status = asset["status"] as? String ?? ""
                                    HStack(spacing:6) {
                                        Circle().fill(asset["index"] == nil ? Theme.gold : Theme.green).frame(width:6,height:6)
                                        VStack(alignment:.leading,spacing:3) {
                                            Text(replacement.map { URL(fileURLWithPath:$0).lastPathComponent } ??
                                                 (asset["reference"] as? String ?? "Map")).lineLimit(1).truncationMode(.middle)
                                            Text((key >= 4096 ? "Metal / rough · " : "")+status.capitalized).foregroundStyle(Theme.muted).font(.caption)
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
                        if session.nativeOBJ {
                            Button("Use Blender instead…") {
                                session.cancel()
                                model.importer = ModelImport(url:session.url,external:true)
                            }
                        }
                    }
                }.frame(width:248).padding(19)
            }.frame(height:497)
            Rule()
            HStack(spacing:12) {
                if session.started {
                    Button("Reset") { gridName = "density"; session.reset() }.buttonStyle(.plain).foregroundStyle(Theme.subtle)
                }
                Spacer()
                Button("Cancel") { model.importer = nil }.keyboardShortcut(.cancelAction)
                if session.nativeVDB && (gridName != session.settings["grid"] || session.converted == nil) {
                    Button("Load Preview") { loadGrid() }.disabled(gridName.isEmpty || session.busy).keyboardShortcut(.defaultAction)
                } else if session.started {
                    Button("Import Scene") { model.accept(session) }.keyboardShortcut(.defaultAction)
                        .disabled(session.busy || session.error != nil || session.converted == nil)
                } else {
                    Button("Load Preview") { session.start() }.keyboardShortcut(.defaultAction)
                }
            }.padding(.horizontal,20).frame(height:54).background(Theme.bar)
        }.font(Theme.body).foregroundStyle(Theme.text).background(Theme.base).tint(Theme.accent)
    }
    func dimension(_ title:String, axis:String, metres:Double) -> some View {
        let value = String(format:"%.5g m",metres)
        return VStack(alignment:.leading,spacing:3) {
            HStack(spacing:5) {
                Text(title).foregroundStyle(Theme.subtle)
                Text(axis).foregroundStyle(Theme.accent)
            }.font(Theme.label)
            Text(value).font(Theme.body.monospacedDigit().weight(.medium))
                .lineLimit(1).minimumScaleFactor(0.75)
        }.frame(maxWidth:.infinity,alignment:.leading)
            .padding(.horizontal,11).padding(.vertical,6)
            .background(Theme.field,in:RoundedRectangle(cornerRadius:7))
            .accessibilityElement(children:.ignore)
            .accessibilityLabel(title+", "+axis+" axis").accessibilityValue(value)
            .help(title+" along Mote’s "+axis+" axis, in metres after conversion.")
    }
    @State private var gridName = "density"
    private func loadGrid() {
        session.set("grid",gridName)
        if !session.started { session.start() }
    }
    @ViewBuilder var volumeStats: some View {
        if let src = report["source_resolution"] as? [Int], let dst = report["resolution"] as? [Int] {
            HStack {
                Label(src.map(String.init).joined(separator:" × "),systemImage:"square.stack.3d.up")
                Image(systemName:"arrow.right")
                Text(dst.map(String.init).joined(separator:" × "))
                Spacer()
                Text("\((report["active_voxels"] as? Int ?? 0).formatted()) active")
            }.font(Theme.label).foregroundStyle(Theme.subtle).monospacedDigit()
        }
    }
    private func channel(_ key:String,_ title:String) -> some View {
        let kind = key == "velocity_grid" ? "vector_grids" : "scalar_grids"
        let other = key == "flame_grid" ? "temperature_grid" : "flame_grid"
        let grids = ((report[kind] ?? report["grids"]) as? [String] ?? []).filter {
            $0 != gridName && $0 != session.settings[other]
        }
        let current = session.settings[key]
        return SettingRow(title:title) {
            if session.converted == nil && key != "velocity_grid" {
                TextField("Grid name",text:Binding(get:{ session.settings[key] ?? "" },set:{
                    session.channel(key,$0.isEmpty ? nil : $0,typed:true)
                })).onSubmit { if !session.busy { loadGrid() } }
            } else {
                Menu(current ?? "Off") {
                    Button("Off") { session.channel(key,nil) }
                    ForEach(grids,id:\.self) { name in
                        Button(name) { session.channel(key,name) }
                    }
                }.lineLimit(1).disabled(grids.isEmpty && current == nil)
            }
        }.help(session.registry[key]?["description"] as? String ?? title)
    }
    private func volumeValue(_ key:String,_ title:String) -> some View {
        let spec = session.registry[key]!
        let integer = spec["type"] as? String == "integer"
        let lo = (spec["minimum"] as! NSNumber).doubleValue
        let hi = (spec["maximum"] as! NSNumber).doubleValue
        let value = session.numbers[key] ?? (spec["default"] as! NSNumber).doubleValue
        return SettingRow(title:title) {
            ValueField(title:title,value:value,digits:integer ? 0 : 4,range:lo...hi) {
                session.volumeValue(key,integer ? $0.rounded() : $0)
            }
        }.help(spec["description"] as? String ?? title)
    }
    @ViewBuilder private var volumeTiming: some View {
        let count = session.frames.count+1
        HStack {
            Label(count == 1 ? "Single file" : "\(count) files",systemImage:"square.stack.3d.up")
            Spacer()
            Button("Add frames…") { session.addFrames() }.disabled(count >= 16)
        }
        if count > 1 {
            HStack {
                Menu("File order") {
                    ForEach(Array(([session.url]+session.frames).enumerated()),id:\.offset) { index,file in
                        Text("\(index+1)   "+file.lastPathComponent)
                    }
                }
                Button("Clear") { session.selectFrames([]) }.buttonStyle(.plain).foregroundStyle(Theme.accent)
            }
        }
        Text("The open file comes first. Each selection follows in numeric filename order. Up to 16 files.")
            .font(Theme.label).foregroundStyle(Theme.subtle).fixedSize(horizontal:false,vertical:true)
        Rule()
        if count > 1 || session.settings["velocity_grid"] != nil {
            choice("fps","Frame rate",["24 fps","25 fps","30 fps","48 fps","50 fps","60 fps",
                                       "23.976 fps","29.97 fps","59.94 fps"])
            volumeValue("start_frame","First frame")
            if count > 1 {
                volumeValue("frame_step","Frame spacing")
                choice("interpolation","Between keys",["Linear","Hold"])
            } else {
                volumeValue("duration","Frame count")
            }
        } else {
            Text("Add frames or choose a velocity grid to animate this volume.").foregroundStyle(Theme.subtle)
        }
    }
    private var independent:Bool { session.settings["weighting"] == "independent" }
    @ViewBuilder var volumeOptions: some View {
        HStack {
            Label("OpenVDB",systemImage:"cloud").font(.headline)
            Spacer()
            if session.volumeTab == 1 {
                GuideButton(topic:independent ? "vdb-light" : "vdb-fields")
            } else {
                GuideButton(topic:session.volumeTab == 0 ? "openvdb" : "vdb-motion")
            }
        }
        Picker("Volume settings",selection:$session.volumeTab) {
            Text("Grid").tag(0)
            Text("Fields").tag(1)
            Text("Motion").tag(3)
            Text("Timing").tag(2)
        }.labelsHidden().pickerStyle(.segmented)
        ScrollView {
            VStack(alignment:.leading,spacing:11) {
                switch session.volumeTab {
                case 1:
                    channel("temperature_grid","Temperature")
                    if session.settings["temperature_grid"] != nil {
                        choice("temperature_mode","Input",["Kelvin","Normalized"])
                        if session.settings["temperature_mode"] == "normalized" {
                            volumeValue("kelvin_min","Low K")
                            volumeValue("kelvin_max","High K")
                        }
                    }
                    channel("flame_grid","Flame")
                    if session.settings["temperature_grid"] == nil && session.settings["flame_grid"] != nil {
                        volumeValue("flame_kelvin","Flame K")
                    }
                    if session.settings["temperature_grid"] != nil || session.settings["flame_grid"] != nil {
                        choice("weighting","Weighting",["Density","Independent"])
                        volumeValue("strength","Strength")
                        if let count = report["light_only_cells"] as? Int {
                            Label("\(count.formatted()) light-only cells · first sample",systemImage:"sparkles")
                                .font(Theme.label).foregroundStyle(Theme.accent)
                        }
                    }
                    Rule()
                    Text(session.converted == nil
                        ? "Load Preview to discover fields. For empty smoke, type a temperature or flame grid name and choose Independent first."
                        : "Flame masks the light. Density ties brightness to smoke. Independent keeps light in clear cells too.")
                        .font(Theme.label).foregroundStyle(Theme.subtle).fixedSize(horizontal:false,vertical:true)
                case 3:
                    channel("velocity_grid","Velocity")
                    if session.settings["velocity_grid"] != nil {
                        choice("velocity_layout","Layout",["Auto","Cell centres","Faces"])
                        choice("velocity_units","Units",["World / s","Voxels / s"])
                        volumeValue("velocity_scale","Scale")
                        if let layout = report["velocity_layout"] as? String {
                            let frames = report["frames"] as? [[String:Any]] ?? []
                            let mixed = frames.contains { ($0["velocity_layout"] as? String) != layout }
                            Label(mixed ? "Mixed layouts" : layout == "staggered" ? "Using face averages" : "Using cell centres",systemImage:"arrow.triangle.branch")
                                .font(Theme.label).foregroundStyle(Theme.accent)
                        }
                    }
                    Rule()
                    Text(session.started ? "Auto reads each file’s grid class. Faces averages opposite sides of each cell. Override only if the file is labelled incorrectly." : "Load Preview to discover velocity grids.")
                        .font(Theme.label).foregroundStyle(Theme.subtle).fixedSize(horizontal:false,vertical:true)
                case 2: volumeTiming
                default:
                    Text("Density grid").foregroundStyle(Theme.subtle)
                    HStack {
                        TextField("Grid name",text:$gridName)
                            .textFieldStyle(.roundedBorder).accessibilityLabel("Grid name")
                            .onSubmit { if !gridName.isEmpty && !session.busy { loadGrid() } }
                        if let grids = (report["scalar_grids"] ?? report["grids"]) as? [String], grids.count > 1 {
                            Menu("Grids") {
                                ForEach(grids,id:\.self) { name in
                                    Button(name) { gridName = name; loadGrid() }
                                }
                            }.fixedSize()
                        }
                    }
                    choice("sampling","Sampling",["Fit","Exact"])
                    choice("units","Units",["Metres","Centimetres","Millimetres","Inches","Feet"])
                    choice("up_axis","Up axis",["Y up","Z up"])
                    choice("view","Camera",["Perspective","Front","Top"])
                    Rule()
                    Text("Fit averages axes longer than 64 cells. Choose Exact to keep every cell or stop if the grid is too large.")
                        .font(Theme.body).foregroundStyle(Theme.subtle).fixedSize(horizontal:false,vertical:true)
                }
            }.padding(.horizontal,3).padding(.vertical,4).disabled(session.busy)
        }
    }
    @ViewBuilder var polygonOptions: some View {
        let stl = session.url.pathExtension.lowercased() == "stl"
        Label(stl ? "Native STL" : "Native PLY",systemImage:"cube").font(.headline)
        choice("units","Units",stl ? ["Millimetres","Metres","Centimetres","Inches","Feet"]
                                  : ["Metres","Centimetres","Millimetres","Inches","Feet"])
        choice("up_axis","Up axis",stl ? ["Z up","Y up"] : ["Y up","Z up"])
        choice("normals","Normals",stl ? ["Flat","Smooth"] : ["As authored","Smooth","Flat"])
        choice("view","Camera",["Perspective","Front","Top"])
        Rule()
        Text("Check Height below the preview. Change Units if the size is wrong, or Up axis if the model is on its side.")
            .font(Theme.body).foregroundStyle(Theme.subtle).fixedSize(horizontal:false,vertical:true)
        Spacer(minLength:0)
        Button("Use Blender instead…") { model.importer = ModelImport(url:session.url,external:true) }
            .disabled(session.busy)
    }
    @ViewBuilder var alembicOptions: some View {
        Label("Native Alembic",systemImage:"waveform.path").font(.headline)
        if let lo = report["start"] as? Double, let hi = report["end"] as? Double, hi > lo {
            choice("mode","Import",["Single pose","Full shot"])
            if session.settings["mode"] == "animation" {
                choice("fps","Frame rate",["24 fps","25 fps","30 fps","48 fps","50 fps","60 fps",
                                           "23.976 fps","29.97 fps","59.94 fps"])
            }
            let t = session.seconds ?? lo
            SettingRow(title:"Seconds") {
                ValueField(title:"Cache time",value:t,digits:7,range:lo...hi) { session.sample($0) }
            }.disabled(session.busy)
            HStack(spacing:6) {
                ForEach([lo,(lo+hi)/2,hi],id:\.self) { time in
                    Button { session.sample(time) } label: {
                        Text(time == lo ? "Start" : time == hi ? "End" : "Middle")
                            .frame(maxWidth:.infinity).padding(.vertical,5)
                            .foregroundStyle(t == time ? Theme.accent : Theme.subtle)
                            .background(t == time ? Theme.selected : Theme.field,in:RoundedRectangle(cornerRadius:6))
                    }.buttonStyle(.plain).disabled(session.busy)
                }
            }
            if let clip = session.converted?.scene["animation"] as? Record, let end = clip["end"] as? Int,
               let frame = clip["frame"] as? Double {
                Text(String(format:"Frame %.7g of %d · %.7g s",frame,end,hi-lo))
                    .font(Theme.label.monospacedDigit()).foregroundStyle(Theme.accent)
            } else {
                Text(String(format:"%.7g – %.7g seconds",lo,hi)).font(Theme.label).foregroundStyle(Theme.muted)
            }
        } else if session.converted != nil {
            Text("Single sample").foregroundStyle(Theme.muted)
        }
        Rule()
        choice("units","Units",["Metres","Centimetres","Millimetres","Inches","Feet"])
        choice("up_axis","Up axis",["Y up","Z up"])
        choice("normals","Normals",["As authored","Flat"])
        choice("view","Camera",["Perspective","Front","Top"])
        Spacer(minLength:0)
        Button("Use Blender instead…") { model.importer = ModelImport(url:session.url,external:true) }
            .disabled(session.busy)
    }
    @ViewBuilder var externalOptions: some View {
        Label(session.nativeFBX ? "Native FBX" : "Blender import",systemImage:"arrow.down.doc").font(.headline)
        if !session.started {
            Text("Mote will use a separate copy of Blender to evaluate this file. It can read linked assets. Automatic scripts and online access are disabled.")
            Text("This preview uses mesh faces and simplified materials. Animation, curves and procedural shading won’t carry over.")
                .foregroundStyle(Theme.subtle)
        } else {
            let views = report["views"] as? [Record] ?? []
            let selected = report["selected"] as? Int ?? 0
            if views.indices.contains(selected) {
                Text("Camera").font(Theme.label).foregroundStyle(Theme.muted)
                Menu {
                    ForEach(views.indices,id:\.self) { i in
                        Button { session.selectCamera(i) } label: {
                            let title = views[i]["name"] as? String ?? "Camera"
                            if i == selected { Label(title,systemImage:"checkmark") } else { Text(title) }
                        }
                    }
                } label: {
                    HStack {
                        Image(systemName:"camera").foregroundStyle(Theme.accent)
                        Text(views[selected]["name"] as? String ?? "Camera").lineLimit(1)
                        Spacer()
                        Image(systemName:"chevron.down").font(.caption)
                    }.padding(9).well()
                }.flatMenu().disabled(session.busy)
                Rule()
                if let boxes = report["enclosing_objects"] as? [String], !boxes.isEmpty {
                    choice("enclosure","Camera box",["Keep","Hide"]).help(boxes.joined(separator:", "))
                }
                choice("lighting","Lighting",["Preview","Source","Daylight"])
                if let modes = session.registry["shading"]?["enum"] as? [String] {
                    choice("shading","Materials",modes.map { $0=="openpbr" ? "OpenPBR" : $0.capitalized })
                }
                choice("normals","Normals",["Source","Flat"])
                Rule()
                let original = report["full_resolution_maps"] as? Int ?? 0
                let maps = report["packed_maps"] as? Int ?? 0
                Label("\(maps) maps · \(original) full resolution",systemImage:"photo")
                let cameras = max(0,views.count-1)
                Label(cameras == 1 ? "1 perspective camera" : "\(cameras) perspective cameras",systemImage:"camera")
                let count = (report["source_lights"] as? [Record])?.count ?? 0
                let sky = report["source_environment"] != nil
                Label("\(count) source lights" + (sky ? " + World" : ""),systemImage:"sun.max")
                if let glass = report["glass_parts"] as? Int, glass > 0 {
                    Label("\(glass) glass parts",systemImage:"square.on.square")
                }
                Text(session.settings["lighting"] == "daylight" ? "A sun and sky replace the scene lighting for an outdoor preview." :
                     session.settings["lighting"] == "source" ?
                     "Using supported lights from the scene." : "A soft light illuminates this view. Try Daylight for exteriors.")
                    .font(.callout).foregroundStyle(Theme.subtle)
            } else if session.busy {
                Text("Evaluating the scene and preparing a Metal preview…").foregroundStyle(Theme.subtle)
            }
        }
        Spacer(minLength:0)
    }
    func sourceCamera(_ views:[Record]) -> some View {
        let labels = views.enumerated().map { i,view in
            String(i+1)+" · "+(view["name"] as? String ?? "Camera")
        }
        let selected = min(labels.count-1,max(0,session.camera-1))
        return SettingRow(title:"Source view") {
            Menu {
                ForEach(labels.indices,id:\.self) { i in
                    Button { session.selectCamera(i+1) } label: {
                        if i == selected { Label(labels[i],systemImage:"checkmark") } else { Text(labels[i]) }
                    }
                }
            } label: {
                HStack(spacing:6) {
                    Text(labels[selected]).lineLimit(1).truncationMode(.tail)
                    Image(systemName:"chevron.down").font(.caption)
                }.padding(7).well()
            }.flatMenu().disabled(session.busy)
        }
    }
    func choice(_ key:String,_ title:String,_ labels:[String]) -> some View {
        let spec = session.registry[key]!
        let values = spec["enum"] as! [String]
        let selected = values.firstIndex(of:session.settings[key] ?? "") ?? 0
        return SettingRow(title:title) {
            Choices(label:title,selected:labels[selected],names:labels) { choice in
                if let i = labels.firstIndex(of:choice) { session.set(key,values[i]) }
            }
        }.help(spec["description"] as? String ?? title)
    }
}
