import SwiftUI

struct InspectorGroup<Content: View>: View {
    let title: String
    let icon: String
    let topic: String
    @ViewBuilder var content: () -> Content
    @State private var expanded = true
    var body: some View {
        VStack(spacing:11) {
            HStack(spacing:6) {
                Button { expanded.toggle() } label: {
                    HStack(spacing:8) {
                        Image(systemName:icon).font(.system(size:13,weight:.medium)).foregroundStyle(Theme.muted).frame(width:16)
                        Text(title).font(.system(size:13,weight:.semibold)).lineLimit(1).truncationMode(.middle)
                        Spacer()
                        Image(systemName:"chevron.down").font(.system(size:10,weight:.semibold)).foregroundStyle(Theme.muted)
                            .rotationEffect(.degrees(expanded ? 0 : -90))
                    }.contentShape(Rectangle())
                }.buttonStyle(.plain)
                GuideButton(topic:topic)
            }
            if expanded { content() }
        }.padding(.horizontal,16).padding(.vertical,14)
        Rule()
    }
}

struct ValueField: View {
    let title: String
    let value: Double
    var digits: Int = 0
    var range: ClosedRange<Double>
    var onEdit: (Double) -> Void
    @State private var text = ""
    @FocusState private var active: Bool
    var string: String { String(format:"%.*f",digits,value) }
    func commit() {
        if text != string, let number = Double(text), range.contains(number),
           digits > 0 || number.rounded() == number {
            onEdit(number)
        } else if text != string {
            NSSound.beep()
        }
        text = string
    }
    var body: some View {
        TextField(title,text:$text)
            .accessibilityLabel(title).multilineTextAlignment(.trailing).textFieldStyle(.plain)
            .font(.system(size:12,weight:.medium).monospacedDigit()).foregroundStyle(Theme.text)
            .padding(.horizontal,9).frame(height:28).well().focused($active)
            .onAppear { text = string }
            .onChange(of:value) { _,_ in text = string }
            .onChange(of:active) { _,editing in if !editing { commit() } }
            .onSubmit { active = false }
            .onExitCommand { text = string; active = false }
            .help("\(title) · \(range.lowerBound.formatted()) – \(range.upperBound.formatted())")
    }
}

struct SettingRow<Content: View>: View {
    let title: String
    @ViewBuilder var content: () -> Content
    var body: some View {
        HStack(spacing:8) {
            Text(title).foregroundStyle(Theme.subtle).lineLimit(1)
            Spacer(minLength:0)
            content()
        }.font(Theme.body).frame(minHeight:22)
    }
}

struct Choices: View {
    let label: String
    let selected: String
    let names: [String]
    let change: (String) -> Void
    var body: some View {
        Menu {
            ForEach(names,id:\.self) { item in
                Button { change(item) } label: {
                    if item == selected { Label(item,systemImage:"checkmark") } else { Text(item) }
                }
            }
        } label: {
            HStack(spacing:6) {
                Text(selected).lineLimit(1).font(Theme.label)
                Spacer(minLength:0)
                Image(systemName:"chevron.up.chevron.down").font(.system(size:9,weight:.semibold)).foregroundStyle(Theme.muted)
            }.padding(.horizontal,9).frame(width:130,height:28).well()
        }.flatMenu().accessibilityLabel(label)
    }
}

struct SceneHistory: View {
    @ObservedObject var model: Workspace
    var body: some View {
        HStack(spacing:14) {
            Button { model.undo() } label: {
                Label("Undo",systemImage:"arrow.uturn.backward")
            }.help(model.undoTitle+" (⌘Z)").disabled(!model.canUndo)
            Button { model.undo(true) } label: {
                Label("Redo",systemImage:"arrow.uturn.forward")
            }.help(model.redoTitle+" (⇧⌘Z)").disabled(!model.canRedo)
            Spacer(minLength:0)
            if model.region.active {
                Button("Done") { model.toggleRegion() }
            } else if !model.exploring {
                Button { model.restore() } label: {
                    Label("Reset",systemImage:"arrow.counterclockwise")
                }.help("Reset scene").disabled(!model.canUndo)
            }
        }.buttonStyle(.plain).font(Theme.label).foregroundStyle(Theme.subtle)
            .padding(.horizontal,14).frame(height:42)
    }
}

struct Inspector: View {
    @ObservedObject var model: Workspace
    @State private var locked = true
    var shot: Shot { model.shot }
    var body: some View {
        VStack(spacing:0) {
            HStack(spacing:2) {
                ForEach(Panel.allCases,id:\.self) { tab in
                    Button { model.panel = tab } label: {
                        Text(tab.rawValue).font(Theme.label).frame(maxWidth:.infinity,maxHeight:.infinity)
                            .foregroundStyle(model.panel == tab ? Theme.text : Theme.muted)
                            .overlay(alignment:.bottom) {
                                if tab == model.panel { Rectangle().fill(Theme.accent).frame(height:2) }
                            }.contentShape(Rectangle())
                    }.buttonStyle(.plain)
                }
            }.frame(height:45).padding(.horizontal,8)
            Rule()
            ScrollView {
                VStack(spacing:0) {
                    switch model.panel {
                    case .render: renderPanel
                    case .camera: cameraPanel
                    case .selection: properties
                    }
                }.id(model.panel.rawValue + String(model.region.active))
            }
            Rule()
            SceneHistory(model:model)
        }.frame(width:270).background(Theme.base)
    }

