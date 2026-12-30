import AppIntents
import AppKit
import UniformTypeIdentifiers

// Exactly the reusable arguments of mote_sequence. Callers supply a trusted
// scene and a destination separately. A preset is looked up by name only.
struct RangeWorkflow {
    let request: RangeRequest
    let preset: String

    init(_ record:ShortcutRange) {
        request = record.request
        preset = record.preset
    }
    init(_ data:Data) throws {
        let fields = try MREngine.validatedWorkflow(data)
        preset = fields["preset"] as! String
        request = RangeRequest(start:fields["start"] as! Int,end:fields["end"] as! Int,
                               step:fields["step"] as! Int,retries:fields["retries"] as! Int,
                               keepGoing:fields["keep_going"] as! Bool)
    }
    init(_ file:IntentFile) throws {
        guard let url = file.fileURL else { try self.init(file.data); return }
        let access = url.startAccessingSecurityScopedResource()
        defer { if access { url.stopAccessingSecurityScopedResource() } }
        guard url.isFileURL else { throw AppError("Choose a local JSON workflow.") }
        let info = try url.resourceValues(forKeys:[.isRegularFileKey,.isSymbolicLinkKey,.fileSizeKey])
        guard info.isRegularFile == true, info.isSymbolicLink != true,
              let size = info.fileSize, size <= 16384 else {
            throw AppError("Choose a local JSON workflow up to 16 KiB.")
        }
        try self.init(Data(contentsOf:url))
    }
    func encoded() throws -> Data {
        var fields = request.arguments
        fields["preset"] = preset
        return try JSONSerialization.data(withJSONObject:fields,options:[.prettyPrinted,.sortedKeys])
    }
    static var example: URL {
        Bundle.main.resourceURL!.appendingPathComponent("Examples/Drift-Review.json")
    }
}

struct RangeSubmission {
    let file:IntentFile
    let request:RangeRequest
    let item:RenderPreset
    let bytes:Data
    let scene:Record
    let count:Int
    let width:Int
    let height:Int
    let samples:Int
    var needsConfirmation:Bool {
        count > 12 || Double(count * width * height) * Double(samples) * Double(1 + request.retries) > 100_000_000
    }
    var summary:String {
        "\(count) frames at \(width) × \(height) with up to \(samples) samples per pixel"
    }

    init(_ file:IntentFile,preset:String,request:RangeRequest) throws {
        guard let selected = PresetLibrary().items.first(where:{ $0.name == preset }) else {
            throw AppError("Preset unavailable. Import the named preset in Mote first.")
        }
        self.file = file
        self.request = request
        item = selected
        bytes = try ShortcutFrame.readData(file)
        scene = try Workspace.snapshot(bytes)
        let plan = try MREngine.sequencePlan(scene,settings:item.settings,range:request.arguments)
        let settings = plan["settings"] as! Record
        count = plan["count"] as! Int
        width = settings["width"] as! Int
        height = settings["height"] as! Int
        samples = settings["spp"] as! Int
    }

    func submit(_ destination:IntentFile) throws -> ShortcutRange {
        try Task.checkCancellation()
        return try ShortcutRanges.start(request,file:file,preset:item,bytes:bytes,scene:scene,destination:destination)
    }
}

struct RunMoteWorkflow: AppIntent {
    static let title: LocalizedStringResource = "Run Mote Workflow"
    static let description = IntentDescription(
        "Use saved range settings with an animated Mote scene. Keep Mote running to finish the job.",
        resultValueName:"Render Job")

    @Parameter(title:"Scene",supportedContentTypes:[.data],inputConnectionBehavior:.connectToPreviousIntentResult)
    var scene: IntentFile
    @Parameter(title:"Workflow",supportedContentTypes:[.json]) var workflow: IntentFile
    @Parameter(title:"Destination",supportedContentTypes:[.folder]) var destination: IntentFile

    static var parameterSummary: some ParameterSummary {
        Summary("Render \(\.$scene) using \(\.$workflow) in \(\.$destination)")
    }
    func perform() async throws -> some IntentResult & ReturnsValue<MoteRenderJob> {
        let settings = try RangeWorkflow(workflow)
        let submission = try RangeSubmission(scene,preset:settings.preset,request:settings.request)
        if submission.needsConfirmation {
            try await requestConfirmation(dialog:"Render \(submission.summary) in \(destination.filename)?")
        }
        return .result(value:MoteRenderJob(try submission.submit(destination)))
    }
}
