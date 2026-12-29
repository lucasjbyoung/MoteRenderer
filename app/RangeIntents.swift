import AppIntents
import AppKit
import UniformTypeIdentifiers

struct MoteRenderJob: AppEntity {
    static let typeDisplayRepresentation: TypeDisplayRepresentation = "Mote Render Job"
    static let defaultQuery = RenderJobQuery()

    let id: UUID
    @Property(title:"Job ID") var identifier: String
    @Property(title:"Scene") var scene: String
    @Property(title:"Preset") var preset: String
    @Property(title:"State") var state: String
    @Property(title:"Completed") var completed: Int
    @Property(title:"Total") var total: Int
    @Property(title:"Reused") var reused: Int
    @Property(title:"Failed") var failed: Int
    @Property(title:"Frame") var frame: Int?
    @Property(title:"Progress (%)") var percent: Double
    @Property(title:"Error") var error: String
    @Property(title:"Start") var start: Int
    @Property(title:"End") var end: Int
    @Property(title:"Step") var step: Int

    init(_ record:ShortcutRange) {
        id = record.id
        identifier = id.uuidString
        scene = record.name
        preset = record.preset
        state = record.state.rawValue
        completed = record.completed
        total = record.total
        reused = record.reused
        failed = record.failed
        frame = record.frame
        percent = 100 * Double(completed) / Double(total)
        error = record.error
        start = record.request.start
        end = record.request.end
        step = record.request.step
    }

    var displayRepresentation: DisplayRepresentation {
        DisplayRepresentation(title:"\(scene) · \(start)–\(end) · \(String(identifier.prefix(6)))",
            subtitle:"\(state) · \(completed) of \(total) · \(preset)",image:.init(systemName:"film"))
    }
}

struct RenderJobQuery: EntityQuery {
    func entities(for identifiers:[UUID]) async throws -> [MoteRenderJob] {
        identifiers.compactMap { try? MoteRenderJob(ShortcutRanges.status($0)) }
    }

    func suggestedEntities() async throws -> [MoteRenderJob] {
        try ShortcutRanges.recent().map(MoteRenderJob.init)
    }
}

enum RangeOperation: String, AppEnum {
    case pause, resume, cancel
    static let typeDisplayRepresentation: TypeDisplayRepresentation = "Render Command"
    static let caseDisplayRepresentations: [Self:DisplayRepresentation] = [
        .pause:"Pause After Frame",.resume:"Resume",.cancel:"Cancel"
    ]
}

struct StartMoteRange: AppIntent {
    static let title: LocalizedStringResource = "Start Mote Range"
    static let description = IntentDescription(
        "Render an animated .mote scene in a new subfolder. Returns a job immediately after setup. Keep Mote running to continue rendering.",
        resultValueName:"Render Job")

    @Parameter(title:"Scene",supportedContentTypes:[.data],inputConnectionBehavior:.connectToPreviousIntentResult)
    var scene: IntentFile
    @Parameter(title:"Preset",optionsProvider:MotePresetNames()) var preset: String
    @Parameter(title:"Destination",supportedContentTypes:[.folder]) var destination: IntentFile
    @Parameter(title:"Start") var start: Int
    @Parameter(title:"End") var end: Int
    @Parameter(title:"Step",default:1,inclusiveRange:(1,2000000)) var step: Int
    @Parameter(title:"Retries",default:0,inclusiveRange:(0,3)) var retries: Int
    @Parameter(title:"Keep Going After Errors",default:false) var keepGoing: Bool

    static var parameterSummary: some ParameterSummary {
        Summary("Render \(\.$scene) from \(\.$start) to \(\.$end) with \(\.$preset) in \(\.$destination)") {
            \.$step
            \.$retries
            \.$keepGoing
        }
    }

    func perform() async throws -> some IntentResult & ReturnsValue<MoteRenderJob> {
        guard let item = PresetLibrary().items.first(where:{ $0.name == preset }) else {
            throw AppError("Preset unavailable. Choose an existing Mote preset.")
        }
        let bytes = try ShortcutFrame.readData(scene)
        let snapshot = try Workspace.snapshot(bytes)
        let request = RangeRequest(start:start,end:end,step:step,retries:retries,keepGoing:keepGoing)
        let plan = try MREngine.sequencePlan(snapshot,settings:item.settings,range:request.arguments)
        let count = plan["count"] as! Int, settings = plan["settings"] as! Record
        let width = settings["width"] as! Int, height = settings["height"] as! Int
        let samples = settings["spp"] as! Int
        if count > 12 || Double(count * width * height) * Double(samples) * Double(1 + retries) > 100_000_000 {
            try await requestConfirmation(dialog:"Render \(count) frames at \(width) × \(height) with up to \(samples) samples per pixel in \(destination.filename)?")
        }
        try Task.checkCancellation()
        let record = try ShortcutRanges.start(request,file:scene,preset:item,bytes:bytes,scene:snapshot,
                                              destination:destination)
        return .result(value:MoteRenderJob(record))
    }
}

