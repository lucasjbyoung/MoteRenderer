import SwiftUI

struct VoiceSheet: View {
    @ObservedObject var model: Workspace
    @Environment(\.dismiss) private var dismiss
    @State private var saved: Favourite?
    @State private var allowed = false
    @State private var replacing = false
    @State private var removing = false
    @State private var work: Task<Void,Never>?
    @State private var error: String?
    private let library = VoiceLibrary()

    private var ready: Bool {
        model.source != nil && !model.loading && !model.exploring && !model.checkingFog &&
        model.surfaceDraft == nil && !model.scrubbing && !model.region.active
    }

    private func updateStatus(_ enabled:Bool) {
        do {
            try library.allowStatus(enabled)
            allowed = library.statusAllowed
            error = nil
        } catch { self.error = error.localizedDescription }
    }

    private func save() {
        guard ready, work == nil else { return }
        let scene = model.shot.scene, name = model.title
        let previous = saved?.id
        error = nil
        work = Task {
            defer { work = nil }
            do {
                let favourite = try await Favourite.prepare(scene,name:name)
                try Task.checkCancellation()
                try library.change(favourite,replacing:previous)
                saved = favourite
            } catch {
                if !Task.isCancelled { self.error = error.localizedDescription }
            }
        }
    }

    private func forget() {
        do {
            try library.change(nil,replacing:saved?.id)
            saved = nil
            error = nil
        } catch { self.error = error.localizedDescription }
    }

    private var proof: some View {
        ZStack {
            RoundedRectangle(cornerRadius:8).fill(Theme.canvas)
            if let saved, let image = NSImage(data:saved.proof) {
                Image(nsImage:image).resizable().scaledToFit()
                    .accessibilityLabel("Saved preview of \(saved.name)")
            } else {
                Image(systemName:"photo.on.rectangle.angled").font(.system(size:28))
                    .foregroundStyle(Theme.muted).accessibilityHidden(true)
            }
        }
        .frame(width:156,height:88).clipShape(RoundedRectangle(cornerRadius:8))
    }

    var body: some View {
        VStack(alignment:.leading,spacing:0) {
            HStack(spacing:10) {
                Image(systemName:"waveform").foregroundStyle(Theme.accent).accessibilityHidden(true)
                Text("Siri & Shortcuts").font(.system(size:16,weight:.semibold))
                Spacer()
                Text("ON THIS MAC").font(Theme.section).tracking(1).foregroundStyle(Theme.muted)
            }.padding(.horizontal,20).frame(height:56).background(Theme.bar)
            Rule()
            VStack(alignment:.leading,spacing:14) {
                Text("Favourite preview").font(.headline)
                HStack(spacing:16) {
                    proof
                    VStack(alignment:.leading,spacing:8) {
                        Text(saved?.name ?? "No favourite saved").font(.headline)
                            .lineLimit(1).truncationMode(.middle)
                        Text("Draft  ·  8 samples  ·  up to 512 px").font(Theme.label).foregroundStyle(Theme.subtle)
                        HStack {
                            if work != nil {
                                ProgressView().controlSize(.small)
                                Button("Stop") { work?.cancel() }.accessibilityLabel("Stop preparing preview")
                            } else {
                                Button(saved == nil ? "Use Current Scene" : "Replace…") {
                                    if saved == nil { save() } else { replacing = true }
                                }.disabled(!ready)
                                .keyboardShortcut(.return,modifiers:.command)
                                .help("Save a private copy of the current scene and frame (⌘Return)")
                                if saved != nil {
                                    Button("Remove…") { removing = true }.accessibilityLabel("Remove favourite")
                                }
                            }
                        }
                    }
                    Spacer()
                }
                Text(ready
                     ? "Save a private copy of \(model.title) with its camera and current frame. Later edits won’t change the preview."
                     : "Open a scene and return to its full camera view to save a favourite.")
                    .foregroundStyle(Theme.subtle).lineLimit(3).truncationMode(.middle)
                Text("“Preview my favourite in Mote”").foregroundStyle(Theme.accent).fontWeight(.medium)
                Rule()
                Toggle("Allow render status",isOn:Binding(get:{ allowed },set:updateStatus))
                    .toggleStyle(.switch).font(.headline)
                Text("Report app and Shortcuts range progress without reading out scene names or paths.")
                    .foregroundStyle(Theme.subtle)
                Text("“Check my render in Mote”").foregroundStyle(Theme.accent).fontWeight(.medium)
                if let error {
                    Label(error,systemImage:"exclamationmark.triangle").foregroundStyle(Theme.gold).lineLimit(3)
                }
            }.padding(20)
            Rule()
            HStack {
                Text("Both actions require an unlocked Mac.").font(Theme.label).foregroundStyle(Theme.muted)
                Spacer()
                Button("Done") { dismiss() }.keyboardShortcut(.defaultAction)
                    .disabled(work != nil)
            }.padding(.horizontal,20).frame(height:54).background(Theme.bar)
        }
        .font(Theme.body).foregroundStyle(Theme.text).background(Theme.base)
        .frame(width:500).fixedSize(horizontal:false,vertical:true)
        .onAppear {
            allowed = library.statusAllowed
            do { saved = try library.read() } catch { self.error = error.localizedDescription }
        }
        .onDisappear { work?.cancel() }
        .alert("Replace the saved favourite?",isPresented:$replacing) {
            Button("Cancel",role:.cancel) {}
            Button("Replace",role:.destructive) { save() }
        } message: {
            Text("Replace \(saved?.name ?? "your favourite") with the current view of \(model.title). The original scenes stay unchanged.")
        }
        .alert("Remove the favourite?",isPresented:$removing) {
            Button("Cancel",role:.cancel) {}
            Button("Remove",role:.destructive) { forget() }
        } message: {
            Text("Delete the private copy on this Mac and turn off favourite previews.")
        }
    }
}
