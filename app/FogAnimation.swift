import SwiftUI

private func keyTime(_ key:Record) -> Double { (key["time"] as? NSNumber)?.doubleValue ?? 0 }

extension Workspace {
    var densityTrack:Record? { shot.animation?["density"] as? Record }
    var densityKeys:[Record] { densityTrack?["keys"] as? [Record] ?? [] }

    func animateFog() {
        guard fogMode == "Local", var box = fog, densityTrack == nil else { return }
        var scene = shot.scene
        var clip = shot.animation ?? ["start":1,"end":49,"tracks":[Record]()]
        guard let start = clip["start"] as? Int, let end = clip["end"] as? Int else { return }
        let field = fogDensity ?? ["profile":"wisps","scale":1.5]
        box["density"] = field
        var keys:[Record] = [["time":start]]
        if start != end {
            let height = (field["resolution"] as? [Int])?[1] ?? 64
            keys.append(height == 1 ? ["time":end,"weight":0.5] :
                        ["time":end,"offset":[0,min(8,max(1,height/8)),0]])
        }
        clip["density"] = ["keys":keys]
        scene["medium"] = box
        scene["animation"] = clip
        validateFogScene(scene)
    }

    // Keep the source grids and other animation tracks intact, including
    // custom samples that cannot be reconstructed from the visible fields.
    func changeDensityKeys(_ keys:[Record],interpolation:String? = nil) {
        guard var clip = shot.animation, var track = densityTrack else { return }
        var scene = shot.scene
        if let interpolation { track["interpolation"] = interpolation }
        track["keys"] = keys.sorted { keyTime($0) < keyTime($1) }
        if keys.isEmpty { clip.removeValue(forKey:"density") }
        else { clip["density"] = track }
        scene["animation"] = clip
        validateFogScene(scene)
    }

    func addDensityKey() {
        var keys = densityKeys
        guard !keys.contains(where:{ keyTime($0) == shot.time }),
              var key = keys.last(where:{ keyTime($0) < shot.time }) ?? keys.first else { return }
        key["time"] = shot.time
        keys.append(key)
        changeDensityKeys(keys)
    }
}

struct FogAnimation: View {
    @ObservedObject var model: Workspace
    @State private var selected:Double?
    private var keys:[Record] { model.densityKeys }
    private var bounds:ClosedRange<Double> {
        let clip = model.shot.animation
        return Double(clip?["start"] as? Int ?? 0)...Double(clip?["end"] as? Int ?? 0)
    }
    private var index:Int {
        let t = selected ?? model.shot.time
        return keys.lastIndex { keyTime($0) <= t } ?? 0
    }
    private func update(_ name:String,_ value:Any) {
        var next = keys
        guard next.indices.contains(index) else { return }
        next[index][name] = value
        if name == "time" { selected = value as? Double }
        model.changeDensityKeys(next)
    }
    @ViewBuilder private func controls(_ key:Record) -> some View {
        SettingRow(title:"Edit key") {
            Menu("Frame " + keyTime(key).formatted()) {
                ForEach(keys.map(keyTime),id:\.self) { time in
                    Button("Frame " + time.formatted()) {
                        selected = time
                        if bounds.contains(time) { model.seek(time) }
                    }
                }
            }.frame(width:132)
        }
        SettingRow(title:"Key time") {
            ValueField(title:"Density key time",value:keyTime(key),digits:3,range:-1e6...1e6) {
                update("time",$0)
            }.frame(width:88)
        }
        SettingRow(title:"Weight") {
            ValueField(title:"Density weight",value:(key["weight"] as? NSNumber)?.doubleValue ?? 1,
                       digits:3,range:0...1) { update("weight",$0) }.frame(width:88)
        }
        let offset = key["offset"] as? [Int] ?? [0,0,0]
        VStack(alignment:.leading,spacing:6) {
            Text("Offset  ·  X, Y, Z cells").font(Theme.body).foregroundStyle(Theme.subtle)
            HStack(spacing:6) {
                ForEach(0..<3) { i in
                    ValueField(title:"Density offset " + ["X","Y","Z"][i],value:Double(offset[i]),range:-64...64) {
                        var xyz = offset
                        xyz[i] = Int($0)
                        update("offset",xyz)
                    }
                }
            }
        }
        HStack {
            Button("Add key") {
                selected = model.shot.time
                model.addDensityKey()
            }.disabled(keys.contains { keyTime($0) == model.shot.time })
                .help("Copy the preceding key at the playhead, or the first key before the track begins")
            Spacer()
            Button("Delete key") {
                var next = keys
                guard next.indices.contains(index) else { return }
                next.remove(at:index)
                selected = nil
                model.changeDensityKeys(next)
            }
            Button("Clear") {
                selected = nil
                model.changeDensityKeys([])
            }.help("Remove all density keys and keep the timeline")
        }.controlSize(.small)
    }
    var body: some View {
        InspectorGroup(title:"Density animation",icon:"diamond.fill",topic:"density-motion") {
            SettingRow(title:"Playhead") {
                ValueField(title:"Fog playhead",value:model.shot.time,digits:3,range:bounds) {
                    model.seek($0)
                }.frame(width:88)
            }
            SettingRow(title:"Interpolation") {
                Choices(label:"Density interpolation",selected:model.densityTrack?["interpolation"] as? String == "hold" ? "Hold" : "Linear",
                        names:["Linear","Hold"]) { model.changeDensityKeys(keys,interpolation:$0.lowercased()) }
            }
            if let stats = model.mediumStats?["density"] as? Record, let motion = stats["motion"] as? Record,
               let a = motion["lower"] as? Double, let b = motion["upper"] as? Double, let w = motion["mix"] as? Double {
                SettingRow(title:"At playhead") {
                    Text(a == b || w == 0 ? "Key \(a.formatted())" :
                         "\(a.formatted()) → \(b.formatted()) · \(w.formatted(.percent))").monospacedDigit()
                }
            }
            if keys.indices.contains(index) { controls(keys[index]) }
            Text("Clear keys to change the region or profile. The timeline stays in place.")
                .font(Theme.label).foregroundStyle(Theme.muted).fixedSize(horizontal:false,vertical:true)
        }.disabled(model.checkingFog).onChange(of:model.shot.time) { _,_ in selected = nil }
    }
}