    func option(_ key:String) -> String { shot.options[key] as? String ?? "" }
    func set(_ key:String,_ val:Any) { model.edit(scene:false) { $0.options[key] = val } }
    func integer(_ key:String,_ name:String, _ lower:Int? = nil, _ upper:Int? = nil) -> some View {
        let spec = Shot.registry[key]!
        let low = lower ?? (spec["minimum"] as! Int)
        let high = upper ?? (spec["maximum"] as! Int)
        return ValueField(title:name,value:Double(shot.options[key] as? Int ?? 0),range:Double(low)...Double(high)) {
            let v = Int($0)
            model.edit(scene:false) { s in
                s.options[key] = v
                if key == "spp" && v < s.options["min_spp"] as! Int { s.options["min_spp"] = v }
            }
        }.frame(width:85)
    }
    func menu(_ key:String,_ title:String) -> some View {
        let list = Shot.registry[key]!["enum"] as! [String]
        return Choices(label:title,selected:option(key).capitalized,names:list.map(\.capitalized)) { set(key,$0.lowercased()) }
    }
    func dimension(_ key:String) -> some View {
        let w = key == "width"
        let max = Shot.registry[key]!["maximum"] as! Double
        return ValueField(title:key.capitalized,value:Double(w ? shot.width : shot.height),range:1...max) { n in
            var width = w ? Int(n) : shot.width, height = w ? shot.height : Int(n)
            if locked {
                let ratio = model.basis.width/model.basis.height
                if w { height = Swift.max(1,Int((n/ratio).rounded())) }
                else { width = Swift.max(1,Int((n*ratio).rounded())) }
            }
            guard width <= Int(max) && height <= Int(max) && width*height <= 33554432 else { model.error = "Try a smaller size. The limit is 16,384 pixels per side and 33,554,432 pixels overall."; return }
            model.edit { $0.scene["width"] = width; $0.scene["height"] = height }
        }
    }
    @ViewBuilder var renderPanel: some View {
        PresetBar(model:model)
        if model.region.active { RegionInspector(model:model) }
        InspectorGroup(title:"Engine",icon:"cpu",topic:"inspector") {
            HStack(spacing:3) {
                ForEach(["metal","cpu"],id:\.self) { backend in
                    Button { if shot.backend != backend { set("backend",backend) } } label: {
                        HStack(spacing:6) {
                            Image(systemName:backend == "metal" ? "bolt.fill" : "cpu").font(.system(size:11))
                            Text(backend == "metal" ? "Metal GPU" : "CPU")
                        }.font(Theme.label).frame(maxWidth:.infinity).frame(height:28)
                            .foregroundStyle(shot.backend == backend ? Theme.accent : Theme.subtle)
                            .background(shot.backend == backend ? Theme.selected : .clear,in:RoundedRectangle(cornerRadius:6))
                            .contentShape(Rectangle())
                    }.buttonStyle(.plain)
                }
            }.padding(3).background(Theme.canvas,in:RoundedRectangle(cornerRadius:8))
            SettingRow(title:"Live updates") {
                Toggle("Render after edits",isOn:$model.live).labelsHidden().toggleStyle(.switch).controlSize(.small)
                    .help("Automatically render when settings change")
            }
        }
        InspectorGroup(title:"Resolution",icon:"aspectratio",topic:"inspector") {
            HStack(spacing:7) {
                dimension("width")
                Image(systemName:"multiply").font(.system(size:10)).foregroundStyle(Theme.muted)
                dimension("height")
                Tool(locked ? "lock" : "lock.open","Lock original aspect ratio",on:locked,size:12) { locked.toggle() }
            }
            HStack(spacing:6) {
                ForEach([0.5,1,1.5,2],id:\.self) { scale in
                    let w = max(1,Int((scale*model.basis.width).rounded()))
                    let h = max(1,Int((scale*model.basis.height).rounded()))
                    let chosen = w == shot.width && h == shot.height
                    Button {
                        model.edit { $0.scene["width"] = w; $0.scene["height"] = h }
                    } label: {
                        Text("\(Int(scale*100))%").font(.system(size:11,weight:.medium)).frame(maxWidth:.infinity)
                            .frame(height:23).foregroundStyle(chosen ? Theme.accent : Theme.subtle)
                            .background(chosen ? Theme.selected : Theme.field,in:RoundedRectangle(cornerRadius:5))
                    }.buttonStyle(.plain).disabled(w>16384 || h>16384 || w*h>33554432)
                }
            }
        }
        InspectorGroup(title:"Sampling",icon:"square.stack.3d.up",topic:"sampling") {
            SettingRow(title:shot.adaptive ? "Max samples" : "Samples") { integer("spp","Samples") }
            HStack(spacing:7) {
                ForEach([32,128,512,1024],id:\.self) { n in
                    Button {
                        model.edit(scene:false) { s in
                            s.options["spp"] = n; s.options["min_spp"] = min(n,s.options["min_spp"] as! Int)
                        }
                    } label: {
                        Text(String(n)).font(.system(size:11,weight:.medium)).frame(maxWidth:.infinity).frame(height:23)
                            .foregroundStyle(n == shot.spp ? Theme.accent : Theme.subtle)
                            .background(n == shot.spp ? Theme.selected : Theme.field,in:RoundedRectangle(cornerRadius:5))
                    }.buttonStyle(.plain)
                }
            }
            SettingRow(title:"Sampler") { menu("sampler","Sampler") }
            SettingRow(title:"Pixel filter") { menu("filter","Reconstruction filter") }
            SettingRow(title:"Radius · px") {
                ValueField(title:"Filter radius, 0 for auto",value:Double(shot.options["filter_radius"] as? Int ?? 0)/1000,
                           digits:3,range:0...4) { set("filter_radius",Int(($0*1000).rounded())) }.frame(width:85)
            }.help("Zero selects the default radius. Box 0.5 px, tent 1 px, Gaussian 1.5 px.")
            if shot.animation != nil {
                SettingRow(title:"Seed timing") {
                    Choices(label:"Seed timing",selected:option("seed_mode") == "locked" ? "Locked" : "Per frame",
                            names:["Locked","Per frame"]) { set("seed_mode",$0 == "Locked" ? "locked" : "per_frame") }
                }
            }
            SettingRow(title:"Adaptive") {
                Toggle("Adaptive sampling",isOn:Binding(get:{ shot.adaptive },set:{ set("noise_permille",$0 ? 40 : 0) }))
                    .toggleStyle(.switch).labelsHidden().controlSize(.small)
            }
            if shot.adaptive {
                SettingRow(title:"Target noise ‰") { integer("noise_permille","Noise",1) }
                SettingRow(title:"Minimum") { integer("min_spp","Minimum samples",1,shot.spp) }
                SettingRow(title:"Pilot") { integer("pilot_spp","Pilot samples") }
            }
            SettingRow(title:"Seed") { integer("seed","Random seed") }
        }
        if shot.animation != nil { ShutterControls(model:model) }
        InspectorGroup(title:"Light paths",icon:"point.3.connected.trianglepath.dotted",topic:"inspector") {
            SettingRow(title:"Max depth") { integer("depth","Maximum depth") }
            SettingRow(title:"Roulette start") { integer("roulette","Russian roulette start") }
            if shot.backend == "metal" {
                SettingRow(title:"Hit order") { menu("hit_order","Hit order") }
                    .help("Stable resolves equal-distance hits by object and triangle ID. It takes more GPU time.")
            }
            SettingRow(title:"Light sampling") { menu("light_sampling","Light sampling") }
        }
        InspectorGroup(title:"Passes",icon:"square.3.layers.3d",topic:"export") {
            SettingRow(title:"Auxiliary") {
                Choices(label:"Auxiliary passes",selected:option("aovs").capitalized,names:["None","Geometry","Sampling","All"] + (shot.animation == nil ? [] : ["Motion"])) { value in
                    model.edit(scene:false) { shot in
                        shot.options["aovs"] = value.lowercased()
                        if !MREngine.hasEXR(), value != "None", shot.options["format"] as? String == "images" { shot.options["format"] = "all" }
                    }
                }
            }
            SettingRow(title:"Render set") {
                let names = !MREngine.hasEXR() && option("aovs") != "none" ? ["Raw","All"] : ["Images","Raw","All"]
                Choices(label:"Render set format",selected:option("format").capitalized,names:names) { set("format",$0.lowercased()) }
            }
            Text("Export a render set to save the chosen passes and settings.").font(.caption).foregroundStyle(Theme.muted)
        }
    }

