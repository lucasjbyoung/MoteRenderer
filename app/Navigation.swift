import SwiftUI

enum ViewGesture: String, CaseIterable {
    case orbit = "Orbit", pan = "Pan", dolly = "Dolly"
    var icon:String {
        switch self {
        case .orbit: return "rotate.3d"
        case .pan: return "hand.raised"
        case .dolly: return "arrow.up.and.down"
        }
    }
    func options(_ delta:CGSize,_ size:CGSize) -> Record {
        let x = min(1,max(-1,delta.width/size.width)),y = min(1,max(-1,delta.height/size.height))
        switch self {
        case .orbit: return ["yaw":-180*x,"pitch":-150*y]
        case .pan: return ["pan_x":-x,"pan_y":y]
        case .dolly: return ["dolly":exp(y*2.4)]
        }
    }
}

struct NavigationControls: View {
    @ObservedObject var model: Workspace
    var body: some View {
        HStack(spacing:7) {
            HStack(spacing:3) {
                ForEach(ViewGesture.allCases,id:\.self) { mode in
                    Button { model.gesture = mode } label: {
                        HStack(spacing:5) {
                            Image(systemName:mode.icon).font(.system(size:12,weight:.medium))
                            Text(mode.rawValue).font(Theme.label)
                        }.padding(.horizontal,9).frame(height:26)
                            .foregroundStyle(model.gesture == mode ? Theme.accent : Theme.subtle)
                            .background(model.gesture == mode ? Theme.selected : .clear,in:RoundedRectangle(cornerRadius:5))
                            .contentShape(Rectangle())
                    }.buttonStyle(.plain).help("Drag to "+mode.rawValue.lowercased())
                }
            }.padding(3).background(Theme.canvas,in:RoundedRectangle(cornerRadius:7))
            Tool("viewfinder","Frame selection or scene (F)") { model.frameView() }
            if !model.showRight {
                ViewHistoryButtons(model:model).frame(width:240)
            }
            Spacer(minLength:2)
            Button("Return") { model.leaveView() }.buttonStyle(.plain).font(Theme.label)
                .help("Return to the render camera (Esc)")
            Button { model.leaveView(apply:true) } label: {
                Label("Use View",systemImage:"video").font(Theme.label)
                    .padding(.horizontal,10).frame(height:27).foregroundStyle(Theme.accent)
                    .background(Theme.selected,in:RoundedRectangle(cornerRadius:6))
            }.buttonStyle(.plain).disabled(model.viewPose == nil).help("Set the render camera to this view")
        }.padding(.horizontal,13).frame(height:45).background(Theme.base)
    }
}

struct ViewHistoryButtons: View {
    @ObservedObject var model: Workspace
    var body: some View {
        HStack(spacing:8) {
            viewButton(model.viewUndoTitle,"arrow.uturn.backward","⌘Z",model.canUndoView) {
                model.undoView()
            }
            viewButton(model.viewRedoTitle,"arrow.uturn.forward","⇧⌘Z",model.canRedoView) {
                model.undoView(true)
            }
        }
    }
    func viewButton(_ title:String,_ icon:String,_ shortcut:String,_ enabled:Bool,action:@escaping () -> Void) -> some View {
        Button(action:action) {
            Label(title,systemImage:icon).font(Theme.label).lineLimit(1).minimumScaleFactor(0.88)
                .frame(maxWidth:.infinity).frame(height:29).well().contentShape(Rectangle())
        }.buttonStyle(.plain).foregroundStyle(enabled ? Theme.accent : Theme.muted)
            .disabled(!enabled).help(enabled ? title+" ("+shortcut+")" : title+" view change")
    }
}

