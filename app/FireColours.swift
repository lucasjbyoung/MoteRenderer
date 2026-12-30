import SwiftUI

struct FireStop: Equatable {
    var kelvin: Double
    var rgb: [Double]
    var record: Record { ["kelvin":kelvin,"rgb":rgb] }

    static func decode(_ value: Any?) -> [FireStop] {
        guard let rows = value as? [Record] else { return [] }
        return rows.compactMap {
            guard let k = $0["kelvin"] as? Double, let rgb = $0["rgb"] as? [Double],
                  rgb.count == 3 else { return nil }
            return FireStop(kelvin:k,rgb:rgb)
        }
    }
    static let presets = MREngine.fireColours().mapValues { decode($0) }
    static func name(_ stops:[FireStop]) -> String {
        if stops.isEmpty { return "Blackbody" }
        // Foundation can decode a decimal through NSDecimalNumber one
        // double ULP away. Compare the actual FP32 inputs for the label
        // only. Keep full authoring precision when editing and saving.
        return presets.first { pair in
            pair.value.count == stops.count && zip(pair.value,stops).allSatisfy { a,b in
                Float(a.kelvin) == Float(b.kelvin) && a.rgb.map(Float.init) == b.rgb.map(Float.init)
            }
        }?.key ?? "Custom"
    }
    // Insert a point on the line so adding a handle preserves the look.
    static func insertion(_ stops:[FireStop]) -> (Int,FireStop)? {
        guard (2..<16).contains(stops.count) else { return nil }
        let spans = zip(stops,stops.dropFirst()).map { $1.kelvin - $0.kelvin }
        guard let index = spans.indices.max(by:{ spans[$0]<spans[$1] }) else { return nil }
        let a=stops[index], b=stops[index+1], k=(a.kelvin+b.kelvin)/2
        guard Float(a.kelvin) < Float(k), Float(k) < Float(b.kelvin) else { return nil }
        let rgb = zip(a.rgb,b.rgb).map { ($0+$1)/2 }
        return (index+1,FireStop(kelvin:k,rgb:rgb))
    }
    // Preview only. Keep HDR channels and their relative ratios in the scene.
    var swatch: Color {
        let peak = max(1,rgb.max() ?? 1)
        return Color(.sRGBLinear,red:rgb[0]/peak,green:rgb[1]/peak,blue:rgb[2]/peak)
    }
}

extension Workspace {
    var independentHeat:Bool { fogHeat?["weighting"] as? String == "independent" }
    func setIndependentHeat(_ enabled:Bool) {
        guard var heat=fogHeat, independentHeat != enabled else { return }
        heat["weighting"] = enabled ? "independent" : nil
        setFogHeat(heat)
    }
    var fireStops: [FireStop] { FireStop.decode(fogHeat?["colour_ramp"]) }
    var bakedFire: Bool {
        fogHeat?["radiance"] != nil || densityKeys.contains { $0["radiance"] != nil }
    }
    func setFireStops(_ stops:[FireStop]) {
        guard var heat=fogHeat, !bakedFire, stops != fireStops else { return }
        heat["colour_ramp"] = stops.isEmpty ? nil : stops.map(\.record)
        setFogHeat(heat)
    }
}

struct FireColours: View {
    @ObservedObject var model: Workspace
    @State private var selected=1
    private var stops: [FireStop] { model.fireStops }
    private var index: Int { min(selected,max(0,stops.count-1)) }

