import SwiftUI

struct OutlineRow<Leading: View,Trailing: View>: View {
    var label: String
    var selected: Bool
    var action: () -> Void
    @ViewBuilder var leading: () -> Leading
    @ViewBuilder var trailing: () -> Trailing
    @State private var hover = false
    var body: some View {
        HStack(spacing:4) {
            Button(action:action) {
                HStack(spacing:9) {
                    leading().frame(width:19)
                    Text(label).font(Theme.body).lineLimit(1)
                    Spacer(minLength:1)
                }.contentShape(Rectangle())
            }.buttonStyle(.plain)
            trailing()
        }
        .padding(.leading,14).padding(.trailing,7).frame(height:29)
        .foregroundStyle(selected ? Theme.accent : Theme.subtle)
        .background(selected ? Theme.selected : hover ? Theme.field : .clear,in:RoundedRectangle(cornerRadius:6))
        .onHover { hover = $0 }
    }
}

struct GroupLabel: View {
    var label: String
    var count: Int
    @Binding var expanded: Bool
    var body: some View {
        Button { expanded.toggle() } label: {
            HStack(spacing:7) {
                Image(systemName:"chevron.right").font(.system(size:9,weight:.bold))
                    .rotationEffect(.degrees(expanded ? 90 : 0)).frame(width:10)
                Text(label.uppercased()).tracking(0.8)
                Spacer()
                Text("\(count)").monospacedDigit().padding(.horizontal,7).padding(.vertical,1)
                    .background(Theme.field,in:Capsule())
            }.font(Theme.section).foregroundStyle(Theme.muted)
                .padding(.horizontal,8).frame(height:30).contentShape(Rectangle())
        }.buttonStyle(.plain).accessibilityValue(expanded ? "Expanded" : "Collapsed")
    }
}

func shade(_ data: Record) -> Color {
    let c = data["color"] as? [Double] ?? (data["inputs"] as? Record)?["base_color"] as? [Double] ?? [0.42,0.42,0.48]
    guard c.count == 3 else { return Theme.muted }
    if data["kind"] as? String == "dielectric" {
        return data["absorption"] != nil ? Color(red:0.2,green:0.75,blue:0.61) : Color(red:0.72,green:0.83,blue:0.91)
    }
    return Color(.sRGBLinear,red:c[0],green:c[1],blue:c[2])
}

struct Swatch: View {
    var material: Record
    var body: some View {
        let color = shade(material)
        let glass = material["kind"] as? String == "dielectric"
        let metal = material["kind"] as? String == "conductor" ||
            ((material["inputs"] as? Record)?["base_metalness"] as? Double ?? 0) >= 0.5
        Circle().fill(color)
            .overlay(Circle().fill(RadialGradient(colors:glass ?
                [.white,.black.opacity(0.8),.black.opacity(0.52),.white.opacity(0.65)] :
                [.white.opacity(metal ? 1 : 0.45),.clear,.black.opacity(0.20),.black.opacity(0.78)],
                center:UnitPoint(x:0.32,y:0.23),startRadius:0,endRadius:glass ? 14 : 13)))
            .overlay(Circle().strokeBorder(.white.opacity(0.17),lineWidth:0.6))
            .frame(width:17,height:17)
    }
}