// Keep the last complete render available as a composition reference.
struct NavigationInspector: View {
    @ObservedObject var model: Workspace
    var body: some View {
        VStack(spacing:0) {
            HStack(spacing:8) {
                Image(systemName:"rotate.3d").foregroundStyle(Theme.accent)
                Text("Explore").font(.system(size:13,weight:.semibold))
                Spacer()
                Button { model.resetView() } label: {
                    Label("Reset view",systemImage:"arrow.counterclockwise").font(Theme.label)
                }.buttonStyle(.plain).foregroundStyle(Theme.subtle)
                    .help("Start again from the render camera")
            }.padding(.horizontal,16).frame(height:45)
            ViewHistoryButtons(model:model).padding(.horizontal,14).padding(.bottom,12)
            Rule()
            ScrollView {
                VStack(spacing:0) {
                    if let image = model.completed?.image {
                        InspectorGroup(title:"Last render",icon:"photo",topic:"diagnostics") {
                            StillFrame(image:image)
                                .aspectRatio(CGFloat(image.width)/CGFloat(image.height),contentMode:.fit)
                                .frame(maxWidth:.infinity,maxHeight:148)
                                .background(Theme.canvas,in:RoundedRectangle(cornerRadius:7))
                                .clipShape(RoundedRectangle(cornerRadius:7))
                                .accessibilityLabel("Last completed render")
                        }
                    }
                    InspectorGroup(title:"Framing",icon:"viewfinder",topic:"explore") {
                        frameButton("Entire scene","square.stack.3d.up") { model.moveView(["frame":"scene"]) }
                        if case .object(let i) = model.selection {
                            frameButton(model.objectName(i),"cube") { model.frameView() }
                        }
                    }
                    InspectorGroup(title:"Fine adjustments",icon:"slider.horizontal.3",topic:"explore") {
                        nudge("Yaw","yaw","5°",-5,5,"left","right")
                        nudge("Pitch","pitch","5°",-5,5,"down","up")
                        nudge("Pan X","pan_x","2%",-0.02,0.02,"left","right")
                        nudge("Pan Y","pan_y","2%",-0.02,0.02,"down","up")
                        nudge("Dolly","dolly","1.1×",1.1,1/1.1,"backward","forward")
                    }
                    if let camera = model.viewPose?.camera, let eye = camera["eye"] as? [Double] {
                        InspectorGroup(title:"Free camera",icon:"video",topic:"explore") {
                            SettingRow(title:"Eye  ·  X, Y, Z") {
                                Text(eye.map { String(format:"%.3g",$0) }.joined(separator:"   "))
                                    .font(Theme.label.monospacedDigit()).lineLimit(1).minimumScaleFactor(0.7)
                            }
                            if let focus = camera["focus"] as? Double, focus > 0 {
                                SettingRow(title:"Focus distance") {
                                    Text(String(format:"%.4g m",focus)).font(Theme.label.monospacedDigit())
                                }
                            }
                        }
                    }
                }
            }
            Rule()
            if model.undoAction != nil || model.redoAction != nil {
                HStack(spacing:12) {
                    Text("Scene").font(Theme.section).foregroundStyle(Theme.muted)
                    Spacer()
                    if let action = model.undoAction {
                        Button { model.undoScene() } label: {
                            Label(action == .change ? "Undo" : "Undo Hair",systemImage:"arrow.uturn.backward")
                        }.help("Undo "+action.name+" at this angle")
                    }
                    if let action = model.redoAction {
                        Button { model.undoScene(true) } label: {
                            Label(action == .change ? "Redo" : "Redo Hair",systemImage:"arrow.uturn.forward")
                        }.help("Redo "+action.name+" at this angle")
                    }
                }.buttonStyle(.plain).font(Theme.label).foregroundStyle(Theme.subtle)
                    .disabled(model.loading).padding(.horizontal,16).frame(height:38)
            }
            Text("Use View sets the render camera. Return discards view changes.")
                .font(.system(size:12)).foregroundStyle(Theme.muted).lineSpacing(2)
                .fixedSize(horizontal:false,vertical:true).padding(.horizontal,16).padding(.vertical,12)
        }.frame(width:270).background(Theme.base)
    }
    func frameButton(_ title:String,_ icon:String,action:@escaping () -> Void) -> some View {
        Button(action:action) {
            HStack(spacing:7) {
                Image(systemName:icon).frame(width:16).foregroundStyle(Theme.muted)
                Text(title).lineLimit(1)
                Spacer()
                Image(systemName:"arrow.up.left.and.arrow.down.right").foregroundStyle(Theme.accent)
            }.font(Theme.label).padding(.horizontal,10).frame(height:31).well().contentShape(Rectangle())
        }.buttonStyle(.plain).help("Frame "+title)
    }
    func nudge(_ title:String,_ key:String,_ step:String,_ lo:Double,_ hi:Double,
               _ negative:String,_ positive:String) -> some View {
        SettingRow(title:title) {
            HStack(spacing:4) {
                Tool("chevron."+negative,title+" "+negative+" "+step,size:11) { model.moveView([key:lo]) }
                Text(step).font(Theme.label.monospacedDigit()).frame(width:52)
                Tool("chevron."+positive,title+" "+positive+" "+step,size:11) { model.moveView([key:hi]) }
            }.well()
        }
    }
}
