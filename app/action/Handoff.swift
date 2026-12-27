import AppKit

// The action sandbox can read its own bundle, but may not read the parent
// Info.plist. Ask Launch Services to match the enclosing path and identifier.
enum InspectionHandoff {
    static func parent(of action: URL, identifier: String, registered: [URL]) -> URL? {
        guard action.isFileURL, action.lastPathComponent == "Inspect.appex",
              identifier.hasSuffix(".Inspect"), identifier.count > ".Inspect".count else { return nil }
        let plugins = action.deletingLastPathComponent()
        let contents = plugins.deletingLastPathComponent()
        let app = contents.deletingLastPathComponent()
        guard plugins.lastPathComponent == "PlugIns", contents.lastPathComponent == "Contents",
              app.pathExtension.lowercased() == "app" else { return nil }
        return registered.first { $0.isFileURL && $0.standardizedFileURL.path == app.standardizedFileURL.path }
    }

    @MainActor static func open(_ file: URL, action: URL, identifier: String,
                                completion: @escaping @MainActor (String?) -> Void) {
        let workspace = NSWorkspace.shared
        let id = String(identifier.dropLast(".Inspect".count))
        guard file.isFileURL, !id.isEmpty, identifier.hasSuffix(".Inspect"),
              let target = parent(of:action,identifier:identifier,
                                  registered:workspace.urlsForApplications(withBundleIdentifier:id)) else {
            completion("Couldn’t find this copy of Mote. Launch it once, then try again.")
            return
        }
        let options = NSWorkspace.OpenConfiguration()
        options.allowsRunningApplicationSubstitution = false
        workspace.open([file],withApplicationAt:target,configuration:options) { app,error in
            let opened = app?.bundleIdentifier == id && error == nil
            let message = error?.localizedDescription ?? "macOS couldn’t open the file in this copy of Mote."
            DispatchQueue.main.async { completion(opened ? nil : message) }
        }
    }
}
