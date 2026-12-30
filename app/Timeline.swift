import SwiftUI

struct ShotTimeline: View {
    @ObservedObject var model: Workspace
    @State private var dragging = false
    var body: some View {
        let clip = model.shot.animation ?? [:]
        let first = clip["start"] as? Int ?? 0
        let last = clip["end"] as? Int ?? first
        let rate = clip["fps"] as? [Int] ?? [24,1]
        let time = model.shot.time
        HStack(spacing:12) {
            HStack(spacing:3) {
                Tool("backward.end.fill","First frame") { model.seek(Double(first)) }
                Tool("chevron.left","Previous frame") { model.seek(ceil(time)-1) }
                Text(String(format:"%.8g",time)).font(.system(size:13,weight:.semibold).monospacedDigit())
                    .foregroundStyle(Theme.accent).frame(minWidth:52)
                Tool("chevron.right","Next frame") { model.seek(floor(time)+1) }
                Tool("forward.end.fill","Last frame") { model.seek(Double(last)) }
            }
            VerticalRule().frame(height:16)
            Text(String(first))
            if first < last {
                Slider(value:Binding(get:{model.shot.time},set:{model.seek($0,scrubbing:dragging)}),
                       in:Double(first)...Double(last),step:1) { editing in
                    dragging = editing
                    if !editing { model.endScrub() }
                }
                    .accessibilityLabel("Current frame")
                    .onGeometryChange(for:CGRect.self) { $0.frame(in:.global) } action: { rect in
                        if model.testing { model.testSlider = rect }
                    }
            } else { Spacer() }
            Text(String(last))
            Text(String(format:"%.6g fps",Double(rate[0])/Double(rate[1]))).foregroundStyle(Theme.muted)
            Button { model.showingRange = true } label: {
                Label("Render Range…",systemImage:"film.stack")
            }.disabled(!model.canRenderRange)
        }
        .disabled(model.saving || model.loading || model.surfaceDraft != nil)
        .font(Theme.label.monospacedDigit()).foregroundStyle(Theme.subtle)
        .padding(.horizontal,17).frame(height:44).background(Theme.bar)
        .sheet(isPresented:$model.showingRange) { FrameRangeSheet(model:model,queue:model.frameQueue) }
    }
}

struct ShutterControls: View {
    @ObservedObject var model: Workspace
    private var settings:Record? { model.shot.animation?["shutter"] as? Record }
    private func update(_ value:Record?) {
        model.edit { shot in
            guard var clip = shot.animation else { return }
            clip["shutter"] = value
            shot.scene["animation"] = clip
        }
    }
    private func set(_ key:String,_ value:Any) {
        guard var window = settings else { return }
        window[key] = value
        update(window)
    }
    var body: some View {
        InspectorGroup(title:"Shutter",icon:"camera.aperture",topic:"animation") {
            SettingRow(title:"Motion blur") {
                Toggle("Motion blur",isOn:Binding(get:{ settings != nil },set:{
                    update($0 ? ["open":-0.25,"close":0.25,"slices":8,"pattern":"stratified"] : nil)
                })).labelsHidden().toggleStyle(.switch).controlSize(.small)
            }
            if let window = settings {
                let open = (window["open"] as? NSNumber)?.doubleValue ?? 0
                let close = (window["close"] as? NSNumber)?.doubleValue ?? 0
                let jitter = window["pattern"] as? String != "midpoint"
                SettingRow(title:"Open · frames") {
                    ValueField(title:"Open",value:open,digits:3,range:(-10)...close) { set("open",$0) }.frame(width:85)
                }
                SettingRow(title:"Close · frames") {
                    ValueField(title:"Close",value:close,digits:3,range:open...10) { set("close",$0) }.frame(width:85)
                }
                SettingRow(title:"Time slices") {
                    ValueField(title:"Slices",value:Double(window["slices"] as? Int ?? 8),range:1...256) {
                        set("slices",Int($0))
                    }.frame(width:85)
                }
                SettingRow(title:"Timing") {
                    Choices(label:"Shutter sampling",selected:jitter ? "Stratified" : "Midpoint",
                            names:["Stratified","Midpoint"]) { set("pattern",$0.lowercased()) }
                }
                let incompatible = model.shot.adaptive || ["sampling","all"].contains(model.shot.options["aovs"] as? String ?? "")
                if incompatible {
                    Text("Choose fixed sampling and Geometry or None for motion blur.").font(Theme.label).foregroundStyle(Theme.gold)
                } else {
                    Text(String(format:"%.1f°   ·   %d effective slices",(close-open)*360,
                                close == open ? 1 : min(model.shot.spp,window["slices"] as? Int ?? 8)))
                        .font(Theme.label.monospacedDigit()).foregroundStyle(Theme.muted)
                }
            }
        }
    }
}
