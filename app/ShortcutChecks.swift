import AppIntents
import AppKit

// Only the isolated --app-test launcher runs these checks. Invoke perform() itself
// as well as reading the raw film before display encoding for independent replay.
extension AppChecks {
    func shortcutFrames() async throws {
        let provider = MotePresetNames()
        try require(await provider.defaultResult() == "Draft","Default preset")
        let choices = try await provider.results()
        try require(choices == ["Draft","Balanced","Adaptive","Final","Dailies","Small CPU"],"Preset discovery")
        func url(_ name:String) -> URL { folder.appendingPathComponent(name) }
        func action(_ file:IntentFile,_ name:String,_ time:Double?) -> RenderMoteFrame {
            let action = RenderMoteFrame()
            action.scene = file
            action.preset = name
            action.frame = time
            return action
        }
        let drift = IntentFile(fileURL:url("Drift.mote"))
        let still = IntentFile(data:try Data(contentsOf:url("Studio.mote")),filename:"Studio.mote")
        let cases:[(String,IntentFile,String,Double?)] = [
            ("still",still,"Draft",nil), ("saved",drift,"Small CPU",nil),
            ("fraction",drift,"Dailies",22.5), ("changed",drift,"Dailies",31)
        ]
        for (key,file,preset,time) in cases {
            let start = ProcessInfo.processInfo.systemUptime
            let result = try await action(file,preset,time).perform()
            let duration = (ProcessInfo.processInfo.systemUptime-start)*1000
            guard let output = result.value, output.type == .png else { throw AppError("Missing PNG") }
            print("Intent \(key) \(output.filename) \(String(format:"%.2f",duration)) ms")
            try output.data.write(to:url(key+".png"),options:.withoutOverwriting)
            let progress = Progress(totalUnitCount:0)
            let linear = url(key+".rgba")
            let replay = try await ShortcutFrame.render(file,preset:preset,frame:time,progress:progress) { image in
                try image.rgba.write(to:linear,options:.withoutOverwriting)
            }
            try require(progress.totalUnitCount > 1 && progress.isFinished && replay.data == output.data &&
                        replay.filename == output.filename,"Progress or replay \(key)")
        }
        let wrong = IntentFile(data:still.data,filename:"Studio.blend")
        let malformed = IntentFile(data:Data("{}".utf8),filename:"Bad.mote")
        try FileManager.default.removeItem(at:url("Presets/small.motepreset"))
        for invalid in [action(wrong,"Draft",nil),action(malformed,"Draft",nil),action(still,"Draft",1),
                        action(drift,"Draft",49),action(drift,"Small CPU",nil),action(drift,"Broken",nil)] {
            do { _ = try await invalid.perform() }
            catch { print("Rejected",error.localizedDescription); continue }
            throw AppError("Accepted invalid Shortcut input")
        }
        let cancel = Progress(totalUnitCount:0)
        let observation = cancel.observe(\.completedUnitCount) { value,_ in
            if value.completedUnitCount > 0 { value.cancel() }
        }
        var cancelled = false
        do { _ = try await ShortcutFrame.render(drift,preset:"Dailies",frame:22.5,progress:cancel) }
        catch { cancelled = cancel.isCancelled && !cancel.isFinished }
        observation.invalidate()
        try require(cancelled && cancel.completedUnitCount > 0,"In-flight cancellation")
        try require(app.window == nil && model.source == nil && !model.rendering,"Unexpected gallery launch")
        print("No workspace, live preset lookup, cancellation and PNG replay PASS")
    }
}
