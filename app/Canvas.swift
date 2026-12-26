import MetalKit
import SwiftUI

private struct DisplayParameters {
    var ev, split, zoom, offsetX, offsetY: Float
    var pass: UInt32
    var left: Float = 0, top: Float = 0, width: Float = 0, height: Float = 0
}

// Upload only on publication. Panning, zooming, exposure and A/B comparison
// change the small display uniform, never the linear render buffers.
final class FilmView: MTKView {
    private var pipeline: MTLRenderPipelineState?
    private var commands: MTLCommandQueue?
    private var current: MTLTexture?
    private var prior: MTLTexture?
    private var geometry: MTLBuffer?
    private weak var source: MRImage?
    private weak var reference: MRImage?
    private var params = DisplayParameters(ev:0,split:0,zoom:1,offsetX:0,offsetY:0,pass:0)
    var onPresented: ((Int, UInt32) -> Void)?
    var onFailure: ((String) -> Void)?
    weak var workspace: Workspace?
    private var origin: CGPoint?
    private var startPose: MRPose?
    private var regionDrag: RegionDrag?
    private var initialPan = CGSize.zero
    private var dragged = false
    override var mouseDownCanMoveWindow: Bool { false }
    override func acceptsFirstMouse(for event: NSEvent?) -> Bool { true }
    private func location(_ event:NSEvent) -> CGPoint {
        let p = convert(event.locationInWindow,from:nil)
        return CGPoint(x:p.x,y:isFlipped ? p.y : bounds.height-p.y)
    }
    override func mouseDown(with event:NSEvent) {
        guard let model = workspace else { return }
        origin = location(event); initialPan = model.pan
        startPose = model.viewPose; dragged = false
        regionDrag = nil
        if model.region.active && !model.region.detail, let image = source, let origin {
            let radius = 8/max(1,model.zoom)
            regionDrag = RegionDrag(coordinates(origin,bounds.size,model), image:image,box:model.region.box,
                                    tolerance:CGSize(width:radius/bounds.width,height:radius/bounds.height))
            return
        }
        if event.clickCount == 2 {
            origin = nil
            if model.exploring { model.frameView() }
            else if model.zoom != 1 { model.fit() } else { model.zoom = 2 }
        }
    }
    override func mouseDragged(with event:NSEvent) {
        guard let model = workspace, let origin else { return }
        let p = location(event)
        let delta = CGSize(width:p.x-origin.x,height:p.y-origin.y)
        guard (dragged && model.exploring) || hypot(delta.width,delta.height)>=2 else { return }
        dragged = true
        if let regionDrag {
            if model.region.active { model.region.draft = regionDrag.box(at:coordinates(p,bounds.size,model)) }
        } else if model.exploring {
            model.moveView(model.gesture.options(delta,bounds.size),from:startPose,dragging:true)
        } else if model.comparing && model.canCompare {
            model.split = min(1,max(0,p.x/bounds.width))
        } else {
            let extent = max(0,model.zoom-1)/2
            let w = bounds.width*extent, h = bounds.height*extent
            model.pan = CGSize(width:min(w,max(-w,initialPan.width+delta.width)),
                               height:min(h,max(-h,initialPan.height+delta.height)))
        }
    }
    override func mouseUp(with event:NSEvent) {
        defer { origin = nil; startPose = nil; regionDrag = nil }
        if let model = workspace, let regionDrag {
            if model.region.draft != nil {
                model.setRegion(regionDrag.box(at:coordinates(location(event),bounds.size,model)))
            }
            return
        }
        if dragged, startPose != nil { workspace?.endViewGesture() }
        guard let model = workspace, let p = origin, !dragged, let image = source,
              let bytes = image.geometry, !model.comparing, !model.rendering, !model.region.active else { return }
        let uv = coordinates(p,bounds.size,model)
        let x = min(Int(image.width)-1,max(0,Int(uv.x*Double(image.width))))
        let y = min(Int(image.height)-1,max(0,Int(uv.y*Double(image.height))))
        let offset = (y*Int(image.width)+x)*32
        let (instance,primitive) = bytes.withUnsafeBytes {
            (Int($0.loadUnaligned(fromByteOffset:offset+16,as:UInt32.self)),
             Int($0.loadUnaligned(fromByteOffset:offset+24,as:UInt32.self)))
        }
        model.pick(instance,primitive:primitive)
    }
    func configure() throws {
        guard let device else { throw AppError("No Metal display device is available.") }
        colorPixelFormat = .bgra8Unorm_srgb
        colorspace = CGColorSpace(name:CGColorSpace.sRGB)
        framebufferOnly = true
        isPaused = true
        enableSetNeedsDisplay = true
        let shader = Workspace.resources.appendingPathComponent("Shaders/Display.metal")
        let library = try device.makeLibrary(source:String(contentsOf:shader,encoding:.utf8),options:nil)
        let descriptor = MTLRenderPipelineDescriptor()
        descriptor.vertexFunction = library.makeFunction(name:"canvasVertex")
        descriptor.fragmentFunction = library.makeFunction(name:"canvasPixel")
        descriptor.colorAttachments[0].pixelFormat = colorPixelFormat
        pipeline = try device.makeRenderPipelineState(descriptor:descriptor)
        commands = device.makeCommandQueue()
    }
    private func texture(_ image: MRImage) -> MTLTexture? {
        let w = Int(image.width), h = Int(image.height)
        let d = MTLTextureDescriptor.texture2DDescriptor(pixelFormat:.rgba32Float,width:w,height:h,mipmapped:false)
        d.storageMode = .shared
        d.usage = .shaderRead
        guard let t = device?.makeTexture(descriptor:d) else { return nil }
        image.rgba.withUnsafeBytes { ptr in
            t.replace(region:MTLRegionMake2D(0,0,w,h),mipmapLevel:0,withBytes:ptr.baseAddress!,bytesPerRow:w*16)
        }
        return t
    }
    func showStill(_ image:MRImage) {
        guard image !== source || current == nil else { return }
        present(image,prior:nil,params:DisplayParameters(ev:0,split:0,zoom:1,offsetX:0,offsetY:0,pass:0))
    }
    fileprivate func present(_ image: MRImage, prior old: MRImage?, params p: DisplayParameters) {
        if source !== image || current == nil {
            source = image
            current = texture(image)
            geometry = nil
        }
        if reference !== old || old == nil && prior != nil {
            reference = old
            prior = old.flatMap(texture)
        }
        if p.pass != 0 && geometry == nil, let g = image.geometry {
            geometry = g.withUnsafeBytes { device?.makeBuffer(bytes:$0.baseAddress!,length:$0.count,options:.storageModeShared) }
        }
        guard current != nil, old == nil || prior != nil, p.pass == 0 || geometry != nil else {
            onFailure?("Could not allocate the display image. Try a smaller resolution.")
            return
        }
        params = p
        needsDisplay = true
    }
    override func draw(_ dirtyRect: NSRect) {
        guard let pipeline, let current, let pass = currentRenderPassDescriptor, let drawable = currentDrawable,
              let command = commands?.makeCommandBuffer(), let encoder = command.makeRenderCommandEncoder(descriptor:pass)
        else { return }
        encoder.setRenderPipelineState(pipeline)
        encoder.setFragmentTexture(current,index:0)
        encoder.setFragmentTexture(prior ?? current,index:1)
        encoder.setFragmentBytes(&params,length:MemoryLayout<DisplayParameters>.stride,index:0)
        if let geometry { encoder.setFragmentBuffer(geometry,offset:0,index:1) }
        else {
            var empty = SIMD8<Float>.zero
            encoder.setFragmentBytes(&empty,length:32,index:1)
        }
        encoder.drawPrimitives(type:.triangle,vertexStart:0,vertexCount:3)
        encoder.endEncoding()
        if let onPresented, let source {
            let n = Int(source.samples), channel = params.pass
            drawable.addPresentedHandler { _ in
                DispatchQueue.main.async { onPresented(n,channel) }
            }
        }
        command.present(drawable)
        command.commit()
    }
}

