import SwiftUI

// Describe the published image even if the inspector already has pending edits.
// Keep paths, scene names and the contents of the scene off the clipboard.
struct TimingReport {
    let subtitle: String
    let rows: [(label:String,value:String)]
    var text: String {
        ([subtitle] + rows.map { $0.label + "  " + $0.value }).joined(separator:"\n")
    }
    static func importTime(_ seconds:Double) -> String {
        String(format:"%.2f ms",seconds*1000)
    }
    let hasImport: Bool
    init(_ frame:ResultFrame,device:String) {
        let shot = frame.shot, image = frame.image
        let metal = shot.backend == "metal"
        let label = metal ? device + " · Metal" : "CPU"
        let samples = shot.adaptive ? "max spp" : "spp"
        subtitle = "\(label) · \(image.width) × \(image.height) · \(image.samples) \(samples)"
        func ms(_ value:Double) -> String { String(format:"%.2f ms",value) }
        func setup(_ count:UInt,_ duration:Double) -> String {
            count == 0 ? "Reused" : "\(count) new · " + ms(duration)
        }
        var items = [("Total elapsed",ms(frame.elapsed*1000))]
        if let preview = frame.firstPreview { items.append(("First preview",ms(preview*1000))) }
        if metal {
            items.append(("Shader libraries",setup(image.librariesCreated,image.libraryMilliseconds)))
            items.append(("Compute pipelines",setup(image.pipelinesCreated,image.pipelineMilliseconds)))
            let build = image.meshesReused && !image.accelerationReused ? "Instance build" : "Acceleration build"
            items.append((build,image.accelerationReused ? "Reused" : ms(image.accelerationWallMilliseconds)))
            items.append(("GPU shading",ms(image.gpuMilliseconds)))
        }
        hasImport = frame.importSeconds != nil
        if let seconds = frame.importSeconds { items.append(("Import time",Self.importTime(seconds))) }
        rows = items
    }
    @discardableResult func copy(to board:NSPasteboard) -> Bool {
        board.clearContents()
        return board.setString(text,forType:.string)
    }
}

struct TimingDetails: View {
    let report: TimingReport
    @State private var copied = false
    var body: some View {
        VStack(alignment:.leading,spacing:12) {
            HStack {
                Text("Render timings").font(.headline)
                Spacer()
                Button {
                    copied = report.copy(to:.general)
                } label: {
                    Label(copied ? "Copied" : "Copy",systemImage:copied ? "checkmark" : "doc.on.doc")
                }.buttonStyle(.plain).foregroundStyle(Theme.accent).font(Theme.label)
            }
            Text(report.subtitle).font(Theme.label).foregroundStyle(Theme.subtle)
            Rule()
            ForEach(report.rows.indices,id:\.self) { i in
                let row = report.rows[i]
                HStack {
                    Text(row.label).foregroundStyle(i == 0 ? Theme.text : Theme.subtle)
                    Spacer()
                    Text(row.value).monospacedDigit().foregroundStyle(i == 0 ? Theme.accent : Theme.text)
                }
            }
            Text(report.hasImport ? "Import time is separate from total elapsed. Render stages can overlap." :
                 "Elapsed time includes setup and rendering. The timings can overlap.")
                .font(.caption).foregroundStyle(Theme.muted).fixedSize(horizontal:false,vertical:true)
        }.lineLimit(nil).font(Theme.body).padding(18).frame(width:328)
    }
}