struct GetMoteRenderStatus: AppIntent {
    static let title: LocalizedStringResource = "Get Mote Render Status"
    static let description = IntentDescription(
        "Refresh progress, state and errors. Optionally wait up to 20 seconds for the job to stop or finish.",
        resultValueName:"Updated Job")
    @Parameter(title:"Job",inputConnectionBehavior:.connectToPreviousIntentResult) var job: MoteRenderJob
    @Parameter(title:"Wait Up To (seconds)",default:0,inclusiveRange:(0,20)) var waitSeconds: Int
    static var parameterSummary: some ParameterSummary {
        Summary("Get status of \(\.$job)") { \.$waitSeconds }
    }

    func perform() async throws -> some IntentResult & ReturnsValue<MoteRenderJob> {
        var record = try ShortcutRanges.status(job.id)
        let deadline = ContinuousClock.now.advanced(by:.seconds(min(20,max(0,waitSeconds))))
        while record.state.active && ContinuousClock.now < deadline {
            try await Task.sleep(for:.milliseconds(100))
            record = try ShortcutRanges.status(job.id)
        }
        return .result(value:MoteRenderJob(record))
    }
}

struct ControlMoteRender: AppIntent {
    static let title: LocalizedStringResource = "Control Mote Render"
    static let description = IntentDescription(
        "Pause after the current frame or cancel work now. Resume verifies finished frames and fills the gaps.",
        resultValueName:"Updated Job")
    @Parameter(title:"Job",inputConnectionBehavior:.connectToPreviousIntentResult) var job: MoteRenderJob
    @Parameter(title:"Command",default:.pause) var command: RangeOperation
    static var parameterSummary: some ParameterSummary { Summary("\(\.$command) \(\.$job)") }
    func perform() async throws -> some IntentResult & ReturnsValue<MoteRenderJob> {
        try .result(value:MoteRenderJob(ShortcutRanges.control(job.id,command)))
    }
}

struct GetMoteRenderFrame: AppIntent {
    static let title: LocalizedStringResource = "Get Mote Render Frame"
    static let description = IntentDescription(
        "Return a verified PNG or raw linear RGBA file saved by this preset.", resultValueName:"Frame File")
    @Parameter(title:"Job",inputConnectionBehavior:.connectToPreviousIntentResult) var job: MoteRenderJob
    @Parameter(title:"Frame") var frame: Int
    @Parameter(title:"Raw RGBA",default:false) var raw: Bool
    static var parameterSummary: some ParameterSummary {
        Summary("Get frame \(\.$frame) of \(\.$job)") { \.$raw }
    }
    func perform() async throws -> some IntentResult & ReturnsValue<IntentFile> {
        let record = try ShortcutRanges.status(job.id)
        let bytes = try record.withOutput {
            try MREngine.sequenceFrame($0.path,identity:record.identity,frame:frame,raw:raw)
        }
        let file = "frame-\(frame)" + (raw ? ".rgba" : ".png")
        return .result(value:IntentFile(data:bytes,filename:file,type:raw ? .data : .png))
    }
}

struct GetMoteContactSheet: AppIntent {
    static let title: LocalizedStringResource = "Get Mote Contact Sheet"
    static let description = IntentDescription(
        "Review up to twelve frames per page, including gaps in a partial range.", resultValueName:"Contact Sheet")
    @Parameter(title:"Job",inputConnectionBehavior:.connectToPreviousIntentResult) var job: MoteRenderJob
    @Parameter(title:"Page",default:1,inclusiveRange:(1,8334)) var page: Int
    static var parameterSummary: some ParameterSummary {
        Summary("Get page \(\.$page) of \(\.$job)")
    }
    func perform() async throws -> some IntentResult & ReturnsValue<IntentFile> {
        let record = try ShortcutRanges.status(job.id)
        let png = try record.withOutput { try MREngine.contactSheet($0.path,page:page) }
        return .result(value:IntentFile(data:png,filename:"sheet-\(page).png",type:.png))
    }
}

struct RevealMoteRender: AppIntent {
    static let title: LocalizedStringResource = "Reveal Mote Render"
    static let description = IntentDescription("Select the job’s render folder in Finder.")
    @Parameter(title:"Job",inputConnectionBehavior:.connectToPreviousIntentResult) var job: MoteRenderJob
    static var parameterSummary: some ParameterSummary { Summary("Reveal \(\.$job) in Finder") }
    @MainActor func perform() async throws -> some IntentResult {
        try ShortcutRanges.status(job.id).withOutput { NSWorkspace.shared.activateFileViewerSelecting([$0]) }
        return .result()
    }
}