struct StillFrame: NSViewRepresentable {
    let image: MRImage
    var presented: (() -> Void)? = nil
    func makeNSView(context:Context) -> FilmView {
        let film = FilmView(frame:.zero,device:MTLCreateSystemDefaultDevice())
        if let presented { film.onPresented = { _,_ in presented() } }
        do { try film.configure() }
        catch { film.toolTip = error.localizedDescription }
        return film
    }
    func updateNSView(_ film:FilmView,context:Context) { film.showStill(image) }
}

private struct MetalImage: NSViewRepresentable {
    @ObservedObject var model: Workspace
    let image: MRImage
    let size: CGSize
    func makeNSView(context: Context) -> FilmView {
        let view = FilmView(frame:.zero,device:MTLCreateSystemDefaultDevice())
        view.workspace = model
        view.onFailure = { [weak model] message in
            DispatchQueue.main.async { if model?.error == nil { model?.error = message } }
        }
        if model.testing {
            view.onPresented = { [weak model] n,pass in model?.presented?(n,pass) }
        }
        do { try view.configure() }
        catch { view.onFailure?(error.localizedDescription) }
        return view
    }
    func updateNSView(_ view: FilmView,context: Context) {
        let compare = model.canCompare && model.comparing
        let detail = model.region.detail || model.region.original ? nil : model.regionImage
        let bounds = detail != nil ? model.region.box?.normalised(image) ?? .zero : .zero
        view.present(image,prior:compare ? model.previous?.image : detail,
                     params:DisplayParameters(ev:Float(model.exposure),split:compare ? Float(model.split) : 0,
                         zoom:Float(max(1,model.zoom)),offsetX:Float(model.pan.width/max(1,size.width)),
                         offsetY:Float(model.pan.height/max(1,size.height)),
                         pass:image.geometry != nil ? UInt32(model.pass.rawValue) : 0,
                         left:Float(bounds.minX),top:Float(bounds.minY),width:Float(bounds.width),height:Float(bounds.height)))
    }
}

