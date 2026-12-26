import SwiftUI
import UniformTypeIdentifiers

struct RenderPreset: Identifiable {
    static let registry = MREngine.presetRegistry()
    let name: String
    let settings: Record
    var id: String { name }
    var url: URL?
    var bytes: Data?
    var document: Record { ["version":1,"name":name,"settings":settings] }
    var size: String {
        guard let w = settings["width"], let h = settings["height"] else { return "Scene size" }
        return "\(w) × \(h)"
    }
    var symbol: String {
        if url != nil { return "bookmark" }
        return ["Draft":"bolt","Balanced":"circle.lefthalf.filled","Adaptive":"waveform.path.ecg","Final":"sparkles"][name] ?? "slider.horizontal.3"
    }
    init(_ document:Record) throws {
        let valid = try MREngine.validatedPreset(document)
        name = valid["name"] as! String
        settings = valid["settings"] as! Record
    }
    init(_ name:String,shot:Shot,fixedSize:Bool) throws {
        try self.init(["version":1,"name":name,"settings":fixedSize ? shot.settings : shot.options])
    }
    init(file:URL) throws {
        let values = try file.resourceValues(forKeys:[.isRegularFileKey,.isSymbolicLinkKey,.fileSizeKey])
        guard values.isRegularFile == true, values.isSymbolicLink != true,
              let count = values.fileSize, count <= Self.registry["max_bytes"] as! Int else {
            throw AppError("Choose a local preset file up to 16 KiB.")
        }
        let data = try Data(contentsOf:file)
        guard data.count == count, let doc = try JSONSerialization.jsonObject(with:data) as? Record else {
            throw AppError("Invalid preset file.")
        }
        try self.init(doc)
        url = file
        bytes = data
    }
    func encoded() throws -> Data { try JSONSerialization.data(withJSONObject:document,options:.sortedKeys) }
    func matches(_ shot:Shot) -> Bool {
        NSDictionary(dictionary:settings).isEqual(to:settings["width"] == nil ? shot.options : shot.settings)
    }
}

struct PresetLibrary {
    let folder: URL
    private(set) var saved = [RenderPreset]()
    private(set) var unreadable = [String]()
    static let factory = (RenderPreset.registry["builtins"] as! [Record]).map { try! RenderPreset($0) }
    var items: [RenderPreset] { Self.factory + saved }
    static var location: URL {
        #if MOTE_PRIVATE_UPGRADE
        if privateUpgradeRestart { return Bundle.main.bundleURL.deletingLastPathComponent().appendingPathComponent("Presets") }
        #endif
        if CommandLine.arguments.contains("--app-test"), let work = ProcessInfo.processInfo.environment["MOTE_APP_CHECKS"] {
            return URL(fileURLWithPath:work).appendingPathComponent("Presets")
        }
        return URL.applicationSupportDirectory.appendingPathComponent("Mote/Presets")
    }
    init(folder:URL = Self.location) {
        self.folder = folder
        let fm = FileManager.default
        guard fm.fileExists(atPath:folder.path) else { return }
        do {
            let files = try fm.contentsOfDirectory(at:folder,includingPropertiesForKeys:nil,options:.skipsHiddenFiles)
            for url in files.filter({$0.pathExtension == "motepreset"}).sorted(by:{$0.path < $1.path}) {
                do {
                    let item = try RenderPreset(file:url)
                    guard !items.contains(where:{$0.name == item.name}), saved.count < RenderPreset.registry["max_saved"] as! Int
                    else { throw AppError("Duplicate name or library full.") }
                    saved.append(item)
                } catch { unreadable.append(url.lastPathComponent) }
            }
            saved.sort { $0.name.localizedStandardCompare($1.name) == .orderedAscending }
        } catch { unreadable.append(error.localizedDescription) }
    }
    private func unchanged(_ item:RenderPreset) throws -> URL {
        guard let url = item.url, let data = item.bytes, try RenderPreset(file:url).bytes == data else {
            throw AppError("The preset has changed on disk. Reopen the library.")
        }
        return url
    }
    mutating func save(_ item:RenderPreset,replace:Bool = false) throws {
        let fm = FileManager.default
        try fm.createDirectory(at:folder,withIntermediateDirectories:true)
        let url: URL
        if replace {
            guard let old = saved.first(where:{$0.name == item.name}) else { throw AppError("Choose a saved preset.") }
            url = try unchanged(old)
        } else {
            let current = PresetLibrary(folder:folder)
            guard !current.items.contains(where:{$0.name == item.name}) else { throw AppError("That name is in use.") }
            guard current.saved.count < RenderPreset.registry["max_saved"] as! Int else { throw AppError("Preset library is full.") }
            url = folder.appendingPathComponent(UUID().uuidString+".motepreset")
        }
        try item.encoded().write(to:url,options:.atomic)
        self = PresetLibrary(folder:folder)
    }
    mutating func remove(_ item:RenderPreset) throws {
        guard let old = saved.first(where:{$0.name == item.name}) else { throw AppError("Choose a saved preset.") }
        try FileManager.default.removeItem(at:unchanged(old))
        self = PresetLibrary(folder:folder)
    }
}

