import SwiftUI

private struct Header: View {
    @ObservedObject var model: Workspace
    @Environment(\.colorScheme) var scheme
    @State private var hover = false
    var body: some View {
        HStack(spacing:12) {
            HStack(spacing:7) {
                BadgeMark()
                Text("Mote").font(.system(size:17,weight:.semibold))
            }.padding(.trailing,6)
            VerticalRule().frame(height:20)
            HStack(spacing:4) {
                Tool("sidebar.left","Toggle scene outline (⌘1)") { model.toggleLeft() }
                Tool("folder","Open scene (⌘O)") { model.choose() }
            }
            Spacer()
            Tool("sidebar.right","Toggle inspector (⌘2)") { model.toggleRight() }
            VerticalRule().frame(height:20)
            Menu {
                if model.region.active {
                    ForEach([Output.png,.exr,.rgba],id:\.self) { type in
                        Button("Region · "+type.label+"…") { model.export(type,regionOnly:true) }
                            .disabled(model.region.result == nil || (type == .exr && !MREngine.hasEXR()))
                    }
                    Divider()
                    Text("Full frame")
                }
                Button("Finish with Blender…") { model.finishRender() }.disabled(!model.canFinish)
                Button("Image Sequence…") { model.chooseSequence() }.disabled(model.loading)
                Button("Movie…") { model.chooseMovie() }.disabled(model.loading)
                Button("Render Set…") { model.exportSet() }.disabled(model.completed == nil)
                if model.shot.animation != nil {
                    Button("Render Range…") { model.showingRange = true }.disabled(!model.canRenderRange)
                }
                Divider()
                ForEach([Output.png,.exr,.rgba,.mote],id:\.self) { type in
                    if type == .mote { Divider() }
                    Button(type.label + "…") { model.export(type) }
                        .disabled(type == .mote ? model.source == nil :
                                    model.completed == nil || (type == .exr && !MREngine.hasEXR()))
                }
                Button("glTF scene…") { model.exportScene(.gltf) }.disabled(!model.canExportScene)
                Button("OBJ scene…") { model.exportScene(.obj) }.disabled(!model.canExportScene)
                Button("PLY or STL mesh…") { model.exportScene(.mesh) }.disabled(!model.canExportScene)
                if Workspace.hasUSD {
                    Button("USD scene…") { model.exportUSD() }.disabled(!model.canExportUSD)
                }
            } label: {
                HStack(spacing:7) {
                    Image(systemName:"square.and.arrow.up")
                    Text("Export").font(.system(size:13,weight:.medium))
                    Image(systemName:"chevron.down").font(.system(size:9,weight:.semibold))
                }.padding(.horizontal,12).frame(height:31).well(8)
            }.flatMenu().disabled(model.saving).help("Export an image, animation or scene")
            Button {
                if model.rendering { model.cancel() } else { model.render() }
            } label: {
                HStack(spacing:7) {
                    Image(systemName:model.rendering ? "stop.fill" : "play.fill").font(.system(size:11))
                    Text(model.rendering ? "Cancel" : model.exploring ? "Set & Render" : model.region.active ? "Render Region" : "Render").font(.system(size:13,weight:.semibold))
                }.foregroundStyle(scheme == .dark ? Color.black.opacity(0.85) : .white)
                .frame(width:model.region.active ? 144 : model.exploring ? 126 : 104,height:32)
                .background(Theme.accent.gradient,in:RoundedRectangle(cornerRadius:8))
                .brightness(hover ? 0.055 : 0)
            }.buttonStyle(.plain).disabled(model.loading || model.source == nil || model.phase == "Cancelling" || (!model.rendering && model.region.active && (model.region.box == nil || model.regionProblem != nil)) || model.exploring && model.viewPose == nil)
                .onHover { hover = $0 }.help(model.rendering ? "Cancel render (Esc)" : "Render (⌘R)")
        }
        .padding(.leading,88).padding(.trailing,16).frame(height:56).background(Theme.bar)
        .overlay {
            Menu {
                Button("Open Scene…") { model.choose() }
                if model.importReport != nil, let url = model.source {
                    Button("Reimport "+(ModelImport.formats[url.pathExtension.lowercased()] ?? "Model")+"…") { model.open(url) }
                }
                if !model.recents.isEmpty {
                    Divider()
                    ForEach(model.recents.prefix(10),id:\.self) { url in
                        Button(url.lastPathComponent) { model.open(url) }.help(url.path)
                    }
                }
                Divider()
                ForEach(Workspace.gallery,id:\.self) { name in
                    Button(name) { model.open(Workspace.example(name)) }
                }
                Menu("Studies") {
                    ForEach(Workspace.studies,id:\.self) { name in
                        Button(name) { model.open(Workspace.example(name)) }
                    }
                }
            } label: {
                HStack(spacing:7) {
                    Image(systemName:"cube").foregroundStyle(Theme.muted)
                    Text(model.title).font(.system(size:14,weight:.semibold))
                        .lineLimit(1).truncationMode(.middle).frame(maxWidth:model.compact ? 106 : 230)
                        .fixedSize(horizontal:false,vertical:true)
                    if model.modified { Circle().fill(Theme.accent).frame(width:6,height:6).help("Unsaved scene edits") }
                    Image(systemName:"chevron.down").font(.system(size:9,weight:.bold)).foregroundStyle(Theme.muted)
                }
            }.flatMenu().offset(x:model.compact ? -63 : 0).help("Open a recent scene or example")
        }
    }
}

