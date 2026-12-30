// Test the actual predicate and package. This does not register or enable an action.
import AppKit
import UniformTypeIdentifiers

func dictionary(_ url:URL) throws -> [String:Any] {
    try PropertyListSerialization.propertyList(from:Data(contentsOf:url),format:nil) as! [String:Any]
}
let app = URL(fileURLWithPath:CommandLine.arguments[1])
let plugin = app.appendingPathComponent("Contents/PlugIns/Inspect.appex/Contents")
let parent = try dictionary(app.appendingPathComponent("Contents/Info.plist"))
let child = try dictionary(plugin.appendingPathComponent("Info.plist"))
let host = parent["CFBundleIdentifier"] as! String
let air = host == "com.moterenderer.Mote.PrivateAir"
let build = parent["CFBundleVersion"] as! String
let label = air ? "Inspect in Mote "+build : "Inspect in Mote"
precondition(child["CFBundleIdentifier"] as! String == host+(air ? ".SceneInspector" : ".Inspect"))
precondition(child["CFBundleDisplayName"] as? String == label && child["CFBundleName"] as? String == label)
for key in ["CFBundleVersion","CFBundleShortVersionString"] {
    precondition(child[key] as! String == parent[key] as! String)
}
if air {
    precondition(parent["CFBundleShortVersionString"] as? String == "0.1."+build)
    let types = parent["CFBundleDocumentTypes"] as! [[String:Any]]
    precondition(types.count == 15 && types[0]["LSItemContentTypes"] as! [String] == ["com.moterenderer.scene"])
    precondition(types[0]["LSHandlerRank"] as? String == "Owner")
    precondition(types.dropFirst().allSatisfy {
        $0["LSHandlerRank"] as? String == "None" && $0["CFBundleTypeRole"] as? String == "Viewer"
    })
}
let spec = child["NSExtension"] as! [String:Any]
precondition(spec["NSExtensionPointIdentifier"] as! String == "com.apple.ui-services")
precondition(spec["NSExtensionPrincipalClass"] as! String == "MoteSceneActionController")
let settings = spec["NSExtensionAttributes"] as! [String:Any]
precondition(settings["NSExtensionServiceFinderPreviewLabel"] as? String == label)
print("Verified Finder label",label)
precondition(settings["NSExtensionServiceAllowsFinderPreviewItem"] as! Bool)
precondition(settings["NSExtensionServiceRoleType"] as! String == "NSExtensionServiceRoleTypeViewer")
let rule = NSPredicate(format:settings["NSExtensionActivationRule"] as! String)
func matches(_ items:[[String]]) -> Bool {
    let selections = items.map { names -> NSExtensionItem in
        let item = NSExtensionItem()
        item.attachments = names.map { name in
            let provider = NSItemProvider()
            provider.registerDataRepresentation(forTypeIdentifier:name,visibility:.all) { completed in
                completed(Data(),nil)
                return nil
            }
            if name != UTType.fileURL.identifier {
                provider.registerDataRepresentation(forTypeIdentifier:UTType.fileURL.identifier,visibility:.all) { _ in nil }
            }
            return provider
        }
        return item
    }
    return rule.evaluate(with:["extensionItems":selections])
}
let scene = "com.moterenderer.scene"
let catalogue = try dictionary(URL(fileURLWithPath:"app/Info.plist"))["CFBundleDocumentTypes"] as! [[String:Any]]
let supported = catalogue.flatMap { $0["LSItemContentTypes"] as! [String] }
let receiving = parent["CFBundleDocumentTypes"] as! [[String:Any]]
precondition(catalogue.count == 15 && Set(supported).count == 18 && supported.contains("org.openvdb.vdb"))
precondition(Set(supported) == Set(receiving.flatMap { $0["LSItemContentTypes"] as! [String] }))
for identifier in supported {
    precondition(matches([[identifier]]),identifier)
}
for unrelated in ["public.file-url","public.folder","public.png","public.json","public.plain-text","public.data"] {
    precondition(!matches([[unrelated]]) && !matches([[scene,unrelated]]) && !matches([[scene],[unrelated]]))
}
precondition(!matches([]) && !matches([[]]) && !matches([[scene,scene]]) && !matches([[scene],[scene]]))
let tool = Process()
let pipe = Pipe()
tool.executableURL = URL(fileURLWithPath:"/usr/bin/codesign")
tool.arguments = ["-d","--entitlements","-","--xml",plugin.deletingLastPathComponent().path]
tool.standardOutput = pipe
try tool.run()
let data = pipe.fileHandleForReading.readDataToEndOfFile()
tool.waitUntilExit()
precondition(tool.terminationStatus == 0)
let rights = try PropertyListSerialization.propertyList(from:data,format:nil) as! [String:Bool]
precondition(rights == ["com.apple.security.app-sandbox":true,"com.apple.security.files.user-selected.read-only":true])
let resources = "Resources/Shaders"
let shaders = try FileManager.default.contentsOfDirectory(atPath:plugin.appendingPathComponent(resources).path)
precondition(shaders.contains("path.metal"))
for file in shaders {
    let bytes = try Data(contentsOf:plugin.appendingPathComponent(resources+"/"+file))
    let original = try Data(contentsOf:app.appendingPathComponent("Contents/"+resources+"/"+file))
    precondition(bytes == original)
}
print("Finder activation for 15 scene types and three aliases, rejection, sandbox and shader resources PASS")

// Resolve a real file the same way as the action's public.file-url branch.
// On a Mac without registered model types, the system can assign dyn.* IDs.
// Only the file-URL round trip is portable across those machines.
let temp = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
try FileManager.default.createDirectory(at:temp,withIntermediateDirectories:false)
defer { try? FileManager.default.removeItem(at:temp) }
for ext in ["mote","ply","stl","usdz","fbx","glb"] {
    let source = temp.appendingPathComponent("A & B #1 – café."+ext)
    try Data([1]).write(to:source)
    let provider = NSItemProvider(contentsOf:source)!
    let item = NSExtensionItem()
    item.attachments = [provider]
    let visible = rule.evaluate(with:["extensionItems":[item]])
    precondition(provider.hasItemConformingToTypeIdentifier(UTType.fileURL.identifier))
    var resolved = false
    provider.loadObject(ofClass:NSURL.self) { object,_ in
        let match = object as? URL == source
        DispatchQueue.main.async { resolved = match }
    }
    let deadline = Date().addingTimeInterval(5)
    while !resolved && Date() < deadline { RunLoop.main.run(until:Date().addingTimeInterval(0.01)) }
    precondition(resolved)
    print("Item provider",ext,"matched:",visible,"URL round trip PASS")
}