extension ResultFrame {
    // Output choices belong to the completed frame, even if a newer shot is pending.
    func writeSet(to url:URL,includeScene:Bool) throws {
        let fm = FileManager.default
        let staging = url.deletingLastPathComponent().appendingPathComponent(".mote-"+UUID().uuidString)
        try fm.createDirectory(at:staging,withIntermediateDirectories:false)
        defer { try? fm.removeItem(at:staging) }
        let preset = try RenderPreset("Render settings",shot:shot,fixedSize:true)
        let format = preset.settings["format"] as! String
        let stem = staging.appendingPathComponent("frame")
        if format != "raw" { try image.encode(at:stem.path) }
        if format != "images" { try image.rgba.write(to:stem.appendingPathExtension("rgba")) }
        try image.writePasses(at:staging.path,format:format)
        try preset.encoded().write(to:staging.appendingPathComponent("render.motepreset"))
        if includeScene {
            try Workspace.write(type:.mote,doc:shot.scene,image:nil,to:staging.appendingPathComponent("scene.mote"))
        }
        try fm.moveItem(at:staging,to:url)
    }
}

extension Workspace {
    var canShowPresets: Bool { source != nil && !loading && !exploring && !presetSheet }
    func showPresets(save:Bool) {
        guard canShowPresets else { return }
        presetLibrary = PresetLibrary(folder:presetLibrary.folder)
        savingPreset = save
        presetSheet = true
    }
}

struct PresetBar: View {
    @ObservedObject var model: Workspace
    var body: some View {
        let library = model.presetLibrary
        let current = library.items.first { $0.matches(model.shot) }
        HStack(spacing:4) {
            Menu {
                ForEach(PresetLibrary.factory) { item in
                    Button { model.applyPreset(item) } label: { Label(item.name,systemImage:item.symbol) }
                }
                if !library.saved.isEmpty {
                    Divider()
                    ForEach(library.saved) { item in Button(item.name) { model.applyPreset(item) } }
                }
                Divider()
                Button("Save Current Settings…") { model.showPresets(save:true) }
                Button("Manage Presets…") { model.showPresets(save:false) }
                Button("Reset Render Settings") { model.applyPreset(nil) }
            } label: {
                HStack(spacing:8) {
                    Image(systemName:"slider.horizontal.3").foregroundStyle(Theme.accent)
                    Text(current?.name ?? "Custom settings").lineLimit(1).font(Theme.label)
                    Spacer(minLength:2)
                    Image(systemName:"chevron.down").font(.system(size:10)).foregroundStyle(Theme.subtle)
                }.padding(.horizontal,10).frame(width:176,height:30).well()
            }.flatMenu().accessibilityLabel("Render preset")
            Tool("plus","Save Render Preset… (⇧⌘P)",size:13) { model.showPresets(save:true) }
            Tool("books.vertical","Manage render presets") { model.showPresets(save:false) }
        }.padding(.vertical,11).disabled(model.loading)
        Rule()
    }
}

