import AppIntents
import Foundation

struct RangeRequest: Codable {
    let start, end, step, retries: Int
    let keepGoing: Bool
    var arguments: Record {
        ["start":start,"end":end,"step":step,"retries":retries,"keep_going":keepGoing]
    }
}

// Only IDs from the private store resolve to jobs. Never take a resume path,
// scene replacement or output filename from the caller.
struct ShortcutRange: Codable {
    enum State: String, Codable {
        case running, pausing, cancelling, interrupted, cancelled, paused, complete, failed
        var active: Bool { self == .running || self == .pausing || self == .cancelling }
    }

    let id: UUID
    let created: Date
    let name, preset: String
    let request: RangeRequest
    let total: Int
    let destination: Data
    let identity: String
    var state = State.running
    var completed = 0, reused = 0, failed = 0
    var frame: Int?
    var error = ""
    var etaSeconds: Double?

    static var root: URL {
        PresetLibrary.location.deletingLastPathComponent().appendingPathComponent("Shortcut Jobs")
    }
    var directory: URL { Self.root.appendingPathComponent(id.uuidString) }
    var sceneFile: URL { directory.appendingPathComponent("scene.mote") }
    var presetFile: URL { directory.appendingPathComponent("render.motepreset") }

    func save() throws {
        try JSONEncoder().encode(self).write(to:directory.appendingPathComponent("job.json"),options:.atomic)
    }

    static func load(_ id:UUID) throws -> Self {
        let file = root.appendingPathComponent(id.uuidString).appendingPathComponent("job.json")
        let record = try JSONDecoder().decode(Self.self,from:Data(contentsOf:file))
        guard record.id == id else { throw AppError("Invalid Mote job record.") }
        return record
    }

    static func checkFolder(_ url:URL) throws {
        let values = try url.resourceValues(forKeys:[.isDirectoryKey,.isSymbolicLinkKey])
        guard url.isFileURL, values.isDirectory == true, values.isSymbolicLink != true else {
            throw AppError("Choose a local folder without a symbolic link.")
        }
    }

    func withOutput<T>(_ block:(URL) throws -> T) throws -> T {
        var stale = false
        let parent = try URL(resolvingBookmarkData:destination,options:[.withoutUI,.withoutMounting],
                             relativeTo:nil,bookmarkDataIsStale:&stale)
        let access = parent.startAccessingSecurityScopedResource()
        defer { if access { parent.stopAccessingSecurityScopedResource() } }
        try Self.checkFolder(parent)
        let url = parent.appendingPathComponent("Mote-" + id.uuidString)
        guard try MREngine.movieSource(url.path)["identity"] as? String == identity else {
            throw AppError("The render folder has changed. Restore the original range.")
        }
        return try block(url)
    }
}

// The OS releases the advisory lock on abrupt exit. A second Mote process
// may inspect progress but cannot claim or extend an active job.
private final class RangeLease {
    let fd: Int32
    init(_ directory:URL) throws {
        fd = open(directory.path,O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC)
        guard fd >= 0 else { throw AppError("Cannot open this Mote job.") }
        if flock(fd,LOCK_EX | LOCK_NB) != 0 {
            close(fd)
            throw AppError("This range is running in another copy of Mote.")
        }
    }
    deinit { close(fd) }
}

enum ShortcutRanges {
    private final class Worker {
        var record: ShortcutRange
        var lease: RangeLease?
        let stop = MRJob(), pause = MRJob()
        init(_ record:ShortcutRange,_ lease:RangeLease) {
            self.record = record
            self.lease = lease
        }
    }

    private static let gate = DispatchQueue(label:"Mote.ShortcutRanges.state")
    private static let queue = DispatchQueue(label:"Mote.ShortcutRanges.render",qos:.userInitiated)
    private static var active: Worker?

    private static var quitting = false
    static var current: UUID? { gate.sync { active?.record.id } }

    // Refuse any new submission in the interval between the user's decision
    // and AppKit's deferred quit reply. The render queue drains after the
    // final durable checkpoint and release of the job lease.
    static func pauseForQuit(_ id:UUID,finished:@escaping () -> Void) throws {
        try gate.sync {
            guard active == nil || active?.record.id == id else {
                throw AppError("The running job has changed. Check Render Jobs before quitting.")
            }
            quitting = true
            if let worker = active, !worker.stop.cancelled {
                worker.record.state = .pausing
                worker.pause.cancel()
            }
            queue.async { DispatchQueue.main.async { finished() } }
        }
    }

    private static func idle() throws {
        guard !quitting else { throw AppError("Mote is quitting.") }
        guard active == nil else { throw AppError("Pause or finish the active Shortcuts range first.") }
    }

    static func status(_ id:UUID) throws -> ShortcutRange {
        try gate.sync {
            if let worker = active, worker.record.id == id { return worker.record }
            var record = try ShortcutRange.load(id)
            if record.state.active, let lease = try? RangeLease(record.directory) {
                // Re-read under lock in case the other process just finished.
                record = try withExtendedLifetime(lease) { try ShortcutRange.load(id) }
                if record.state.active { record.state = .interrupted }
            }
            return record
        }
    }

    static func recent() throws -> [ShortcutRange] {
        let fm = FileManager.default
        guard fm.fileExists(atPath:ShortcutRange.root.path) else { return [] }
        return try fm.contentsOfDirectory(atPath:ShortcutRange.root.path)
            .compactMap(UUID.init(uuidString:)).compactMap { try? status($0) }
            .sorted { $0.created > $1.created }
    }

