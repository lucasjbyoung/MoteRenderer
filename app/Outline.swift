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
    @State private var search = false
    @State private var query = ""
    @State private var closed = Set<String>()
    @State private var sections = [SceneKind:[SceneTree.Row]]()
    @State private var counts = [SceneKind:Int]()
    @FocusState private var focus: Bool
    func include(_ name:String) -> Bool { query.isEmpty || name.localizedCaseInsensitiveContains(query) }
    func refresh() {
        let matches = model.sceneEntries.filter { $0.matches(query) }
        let groups = Dictionary(grouping:matches,by:\.kind)
        counts = groups.mapValues(\.count)
        sections = groups.mapValues {
            SceneTree.rows($0,kind:$0[0].kind,order:model.sceneOrder,closed:closed)
        }
    }
    func toggle(_ key:String) {
        if !closed.insert(key).inserted { closed.remove(key) }
        refresh()
    }
    func startSearch() {
        search = true
        DispatchQueue.main.async { focus = true }
    }
    func clear() { query = ""; search = false }
    var body: some View {
        VStack(spacing:0) {
            HStack(spacing:3) {
                if search {
                    TextField("Filter scene",text:$query).textFieldStyle(.plain).focused($focus)
                        .onExitCommand { clear() }
                } else {
                    Text("Scene").font(.system(size:14,weight:.semibold))
                }
                Spacer(minLength:0)
                Menu {
                    Picker("Sort by",selection:$model.sceneOrder) {
                        ForEach(SceneOrder.allCases,id:\.self) { Text($0.rawValue).tag($0) }
                    }.pickerStyle(.inline)
                    Divider()
                    Button("Expand All") { closed.removeAll(); refresh() }
                    Button("Collapse All") { closed = Set(SceneKind.allCases.map(\.rawValue)); refresh() }
                } label: {
                    Image(systemName:"arrow.up.arrow.down").frame(width:22,height:27)
                }.flatMenu().help("Sort scene items or expand groups").accessibilityLabel("Outline order")
                Tool("checklist","Organise scene and edit multiple items",size:14) {
                    model.organiser = OrganiserRequest(filter:query,plan:BatchPlan(action:.folder))
                }.disabled(!model.canOrganise)
                Tool(search ? "xmark" : "magnifyingglass",search ? "Clear filter" : "Filter scene (⌘F)",size:13) {
                    if search { clear() } else { startSearch() }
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
                        } trailing: { Text(model.fogMode).font(Theme.label).foregroundStyle(Theme.muted) }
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
                    ForEach(SceneKind.allCases,id:\.self) { kind in
                        if let count = counts[kind] {
                            GroupLabel(label:kind.rawValue,count:count,expanded:Binding(
                                get:{ !closed.contains(kind.rawValue) },set:{ _ in toggle(kind.rawValue) }))
                                .padding(.top,8)
                            if !closed.contains(kind.rawValue) {
                                ForEach(sections[kind] ?? []) { row in
                                    if let entry = row.entry {
                                        item(entry).padding(.leading,CGFloat(row.depth)*9)
                                    } else {
                                        Button { toggle(row.id) } label: {
                                            HStack(spacing:6) {
                                                Image(systemName:closed.contains(row.id) ? "chevron.right" : "chevron.down")
                                                    .font(.system(size:10)).frame(width:10)
                                                Image(systemName:"folder").foregroundStyle(Theme.accent)
                                                Text(row.title).lineLimit(1)
                                                Spacer(minLength:0)
                                                Text("\(row.count)").foregroundStyle(Theme.muted)
                                            }.font(Theme.label).padding(.leading,12+CGFloat(row.depth)*9)
                                                .padding(.trailing,10).frame(height:29).contentShape(Rectangle())
                                        }.buttonStyle(.plain).help(row.id)
                                    }
                                }
                            }
                        }
                    }
                    if counts.isEmpty && !include("Render camera") && !include("Fog") &&
                        (model.pointOrder.isEmpty || !include("Particles")) {
                        Text("No matching items").foregroundStyle(Theme.muted).padding()
                    }
                }.padding(.horizontal,8).padding(.vertical,9)
            }
        }.frame(width:212).background(Theme.base)
        .onAppear { refresh(); if model.findRequest > 0 { startSearch() } }
        .onChange(of:model.outlineVersion) { refresh() }
        .onChange(of:model.sceneOrder) { refresh() }
        .onChange(of:query) { if !query.isEmpty { closed.removeAll() }; refresh() }
        .onChange(of:model.findRequest) { if model.findRequest > 0 { startSearch() } }
        .onChange(of:focus) { if focus { model.findRequest = 0 } }
    }
    func item(_ row:SceneEntry) -> some View {
        OutlineRow(label:row.name,selected:model.selection == row.id,action:{ model.select(row.id) }) {
            switch row.kind {
            case .object:Image(systemName:"cube").foregroundStyle(Theme.muted)
            case .light:Image(systemName:row.detail == "Sun" ? "sun.max" : "lightbulb").foregroundStyle(Theme.gold)
            case .material:
                let list = model.shot.materials
                if list.indices.contains(row.index) { Swatch(material:list[row.index]) }
            }
        } trailing: {
            if row.kind == .object {
                Button { model.toggleVisibility(row.index) } label: {
                    Image(systemName:row.visible ? "eye" : "eye.slash").font(.system(size:12))
                        .foregroundStyle(Theme.muted).frame(width:21,height:25).contentShape(Rectangle())
                }.buttonStyle(.plain).disabled(model.exploring || row.detail == "Vessel")
                    .help(row.detail == "Vessel" ? "An open vessel must stay visible." : row.visible ? "Hide from all rays" : "Show object")
                    .accessibilityLabel("\(row.visible ? "Hide" : "Show") \(row.name)")
            }
        }.opacity(row.visible ? 1 : 0.52).help(row.path + " · " + row.detail)
        .contextMenu {
            Button("Rename…") { model.organise(row) }.disabled(!model.canOrganise)
            Button("Move to Group…") {
                model.organiser = OrganiserRequest(scope:row.kind,focused:row.id,plan:BatchPlan(action:.folder,group:row.group))
            }.disabled(!model.canOrganise)
            Button("Edit \(row.kind.rawValue)…") {
                model.organiser = OrganiserRequest(scope:row.kind,filter:query,plan:BatchPlan(action:.folder))
            }.disabled(!model.canOrganise)
        }
    }
}