struct PresetSheet: View {
    @ObservedObject var model: Workspace
    @State private var selection = ""
    @State private var name = ""
    @State private var fixed = false
    @State private var notice: String?
    @State private var deleting = false
    @FocusState private var typing: Bool
    var library: PresetLibrary { model.presetLibrary }
    var item: RenderPreset { library.items.first { $0.name == selection } ?? PresetLibrary.factory[0] }
    var adding: Bool { model.savingPreset }
    func select(_ label:String) {
        selection = label; model.savingPreset = false; notice = nil
    }
    func attempt(_ work:() throws -> Void) {
        notice = nil
        do { try work() } catch { notice = error.localizedDescription }
    }
    func importFile() {
        let panel = NSOpenPanel()
        panel.allowedContentTypes = [UTType(filenameExtension:"motepreset") ?? .json, .json]
        panel.prompt = "Import"
        guard panel.runModal() == .OK, let url = panel.url else { return }
        attempt {
            let preset = try RenderPreset(file:url)
            try model.presetLibrary.save(preset)
            select(preset.name)
        }
    }
    func exportFile() {
        let panel = NSSavePanel()
        panel.nameFieldStringValue = item.name.replacingOccurrences(of:"/",with:"-")+".motepreset"
        panel.prompt = "Export"
        guard panel.runModal() == .OK, let url = panel.url else { return }
        attempt {
            guard !url.resolvingSymlinksInPath().path.hasPrefix(Bundle.main.bundlePath + "/"),
                  !url.resolvingSymlinksInPath().path.hasPrefix(library.folder.resolvingSymlinksInPath().path + "/")
            else { throw AppError("Choose a location outside Mote and its preset library.") }
            try item.encoded().write(to:url,options:.atomic)
        }
    }
    func saveCurrent() {
        attempt {
            let entry = try RenderPreset(name,shot:model.shot,fixedSize:fixed)
            try model.presetLibrary.save(entry,replace:!selection.isEmpty)
            name = ""; select(entry.name)
        }
    }
    func list(_ title:String,_ entries:[RenderPreset]) -> some View {
        VStack(alignment:.leading,spacing:3) {
            Text(title).font(Theme.section).tracking(0.8).foregroundStyle(Theme.muted)
                .padding(.horizontal,10).padding(.bottom,5)
            ForEach(entries) { entry in
                let on = !adding && item.name == entry.name
                Button { select(entry.name) } label: {
                    HStack(spacing:10) {
                        Image(systemName:entry.symbol).frame(width:17).foregroundStyle(on ? Theme.accent : Theme.muted)
                        Text(entry.name).font(Theme.label).lineLimit(1)
                        Spacer(minLength:0)
                        if entry.matches(model.shot) { Image(systemName:"checkmark").font(.caption) }
                    }.frame(height:33).padding(.horizontal,10)
                        .background(on ? Theme.selected : Color.clear,in:RoundedRectangle(cornerRadius:6))
                        .foregroundStyle(on ? Theme.accent : Theme.subtle).contentShape(Rectangle())
                }.buttonStyle(.plain)
            }
        }
    }
    func row(_ title:String,_ value:String) -> some View {
        HStack {
            Text(title).foregroundStyle(Theme.muted)
            Spacer()
            Text(value).font(Theme.label.monospacedDigit())
        }
    }
    func summary(_ values: Record) -> some View {
        let noise = values["noise_permille"] as! Int
        let budget = values["spp"] as! Int
        return VStack(spacing:8) {
            let stable = values["hit_order"] as? String == "stable"
            row("Engine",values["backend"] as? String == "metal" ? (stable ? "Metal GPU  ·  Stable" : "Metal GPU  ·  Fast") : "CPU")
            row(noise > 0 ? "Sample budget" : "Samples","\(budget) spp")
            row("Sampler",(values["sampler"] as! String).capitalized)
            row("Seed","\(values["seed"]!)  ·  "+(values["seed_mode"] as? String == "per_frame" ? "Per frame" : "Locked"))
            let radius = values["filter_radius"] as? Int ?? 0
            let support = radius == 0 ? "Auto" : String(format:"%.3g px",Double(radius)/1000)
            row("Pixel filter",(values["filter"] as? String ?? "box").capitalized+"  ·  "+support)
            row("Adaptive",noise == 0 ? "Off" : "\(noise)‰  ·  Min \(values["min_spp"]!)  ·  Pilot \(values["pilot_spp"]!)")
            Rule()
            row("Light paths","Depth \(values["depth"]!)  ·  Roulette \(values["roulette"]!)")
            row("Light sampling",(values["light_sampling"] as! String).capitalized)
            row("Passes",(values["aovs"] as! String).capitalized)
            row("Render set",(values["format"] as! String).capitalized)
        }.padding(15).background(Theme.field,in:RoundedRectangle(cornerRadius:9))
    }
    var body: some View {
        VStack(spacing:0) {
            HStack(spacing:10) {
                Image(systemName:"slider.horizontal.3").foregroundStyle(Theme.accent)
                Text("Render Presets").font(.system(size:15,weight:.semibold))
                Spacer()
                Button { importFile() } label: { Label("Import…",systemImage:"square.and.arrow.down") }
                Button {
                    selection = ""; name = ""; fixed = false; model.savingPreset = true; notice = nil; typing = true
                } label: { Label("Save Current…",systemImage:"plus") }
            }.padding(.horizontal,19).frame(height:55).background(Theme.bar)
            Rule()
            HStack(spacing:0) {
                ScrollView {
                    VStack(alignment:.leading,spacing:22) {
                        list("BUILT-IN",PresetLibrary.factory)
                        if !library.saved.isEmpty { list("MY PRESETS",library.saved) }
                        if !library.unreadable.isEmpty {
                            Text("\(library.unreadable.count) files skipped").foregroundStyle(Theme.gold)
                                .help(library.unreadable.joined(separator:"\n"))
                        }
                    }.padding(12).padding(.top,6)
                }.frame(width:211)
                VerticalRule()
                VStack(alignment:.leading,spacing:14) {
                    if adding {
                        TextField("Preset name",text:$name).textFieldStyle(.plain).focused($typing)
                            .font(.system(size:15,weight:.semibold)).padding(9).well()
                            .disabled(!selection.isEmpty)
                        Toggle("Include resolution  ·  \(model.shot.width) × \(model.shot.height)",isOn:$fixed)
                            .controlSize(.small)
                        summary(model.shot.options)
                    } else {
                        HStack {
                            VStack(alignment:.leading,spacing:5) {
                                Text(item.name).font(.system(size:19,weight:.semibold)).lineLimit(1)
                                Label(item.size,systemImage:"aspectratio").font(Theme.label).foregroundStyle(Theme.muted)
                            }
                            Spacer()
                            if item.url != nil {
                                Tool("arrow.triangle.2.circlepath","Replace with current settings") {
                                    selection = item.name; name = item.name; fixed = item.settings["width"] != nil
                                    model.savingPreset = true; notice = nil
                                }
                                Tool("trash","Delete preset") { deleting = true }
                            }
                            Tool("square.and.arrow.up","Export preset") { exportFile() }
                        }
                        summary(item.settings)
                    }
                    if let notice { Text(notice).foregroundStyle(Theme.gold).font(Theme.label).lineLimit(2) }
                    else {
                        Text(adding ? "Saves render settings on this Mac. Save the scene separately for its camera, lights and materials." :
                            "Applying a preset is one undoable edit. The camera and materials stay unchanged.")
                            .foregroundStyle(Theme.muted).font(.system(size:12)).fixedSize(horizontal:false,vertical:true)
                    }
                    Spacer(minLength:0)
                }.padding(20).frame(width:395)
            }.frame(height:420)
            Rule()
            HStack {
                if !adding {
                    Button("Reset Render Settings") { model.applyPreset(nil); model.presetSheet = false }
                        .buttonStyle(.plain).foregroundStyle(Theme.subtle)
                }
                Spacer()
                Button(adding ? "Back" : "Cancel") {
                    if adding { select(selection) } else { model.presetSheet = false }
                }.keyboardShortcut(.cancelAction)
                if adding {
                    Button(selection.isEmpty ? "Save Preset" : "Replace Preset") { saveCurrent() }
                        .disabled(name.isEmpty).keyboardShortcut(.defaultAction)
                } else {
                    Button("Apply Preset") { model.applyPreset(item); model.presetSheet = false }
                        .keyboardShortcut(.defaultAction)
                }
            }.padding(.horizontal,19).frame(height:54).background(Theme.bar)
        }.font(Theme.body).foregroundStyle(Theme.text).background(Theme.base).tint(Theme.accent)
            .onAppear {
                if adding { typing = true }
                else { selection = library.items.first { $0.matches(model.shot) }?.name ?? "Balanced" }
            }
            .alert("Delete “\(item.name)”?",isPresented:$deleting) {
                Button("Cancel",role:.cancel) { }
                Button("Delete",role:.destructive) { attempt { try model.presetLibrary.remove(item); select("Balanced") } }
            }
    }
}
