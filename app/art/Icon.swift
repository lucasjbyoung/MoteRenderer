// Build the local app icon with native vector paths at each backing scale.
import AppKit

let folder = URL(fileURLWithPath: CommandLine.arguments[1])
for size in [16,32,128,256,512] {
    for scale in [1,2] {
        let pixels = size * scale
        let bitmap = NSBitmapImageRep(bitmapDataPlanes:nil,pixelsWide:pixels,pixelsHigh:pixels,
            bitsPerSample:8,samplesPerPixel:4,hasAlpha:true,isPlanar:false,colorSpaceName:.deviceRGB,bytesPerRow:0,bitsPerPixel:0)!
        NSGraphicsContext.saveGraphicsState()
        NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep:bitmap)
        let g = NSGraphicsContext.current!.cgContext
        g.scaleBy(x:CGFloat(pixels)/1024,y:CGFloat(pixels)/1024)
        let plate = NSBezierPath(roundedRect:NSRect(x:95,y:95,width:834,height:834),xRadius:190,yRadius:190)
        let dark = NSColor(srgbRed:0.055,green:0.045,blue:0.13,alpha:1)
        let violet = NSColor(srgbRed:0.33,green:0.26,blue:0.69,alpha:1)
        g.setShadow(offset:CGSize(width:0,height:-9),blur:20,color:NSColor.black.withAlphaComponent(0.4).cgColor)
        dark.setFill()
        plate.fill()
        g.setShadow(offset:.zero,blur:0,color:nil)
        NSGradient(starting:dark,ending:violet)!.draw(in:plate,angle:115)
        NSColor.white.withAlphaComponent(0.32).setStroke()
        plate.lineWidth = 4
        plate.stroke()
        for i in 0...6 {
            let a = Double(i) * .pi / 3
            let r = i == 6 ? 101.0 : 82.0
            let x = 512 + (i == 6 ? 0 : 210*cos(a))
            let y = 512 + (i == 6 ? 0 : 210*sin(a))
            let orb = NSBezierPath(ovalIn:NSRect(x:x-r,y:y-r,width:r*2,height:r*2))
            let tint = NSColor(srgbRed:0.55,green:0.47,blue:1,alpha:1)
            NSGradient(starting:.white,ending:i == 6 ? .white : tint)!.draw(in:orb,angle:285)
        }
        NSGraphicsContext.restoreGraphicsState()
        let name = "icon_\(size)x\(size)" + (scale == 1 ? "" : "@2x") + ".png"
        try bitmap.representation(using:.png,properties:[:])!.write(to:folder.appendingPathComponent(name))
    }
}
