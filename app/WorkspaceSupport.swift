import SwiftUI
import Metal

// Static links only. No report, query, scene or other context is transmitted.
enum SupportDestination:String,CaseIterable {
    case bug = "Report a Bug…", feedback = "Send Feedback…", security = "Report a Security Issue…"
    var url:URL {
        switch self {
        case .bug:return URL(string:"https://github.com/lucasjbyoung/MoteRenderer/issues/new?template=01-bug.yml")!
        case .feedback:return URL(string:"https://theroadmapai.com/r/moterenderer")!
        case .security:return URL(string:"https://github.com/lucasjbyoung/MoteRenderer/security/advisories/new")!
        }
    }
}

struct GuideButton:View {
    let topic:String
    static func link(_ topic:String) -> URL {
        URL(string:"#"+topic,relativeTo:AppDelegate.guideSite)!.absoluteURL
    }
    var body:some View {
        Button { NSWorkspace.shared.open(Self.link(topic)) } label: {
            Image(systemName:"questionmark.circle").font(.system(size:13))
                .foregroundStyle(Theme.muted).frame(width:20,height:22).contentShape(Rectangle())
        }.buttonStyle(.plain).help("Open this topic in the online User Guide")
            .accessibilityLabel("Guide · " + topic.replacingOccurrences(of:"-",with:" "))
    }
}

// Strictly bounded, memory-only event list. Never interpolate error strings,
// source names, labels, paths, URLs, machine identifiers or scene contents.
final class ActivityLog {
    private let started = ProcessInfo.processInfo.systemUptime
    static let phases:Set<String> = ["Opening scene","Scene opened","Open failed","Preparing","Rendering",
        "Finishing","Render complete","Region complete","Render failed","Cancelling","Cancelled","Scrubbing",
        "Settings changed","Operation failed","Scene organisation changed","Output saved","Region ready",
        "Full frame","Draw a region","Ready","Release to render"]
    private(set) var events = [String]()
    func record(_ phase:String) {
        guard Self.phases.contains(phase) else { return }
        let elapsed = ProcessInfo.processInfo.systemUptime-started
        events.append(String(format:"+%.2f s   ",elapsed) + phase)
        if events.count > 100 { events.removeFirst() }
    }
}

enum SupportReport:String,CaseIterable {
    case system = "System Info", settings = "Render Settings", log = "Debug Log"
    var command:String { "Copy " + rawValue }
    func text(_ model:Workspace) -> String {
        let app = Bundle.main
        let version = app.object(forInfoDictionaryKey:"CFBundleShortVersionString") as? String ?? "development"
        let build = app.object(forInfoDictionaryKey:"CFBundleVersion") as? String ?? "local"
        let header = "Mote \(version) · build \(build)"
        switch self {
        case .system:
            let os = ProcessInfo.processInfo
            let screen = model.documentWindow?.frame.size ?? .zero
            let rt = MTLCreateSystemDefaultDevice()?.supportsRaytracing == true
            return [header,"macOS " + os.operatingSystemVersionString,
                "\(model.deviceName) · \(os.physicalMemory >> 30) GiB · \(os.processorCount) logical CPUs",
                "Metal ray tracing  \(rt ? "available" : "unavailable")",
                "Window  \(Int(screen.width)) × \(Int(screen.height)) pt",
                "OpenUSD helper  \(Workspace.hasUSD ? "present" : "absent")",
                "EXR writer  \(MREngine.hasEXR() ? "present" : "absent")"].joined(separator:"\n")
        case .settings:
            let settings = model.shot.settings
            var lines = [header,"Current render settings"]
            for key in ["width","height","backend","spp","seed","seed_mode","depth","roulette","sampler",
                        "filter","filter_radius","hit_order","light_sampling","noise_permille","min_spp",
                        "pilot_spp","aovs","format"] {
                if let value = settings[key] { lines.append("\(key)  \(value)") }
            }
            if let last = model.completed {
                lines += ["","Last full render",TimingReport(last,device:model.deviceName,output:model.lastOutput).text]
            }
            return lines.joined(separator:"\n")
        case .log:
            return ([header,"Workspace events · elapsed from launch"] + model.activity.events).joined(separator:"\n")
        }
    }
    static func copy(_ text:String,to board:NSPasteboard = .general) -> Bool {
        board.clearContents()
        return board.setString(text,forType:.string)
    }
}

