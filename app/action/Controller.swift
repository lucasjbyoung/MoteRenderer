import SwiftUI
import UniformTypeIdentifiers

@objc(MoteSceneActionController)
final class MoteSceneActionController: NSViewController {
    private let state = SceneInspection()
    private var requested = false
    private var opening = false

    override func loadView() {
        preferredContentSize = NSSize(width:682,height:420)
        view = NSHostingView(rootView:InspectionView(state:state,open:{ [weak self] in self?.open($0) },
                                                   done:{ [weak self] in self?.finish() }))
        view.frame.size = preferredContentSize
        view.appearance = NSAppearance(named:.darkAqua)
    }

    override func viewDidAppear() {
        super.viewDidAppear()
        guard !requested else { return }
        requested = true
        receive(extensionContext?.inputItems ?? [])
    }

    func receive(_ input: [Any]) {
        guard input.count == 1, let item = input.first as? NSExtensionItem,
              let providers = item.attachments, providers.count == 1, let provider = providers.first else {
            state.message = "Select one scene or model at a time."
            return
        }
        Self.resolve(provider) { [weak self] url in
            DispatchQueue.main.async {
                guard let self, !self.state.closed else { return }
                guard let url else {
                    self.state.message = "Finder could not share this file in place. Choose File → Inspect Scene in Mote."
                    return
                }
                self.state.select(url)
            }
        }
    }

    nonisolated static func resolve(_ provider: NSItemProvider, complete:@escaping (URL?)->Void) {
        if provider.hasItemConformingToTypeIdentifier(UTType.fileURL.identifier) {
            provider.loadObject(ofClass:NSURL.self) { value,_ in complete(value as? URL) }
        } else if let type = provider.registeredTypeIdentifiers.first {
            // Never pass a provider's temporary copy to the app as an original.
            provider.loadInPlaceFileRepresentation(forTypeIdentifier:type) { url,inPlace,_ in
                complete(inPlace ? url : nil)
            }
        } else { complete(nil) }
    }

    private func open(_ url: URL) {
        guard !opening, !state.closed else { return }
        let parent = Bundle.main.bundleURL.deletingLastPathComponent().deletingLastPathComponent().deletingLastPathComponent()
        guard parent.pathExtension == "app", let identifier = Bundle(url:parent)?.bundleIdentifier,
              Bundle.main.bundleIdentifier == identifier+".Inspect" else {
            state.message = "Open the containing Mote app and choose File → Open Scene."
            return
        }
        opening = true
        NSWorkspace.shared.open([url],withApplicationAt:parent,configuration:.init()) { [weak self] _,error in
            DispatchQueue.main.async {
                guard let self else { return }
                self.opening = false
                if let error { self.state.message = error.localizedDescription }
                else { self.finish() }
            }
        }
    }

    private func finish() {
        guard !state.closed else { return }
        state.close()
        extensionContext?.completeRequest(returningItems:[],completionHandler:nil)
    }

    override func viewDidDisappear() {
        super.viewDidDisappear()
        state.close()
    }
}
