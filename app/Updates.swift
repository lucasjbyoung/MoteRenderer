#if MOTE_SPARKLE
import Sparkle
import SwiftUI

/// Update authority belongs to the packaged application. No scene, preset or
/// renderer interface supplies a URL, key or process to this controller.
@MainActor final class UpdateCenter: NSObject, ObservableObject, SPUUpdaterDelegate {
    private let model: Workspace
    private lazy var controller = SPUStandardUpdaterController(
        startingUpdater:false,updaterDelegate:self,userDriverDelegate:nil)
    private var updater: SPUUpdater { controller.updater }
    private var panel: NSWindow?
    private var postponed: (() -> Void)?
    private var poll: Timer?
    private var started = false
    private let preferences = UserDefaults.standard
    private let betaKey = "MoteReceiveBetas"
    @Published private(set) var beta = false
    @Published private(set) var pending = false
    @Published private(set) var failure: String?
    @Published private(set) var lastEvent = ""
    let build = Bundle.main.object(forInfoDictionaryKey:"CFBundleVersion") as! String
    let version = Bundle.main.object(forInfoDictionaryKey:"CFBundleShortVersionString") as! String

    init(model:Workspace) {
        self.model = model
        super.init()
        beta = preferences.bool(forKey:betaKey)
    }
    func start() {
        guard !started else { return }
        do {
            _ = updater.clearFeedURLFromUserDefaults()
            try updater.start()
            started = true
        } catch { failure = error.localizedDescription }
    }
    var canCheck: Bool { started && updater.canCheckForUpdates && postponed == nil }
    var canSwitch: Bool { canCheck && !pending && !updater.sessionInProgress }
    var scheduled: Bool {
        get { updater.automaticallyChecksForUpdates }
        set {
            if !newValue { automatic = false }
            updater.automaticallyChecksForUpdates = newValue
            objectWillChange.send()
        }
    }
    var automatic: Bool {
        get { updater.automaticallyDownloadsUpdates }
        set {
            updater.automaticallyDownloadsUpdates = newValue && scheduled
            objectWillChange.send()
        }
    }
    var lastCheck: Date? { updater.lastUpdateCheckDate }
    func check() {
        if canCheck { controller.checkForUpdates(nil) }
    }
    func changeChannel(_ enabled: Bool) {
        guard canSwitch, enabled != beta else { return }
        beta = enabled
        preferences.set(enabled,forKey:betaKey)
        // Resetting can initiate a background check on a channel change.
        if scheduled { updater.resetUpdateCycle() }
    }
    func showSettings() {
        if panel == nil {
            let hosting = NSHostingController(rootView:UpdateSettings(center:self))
            let window = NSWindow(contentViewController:hosting)
            window.title = "Settings"
            window.styleMask = [.closable,.titled]
            window.isReleasedWhenClosed = false
            window.center()
            panel = window
        }
        panel?.makeKeyAndOrderFront(nil)
    }
    func allowedChannels(for updater: SPUUpdater) -> Set<String> { beta ? ["beta"] : [] }
    func updater(_ updater: SPUUpdater, shouldProceedWithUpdate item: SUAppcastItem, updateCheck: SPUUpdateCheck) throws {
        guard item.channel == nil || (beta && item.channel == "beta") else {
            throw AppError("This update is outside your selected channel.")
        }
    }
    func updater(_ updater: SPUUpdater, willInstallUpdateOnQuit item: SUAppcastItem,
                 immediateInstallationBlock handler:@escaping () -> Void) -> Bool {
        // Sparkle has already staged an install. Changing channels cannot revoke it.
        pending = true
        #if MOTE_PRIVATE_UPGRADE
        if ProcessInfo.processInfo.environment["MOTE_HOP"] == "restart" {
            installForTest = handler
            return true
        }
        #endif
        return false
    }
    func updater(_ updater: SPUUpdater, shouldPostponeRelaunchForUpdate item: SUAppcastItem,
                 untilInvokingBlock installHandler:@escaping () -> Void) -> Bool {
        delayIfNeeded(installHandler)
    }
    func delayIfNeeded(_ install: @escaping () -> Void) -> Bool {
        guard !model.updateCanRestart else { return false }
        postponed = install
        pending = true
        poll?.invalidate()
        poll = Timer.scheduledTimer(withTimeInterval:0.5,repeats:true) { [weak self] _ in
            Task { @MainActor in self?.resumeIfReady() }
        }
        return true
    }
    private func resumeIfReady() {
        guard let install = postponed, model.updateCanRestart else { return }
        poll?.invalidate()
        poll = nil
        postponed = nil
        install()
    }
    func updater(_ updater: SPUUpdater, didFindValidUpdate item: SUAppcastItem) {
        lastEvent = "offer " + item.versionString
    }
    func updaterDidNotFindUpdate(_ updater: SPUUpdater, error: Error) { lastEvent = "current" }
    func updater(_ updater: SPUUpdater, didAbortWithError error: Error) {
        #if MOTE_PRIVATE_UPGRADE
        print("Check error",(error as NSError).domain,(error as NSError).code,error.localizedDescription)
        #endif
        if lastEvent != "current" { lastEvent = "failed" }
    }

