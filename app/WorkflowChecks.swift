import AppKit
import AppIntents

extension AppChecks {
    func checkWorkflowJobs() async throws {
        let args = CommandLine.arguments
        let destination = IntentFile(fileURL:folder.appendingPathComponent("Output"),type:.folder)
        let alerts = JobAlerts.shared
        try require(!alerts.enabled && alerts.recorded.isEmpty,"Expected isolated notification settings")
        let workflow = try RangeWorkflow(IntentFile(fileURL:RangeWorkflow.example))
        let id:UUID
        let initial:Int
        let time = ProcessInfo.processInfo.systemUptime
        await alerts.set(true)
        if args.contains("--restart") {
            let jobs = try ShortcutRanges.recent()
            let stalled = args.contains("--stall")
            guard let job = jobs.first else { throw AppError("Missing job") }
            try require(jobs.count == 1 && job.state == (stalled ? .paused : .interrupted),"Job recovery state")
            let restored = try RangeWorkflow(job).encoded()
            try require(try restored == workflow.encoded(),"Saved workflow changed")
            initial = job.completed
            id = job.id
            _ = try ShortcutRanges.control(id,.resume)
            if stalled {
                // The parent owns this test-only subprocess. It will suspend
                // and terminate the process during the middle of the shot.
                try await wait("test process interruption") { ShortcutRanges.current == nil }
                throw AppError("The test parent did not interrupt this worker")
            }
            try await wait("verified gap recovery") { ShortcutRanges.current == nil }
        } else {
            let input = IntentFile(fileURL:folder.appendingPathComponent("Drift.mote"))
            let plan = try RangeSubmission(input,preset:workflow.preset,request:workflow.request)
            try require(plan.count == 48 && plan.needsConfirmation,"Missing cost confirmation")
            initial = 0
            let job = try plan.submit(destination)
            id = job.id
            try await wait("first five saved frames") {
                (try? ShortcutRanges.status(id).completed) ?? 0 >= 5
            }
            try await withCheckedThrowingContinuation { (reply:CheckedContinuation<Void,Error>) in
                do { try ShortcutRanges.pauseForQuit(id) { reply.resume() } }
                catch { reply.resume(throwing:error) }
            }
            do { _ = try ShortcutRanges.control(id,.resume) }
            catch { print("Quit gate blocked a second submission") }
            try require(ShortcutRanges.current == nil,"Submission during quit")
        }
        let saved = try ShortcutRanges.status(id)
        if args.contains("--restart") {
            try require(saved.state == .complete && saved.completed == 48 && saved.reused >= initial &&
                        saved.reused < 48 && initial >= 12,"Replayed a verified frame or lost a checkpoint")
        } else {
            try require(saved.state == .paused && saved.completed >= 5 && saved.completed < 12,"Pause on quit")
        }
        try await wait("final notification") {
            alerts.recorded.last?.content.body.contains("Range \(saved.state.rawValue).") == true
        }
        let notices = alerts.recorded
        let targets = [12,24,36].filter { $0 > saved.reused && $0 < saved.completed }
        let bodies = targets.map { "\($0) of 48 frames saved." } +
            ["Range \(saved.state.rawValue). \(saved.completed) of 48 frames saved."]
        try require(notices.map(\.content.body) == bodies &&
                    notices.allSatisfy { $0.identifier == "mote.range." + id.uuidString &&
                        $0.content.title == "Mote Render Jobs" && $0.content.userInfo.isEmpty },
                    "Incorrect notification \(notices.map(\.content.body))")
        await alerts.set(false)
        alerts.send(JobNotice.finished(id,.failed,done:0,total:48))
        try await Task.sleep(for:.milliseconds(20))
        try require(alerts.recorded.count == notices.count,"Ignored alert opt-out")
        let ms = (ProcessInfo.processInfo.systemUptime-time)*1000
        print("Workflow \(saved.state.rawValue) \(saved.completed) of 48, \(saved.reused) reused, \(notices.count) alerts, \(String(format:"%.2f",ms)) ms")
    }

    func checkJobsSheet() async throws {
        let old = model.completed?.image.rgba
        let scene = IntentFile(data:try JSONSerialization.data(withJSONObject:model.shot.scene),filename:"Drift.mote")
        let destination = IntentFile(fileURL:folder,type:.folder)
        let small = RunMoteWorkflow()
        small.scene = scene
        small.workflow = IntentFile(data:Data(#"{"preset":"Draft","start":1,"end":10,"step":3,"retries":0,"keep_going":true}"#.utf8),
                                    filename:"Review.json",type:.json)
        small.destination = destination
        guard let job = try await small.perform().value else { throw AppError("Missing workflow job") }
        try await wait("short workflow") { ShortcutRanges.current == nil }
        let short = try ShortcutRanges.status(job.id)
        try require(short.completed == 4 && short.state == .complete && short.request.keepGoing,"Workflow arguments")
        let workflow = try RangeWorkflow(IntentFile(fileURL:RangeWorkflow.example))
        let plan = try RangeSubmission(scene,preset:workflow.preset,request:workflow.request)
        let long = try plan.submit(destination)
        try await wait("rendering workflow") { ((try? ShortcutRanges.status(long.id).completed) ?? 0) >= 18 }
        _ = try ShortcutRanges.control(long.id,.pause)
        try await wait("pause workflow") { ShortcutRanges.current == nil }
        let paused = try ShortcutRanges.status(long.id)
        try require(paused.state == .paused && paused.completed < 48,"Paused workflow")
        let key = NSEvent.keyEvent(with:.keyDown,location:.zero,modifierFlags:[.command,.shift],
            timestamp:ProcessInfo.processInfo.systemUptime,windowNumber:app.window.windowNumber,context:nil,
            characters:"J",charactersIgnoringModifiers:"J",isARepeat:false,keyCode:38)!
        try require(NSApp.mainMenu?.performKeyEquivalent(with:key) == true,"Render Jobs shortcut")
        try await wait("render jobs sheet") { model.jobsSheet && app.window.attachedSheet != nil }
        try await Task.sleep(for:.milliseconds(500))
        guard let sheet = app.window.attachedSheet else { throw AppError("Missing Render Jobs window") }
        try await mark("Jobs \(sheet.windowNumber)")
        model.jobsSheet = false
        try await wait("close jobs sheet") { app.window.attachedSheet == nil }
        try require(model.completed?.image.rgba == old && JobAlerts.shared.recorded.isEmpty,"Workspace or opt-in changed")
        print("Workflow action, paired jobs, keyboard and untouched workspace PASS")
    }
}
