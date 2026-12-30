import SwiftUI
import UniformTypeIdentifiers

// Shared by the app's File menu and the sandboxed Finder action.
// Only single-file inputs can render here. Other readers may need dependencies,
// a separate process, or the app's import and trust dialogs.
struct InspectionError: LocalizedError {
    let errorDescription: String?
    init(_ text: String) { errorDescription = text }
}

struct InspectionFile {
    static let formats = [
        "mote":"Mote scene", "ply":"Stanford PLY", "stl":"STL", "3ds":"3D Studio",
        "obj":"Wavefront OBJ", "fbx":"FBX", "gltf":"glTF", "glb":"Binary glTF",
        "vdb":"OpenVDB", "abc":"Alembic", "blend":"Blender", "usd":"USD", "usda":"USD ASCII",
        "usdc":"USD Crate", "usdz":"USDZ package"
    ]
    static let previewLimit = 8 * 1024 * 1024
    let url: URL
    let format: String
    let bytes: Int
    let modified: Date?
    var ext: String { url.pathExtension.lowercased() }
    var previewable: Bool { ["mote","ply","stl"].contains(ext) && bytes <= Self.previewLimit }
    var note: String {
        switch ext {
        case "mote","ply","stl":
            if !previewable { return "Quick previews accept files up to 8 MiB. Open this file in Mote for the full renderer." }
            if ext == "mote" { return "Use the saved camera and lighting. Your current scene stays untouched." }
            return "Studio lighting · " + (ext == "stl" ? "millimetres · Z up" : "metres · Y up") +
                ". Open in Mote to adjust the import settings."
        case "blend": return "Requires Blender. Open in Mote to review the conversion before importing."
        case "usd","usda","usdc": return "Open in Mote to choose the USD reader. Referenced files may be loaded."
        case "usdz": return "Choose Open with OpenUSD in Mote for a self-contained package up to 128 MiB."
        case "vdb": return "Open in Mote to select one scalar density grid and check its size."
        case "abc": return "Open in Mote to select a pose from a supported Alembic cache."
        default: return "Keep any companion files nearby. Open in Mote to review materials, dimensions and import warnings."
        }
    }

    init(_ url: URL) throws {
        guard url.isFileURL, url.host == nil || url.host == "" || url.host == "localhost",
              url.query == nil, url.fragment == nil,
              let format = Self.formats[url.pathExtension.lowercased()] else {
            throw InspectionError("Select a single supported scene or model on this Mac.")
        }
        let metadata = try url.resourceValues(forKeys:[.isRegularFileKey,.isSymbolicLinkKey,.isAliasFileKey,
                                                       .fileSizeKey,.contentModificationDateKey])
        guard metadata.isRegularFile == true, metadata.isSymbolicLink != true, metadata.isAliasFile != true,
              let size = metadata.fileSize else { throw InspectionError("Choose the original file, not a folder or link.") }
        self.url = url
        self.format = format
        bytes = size
        modified = metadata.contentModificationDate
    }

    func recheck() throws {
        var source = url
        source.removeAllCachedResourceValues()
        let current = try Self(source)
        guard current.bytes == bytes, current.modified == modified else {
            throw InspectionError("This file changed. Inspect it again before continuing.")
        }
    }
}

struct InspectionPreview {
    let image: MRImage
    let display: CGImage
    let originalSize: String
    let meshes: Int
    let materials: Int
    let warnings: [String]
    let seconds: Double

    init(file: InspectionFile, job: MRJob) throws {
        guard file.previewable else { throw InspectionError(file.note) }
        try file.recheck()
        let start = ProcessInfo.processInfo.systemUptime
        let scene: [String:Any]
        if file.ext == "mote" {
            let handle = try FileHandle(forReadingFrom:file.url)
            defer { try? handle.close() }
            guard let data = try handle.read(upToCount:InspectionFile.previewLimit+1), data.count == file.bytes,
                  let document = try JSONSerialization.jsonObject(with:data) as? [String:Any] else {
                throw InspectionError("This file does not contain a Mote scene.")
            }
            scene = document
            warnings = []
        } else {
            let converted = try MREngine.convertModel(file.url.path,settings:[:],links:[:],frames:[],job:job)
            guard let document = converted["snapshot"] as? [String:Any] else {
                throw InspectionError("The mesh could not be converted.")
            }
            scene = document
            warnings = (converted["report"] as? [String:Any])?["warnings"] as? [String] ?? []
        }
        guard let width = scene["width"] as? Int, let height = scene["height"] as? Int,
              width > 0, height > 0 else { throw InspectionError("Missing or invalid image dimensions.") }
        originalSize = "\(width) × \(height)"
        meshes = (scene["meshes"] as? [Any])?.count ?? 0
        materials = (scene["materials"] as? [Any])?.count ?? 0
        let scale = min(1,480 / Double(width),300 / Double(height))
        let settings: [String:Any] = ["width":max(1,Int((Double(width)*scale).rounded())),
                                      "height":max(1,Int((Double(height)*scale).rounded())),
                                      "spp":8,"seed":42,"backend":"metal","aovs":"none"]
        let engine = MREngine()
        image = try engine.render(scene,settings:settings,job:job,time:nil,previews:false) { _,_ in }
        try file.recheck()
        display = try Self.displayImage(image)
        seconds = ProcessInfo.processInfo.systemUptime - start
    }

