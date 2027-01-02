import SwiftUI
import UniformTypeIdentifiers
import Metal

typealias Record = [String:Any]

enum Selection: Hashable {
    case camera, fog, light(Int), object(Int), material(Int), particle(Int)
}

enum Panel: String, CaseIterable {
    case render = "Render", camera = "Camera", selection = "Selection"
}

enum Pass: Int, CaseIterable, Identifiable {
    case beauty, normals, depth, objects, materials
    var id: Int { rawValue }
    var title: String { ["Beauty","Normals","Depth","Object ID","Material ID"][rawValue] }
}

struct Shot {
    var scene: Record
    var revision = 0
    var renderRevision = 0
    var options: Record
    var settings: Record {
        var settings = options
        settings["width"] = scene["width"]
        settings["height"] = scene["height"]
        return settings
    }
    var width: Int { scene["width"] as? Int ?? 0 }
    var height: Int { scene["height"] as? Int ?? 0 }
    var animation: Record? { scene["animation"] as? Record }
    var particles: Record? { animation?["points"] as? Record }
    var time: Double { ((animation?["frame"] ?? animation?["start"]) as? NSNumber)?.doubleValue ?? 0 }
    var camera: Record { scene["camera"] as? Record ?? [:] }
    var materials: [Record] { scene["materials"] as? [Record] ?? [] }
    var instances: [Record] { scene["instances"] as? [Record] ?? [] }
    var lights: [Record] {
        if let single = scene["light"] as? Record { return [single] }
        return scene["lights"] as? [Record] ?? []
    }
    var backend: String { options["backend"] as? String ?? "metal" }
    var spp: Int { options["spp"] as? Int ?? 32 }
    var adaptive: Bool { (options["noise_permille"] as? Int ?? 0) != 0 }
    static let registry = MREngine.options()
    static var defaults: Record {
        var defaults = registry.compactMapValues { $0["default"] }
        defaults["aovs"] = "geometry"
        defaults["format"] = "all"
        return defaults
    }
    var geometryCounts: (triangles:Int, segments:Int, ends:[Int:[Int]]) {
        let meshes = scene["meshes"] as? [Record] ?? []
        // Compute segment ranges off the main thread once per shared group.
        var ends = [Int:[Int]]()
        let counts = meshes.enumerated().map { index, mesh in
            let indices = (mesh["indices"] as? NSArray)?.count ?? (mesh["indices"] as? Record)?["count"] as? Int ?? 0
            let group = mesh["strands"] as? Record
            var segments = 0
            if let lengths = group?["counts"] as? [Int] {
                ends[index] = lengths.map { count in
                    segments += count-1
                    return segments
                }
            }
            return (indices / 3,segments)
        }
        var triangles = 0, segments = 0
        func add(_ count:(Int,Int)) {
            triangles += count.0
            segments += count.1
        }
        for instance in instances { add(counts[instance["mesh"] as! Int]) }
        if let particles, let indices = particles["indices"] as? [Int],
           let prototypes = particles["prototypes"] as? [Record] {
            let sizes = prototypes.map { counts[$0["mesh"] as! Int] }
            for i in indices { add(sizes[i]) }
        }
        return (triangles,segments,ends)
    }
}

struct ResultFrame {
    let image: MRImage
    let shot: Shot
    let elapsed: Double
    let firstPreview: Double?
    let importSeconds: Double?
}

enum Output: String {
    case png, exr, rgba, mote
    var label: String {
        switch self {
        case .png: return "PNG image"
        case .exr: return "OpenEXR image"
        case .rgba: return "Linear RGBA32F"
        case .mote: return "Mote scene"
        }
    }
}

struct AppError: LocalizedError {
    let message: String
    init(_ message: String) { self.message = message }
    var errorDescription: String? { message }
}

