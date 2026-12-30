import AppIntents
import SwiftUI

struct JobsSheet: View {
    @ObservedObject var model:Workspace
    @ObservedObject private var alerts = JobAlerts.shared
    @Environment(\.dismiss) private var dismiss
    @State private var jobs:[ShortcutRange] = []
    @State private var active: UUID?
    @State private var loading = true
    @State private var busy = false
    @State private var error:String?
    @State private var selected:ShortcutRange?
    @State private var cancelling = false
    @State private var confirming = false

    private func refresh() async {
        do {
            let next = try await Task.detached { try ShortcutRanges.recent() }.value
            jobs = next
            active = ShortcutRanges.current
        } catch { self.error = error.localizedDescription }
        loading = false
    }

    private func control(_ job:ShortcutRange,_ operation:RangeOperation) {
        do {
            error = nil
            _ = try ShortcutRanges.control(job.id,operation)
            Task { await refresh() }
        } catch { self.error = error.localizedDescription }
    }

    private func save(_ job:ShortcutRange) {
        let panel = NSSavePanel()
        panel.allowedContentTypes = [.json]
        panel.nameFieldStringValue = "Range \(job.request.start)–\(job.request.end).json"
        panel.message = "Save frame numbers, retries and the preset name. Supply a scene and destination each time."
        guard panel.runModal() == .OK, let url = panel.url else { return }
        do { try RangeWorkflow(job).encoded().write(to:url,options:.atomic); error = nil }
        catch { self.error = error.localizedDescription }
    }

    private func reveal(_ job:ShortcutRange) {
        do {
            try job.withOutput { NSWorkspace.shared.activateFileViewerSelecting([$0]) }
            error = nil
        } catch { self.error = error.localizedDescription }
    }

    private func start(example:Bool) {
        guard !busy, active == nil, example || model.canRenderRange else { return }
        let url:URL
        if example { url = RangeWorkflow.example }
        else {
            let panel = NSOpenPanel()
            panel.allowedContentTypes = [.json]
            panel.message = "Choose a Mote workflow for the current animation."
            guard panel.runModal() == .OK, let file = panel.url else { return }
            url = file
        }
        let snapshot = model.shot.scene, title = model.title
        busy = true
        error = nil
        Task {
            defer { busy = false }
            do {
                let plan = try await Task.detached { () throws -> RangeSubmission in
                    let settings = try RangeWorkflow(IntentFile(fileURL:url,type:.json))
                    let scene = example ? IntentFile(fileURL:Workspace.example("Drift"))
                        : IntentFile(data:try JSONSerialization.data(withJSONObject:snapshot,options:.sortedKeys),
                                     filename:title+".mote")
                    return try RangeSubmission(scene,preset:settings.preset,request:settings.request)
                }.value
                let panel = NSOpenPanel()
                panel.canChooseDirectories = true
                panel.canChooseFiles = false
                panel.canCreateDirectories = true
                panel.prompt = "Start Render"
                let r = plan.request
                panel.message = "\(example ? "Drift" : title) · \(plan.item.name) · \(r.start)–\(r.end) by \(r.step)\n\(plan.summary). Mote will create a new folder."
                guard panel.runModal() == .OK, let parent = panel.url else { return }
                _ = try await Task.detached { try plan.submit(IntentFile(fileURL:parent,type:.folder)) }.value
                await refresh()
            } catch { self.error = error.localizedDescription }
        }
    }