    // Same exposure-zero curve as Display.metal, with an explicit sRGB transfer
    // for this small bitmap. Keep the linear RGBA bytes untouched for comparison.
    private static func displayImage(_ frame: MRImage) throws -> CGImage {
        let w = Int(frame.width), h = Int(frame.height)
        var pixels = [UInt8](repeating:255,count:w*h*4)
        frame.rgba.withUnsafeBytes { bytes in
            for p in stride(from:0,to:pixels.count,by:4) {
                for i in p..<p+3 {
                    let value = bytes.loadUnaligned(fromByteOffset:i*4,as:Float.self)
                    let c = value.isFinite ? max(0,value) : 0
                    let t = c / (1+c)
                    let encoded = t <= 0.0031308 ? 12.92*t : 1.055*powf(t,1/2.4)-0.055
                    pixels[i] = UInt8(clamping:Int((255*encoded).rounded()))
                }
            }
        }
        guard let provider = CGDataProvider(data:Data(pixels) as CFData),
              let space = CGColorSpace(name:CGColorSpace.sRGB),
              let result = CGImage(width:w,height:h,bitsPerComponent:8,bitsPerPixel:32,bytesPerRow:w*4,
                                   space:space,bitmapInfo:CGBitmapInfo(rawValue:CGImageAlphaInfo.noneSkipLast.rawValue),
                                   provider:provider,decode:nil,shouldInterpolate:true,intent:.defaultIntent) else {
            throw InspectionError("Unable to display the preview.")
        }
        return result
    }
}

@MainActor final class SceneInspection: ObservableObject {
    @Published private(set) var file: InspectionFile?
    @Published private(set) var preview: InspectionPreview?
    @Published private(set) var busy = false
    @Published var message: String?
    private var scope: URL?
    private var current: MRJob?
    private let queue = DispatchQueue(label:"Mote.Inspection",qos:.userInitiated)
    private(set) var closed = false

    func select(_ url: URL) {
        guard !closed, file == nil else { return }
        if url.startAccessingSecurityScopedResource() { scope = url }
        do { file = try InspectionFile(url) }
        catch { message = error.localizedDescription }
    }

    func render() {
        guard let file, file.previewable, !closed, !busy else { return }
        let job = MRJob()
        current = job
        message = nil
        busy = true
        let work = DispatchWorkItem { [weak self] in
            let result = Result { try InspectionPreview(file:file,job:job) }
            DispatchQueue.main.async { [weak self] in
                guard let self, self.current === job, !self.closed else { return }
                self.busy = false
                self.current = nil
                do { self.preview = try result.get() }
                catch { self.message = error.localizedDescription }
            }
        }
        queue.async(execute:work)
    }

    func stop() {
        current?.cancel()
        current = nil
        busy = false
    }

    func close() {
        stop()
        closed = true
        scope?.stopAccessingSecurityScopedResource()
        scope = nil
    }
    deinit { scope?.stopAccessingSecurityScopedResource() }
}

