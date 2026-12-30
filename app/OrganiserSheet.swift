import SwiftUI

struct OrganiserSheet:View {
    @ObservedObject var model:Workspace
    @State private var request:OrganiserRequest
    @State private var picked:Set<Selection>
    @State private var error:String?
    @FocusState private var focus:Field?
    enum Field { case find, replacement, group }

    init(model:Workspace,request:OrganiserRequest) {
        self.model = model
        _request = State(initialValue:request)
        _picked = State(initialValue:request.focused.map { [$0] } ?? [])
    }
    var plan:BatchPlan { request.plan }
    var results:[SceneEntry] {
        let scope = plan.action.kind ?? request.scope
        let list = model.sceneEntries.filter { row in
            (scope == nil || row.kind == scope) && plan.accepts(row) && row.matches(request.filter)
        }
        return SceneEntry.sorted(list,model.sceneOrder)
    }
    var controls:some View {
        VStack(alignment:.leading,spacing:10) {
            HStack {
                Picker("Action",selection:$request.plan.action) {
                    ForEach(BatchEdit.allCases,id:\.self) { Text($0.rawValue).tag($0) }
                }.frame(width:221)
                Spacer()
                Picker("Scope",selection:$request.scope) {
                    Text("All items").tag(SceneKind?.none)
                    ForEach(SceneKind.allCases,id:\.self) { Text($0.rawValue).tag(Optional($0)) }
                }.labelsHidden().frame(width:130).disabled(plan.action.kind != nil)
                TextField("Filter by name, type or group",text:$request.filter)
                    .textFieldStyle(.roundedBorder).frame(width:224)
            }
            if plan.action == .replace {
                HStack {
                    TextField("Find in names",text:$request.plan.find).focused($focus,equals:.find)
                    Image(systemName:"arrow.right").foregroundStyle(Theme.muted)
                    TextField("Replace with",text:$request.plan.replacement).focused($focus,equals:.replacement)
                    Toggle("Match case",isOn:$request.plan.exactCase)
                }.textFieldStyle(.roundedBorder)
            } else if plan.action == .folder {
                HStack {
                    TextField("Group path",text:$request.plan.group).focused($focus,equals:.group).textFieldStyle(.roundedBorder)
                    Menu("Existing Groups") {
                        let paths = Set(model.sceneEntries.map(\.group).filter { !$0.isEmpty })
                        if paths.isEmpty { Text("No groups yet") }
                        ForEach(paths.sorted(),id:\.self) { path in Button(path) { request.plan.group = path } }
                    }.fixedSize()
                }
            }
            Text(plan.action.hint).font(Theme.label).foregroundStyle(Theme.subtle).lineLimit(2)
        }.padding(.horizontal,22).padding(.vertical,14)
    }
    func entry(_ row:SceneEntry) -> some View {
        HStack(spacing:10) {
            Image(systemName:row.kind.symbol).frame(width:16)
            VStack(alignment:.leading,spacing:3) {
                Text(row.name).lineLimit(1).truncationMode(.middle)
                Text("\(row.kind.rawValue) · \(row.index+1) · \(row.detail)" +
                     (row.group.isEmpty ? "" : " · \(row.group)")).font(.caption)
                    .foregroundStyle(.secondary).lineLimit(1).truncationMode(.middle)
            }
            Spacer(minLength:8)
            if plan.action == .replace && !plan.find.isEmpty {
                let next = plan.renamed(row.name)
                Image(systemName:"arrow.right").foregroundStyle(.secondary)
                Text(next.isEmpty ? "Empty name" : next).lineLimit(1).truncationMode(.middle)
                    .foregroundStyle(BatchEdit.validName(next) ? Color.primary : Theme.gold)
                    .frame(maxWidth:236,alignment:.leading)
            }
        }.padding(.vertical,3).contentShape(Rectangle()).help(row.path)
    }
    var body:some View {
        let rows = results
        let selected = rows.filter { picked.contains($0.id) }
        VStack(spacing:0) {
            HStack(spacing:9) {
                Image(systemName:"checklist").foregroundStyle(Theme.accent)
                Text("Organise Scene").font(.headline)
                GuideButton(topic:"organise")
                Spacer()
                Text("\(selected.count) selected · \(rows.count) matches").font(Theme.label.monospacedDigit())
                Button("Select Matches") { picked = Set(rows.map(\.id)) }.disabled(rows.isEmpty)
                Button("Clear") { picked.removeAll() }.disabled(picked.isEmpty)
            }.padding(.horizontal,22).frame(height:56).background(Theme.bar)
            Rule()
            controls
            Rule()
            List(selection:$picked) {
                ForEach(rows) { row in entry(row).tag(row.id) }
            }.listStyle(.plain).scrollContentBackground(.hidden).background(Theme.canvas)
                .overlay { if rows.isEmpty { Text("No matches for this action").foregroundStyle(Theme.muted) } }
            Rule()
            HStack(spacing:12) {
                Text(error ?? "⌘-click or Shift-click to select rows. Only visible selections change.")
                    .font(Theme.label).foregroundStyle(error == nil ? Theme.subtle : Theme.gold)
                    .fixedSize(horizontal:false,vertical:true).lineLimit(3)
                Spacer(minLength:0)
                Button("Cancel") { model.organiser = nil }.keyboardShortcut(.cancelAction)
                Button("Apply to \(selected.count)") {
                    do {
                        try model.apply(plan,to:selected)
                        model.organiser = nil
                    } catch { self.error = error.localizedDescription }
                }.buttonStyle(.borderedProminent).disabled(selected.isEmpty || !model.canOrganise ||
                    (plan.action == .replace && plan.find.isEmpty) || (plan.action == .folder && plan.group.isEmpty))
            }.padding(.horizontal,22).frame(height:66).background(Theme.bar)
        }.frame(width:680,height:494).foregroundStyle(Theme.text).background(Theme.base)
            .onChange(of:request.plan.action) { _,action in
                error = nil
                if let kind = action.kind { request.scope = kind }
                focus = action == .replace ? .find : action == .folder ? .group : nil
            }
            .onChange(of:model.outlineVersion) { model.organiser = nil }
            .onAppear { focus = plan.action == .folder ? .group : request.focused == nil ? .find : .replacement }
    }
}
