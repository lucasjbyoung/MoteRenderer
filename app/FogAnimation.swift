import SwiftUI

private func keyTime(_ key:Record) -> Double { (key["time"] as? NSNumber)?.doubleValue ?? 0 }

extension Workspace {
    // Track ownership follows the authored regions, never the renderer's private order.
    var densityTrack:Record? {
        if let pair=shot.animation?["density_pair"] as? Record { return pair["first"] as? Record }
        return fogDensity == nil ? nil : shot.animation?["density"] as? Record
    }
    var secondTrack:Record? {
        if let pair=shot.animation?["density_pair"] as? Record { return pair["second"] as? Record }
        return secondDensity == nil ? nil : shot.animation?["density"] as? Record
    }
    var hasFogMotion:Bool { densityTrack != nil || secondTrack != nil }

    func storeFogMotion(_ clip:inout Record,box:Record,first:Record?,second:Record?) {
        clip["density"] = nil
        clip["density_pair"] = nil
        guard first != nil || second != nil else { return }
        if box["density"] != nil && (box["second"] as? Record)?["density"] != nil {
            var pair:Record=[:]
            pair["first"]=first
            pair["second"]=second
            clip["density_pair"]=pair
        } else {
            clip["density"]=first ?? second
        }
    }
    var densityKeys:[Record] { densityTrack?["keys"] as? [Record] ?? [] }

    var densityKeyIndex:Int {
        let t = selectedDensityKey ?? shot.time
        return densityKeys.lastIndex { keyTime($0) <= t } ?? 0
    }

    var fogVelocity:Record? { densityTrack?["velocity"] as? Record }

    // A new drift travels one eighth of the local height over the shot.
    // On a keyed track, match the first offset change when possible.
    private func initialFlow(_ clip:Record,field:Record,keys:[Record]) -> Record {
        let size = fog?["size"] as? [Double] ?? [1,1,1]
        let rate = clip["fps"] as? [Int] ?? [24,1]
        let fps = Double(rate[0])/Double(rate[1])
        let duration = Double((clip["end"] as? Int ?? 49) - (clip["start"] as? Int ?? 1))/fps
        var v = [0.0,min(1e6,size[1]/8/(duration > 0 ? duration : 2)),0]
        if keys.count > 1 {
            let first = keys[0]["offset"] as? [Int] ?? [0,0,0]
            let last = keys[1]["offset"] as? [Int] ?? [0,0,0]
            let resolution = field["resolution"] as? [Int] ?? (fogProfile == "Billows" ? [64,48,24] :
                              fogProfile == "Bank" ? [1,64,1] : [64,64,64])
            let dt = (keyTime(keys[1])-keyTime(keys[0]))/fps
            if first != last && dt > 0 {
                for i in 0..<3 {
                    let speed = Double(last[i]-first[i])*size[i]/Double(resolution[i])/dt
                    v[i] = min(1e6,max(-1e6,speed))
                }
            }
        }
        return ["vector":v]
    }
    func enableFogVelocity() {
        guard fogVelocity == nil, let clip = shot.animation, let field = fogDensity else { return }
        setFogVelocity(initialFlow(clip,field:field,keys:densityKeys))
    }
    func setFogVelocity(_ flow:Record?) {
        guard var clip = shot.animation, var track = densityTrack, let box=fog else { return }
        track["velocity"] = flow
        if flow == nil {
            track["keys"] = densityKeys.map { row -> Record in
                var key = row
                key["vectors"] = nil
                return key
            }
        }
        storeFogMotion(&clip,box:box,first:track,second:secondTrack)
        var scene = shot.scene
        scene["animation"] = clip
        validateFogScene(scene)
    }
    func animateFog(drift:Bool = false) {
        guard fogMode == "Local", var box = fog, fogBoundary == nil, densityTrack == nil else { return }
        var scene = shot.scene
        var clip = shot.animation ?? ["start":1,"end":49,"tracks":[Record]()]
        guard let start = clip["start"] as? Int, let end = clip["end"] as? Int else { return }
        let field = fogDensity ?? ["profile":"wisps","scale":1.5]
        box["density"] = field
        var keys:[Record] = [["time":start]]
        if !drift && start != end {
            let height = (field["resolution"] as? [Int])?[1] ?? 64
            keys.append(height == 1 ? ["time":end,"weight":0.5] :
                        ["time":end,"offset":[0,min(8,max(1,height/8)),0]])
        }
        var track:Record = ["keys":keys]
        if drift { track["velocity"] = initialFlow(clip,field:field,keys:keys) }
        storeFogMotion(&clip,box:box,first:track,second:secondTrack)
        scene["medium"] = box
        scene["animation"] = clip
        validateFogScene(scene)
    }