    #if MOTE_PRIVATE_UPGRADE
    private(set) var installForTest: (() -> Void)?
    func runBackgroundCheck() { updater.checkForUpdatesInBackground() }
    #endif

    #if MOTE_UPDATE_CHECKS
    func rehearse(window: NSWindow) async {
        do {
            guard let path = ProcessInfo.processInfo.environment["MOTE_APP_CHECKS"] else { throw AppError("Missing workspace") }
            let folder = URL(fileURLWithPath:path)
            guard started, !beta, !scheduled, !automatic else { throw AppError(failure ?? "Incorrect initial settings") }
            func wait(_ ready:()->Bool) async throws {
                let deadline = Date().addingTimeInterval(20)
                while !ready() {
                    if Date() > deadline { throw AppError("Update check timed out. Last event \(lastEvent)") }
                    try await Task.sleep(nanoseconds:25_000_000)
                }
            }
            // Render a packaged example after moving the .app away from its build.
            model.open(Workspace.example("Studio"))
            try await wait { model.completed != nil || model.error != nil }
            guard let source = model.completed?.image else { throw AppError(model.error ?? "Missing film") }
            try source.rgba.write(to:folder.appendingPathComponent("studio.rgba"))
            print("Studio",source.width,source.height,source.samples)
            model.finishRender()
            try await wait { model.finishing?.busy == false }
            guard model.finishing?.ready == true, model.finishing?.files["frame.rgba"] == source.rgba else {
                throw AppError(model.finishing?.error ?? "Packaged finish failed")
            }
            model.finishing = nil
            try await wait { window.attachedSheet == nil && canSwitch }
            scheduled = true
            automatic = true
            guard scheduled && automatic else { throw AppError("Automatic installation preference unavailable") }
            scheduled = false
            guard !automatic && canCheck else { throw AppError("Manual checks disabled") }
            showSettings()
            for (channel,expected) in [(false,"offer 2"),(true,"offer 3"),(false,"offer 2"),
                                       (false,"current"),(false,"failed"),(false,"failed")] {
                try await wait { canSwitch }
                changeChannel(channel)
                guard UpdateCenter(model:model).beta == channel else { throw AppError("Channel not saved") }
                lastEvent = ""
                updater.checkForUpdateInformation()
                try await wait { !lastEvent.isEmpty && !updater.sessionInProgress }
                print(channel ? "Beta" : "Release",lastEvent)
                guard lastEvent == expected else { throw AppError("Expected \(expected), got \(lastEvent)") }
            }
            guard lastCheck != nil, let view = panel?.contentView else { throw AppError("No last check") }
            try await Task.sleep(nanoseconds:1_100_000_000)
            if let bitmap = view.bitmapImageRepForCachingDisplay(in:view.bounds) {
                view.cacheDisplay(in:view.bounds,to:bitmap)
                try bitmap.representation(using:.png,properties:[:])?.write(to:folder.appendingPathComponent("settings.png"))
            }
            model.live = false
            model.edit { $0.scene["width"] = 320 }
            var resumes = 0
            guard model.modified, delayIfNeeded({ resumes += 1 }), !canSwitch else { throw AppError("Restart not deferred") }
            try await Task.sleep(nanoseconds:600_000_000)
            guard resumes == 0 else { throw AppError("Lost a pending edit") }
            model.undo()
            try await wait { resumes == 1 }
            model.render()
            guard model.rendering, delayIfNeeded({ resumes += 1 }) else { throw AppError("Interrupted render") }
            try await wait { resumes == 2 && !model.rendering }
            let copy = folder.appendingPathComponent("export.rgba")
            model.save(.rgba,to:copy)
            guard model.saving, delayIfNeeded({ resumes += 1 }) else { throw AppError("Interrupted export") }
            try await wait { resumes == 3 && !model.saving }
            guard let film = model.completed?.image, try Data(contentsOf:copy) == film.rgba else {
                throw AppError("Incomplete export")
            }
            preferences.removePersistentDomain(forName:"com.moterenderer.Mote.Rehearsal")
            print("Update rehearsal PASS")
            fflush(stdout)
            NSApp.terminate(nil)
        } catch {
            preferences.removePersistentDomain(forName:"com.moterenderer.Mote.Rehearsal")
            print("Rehearsal failed",error.localizedDescription)
            fflush(stdout)
            exit(1)
        }
    }
    #endif
}