// The model is owned by the main thread. Workers only receive immutable values.
final class Workspace: ObservableObject {
    static let opening = "Sunbreak"
    static let gallery = [opening,"Alpenglow","Drift"]
    static let studies = ["Atelier","Inlay","Jade","Orbit","Studio","Motion","Particles","Plume","Tresses","Tidepool","Stillwater","Sounding","Breeze","Solstice","Atmosphere","Ember","Aurora"]
    static let examples = gallery + studies
    static let sceneExtensions = ["mote"] + ModelImport.extensions
    static let resources = Bundle.main.resourceURL!
    static let usd = Bundle.main.executableURL!.deletingLastPathComponent().appendingPathComponent("mote-render-usd")
    static var hasUSD: Bool { FileManager.default.isExecutableFile(atPath: usd.path) }
    static func example(_ name: String, ext: String = "mote") -> URL {
        resources.appendingPathComponent("Examples/\(name).\(ext)")
    }
    let deviceName = MTLCreateSystemDefaultDevice()?.name ?? "Metal unavailable"
    var presented: ((Int,UInt32) -> Void)?
    let testing = CommandLine.arguments.contains("--app-test") &&
        ProcessInfo.processInfo.environment["MOTE_APP_CHECKS"] != nil
    private let queue = DispatchQueue(label:"Mote.Render",qos:.userInitiated)
    private let engine = MREngine()
    private var generation = 0
    private var job: MRJob?
    private var pending: DispatchWorkItem?
    var testSlider: CGRect = .zero
    private var scrubSession: MRScrub?
    var scrubbing: Bool { scrubSession != nil }
    // Display only. A scrub preview must never become an exportable film.
    @Published private(set) var scrubImage: MRImage?
    private let surfaceQueue = DispatchQueue(label:"Mote.Surface",qos:.userInitiated)
    private var surfaceCheck: DispatchWorkItem?
    private var surfaceGeneration = 0
    private var renderAfterSurface = false
    @Published private(set) var checkingFog = false
    @Published var selectedDensityKey:Double?
    private var renderAfterFog = false
    @Published private(set) var surfaceDraft: [Int:Record]?
    enum SceneEdit: Equatable {
        case change, applyHair(Int), batch(BatchEdit)
        var metadata:Bool {
            if case .batch(let edit) = self { return edit.isMetadata }
            return false
        }
        var name:String {
            if case .applyHair = self { return "Apply Hair" }
            if case .batch(let edit) = self { return edit.rawValue }
            return "Scene Edit"
        }
    }
    private typealias HistoryStep = (shot:Shot, action:SceneEdit)
    private var undoStack: [HistoryStep] = []
    private var redoStack: [HistoryStep] = []
    private var original: Shot?
    private var savedRevision = 0
    private var revision = 0
    @Published private(set) var source: URL?
    @Published var dropURL: URL?
    @Published private(set) var shot = Shot(scene:[:],options:Shot.defaults)
    @Published private(set) var triangleCount = 0
    @Published private(set) var segmentCount = 0
    @Published var stageExport: SceneExport?
    @Published var movieDelivery:MovieDelivery?
    func chooseMovie() {
        guard !saving && !loading && movieDelivery == nil else { return }
        movieDelivery=MovieDelivery(shot:shot,title:title)
    }
    @Published var sequenceDelivery:SequenceDelivery?
    func chooseSequence() {
        guard !saving && !loading && sequenceDelivery == nil else { return }
        sequenceDelivery=SequenceDelivery(shot:shot,title:title)
    }
    let frameQueue = FrameQueue()
    @Published var showingRange = false {
        willSet { if newValue && !showingRange { frameQueue.prepare(shot) } }
    }
    var canRenderRange: Bool { shot.animation != nil && canExportScene && !rendering && !scrubbing }
    var canExportUSD: Bool { Self.hasUSD && canExportScene }
    var canExportScene: Bool {
        source != nil && !saving && !loading && !checkingFog && surfaceDraft == nil &&
        !exploring && stageExport == nil && importer == nil && finishing == nil
    }
    func exportUSD() {
        guard canExportUSD else { return }
        exportScene(.usd)
    }
    func exportScene(_ family:SceneExport.Family) {
        guard canExportScene && (family != .usd || Self.hasUSD) else { return }
        let session = SceneExport(shot,title:title,kind:family)
        stageExport = session
        session.run(in:self)
    }
    func setExportBusy(_ busy:Bool) { saving = busy }
    @Published var finishing: FinishSession?
    var canFinish: Bool { completed != nil && !saving && !loading && !rendering && finishing == nil }
    func finishRender() {
        guard canFinish, let image = completed?.image else { return }
        let session = FinishSession(image,title:title)
        finishing = session
        session.update()
    }
    @Published var region = RegionSession()
    @Published var quality = CommandLine.arguments.contains("--app-test") ? RegionQuality() : RegionQuality.load()
    @Published private(set) var completed: ResultFrame?
    @Published private(set) var previous: ResultFrame?
    @Published private(set) var preview: MRImage?
    let activity = ActivityLog()
    @Published private(set) var phase = "Opening scene" {
        didSet { if oldValue != phase { activity.record(phase) } }
    }
    @Published var organiser:OrganiserRequest?
    @Published var supportSheet = false
    @Published var compact = false
    @Published var preferOutline = false
    var leftVisible:Bool { showLeft && (!compact || !showRight || preferOutline) }
    var rightVisible:Bool { showRight && (!compact || !showLeft || !preferOutline) }
    func toggleLeft() { showLeft = !leftVisible }
    func toggleRight() { showRight = !rightVisible }
    @Published var findRequest = 0
    @Published var sceneOrder = SceneOrder.original
    @Published var outlineVersion = 0
    private var cachedEntries:[SceneEntry]?
    var originalInstances:[Record] { original?.instances ?? [] }
    func refreshOutline() {
        cachedEntries = nil
        outlineVersion += 1
    }
    var sceneEntries:[SceneEntry] {
        if let cachedEntries { return cachedEntries }
        let demo = exampleName, instances = shot.instances, lights = shot.lights, materials = shot.materials
        let meshes = shot.scene["meshes"] as? [Record] ?? []
        var rows = [SceneEntry]()
        rows.reserveCapacity(instances.count + lights.count + materials.count)
        for (i,item) in instances.enumerated() {
            let mesh = meshes[item["mesh"] as! Int]
            let shape = mesh["vessel"] != nil ? "Vessel" : mesh["strands"] != nil ? "Strands" : (mesh["primitive"] as? String)?.capitalized ?? "Mesh"
            rows.append(SceneEntry(kind:.object,index:i,name:objectTitle(i,item,demo),
                group:item["group"] as? String ?? "",detail:shape,visible:item["mask"] as? Int != 0))
        }
        for (i,item) in lights.enumerated() {
            rows.append(SceneEntry(kind:.light,index:i,name:lightName(i),group:item["group"] as? String ?? "",
                detail:(item["kind"] as? String ?? "rectangle").capitalized,visible:true))
        }
        for (i,item) in materials.enumerated() {
            let mapped = (item["maps"] as? Record)?["color"] != nil
            let k = item["kind"] as? String ?? ""
            let kind = k == "open_pbr_surface" ? "OpenPBR" : k.capitalized
            rows.append(SceneEntry(kind:.material,index:i,name:materialTitle(i,item,demo,kind),
                group:item["group"] as? String ?? "",detail:mapped ? kind+" map" : kind,visible:true))
        }
        cachedEntries = rows
        return rows
    }
    @Published private(set) var rendering = false
    @Published private(set) var loading = false
    @Published private(set) var saving = false
    @Published private(set) var samples = 0
    @Published private(set) var start = Date()
    @Published private(set) var firstPreview: Double?
    @Published private(set) var modified = false
    @Published var importer: ModelImport? {
        willSet { if newValue !== importer { importer?.cancel() } }
    }
    @Published var presetSheet = false
    @Published var voiceSheet = false
    @Published var jobsSheet = false
    @Published var presetLibrary = PresetLibrary()
    @Published var savingPreset = false
    @Published private(set) var importReport: Record?
    private var importSeconds: Double?
    private(set) var pointOrder: [Int] = []
    struct StrandPick {
        let index, segment:Int
        let id:Int?
        let root:[Double]?
    }
    private var strandEnds = [Int:[Int]]()
    @Published private(set) var strandPick: StrandPick?
    func pick(_ index:Int,primitive:Int = 0) {
        let base = shot.instances.count
        if index > 0 && index <= base {
            select(.object(index-1))
            guard primitive > 0, let mesh = shot.instances[index-1]["mesh"] as? Int,
                  let ends = strandEnds[mesh], let meshes = shot.scene["meshes"] as? NSArray,
                  let group = (meshes[mesh] as? Record)?["strands"] as? Record else { return }
            var lo = 0, hi = ends.count
            while lo < hi {
                let mid = (lo+hi)/2
                if ends[mid] < primitive { lo = mid+1 } else { hi = mid }
            }
            guard lo < ends.count else { return }
            let first = lo == 0 ? 0 : ends[lo-1]
            let id = (group["ids"] as? NSArray)?[lo] as? Int
            let uv = (group["root_uvs"] as? NSArray)?[lo] as? [Double]
            strandPick = StrandPick(index:lo,segment:primitive-first-1,id:id,root:uv)
        } else if index > base, pointOrder.indices.contains(index-base-1) {
            select(.particle(pointOrder[index-base-1]))
        }
    }
    func editPoint(_ index:Int,_ field:String,_ value:Any) {
        guard var clip = shot.animation, var points = shot.particles,
              let values = points[field] as? NSArray, index >= 0 && index < values.count else { return }
        let updated = values.mutableCopy() as! NSMutableArray
        updated[index] = value
        points[field] = updated.copy()
        clip["points"] = points
        edit { $0.scene["animation"] = clip }
    }
    func editPrimitive(_ index:Int,_ shape:String) {
        guard var meshes = shot.scene["meshes"] as? [Record], meshes.indices.contains(index),
              meshes[index]["primitive"] != nil, ["sphere","disc"].contains(shape) else { return }
        meshes[index]["primitive"] = shape
        edit { $0.scene["meshes"] = meshes }
    }
    var hasVessel:Bool {
        (shot.scene["meshes"] as? [Record])?.contains { $0["vessel"] != nil } == true
    }
    func polishedDielectric(_ i:Int) -> Bool {
        let m = shot.materials[i]
        return materialKind(i) == "Dielectric" && (m["alpha"] as? Double ?? 0) == 0 &&
            (m["maps"] as? Record ?? [:]).isEmpty
    }
    func vessel(_ index:Int) -> Record? {
        guard let meshes = shot.scene["meshes"] as? [Record], meshes.indices.contains(index) else { return nil }
        return meshes[index]["vessel"] as? Record
    }
    func editVessel(_ index:Int,_ field:String,_ value:Any) {
        guard var meshes = shot.scene["meshes"] as? [Record], var tank = vessel(index),
              tank[field] != nil else { return }
        tank[field] = value
        guard let size = tank["size"] as? [Double], size.count == 3,
              size.allSatisfy({ (0.001...10000).contains($0) }),
              let wall = tank["wall"] as? Double, let base = tank["base"] as? Double,
              wall >= 0.0001, wall*2 < min(size[0],size[2]), base >= 0.0001, base < size[1],
              let fill = tank["fill"] as? Double, (0.01...0.99).contains(fill) else {
            error = "Leave room for liquid between the walls and above the base."
            return
        }
        meshes[index]["vessel"] = tank
        edit { $0.scene["meshes"] = meshes }
    }
    func editStrandWidth(_ index:Int,_ scale:Double) {
        guard (0.01...10).contains(scale), var meshes = shot.scene["meshes"] as? [Record],
              meshes.indices.contains(index), var group = meshes[index]["strands"] as? Record,
              (group["width_scale"] as? Double ?? 1) != scale else { return }
        group["width_scale"] = scale
        meshes[index]["strands"] = group
        edit { $0.scene["meshes"] = meshes }
    }
    func isGroom(_ i:Int) -> Bool {
        guard shot.instances.indices.contains(i), let mesh = shot.instances[i]["mesh"] as? Int else { return false }
        return strandEnds[mesh] != nil
    }
    func useHair(_ i:Int) {
        guard isGroom(i), let index = shot.instances[i]["material"] as? Int,
              materialKind(index) != "Hair" else { return }
        // Give just this instance a material. Keep any authored root dye.
        var hair:Record = ["kind":"hair","color":[1,1,1]]
        if let maps = shot.materials[index]["maps"] as? Record, let dye = maps["color"] as? Int {
            hair["maps"] = ["color":dye]
        }
        edit(action:.applyHair(i)) { s in
            var surfaces = s.materials, items = s.instances
            items[i]["material"] = surfaces.count
            surfaces.append(hair)
            s.scene["materials"] = surfaces
            s.scene["instances"] = items
        }
    }
    private var objectLabels: [String] = []
    private var materialLabels: [String] = []
    @Published var selection: Selection? { didSet { strandPick = nil } }
    @Published var panel = Panel.render
    @Published var pass = Pass.beauty
    @Published var error: String? { didSet { if error != nil { activity.record("Operation failed") } } }
    @Published var exposure = 0.0
    @Published var zoom = 1.0
    @Published var pixelZoom = 1.0
    @Published var pan = CGSize.zero
    @Published var comparing = false
    @Published var split = 0.5
    @Published var showLeft = true { didSet { if showLeft { preferOutline = true } } }
    @Published var showRight = true { didSet { if showRight { preferOutline = false } } }
    @Published var showExamples = true
    @Published var live = true {
        didSet { if !live { pending?.cancel(); pending = nil } }
    }
    @Published var lastOutput: ExportReceipt?
    var lastExport: URL? { lastOutput?.url }
    @Published var recents = CommandLine.arguments.contains("--app-test") ? [] : NSDocumentController.shared.recentDocumentURLs
    func clearRecentScenes() {
        if !testing { NSDocumentController.shared.clearRecentDocuments(nil) }
        recents = []
    }
    var title: String { source?.deletingPathExtension().lastPathComponent ?? "Mote" }
    var exampleName: String? { Self.examples.contains(title) && source == Self.example(title) ? title : nil }
    // Never label a new pose with the previous film's boundaries.
    private var matchingFilm: MRImage? {
        guard !exploring, let film = completed, film.shot.renderRevision == shot.renderRevision,
              film.shot.options["time"] as? Double == shot.options["time"] as? Double else { return nil }
        return film.image
    }
    var interiors: Record? { matchingFilm?.interiors }
    var mediumStats: Record? { matchingFilm?.mediumStats }
    var fog: Record? { shot.scene["medium"] as? Record }
    var fogMode: String { fog == nil ? "Off" : (fog?["size"] == nil ? "Global" : "Local") }
    var frame: MRImage? {
        if region.active { return region.detail ? regionImage ?? region.context : region.context }
        return viewImage ?? preview ?? scrubImage ?? completed?.image
    }
    @Published private(set) var exploring = false
    @Published private(set) var viewImage: MRImage?
    @Published private(set) var viewPose: MRPose?
    @Published private(set) var viewElapsed = 0.0
    @Published var gesture = ViewGesture.orbit
    weak var documentWindow: NSWindow?
    private(set) var interruption: NSAlert?
    private var viewport: MRViewport?
    var updateCanRestart: Bool {
        !rendering && !loading && !saving && !modified && !renderingView && !exploring &&
        surfaceDraft == nil && importer == nil && finishing == nil && stageExport == nil && !presetSheet && !voiceSheet && !jobsSheet && ShortcutRanges.current == nil && !savingPreset &&
        documentWindow?.attachedSheet == nil && !liveEditPending
    }
    private var liveEditPending: Bool { pending != nil && pending?.isCancelled == false && !rendering }
    private var renderingView = false
    private var requestedView: (MRPose, Int)?
    private var settleView: DispatchWorkItem?
    private var savedPass = Pass.beauty
    private var savedZoom = 1.0
    private var savedPan = CGSize.zero
    private var historyChangedInView = false
    private enum ViewCommit { case apply, render }
    private var pendingViewCommit: ViewCommit?
    // A gesture is one temporary camera change, independent of scene
    // revisions. Keep the exact endpoints, never the films or viewports.
    private struct ViewStep {
        let from, to: MRPose
        let name: String
    }
    private var viewSteps: [ViewStep] = []
    @Published private var viewIndex = 0
    private var viewDrag: (base:MRPose,from:MRPose,name:String)?
    var hasViewHistory: Bool { !viewSteps.isEmpty }
    var canUndoView: Bool { viewIndex > 0 && viewport != nil && !loading }
    var canRedoView: Bool { viewIndex < viewSteps.count && viewport != nil && !loading }
    var viewUndoTitle: String { viewIndex > 0 ? "Undo " + viewSteps[viewIndex-1].name : "Undo" }
    var viewRedoTitle: String { viewIndex < viewSteps.count ? "Redo " + viewSteps[viewIndex].name : "Redo" }
    var undoAction: SceneEdit? { surfaceDraft != nil ? .change : undoStack.last?.action }
    var redoAction: SceneEdit? { surfaceDraft == nil ? redoStack.last?.action : nil }
    var canUndo: Bool { !region.history.isEmpty || (hasViewHistory ? canUndoView : !loading && undoAction != nil) }
    var canRedo: Bool { !region.future.isEmpty || (hasViewHistory ? canRedoView : !loading && redoAction != nil) }
    var undoTitle: String { !region.history.isEmpty ? "Undo Region" : hasViewHistory ? viewUndoTitle : undoAction.map { "Undo " + $0.name } ?? "Undo" }
    var redoTitle: String { !region.future.isEmpty ? "Redo Region" : hasViewHistory ? viewRedoTitle : redoAction.map { "Redo " + $0.name } ?? "Redo" }
    var basis = CGSize(width:1,height:1)
    var canCompare: Bool {
        guard let a = completed?.image, let b = previous?.image else { return false }
        return !region.active && !exploring && !rendering && a.width == b.width && a.height == b.height && pass == .beauty
    }
    var useGeometry: Bool { ["geometry","motion","all"].contains(shot.options["aovs"] as? String ?? "") }
    var isAtelier: Bool { ["Atelier","Jade","Inlay"].contains(exampleName ?? "") }