    static func start(_ request:RangeRequest,file:IntentFile,preset:RenderPreset,bytes:Data,scene:Record,
                      destination:IntentFile) throws -> ShortcutRange {
        guard let parent = destination.fileURL, parent.isFileURL, !destination.removedOnCompletion else {
            throw AppError("Choose a permanent local output folder.")
        }
        let access = parent.startAccessingSecurityScopedResource()
        defer { if access { parent.stopAccessingSecurityScopedResource() } }
        try ShortcutRange.checkFolder(parent)
        let bookmark = try parent.bookmarkData(options:[],includingResourceValuesForKeys:nil,relativeTo:nil)
        return try gate.sync {
            try idle()
            let id = UUID()
            let dir = ShortcutRange.root.appendingPathComponent(id.uuidString)
            let output = parent.appendingPathComponent("Mote-" + id.uuidString)
            let fm = FileManager.default
            try fm.createDirectory(at:ShortcutRange.root,withIntermediateDirectories:true,
                                   attributes:[.posixPermissions:0o700])
            try fm.createDirectory(at:dir,withIntermediateDirectories:false,attributes:[.posixPermissions:0o700])
            do {
                let lease = try RangeLease(dir)
                try bytes.write(to:dir.appendingPathComponent("scene.mote"),options:.withoutOverwriting)
                try preset.encoded().write(to:dir.appendingPathComponent("render.motepreset"),options:.withoutOverwriting)
                // Publish just the engine's manifest before returning a durable ID.
                let hold = MRJob()
                hold.cancel()
                let plan = try MREngine.sequence(scene,settings:preset.settings,range:request.arguments,
                    folder:output.path,resume:false,job:MRJob(),pause:hold) { _ in }
                let manifest = try MREngine.movieSource(output.path)
                let record = ShortcutRange(id:id,created:Date(),name:(file.filename as NSString).lastPathComponent,
                    preset:preset.name,request:request,total:plan["count"] as! Int,
                    destination:bookmark,identity:manifest["identity"] as! String)
                return try launch(record,lease)
            } catch {
                try? fm.removeItem(at:dir)
                throw error
            }
        }
    }

    static func control(_ id:UUID,_ operation:RangeOperation) throws -> ShortcutRange {
        try gate.sync {
            if operation == .resume {
                try idle()
                let lease = try RangeLease(ShortcutRange.root.appendingPathComponent(id.uuidString))
                var record = try ShortcutRange.load(id)
                guard record.state != .complete else { throw AppError("This range is already complete.") }
                record.state = .running
                record.error = ""
                record.failed = 0
                record.reused = 0
                record.frame = nil
                record.etaSeconds = nil
                return try launch(record,lease)
            }
            guard let worker = active, worker.record.id == id else {
                throw AppError("Choose a range running in this copy of Mote.")
            }
            if operation == .cancel {
                worker.record.state = .cancelling
                worker.stop.cancel()
            } else if !worker.stop.cancelled {
                worker.record.state = .pausing
                worker.pause.cancel()
            }
            try worker.record.save()
            return worker.record
        }
    }

    private static func launch(_ record:ShortcutRange,_ lease:RangeLease) throws -> ShortcutRange {
        let worker = Worker(record,lease)
        try record.save()
        active = worker
        let process = ProcessInfo.processInfo
        let activity = process.beginActivity(options:.userInitiatedAllowingIdleSystemSleep,reason:"Render Mote range")
        queue.async {
            defer { process.endActivity(activity) }
            autoreleasepool { run(worker,record) }
        }
        return record
    }

    private static func run(_ worker:Worker,_ input:ShortcutRange) {
        var failure: Error?
        let result: Record?
        do {
            let scene = try Workspace.snapshot(ShortcutFrame.readData(IntentFile(fileURL:input.sceneFile)))
            let preset = try RenderPreset(file:input.presetFile)
            result = try input.withOutput { output in
                try MREngine.sequence(scene,settings:preset.settings,range:input.request.arguments,
                    folder:output.path,resume:true,job:worker.stop,pause:worker.pause) { event in
                    gate.sync {
                        worker.record.completed = event["completed"] as! Int
                        worker.record.reused = event["reused"] as! Int
                        worker.record.failed = event["failed"] as! Int
                        worker.record.frame = event["frame"] as? Int
                        worker.record.etaSeconds = (event["eta_ms"] as? NSNumber).map { $0.doubleValue/1000 }
                        if let reason = event["reason"] as? String { worker.record.error = reason }
                        // Only checkpoint verified or published work, never an in-flight frame.
                        if ["verified","published","failed"].contains(event["event"] as! String) {
                            do {
                                try worker.record.save()
                                if event["event"] as? String == "published" {
                                    JobNotice.progress(input.id,done:worker.record.completed,total:input.total)?.post()
                                }
                            }
                            catch { failure = error; worker.stop.cancel() }
                        }
                    }
                }
            }
        } catch {
            result = nil
            if failure == nil && !worker.stop.cancelled { failure = error }
        }
        gate.sync {
            if let failure {
                worker.record.state = .failed
                worker.record.error = failure.localizedDescription
            } else if let state = result?["state"] as? String, let value = ShortcutRange.State(rawValue:state) {
                worker.record.state = value
                if let error = result?["error"] as? String { worker.record.error = error }
            } else {
                worker.record.state = .cancelled
            }
            do {
                worker.record.etaSeconds = nil
                try worker.record.save()
                JobNotice.finished(input.id,worker.record.state,done:worker.record.completed,total:input.total).post()
                if worker.record.state == .complete {
                    try? FileManager.default.removeItem(at:input.sceneFile)
                    try? FileManager.default.removeItem(at:input.presetFile)
                }
            } catch {
                // The last durable checkpoint will resolve as interrupted.
                JobNotice.finished(input.id,.interrupted,done:worker.record.completed,total:input.total).post()
                NSLog("Mote could not record the final Shortcuts state.")
            }
            worker.lease = nil
            active = nil
        }
    }
}