struct CanvasView: View {
    @ObservedObject var model: Workspace
    @State private var pinchPose: MRPose?
    @State private var startZoom: Double?
    @State private var pixel = ""
    @Environment(\.displayScale) var backing
    @Environment(\.colorScheme) var scheme
    var body: some View {
        GeometryReader { proxy in
            let available = proxy.size
            if let image = model.frame {
                let fit = max(0.001,min((available.width-52)/Double(image.width),(available.height-40)/Double(image.height)))
                let scale = fit * min(1,model.zoom)
                let size = CGSize(width:max(1,Double(image.width)*scale),height:max(1,Double(image.height)*scale))
                ZStack {
                    MetalImage(model:model,image:image,size:size)
                        .frame(width:size.width,height:size.height)
                        .shadow(color:.black.opacity(scheme == .dark ? 0.32 : 0.15),radius:14,y:5)
                        .overlay(Rectangle().stroke(.white.opacity(0.07),lineWidth:1).allowsHitTesting(false))
                        .accessibilityLabel("Rendered \(model.pass.title), \(image.width) by \(image.height)")
                        .onContinuousHover { phase in
                            if case .active(let at) = phase {
                                let uv = coordinates(at,size,model)
                                let x = min(Int(image.width)-1,max(0,Int(uv.x*Double(image.width))))
                                let y = min(Int(image.height)-1,max(0,Int(uv.y*Double(image.height))))
                                let v = image.rgba.withUnsafeBytes { $0.loadUnaligned(fromByteOffset:(y*Int(image.width)+x)*16,as:SIMD4<Float>.self) }
                                pixel = String(format:"%d, %d     R %.3f   G %.3f   B %.3f",x,y,v.x,v.y,v.z)
                            } else { pixel = "" }
                        }
                    if model.region.active && !model.region.detail {
                        RegionOverlay(model:model,image:image,size:size)
                            .frame(width:size.width,height:size.height).clipped().allowsHitTesting(false)
                    }
                    if model.comparing && model.canCompare {
                        Rectangle().fill(.white).frame(width:1.5,height:size.height)
                            .overlay(Image(systemName:"arrow.left.and.right").font(.system(size:11,weight:.semibold))
                                .foregroundColor(.black).frame(width:28,height:28).background(.white,in:Circle()))
                            .offset(x:size.width*(model.split-0.5)).allowsHitTesting(false)
                    }
                }
                .frame(width:size.width,height:size.height)
                .overlay(alignment:.topLeading) {
                    if model.region.active {
                        let name = model.region.detail ? "Region detail" : model.region.original ? "Original" :
                            model.region.stale ? "Region  ·  Earlier frame outside" :
                            model.region.box == nil ? "Drag to select a region" : "Render region"
                        Label(name,systemImage:"viewfinder").font(Theme.section)
                            .foregroundStyle(.white).padding(.horizontal,10).padding(.vertical,6)
                            .background(.black.opacity(0.68),in:Capsule()).padding(11).allowsHitTesting(false)
                    }
                    if model.exploring {
                        Label("Free view",systemImage:"rotate.3d").font(Theme.section)
                            .foregroundStyle(.white).padding(.horizontal,10).padding(.vertical,6)
                            .background(.black.opacity(0.62),in:Capsule()).padding(11)
                            .allowsHitTesting(false)
                    }
                    if model.comparing && model.canCompare {
                        HStack {
                            Text("A  ·  Previous").padding(6).background(.black.opacity(0.6),in:RoundedRectangle(cornerRadius:5))
                            Spacer()
                            Text("B  ·  Current").padding(6).background(.black.opacity(0.6),in:RoundedRectangle(cornerRadius:5))
                        }.font(Theme.section).foregroundStyle(.white).padding(10).allowsHitTesting(false)
                    }
                }
                .simultaneousGesture(MagnificationGesture().onChanged { factor in
                    if model.exploring {
                        if pinchPose == nil { pinchPose = model.viewPose }
                        model.moveView(["dolly":max(0.01,min(100,1/Double(factor)))],from:pinchPose,dragging:true)
                        return
                    }
                    if startZoom == nil { startZoom = model.zoom }
                    model.zoom = max(1,min(12,(startZoom ?? 1)*factor))
                    clampPan(size)
                }.onEnded { _ in
                    if pinchPose != nil { model.endViewGesture() }
                    startZoom = nil; pinchPose = nil
                })
                .onChange(of:fit*backing,initial:true) { old,new in
                    let exact = old != new && model.zoom == model.pixelZoom && model.zoom != 1
                    model.pixelZoom = 1/new
                    if exact { model.zoomPixels() }
                }
                .onChange(of:size) { _,newSize in clampPan(newSize) }
                .onChange(of:model.zoom) { _,_ in clampPan(size) }
                .frame(width:available.width,height:available.height)
                .overlay(alignment:.bottomLeading) {
                    if !pixel.isEmpty && model.pass == .beauty && !model.comparing && (!model.region.active || model.region.detail) {
                        Text(pixel).font(.system(size:10,design:.monospaced)).foregroundColor(Theme.muted)
                            .padding(.horizontal,8).frame(height:19).background(Theme.canvas.opacity(0.9))
                            .padding(.leading,17).allowsHitTesting(false)
                    }
                }
            } else {
                VStack(spacing:16) {
                    if model.loading || model.rendering { ProgressView().controlSize(.small) }
                    else { Image(systemName:"cube.transparent").font(.system(size:36)) }
                    Text(model.phase).foregroundColor(Theme.muted)
                }.frame(width:available.width,height:available.height)
            }
        }
        .background(Theme.canvas)
        .clipped()
    }
    func clampPan(_ size: CGSize) {
        let bound = max(0,model.zoom-1)/2
        model.pan = CGSize(width:min(size.width*bound,max(-size.width*bound,model.pan.width)),
                           height:min(size.height*bound,max(-size.height*bound,model.pan.height)))
    }
}

private func coordinates(_ p: CGPoint,_ size: CGSize,_ model: Workspace) -> CGPoint {
        CGPoint(x:((p.x-model.pan.width)/size.width-0.5)/max(1,model.zoom)+0.5,
                y:((p.y-model.pan.height)/size.height-0.5)/max(1,model.zoom)+0.5)
    }
