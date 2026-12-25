// Only compiled into disposable test clients. Run via tests/private_upgrade.py.
import SwiftUI

var privateUpgradeRestart: Bool {
    Bundle.main.bundleIdentifier?.hasPrefix("com.moterenderer.Mote.PrivateUpgrade.") == true &&
    Bundle.main.object(forInfoDictionaryKey:"MoteProbeRelaunch") as? Bool == true
}

@MainActor func privateUpgrade(_ model: Workspace, _ center: UpdateCenter) async {
    do {
        guard let identifier = Bundle.main.bundleIdentifier,
              identifier.hasPrefix("com.moterenderer.Mote.PrivateUpgrade."),
              let phase = privateUpgradeRestart ? "reopened" : ProcessInfo.processInfo.environment["MOTE_HOP"],
              let build = Int(center.build), (1...3).contains(build) else { throw AppError("Missing test context") }
        func wait(_ ready:()->Bool) async throws {
            let until = Date().addingTimeInterval(35)
            while !ready() {
                if Date() > until { throw AppError("Timed out waiting for \(phase) after \(center.lastEvent)") }
                try await Task.sleep(nanoseconds:25_000_000)
            }
        }
        guard center.failure == nil, center.beta == (build == 2),
              center.scheduled == (build > 1), center.automatic == (build > 1) else {
            throw AppError(center.failure ?? "Update choices did not survive launch")
        }
        model.open(Workspace.example("Studio"))
        try await wait { model.completed != nil || model.error != nil }
        guard let image = model.completed?.image else { throw AppError(model.error ?? "No film") }
        let folder = Bundle.main.bundleURL.deletingLastPathComponent()
        try image.rgba.write(to:folder.appendingPathComponent(phase+".rgba"),options:.withoutOverwriting)
        if phase == "offline" {
            try model.presetLibrary.save(RenderPreset("Upgrade reference",shot:model.shot,fixedSize:true))
        }
        guard model.presetLibrary.saved.count == 1, let item = model.presetLibrary.saved.first,
              item.name == "Upgrade reference", item.matches(model.shot) else { throw AppError("Preset lost") }
        print("Studio",center.version,build,image.width,image.height,image.samples)
        if phase == "final" || phase == "reopened" {
            center.scheduled = false
            UserDefaults.standard.removePersistentDomain(forName:identifier)
        } else if phase != "offline" {
            try await wait { center.canSwitch && model.updateCanRestart }
            center.scheduled = false
            center.changeChannel(build == 1)
            center.scheduled = true
            center.automatic = true
            guard center.scheduled && center.automatic else { throw AppError("Auto installation unavailable") }
            // On first opt-in, wait for Sparkle's own schedule. Later hops
            // explicitly check again without waiting for the normal interval.
            if phase == "missing" {
                guard center.lastCheck == nil else { throw AppError("Unexpected previous check") }
                print("Waiting for automatic first check")
            } else {
                center.runBackgroundCheck()
            }
            try await wait { center.pending || center.lastEvent == "failed" }
            if ["missing","interrupted","corrupt"].contains(phase) {
                try await wait { center.canSwitch || center.pending }
                guard !center.pending && center.lastEvent == "failed" else { throw AppError("Bad archive accepted") }
                center.scheduled = false
                center.changeChannel(false)
            } else {
                guard center.pending && !center.canSwitch && center.lastEvent == "offer \(build+1)" else {
                    throw AppError("Unexpected update state \(center.lastEvent)")
                }
                center.changeChannel(build != 1)
                guard center.beta == (build == 1) else { throw AppError("Changed channel with an update staged") }
            }
        }
        print("Private upgrade PASS",phase)
        fflush(stdout)
        if phase == "restart" {
            guard let install = center.installForTest else { throw AppError("Missing install callback") }
            install()
            return
        }
        if phase == "reopened" {
            guard build == 3 else { throw AppError("Wrong app reopened") }
            try Data(center.version.utf8).write(to:folder.appendingPathComponent("reopened.ok"),options:.atomic)
        }
        NSApp.terminate(nil)
    } catch {
        print("Private upgrade failed",error.localizedDescription)
        fflush(stdout)
        exit(1)
    }
}