    func objectName(_ i:Int) -> String { objectTitle(i,shot.instances[i],exampleName) }
    private func objectTitle(_ i:Int,_ item:Record,_ demo:String?) -> String {
        if let label = item["label"] as? String { return label }
        if objectLabels.indices.contains(i) { return objectLabels[i] }
        if ["Atelier","Jade","Inlay"].contains(demo ?? ""), i < 10 {
            return ["Backdrop","Left plinth","Left trim","Right plinth","Right trim","Fluted vase","Glass bowl","Brass sphere","Clay sphere","Small sphere"][i]
        }
        if demo == "Orbit", i < 4 { return ["Backdrop","Iris","Coral","Satellite"][i] }
        if demo == "Studio", i < 2 { return ["Floor","Pyramid"][i] }
        return item["id"] as? String ?? "Object \(i+1)"
    }
    func setGlass(_ index:Int,alpha:Double? = nil,scattering:String? = nil) {
        guard shot.materials.indices.contains(index), materialKind(index) == "Dielectric" else { return }
        if let alpha {
            guard (alpha == 0 || (0.02...1).contains(alpha)) && (alpha == 0 || fogMode == "Off") else { return }
        }
        if let scattering, !["single","multiple","nested"].contains(scattering) { return }
        edit { shot in
            var items = shot.materials
            if let alpha { items[index]["alpha"] = alpha }
            if let scattering { items[index]["glass_scattering"] = scattering }
            shot.scene["materials"] = items
        }
    }
    func materialName(_ i:Int) -> String { materialTitle(i,shot.materials[i],exampleName,materialKind(i)) }
    private func materialTitle(_ i:Int,_ item:Record,_ demo:String?,_ kind:String) -> String {
        if let label = item["label"] as? String { return label }
        if materialLabels.indices.contains(i) {
            return "\(materialLabels[i]) · \(i+1)"
        }
        if demo == "Atmosphere", i < 7 { return ["Crystal","Lagoon","Amber","Brass","Enamel","Screen","Glow"][i] }
        if demo == "Solstice", i < 6 { return ["Azure","Air","Brass","Slate","Backdrop","Stone"][i] }
        if demo == "Sounding", i < 6 { return ["Crystal","Lagoon","Brass","Slate","Backdrop","Scale"][i] }
        if demo == "Stillwater", i < 5 { return ["Crystal","Lagoon","Bubble","Slate","Backdrop"][i] }
        if demo == "Tidepool", i < 5 { return ["Lagoon","Amber","Pearl","Slate","Backdrop"][i] }
        if demo == "Tresses", i < 4 { return ["Amber","Pearl","Ink","Backdrop"][i] }
        if ["Atelier","Jade","Inlay"].contains(demo ?? ""), i < 6 {
            return ["Midnight","Slate","Brass",demo == "Atelier" ? "Clear glass" : "Jade glass",
                    demo == "Inlay" ? "Porcelain" : "Terracotta","Linen"][i]
        }
        return "\(kind) \(i+1)"
    }
    func materialKind(_ i: Int) -> String {
        let k = shot.materials[i]["kind"] as? String ?? ""
        return k == "open_pbr_surface" ? "OpenPBR" : k.capitalized
    }
    func lightName(_ i: Int) -> String {
        if let label = shot.lights[i]["label"] as? String { return label }
        if isAtelier, i < 3 { return ["Key light","Rim light","Top light"][i] }
        switch shot.lights[i]["kind"] as? String {
        case "sun": return "Sun \(i+1)"
        case "point": return "Point light \(i+1)"
        default: return "Area light \(i+1)"
        }
    }