    private func row(_ job:ShortcutRange) -> some View {
        let colour = job.state == .complete ? Theme.green : job.state.active ? Theme.accent : Theme.gold
        let request = job.request
        let state = job.state.rawValue.capitalized
        return VStack(alignment:.leading,spacing:10) {
            HStack(spacing:10) {
                Image(systemName:"film").foregroundStyle(colour)
                Text(job.name).font(.headline).lineLimit(1).truncationMode(.middle)
                Text(job.id.uuidString.prefix(6)).font(.caption.monospaced()).foregroundStyle(Theme.muted)
                Spacer()
                Text(state).foregroundStyle(colour).fontWeight(.medium)
                Text("\(job.completed) / \(job.total)").monospacedDigit()
            }
            ProgressView(value:Double(job.completed),total:Double(max(1,job.total)))
                .tint(colour).accessibilityLabel("Frames saved")
            HStack(spacing:10) {
                Text("\(job.preset)  ·  \(request.start)–\(request.end) by \(request.step)")
                    .lineLimit(1).truncationMode(.middle)
                if job.state.active, let eta = job.etaSeconds, eta.isFinite, eta > 0 {
                    Text("~\(Int(ceil(min(eta,31536000))))s left").monospacedDigit()
                } else if job.reused > 0 { Text("\(job.reused) reused") }
                Spacer()
                if job.state.active {
                    if active == job.id {
                        Button("Pause") { control(job,.pause) }.disabled(job.state != .running)
                            .help("Pause after the current frame")
                        Button("Cancel…") { selected = job; cancelling = true }.disabled(job.state == .cancelling)
                    } else { Text("In another copy of Mote") }
                } else if job.state != .complete {
                    Button("Resume…") { selected = job; confirming = true }.disabled(active != nil)
                }
                Button("Show in Finder") { reveal(job) }
                Button("Save Workflow…") { save(job) }
            }.font(Theme.label).foregroundStyle(Theme.subtle).controlSize(.small)
            if job.state == .interrupted {
                Text("Stopped before the final update. Resume to verify the saved frames.")
                    .font(Theme.label).foregroundStyle(Theme.gold)
            } else if !job.error.isEmpty {
                Text(job.error).font(Theme.label).foregroundStyle(Theme.gold).textSelection(.enabled)
            }
        }.padding(15).background(Theme.field,in:RoundedRectangle(cornerRadius:10))
    }

    var body: some View {
        VStack(spacing:0) {
            HStack(spacing:10) {
                Image(systemName:"film.stack").foregroundStyle(Theme.accent)
                Text("Render Jobs").font(.system(size:16,weight:.semibold))
                Spacer()
                Button("Drift Review…") { start(example:true) }
                    .help("Render all 48 frames of the bundled particle example")
                Button("Run Workflow…") { start(example:false) }.disabled(!model.canRenderRange)
                    .help("Open an animated scene and choose a workflow JSON file")
            }.disabled(busy || active != nil || loading).padding(.horizontal,18).frame(height:58).background(Theme.bar)
            Rule()
            VStack(alignment:.leading,spacing:12) {
                Text("Workflows and Shortcuts on this Mac").font(.headline)
                if loading { ProgressView().frame(maxWidth:.infinity,maxHeight:.infinity) }
                else if jobs.isEmpty {
                    VStack(spacing:12) {
                        Image(systemName:"film").font(.system(size:30)).foregroundStyle(Theme.accent)
                        Text("No render jobs yet").font(.headline)
                        Text("Try Drift Review, or open an animation to run a saved workflow.")
                            .foregroundStyle(Theme.subtle)
                    }.frame(maxWidth:.infinity,maxHeight:.infinity)
                } else {
                    ScrollView {
                        LazyVStack(spacing:10) {
                            ForEach(jobs,id:\.id) { row($0) }
                        }.padding(.trailing,6)
                    }
                }
                if let message = error ?? alerts.problem {
                    Text(message).foregroundStyle(Theme.gold).lineLimit(3).textSelection(.enabled)
                }
                if busy { ProgressView("Preparing workflow…").controlSize(.small) }
            }.padding(18).frame(height:304)
            Rule()
            HStack(spacing:12) {
                Toggle("Range notifications",isOn:Binding(get:{ alerts.enabled },set:{ new in
                    Task { await alerts.set(new) }
                })).toggleStyle(.switch).disabled(alerts.asking)
                Text("Updates for long ranges and a final status. No scene names.")
                    .font(Theme.label).foregroundStyle(Theme.subtle)
                Spacer()
                Button("Done") { dismiss() }.keyboardShortcut(.defaultAction).disabled(busy || alerts.asking)
            }.padding(.horizontal,18).frame(height:58).background(Theme.bar)
        }.frame(width:680).interactiveDismissDisabled(busy || alerts.asking)
        .font(Theme.body).foregroundStyle(Theme.text).background(Theme.base)
        .task {
            while !Task.isCancelled {
                await refresh()
                try? await Task.sleep(for:.seconds(1))
            }
        }
        .alert("Cancel the current frame?",isPresented:$cancelling) {
            Button("Keep Rendering",role:.cancel) {}
            Button("Cancel Job",role:.destructive) { if let job = selected { control(job,.cancel) } }
        } message: { Text("Saved frames are safe. You can resume the job later.") }
        .alert("Resume \(selected?.name ?? "this job")?",isPresented:$confirming) {
            Button("Cancel",role:.cancel) {}
            Button("Resume") { if let job = selected { control(job,.resume) } }
        } message: {
            Text("Verify up to \(selected?.total ?? 0) frames and render any gaps using the original scene and saved settings.")
        }
    }
}