private struct ViewControls: View {
    @ObservedObject var model: Workspace
    @State private var adjust = false
    var body: some View {
        HStack(spacing:7) {
            if model.region.active {
                RegionControls(model:model).buttonStyle(.plain).font(Theme.label)
            } else {
            Menu {
                ForEach(Pass.allCases) { pass in
                    Button { model.pass = pass; model.comparing = false } label: {
                        if model.pass == pass { Label(pass.title,systemImage:"checkmark") }
                        else { Text(pass.title) }
                    }.disabled(pass != .beauty && (model.rendering || model.frame?.geometry == nil))
                }
            } label: {
                HStack(spacing:8) {
                    Image(systemName:"square.3.layers.3d").foregroundStyle(Theme.accent)
                    Text(model.pass.title).font(Theme.label)
                    Image(systemName:"chevron.down").font(.system(size:9,weight:.semibold)).foregroundStyle(Theme.muted)
                }.padding(.horizontal,10).frame(height:27).well()
            }.flatMenu().help("View a render pass")
            Tool("rectangle.split.2x1","Compare with the previous render",on:model.comparing) {
                model.comparing.toggle(); model.split = 0.5
            }.disabled(!model.canCompare)
            Tool("viewfinder","Render Region (⌘5)") { model.toggleRegion() }
                .disabled(!model.canStartRegion)
            }
            VerticalRule().frame(height:17)
            Button { adjust.toggle() } label: {
                HStack(spacing:6) {
                    Image(systemName:"sun.max").font(.system(size:14))
                    if !model.compact { Text(String(format:"%+.1f EV",model.exposure)).font(Theme.label.monospacedDigit()) }
                }.foregroundStyle(model.exposure == 0 ? Theme.subtle : Theme.accent)
            }.buttonStyle(.plain).disabled(model.pass != .beauty).help(String(format:"Display exposure · %+.1f EV",model.exposure)).accessibilityLabel("Display exposure")
                .popover(isPresented:$adjust,arrowEdge:.bottom) {
                    VStack(alignment:.leading,spacing:10) {
                        HStack {
                            Text("Display exposure").font(.headline)
                            Spacer()
                            Button("Reset") { model.exposure = 0 }.buttonStyle(.link)
                        }
                        Slider(value:$model.exposure,in:-6...6,step:0.1).accessibilityLabel("Exposure in stops")
                        Text("Exports keep the original exposure.").font(.caption).foregroundStyle(.secondary)
                    }.padding(16).frame(width:247)
                }
            Spacer(minLength:0)
            if !model.region.active {
            Button { model.explore() } label: {
                HStack(spacing:6) {
                    Image(systemName:"rotate.3d").font(.system(size:13,weight:.medium))
                    Text(model.rendering ? "Explore…" : "Explore").font(Theme.label)
                }.padding(.horizontal,9).frame(height:27).foregroundStyle(Theme.accent).well()
            }.buttonStyle(.plain).help(model.rendering ? "Stop this render to explore the scene (⌘4)" : "Orbit, pan and dolly in a free view (⌘4)")
                .disabled(model.loading || model.source == nil || model.surfaceDraft != nil)
            }
            VerticalRule().frame(height:17)
            HStack(spacing:0) {
                Tool("minus","Zoom out",size:11) { model.zoom = max(1,model.zoom/1.25) }.disabled(model.zoom <= 1)
                Menu {
                    Button("Fit to View") { model.fit() }
                    Button("Actual Pixels (1:1)") { model.zoomPixels() }
                    ForEach([1.5,2,3,4,8],id:\.self) { factor in
                        Button("\(Int(factor*100))% of Fit") { model.zoom = factor }
                    }
                } label: {
                    HStack(spacing:5) {
                        Text(model.zoom == 1 ? "Fit" : model.zoom == model.pixelZoom ? "1:1" : "\(Int((model.zoom*100).rounded()))%")
                            .font(Theme.label.monospacedDigit())
                        Image(systemName:"chevron.down").font(.system(size:9,weight:.semibold)).foregroundStyle(Theme.muted)
                    }.frame(width:60)
                }.flatMenu()
                Tool("plus","Zoom in",size:11) { model.zoom = min(12,max(1,model.zoom*1.25)) }.disabled(model.zoom >= 12)
                Tool("arrow.up.left.and.arrow.down.right","Fit image (⌘0)",size:12) { model.fit() }
            }
            VerticalRule().frame(height:17)
            Tool("rectangle.bottomthird.inset.filled","Toggle examples (⌘3)") { model.showExamples.toggle() }
        }.padding(.leading,16).padding(.trailing,10).frame(height:45).background(Theme.base)
    }
}