    func zoomPixels() { zoom = pixelZoom; pan = .zero }
    func fit() { zoom = 1; pan = .zero }
    func select(_ value: Selection) {
        selection = value
        panel = value == .camera ? .camera : .selection
        showRight = true
    }
    func choose() {
        let p = NSOpenPanel()
        p.allowedContentTypes = Self.sceneExtensions.compactMap { UTType(filenameExtension:$0) }
        p.canChooseDirectories = false
        p.allowsMultipleSelection = false
        p.prompt = "Open Scene"
        if p.runModal() == .OK, let url = p.url { open(url) }
    }
    private func confirmUSD(_ url:URL) -> Bool {
        let alert = NSAlert()
        let package = url.pathExtension.lowercased() == "usdz"
        alert.messageText = package ? "Open this USDZ package?" : "Open this USD stage?"
        alert.informativeText = package
            ? "OpenUSD reads the layers and images inside this package. Only open files you trust. The optional Blender preview can read external files."
            : "USD can read files referenced by this stage. Only open stages from sources you trust."
        alert.addButton(withTitle:"Open with OpenUSD")
        alert.addButton(withTitle:"Cancel")
        alert.addButton(withTitle:"Preview via Blender…")
        let answer = alert.runModal()
        if answer == .alertThirdButtonReturn { importer = ModelImport(url:url,external:true) }
        return answer == .alertFirstButtonReturn
    }
    func accept(_ session: ModelImport) {
        guard session === importer, !session.busy, session.error == nil, let converted = session.converted else { return }
        importer = nil
        open(session.url,converted:converted)
    }
    func open(_ url: URL,converted: ModelConversion? = nil) {
        let ext = url.pathExtension.lowercased()
        if converted == nil {
            if ext == "abc", let root = Bundle.main.executableURL?.deletingLastPathComponent(),
               FileManager.default.isExecutableFile(atPath:root.appendingPathComponent("mote-abc").path) {
                importer = ModelImport(url:url)
                return
            }
            let nativeStage = Self.hasUSD && ["usd","usda","usdc","usdz"].contains(ext)
            if ModelImport.bridgeFormats[ext] != nil && !nativeStage {
                importer = ModelImport(url:url,external:true)
                return
            }
        }
        if ModelImport.formats[ext] != nil && converted == nil {
            importer = ModelImport(url:url)
            return
        }
        if ext != "mote" && converted == nil {
            guard Self.hasUSD && ["usd","usda","usdc","usdz"].contains(ext) else {
                error = "Choose a Mote, 3DS, OBJ, glTF, GLB, BLEND, FBX, VDB, ABC, PLY, STL or USD scene."
                return
            }
            guard (try? url.resourceValues(forKeys:[.fileSizeKey]).fileSize).map({ $0 <= 128*1024*1024 }) == true else {
                error = "Choose a readable USD layer or USDZ package up to 128 MiB."
                return
            }
            let testStage = ProcessInfo.processInfo.environment["MOTE_APP_CHECKS"].map { folder in
                ["studio.usda","reeds.usda","Mosaic.usdz"].contains { url == URL(fileURLWithPath:folder).appendingPathComponent($0) }
            }
            if !(testing && testStage == true) && !confirmUSD(url) { return }
        }
        if (modified || surfaceDraft != nil) && !testing {
            let a = NSAlert()
            a.messageText = "Discard unsaved scene edits?"
            a.informativeText = "Choose Cancel to keep working or save a copy."
            a.addButton(withTitle:"Cancel")
            a.addButton(withTitle:"Discard Edits")
            guard a.runModal() == .alertSecondButtonReturn else { return }
        }
        invalidate()
        let token = generation
        region = RegionSession()
        loading = true; phase = "Opening scene"; error = nil
        queue.async {
            do {
                let start = ProcessInfo.processInfo.systemUptime
                let doc = try converted?.scene ?? Self.read(url)
                let imported = converted?.elapsed ?? (ext == "mote" ? nil : ProcessInfo.processInfo.systemUptime - start)
                try MREngine.validate(doc)
                var next = Shot(scene:doc,options:Shot.defaults)
                let title = url.deletingPathExtension().lastPathComponent
                let demo = Self.examples.contains(title) && url == Self.example(title)
                if demo {
                    switch title {
                    case "Plume","Tresses": break
                    case "Studio","Motion","Particles","Aurora","Breeze": next.options["spp"] = 128
                    case "Sunbreak","Alpenglow","Drift","Tidepool","Stillwater","Sounding","Solstice","Ember": next.options["spp"] = 256
                    default: next.options["spp"] = 1024
                    }
                }
                // Bridge label arrays once, away from the outline and the main thread.
                let objects = demo && (Self.gallery.contains(title) || title == "Aurora" || title == "Breeze")
                    ? next.instances.enumerated().map { i,item in item["id"] as? String ?? "Object \(i+1)" }
                    : converted?.report["objects"] as? [String] ?? []
                let materials = converted?.report["materials"] as? [String] ?? []
                let counts = next.geometryCounts
                let ids = next.particles?["ids"] as? [Int] ?? []
                let order = ids.indices.sorted { ids[$0] < ids[$1] }
                DispatchQueue.main.async { [self, next] in
                    guard generation == token else { return }
                    pointOrder = order; objectLabels = objects; materialLabels = materials
                    selection = nil; panel = .render; importReport = converted?.report
                    importSeconds = imported
                    selectedDensityKey = nil
                    shot = next; original = next
                    triangleCount = counts.triangles; segmentCount = counts.segments; strandEnds = counts.ends
                    basis = CGSize(width:next.width,height:next.height)
                    savedRevision = 0; modified = false; source = url
                    refreshOutline()
                    activity.record("Scene opened")
                    loading = false; completed = nil; previous = nil; lastOutput = nil
                    exposure = 0; fit(); pass = .beauty; comparing = false
                    undoStack.removeAll(); redoStack.removeAll()
                    if !demo && !testing {
                        NSDocumentController.shared.noteNewRecentDocumentURL(url)
                        recents = NSDocumentController.shared.recentDocumentURLs
                    }
                    render()
                }
            } catch {
                DispatchQueue.main.async { [self] in
                    guard generation == token else { return }
                    loading = false; phase = "Open failed"; self.error = error.localizedDescription
                }
            }
        }
    }

    static func isolateUSD(_ task:Process,in folder:URL) {
        let fm = FileManager.default
        if let resources = Bundle.main.resourceURL,
           fm.fileExists(atPath:resources.appendingPathComponent("OpenUSD/plugInfo.json").path) {
            // A packaged reader must not inherit host plug-ins or library overrides.
            task.currentDirectoryURL = folder
            task.environment = ["PATH":"/usr/bin:/bin", "HOME":folder.path, "TMPDIR":folder.path]
            task.standardInput = FileHandle.nullDevice
        }
    }

    static func read(_ url: URL) throws -> Record {
        let fm = FileManager.default
        let limit = Int(MREngine.snapshotLimit)
        var file = url
        var temp: URL?
        defer { if let temp { try? fm.removeItem(at:temp) } }
        if url.pathExtension.lowercased() != "mote" {
            let folder = fm.temporaryDirectory.appendingPathComponent(UUID().uuidString)
            try fm.createDirectory(at:folder,withIntermediateDirectories:true)
            temp = folder
            file = folder.appendingPathComponent("snapshot.mote")
            let log = folder.appendingPathComponent("log")
            try Data().write(to:file); try Data().write(to:log)
            let out = try FileHandle(forWritingTo:file), err = try FileHandle(forWritingTo:log)
            let task = Process()
            task.executableURL = usd
            isolateUSD(task,in:folder)
            task.arguments = ["snapshot",url.path]
            task.standardOutput = out; task.standardError = err
            try task.run(); task.waitUntilExit()
            try out.close(); try err.close()
            if task.terminationStatus != 0 {
                let text = try String(contentsOf:log,encoding:.utf8)
                throw AppError(text.isEmpty ? "Could not import this USD stage." : String(text.suffix(512)))
            }
        }
        let info = try file.resourceValues(forKeys:[.fileSizeKey,.isRegularFileKey])
        guard info.isRegularFile == true, (info.fileSize ?? 0) <= limit else { throw AppError("Choose a scene file up to 256 MiB.") }
        return try snapshot(Data(contentsOf:file))
    }
    static func snapshot(_ data: Data) throws -> Record {
        guard data.count <= Int(MREngine.snapshotLimit), let doc = try JSONSerialization.jsonObject(with:data) as? Record else {
            throw AppError("This file does not contain a Mote scene.")
        }
        return doc
    }