    // Keep the source grids and other animation tracks intact, including
    // custom samples that cannot be reconstructed from the visible fields.
    func changeDensityKeys(_ keys:[Record],interpolation:String? = nil,focus:DensityFocus = .keep) {
        guard var clip = shot.animation, var track = densityTrack, let box=fog else { return }
        var scene = shot.scene
        if let interpolation { track["interpolation"] = interpolation }
        track["keys"] = keys.sorted { keyTime($0) < keyTime($1) }
        storeFogMotion(&clip,box:box,first:keys.isEmpty ? nil : track,second:secondTrack)
        scene["animation"] = clip
        validateFogScene(scene,focus:keys.isEmpty ? .playhead : focus)
    }

    func addDensityKey() {
        var keys = densityKeys
        guard !keys.contains(where:{ keyTime($0) == shot.time }),
              var key = keys.last(where:{ keyTime($0) < shot.time }) ?? keys.first else { return }
        key["time"] = shot.time
        keys.append(key)
        changeDensityKeys(keys,focus:.key(shot.time))
    }
}

struct FogAnimation: View {
    @ObservedObject var model: Workspace
    private var keys:[Record] { model.densityKeys }
    private var bounds:ClosedRange<Double> {
        let clip = model.shot.animation
        return Double(clip?["start"] as? Int ?? 0)...Double(clip?["end"] as? Int ?? 0)
    }
    private var index:Int { model.densityKeyIndex }
    private func update(_ name:String,_ value:Any) {
        var next = keys
        guard next.indices.contains(index) else { return }
        next[index][name] = value
        model.changeDensityKeys(next,focus:name == "time" ? .key(keyTime(next[index])) : .keep)
    }
    @ViewBuilder private func controls(_ key:Record) -> some View {
        SettingRow(title:"Edit key") {
            Menu("Frame " + keyTime(key).formatted()) {
                ForEach(keys.map(keyTime),id:\.self) { time in
                    Button("Frame " + time.formatted()) {
                        model.selectedDensityKey = time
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
                model.addDensityKey()
            }.disabled(keys.contains { keyTime($0) == model.shot.time })
                .help("Copy the preceding key at the playhead, or the first key before the track begins")
            Spacer()
            Button("Delete key") {
                var next = keys
                guard next.indices.contains(index) else { return }
                next.remove(at:index)
                model.changeDensityKeys(next,focus:.playhead)
            }
            Button("Clear") {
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
            if model.fogVelocity == nil {
                HStack {
                    Button("Add velocity") { model.enableFogVelocity() }
                        .help("Match the first two key offsets, or start a gentle rise along local Y")
                    Spacer()
                    GuideButton(topic:"fog-velocity")
                }
            }
            if keys.indices.contains(index) { controls(keys[index]) }
            Text("Clear keys to change the region or profile. The timeline stays in place.")
                .font(Theme.label).foregroundStyle(Theme.muted).fixedSize(horizontal:false,vertical:true)
        }.disabled(model.checkingFog)
            .onChange(of:model.shot.time) { _,_ in model.selectedDensityKey = nil }
            .onDisappear { model.selectedDensityKey = nil }
    }
}