struct Outline: View {
    @ObservedObject var model: Workspace
    @State private var objects = true
    @State private var lights = true
    @State private var materials = true
    @State private var search = false
    @State private var query = ""
    @FocusState private var focus: Bool
    func include(_ name: String) -> Bool { query.isEmpty || name.localizedCaseInsensitiveContains(query) }
    var body: some View {
        VStack(spacing:0) {
            HStack {
                if search {
                    TextField("Filter scene",text:$query).textFieldStyle(.plain).focused($focus)
                        .onExitCommand { search = false; query = "" }
                } else {
                    Text("Scene").font(.system(size:14,weight:.semibold))
                }
                Spacer()
                Tool(search ? "xmark" : "magnifyingglass",search ? "Clear filter" : "Filter scene",size:13) {
                    search.toggle(); query = ""; focus = search
                }
            }.padding(.leading,17).padding(.trailing,9).frame(height:45)
            Rule()
            ScrollView {
                LazyVStack(spacing:1) {
                    if include("Render camera") {
                        OutlineRow(label:"Render camera",selected:model.selection == .camera,
                                   action:{ model.select(.camera) }) {
                            Image(systemName:"video").foregroundStyle(Theme.accent)
                        } trailing: { }
                    }
                    if include("Fog") {
                        OutlineRow(label:"Fog",selected:model.selection == .fog,action:{ model.select(.fog) }) {
                            Image(systemName:"cloud.fog").foregroundStyle(Theme.accent)
                        } trailing: {
                            Text(model.fogMode).font(Theme.label).foregroundStyle(Theme.muted)
                        }
                    }
                    if let first = model.pointOrder.first, include("Particles") {
                        OutlineRow(label:"Particles",selected:{
                            if case .particle = model.selection { return true }
                            return false
                        }(),action:{ model.select(.particle(first)) }) {
                            Image(systemName:"sparkles").foregroundStyle(Theme.gold)
                        } trailing: {
                            Text(model.pointOrder.count.formatted()).font(Theme.label).foregroundStyle(Theme.muted)
                        }
                    }
                    let items = model.shot.instances
                    GroupLabel(label:"Objects",count:items.count,expanded:$objects).padding(.top,8)
                    if objects {
                        ForEach(items.indices,id:\.self) { i in
                            if include(model.objectName(i)) {
                                let visible = items[i]["mask"] as? Int != 0
                                OutlineRow(label:model.objectName(i),selected:model.selection == .object(i),
                                           action:{ model.select(.object(i)) }) {
                                    Image(systemName:"cube").font(.system(size:13)).foregroundStyle(Theme.muted)
                                } trailing: {
                                    Button {
                                        model.toggleVisibility(i)
                                    } label: {
                                        Image(systemName:visible ? "eye" : "eye.slash")
                                            .font(.system(size:12)).foregroundStyle(Theme.muted)
                                            .frame(width:21,height:25).contentShape(Rectangle())
                                    }.buttonStyle(.plain).disabled(model.exploring).help(visible ? "Hide from all rays" : "Show object")
                                        .accessibilityLabel("\(visible ? "Hide" : "Show") \(model.objectName(i))")
                                }.opacity(visible ? 1 : 0.52)
                            }
                        }
                    }
                    let lamps = model.shot.lights
                    if !lamps.isEmpty {
                        GroupLabel(label:"Lights",count:lamps.count,expanded:$lights).padding(.top,8)
                        if lights {
                            ForEach(lamps.indices,id:\.self) { i in
                                if include(model.lightName(i)) {
                                    OutlineRow(label:model.lightName(i),selected:model.selection == .light(i),
                                               action:{ model.select(.light(i)) }) {
                                        Image(systemName:lamps[i]["kind"] as? String == "sun" ? "sun.max" : "lightbulb")
                                            .foregroundStyle(Theme.gold)
                                    } trailing: { }
                                }
                            }
                        }
                    }
                    let surfaces = model.shot.materials
                    GroupLabel(label:"Materials",count:surfaces.count,expanded:$materials).padding(.top,8)
                    if materials {
                        ForEach(surfaces.indices,id:\.self) { i in
                            if include(model.materialName(i)) {
                                OutlineRow(label:model.materialName(i),selected:model.selection == .material(i),
                                           action:{ model.select(.material(i)) }) {
                                    Swatch(material:surfaces[i])
                                } trailing: { }
                            }
                        }
                    }
                }.padding(.horizontal,8).padding(.vertical,9)
            }
        }.frame(width:212).background(Theme.base)
    }
}