    // A free view lives outside the render film, scene history and saved document.
    // There is at most one submitted Metal preview and one pending pose.
    func explore() {
        if region.active { toggleRegion() }
        guard !exploring, !loading, source != nil, surfaceDraft == nil, interruption == nil else { return }
        guard rendering else { enterView(); return }
        guard let documentWindow, documentWindow.attachedSheet == nil else { return }
        let token = generation
        let alert = NSAlert()
        alert.messageText = "Stop rendering and explore?"
        alert.informativeText = "The unfinished samples will be discarded. " + (completed == nil
            ? "Return to the camera to start a new render."
            : "Your last completed image will still be available.")
        alert.addButton(withTitle:"Keep Rendering")
        let stop = alert.addButton(withTitle:"Stop & Explore")
        stop.hasDestructiveAction = true
        interruption = alert
        alert.beginSheetModal(for:documentWindow) { [weak self] choice in
            guard let self else { return }
            self.interruption = nil
            // A confirmation only applies to the job that opened the sheet.
            guard choice == .alertSecondButtonReturn, self.generation == token,
                  self.surfaceDraft == nil else { return }
            self.enterView()
        }
    }
    private func enterView() {
        if rendering { phase = "Cancelled" }
        invalidate()
        savedPass = pass; savedZoom = zoom; savedPan = pan
        pass = .beauty; comparing = false; fit(); exploring = true
        loadViewport()
    }
    // Rebuild the immutable preview scene on the render queue. Keep the
    // free camera separate from the render camera, including across undo.
    private func loadViewport() {
        let request = shot, token = generation
        queue.async { [self] in
            do {
                let session = try MRViewport(scene:request.scene,settings:request.settings)
                try session.prepareFraming()
                DispatchQueue.main.async { [self] in
                    guard exploring && token == generation else { return }
                    viewport = session
                    let pose = viewPose ?? session.initial
                    viewPose = pose
                    // A history rebuild can race with Use View or ⌘R. Only
                    // the new snapshot knows the current render camera.
                    if let commit = pendingViewCommit {
                        if commit == .render { render() } else { leaveView(apply:true) }
                        return
                    }
                    requestPreview(pose,samples:32)
                }
            } catch {
                DispatchQueue.main.async { [self] in
                    guard exploring && token == generation else { return }
                    leaveView(); self.error = error.localizedDescription
                }
            }
        }
    }
    private func recordView(from:MRPose,to:MRPose,name:String) {
        guard !NSDictionary(dictionary:from.camera).isEqual(to:to.camera) else { return }
        viewSteps.removeSubrange(viewIndex...)
        viewSteps.append(ViewStep(from:from,to:to,name:name))
        if viewSteps.count > 32 { viewSteps.removeFirst() }
        viewIndex = viewSteps.count
    }
    func endViewGesture() {
        guard let drag = viewDrag, let pose = viewPose else { return }
        viewDrag = nil
        recordView(from:drag.from,to:pose,name:drag.name)
    }
    func moveView(_ options:Record,from base:MRPose? = nil,dragging:Bool = false) {
        guard let viewport, let current = viewPose else { return }
        if !dragging || (base != nil && viewDrag?.base !== base) { endViewGesture() }
        do {
            let pose = try viewport.move(from:base ?? current,options:options)
            if viewDrag == nil {
                let name: String
                if options["frame"] != nil { name = "Framing" }
                else if options["yaw"] != nil || options["pitch"] != nil { name = "Orbit" }
                else if options["pan_x"] != nil || options["pan_y"] != nil { name = "Pan" }
                else if options["dolly"] != nil { name = "Dolly" }
                else { name = "Reset View" }
                if dragging { viewDrag = (base ?? current,current,name) }
                else { recordView(from:current,to:pose,name:name) }
            }
            showPose(pose,dragging:dragging)
        } catch { self.error = error.localizedDescription }
    }
    private func showPose(_ pose:MRPose,dragging:Bool) {
        guard let viewport else { return }
        viewPose = pose
        settleView?.cancel()
        requestPreview(pose,samples:dragging ? 2 : 32)
        if dragging {
            let work = DispatchWorkItem { [weak self] in
                guard let self, self.viewport === viewport, self.viewPose === pose else { return }
                self.requestPreview(pose,samples:32)
            }
            settleView = work
            DispatchQueue.main.asyncAfter(deadline:.now()+0.16,execute:work)
        }
    }
    func undoView(_ redo:Bool = false) {
        endViewGesture()
        guard let viewport, redo ? canRedoView : canUndoView else { return }
        let pose = redo ? viewSteps[viewIndex].to : viewSteps[viewIndex-1].from
        do {
            // The empty move copies the exact lens into a fresh request.
            // An older refinement of the same angle cannot publish into it.
            let restored = try viewport.move(from:pose,options:[:])
            viewIndex += redo ? 1 : -1
            showPose(restored,dragging:false)
        } catch { self.error = error.localizedDescription }
    }
    func resetView() {
        if let initial = viewport?.initial { moveView([:],from:initial) }
    }
    func frameView() {
        if case .object(let i) = selection { moveView(["frame":"selection","target":i]) }
        else { moveView(["frame":"scene"]) }
    }
    private func requestPreview(_ pose:MRPose,samples:Int) {
        guard let viewport else { return }
        if renderingView { requestedView = (pose,samples); return }
        renderingView = true
        let start = Date()
        queue.async { [self] in
            do {
                let image = try engine.preview(viewport,pose:pose,samples:UInt(samples))
                DispatchQueue.main.async { [self] in
                    guard viewport === self.viewport else { return }
                    renderingView = false
                    // Keep motion visible even when input runs faster than the GPU.
                    if samples == 2 || pose === viewPose {
                        viewElapsed = -start.timeIntervalSinceNow
                        viewImage = image
                    }
                    if let (next,n) = requestedView {
                        requestedView = nil
                        requestPreview(next,samples:n)
                    } else if pose === viewPose && samples >= 32 && samples < 256 {
                        // Refine only a stationary pose. Yield between passes for new input.
                        DispatchQueue.main.asyncAfter(deadline:.now()+(samples == 32 ? 0.12 : 0)) { [weak self] in
                            guard let self, self.viewport === viewport, self.viewPose === pose else { return }
                            self.requestPreview(pose,samples:samples+32)
                        }
                    }
                }
            } catch {
                DispatchQueue.main.async { [self] in
                    guard viewport === self.viewport else { return }
                    leaveView(); self.error = error.localizedDescription
                }
            }
        }
    }
    private func detachViewport() {
        settleView?.cancel(); settleView = nil; viewport = nil
        requestedView = nil; renderingView = false; pendingViewCommit = nil
    }
    func leaveView(apply:Bool = false) {
        guard exploring else { return }
        let pose = viewPose, refresh = historyChangedInView
        // Set & Render without movement must not bury the real scene
        // edit under a redundant camera change.
        var moved = false
        if apply, let pose {
            guard let viewport else { pendingViewCommit = .apply; return }
            moved = !NSDictionary(dictionary:pose.camera).isEqual(to:viewport.initial.camera)
        }
        historyChangedInView = false
        detachViewport()
        viewDrag = nil
        viewSteps.removeAll()
        viewIndex = 0
        viewPose = nil
        exploring = false; viewImage = nil; viewElapsed = 0
        pass = savedPass; zoom = savedZoom; pan = savedPan
        if moved, let pose {
            fit(); pass = .beauty
            edit { $0.scene["camera"] = pose.camera }
        } else if refresh {
            scheduleLiveRender()
        }
    }
    // Validate a batch of literal edits on the renderer's native snapshot path.
    // A rejected edit never changes the document, history or completed film.
    func editInput(_ index:Int,_ key:String,_ value:Any?) {
        guard !exploring && !loading, source != nil,
              let field = SurfaceInput.all.first(where:{$0.id == key}) else { return }
        var draft = surfaceDraft ?? [:]
        let materials = shot.materials
        guard materials.indices.contains(index), materials[index]["kind"] as? String == "open_pbr_surface" else { return }
        var material = draft[index] ?? materials[index]
        do { try field.assign(value,in:&material) }
        catch { self.error = error.localizedDescription; return }
        draft[index] = material
        validateSurface(draft)
    }
    private func validateSurface(_ draft:[Int:Record]) {
        surfaceDraft = draft
        var candidate = shot.scene
        var materials = shot.materials
        for (index,material) in draft { materials[index] = material }
        candidate["materials"] = materials
        surfaceCheck?.cancel()
        pending?.cancel()
        surfaceGeneration += 1
        let token = surfaceGeneration
        let task = DispatchWorkItem { [weak self,candidate,materials] in
            do {
                try MREngine.validate(candidate)
                DispatchQueue.main.async {
                    guard let self, token == self.surfaceGeneration else { return }
                    let submit = self.renderAfterSurface
                    self.surfaceDraft = nil
                    self.edit { $0.scene["materials"] = materials }
                    if submit { self.render() }
                }
            } catch {
                DispatchQueue.main.async {
                    guard let self, token == self.surfaceGeneration else { return }
                    self.surfaceDraft = nil; self.surfaceCheck = nil; self.renderAfterSurface = false
                    self.error = error.localizedDescription
                }
            }
        }
        surfaceCheck = task
        surfaceQueue.asyncAfter(deadline:.now()+0.06,execute:task)
    }
    func setFogMode(_ mode:String) {
        guard mode != fogMode, !hasFogMotion else { return }
        var next:Record = fog ?? ["extinction":0.14,"albedo":0.92,"g":0.15]
        if mode == "Local" {
            next["center"] = [0.0,1,0]
            next["size"] = [4.0,2,4]
        } else {
            next.removeValue(forKey:"center")
            next.removeValue(forKey:"size")
            for key in ["absorption","scattering","emission","density","rotation","temperature","boundary","second","overlap"] { next.removeValue(forKey:key) }
        }
        setFog(mode == "Off" ? nil : next)
    }
    // Unit-box coordinates, with shared edges and outward winding. Keep the
    // vertices in the snapshot so custom CLI meshes survive edits and saves.
    private static let fogShapes:[String:Record] = [
        "Wedge":["vertices":[[0,0,0],[1,0,0],[0,1,0],[0,0,1],[1,0,1],[0,1,1]],
                 "indices":[0,2,1, 3,4,5, 0,1,4, 0,4,3, 0,3,5, 0,5,2, 1,2,5, 1,5,4]],
        "Pyramid":["vertices":[[0.0,0,0],[1,0,0],[1,0,1],[0,0,1],[0.5,1,0.5]],
                   "indices":[0,1,2, 0,2,3, 0,4,1, 1,4,2, 2,4,3, 3,4,0]]
    ]
    var secondFog:Record? { fog?["second"] as? Record }
    var secondDensity:Record? { secondFog?["density"] as? Record }
    var canLayerFog:Bool {
        fogMode == "Local" && secondFog == nil && fogDensity != nil
    }
    func layerFog() {
        guard canLayerFog, var grid=fog else { return }
        // Keep the existing grid and its transform intact. The added box
        // starts with half the grey extinction and no RGB overrides.
        var bank=grid.filter { ["center","size","rotation","albedo","g"].contains($0.key) }
        let extinction=grid["extinction"] as? Double ?? 0
        bank["extinction"]=extinction > 0 ? extinction*0.5 : 0.05
        grid["second"]=bank
        grid["overlap"]="add"
        setFog(grid)
    }
    var canSplitFog:Bool {
        fogMode == "Local" && secondFog == nil && fogHeat == nil && fogDensity == nil && densityTrack == nil
    }
    func splitFog() {
        guard canSplitFog, var first=fog, let center=first["center"] as? [Double],
              var size=first["size"] as? [Double] else { return }
        // Divide along local Z. Leave a tenth of the depth clear, even
        // when the parent box is rotated about all three world axes.
        let r=fogRotation.map { $0 * Double.pi / 180 }
        let x=sin(r[1])*cos(r[0]), y = -sin(r[0])
        let axis=[cos(r[2])*x-sin(r[2])*y, sin(r[2])*x+cos(r[2])*y, cos(r[1])*cos(r[0])]
        let offset=axis.map { $0 * size[2] * 0.275 }
        size[2] *= 0.45
        first["size"]=size
        var second=first
        first["center"]=(0..<3).map { center[$0]+offset[$0] }
        second["center"]=(0..<3).map { center[$0]-offset[$0] }
        first["second"]=second
        setFog(first)
    }
    var fogOverlap:String { (fog?["overlap"] as? String)?.capitalized ?? "Separate" }
    func setFogOverlap(_ name:String) {
        guard var first=fog, secondFog != nil, name != fogOverlap else { return }
        if name=="Separate" { first.removeValue(forKey:"overlap") }
        else { first["overlap"]=name.lowercased() }
        setFog(first)
    }
    var canAlignFog:Bool {
        guard fogOverlap != "Separate", let a=fog?["center"] as? [Double],
              let b=secondFog?["center"] as? [Double] else { return false }
        return a != b
    }
    func alignFog() {
        guard canAlignFog, let center=secondFog?["center"] else { return }
        fogField("center",center)
    }
    func swapFog() {
        guard var first=fog, var second=secondFog else { return }
        first.removeValue(forKey:"second")
        // Priority belongs to the physical bank. Swap only changes the editor.
        if let rule=first.removeValue(forKey:"overlap") as? String {
            second["overlap"] = rule=="first" ? "second" : rule=="second" ? "first" : rule
        }
        second["second"]=first
        setFog(second,swapping:true)
    }
    var protectsFogTrack:Bool { secondTrack != nil }
    func removeSecondFog() {
        guard var first=fog, secondFog != nil, !protectsFogTrack else { return }
        first.removeValue(forKey:"second")
        first.removeValue(forKey:"overlap")
        setFog(first)
    }
    var fogBoundary:Record? { fog?["boundary"] as? Record }
    var fogShape:String {
        guard var shape=fogBoundary else { return "Box" }
        shape.removeValue(forKey:"mirror")
        return Self.fogShapes.first { NSDictionary(dictionary:shape).isEqual(to:$0.value) }?.key ?? "Custom"
    }
    var fogMirror:String { (fogBoundary?["mirror"] as? String)?.capitalized ?? "None" }
    func setFogShape(_ name:String) {
        guard var next=fog, fogMode == "Local", name != fogShape,
              fogDensity == nil, densityTrack == nil || secondDensity != nil else { return }
        if name == "Box" { next.removeValue(forKey:"boundary") }
        else if let shape=Self.fogShapes[name] { next["boundary"]=shape }
        else { return }
        setFog(next)
    }
    func setFogMirror(_ name:String) {
        guard var shape=fogBoundary, name != fogMirror else { return }
        if name == "None" { shape.removeValue(forKey:"mirror") }
        else { shape["mirror"]=name.lowercased() }
        fogField("boundary",shape)
    }
    var fogRotation:[Double] { fog?["rotation"] as? [Double] ?? [0,0,0] }
    func setFogRotation(_ degrees:[Double]) {
        guard var next=fog, fogMode == "Local" else { return }
        if degrees == [0,0,0] { next.removeValue(forKey:"rotation") }
        else { next["rotation"]=degrees }
        setFog(next)
    }
    var fogHeat:Record? { fog?["temperature"] as? Record }
    func setFogHeat(_ heat:Record?) {
        guard var next=fog, fogMode == "Local", secondFog == nil || fogDensity != nil else { return }
        next["temperature"]=heat
        if heat?["values"] == nil, var clip=shot.animation, var track=densityTrack,
           track["temperature_transport"] as? String == "follow" {
            track["temperature_transport"] = nil
            track["keys"] = densityKeys.map { row -> Record in
                var key = row
                key["temperatures"] = nil
                key["radiance"] = nil
                return key
            }
            storeFogMotion(&clip,box:next,first:track,second:secondTrack)
            var scene = shot.scene
            scene["medium"] = next
            scene["animation"] = clip
            validateFogScene(scene)
        } else { setFog(next) }
    }
    func addFogHeat() {
        var heat:Record=["kelvin":2200.0,"strength":0.25]
        if fogDensity != nil { heat["base_kelvin"]=1200.0 }
        setFogHeat(heat)
    }
    var fogDensity:Record? { fog?["density"] as? Record }
    var fogProfile:String { (fogDensity?["profile"] as? String)?.capitalized ?? "Uniform" }
    var fogStorage:String { (fogDensity?["storage"] as? String)?.capitalized ?? "Auto" }
    func setFogStorage(_ name:String) {
        guard var field=fogDensity, name != fogStorage else { return }
        if name == "Auto" { field.removeValue(forKey:"storage") }
        else { field["storage"]=name.lowercased() }
        fogField("density",field)
    }
    var requiresFogGrid:Bool { secondFog != nil && fogHeat != nil }
    func setFogProfile(_ name:String) {
        guard var next = fog, fogMode == "Local", name != fogProfile, fogBoundary == nil, densityTrack == nil, fogHeat?["values"] == nil else { return }
        if name == "Uniform" {
            guard !requiresFogGrid else { return }
            next.removeValue(forKey:"density")
            if var heat=fogHeat {
                heat.removeValue(forKey:"base_kelvin")
                heat.removeValue(forKey:"density_range")
                next["temperature"]=heat
            }
        } else {
            var field:Record = ["profile":name.lowercased(), "scale":fogDensity?["scale"] as? Double ?? 1]
            field["storage"]=fogDensity?["storage"]
            next["density"]=field
        }
        setFog(next)
    }
    func setDensityScale(_ scale:Double) {
        guard var density = fogDensity else { return }
        density["scale"] = scale
        fogField("density",density)
    }
    func fogField(_ key:String,_ value:Any) {
        guard var next = fog else { return }
        next[key] = value
        setFog(next)
    }
    private func setFog(_ value:Record?,swapping:Bool = false) {
        var candidate = shot.scene
        candidate["medium"] = value
        if hasFogMotion, let box=value, var clip=shot.animation {
            storeFogMotion(&clip,box:box,first:swapping ? secondTrack : densityTrack,
                           second:swapping ? densityTrack : secondTrack)
            candidate["animation"]=clip
        }
        validateFogScene(candidate,focus:swapping ? .playhead : .keep)
    }
    enum DensityFocus { case keep, playhead, key(Double) }
    func validateFogScene(_ candidate:Record,focus:DensityFocus = .keep) {
        guard !exploring && !loading && !checkingFog && source != nil && surfaceDraft == nil else { return }
        let token = generation
        pending?.cancel()
        checkingFog = true
        // Reject incompatible glass and degenerate boxes before changing
        // the scene. A subsequent edit or file open invalidates this check.
        surfaceQueue.async { [weak self,candidate] in
            let validation = Result { try MREngine.validate(candidate) }
            DispatchQueue.main.async {
                guard let self, self.generation == token, self.checkingFog else { return }
                self.checkingFog = false
                let submit = self.renderAfterFog
                self.renderAfterFog = false
                if case .failure(let problem) = validation {
                    self.error = problem.localizedDescription
                    return
                }
                // A rejected retime must leave the current key selected.
                switch focus {
                case .keep: break
                case .playhead: self.selectedDensityKey = nil
                case .key(let time): self.selectedDensityKey = time
                }
                // A concurrent outline rename need not invalidate a render.
                // Only publish the fields checked by this edit.
                self.edit {
                    $0.scene["medium"] = candidate["medium"]
                    $0.scene["animation"] = candidate["animation"]
                }
                if submit { self.render() }
            }
        }
    }
    func invalidate() {
        checkingFog = false; renderAfterFog = false
        surfaceGeneration += 1; surfaceCheck?.cancel(); surfaceCheck = nil; renderAfterSurface = false
        if surfaceDraft != nil { surfaceDraft = nil }
        leaveView()
        generation += 1; pending?.cancel(); pending = nil
        job?.cancel(); job = nil
        rendering = false; preview = nil
        scrubSession = nil; scrubImage = nil
    }
    func cancel() {
        if exploring { leaveView(); return }
        if region.active && !rendering {
            if region.draft != nil { region.draft = nil }
            else if region.detail { showDetail(false) }
            else { toggleRegion() }
            return
        }
        guard rendering, phase != "Cancelling" else { return }
        phase = "Cancelling"; job?.cancel()
    }
    func seek(_ time:Double,scrubbing drag:Bool = false) {
        guard var clip = shot.animation, !loading, !saving, !exploring, surfaceDraft == nil,
              let first = clip["start"] as? Int, let last = clip["end"] as? Int,
              time >= Double(first), time <= Double(last), time != shot.time else { return }
        if !scrubbing {
            let image = preview ?? scrubImage ?? completed?.image
            invalidate()
            region = RegionSession()
            previous = nil; completed = nil; comparing = false; pass = .beauty
            scrubImage = image
        }
        clip["frame"] = time
        shot.scene["animation"] = clip
        if drag {
            if scrubSession == nil { scrubSession = MRScrub() }
            if job == nil { submitScrub() }
        } else { render() }
    }
    func endScrub() {
        if scrubbing { render() }
    }
    // Complete one pose even when input is faster than rendering. The playhead
    // itself is the one pending request. Release invalidates all preview work.
    private func submitScrub() {
        guard let ticket = scrubSession else { return }
        let token = generation, request = shot
        job = ticket
        phase = "Scrubbing"
        queue.async { [self] in
            let result = Result {
                try engine.scrub(ticket,scene:request.scene,frame:request.time,settings:request.settings)
            }
            DispatchQueue.main.async { [self] in
                guard generation == token, scrubbing else { return }
                job = nil
                switch result {
                case .success(let image):
                    scrubImage = image
                    phase = String(format:"Preview · %.8g",request.time)
                case .failure:
                    phase = "Release to render"
                }
                if shot.time != request.time { submitScrub() }
            }
        }
    }