    private func strip(_ values:[FireStop]) -> some View {
        let start=values[0].kelvin, span=values[values.count-1].kelvin-start
        let gradient = Gradient(stops:values.map {
            Gradient.Stop(color:$0.swatch,location:($0.kelvin-start)/span)
        })
        return GeometryReader { geo in
            ZStack(alignment:.leading) {
                RoundedRectangle(cornerRadius:6)
                    .fill(LinearGradient(gradient:gradient,startPoint:.leading,endPoint:.trailing))
                    .overlay(RoundedRectangle(cornerRadius:6).stroke(.white.opacity(0.15)))
                    .padding(.horizontal,8).frame(height:20)
                ForEach(values.indices,id:\.self) { i in
                    let v=values[i]
                    Button { selected=i } label: {
                        Circle().fill(v.swatch)
                            .overlay(Circle().stroke(.white.opacity(index==i ? 1:0.65),lineWidth:index==i ? 2.5:1))
                            .frame(width:index==i ? 15:10,height:index==i ? 15:10)
                            .shadow(color:.black.opacity(0.7),radius:2)
                            .frame(width:20,height:28).contentShape(Rectangle())
                    }.buttonStyle(.plain)
                     .offset(x:(geo.size.width-20)*(v.kelvin-start)/span)
                     .help("Stop \(i+1) · \(v.kelvin.formatted()) K")
                     .accessibilityLabel("Select fire stop \(i+1)")
                }
            }.frame(height:28)
        }.frame(height:28)
    }
    private func edit(_ i:Int, channel:Int?, value:Double) {
        var rows=stops
        guard rows.indices.contains(i) else { return }
        if let channel { rows[i].rgb[channel]=value }
        else { rows[i].kelvin=value }
        model.setFireStops(rows)
    }
    @ViewBuilder private func editor(_ values:[FireStop], _ i:Int) -> some View {
        strip(values)
        HStack(spacing:6) {
            Menu {
                ForEach(values.indices,id:\.self) { j in
                    Button("\(j+1) · \(values[j].kelvin.formatted()) K") { selected=j }
                }
            } label: {
                Label("Stop \(i+1)",systemImage:"chevron.down")
            }.flatMenu().fixedSize().help("Select a stop by number, including closely spaced stops")
            Spacer(minLength:0)
            ValueField(title:"Stop temperature",value:values[i].kelvin,digits:1,range:1000...12000) {
                edit(i,channel:nil,value:$0)
            }.frame(width:79)
            Text("K").foregroundStyle(Theme.muted)
            Button {
                guard let (j,stop)=FireStop.insertion(values) else { return }
                var next=values
                next.insert(stop,at:j)
                model.setFireStops(next)
                selected=j
            } label: { Image(systemName:"plus.circle") }
            .disabled(FireStop.insertion(values)==nil).help("Insert a stop in the widest interval")
            Button {
                var next=values
                next.remove(at:i)
                selected=min(i,next.count-1)
                model.setFireStops(next)
            } label: { Image(systemName:"minus.circle") }
            .disabled(values.count<=2).help("Remove the selected stop")
        }.buttonStyle(.plain).font(Theme.label)
        HStack(spacing:6) {
            ForEach(0..<3,id:\.self) { channel in
                let name=["Red","Green","Blue"][channel]
                VStack(alignment:.leading,spacing:4) {
                    Text(name).foregroundStyle(Theme.subtle).font(Theme.label)
                    ValueField(title:"Linear "+name,value:values[i].rgb[channel],digits:4,range:0...1e6) {
                        edit(i,channel:channel,value:$0)
                    }
                }
            }
        }.help("Linear RGB at unit strength and density. Values above 1 are allowed.")
    }
    var body: some View {
        let values=stops
        VStack(spacing:7) {
            SettingRow(title:"Fire colour") {
                if model.bakedFire {
                    Text("Baked RGB").font(Theme.label).foregroundStyle(Theme.muted)
                } else {
                    Choices(label:"Fire colour",selected:FireStop.name(values),
                            names:["Blackbody"]+FireStop.presets.keys.sorted()) { name in
                        model.setFireStops(FireStop.presets[name] ?? [])
                        selected=1
                    }
                }
            }
            if model.bakedFire {
                Text("Colour was mixed on import or evaluation. Adjust Strength, or reopen the original temperature field.")
                    .font(Theme.label).foregroundStyle(Theme.muted).fixedSize(horizontal:false,vertical:true)
            } else if values.count>=2 {
                editor(values,index)
            }
        }
    }
}
