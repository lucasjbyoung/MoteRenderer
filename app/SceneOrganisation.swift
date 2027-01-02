import SwiftUI

enum SceneKind: String, CaseIterable, Hashable {
    case object = "Objects", light = "Lights", material = "Materials"
    var symbol:String {
        switch self { case .object:return "cube"; case .light:return "lightbulb"; case .material:return "circle.lefthalf.filled" }
    }
    func selection(_ i:Int) -> Selection {
        switch self { case .object:return .object(i); case .light:return .light(i); case .material:return .material(i) }
    }
}

enum SceneOrder:String, CaseIterable {
    case original = "Scene order", name = "Name A–Z", reverse = "Name Z–A", type = "Type"
}

struct SceneEntry:Identifiable {
    let kind:SceneKind
    let index:Int
    let name,group,detail:String
    let visible:Bool
    var id:Selection { kind.selection(index) }
    var path:String { group.isEmpty ? name : group + "/" + name }
    func matches(_ text:String) -> Bool {
        text.isEmpty || name.localizedCaseInsensitiveContains(text) ||
        group.localizedCaseInsensitiveContains(text) || detail.localizedCaseInsensitiveContains(text)
    }
    static func sorted(_ items:[Self],_ order:SceneOrder) -> [Self] {
        guard order != .original else { return items }
        return items.sorted { a,b in
            if order == .type, a.detail != b.detail { return a.detail.localizedStandardCompare(b.detail) == .orderedAscending }
            let result = a.name.localizedStandardCompare(b.name)
            return result == (order == .reverse ? .orderedDescending : .orderedAscending)
        }
    }
}

// Flatten only expanded folders for the sidebar's lazy stack. Records and
// animation targets always keep their original indices, even for equal names.
struct SceneTree {
    struct Row:Identifiable {
        let id:String
        let title:String
        let depth:Int
        let entry:SceneEntry?
        let count:Int
    }
    private final class Branch {
        var children = [String:Branch]()
        var names = [String]()
        var items = [SceneEntry]()
        var count = 0
    }
    static func rows(_ items:[SceneEntry],kind:SceneKind,order:SceneOrder,closed:Set<String>) -> [Row] {
        let root = Branch()
        for item in items {
            var branch = root
            for name in item.group.split(separator:"/").map(String.init) {
                if branch.children[name] == nil {
                    branch.children[name] = Branch()
                    branch.names.append(name)
                }
                branch = branch.children[name]!
                branch.count += 1
            }
            branch.items.append(item)
        }
        var rows = [Row]()
        func append(_ node:Branch,_ prefix:String,_ depth:Int) {
            let names = order == .original ? node.names : node.names.sorted {
                $0.localizedStandardCompare($1) == (order == .reverse ? .orderedDescending : .orderedAscending)
            }
            for name in names {
                let child = node.children[name]!, id = prefix+"/"+name
                rows.append(Row(id:id,title:name,depth:depth,entry:nil,count:child.count))
                if !closed.contains(id) { append(child,id,depth+1) }
            }
            for item in SceneEntry.sorted(node.items,order) {
                rows.append(Row(id:"i\(item.index)",title:item.name,depth:depth,entry:item,count:0))
            }
        }
        append(root,kind.rawValue,0)
        return rows
    }
}

enum BatchEdit: String, CaseIterable {
    case replace = "Find and Replace", folder = "Move to Group", ungroup = "Remove from Group"
    case hide = "Hide Objects", show = "Show Objects", dim = "Halve Light Power", boost = "Double Light Power"
    case darken = "Darken Materials", lighten = "Lighten Materials", reset = "Reset Names"
    var isMetadata:Bool { [.replace,.folder,.ungroup,.reset].contains(self) }
    var kind:SceneKind? {
        switch self {
        case .hide,.show: return .object
        case .dim,.boost: return .light
        case .darken,.lighten: return .material
        default:return nil
        }
    }
    var hint:String {
        switch self {
        case .replace:return "Replaces literal text in display names. Animation IDs stay unchanged."
        case .folder:return "Separate levels with /, for example Forest/North. Each category has its own folders."
        case .ungroup:return "Move the selection back to the root of each category."
        case .hide,.show:return "Change whole-object visibility. Animated masks can override this setting."
        case .boost,.dim:return "Scale the base light values. Animated channels can override this setting."
        case .darken,.lighten:return "Move plain diffuse and conductor colours 20% toward black or white. Excludes colour maps."
        case .reset:return "Remove custom labels and use automatic names."
        }
    }
    static func validName(_ value:String,limit:Int = 128) -> Bool {
        !value.isEmpty && value.utf16.count <= limit && value.rangeOfCharacter(from:.controlCharacters) == nil &&
        value == value.trimmingCharacters(in:.whitespacesAndNewlines)
    }
    static func validGroup(_ path:String) -> Bool {
        let names = path.components(separatedBy:"/")
        return names.count <= 8 && validName(path,limit:256) && names.allSatisfy { validName($0,limit:64) }
    }
}

