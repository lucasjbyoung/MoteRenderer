import AppIntents
import SwiftUI

// These actions have no caller-controlled inputs. They never open a document,
// launch an importer, write a render, resume a queue or change preferences.
struct MoteAppShortcuts: AppShortcutsProvider {
    static var appShortcuts: [AppShortcut] {
        AppShortcut(intent:PreviewMoteFavourite(),
                    phrases:["Preview my favourite in \(.applicationName)",
                             "Render my preview in \(.applicationName)"],
                    shortTitle:"Preview Favourite",systemImageName:"photo.artframe")
        AppShortcut(intent:CheckMoteProgress(),
                    phrases:["Check my render in \(.applicationName)",
                             "How is my \(.applicationName) render going"],
                    shortTitle:"Check Render Progress",systemImageName:"chart.bar.fill")
    }
}

struct PreviewMoteFavourite: ProgressReportingIntent {
    static let title: LocalizedStringResource = "Preview Mote Favourite"
    static let description = IntentDescription(
        "Render the copy saved in Render → Siri & Shortcuts. Returns a Draft PNG up to 512 pixels across.",
        resultValueName:"Favourite Preview")
    static let authenticationPolicy: IntentAuthenticationPolicy = .requiresLocalDeviceAuthentication

    func perform() async throws -> some IntentResult & ReturnsValue<IntentFile> & ProvidesDialog & ShowsSnippetView {
        let library = VoiceLibrary()
        guard let saved = try library.read() else {
            throw AppError("Open Mote and choose Render → Siri & Shortcuts to save a favourite first.")
        }
        let preview = try await Favourite.render(saved.scene,progress:progress)
        try Task.checkCancellation()
        guard try library.read()?.id == saved.id else {
            throw AppError("The favourite changed during rendering. Try again.")
        }
        guard let image = NSImage(data:preview.data) else { throw AppError("Could not read the preview.") }
        return .result(value:preview,dialog:"Here’s your Mote preview.",
                       view:Image(nsImage:image).resizable().scaledToFit()
                        .accessibilityLabel("Rendered favourite preview"))
    }
}

struct CheckMoteProgress: AppIntent {
    static let title: LocalizedStringResource = "Check Mote Progress"
    static let description = IntentDescription(
        "Report workspace and Shortcuts render progress. Enable in Render → Siri & Shortcuts first.",
        resultValueName:"Render Progress")
    static let authenticationPolicy: IntentAuthenticationPolicy = .requiresLocalDeviceAuthentication

    func perform() async throws -> some IntentResult & ReturnsValue<String> & ProvidesDialog {
        let library = VoiceLibrary()
        guard library.statusAllowed else {
            throw AppError("Open Mote and allow render status in Render → Siri & Shortcuts first.")
        }
        let jobs = try ShortcutRanges.recent()
        let workspace = await MainActor.run { Self.workspace((NSApp.delegate as? AppDelegate)?.model) }
        guard library.statusAllowed else { throw AppError("Render status is off.") }
        let text = Self.report(workspace:workspace,jobs:jobs)
        return .result(value:text,dialog:"\(text)")
    }

    @MainActor static func workspace(_ model:Workspace?) -> String? {
        guard let model else { return nil }
        let queue = model.frameQueue
        if queue.running {
            return "The app range has finished \(queue.done) of \(queue.count) frames."
        }
        if model.rendering {
            if model.phase == "Cancelling" { return "The app render is stopping." }
            let subject = model.region.box == nil ? "frame" : "region"
            return "The app is rendering a \(subject). \(model.samples) of \(model.regionRequest().spp) samples."
        }
        if model.saving { return "The app is saving or exporting." }
        if model.loading { return "The app is loading a scene." }
        return nil
    }

