// Launch as a separate sandboxed process. The file is a resource of this
// test app so the test needs neither extra entitlements nor Finder settings.
import AppKit

@main enum Sender {
    @MainActor static func main() {
        let args = CommandLine.arguments
        let action = URL(fileURLWithPath:args[1],isDirectory:true)
        let identifier = args[2]
        let file = Bundle.main.resourceURL!.appendingPathComponent("Spiral #1."+args[3])
        let parent = action.deletingLastPathComponent().deletingLastPathComponent().deletingLastPathComponent()
        let other = parent.deletingLastPathComponent().appendingPathComponent("Older.app")
        let legacy = InspectionIdentity.privateApp + ".Inspect"
        precondition(InspectionHandoff.parent(of:action,identifier:legacy,registered:[parent]) == nil)
        precondition(InspectionIdentity.parentID(for:InspectionIdentity.privateAction) == InspectionIdentity.privateApp)
        precondition(InspectionIdentity.parentID(for:"com.moterenderer.Mote.Inspect") == "com.moterenderer.Mote")
        precondition(InspectionHandoff.parent(of:action,identifier:identifier,registered:[other]) == nil)
        precondition(InspectionHandoff.parent(of:action,identifier:identifier,registered:[other,parent]) == parent)
        precondition(InspectionHandoff.parent(of:action,identifier:"wrong",registered:[parent]) == nil)
        let detached = parent.appendingPathComponent("Contents/Resources/Inspect.appex")
        precondition(InspectionHandoff.parent(of:detached,identifier:identifier,registered:[parent]) == nil)
        precondition(FileManager.default.isReadableFile(atPath:file.path))
        print("Parent Info.plist readable by sender:",
              FileManager.default.isReadableFile(atPath:parent.appendingPathComponent("Contents/Info.plist").path))
        InspectionHandoff.open(file,action:action,identifier:identifier) { error in
            if let error { print(error); exit(1) }
            print("Launch Services accepted",file.pathExtension)
            exit(0)
        }
        RunLoop.main.run(until:Date().addingTimeInterval(12))
        exit(2)
    }
}