private struct Thumbnail: View {
    let name: String
    let selected: Bool
    let action: () -> Void
    @State private var hover = false
    static let pictures = Dictionary(uniqueKeysWithValues:Workspace.gallery.map { name in
        (name,NSImage(contentsOf:Workspace.example(name,ext:"png")) ?? NSImage())
    })
    var body: some View {
        Button(action:action) {
            VStack(spacing:7) {
                GeometryReader { p in
                    Image(nsImage:Self.pictures[name]!).resizable().scaledToFill()
                        .frame(width:p.size.width,height:p.size.height)
                        .clipShape(RoundedRectangle(cornerRadius:6))
                        .brightness(hover ? 0.06 : 0)
                        .overlay(RoundedRectangle(cornerRadius:6).strokeBorder(.white.opacity(0.12),lineWidth:1))
                        .overlay(RoundedRectangle(cornerRadius:9).inset(by:-3)
                            .stroke(selected ? Theme.accent : .clear,lineWidth:2))
                }
                HStack(spacing:4) {
                    Text(name).font(.system(size:12,weight:.semibold))
                        .foregroundStyle(selected ? Theme.accent : hover ? Theme.text : Theme.subtle)
                    Spacer(minLength:0)
                    Text(name == "Sunbreak" ? "Forest mist" : name == "Alpenglow" ? "Mountain lake" : "Particles")
                        .font(.system(size:11)).foregroundStyle(Theme.muted)
                }.lineLimit(1).padding(.horizontal,2)
            }.contentShape(Rectangle())
        }.buttonStyle(.plain).onHover { hover = $0 }
            .help("Open \(name)").accessibilityLabel("Open \(name) example")
    }
}

