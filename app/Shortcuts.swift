import AppIntents
import Foundation
import UniformTypeIdentifiers

struct MotePresetNames: DynamicOptionsProvider {
    func defaultResult() async -> String? { "Draft" }
    func results() async throws -> [String] { PresetLibrary().items.map(\.name) }
}

struct RenderMoteFrame: ProgressReportingIntent {
    static let title: LocalizedStringResource = "Render Mote Frame"
    static let description = IntentDescription(
        "Render one saved .mote scene as an sRGB PNG. Leave Frame empty for stills or to use the saved time. Follow with Quick Look or Save File.",
        resultValueName:"Rendered PNG")

    @Parameter(title:"Scene", description:"A saved .mote file.",
               supportedContentTypes:[.data], inputConnectionBehavior:.connectToPreviousIntentResult)
    var scene: IntentFile

    @Parameter(title:"Preset", optionsProvider:MotePresetNames())
    var preset: String

    @Parameter(title:"Frame", description:"Optional frame in the animation’s range, including fractional frames.")
    var frame: Double?

    static var parameterSummary: some ParameterSummary {
        Summary("Render \(\.$scene) with \(\.$preset)") { \.$frame }
    }

    func perform() async throws -> some IntentResult & ReturnsValue<IntentFile> {
        let result = try await ShortcutFrame.render(scene,preset:preset,frame:frame,progress:progress)
        return .result(value:result)
    }
}

enum ShortcutFrame {
    // Keep automation independent of the artist's window, undo stack and GPU cache.
    // MRJob protects its renderer with a mutex and its cancellation flag is atomic.
    private final class Ticket: MRJob, @unchecked Sendable {}
    private static let queue = DispatchQueue(label:"Mote.Shortcuts",qos:.userInitiated)

    static func readData(_ file:IntentFile) throws -> Data {
        guard (file.filename as NSString).pathExtension.lowercased() == "mote" else {
            throw AppError("Choose a .mote file. Import other formats in Mote and use Save Scene As first.")
        }
        guard let url = file.fileURL else { return file.data }
        guard url.isFileURL else { throw AppError("Choose a local scene file.") }
        let access = url.startAccessingSecurityScopedResource()
        defer { if access { url.stopAccessingSecurityScopedResource() } }
        // Shortcuts may stage the file under a different name. Never infer an importer from that URL.
        let info = try url.resourceValues(forKeys:[.fileSizeKey,.isRegularFileKey,.isSymbolicLinkKey])
        guard info.isRegularFile == true, info.isSymbolicLink != true,
              let size = info.fileSize, size <= Int(MREngine.snapshotLimit) else {
            throw AppError("Choose a local .mote scene up to 256 MiB.")
        }
        return try Data(contentsOf:url)
    }

    static func render(_ file:IntentFile,preset:String,frame:Double?,progress:Progress,
                       maximumEdge:Int? = nil,inspect:((MRImage) throws -> Void)? = nil) async throws -> IntentFile {
        let job = Ticket()
        progress.cancellationHandler = { job.cancel() }
        defer { progress.cancellationHandler = nil }
        return try await withTaskCancellationHandler {
            try await withCheckedThrowingContinuation { continuation in
                queue.async {
                    continuation.resume(with:Result {
                        try autoreleasepool {
                            try execute(file,preset:preset,frame:frame,progress:progress,job:job,
                                        maximumEdge:maximumEdge,inspect:inspect)
                        }
                    })
                }
            }
        } onCancel: { job.cancel() }
    }

    private static func execute(_ file:IntentFile,preset:String,frame:Double?,progress:Progress,
                                job:MRJob,maximumEdge:Int?,inspect:((MRImage) throws -> Void)?) throws -> IntentFile {
        guard !job.cancelled, !progress.isCancelled else { throw CancellationError() }
        guard let item = PresetLibrary().items.first(where:{ $0.name == preset }) else {
            throw AppError("Preset unavailable. Choose an existing Mote preset.")
        }
        var settings = item.settings
        settings["aovs"] = "none"
        let scene = try Workspace.snapshot(readData(file))
        if let maximumEdge {
            let shot = Shot(scene:scene,options:settings)
            guard (1...16384).contains(shot.width), (1...16384).contains(shot.height) else {
                throw AppError("Invalid preview dimensions.")
            }
            let longest = max(shot.width,shot.height)
            if longest > maximumEdge {
                settings["width"] = max(1,(shot.width * maximumEdge + longest / 2) / longest)
                settings["height"] = max(1,(shot.height * maximumEdge + longest / 2) / longest)
            }
        }
        let total = Int64(settings["spp"] as! Int) + 1
        progress.totalUnitCount = total
        let image = try MREngine().render(scene,settings:settings,job:job,
            time:frame.map { NSNumber(value:$0) },previews:false) { count,_ in
            progress.completedUnitCount = Int64(count)
            if progress.isCancelled { job.cancel() }
        }
        try inspect?(image)
        let png = try image.previewPNG()
        guard !job.cancelled, !progress.isCancelled else { throw CancellationError() }
        let stem = ((file.filename as NSString).lastPathComponent as NSString).deletingPathExtension
        let time = frame ?? Shot(scene:scene,options:settings).time
        let suffix = scene["animation"] == nil ? "" : "-\(NSNumber(value:time).stringValue)"
        progress.completedUnitCount = total
        return IntentFile(data:png,filename:stem + suffix + ".png",type:.png)
    }
}
