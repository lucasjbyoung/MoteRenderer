import SwiftUI

extension Workspace {
    func editWaves(_ update:(inout Record) -> Void) {
        guard var clip = shot.animation, var waves = clip["waves"] as? Record else { return }
        update(&waves)
        clip["waves"] = waves
        edit { $0.scene["animation"] = clip }
    }
}

struct WaveControls: View {
    @ObservedObject var model:Workspace
    let waves:Record
    @State private var selected = 0

    private var terms:[Record] { waves["terms"] as? [Record] ?? [] }
    private var index:Int { terms.indices.contains(selected) ? selected : 0 }

    private func update(_ field:String, _ value:Double) {
        var rows = terms
        if field == "kx" || field == "kz" {
            let other = field == "kx" ? "kz" : "kx"
            if value == 0 && rows[index][other] as? Double == 0 {
                NSSound.beep()
                return
            }
        }
        if field == "cycles" { rows[index][field] = Int(value) }
        else { rows[index][field] = value }
        model.editWaves { $0["terms"] = rows }
    }

    private func input(_ key:String,_ title:String,_ digits:Int,_ range:ClosedRange<Double>) -> some View {
        SettingRow(title:title) {
            ValueField(title:title,value:terms[index][key] as? Double ?? 0,digits:digits,range:range) {
                update(key,$0)
            }.frame(width:90)
        }
    }

    var body: some View {
        InspectorGroup(title:"Waves",icon:"water.waves",topic:"waves") {
            SettingRow(title:"Height scale") {
                ValueField(title:"Height multiplier",value:waves["scale"] as? Double ?? 1,digits:3,range:0...10) { v in
                    model.editWaves { $0["scale"] = v }
                }.frame(width:84)
            }.help("Set to zero for a flat surface. One uses the authored heights.")
            SettingRow(title:"Loop · frames") {
                ValueField(title:"Frames per wave loop",value:waves["period"] as? Double ?? 1,range:1...1000000) { v in
                    model.editWaves { $0["period"] = Int(v) }
                }.frame(width:84)
            }
            SettingRow(title:"Reverse") {
                Toggle("Reverse waves",isOn:Binding(get:{ waves["reverse"] as? Bool ?? false },set:{ v in
                    model.editWaves { $0["reverse"] = v }
                })).toggleStyle(.switch).labelsHidden().controlSize(.small)
            }.help("Reverse wave travel from the start frame. Objects and camera keep their timing.")
            if !terms.isEmpty {
                SettingRow(title:"Component") {
                    Picker("Wave component",selection:Binding(get:{index},set:{ selected = $0 })) {
                        ForEach(terms.indices,id:\.self) { i in Text("\(i+1) of \(terms.count)").tag(i) }
                    }.labelsHidden().frame(width:88)
                    Button {
                        var rows = terms
                        rows.append(["kx":1.0,"kz":0.0,"cycles":1,"amplitude":0.0])
                        model.editWaves { $0["terms"] = rows }
                        selected = rows.count-1
                    } label: { Image(systemName:"plus") }
                    .buttonStyle(.plain).disabled(terms.count>=8).help("Add a wave with zero amplitude.")
                    Button {
                        var rows = terms
                        rows.remove(at:index)
                        selected = min(index,rows.count-1)
                        model.editWaves { $0["terms"] = rows }
                    } label: { Image(systemName:"minus") }
                    .buttonStyle(.plain).disabled(terms.count<=1).help("Remove this component.")
                }
                Group {
                    input("amplitude","Amplitude · m",6,0...10)
                    input("cycles","Cycles per loop",0,-1024...1024)
                    input("kx","X · rad/m",4,-1000...1000)
                    input("kz","Z · rad/m",4,-1000...1000)
                    input("phase","Phase · rad",4,-1000...1000)
                }.id(index)
                Text("X and Z set the wave direction and spacing. Keep at least one nonzero.")
                    .font(Theme.label).foregroundStyle(Theme.muted).fixedSize(horizontal:false,vertical:true)
            }
        }
    }
}