private struct Examples: View {
    @ObservedObject var model: Workspace
    var body: some View {
        VStack(spacing:12) {
            HStack(spacing:7) {
                Button { model.showExamples = false } label: {
                    HStack(spacing:8) {
                        Image(systemName:"chevron.down").font(.system(size:10,weight:.bold)).foregroundStyle(Theme.muted)
                        Text("Examples").font(.system(size:13,weight:.semibold))
                    }
                }.buttonStyle(.plain)
                Spacer()
                Menu {
                    ForEach(Workspace.studies,id:\.self) { name in
                        Button(name) { model.open(Workspace.example(name)) }
                    }
                } label: {
                    HStack(spacing:5) {
                        Text("Studies")
                        Image(systemName:"chevron.down").font(.system(size:9,weight:.bold))
                    }.font(Theme.label).foregroundStyle(Theme.subtle)
                }.flatMenu().help("Open a lighting, material or animation study")
                Divider().frame(height:12).padding(.horizontal,5)
                Button { model.choose() } label: {
                    Label("Open scene…",systemImage:"folder").font(Theme.label).foregroundStyle(Theme.subtle)
                }.buttonStyle(.plain)
            }
            HStack(spacing:16) {
                ForEach(Workspace.gallery,id:\.self) { name in
                    Thumbnail(name:name,selected:model.exampleName == name) { model.open(Workspace.example(name)) }
                }
            }.frame(maxWidth:906)
        }.padding(.horizontal,21).padding(.top,12).padding(.bottom,11).background(Theme.base)
    }
}

private struct Status: View {
    @ObservedObject var model: Workspace
    @State private var timings = false
    func time(_ elapsed:Double) -> String {
        if elapsed < 60 { return String(format:"%.2f s",elapsed) }
        return String(format:"%d:%02d",Int(elapsed)/60,Int(elapsed)%60)
    }
    var body: some View {
        let busy = model.loading || model.saving || model.rendering
        let result = model.region.active ? model.region.result : model.completed
        let shot = model.rendering ? model.regionRequest() : result?.shot ?? model.shot
        HStack(spacing:13) {
            HStack(spacing:8) {
                Circle().fill(busy ? Theme.accent : model.phase == "Render complete" ? Theme.green : Theme.gold)
                    .frame(width:7,height:7)
                Text(model.saving ? "Saving" : model.phase).foregroundStyle(Theme.text)
            }
            if model.rendering {
                let ratio = Double(model.samples)/Double(shot.spp)
                ProgressView(value:ratio).progressViewStyle(.linear).frame(width:96)
                Text("\(model.samples) / \(shot.spp) \(shot.adaptive ? "budget" : "spp")")
                TimelineView(.periodic(from:.now,by:0.25)) { clock in
                    let elapsed = max(0,clock.date.timeIntervalSince(model.start))
                    Text(time(elapsed) + (elapsed > 1 && ratio > 0.04 && ratio < 1 && !shot.adaptive ?
                         "   ·   ~\(time(elapsed*(1/ratio-1))) left" : ""))
                }
            } else if let result {
                VerticalRule().frame(height:14)
                Text("\(shot.spp) \(shot.adaptive ? "max spp" : "spp")")
                Button { timings.toggle() } label: {
                    Label(time(result.elapsed),systemImage:"timer")
                }.buttonStyle(.plain).foregroundStyle(Theme.accent)
                    .help("Show render timings").accessibilityLabel("Show render timings, \(time(result.elapsed))")
                    .popover(isPresented:$timings,arrowEdge:.top) {
                        TimingDetails(report:TimingReport(result,device:model.deviceName,output:model.lastOutput))
                    }
            }
            if let output = model.lastOutput, !model.loading && !model.saving {
                Button { NSWorkspace.shared.activateFileViewerSelecting([output.url]) } label: {
                    HStack(spacing:5) {
                        Image(systemName:"folder")
                        Text(output.label).fixedSize()
                        if !model.rendering {
                            Text(output.url.lastPathComponent).truncationMode(.middle)
                                .frame(maxWidth:120,alignment:.leading).foregroundStyle(Theme.subtle)
                        }
                    }
                }.buttonStyle(.plain).foregroundStyle(Theme.accent).layoutPriority(1)
                    .help(output.label + " · Reveal " + output.url.lastPathComponent + " in Finder")
                    .contextMenu {
                        Button("Copy " + output.action + " Time") {
                            NSPasteboard.general.clearContents()
                            NSPasteboard.general.setString(output.duration,forType:.string)
                        }
                        Button("Reveal in Finder") { NSWorkspace.shared.activateFileViewerSelecting([output.url]) }
                    }
            }
            Spacer(minLength:0)
            if model.source != nil {
                if let b = model.region.box {
                    Text("\(b.width*model.quality.factor) × \(b.height*model.quality.factor)").fixedSize()
                } else { Text("\(shot.width) × \(shot.height)").fixedSize() }
                VerticalRule().frame(height:14)
                if model.segmentCount > 0 {
                    Text(model.segmentCount == 1 ? "1 segment" : "\(model.segmentCount.formatted()) segments")
                        .help("\(model.segmentCount) strand segments and \(model.triangleCount) triangles before refinement")
                } else {
                    Text("\(model.triangleCount) triangles").help("Instanced triangles before refinement")
                }
                VerticalRule().frame(height:14)
            }
            Label(shot.backend == "metal" ? model.deviceName + "  ·  Metal" : "CPU",systemImage:"cpu")
        }.font(.system(size:11.5,weight:.medium).monospacedDigit()).foregroundStyle(Theme.muted)
            .lineLimit(1).padding(.horizontal,17).frame(height:34).background(Theme.bar)
            .overlay(alignment:.topLeading) {
                if model.rendering {
                    GeometryReader { p in
                        Rectangle().fill(Theme.accent)
                            .frame(width:p.size.width*Double(model.samples)/Double(shot.spp),height:2)
                    }.allowsHitTesting(false)
                }
            }
    }
}