    func camera(_ key:String,_ v:Any) { model.edit { s in var c = s.camera; c[key] = v; s.scene["camera"] = c } }
    func axis(_ name:String,_ xyz:[Double],digits:Int = 3,range:ClosedRange<Double> = -1e6...1e6,change:@escaping ([Double])->Void) -> some View {
        VStack(alignment:.leading,spacing:6) {
            Text(name).foregroundStyle(Theme.subtle)
            let labels = name.contains("R, G, B") ? ["Red","Green","Blue"] : ["X","Y","Z"]
            HStack(spacing:5) {
                ForEach(0..<3,id:\.self) { i in
                    ValueField(title:"\(name) \(labels[i])",value:xyz[i],digits:digits,range:range) {
                        var next = xyz; next[i] = $0; change(next)
                    }
                }
            }
        }
    }
    private func medium(_ id: Int) -> String {
        if id == 0 { return "Air" }
        return shot.instances.indices.contains(id-1) ? model.objectName(id-1) : "Object \(id)"
    }
    @ViewBuilder private func boundary(_ i: Int, material: Int) -> some View {
        if let stats = model.interiors {
            if let rows = stats["boundaries"] as? [Record],
               let row = rows.first(where:{ $0["instance"] as? Int == i+1 }),
               let parent = row["outside_instance"] as? Int,
               let outside = row["outside_ior"] as? Double, let inside = row["inside_ior"] as? Double {
                SettingRow(title:"Outside") {
                    Text("\(medium(parent)) · \(String(format:"%.3f",outside))").lineLimit(1)
                }
                SettingRow(title:"Inside") {
                    Text("\(model.materialName(material)) · \(String(format:"%.3f",inside))").lineLimit(1)
                }
            } else if let reason = stats["reason"] as? String {
                Text("Air assumed outside. \(reason)").font(Theme.label).foregroundStyle(Theme.muted)
                    .fixedSize(horizontal:false,vertical:true)
            }
        }
    }
    @ViewBuilder var cameraPanel: some View {
        let cam = shot.camera
        if let position = cam["eye"] as? [Double] {
            InspectorGroup(title:"Render camera",icon:"video",topic:"inspector") {
                if let stats = model.interiors, let eye = stats["camera_instance"] as? Int {
                    SettingRow(title:"Eye medium") {
                        if let material = stats["camera_material"] as? Int, material > 0 {
                            Text(model.materialName(material-1)).lineLimit(1)
                        } else {
                            Text(model.mediumStats?["eye_in_fog"] as? Bool == true ? "Fog" : medium(eye)).lineLimit(1)
                        }
                    }
                    if stats["sampled_origin"] as? Bool == true {
                        Text("Each ray checks its own starting point.").font(Theme.label).foregroundStyle(Theme.muted)
                    }
                }
                axis("Position  ·  X, Y, Z",position) { camera("eye",$0) }
                let shift = cam["shift"] as? [Double] ?? [0,0]
                ForEach(0..<2,id:\.self) { i in
                    SettingRow(title:i == 0 ? "Shift X" : "Shift Y") {
                        ValueField(title:"Film shift",value:shift[i],digits:3,range:-100...100) { value in
                            var next = shift; next[i] = value; camera("shift",next)
                        }.frame(width:98)
                    }
                }
                let right = cam["right"] as! [Double]
                let span = sqrt(right.reduce(0){$0+$1*$1})
                SettingRow(title:"Horizontal FOV") {
                    ValueField(title:"Field of view in degrees",value:atan(span)*360 / .pi,digits:2,range:1...175) { value in
                        let factor = tan(value * .pi/360)/span
                        model.edit { s in
                            var c = s.camera
                            for key in ["right","up"] { c[key] = (c[key] as! [Double]).map { $0*factor } }
                            s.scene["camera"] = c
                        }
                    }.frame(width:98)
                }
            }
            InspectorGroup(title:"Lens",icon:"camera.aperture",topic:"inspector") {
                let focus = cam["focus"] as? Double ?? 0
                let radius = cam["radius"] as? Double ?? 0
                SettingRow(title:"Focus distance (m)") {
                    ValueField(title:"Focus",value:focus,digits:3,range:(radius > 0 ? 0.001 : 0)...1e6) {
                        camera("focus",$0)
                    }.frame(width:98)
                }
                SettingRow(title:"Near clip (m)") {
                    ValueField(title:"Near clip",value:cam["near_clip"] as? Double ?? 0,digits:4,range:0...1e6) {
                        camera("near_clip",$0)
                    }.frame(width:98)
                }
                SettingRow(title:"Far clip (m)") {
                    ValueField(title:"Far clip",value:cam["far_clip"] as? Double ?? 0,digits:4,range:0...1e6) {
                        camera("far_clip",$0)
                    }.frame(width:98)
                }.help("Zero turns the far plane off. Otherwise use a distance beyond the near plane.")
                SettingRow(title:"Pupil radius (m)") {
                    ValueField(title:"Radius",value:radius,digits:4,range:0...1000) { v in
                        var c = cam
                        if focus == 0 && v > 0 { c["focus"] = 5.0 }
                        c["radius"] = v
                        model.edit { $0.scene["camera"] = c }
                    }.frame(width:98)
                }
                Text("Set the radius to zero for a pinhole camera.").font(.system(size:12)).foregroundStyle(Theme.muted)
            }
        }
    }