struct SupportSheet: View {
    @ObservedObject var model:Workspace
    @State private var mode = SupportReport.system
    @State private var preview = ""
    @State private var copied = false
    func refresh() { preview = mode.text(model); copied = false }
    var body:some View {
        VStack(alignment:.leading,spacing:14) {
            HStack {
                Image(systemName:"stethoscope").foregroundStyle(Theme.accent)
                Text("Support & Diagnostics").font(.headline)
                GuideButton(topic:"support")
                Spacer()
                Button("Refresh",action:refresh)
            }
            Picker("Report",selection:$mode) {
                ForEach(SupportReport.allCases,id:\.self) { Text($0.rawValue).tag($0) }
            }.pickerStyle(.segmented).labelsHidden()
            ScrollView {
                Text(preview).font(.system(size:12,design:.monospaced)).lineSpacing(4)
                    .textSelection(.enabled).padding(15).frame(maxWidth:.infinity,alignment:.leading)
            }.frame(height:216).background(Theme.canvas,in:RoundedRectangle(cornerRadius:8))
            Text("Review before sharing. Nothing is sent automatically. The debug log keeps the last 100 workspace events in memory and clears when Mote quits.")
                .font(Theme.label).foregroundStyle(Theme.subtle).fixedSize(horizontal:false,vertical:true)
            HStack {
                Button("Report a Bug…") { NSWorkspace.shared.open(SupportDestination.bug.url) }.help("Open a public GitHub issue form")
                Button("Send Feedback…") { NSWorkspace.shared.open(SupportDestination.feedback.url) }
                Spacer()
                Button(copied ? "Copied" : mode.command) { copied = SupportReport.copy(preview) }
                Button("Done") { model.supportSheet = false }.keyboardShortcut(.defaultAction)
            }
        }.padding(22).frame(width:612).foregroundStyle(Theme.text).background(Theme.base)
            .onAppear { refresh() }.onChange(of:mode) { refresh() }
    }
}

enum WorkspaceSize:String,CaseIterable {
    case compact = "Compact", standard = "Standard", large = "Large"
    var size:NSSize {
        switch self {
        case .compact:return NSSize(width:880,height:620)
        case .standard:return NSSize(width:1180,height:760)
        case .large:return NSSize(width:1410,height:910)
        }
    }
}

extension AppDelegate:NSMenuDelegate {
    func menuNeedsUpdate(_ menu:NSMenu) {
        guard menu === recentMenu else { return }
        menu.removeAllItems()
        let urls = Array(model.recents.prefix(10))
        for url in urls {
            let duplicate = urls.contains { $0 != url && $0.lastPathComponent == url.lastPathComponent }
            let title = duplicate ? url.lastPathComponent+" — "+url.deletingLastPathComponent().lastPathComponent : url.lastPathComponent
            let item = menu.addItem(withTitle:title,action:#selector(reopenScene(_:)),keyEquivalent:"")
            item.representedObject = url
            item.toolTip = url.path
            item.target = self
        }
        if urls.isEmpty { menu.addItem(withTitle:"No Recent Scenes",action:nil,keyEquivalent:"") }
        menu.addItem(.separator())
        menu.addItem(withTitle:"Clear Menu",action:#selector(clearRecentScenes),keyEquivalent:"").target = self
    }
    @objc func reopenScene(_ sender:NSMenuItem) {
        if let url = sender.representedObject as? URL { model.open(url) }
    }
    @objc func clearRecentScenes() { model.clearRecentScenes() }
    @objc func findScene() {
        model.showLeft = true
        model.findRequest += 1
    }
    @objc func replaceScene() { model.organiser = OrganiserRequest() }
    @objc func organiseScene() { model.organiser = OrganiserRequest(plan:BatchPlan(action:.folder)) }
    @objc func showSupport() { model.supportSheet = true }
    @objc func openSupport(_ sender:NSMenuItem) {
        if let destination = SupportDestination(rawValue:sender.title) { NSWorkspace.shared.open(destination.url) }
    }
    @objc func copyReport(_ sender:NSMenuItem) {
        if let report = SupportReport.allCases.first(where:{ $0.command == sender.title }),
           !SupportReport.copy(report.text(model)) { NSSound.beep() }
    }
    @objc func resizeWorkspace(_ sender:NSMenuItem) {
        guard let preset = WorkspaceSize(rawValue:sender.title),let screen = window.screen else { return }
        var frame = window.frame
        let top = frame.maxY
        frame.size.width = min(screen.visibleFrame.width,preset.size.width)
        frame.size.height = min(screen.visibleFrame.height,preset.size.height)
        frame.origin.y = top-frame.height
        frame.origin.x = max(screen.visibleFrame.minX,min(frame.minX,screen.visibleFrame.maxX-frame.width))
        frame.origin.y = max(screen.visibleFrame.minY,min(frame.minY,screen.visibleFrame.maxY-frame.height))
        window.setFrame(frame,display:true,animate:!model.testing)
    }
    func adaptWorkspace() {
        guard let window else { return }
        let compact = window.frame.width < 1060
        if model.compact != compact { model.compact = compact }
    }
}