struct InspectionView: View {
    @ObservedObject var state: SceneInspection
    var open: (URL)->Void
    var done: ()->Void
    private let lilac = Color(red:0.72,green:0.66,blue:1)
    private func detail(_ name:String, _ value:String) -> some View {
        HStack {
            Text(name).foregroundStyle(.secondary)
            Spacer()
            Text(value).fontWeight(.medium).monospacedDigit()
        }.font(.system(size:12))
    }
    var body: some View {
        VStack(spacing:0) {
            HStack(spacing:12) {
                Image(systemName:"viewfinder.circle.fill")
                    .font(.system(size:28)).foregroundStyle(lilac)
                VStack(alignment:.leading,spacing:3) {
                    HStack(spacing:9) {
                        Text("MOTE   /   INSPECT").tracking(1.2).foregroundStyle(lilac)
                        if let edition = InspectionIdentity.edition(of:.main) {
                            Text(edition).foregroundStyle(.secondary)
                                .padding(.horizontal,7).padding(.vertical,2)
                                .background(.white.opacity(0.07),in:Capsule())
                        }
                    }.font(.system(size:10,weight:.semibold)).lineLimit(1).fixedSize()
                    Text(state.file?.url.lastPathComponent ?? "Scene inspection")
                        .font(.system(size:17,weight:.semibold)).lineLimit(1).truncationMode(.middle)
                }
                Spacer()
                if let file = state.file {
                    Text(file.format).font(.callout.weight(.medium)).padding(.horizontal,10).padding(.vertical,5)
                        .background(.white.opacity(0.07),in:Capsule())
                }
            }.padding(18)
            Divider()
            HStack(spacing:18) {
                ZStack {
                    Color.black.opacity(0.52)
                    if state.busy {
                        VStack(spacing:12) { ProgressView().controlSize(.small); Text("Rendering preview…") }
                    } else if let preview = state.preview {
                        Image(decorative:preview.display,scale:1).resizable().aspectRatio(contentMode:.fit)
                            .accessibilityLabel("Rendered preview")
                    } else {
                        VStack(spacing:12) {
                            Image(systemName:state.message == nil ? "cube.transparent" : "exclamationmark.triangle")
                                .font(.system(size:42,weight:.light)).foregroundStyle(lilac)
                            Text(state.message != nil ? "Check the file details" :
                                 state.file?.previewable == true ? "Ready to preview" : state.file?.format ?? "Mote")
                                .font(.headline)
                        }
                    }
                }.frame(maxWidth:.infinity,maxHeight:.infinity).clipShape(RoundedRectangle(cornerRadius:10))
                VStack(alignment:.leading,spacing:10) {
                    if let file = state.file {
                        detail("File size",ByteCountFormatter.string(fromByteCount:Int64(file.bytes),countStyle:.file))
                        if let preview = state.preview {
                            detail("Scene",preview.originalSize)
                            detail("Meshes",String(preview.meshes))
                            detail("Materials",String(preview.materials))
                            Divider()
                            detail("Preview","\(preview.image.width) × \(preview.image.height)")
                            detail("Metal","8 spp")
                            detail("Elapsed",String(format:"%.2f s",preview.seconds))
                        } else if file.previewable {
                            detail("Samples","8 spp")
                            detail("Renderer","Metal")
                        }
                        Divider()
                    }
                    ScrollView {
                        VStack(alignment:.leading,spacing:6) {
                            if let error = state.message {
                                Text(error).foregroundStyle(.orange)
                            } else if let preview = state.preview {
                                if preview.warnings.isEmpty {
                                    Label("Preview only. No file saved.",systemImage:"eye")
                                } else {
                                    ForEach(Array(preview.warnings.enumerated()),id:\.offset) { _,text in
                                        Text(text).foregroundStyle(.orange)
                                    }
                                }
                            } else {
                                Text(state.file?.note ?? "Reading selection…")
                                Text("Only open files you trust.")
                            }
                        }.frame(maxWidth:.infinity,alignment:.leading).font(.callout).foregroundStyle(.secondary)
                    }
                }.frame(width:193)
            }.padding(18)
            Divider()
            HStack(spacing:10) {
                Button("Done",action:done).keyboardShortcut(.cancelAction)
                Spacer()
                if state.file?.previewable == true {
                    if state.busy { Button("Stop") { state.stop() } }
                    else {
                        Button { state.render() } label: {
                            Label(state.preview == nil ? "Render Preview" : "Render Again",systemImage:"play.fill")
                        }
                    }
                }
                Button("Open in Mote") {
                    guard let file = state.file else { return }
                    do { try file.recheck(); open(file.url) }
                    catch { state.message = error.localizedDescription }
                }.disabled(state.file == nil || state.busy).buttonStyle(.borderedProminent).tint(Color.indigo)
            }.controlSize(.large).padding(.horizontal,18).padding(.vertical,13)
        }
        .frame(width:682,height:420)
        .background(Color(red:0.115,green:0.115,blue:0.14))
        .environment(\.colorScheme,.dark)
    }
}