    func material(_ index:Int,_ key:String,_ value:Any) {
        guard shot.materials.indices.contains(index) else { return }
        model.edit { s in var items = s.materials; items[index][key] = value; s.scene["materials"] = items }
    }
    private static let hairFields = MREngine.hairFields()
    func fibreField(_ i:Int,_ key:String,_ title:String) -> some View {
        let spec = Self.hairFields[key]!
        let value = shot.materials[i][key] as? Double ?? (spec["default"] as! Double)
        let range = (spec["minimum"] as! Double)...(spec["maximum"] as! Double)
        return SettingRow(title:title) {
            ValueField(title:title,value:value,digits:3,range:range) { material(i,key,$0) }.frame(width:84)
        }.help(spec["description"] as! String)
    }
    @ViewBuilder private func vesselPanel(_ mesh:Int,_ tank:Record,_ glass:Int) -> some View {
        if let size = tank["size"] as? [Double], let wall = tank["wall"] as? Double,
           let base = tank["base"] as? Double, let fill = tank["fill"] as? Double,
           let liquid = tank["liquid"] as? Int {
            InspectorGroup(title:"Open vessel",icon:"water.waves",topic:"vessel") {
                SettingRow(title:"Fill") {
                    ValueField(title:"Fill in percent",value:fill*100,digits:2,range:1...99) {
                        model.editVessel(mesh,"fill",$0/100)
                    }.frame(width:76)
                    Text("%").foregroundStyle(Theme.muted)
                }.help("Percentage of the space above the inside floor. Leave 1% to 99% filled.")
                let level = base + (size[1]-base)*fill
                Text(String(format:"Surface %.4g m above base",level))
                    .font(Theme.label.monospacedDigit()).foregroundStyle(Theme.muted)
                SettingRow(title:"Liquid") {
                    Picker("Liquid",selection:Binding(get:{ liquid },set:{ model.editVessel(mesh,"liquid",$0) })) {
                        ForEach(shot.materials.indices.filter { $0 != glass && model.polishedDielectric($0) },id:\.self) { key in
                            Text(model.materialName(key)).tag(key)
                        }
                    }.labelsHidden().frame(width:115)
                    Button { model.select(.material(liquid)) } label: {
                        Image(systemName:"arrow.up.right.circle")
                    }.buttonStyle(.plain).help("Edit the liquid’s refractive index and absorption.")
                }
                axis("Outside  ·  X, Y, Z (m)",size,digits:4,range:0.001...10000) {
                    model.editVessel(mesh,"size",$0)
                }
                SettingRow(title:"Wall (m)") {
                    ValueField(title:"Wall thickness",value:wall,digits:4,range:0.0001...10000) {
                        model.editVessel(mesh,"wall",$0)
                    }
                }
                SettingRow(title:"Base (m)") {
                    ValueField(title:"Base thickness",value:base,digits:4,range:0.0001...10000) {
                        model.editVessel(mesh,"base",$0)
                    }
                }
            }
        }
    }
    @ViewBuilder func glassFinish(_ i:Int,_ m:Record) -> some View {
        let width = m["alpha"] as? Double ?? 0
        let mapped = (m["maps"] as? Record)?["roughness"] != nil
        if mapped {
            Text("Roughness from texture").font(Theme.label).foregroundStyle(Theme.muted)
        } else {
            SettingRow(title:"Rough surface") {
                Toggle("Rough surface",isOn:Binding(get:{ width > 0 },set:{ model.setGlass(i,alpha:$0 ? 0.2 : 0) }))
                    .labelsHidden().toggleStyle(.switch).controlSize(.small)
                    .disabled(width == 0 && model.fogMode != "Off")
            }.help("Select Nested scattering for closed glass inside another solid. Turn fog off first.")
            if model.fogMode != "Off" {
                Text("Turn fog off to use rough glass.").font(Theme.label).foregroundStyle(Theme.muted)
            }
            if width > 0 {
                SettingRow(title:"Roughness α") {
                    ValueField(title:"Alpha",value:width,digits:3,range:0.02...1) { model.setGlass(i,alpha:$0) }
                        .frame(width:90)
                }
            }
        }
        if mapped || width > 0 {
            SettingRow(title:"Scattering") {
                Picker("Scattering",selection:Binding(get:{ m["glass_scattering"] as? String ?? "single" },
                                                       set:{ model.setGlass(i,scattering:$0) })) {
                    Text("Single").tag("single")
                    Text("Multiple").tag("multiple")
                    Text("Nested").tag("nested").disabled(m["maps"] != nil)
                }.labelsHidden().pickerStyle(.menu).frame(width:146)
            }.help("Multiple follows light between facets. Nested also uses the surrounding glass or liquid.")
            let nested = m["glass_scattering"] as? String == "nested"
            Text(nested ? "Uses the surrounding material. All glass must be closed, with a gap between surfaces."
                        : "Assumes air outside. Choose Nested for glass inside another solid.")
                .font(Theme.label).foregroundStyle(Theme.muted).fixedSize(horizontal:false,vertical:true)
        }
    }
    @ViewBuilder func surface(_ i:Int) -> some View {
        let m = shot.materials[i]
        let kind = model.materialKind(i)
        let nested = m["glass_scattering"] as? String == "nested"
        InspectorGroup(title:model.materialName(i),icon:"circle.lefthalf.filled",topic:kind == "Dielectric" ? (nested ? "nested-rough" : "rough-glass") : "selection") {
            HStack {
                Swatch(material:m)
                Text(kind == "Hair" ? "Hair dye" : kind).foregroundStyle(Theme.subtle)
                Spacer()
                if kind != "Dielectric" && m["color"] != nil {
                    ColorPicker("Color",selection:Binding(get:{shade(m)},set:{ v in
                        if let color = NSColor(v).usingColorSpace(NSColorSpace(cgColorSpace:CGColorSpace(name:CGColorSpace.extendedLinearSRGB)!)!) {
                            material(i,"color",[color.redComponent,color.greenComponent,color.blueComponent].map { min(1,max(0,Double($0))) })
                        }
                    }),supportsOpacity:false).labelsHidden()
                }
            }
            if kind == "Diffuse" {
                axis("Emission  ·  Linear RGB",m["emission"] as? [Double] ?? [0,0,0]) { next in
                    material(i,"emission",next.map { max(0,$0) })
                }
            }
            if let a = m["alpha"] as? Double, kind == "Conductor" {
                SettingRow(title:"Roughness α") {
                    ValueField(title:"Alpha",value:a,digits:3,range:0.02...1) { material(i,"alpha",$0) }.frame(width:90)
                }
            }
            if kind == "Hair" {
                fibreField(i,"melanin","Melanin")
                let bare = (m["melanin"] as? Double) == 0
                fibreField(i,"redness","Redness").disabled(bare).opacity(bare ? 0.5 : 1)
                fibreField(i,"ior","Index of refraction")
                fibreField(i,"cuticle_tilt","Cuticle tilt (°)")
                Text("Roughness").font(Theme.label).foregroundStyle(Theme.muted)
                    .frame(maxWidth:.infinity,alignment:.leading).padding(.top,3)
                fibreField(i,"longitudinal_roughness","Along strand")
                fibreField(i,"azimuthal_roughness","Around strand")
            } else if let ior = m["ior"] as? Double {
                SettingRow(title:"Index of refraction") {
                    ValueField(title:"IOR",value:ior,digits:3,range:1.01...3) { material(i,"ior",$0) }.frame(width:90)
                }
            }
            if kind == "Dielectric" {
                if model.hasVessel {
                    Text("Open vessels use polished glass and liquid.").font(Theme.label).foregroundStyle(Theme.muted)
                } else { glassFinish(i,m) }
            }
            if kind == "Dielectric" || kind == "Hair" {
                let absorption = m["absorption"] as? [Double] ?? [0,0,0]
                axis("Absorption  ·  R, G, B per metre",absorption) { next in
                    material(i,"absorption",next.map { max(0,$0) })
                }
            }
            if kind == "OpenPBR" && model.surfaceDraft != nil {
                ProgressView().controlSize(.small)
            }
        }
        if kind == "OpenPBR" { SurfaceEditor(model:model,index:i).id(i) }
    }
    private func fogNumber(_ row:Record,_ key:String,_ title:String,_ range:ClosedRange<Double>) -> some View {
        SettingRow(title:title) {
            ValueField(title:title,value:row[key] as? Double ?? 0,digits:3,range:range) {
                model.fogField(key,$0)
            }.frame(width:88)
        }
    }
    private func thermalNumber(_ heat:Record,_ key:String,_ title:String,_ fallback:Double,
                               _ range:ClosedRange<Double> = 1000...12000) -> some View {
        SettingRow(title:title) {
            ValueField(title:title,value:(heat[key] as? NSNumber)?.doubleValue ?? fallback,
                       digits:key == "strength" ? 5 : 1,range:range) { value in
                var next=heat
                next[key]=value
                model.setFogHeat(next)
            }.frame(width:96)
        }
    }
    private func heatPanel(_ heat:Record) -> some View {
        let ramp=heat["base_kelvin"] != nil
        let limits=heat["density_range"] as? [Double] ?? [0,1]
        return InspectorGroup(title:"Thermal emission",icon:"flame",topic:model.independentHeat ? "independent-light" : model.fireStops.isEmpty ? "thermal" : "fire-colour") {
            if model.fogDensity != nil {
                SettingRow(title:"Weighting") {
                    Choices(label:"Thermal weighting",selected:model.independentHeat ? "Independent" : "Density",
                            names:["Density","Independent"]) { model.setIndependentHeat($0 == "Independent") }
                    GuideButton(topic:"independent-light")
                }.help("Density scales light by smoke. Independent lets heated cells glow even at zero density.")
                if model.independentHeat {
                    if let stats=model.mediumStats?["temperature"] as? Record,
                       let count=stats["light_only_cells"] as? Int, count>0 {
                        Text("\(count.formatted()) cells emit without smoke").font(Theme.label)
                            .foregroundStyle(Theme.muted)
                    }
                    if heat["values"] == nil {
                        Text(ramp ? "Density still selects the temperature. A bright start colour can light empty cells." :
                             "Uniform heat lights the entire box, including empty cells.")
                            .font(Theme.label).foregroundStyle(Theme.muted).fixedSize(horizontal:false,vertical:true)
                    }
                }
            }
            FireColours(model:model)
            if let grid=heat["values"] as? [Any] {
                Text("\(grid.count.formatted()) temperatures · K")
                    .font(Theme.label).foregroundStyle(Theme.subtle)
            } else {
                if model.fogDensity != nil {
                    SettingRow(title:"Source") {
                        Choices(label:"Temperature source",selected:ramp ? "Density" : "Uniform",names:["Uniform","Density"]) { mode in
                            guard (mode == "Density") != ramp else { return }
                            var next=heat
                            if ramp {
                                next.removeValue(forKey:"base_kelvin")
                                next.removeValue(forKey:"density_range")
                            } else { next["base_kelvin"]=1200.0 }
                            model.setFogHeat(next)
                        }
                    }
                }
                if ramp { thermalNumber(heat,"base_kelvin","Start · K",1200) }
                thermalNumber(heat,"kelvin",ramp ? "End · K" : "Temperature · K",2200)
                if ramp {
                    HStack {
                        ForEach(0..<2,id:\.self) { i in
                            VStack(alignment:.leading,spacing:5) {
                                Text(i==0 ? "Start density" : "End density").font(Theme.label).foregroundStyle(Theme.subtle)
                                ValueField(title:i==0 ? "Start density" : "End density",value:limits[i],digits:3,range:0...256) { value in
                                    var pair=limits, next=heat
                                    pair[i]=value
                                    next["density_range"]=pair
                                    model.setFogHeat(next)
                                }
                            }
                        }
                    }.help("Map the final density to kelvin. End density must exceed Start density.")
                }
            }
            thermalNumber(heat,"strength","Strength",0.25,0...256)
                .help("Scales thermal emission. Set zero to keep only manual RGB emission.")
            HStack {
                if let stats=model.mediumStats?["temperature"] as? Record,
                   let low=stats["min_kelvin"] as? Double, let high=stats["max_kelvin"] as? Double,
                   let rgb=stats["source_rgb"] as? [Double] {
                    let peak=max(rgb.max() ?? 0,1e-20)
                    RoundedRectangle(cornerRadius:4).fill(Color(.sRGBLinear,red:rgb[0]/peak,green:rgb[1]/peak,blue:rgb[2]/peak))
                        .frame(width:19,height:14)
                    Text(high==0 ? "No hot cells" : low==high ? String(format:"%.0f K",high) :
                            String(format:"%.0f – %.0f K",low,high)).monospacedDigit()
                }
                Spacer()
                Button("Remove") { model.setFogHeat(nil) }.controlSize(.small)
                    .accessibilityLabel("Remove thermal emission")
            }.font(Theme.label).help("Occupied temperature range and hottest source hue. Remove keeps the fog and RGB emission.")
            Text(model.bakedFire ? "Strength scales baked light without changing smoke density." : model.fireStops.isEmpty ? "Higher temperatures change both colour and brightness. Lower Strength to preserve highlights." : "Stops use linear RGB. Keep temperatures in ascending order. Choose Blackbody to restore physical colour.")
                .font(Theme.label).foregroundStyle(Theme.muted).fixedSize(horizontal:false,vertical:true)
        }.disabled(model.checkingFog)
    }
    private func windPanel(_ flow:Record) -> some View {
        InspectorGroup(title:"Fog velocity",icon:"wind",topic:"fog-velocity") {
            axis("Local velocity  ·  X, Y, Z  (m/s)",flow["vector"] as? [Double] ?? [0,0,0],digits:4) { xyz in
                var next = flow
                next["vector"] = xyz
                model.setFogVelocity(next)
            }
            SettingRow(title:"Velocity scale") {
                ValueField(title:"Velocity scale",value:(flow["scale"] as? NSNumber)?.doubleValue ?? 1,
                           digits:3,range:-100...100) { value in
                    var next = flow
                    next["scale"] = value
                    model.setFogVelocity(next)
                }.frame(width:88)
            }.help("Negative values reverse the velocity. Zero keeps the original grid.")
            if let grid = model.mediumStats?["density"] as? Record, let motion = grid["motion"] as? Record,
               let stats = motion["velocity"] as? Record, let delta = stats["lower_shift"] as? [Double],
               let total = stats["source_sum"] as? Double, let lost = stats["escaped_sum"] as? Double {
                SettingRow(title:"Shift · cells") {
                    Text(delta.map { String(format:"%.2f",$0) }.joined(separator:"  ")).monospacedDigit()
                        .lineLimit(1).minimumScaleFactor(0.65)
                }.help("Uniform shift from the earlier key at this frame. Per-cell motion is extra.")
                SettingRow(title:"Left the box") {
                    Text(total > 0 ? String(format:"%.2f%%",100*lost/total) : "—").monospacedDigit()
                }.help("Fraction of the weighted source density that travelled beyond the box")
            }
            HStack {
                Text((flow["vectors"] as? [Any]).map { "\($0.count.formatted()) cell vectors" } ?? "Uniform velocity")
                    .font(Theme.label).foregroundStyle(Theme.muted)
                Spacer()
                Button("Remove") { model.setFogVelocity(nil) }.controlSize(.small)
                    .accessibilityLabel("Remove velocity").help("Remove all velocity data and keep density keys")
            }
        }.disabled(model.checkingFog)
    }
    @ViewBuilder var fogPanel: some View {
        InspectorGroup(title:"Fog",icon:"cloud.fog",topic:model.fogMode == "Global" ? "global-fog" : "local-fog") {
            SettingRow(title:"Region") {
                Choices(label:"Fog region",selected:model.fogMode,names:["Off","Local","Global"],change:model.setFogMode)
                    .disabled(model.hasFogMotion)
            }
            if let fog = model.fog {
                fogNumber(fog,"extinction","Extinction · /m",0...1e6)
                fogNumber(fog,"albedo","Albedo",0...1)
                fogNumber(fog,"g","Anisotropy",-0.95...0.95)
                Text(model.fogMode == "Global"
                     ? "Use area or point lights. Global fog blocks sun and sky light. Smooth glass displaces the fog."
                     : "Extinction and albedo set the grey mist. Positive anisotropy favours forward scattering.")
                    .font(Theme.label).foregroundStyle(Theme.muted).fixedSize(horizontal:false,vertical:true)
            } else {
                Text("Choose Local for a movable box of mist, or Global to fill the air around the scene.")
                    .font(Theme.label).foregroundStyle(Theme.muted).fixedSize(horizontal:false,vertical:true)
            }
        }
        if let center = model.fog?["center"] as? [Double], let size = model.fog?["size"] as? [Double] {
            if model.canSplitFog || model.canLayerFog || model.secondFog != nil {
                InspectorGroup(title:"Fog regions",icon:"square.split.2x1",topic:"fog-pair") {
                    if model.secondFog != nil {
                        SettingRow(title:"Overlap") {
                            Choices(label:"Fog overlap",selected:model.fogOverlap,
                                    names:["Separate","Add","First","Second"],change:model.setFogOverlap)
                            GuideButton(topic:"fog-overlap")
                        }.help("Add combines the mist. First or Second keeps just that region where both meet.")
                        if model.fogDensity != nil || model.secondDensity != nil {
                            SettingRow(title:"Density grid") {
                                let other=model.secondDensity?["profile"] as? String
                                if let other, model.fogDensity != nil {
                                    Text(model.fogProfile + " + " + other.capitalized)
                                    GuideButton(topic:"fog-two-grids")
                                } else {
                                    Text(other.map { "Second · " + $0.capitalized } ?? "First · " + model.fogProfile)
                                    GuideButton(topic:"fog-grid-pair")
                                }
                            }
                            if model.hasFogMotion {
                                SettingRow(title:"Moving mist") {
                                    Text(model.protectsFogTrack ? (model.densityTrack == nil ? "Second" : "Both grids") : "First")
                                    GuideButton(topic:model.fogDensity != nil && model.secondDensity != nil ? "fog-pair-motion" : "fog-layer-motion")
                                }
                            }
                        }
                        if model.fogOverlap != "Separate" {
                            SettingRow(title:"Position") {
                                Button("Match centres") { model.alignFog() }.controlSize(.small)
                                    .disabled(!model.canAlignFog)
                                    .help("Move the first region to the centre of the second, keeping its size and shape.")
                            }
                        }
                        HStack {
                            Button("Swap regions") { model.swapFog() }
                                .help("Bring the second region into the controls without changing the image.")
                            Spacer()
                            Button("Remove second") { model.removeSecondFog() }
                                .disabled(model.protectsFogTrack)
                                .help(model.protectsFogTrack ? "Swap regions and clear the other grid’s keys before removing it." : "Keep only the first region.")
                        }.controlSize(.small)
                        Text(model.fogOverlap == "Separate" ? "Editing the first region. Leave a clear gap or choose an overlap rule." :
                             model.fogOverlap == "Add" ? "Editing the first region. Both contribute where they meet." :
                             "Editing the first region. The \(model.fogOverlap.lowercased()) region replaces the other where they meet.")
                            .font(Theme.label).foregroundStyle(Theme.muted).fixedSize(horizontal:false,vertical:true)
                    } else if model.canLayerFog {
                        SettingRow(title:"Uniform fog") {
                            Button("Add bank") { model.layerFog() }.controlSize(.small)
                                .help("Layer uniform fog over the grid without moving or resizing it.")
                            GuideButton(topic:"fog-grid-pair")
                        }
                    } else {
                        SettingRow(title:"Local depth") {
                            Button("Split Fog") { model.splitFog() }.controlSize(.small)
                                .help("Divide this uniform region in two with a clear gap along local Z.")
                        }
                    }
                }
            }
            InspectorGroup(title:"Boundary",icon:"pyramid",topic:"fog-boundary") {
                SettingRow(title:"Shape") {
                    Choices(label:"Fog boundary",selected:model.fogShape,
                            names:["Box","Wedge","Pyramid"],change:model.setFogShape)
                        .disabled(model.fogDensity != nil)
                }.help("Choose Uniform density to shape the mist. Changing the shape resets its mirror.")
                if model.fogBoundary != nil {
                    SettingRow(title:"Mirror") {
                        Choices(label:"Mirror fog",selected:model.fogMirror,
                                names:["None","X","Y","Z"],change:model.setFogMirror)
                    }.help("Reflect inside the box before applying orientation.")
                    Text(model.fogShape == "Custom" ? "Custom mesh. Save a copy before replacing it." :
                         "Size and orientation follow the fog box. Choose Box to use a density grid.")
                        .font(Theme.label).foregroundStyle(Theme.muted).fixedSize(horizontal:false,vertical:true)
                } else if model.fogDensity != nil {
                    Text("Shapes need uniform density. Keep a copy of your grid before switching.")
                        .font(Theme.label).foregroundStyle(Theme.muted).fixedSize(horizontal:false,vertical:true)
                }
            }
            if let heat=model.fogHeat { heatPanel(heat) }
            else if model.secondFog == nil || model.fogDensity != nil {
                SettingRow(title:"Thermal emission") {
                    Button("Add heat") { model.addFogHeat() }.controlSize(.small)
                        .help("Add blackbody emission to this fog. A grid maps density to temperature.")
                    GuideButton(topic:"thermal")
                }.padding(.horizontal,16).padding(.vertical,10).disabled(model.checkingFog)
                Rule()
            }
            if let flow = model.fogVelocity { windPanel(flow) }
            if model.densityTrack != nil { FogAnimation(model:model).id(model.fogProfile) }
            InspectorGroup(title:"Orientation",icon:"rotate.3d",topic:"fog-rotation") {
                axis("Degrees  ·  X, Y, Z",model.fogRotation,range:-360...360,change:model.setFogRotation)
                HStack {
                    Text("About the box centre").font(Theme.label).foregroundStyle(Theme.muted)
                    Spacer()
                    Button("Reset") { model.setFogRotation([0,0,0]) }
                        .controlSize(.small).disabled(model.fog?["rotation"] == nil)
                        .help("Reset fog rotation to zero").accessibilityLabel("Reset fog rotation")
                }
            }.help("Turn the box and density together around world X, then Y, then Z. Angles are right-handed.")
            InspectorGroup(title:"Density",icon:"square.grid.3x3",topic:"density") {
                SettingRow(title:"Profile") {
                    Choices(label:"Fog density profile",selected:model.fogProfile,
                            names:model.requiresFogGrid ? ["Bank","Billows","Wisps"] : ["Uniform","Bank","Billows","Wisps"],
                            change:model.setFogProfile)
                        .disabled(model.densityTrack != nil || model.fogHeat?["values"] != nil)
                        .help(model.requiresFogGrid ? "Remove heat or the other region before switching to Uniform." :
                              "Choose Uniform or a density grid.")
                }
                if model.secondDensity != nil {
                    Text("Edit the first region here. Swap regions to edit the other field and its motion.")
                        .font(Theme.label).foregroundStyle(Theme.muted).fixedSize(horizontal:false,vertical:true)
                }
                if model.densityTrack == nil {
                    HStack {
                        Button(model.fogDensity == nil ? "Animate Wisps" : "Animate density") { model.animateFog() }
                            .help("Add density keys at the start and end. Uniform fog switches to Wisps.")
                        Button("Drift") { model.animateFog(drift:true) }
                            .help("Move one density key at a constant velocity. Uniform fog switches to Wisps.")
                        Spacer()
                        GuideButton(topic:"fog-velocity")
                    }
                }
                if let field = model.fogDensity {
                    SettingRow(title:"Density scale") {
                        ValueField(title:"Density scale",value:field["scale"] as? Double ?? 1,
                                   digits:3,range:0...16,onEdit:model.setDensityScale).frame(width:88)
                    }
                    SettingRow(title:"Storage") {
                        Choices(label:"Fog storage",selected:model.fogStorage,names:["Auto","Dense","Sparse"],change:model.setFogStorage)
                    }.help("Sparse skips empty tiles. Dense stores every cell. Auto considers occupancy, scattering and view direction.")
                    if let stats=model.mediumStats?["density"] as? Record,
                       let layout=stats["layout"] as? String, let bytes=stats["render_bytes"] as? Int,
                       let used=stats["active_tiles"] as? Int, let count=stats["tile_count"] as? Int {
                        let size=bytes<1024 ? "\(bytes) B" : String(format:"%.1f KiB",Double(bytes)/1024)
                        SettingRow(title:"Render grid") {
                            Text("\(layout.capitalized) · \(size)").monospacedDigit()
                        }.help("\(used) of \(count) tiles contain fog. This size covers the render field alone.")
                    }
                    let shape = (field["resolution"] as? [Int])?.map(String.init).joined(separator:" × ")
                    Text(shape.map { "Custom grid · \($0). Save a copy before replacing the grid." } ??
                         (model.fogProfile == "Bank" ? "Mist gathers near the bottom of the box." :
                          model.fogProfile == "Wisps" ? "Three ribbons of mist curve through the box." :
                          "Pockets of mist move and resize with the box."))
                        .font(Theme.label).foregroundStyle(Theme.muted).fixedSize(horizontal:false,vertical:true)
                }
            }.disabled(model.fogBoundary != nil)
            InspectorGroup(title:"Fog colour",icon:"paintpalette",topic:"fog-colour") {
                ForEach(["absorption","scattering","emission"],id:\.self) { key in
                    axis(key.capitalized+"  ·  R, G, B",model.fog?[key] as? [Double] ?? [0,0,0],range:0...1e6) {
                        model.fogField(key,$0)
                    }
                }
                Text("Added per metre. Absorption removes light, scattering redirects it and emission adds a glow. Set Extinction to 0 for RGB alone.")
                    .font(Theme.label).foregroundStyle(Theme.muted).fixedSize(horizontal:false,vertical:true)
            }
            InspectorGroup(title:"Fog box",icon:"cube.transparent",topic:"local-fog") {
                axis("Centre  ·  X, Y, Z",center) { model.fogField("center",$0) }
                axis("Size  ·  metres",size,range:0.001...1e6) { model.fogField("size",$0) }
                if let eye = model.mediumStats?["eye_in_fog"] as? Bool {
                    SettingRow(title:"Camera in fog") { Text(eye ? "Yes" : "No") }
                }
            }
        }
        if model.checkingFog { ProgressView().controlSize(.small).padding() }
    }