private struct UpdateSettings: View {
    @ObservedObject var center: UpdateCenter
    var body: some View {
        TimelineView(.periodic(from:.now,by:1)) { _ in
            VStack(alignment:.leading,spacing:18) {
                HStack(spacing:12) {
                    Image(nsImage:NSApp.applicationIconImage).resizable().frame(width:50,height:50)
                    VStack(alignment:.leading,spacing:4) {
                        Text("Updates").font(.system(size:18,weight:.semibold))
                        Text("Mote \(center.version)  ·  Build \(center.build)").foregroundStyle(Theme.subtle)
                    }
                    Spacer()
                    Link("Release Notes",destination:URL(string:"https://github.com/lucasjbyoung/MoteRenderer/releases")!)
                }
                VStack(alignment:.leading,spacing:12) {
                    Picker("Channel",selection:Binding(get:{center.beta},set:center.changeChannel)) {
                        Text("Release").tag(false)
                        Text("Beta").tag(true)
                    }.pickerStyle(.segmented).disabled(!center.canSwitch)
                    Text(center.pending ? "An installation is pending. Finish your work and restart before switching channels." :
                            center.beta ? "Receive newer betas and releases. Betas may be less stable." :
                            "Receive stable releases. After a beta, Mote waits for a newer release.")
                        .foregroundStyle(Theme.subtle).fixedSize(horizontal:false,vertical:true)
                    Rule()
                    Toggle("Automatically check for updates",isOn:$center.scheduled)
                    Toggle("Automatically download and install updates",isOn:$center.automatic)
                        .disabled(!center.scheduled)
                }.padding(16).well(12)
                if let failure = center.failure {
                    Text(failure).foregroundStyle(Theme.gold)
                }
                HStack {
                    Text("Last checked " + (center.lastCheck?.formatted(date:.abbreviated,time:.shortened) ?? "—"))
                        .foregroundStyle(Theme.muted)
                    Spacer()
                    Button("Check for Updates…") { center.check() }.disabled(!center.canCheck)
                }
            }.padding(22).frame(width:460).font(Theme.body).foregroundStyle(Theme.text).background(Theme.base)
        }
    }
}
#endif
