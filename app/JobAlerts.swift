import Foundation
import UserNotifications

// Only counts and a fixed state cross into Notification Centre. Never pass
// scene names, paths, errors, preset labels or a thumbnail to the OS.
struct JobNotice {
    let id: UUID
    let message: String
    var identifier:String { "mote.range." + id.uuidString }

    static func progress(_ id:UUID,done:Int,total:Int) -> Self? {
        guard total >= 24, done > 0, done < total, done*4/total > (done-1)*4/total else { return nil }
        return Self(id:id,message:"\(done) of \(total) frames saved.")
    }
    static func finished(_ id:UUID,_ state:ShortcutRange.State,done:Int,total:Int) -> Self {
        Self(id:id,message:"Range \(state.rawValue). \(done) of \(total) frames saved.")
    }
    func post() {
        DispatchQueue.main.async { JobAlerts.shared.send(self) }
    }
}

@MainActor final class JobAlerts: NSObject, ObservableObject, UNUserNotificationCenterDelegate {
    static let shared = JobAlerts()
    private let key = "NotifyAboutRenderRanges"
    private let testing = CommandLine.arguments.contains("--app-test")
    @Published private(set) var enabled = false
    @Published private(set) var asking = false
    @Published private(set) var problem:String?
    private var pending: [JobNotice] = []
    private var delivering = false
    private(set) var recorded:[UNNotificationRequest] = []

    func install() {
        guard !testing else { return }
        enabled = UserDefaults.standard.bool(forKey:key)
        UNUserNotificationCenter.current().delegate = self
    }

    func set(_ value:Bool) async {
        guard !asking else { return }
        problem = nil
        if testing { enabled = value; return }
        let center = UNUserNotificationCenter.current()
        if value {
            asking = true
            defer { asking = false }
            do {
                enabled = try await center.requestAuthorization(options:[.alert])
                if !enabled { problem = "Allow notifications for Mote in System Settings, then try again." }
            } catch {
                enabled = false
                problem = "macOS could not enable notifications. Check System Settings."
            }
        } else {
            enabled = false
            pending.removeAll()
            let messages = await center.deliveredNotifications()
            center.removeDeliveredNotifications(withIdentifiers:messages.map(\.request.identifier)
                .filter { $0.hasPrefix("mote.range.") })
        }
        UserDefaults.standard.set(enabled,forKey:key)
    }

    func send(_ notice:JobNotice) {
        guard enabled else { return }
        pending.append(notice)
        guard !delivering else { return }
        delivering = true
        Task {
            defer { delivering = false }
            while enabled, !pending.isEmpty {
                let next = pending.removeFirst()
                let content = UNMutableNotificationContent()
                content.title = "Mote Render Jobs"
                content.body = next.message
                let request = UNNotificationRequest(identifier:next.identifier,content:content,trigger:nil)
                if testing { recorded.append(request); continue }
                let center = UNUserNotificationCenter.current()
                let status = await center.notificationSettings().authorizationStatus
                guard enabled else { break }
                if status == .denied {
                    enabled = false
                    pending.removeAll()
                    UserDefaults.standard.set(false,forKey:key)
                    problem = "Notifications are off in System Settings."
                    break
                }
                do { try await center.add(request) }
                catch { problem = "macOS could not deliver a render notification." }
            }
        }
    }

    nonisolated func userNotificationCenter(_ center:UNUserNotificationCenter,
        willPresent notification:UNNotification,withCompletionHandler completion:@escaping (UNNotificationPresentationOptions)->Void) {
        completion([.banner,.list])
    }
}