// Keep one AppKit destination above the SwiftUI and Metal view hierarchy.
// Only the file URL needs to outlive the drag session.
final class SceneDropView: NSView {
    let model: Workspace

    init(model:Workspace,size:NSSize) {
        self.model = model
        super.init(frame:NSRect(origin:.zero,size:size))
        let root = NSHostingView(rootView:WorkspaceView(model:model))
        root.sizingOptions = []
        root.frame = bounds
        root.autoresizingMask = [.width,.height]
        addSubview(root)
        registerForDraggedTypes([.fileURL])
    }
    required init?(coder:NSCoder) { nil }

    private func scene(_ sender:NSDraggingInfo) -> URL? {
        guard sender.draggingSourceOperationMask.contains(.copy),
              let window, window.attachedSheet == nil, !model.saving,
              let urls = sender.draggingPasteboard.readObjects(forClasses:[NSURL.self],
                  options:[.urlReadingFileURLsOnly:true]) as? [NSURL],
              let url = urls.first?.filePathURL, url.isFileURL,
              Workspace.sceneExtensions.contains(url.pathExtension.lowercased()) else { return nil }
        return url
    }
    override func draggingEntered(_ sender:NSDraggingInfo) -> NSDragOperation {
        model.dropURL = scene(sender)
        if model.dropURL != nil { sender.numberOfValidItemsForDrop = 1 }
        return draggingUpdated(sender)
    }
    override func draggingUpdated(_ sender:NSDraggingInfo) -> NSDragOperation {
        model.dropURL != nil && sender.draggingSourceOperationMask.contains(.copy) ? .copy : []
    }
    override func draggingExited(_ sender:NSDraggingInfo?) { model.dropURL = nil }
    override func draggingEnded(_ sender:NSDraggingInfo) { model.dropURL = nil }
    override func performDragOperation(_ sender:NSDraggingInfo) -> Bool {
        defer { model.dropURL = nil }
        guard let url = scene(sender), model.dropURL == url else { return false }
        // Finish AppKit's drag tracking before presenting any discard or trust prompt.
        DispatchQueue.main.async { [weak self] in
            guard let self, let window = self.window else { return }
            window.makeKeyAndOrderFront(nil)
            self.model.open(url)
        }
        return true
    }
}

