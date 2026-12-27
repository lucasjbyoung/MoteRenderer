import Foundation

// Private previews 26 and 27 shared an unnumbered Finder entry. Use a
// separate, stable identity for the numbered action across future upgrades.
enum InspectionIdentity {
    static let privateApp = "com.moterenderer.Mote.PrivateAir"
    static let privateAction = privateApp + ".SceneInspector"

    static func parentID(for action: String) -> String? {
        if action == privateAction { return privateApp }
        guard action.hasSuffix(".Inspect") else { return nil }
        let parent = String(action.dropLast(".Inspect".count))
        return parent.isEmpty || parent == privateApp ? nil : parent
    }

    static func edition(of bundle: Bundle) -> String? {
        guard let id = bundle.bundleIdentifier, id == privateApp || id == privateAction,
              let build = bundle.object(forInfoDictionaryKey:"CFBundleVersion") as? String else { return nil }
        return "Preview " + build
    }
}
