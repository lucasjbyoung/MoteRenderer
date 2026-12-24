import SwiftUI

enum Theme {
    static func tone(_ d: Int, _ l: Int) -> Color {
        Color(nsColor:NSColor(name:nil) { appearance in
            let hex = appearance.bestMatch(from:[.aqua,.darkAqua]) == .darkAqua ? d : l
            return NSColor(srgbRed:CGFloat(hex>>16)/255,green:CGFloat(hex>>8&255)/255,blue:CGFloat(hex&255)/255,alpha:1)
        })
    }
    static let base = tone(0x1c1d22,0xf4f5f8)
    static let bar = tone(0x222329,0xfcfcfe)
    static let canvas = tone(0x101114,0xe4e6ec)
    static let field = tone(0x2b2c34,0xffffff)
    static let line = tone(0x34353d,0xd9dbe3)
    static let edge = tone(0x101115,0xcdd0db)
    static let text = tone(0xedeef3,0x202127)
    static let subtle = tone(0xc2c3ce,0x464853)
    static let muted = tone(0x9799a7,0x656775)
    static let accent = tone(0xb0a1ff,0x6444d4)
    static let selected = tone(0x39354e,0xe7e2ff)
    static let green = tone(0x67dab3,0x198461)
    static let gold = tone(0xe9b774,0xb46d22)
    static let body = Font.system(size:13,weight:.regular)
    static let label = Font.system(size:12,weight:.medium)
    static let section = Font.system(size:11,weight:.semibold)
}

struct Rule: View {
    var body: some View { Rectangle().fill(Theme.line).frame(height:1) }
}

struct VerticalRule: View {
    var body: some View { Rectangle().fill(Theme.line).frame(width:1) }
}

struct Tool: View {
    var symbol: String
    var help: String
    var on = false
    var size: CGFloat = 14
    var action: () -> Void
    @State private var hover = false
    init(_ symbol: String,_ help: String,on: Bool = false,size: CGFloat = 14,action:@escaping () -> Void) {
        self.symbol = symbol; self.help = help; self.on = on; self.size = size; self.action = action
    }
    var body: some View {
        Button(action:action) {
            Image(systemName:symbol).font(.system(size:size,weight:.medium))
                .foregroundStyle(on ? Theme.accent : hover ? Theme.text : Theme.subtle)
                .frame(width:28,height:27).contentShape(Rectangle())
                .background(on ? Theme.selected : hover ? Theme.line : .clear,in:RoundedRectangle(cornerRadius:6))
        }
        .buttonStyle(.plain).help(help).accessibilityLabel(help)
        .onHover { hover = $0 }
    }
}

extension View {
    func well(_ radius: CGFloat = 6) -> some View {
        self.background(Theme.field,in:RoundedRectangle(cornerRadius:radius))
            .overlay(RoundedRectangle(cornerRadius:radius).strokeBorder(Theme.line,lineWidth:1))
    }
    func flatMenu() -> some View {
        self.menuStyle(.button).buttonStyle(.plain).menuIndicator(.hidden).fixedSize()
    }
}

struct BadgeMark: View {
    var body: some View {
        ZStack {
            Circle().fill(Theme.accent).frame(width:7,height:7)
            ForEach(0..<6,id:\.self) { i in
                Circle().fill(Theme.accent.opacity(1-Double(i)*0.085)).frame(width:5.5,height:5.5)
                    .offset(x:7.7).rotationEffect(.degrees(Double(i)*60))
            }
        }.frame(width:22,height:22).accessibilityHidden(true)
    }
}