    // Pin the shot and options before submitting work. The same serial queue
    // handles live previews, resumable ranges and direct animation exports.
    func exportImages(shot request:Shot?,range:Record?,source:URL?,identity:String?,
                      options:Record,to destination:URL?,job:MRJob,
                      progress:@escaping (Int?,Int,Int)->Void,
                      completion:@escaping (Result<Record,Error>)->Void) {
        if request != nil { invalidate() }
        if destination != nil { saving=true }
        let worker = request == nil ? DispatchQueue.global(qos:.userInitiated) : queue
        worker.async {
            let result=Result { () throws -> Record in
                if let request, let range, let destination {
                    try MREngine.renderImages(request.scene,settings:request.settings,range:range,options:options,
                                              destination:destination.path,job:job) { frame,done,count in
                        DispatchQueue.main.async { progress(frame,done,count) }
                    }
                    return [:]
                }
                guard let source else { throw AppError("Missing sequence source") }
                return try MREngine.exportSequence(source.path,options:options,destination:destination?.path,
                                                   identity:identity,job:job) { done,count in
                    DispatchQueue.main.async { progress(nil,done,count) }
                }
            }
            DispatchQueue.main.async {
                if destination != nil { self.saving=false }
                completion(result)
            }
        }
    }

    func encodeMovie(from folder:URL,options:Record,to url:URL,identity:String?,job:MRJob,
                     progress:@escaping (Int,Int)->Void,completion:@escaping (Result<Record,Error>)->Void) {
        saving=true
        queue.async {
            let result=Result {
                try MREngine.exportMovie(folder.path,options:options,destination:url.path,identity:identity,job:job) { i,n in
                    DispatchQueue.main.async { progress(i,n) }
                }
            }
            DispatchQueue.main.async {
                self.saving=false
                completion(result)
            }
        }
    }

