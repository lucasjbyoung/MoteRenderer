import AppIntents
import AppKit

extension AppChecks {
    func shortcutRanges() async throws {
        func url(_ name:String) -> URL { folder.appendingPathComponent(name) }
        func start(_ target:String = "Output",end:Int = 23) async throws -> MoteRenderJob {
            let action = StartMoteRange()
            action.scene = IntentFile(fileURL:url("Drift.mote"))
            action.destination = IntentFile(fileURL:url(target),type:.folder)
            action.preset = "Dailies"
            action.start = 1
            action.end = end
            action.step = 2
            action.retries = 1
            action.keepGoing = true
            return try await action.perform().value!
        }
        func status(_ job:MoteRenderJob,wait:Int = 0) async throws -> MoteRenderJob {
            let action = GetMoteRenderStatus()
            action.job = job
            action.waitSeconds = wait
            return try await action.perform().value!
        }
        func control(_ job:MoteRenderJob,_ command:RangeOperation) async throws -> MoteRenderJob {
            let action = ControlMoteRender()
            action.job = job
            action.command = command
            return try await action.perform().value!
        }
        func frame(_ job:MoteRenderJob,_ number:Int,raw:Bool = false) async throws -> IntentFile {
            let action = GetMoteRenderFrame()
            action.job = job
            action.frame = number
            action.raw = raw
            return try await action.perform().value!
        }
        func sheet(_ job:MoteRenderJob) async throws -> Data {
            let action = GetMoteContactSheet()
            action.job = job
            action.page = 1
            return try await action.perform().value!.data
        }
        func reject(_ label:String,_ body:() async throws -> Void) async throws {
            do { try await body() }
            catch { print("Rejected",label,error.localizedDescription); return }
            throw AppError("Accepted \(label)")
        }
        func firstPublished(_ job:MoteRenderJob) async throws {
            for _ in 0..<1000 {
                let next = try await status(job)
                if next.completed > 0 && next.state == "running" { return }
                try require(next.state == "running","Early \(next.state) \(next.error)")
                try await Task.sleep(for:.milliseconds(10))
            }
            throw AppError("Timed out waiting for first frame")
        }
        let query = RenderJobQuery()
        let voice = VoiceLibrary()
        try voice.allowStatus(true)
        defer { try? voice.allowStatus(false) }
        func spoken(_ state:String) async throws {
            let report = try await CheckMoteProgress().perform().value ?? ""
            try require(report.contains(state) && report.contains("of 12") && !report.contains("Drift") &&
                        !report.contains("Dailies") && !report.contains(folder.path),"Wrong spoken status \(report)")
        }
        let before = try await query.suggestedEntities()
        if !CommandLine.arguments.contains("--restart") {
            try require(before.isEmpty,"Expected empty job list")
            try await reject("outside range") { _ = try await start(end:49) }
            try await reject("linked folder") { _ = try await start("Link") }
            try await reject("read only") { _ = try await start("Locked") }
            let job = try await start()
            try require(job.total == 12 && job.state == "running" && job.step == 2,"Start metadata")
            try await reject("busy") { _ = try await start() }
            try await firstPublished(job)
            _ = try await control(job,.pause)
            let paused = try await status(job,wait:15)
            try require(paused.state == "paused" && paused.completed > 0 && paused.completed < 12,"After frame")
            try await spoken("paused")
            try await sheet(job).write(to:url("partial.png"))
            try await reject("off step") { _ = try await frame(job,2) }
            try await reject("missing frame") { _ = try await frame(job,23) }
            let first = try await frame(job,1)
            try require(first.type == .png && first.filename == "frame-1.png","PNG type")
            try first.data.write(to:url("first.png"))
            print("Paused",paused.completed)
            _ = try await control(job,.resume)
            _ = try await control(job,.cancel)
            let stopped = try await status(job,wait:15)
            try require(stopped.state == "cancelled","Cancel request")
            try require(try await frame(job,1).data == first.data,"Lost published frame")
            _ = try await control(job,.resume)
            try await firstPublished(job)
            print("Leaving active job",job.identifier)
            // The isolated test process now exits with a live worker.
            return
        }
        if CommandLine.arguments.contains("--another-owner") {
            try require(before.count == 1 && before[0].state == "running","Active job discovery")
            try await spoken("running")
            let active = try ShortcutRanges.status(before[0].id)
            try require(CheckMoteProgress.report(workspace:nil,jobs:[active,active]).contains("Choose a job"),
                        "Ambiguous render status")
            try await reject("second owner") { _ = try await control(before[0],.resume) }
            return
        }
        try require(before.count == 1 && before[0].state == "interrupted","Interrupted job discovery")
        try await spoken("interrupted")
        let job = before[0]
        let selected = try await query.entities(for:[UUID(),job.id])
        try require(selected.count == 1 && selected[0].id == job.id,"Entity lookup")
        let output = url("Output/Mote-" + job.identifier)
        let file = output.appendingPathComponent("frame-1/frame.png")
        let first = try Data(contentsOf:url("first.png"))
        let manifest = output.appendingPathComponent("sequence.json")
        let original = try Data(contentsOf:manifest)
        try (original + Data([32])).write(to:manifest,options:.atomic)
        try await reject("replaced range") { _ = try await sheet(job) }
        try original.write(to:manifest,options:.atomic)
        let invalid = Data([1,2,3])
        try invalid.write(to:file,options:.atomic)
        try await reject("altered frame") { _ = try await frame(job,1) }
        _ = try await control(job,.resume)
        let failed = try await status(job,wait:15)
        try require(failed.state == "failed" && failed.error.contains("verification"),"Integrity error \(failed.error)")
        try await spoken("failed")
        try require(try Data(contentsOf:file) == invalid,"Overwrote a changed file")
        try first.write(to:file,options:.atomic)
        let time = ProcessInfo.processInfo.systemUptime
        _ = try await control(job,.resume)
        let result = try await status(job,wait:20)
        let ms = (ProcessInfo.processInfo.systemUptime-time)*1000
        try require(result.state == "complete" && result.completed == 12 && result.percent == 100 &&
                    result.reused >= job.completed && result.failed == 0 && result.error.isEmpty,
                    "Recovery \(result.state) \(result.error)")
        try await spoken("complete")
        try await reject("completed job") { _ = try await control(job,.resume) }
        try await frame(job,23,raw:true).data.write(to:url("last.rgba"))
        try await sheet(job).write(to:url("complete.png"))
        try require(try await frame(job,1).data == first,"First frame changed")
        print("Resumed \(result.reused) reused, \(result.completed) complete, \(String(format:"%.2f",ms)) ms")
    }
}
