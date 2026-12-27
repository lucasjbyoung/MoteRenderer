import SwiftUI
import UniformTypeIdentifiers

@MainActor extension AppDelegate {
    @objc func chooseInspection() {
        let picker = NSOpenPanel()
        picker.title = "Inspect Scene"
        picker.prompt = "Inspect"
        picker.allowedContentTypes = Workspace.sceneExtensions.compactMap { UTType(filenameExtension:$0) }
        picker.beginSheetModal(for:window) { [weak self] response in
            guard response == .OK, let url = picker.url else { return }
            self?.inspect(url)
        }
    }

    func inspect(_ url: URL) {
        guard window.attachedSheet == nil, inspection == nil else { return }
        let session = SceneInspection()
        inspection = session
        session.select(url)
        let sheet = NSPanel(contentRect:NSRect(x:0,y:0,width:682,height:420),
                            styleMask:[.titled,.fullSizeContentView],backing:.buffered,defer:false)
        sheet.title = "Inspect Scene"
        sheet.titleVisibility = .hidden
        sheet.titlebarAppearsTransparent = true
        sheet.contentView = NSHostingView(rootView:InspectionView(state:session,open:{ [weak self] _ in
            self?.finishInspection(open:true)
        },done:{ [weak self] in self?.finishInspection(open:false) }))
        window.beginSheet(sheet) { [weak self] result in
            session.close()
            self?.inspection = nil
            if result == .OK, let url = session.file?.url { self?.model.open(url) }
        }
    }

    func finishInspection(open: Bool) {
        guard let inspection, let sheet = window.attachedSheet else { return }
        inspection.stop()
        window.endSheet(sheet,returnCode:open ? .OK : .cancel)
    }
}
