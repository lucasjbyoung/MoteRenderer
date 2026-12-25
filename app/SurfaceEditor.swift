import SwiftUI

// Socket identity, order, type and bounds come from the renderer build.
struct SurfaceInput: Identifiable {
    let id: String
    let group: String
    let spec: [AnyHashable:Any]
    var type: String { spec["type"] as! String }
    var label: String {
        let key = String(id.dropFirst(group.count+1))
        let special = ["ior":"IOR","color":"Colour","roughness_anisotropy":"Anisotropy",
                       "dispersion_abbe_number":"Abbe number","depth":"Depth (m)","radius":"Radius (m)",
                       "thickness":"Thickness (µm)","thin_walled":"Thin walled","luminance":"Luminance (nt)"]
        let text = key.replacingOccurrences(of:"_",with:" ")
        return special[key] ?? text.prefix(1).uppercased()+text.dropFirst()
    }
    static let groups = ["base","specular","transmission","subsurface","coat","fuzz","thin_film","emission","geometry"]
    static let all: [SurfaceInput] = MREngine.surfaceSockets().compactMap { name,field in
        guard let group = groups.first(where:{name.hasPrefix($0+"_")}) else { return nil }
        return SurfaceInput(id:name,group:group,spec:field)
    }.sorted { ($0.spec["socket"] as! Int) < ($1.spec["socket"] as! Int) }

    // A mapped input stays wired. Allow the Constant × Image factors generated
    // by Mote's glTF translator to be adjusted in place without replacing a link.
    func factor(in material:Record) -> String? {
        let inputs = material["inputs"] as? Record
        guard let node = (inputs?[id] as? Record)?["node"] as? String,
              node == ["base_color":"tint","base_metalness":"base_metalness","specular_roughness":"specular_roughness"][id],
              let nodes = material["nodes"] as? [String:Record], let op = nodes[node],
              op["op"] as? String == "multiply", op["type"] as? String == type,
              let operands = op["inputs"] as? Record, operands["in1"] is Record,
              let constant = operands["in2"], constant is Double || constant is [Double] else { return nil }
        return node
    }
    func effective(in material:Record) -> Any? {
        if let node = factor(in:material), let nodes = material["nodes"] as? [String:Record] {
            return (nodes[node]?["inputs"] as? Record)?["in2"]
        }
        return (material["inputs"] as? Record)?[id] ?? spec["default"]
    }
    func assign(_ value:Any?,in material:inout Record) throws {
        var inputs = material["inputs"] as? Record ?? [:]
        if inputs[id] is Record {
            guard let node = factor(in:material), let value else {
                throw AppError("Edit the connected graph to change this input.")
            }
            var nodes = material["nodes"] as! [String:Record]
            var operands = nodes[node]!["inputs"] as! Record
            operands["in2"] = value
            nodes[node]!["inputs"] = operands
            material["nodes"] = nodes
        } else {
            inputs[id] = value
            material["inputs"] = inputs
        }
    }
}

struct SurfaceEditor: View {
    @ObservedObject var model: Workspace
    let index: Int
    @State private var expanded: Set<String> = ["base","specular"]
    var material: Record { model.surfaceDraft?[index] ?? model.shot.materials[index] }

    func change(_ field:SurfaceInput,_ value:Any?) { model.editInput(index,field.id,value) }

    @ViewBuilder func control(_ field:SurfaceInput) -> some View {
        let value = field.effective(in:material)
        let rgb = field.type == "color3"
        let inputs = material["inputs"] as? Record
        let factor = field.factor(in:material)
        let connected = value as? Record
        VStack(alignment:.leading,spacing:6) {
            HStack(spacing:4) {
                Text(field.label).lineLimit(1).minimumScaleFactor(0.8).foregroundStyle(Theme.subtle)
                Spacer(minLength:2)
                if factor != nil {
                    Image(systemName:"link").foregroundStyle(Theme.accent).help("Multiplier for the connected texture")
                } else if inputs?[field.id] != nil && connected == nil {
                    Tool("arrow.counterclockwise","Reset "+field.label,size:10) { change(field,nil) }
                }
                if let connected {
                    Label(connected["node"] as? String ?? "Graph",systemImage:"link").font(.caption)
                        .foregroundStyle(Theme.accent).lineLimit(1)
                } else if field.type == "float" {
                    let lo = field.spec["minimum"] as! Double, hi = field.spec["maximum"] as! Double
                    ValueField(title:field.label,value:value as! Double,digits:4,range:lo...hi) {
                        change(field,$0)
                    }.frame(width:80)
                } else if field.type == "boolean" {
                    Toggle(field.label,isOn:Binding(get:{value as? Bool ?? false},set:{change(field,$0)}))
                        .toggleStyle(.switch).controlSize(.small).labelsHidden()
                } else if let v = value as? [Double], rgb {
                    ColorPicker(field.label,selection:Binding(get:{
                        Color(.sRGBLinear,red:v[0],green:v[1],blue:v[2])
                    },set:{ picked in
                        let space = NSColorSpace(cgColorSpace:CGColorSpace(name:CGColorSpace.extendedLinearSRGB)!)!
                        if let color = NSColor(picked).usingColorSpace(space) {
                            change(field,[color.redComponent,color.greenComponent,color.blueComponent].map { min(1,max(0,Double($0))) })
                        }
                    }),supportsOpacity:false).labelsHidden()
                } else if value == nil {
                    Button("Override…") { change(field,field.id.contains("tangent") ? [1.0,0,0] : [0.0,0,1]) }
                        .controlSize(.small)
                }
            }
            if let v = value as? [Double] {
                HStack(spacing:5) {
                    ForEach(0..<3,id:\.self) { i in
                        let channel = (rgb ? ["R","G","B"] : ["X","Y","Z"])[i]
                        ValueField(title:field.label+" "+channel,value:v[i],digits:4,range:rgb ? 0...1 : -1e8...1e8) { n in
                            var next = field.effective(in:material) as? [Double] ?? v
                            next[i] = n
                            change(field,next)
                        }
                    }
                }
            }
        }.help(field.spec["description"] as? String ?? field.id)
    }

    var body: some View {
        ForEach(SurfaceInput.groups,id:\.self) { group in
            VStack(alignment:.leading,spacing:10) {
                Button {
                    if expanded.contains(group) { expanded.remove(group) } else { expanded.insert(group) }
                } label: {
                    HStack {
                        Text(group.replacingOccurrences(of:"_",with:" ").capitalized).font(.system(size:13,weight:.semibold))
                        Spacer()
                        Image(systemName:expanded.contains(group) ? "chevron.down" : "chevron.right")
                            .font(.system(size:10,weight:.semibold)).foregroundStyle(Theme.muted)
                    }.contentShape(Rectangle())
                }.buttonStyle(.plain)
                if expanded.contains(group) {
                    ForEach(SurfaceInput.all.filter{$0.group == group}) { field in control(field) }
                }
            }.padding(.horizontal,16).padding(.vertical,12)
            Rule()
        }
        Text("RGB entries are linear. Linked values show the texture multiplier or the source node.")
            .font(.caption).foregroundStyle(Theme.muted).padding(15)
    }
}