    static func report(workspace:String?,jobs:[ShortcutRange]) -> String {
        // Never speak a path, scene name, preset name or diagnostic. A running
        // job takes priority over a newer completed job in another process.
        var parts = [String]()
        if let workspace { parts.append(workspace) }
        let active = jobs.filter { $0.state.active }
        if active.count > 1 {
            parts.append("\(active.count) Shortcuts ranges are active. Choose a job in Get Mote Render Status.")
        } else if let job = active.first {
            parts.append("The Shortcuts range is \(job.state.rawValue). \(job.completed) of \(job.total) frames finished.")
        } else if workspace == nil, let job = jobs.first {
            parts.append("The latest Shortcuts range is \(job.state.rawValue). \(job.completed) of \(job.total) frames finished.")
        }
        return parts.isEmpty ? "No app or Shortcuts range render is running." : parts.joined(separator:" ")
    }
}

// Store a self-contained copy with its proof in one atomic local record.
// A preview always renders again from scene bytes, never from the proof.
struct Favourite: Codable {
    let id: UUID
    let name: String
    let scene: Data
    let proof: Data
    static let limit = 32 * 1024 * 1024

    static func render(_ scene:Data,progress:Progress,inspect:((MRImage) throws -> Void)? = nil) async throws -> IntentFile {
        let file = IntentFile(data:scene,filename:"Favourite.mote")
        return try await ShortcutFrame.render(file,preset:"Draft",frame:nil,progress:progress,
                                               maximumEdge:512,inspect:inspect)
    }

    static func prepare(_ scene:Record,name:String) async throws -> Self {
        let bytes = try JSONSerialization.data(withJSONObject:scene,options:.sortedKeys)
        guard bytes.count <= limit else { throw AppError("Choose a smaller scene. Favourites are limited to 32 MiB.") }
        let proof = try await render(bytes,progress:Progress(totalUnitCount:0))
        return Self(id:UUID(),name:name,scene:bytes,proof:proof.data)
    }
}

struct VoiceLibrary {
    private let root = PresetLibrary.location.deletingLastPathComponent().appendingPathComponent("App Shortcuts")
    var file: URL { root.appendingPathComponent("Favourite.plist") }
    private var status: URL { root.appendingPathComponent("Allow Status") }
    private let fm = FileManager.default
    private static let gate = NSLock()

    private func prepare() throws {
        try fm.createDirectory(at:root,withIntermediateDirectories:true,attributes:[.posixPermissions:0o700])
        try ShortcutRange.checkFolder(root)
    }
    var statusAllowed: Bool {
        (try? status.resourceValues(forKeys:[.isRegularFileKey,.isSymbolicLinkKey])).map {
            $0.isRegularFile == true && $0.isSymbolicLink != true
        } ?? false
    }

    func allowStatus(_ enabled:Bool) throws {
        if enabled {
            try prepare()
            try Data().write(to:status,options:.atomic)
        } else if fm.fileExists(atPath:status.path) {
            try fm.removeItem(at:status)
        }
    }

    func read() throws -> Favourite? {
        guard fm.fileExists(atPath:file.path) else { return nil }
        try ShortcutRange.checkFolder(root)
        let info = try file.resourceValues(forKeys:[.fileSizeKey,.isRegularFileKey,.isSymbolicLinkKey])
        guard info.isRegularFile == true, info.isSymbolicLink != true, let size = info.fileSize,
              size <= Favourite.limit + 2 * 1024 * 1024 else { throw AppError("Invalid favourite file.") }
        let value = try PropertyListDecoder().decode(Favourite.self,from:Data(contentsOf:file))
        guard value.scene.count <= Favourite.limit else { throw AppError("Invalid favourite size.") }
        return value
    }

    func change(_ value:Favourite?,replacing previous:UUID?) throws {
        try Self.gate.withLock {
            try prepare()
            guard try read()?.id == previous else {
                throw AppError("The favourite changed. Reopen Siri & Shortcuts and check the saved scene.")
            }
            if let value {
                try PropertyListEncoder().encode(value).write(to:file,options:.atomic)
            } else if previous != nil {
                try fm.removeItem(at:file)
            }
        }
    }
}