struct BatchPlan {
    var action:BatchEdit = .replace
    var find = "", replacement = "", group = ""
    var exactCase = false
    var options:String.CompareOptions { exactCase ? [.literal] : [.caseInsensitive,.literal] }
    func renamed(_ name:String) -> String {
        name.replacingOccurrences(of:find,with:replacement,options:options)
    }
    func accepts(_ row:SceneEntry) -> Bool {
        if let kind = action.kind, row.kind != kind { return false }
        switch action {
        case .replace:return find.isEmpty || row.name.range(of:find,options:options) != nil
        case .hide:return row.visible && row.detail != "Vessel"
        case .show:return !row.visible
        case .ungroup:return !row.group.isEmpty
        case .darken,.lighten:return ["Diffuse","Conductor"].contains(row.detail)
        default:return true
        }
    }
}

struct OrganiserRequest:Identifiable {
    let id = UUID()
    var scope:SceneKind?
    var filter = ""
    var focused:Selection?
    var plan = BatchPlan()
}

extension Workspace {
    var canOrganise:Bool { source != nil && !loading && !saving && !exploring && !region.active &&
        !checkingFog && surfaceDraft == nil && !scrubbing }
    func organise(_ item:SceneEntry) {
        organiser = OrganiserRequest(scope:item.kind,focused:item.id,plan:BatchPlan(find:item.name,replacement:item.name))
    }

    // Only one copy of each affected array and one undo entry per batch.
    // Validate the entire batch before publishing any changes.
    func apply(_ plan:BatchPlan,to selected:[SceneEntry]) throws {
        guard canOrganise, !selected.isEmpty else { throw AppError("Choose editable scene items.") }
        if plan.action == .folder && !BatchEdit.validGroup(plan.group) {
            throw AppError("Use 1–8 non-empty group names of up to 64 characters each, 256 in total. Trim spaces.")
        }
        if plan.action == .replace && plan.find.isEmpty { throw AppError("Enter text to find.") }
        var doc = shot.scene, changed = false
        let originalObjects = originalInstances
        for (kind,rows) in Dictionary(grouping:selected,by:\.kind) {
            var list:[Record]
            switch kind {
            case .object: list = shot.instances
            case .light: list = shot.lights
            case .material: list = shot.materials
            }
            for row in rows {
                let i = row.index
                guard list.indices.contains(i),plan.accepts(row) else { throw AppError("Selection changed. Try again.") }
                var item = list[i]
                switch plan.action {
                case .replace:
                    let label = plan.renamed(row.name)
                    guard BatchEdit.validName(label) else { throw AppError("Use names of 1–128 characters without leading or trailing spaces.") }
                    if row.name == label { continue }
                    item["label"] = label
                case .reset:
                    guard item.removeValue(forKey:"label") != nil else { continue }
                case .folder:
                    if row.group == plan.group { continue }
                    item["group"] = plan.group
                case .ungroup:item.removeValue(forKey:"group")
                case .hide:item["mask"] = 0
                case .show:
                    let mask = originalObjects[i]["mask"] as? Int ?? 255
                    item["mask"] = mask == 0 ? 255 : mask
                case .dim,.boost:
                    let key = ["point":"intensity","sun":"irradiance"][item["kind"] as? String ?? ""] ?? "emission"
                    guard let rgb = item[key] as? [Double] else { throw AppError("Unsupported light.") }
                    let next = rgb.map { $0 * (plan.action == .dim ? 0.5 : 2) }
                    guard next.allSatisfy({ $0 <= 1e20 }) else { throw AppError("Light power exceeds the supported range.") }
                    item[key] = next
                case .darken,.lighten:
                    guard let rgb = item["color"] as? [Double],(item["maps"] as? Record)?["color"] == nil else {
                        throw AppError("Choose materials with plain colours.")
                    }
                    item["color"] = rgb.map { 0.8 * $0 + (plan.action == .darken ? 0 : 0.2) }
                }
                list[i] = item
                changed = true
            }
            switch kind {
            case .object:doc["instances"] = list
            case .material:doc["materials"] = list
            case .light:
                if doc["light"] != nil { doc["light"] = list[0] } else { doc["lights"] = list }
            }
        }
        guard changed else { throw AppError("The selection already has these settings.") }
        if !plan.action.isMetadata { try MREngine.validate(doc) }
        edit(action:.batch(plan.action)) { $0.scene = doc }
    }
}