    func renderRange(_ range:Record,to url:URL,resume:Bool,job:MRJob,pause:MRJob,movieShot:Shot?=nil,
                     progress:@escaping (Record)->Void,
                     completion:@escaping (Result<Record,Error>)->Void) {
        guard !saving, !loading, !rendering, shot.animation != nil else {
            completion(.failure(AppError("Wait for the current operation to finish."))); return
        }
        invalidate()
        saving = true
        let request = movieShot ?? shot
        queue.async { [self] in
            let result = Result {
                try MREngine.sequence(request.scene,settings:request.settings,range:range,folder:url.path,
                                      resume:resume,job:job,pause:pause) { update in
                    DispatchQueue.main.async { progress(update) }
                }
            }
            DispatchQueue.main.async { [self] in
                saving = false
                completion(result)
            }
        }
    }

    func render() {
        if checkingFog { renderAfterFog = true; return }
        if surfaceDraft != nil { renderAfterSurface = true; return }
        guard source != nil && !loading else { return }
        if exploring {
            guard viewPose != nil else { return }
            guard viewport != nil else { pendingViewCommit = .render; return }
            leaveView(apply:true)
        }
        let held = scrubImage
        invalidate()
        scrubImage = held
        if region.active && region.box == nil { phase = "Draw a region"; return }
        if let problem = regionProblem { error = problem; return }
        let token = generation, request = regionRequest(), ticket = MRJob()
        let imported = importSeconds
        var options = request.settings
        let area = region.box
        if let area {
            options["region"] = area.coordinates
            options["region_scale"] = quality.factor
            region.original = false
        }
        let settings = options
        job = ticket; rendering = true; samples = 0; firstPreview = nil; start = Date()
        phase = "Preparing"; comparing = false; pass = .beauty
        let begin = start
        let displaySlot = DispatchSemaphore(value:1)
        queue.async { [self] in
            do {
                let result = try engine.render(request.scene,settings:settings,job:ticket,time:nil,previews:true) { n,frame in
                    // A busy UI can skip previews without delaying the next batch.
                    if frame != nil && displaySlot.wait(timeout:.now()) != .success { return }
                    DispatchQueue.main.async { [self] in
                        defer { if frame != nil { displaySlot.signal() } }
                        guard generation == token, phase != "Cancelling" else { return }
                        samples = Int(n)
                        phase = samples == request.spp ? "Finishing" : "Rendering"
                        if let frame {
                            if preview == nil { firstPreview = Date().timeIntervalSince(begin) }
                            preview = frame; scrubImage = nil
                        }
                    }
                }
                DispatchQueue.main.async { [self] in
                    guard generation == token else { return }
                    if phase == "Cancelling" { finishCancel(); return }
                    let elapsed = Date().timeIntervalSince(begin)
                    let film = ResultFrame(image:result,shot:request,elapsed:elapsed,firstPreview:firstPreview,importSeconds:imported)
                    if area != nil {
                        region.result = film
                    } else {
                        previous = completed
                        completed = film
                    }
                    rendering = false; job = nil; preview = nil; scrubImage = nil
                    phase = area == nil ? "Render complete" : "Region complete"
                }
            } catch {
                DispatchQueue.main.async { [self] in
                    guard generation == token else { return }
                    if phase == "Cancelling" { finishCancel(); return }
                    rendering = false; job = nil; preview = nil; scrubImage = nil; phase = "Render failed"
                    self.error = error.localizedDescription
                }
            }
        }
    }
    private func finishCancel() {
        rendering = false; phase = "Cancelled"; job = nil; preview = nil; scrubImage = nil
    }
    func edit(scene: Bool = true, action:SceneEdit = .change, _ body: (inout Shot) -> Void) {
        guard !exploring && !loading && source != nil else { return }
        undoStack.append((shot,action))
        if undoStack.count > 32 { undoStack.removeFirst() }
        redoStack.removeAll()
        // An unrelated edit can arrive before the material check completes.
        // Recheck the pending sockets against the new scene and keep a queued render.
        let draft = surfaceDraft, submit = renderAfterSurface
        body(&shot)
        if scene {
            revision += 1; shot.revision = revision
            if !action.metadata { shot.renderRevision = revision }
        }
        changed(metadata:action.metadata)
        if let draft {
            renderAfterSurface = submit
            validateSurface(draft)
        }
    }
    func undo(_ redo: Bool = false) {
        endViewGesture()
        if redo ? !region.future.isEmpty : !region.history.isEmpty { regionUndo(redo) }
        else if hasViewHistory { undoView(redo) }
        else { undoScene(redo) }
    }
    func undoScene(_ redo: Bool = false) {
        guard !loading, (redo ? redoAction : undoAction) != nil else { return }
        endViewGesture()
        if surfaceDraft != nil {
            surfaceCheck?.cancel(); surfaceCheck = nil; surfaceGeneration += 1
            surfaceDraft = nil; renderAfterSurface = false
            return
        }
        selectedDensityKey = nil
        let metadata = (redo ? redoAction : undoAction)?.metadata == true
        if redo {
            guard let next = redoStack.popLast() else { return }
            undoStack.append((shot,next.action)); shot = next.shot
        } else {
            guard let prior = undoStack.popLast() else { return }
            redoStack.append((shot,prior.action)); shot = prior.shot
        }
        changed(metadata:metadata)
    }
    func applyPreset(_ preset: RenderPreset?) {
        guard let original else { return }
        var values = preset?.settings ?? original.options
        let width = values.removeValue(forKey:"width") as? Int ?? (preset == nil ? original.width : shot.width)
        let height = values.removeValue(forKey:"height") as? Int ?? (preset == nil ? original.height : shot.height)
        let resize = width != shot.width || height != shot.height
        guard resize || !NSDictionary(dictionary:values).isEqual(to:shot.options) else { return }
        edit(scene:resize) { copy in
            copy.options = values
            if resize { copy.scene["width"] = width; copy.scene["height"] = height }
        }
    }
    func restore() {
        if let original {
            selectedDensityKey = nil
            surfaceDraft = nil
            edit(scene:false) { $0 = original }
        }
    }
    func toggleVisibility(_ index:Int) {
        guard vessel(shot.instances[index]["mesh"] as? Int ?? -1) == nil else { return }
        let mask = original?.instances[index]["mask"] as? Int ?? 255
        edit { shot in
            var list = shot.instances
            list[index]["mask"] = list[index]["mask"] as? Int == 0 ? (mask == 0 ? 255 : mask) : 0
            shot.scene["instances"] = list
        }
    }
    private func changed(metadata:Bool = false) {
        refreshOutline()
        if metadata {
            modified = shot.revision != savedRevision
            activity.record("Scene organisation changed")
            return
        }
        if case .material(let i) = selection, !shot.materials.indices.contains(i) { selection = nil }
        modified = shot.revision != savedRevision
        if exploring {
            // Only scene history can be applied while exploring. The old
            // preview may finish later, but it no longer owns this viewport.
            generation += 1
            detachViewport()
            historyChangedInView = true
            phase = "Settings changed"
            loadViewport()
            return
        }
        if region.active {
            if Int(region.context?.width ?? 0) != shot.width || Int(region.context?.height ?? 0) != shot.height {
                region = RegionSession()
                fit()
            } else {
                region.history.removeAll(); region.future.removeAll()
                region.stale = true
                regionChanged()
                return
            }
        }
        invalidate()
        phase = "Settings changed"
        scheduleLiveRender()
    }
    func markContext() {
        phase = region.active ? "Draw a region" : (completed == nil ? "Ready" : "Full frame")
    }
    func regionChanged() {
        invalidate()
        if region.detail { showDetail(false) }
        region.original = false
        region.result = nil
        phase = region.box == nil ? "Draw a region" : "Region ready"
        if region.box != nil && regionProblem == nil { scheduleLiveRender() }
    }
    private func scheduleLiveRender() {
        if live {
            let token = generation
            let work = DispatchWorkItem { [weak self] in
                guard let self, self.generation == token else { return }
                self.render()
            }
            pending = work
            DispatchQueue.main.asyncAfter(deadline:.now()+0.35,execute:work)
        }
    }
    func exportSet() {
        let panel = NSOpenPanel()
        panel.canChooseDirectories = true
        panel.canChooseFiles = false
        panel.canCreateDirectories = true
        panel.prompt = "Export Here"
        panel.message = "Choose a location for a new folder with the last completed render and its settings."
        let include = NSButton(checkboxWithTitle:"Include the scene and its embedded assets for replay",target:nil,action:nil)
        include.sizeToFit()
        panel.accessoryView = include
        panel.isAccessoryViewDisclosed = true
        guard panel.runModal() == .OK, let parent = panel.url else { return }
        var counter = 1
        var name = title + " Render"
        while FileManager.default.fileExists(atPath:parent.appendingPathComponent(name).path) {
            counter += 1
            name = title + " Render " + String(counter)
        }
        saveSet(to:parent.appendingPathComponent(name),includeScene:include.state == .on)
    }
    func saveSet(to url:URL,includeScene:Bool = false) {
        guard !saving, let frame = completed else { return }
        guard !url.resolvingSymlinksInPath().path.hasPrefix(Bundle.main.bundlePath + "/") else {
            error = "Choose a folder outside the Mote application."
            return
        }
        let file = source
        saving = true
        DispatchQueue.global(qos:.userInitiated).async {
            do {
                let started = ExportReceipt.now
                try frame.writeSet(to:url,includeScene:includeScene)
                let receipt = ExportReceipt(url,since:started)
                DispatchQueue.main.async { [self] in
                    saving = false
                    if file == source { lastOutput = receipt }
                }
            } catch {
                DispatchQueue.main.async { [self] in saving = false; self.error = error.localizedDescription }
            }
        }
    }
    func export(_ type: Output,regionOnly: Bool = false) {
        guard !saving else { return }
        let panel = NSSavePanel()
        panel.nameFieldStringValue = title + (regionOnly ? " – Region" : "") + "." + type.rawValue
        if let t = UTType(filenameExtension:type.rawValue) { panel.allowedContentTypes = [t] }
        guard panel.runModal() == .OK, let url = panel.url else { return }
        save(type,to:url,regionOnly:regionOnly)
    }
    func save(_ type: Output,to url: URL,regionOnly: Bool = false) {
        if type == .mote && checkingFog { error = "Wait for fog validation before saving."; return }
        if type == .mote && surfaceDraft != nil { error = "Wait for material validation before saving the scene."; return }
        guard !saving else { return }
        guard !url.resolvingSymlinksInPath().path.hasPrefix(Bundle.main.bundlePath + "/") else {
            error = "Choose a folder outside the Mote application."
            return
        }
        let image = regionOnly ? region.result?.image : completed?.image, doc = shot.scene, saved = shot.revision, file = source
        saving = true
        DispatchQueue.global(qos:.userInitiated).async {
            do {
                let started = ExportReceipt.now
                try Self.write(type: type,doc:doc,image:image,to:url)
                let receipt = ExportReceipt(url,since:started,action:type == .mote ? "Save" : "Export")
                DispatchQueue.main.async { [self] in
                    saving = false
                    if file == source {
                        lastOutput = receipt
                        if type == .mote {
                            savedRevision = saved; modified = shot.revision != saved
                            if !testing {
                                NSDocumentController.shared.noteNewRecentDocumentURL(url)
                                recents = NSDocumentController.shared.recentDocumentURLs
                            }
                        }
                        activity.record("Output saved")
                    }
                }
            } catch {
                DispatchQueue.main.async { [self] in saving = false; self.error = error.localizedDescription }
            }
        }
    }
    static func write(type: Output,doc: Record,image: MRImage?,to url: URL) throws {
        if type == .mote {
            try MREngine.validate(doc)
            let data = try JSONSerialization.data(withJSONObject:doc,options:[.sortedKeys])
            guard data.count <= Int(MREngine.snapshotLimit) else { throw AppError("Scene exceeds the 256 MiB snapshot limit.") }
            try data.write(to:url,options:.atomic)
            return
        }
        guard let image else { throw AppError("Render an image first.") }
        if type == .rgba { try image.rgba.write(to:url,options:.atomic); return }
        let fm = FileManager.default
        let folder = fm.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try fm.createDirectory(at:folder,withIntermediateDirectories:true)
        defer { try? fm.removeItem(at:folder) }
        let stem = folder.appendingPathComponent("image")
        try image.encode(at:stem.path)
        try Data(contentsOf:stem.appendingPathExtension(type.rawValue)).write(to:url,options:.atomic)
    }
}