    @ViewBuilder var properties: some View {
        switch model.selection {
        case .fog: fogPanel.disabled(model.checkingFog || model.exploring || model.surfaceDraft != nil)
        case .light(let i):
            let lamp = shot.lights[i]
            let kind = lamp["kind"] as? String ?? "rectangle"
            let sun = kind == "sun"
            let point = kind == "point"
            InspectorGroup(title:model.lightName(i),icon:sun ? "sun.max" : "lightbulb",topic:"selection") {
                let power = sun ? "irradiance" : (point ? "intensity" : "emission")
                if sun {
                    axis("Towards sun  ·  X, Y, Z",lamp["direction"] as! [Double]) { xyz in
                        let length = sqrt(xyz.reduce(0){ $0+$1*$1 })
                        if length > 0 { setLamp(i,"direction",xyz.map { $0/length }) }
                    }
                } else {
                    axis("Position  ·  X, Y, Z",lamp["center"] as! [Double]) { setLamp(i,"center",$0) }
                }
                let label = sun ? "Irradiance  ·  W/m²" : (point ? "Intensity  ·  W/sr" : "Emission  ·  R, G, B")
                axis(label,lamp[power] as! [Double]) { setLamp(i,power,$0.map { max(0,$0) }) }
                if sun || point {
                    let key = sun ? "angle" : "radius"
                    let factor = sun ? 180/Double.pi : 1
                    let name = sun ? "Diameter (°)" : "Radius (m)"
                    SettingRow(title:name) {
                        ValueField(title:name,value:(lamp[key] as? Double ?? 0)*factor,digits:5,
                                   range:0...(sun ? 180 : 1e6)) { value in
                            setLamp(i,key,value == 0 ? 0 : max(1e-6,value/factor))
                        }.frame(width:98)
                    }
                    Text("Set to zero for sharp shadows.").font(.caption).foregroundStyle(Theme.muted)
                }
            }
        case .particle(let i):
            if let points = shot.particles, let ids = points["ids"] as? NSArray, ids.count>i {
                InspectorGroup(title:"Point " + String(describing:ids[i]),icon:"sparkles",topic:"animation") {
                    SettingRow(title:"Source row") {
                        ValueField(title:"Source row",value:Double(i+1),range:1...Double(ids.count)) {
                            model.select(.particle(Int($0)-1))
                        }.frame(width:92)
                    }
                    if let prototypes = points["prototypes"] as? NSArray, let indices = points["indices"] as? NSArray {
                        SettingRow(title:"Prototype") {
                            ValueField(title:"Prototype index",value:(indices[i] as! NSNumber).doubleValue,
                                       range:0...Double(prototypes.count-1)) {
                                model.editPoint(i,"indices",Int($0))
                            }.frame(width:92)
                        }
                        if let prototype = prototypes[indices[i] as! Int] as? Record,
                           let mesh = prototype["mesh"] as? Int, let meshes = shot.scene["meshes"] as? [Record],
                           let shape = meshes[mesh]["primitive"] as? String {
                            SettingRow(title:"Shared shape") {
                                Picker("Shared shape",selection:Binding(get:{ shape },set:{ model.editPrimitive(mesh,$0) })) {
                                    Text("Sphere").tag("sphere")
                                    Text("Disc").tag("disc")
                                }.labelsHidden().frame(width:110)
                                    .help("Changes every instance of this shape.")
                            }
                        }
                    }
                    if let radii = points["radii"] as? NSArray {
                        SettingRow(title:"Radius · m") {
                            ValueField(title:"Radius",value:(radii[i] as! NSNumber).doubleValue,digits:6,range:1e-6...1e6) {
                                model.editPoint(i,"radii",$0)
                            }.frame(width:112)
                        }
                    }
                    ForEach(["positions","velocities","angular_velocities"],id:\.self) { key in
                        if let values = points[key] as? NSArray, let value = values[i] as? [Double] {
                            let label = key == "positions" ? "Position at origin · m" :
                                (key == "velocities" ? "Velocity · m/s" : "Spin · rad/s")
                            axis(label,value) { model.editPoint(i,key,$0) }
                        }
                    }
                    ForEach(["births","deaths"],id:\.self) { key in
                        if let values = points[key] as? NSArray {
                            SettingRow(title:key == "births" ? "Birth frame" : "Death frame") {
                                ValueField(title:key,value:(values[i] as! NSNumber).doubleValue,digits:3,range:-1e6...1e6) {
                                    model.editPoint(i,key,$0)
                                }.frame(width:112)
                            }
                        }
                    }
                }
            }
        case .object(let i):
            let item = shot.instances[i], index = item["material"] as! Int
            if let mesh = item["mesh"] as? Int, let meshes = shot.scene["meshes"] as? NSArray,
               let group = (meshes[mesh] as? Record)?["strands"] as? Record,
               let counts = group["counts"] as? NSArray, let points = group["points"] as? NSArray {
                InspectorGroup(title:"Strands",icon:"scribble.variable",topic:"hair") {
                    let segments = points.count-counts.count
                    let strands = counts.count == 1 ? "1 strand" : "\(counts.count.formatted()) strands"
                    let spans = segments == 1 ? "1 segment" : "\(segments.formatted()) segments"
                    Text("\(strands)   ·   \(spans)")
                        .font(Theme.label.monospacedDigit()).foregroundStyle(Theme.muted)
                    if let picked = model.strandPick {
                        SettingRow(title:"Strand") {
                            Text("\(picked.index+1)   ·   Segment \(picked.segment+1)")
                        }
                        if let id = picked.id {
                            SettingRow(title:"Source ID") { Text(String(id)).textSelection(.enabled) }
                        }
                        if let uv = picked.root, uv.count == 2 {
                            SettingRow(title:"Root UV") {
                                Text(String(format:"%.4g, %.4g",uv[0],uv[1])).monospacedDigit()
                            }
                        }
                    }
                    SettingRow(title:"Width scale") {
                        ValueField(title:"Strand width scale",value:group["width_scale"] as? Double ?? 1,
                                   digits:3,range:0.01...10) { model.editStrandWidth(mesh,$0) }.frame(width:92)
                    }.help("Scales diameters across every instance of this strand group.")
                    if model.undoAction == .applyHair(i) {
                        Button { model.undo() } label: {
                            Label("Undo Apply Hair",systemImage:"arrow.uturn.backward").font(Theme.label)
                                .frame(maxWidth:.infinity)
                        }.disabled(!model.canUndo).help("Restore the previous material (⌘Z)")
                    } else if model.redoAction == .applyHair(i) {
                        Button { model.undo(true) } label: {
                            Label("Redo Apply Hair",systemImage:"arrow.uturn.forward").font(Theme.label)
                                .frame(maxWidth:.infinity)
                        }.disabled(!model.canRedo).help("Reapply the hair material (⇧⌘Z)")
                    } else if model.materialKind(index) != "Hair" {
                        Button { model.useHair(i) } label: {
                            Label("Apply Hair",systemImage:"wand.and.stars").font(Theme.label)
                                .frame(maxWidth:.infinity)
                        }.help("Create a hair material for this instance and keep its root colour map.")
                    }
                }
            }
            let meshIndex = item["mesh"] as? Int ?? -1
            if let waves = shot.animation?["waves"] as? Record, waves["mesh"] as? Int == meshIndex {
                WaveControls(model:model,waves:waves)
            }
            let tank = model.vessel(meshIndex)
            if let tank { vesselPanel(meshIndex,tank,index) }
            InspectorGroup(title:model.objectName(i),icon:"cube",topic:"selection") {
                let groom = model.isGroom(i)
                let hasTank = model.hasVessel
                let choices = shot.materials.indices.filter {
                    if let tank { return model.polishedDielectric($0) && $0 != tank["liquid"] as? Int }
                    if hasTank && ["Dielectric","OpenPBR"].contains(model.materialKind($0)) { return false }
                    return groom ? model.materialKind($0) != "Dielectric" : model.materialKind($0) != "Hair"
                }
                SettingRow(title:"Material") {
                    Picker("Material",selection:Binding(get:{index},set:{ key in
                        model.edit { s in var items = s.instances; items[i]["material"] = key; s.scene["instances"] = items }
                    })) {
                        ForEach(choices,id:\.self) { key in
                            Text(model.materialName(key)+" · #\(key+1)").tag(key)
                        }
                    }.labelsHidden().frame(width:130)
                }
                if model.materialKind(index) == "Dielectric" { boundary(i,material:index) }
                let visibility = item["visibility"] as? Record ?? [:]
                ForEach(tank == nil ? ["camera","shadow","secondary"] : [],id:\.self) { ray in
                    SettingRow(title:ray.capitalized+" rays") {
                        Toggle(ray,isOn:Binding(get:{visibility[ray] as? Bool ?? true},set:{ value in
                            model.edit { s in
                                var items = s.instances, mask = visibility
                                mask[ray] = value
                                items[i]["visibility"] = mask
                                s.scene["instances"] = items
                            }
                        })).toggleStyle(.switch).labelsHidden().controlSize(.small)
                    }
                }
                let matrix = item["transform"] as? [[Double]] ?? [[1,0,0],[0,1,0],[0,0,1],[0,0,0]]
                axis("Position  ·  X, Y, Z",matrix[3]) { p in
                    model.edit { s in
                        var items = s.instances, next = matrix
                        next[3] = p; items[i]["transform"] = next; s.scene["instances"] = items
                    }
                }
            }
            surface(index)
        case .material(let i): if shot.materials.indices.contains(i) { surface(i) }
        case .camera: cameraPanel
        case nil:
            VStack(spacing:14) {
                Image(systemName:"cursorarrow.click").font(.title)
                Text("Select a scene item or click an object in the beauty pass.").multilineTextAlignment(.center)
            }.foregroundStyle(Theme.muted).padding(25)
        }
    }
    func setLamp(_ i:Int,_ key:String,_ value:Any) {
        model.edit { shot in
            var lamps = shot.lights; lamps[i][key] = value
            if shot.scene["light"] != nil { shot.scene["light"] = lamps[0] }
            else { shot.scene["lights"] = lamps }
        }
    }
}