struct WorkspaceView: View {
    @ObservedObject var model: Workspace
    var body: some View {
        VStack(spacing:0) {
            Header(model:model)
            Rule()
            HStack(spacing:0) {
                if model.leftVisible && model.source != nil {
                    Outline(model:model).id(model.source)
                    VerticalRule()
                }
                GeometryReader { proxy in
                    VStack(spacing:0) {
                        if model.exploring { NavigationControls(model:model) }
                        else { ViewControls(model:model) }
                        Rule()
                        CanvasView(model:model)
                        if model.showExamples {
                            Rule()
                            Examples(model:model).frame(height:min(165,max(123,proxy.size.height*0.19)))
                        }
                    }
                }
                if model.rightVisible && model.source != nil {
                    VerticalRule()
                    if model.exploring { NavigationInspector(model:model) }
                    else { Inspector(model:model).id(model.source) }
                }
            }
            Rule()
            if model.shot.animation != nil && !model.exploring {
                ShotTimeline(model:model)
                Rule()
            }
            if model.exploring {
                HStack(spacing:12) {
                    Circle().fill(Theme.accent).frame(width:7,height:7)
                    Text("Drag to "+model.gesture.rawValue.lowercased()+"   ·   Pinch to dolly   ·   F to frame")
                    Spacer()
                    if let image = model.viewImage {
                        Text("\(image.width) × \(image.height)   ·   \(image.samples) spp")
                        Text(String(format:"%.0f ms",model.viewElapsed*1000))
                    } else { Text("Preparing view") }
                    Label(model.deviceName+"  ·  Metal",systemImage:"cpu")
                }.font(Theme.label.monospacedDigit()).foregroundStyle(Theme.subtle)
                    .padding(.horizontal,17).frame(height:34).background(Theme.bar)
            } else { Status(model:model) }
        }
        .font(Theme.body).foregroundStyle(Theme.text).tint(Theme.accent)
        .background(Theme.base)
        .overlay {
            if let name = model.dropURL?.lastPathComponent {
                RoundedRectangle(cornerRadius:14).strokeBorder(Theme.accent,lineWidth:3)
                    .overlay {
                        Label("Open " + name,systemImage:"folder.badge.plus")
                            .font(.headline).foregroundStyle(Theme.text)
                            .lineLimit(1).truncationMode(.middle).padding(.horizontal,20).padding(.vertical,12)
                            .background(.regularMaterial,in:Capsule()).shadow(radius:10).padding(32)
                    }
                    .allowsHitTesting(false)
            }
        }
        .ignoresSafeArea()
        .sheet(item:$model.movieDelivery) { session in
            MovieExportSheet(model:model,session:session)
        }
        .sheet(item:$model.sequenceDelivery) { session in
            SequenceExportSheet(model:model,session:session)
        }
        .sheet(item:$model.stageExport) { SceneExportSheet(model:model,session:$0) }
        .sheet(item:$model.finishing) { FinishSheet(session:$0,model:model) }
        .sheet(item:$model.organiser) { request in OrganiserSheet(model:model,request:request) }
        .sheet(isPresented:$model.supportSheet) { SupportSheet(model:model) }
        .sheet(isPresented:$model.jobsSheet) { JobsSheet(model:model) }
        .sheet(isPresented:$model.voiceSheet) { VoiceSheet(model:model) }
        .sheet(isPresented:$model.presetSheet) { PresetSheet(model:model) }
        .sheet(item:$model.importer,onDismiss:{
            // A model opened from Finder can be the very first document.
            if model.source == nil && !model.loading && model.importer == nil && model.error == nil {
                model.open(Workspace.example(Workspace.opening))
            }
        }) { session in
            ImportSheet(session:session,model:model)
        }
        .alert("Mote",isPresented:Binding(get:{model.error != nil && !model.testing},set:{ if !$0 {model.error = nil} })) {
            Button("OK",role:.cancel) { model.error = nil }
        } message: { Text(model.error ?? "") }
    }
}
