// StrataBlue look for VoiceScribe on macOS.
//
// Mirrors theme.py in the Windows app: the same colour tokens, Sora for
// titles, Manrope for body text, 8px buttons, 6px fields, pill switches,
// cyan eyebrows and hairline section rules with a short cyan tick.
//
// Fonts: the build copies brand/fonts/*.ttf into Contents/Resources/Fonts and
// SB.registerFonts() loads them for this process. If they're missing (e.g.
// `swift run`), every style falls back to the system font.

import AppKit
import CoreText
import SwiftUI

enum SB {
    // MARK: Colour tokens (same hex values as theme.py)

    static let bg = Color(hex: 0x0E1214)          // dark canvas
    static let surface = Color(hex: 0x161C1E)     // fields, cards
    static let surface2 = Color(hex: 0x1E2529)    // hover, lifted
    static let border = Color(hex: 0x2C3439)      // 1px hairline
    static let borderSoft = Color(hex: 0x21282B)  // dividers, tracks
    static let fg = Color(hex: 0xF6F9FB)          // primary text
    static let fg2 = Color(hex: 0xB1B9BD)         // secondary text
    static let fg3 = Color(hex: 0x798286)         // captions on bg only
    static let fgMute = Color(hex: 0x4F575B)      // disabled
    static let cyan = Color(hex: 0x26B6E0)        // accent, eyebrows, marks
    static let blue = Color(hex: 0x135BB0)        // primary action
    static let blueHover = Color(hex: 0x2668B6)
    static let blueDeep = Color(hex: 0x0E4E99)    // pressed
    static let success = Color(hex: 0x42C070)
    static let warn = Color(hex: 0xE8AB3E)
    static let danger = Color(hex: 0xE6443A)

    // MARK: Fonts

    static func registerFonts() {
        guard let dir = Bundle.main.resourceURL?.appendingPathComponent("Fonts"),
              let files = try? FileManager.default.contentsOfDirectory(at: dir, includingPropertiesForKeys: nil)
        else { return }
        for url in files where ["ttf", "otf"].contains(url.pathExtension.lowercased()) {
            CTFontManagerRegisterFontsForURL(url as CFURL, .process, nil)
        }
    }

    /// A weight from a variable brand font, or the system font if it isn't loaded.
    private static func brand(_ family: String, _ size: CGFloat, wght: Double,
                              fallback: Font.Weight) -> Font {
        let wghtAxis = NSNumber(value: 0x7767_6874)  // 'wght'
        let variation = NSFontDescriptor.AttributeName(rawValue: kCTFontVariationAttribute as String)
        let descriptor = NSFontDescriptor(fontAttributes: [
            .family: family,
            variation: [wghtAxis: NSNumber(value: wght)],
        ])
        if let font = NSFont(descriptor: descriptor, size: size), font.familyName == family {
            return Font(font as CTFont)
        }
        return .system(size: size, weight: fallback)
    }

    // Computed (not `let`) so a view built before registerFonts() ran doesn't
    // cache the system fallback for the rest of the session.
    static var titleLight: Font { brand("Sora", 26, wght: 300, fallback: .light) }
    static var titleStrong: Font { brand("Sora", 26, wght: 700, fallback: .bold) }
    static var heading: Font { brand("Sora", 15, wght: 600, fallback: .semibold) }
    static var body: Font { brand("Manrope", 13, wght: 400, fallback: .regular) }
    static var bodySemi: Font { brand("Manrope", 13, wght: 600, fallback: .semibold) }
    static var caption: Font { brand("Manrope", 11.5, wght: 400, fallback: .regular) }
    static var captionSemi: Font { brand("Manrope", 11.5, wght: 600, fallback: .semibold) }
    static var eyebrow: Font { brand("Manrope", 10.5, wght: 600, fallback: .semibold) }
    static var mono: Font { .system(size: 12, weight: .regular, design: .monospaced) }
}

extension Color {
    init(hex: UInt32, alpha: Double = 1) {
        self.init(.sRGB,
                  red: Double((hex >> 16) & 0xFF) / 255,
                  green: Double((hex >> 8) & 0xFF) / 255,
                  blue: Double(hex & 0xFF) / 255,
                  opacity: alpha)
    }
}

// MARK: - Window chrome

extension View {
    /// Dark StrataBlue canvas for a window's root view.
    func sbWindow() -> some View {
        self
            .font(SB.body)
            .foregroundColor(SB.fg)
            .tint(SB.cyan)
            .background(SB.bg)
            .preferredColorScheme(.dark)
    }
}

// MARK: - Shapes

/// The brand hexagon (pointy top and bottom), matching theme.hexagon().
struct Hexagon: Shape {
    func path(in rect: CGRect) -> Path {
        let r = min(rect.width, rect.height) / 2
        let c = CGPoint(x: rect.midX, y: rect.midY)
        var p = Path()
        for i in 0..<6 {
            // Darwin.* explicitly: WhisperKit adds overloads that make bare cos/sin ambiguous.
            let a = Double(60 * i + 30) * Double.pi / 180
            let pt = CGPoint(x: c.x + r * CGFloat(Darwin.cos(a)), y: c.y + r * CGFloat(Darwin.sin(a)))
            if i == 0 { p.move(to: pt) } else { p.addLine(to: pt) }
        }
        p.closeSubpath()
        return p
    }
}

// MARK: - Text building blocks

struct Eyebrow: View {
    let text: String
    var color: Color = SB.cyan

    var body: some View {
        Text(text.uppercased())
            .font(SB.eyebrow)
            .tracking(1.6)
            .foregroundColor(color)
    }
}

/// "Voice" light + "Scribe" strong, like the wordmark.
struct Wordmark: View {
    var body: some View {
        (Text("Voice").font(SB.titleLight) + Text("Scribe").font(SB.titleStrong))
            .foregroundColor(SB.fg)
    }
}

/// Eyebrow, wordmark and a one-line subtitle: the top of every window.
struct SBHeader: View {
    let eyebrow: String
    let subtitle: String

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            Eyebrow(text: eyebrow)
            Wordmark()
            Text(subtitle)
                .font(SB.body)
                .foregroundColor(SB.fg2)
                .fixedSize(horizontal: false, vertical: true)
        }
    }
}

/// Hairline break with a short cyan tick at its start.
struct SBRule: View {
    var tick = true

    var body: some View {
        HStack(spacing: 0) {
            if tick {
                Rectangle().fill(SB.cyan).frame(width: 20, height: 2)
            }
            Rectangle().fill(SB.borderSoft).frame(height: 1)
        }
    }
}

/// Section heading: rule, then an icon and an eyebrow.
struct SBSection: View {
    let icon: String
    let title: String

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            SBRule()
            HStack(spacing: 8) {
                Image(systemName: icon)
                    .font(.system(size: 11, weight: .medium))
                    .foregroundColor(SB.cyan)
                Eyebrow(text: title)
            }
        }
        .padding(.top, 18)
        .padding(.bottom, 4)
    }
}

struct SBHint: View {
    let text: String

    var body: some View {
        Text(text)
            .font(SB.caption)
            .foregroundColor(SB.fg3)
            .fixedSize(horizontal: false, vertical: true)
    }
}

/// A coloured dot and a label, for statuses like "Granted".
struct StatusTag: View {
    let text: String
    let color: Color

    var body: some View {
        HStack(spacing: 6) {
            Circle().fill(color).frame(width: 7, height: 7)
            Text(text).font(SB.caption).foregroundColor(SB.fg2)
        }
    }
}

/// A key cap, e.g. "fn" or "␣".
struct KeyCap: View {
    let label: String
    var size: CGFloat = 32

    var body: some View {
        Text(label)
            .font(.system(size: size * 0.42, weight: .semibold, design: .rounded))
            .foregroundColor(SB.fg)
            .frame(width: size, height: size)
            .background(RoundedRectangle(cornerRadius: 6, style: .continuous).fill(SB.surface2))
            .overlay(RoundedRectangle(cornerRadius: 6, style: .continuous).stroke(SB.border, lineWidth: 1))
    }
}

/// A rounded surface card.
struct SBCard<Content: View>: View {
    var highlighted = false
    @ViewBuilder let content: Content

    var body: some View {
        content
            .padding(.horizontal, 12)
            .padding(.vertical, 10)
            .background(
                RoundedRectangle(cornerRadius: 8, style: .continuous)
                    .fill(highlighted ? SB.surface2 : SB.surface)
            )
            .overlay(
                RoundedRectangle(cornerRadius: 8, style: .continuous)
                    .stroke(highlighted ? SB.cyan.opacity(0.6) : SB.border, lineWidth: 1)
            )
    }
}

// MARK: - Buttons

/// Primary: brand blue fill. Ghost: hairline outline.
struct SBButtonStyle: ButtonStyle {
    enum Kind { case primary, ghost, danger }
    var kind: Kind = .ghost
    var small = false

    func makeBody(configuration: Configuration) -> some View {
        SBButtonBody(configuration: configuration, kind: kind, small: small)
    }
}

private struct SBButtonBody: View {
    let configuration: ButtonStyleConfiguration
    let kind: SBButtonStyle.Kind
    let small: Bool
    @Environment(\.isEnabled) private var isEnabled
    @State private var hovering = false

    var body: some View {
        configuration.label
            .font(small ? SB.captionSemi : SB.bodySemi)
            .foregroundColor(textColor)
            .padding(.horizontal, small ? 10 : 18)
            .padding(.vertical, small ? 4 : 7)
            .background(RoundedRectangle(cornerRadius: small ? 6 : 8, style: .continuous).fill(fill))
            .overlay(
                RoundedRectangle(cornerRadius: small ? 6 : 8, style: .continuous)
                    .stroke(outline, lineWidth: 1)
            )
            .contentShape(Rectangle())
            .onHover { hovering = $0 }
            .animation(.easeOut(duration: 0.12), value: hovering)
    }

    private var pressed: Bool { configuration.isPressed }

    private var textColor: Color {
        guard isEnabled else { return SB.fgMute }
        switch kind {
        case .primary: return SB.fg
        case .ghost: return SB.fg
        case .danger: return SB.danger
        }
    }

    private var fill: Color {
        guard isEnabled else { return kind == .primary ? SB.surface2 : .clear }
        switch kind {
        case .primary: return pressed ? SB.blueDeep : (hovering ? SB.blueHover : SB.blue)
        case .ghost, .danger: return pressed ? SB.surface2 : (hovering ? SB.surface : .clear)
        }
    }

    private var outline: Color {
        switch kind {
        case .primary: return .clear
        case .ghost: return hovering && isEnabled ? SB.fg3 : SB.border
        case .danger: return hovering && isEnabled ? SB.danger.opacity(0.7) : SB.border
        }
    }
}

extension ButtonStyle where Self == SBButtonStyle {
    static var sbPrimary: SBButtonStyle { SBButtonStyle(kind: .primary) }
    static var sbGhost: SBButtonStyle { SBButtonStyle(kind: .ghost) }
    static var sbSmall: SBButtonStyle { SBButtonStyle(kind: .ghost, small: true) }
    static var sbSmallPrimary: SBButtonStyle { SBButtonStyle(kind: .primary, small: true) }
    static var sbSmallDanger: SBButtonStyle { SBButtonStyle(kind: .danger, small: true) }
}

/// Bare icon button (copy, delete...).
struct SBIconButtonStyle: ButtonStyle {
    var color: Color = SB.fg2

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .foregroundColor(color.opacity(configuration.isPressed ? 0.6 : 1))
            .frame(width: 24, height: 24)
            .contentShape(Rectangle())
    }
}

// MARK: - Switch

/// Pill switch: brand blue when on, hairline track when off (theme.py's Switch).
struct SBSwitchStyle: ToggleStyle {
    func makeBody(configuration: Configuration) -> some View {
        SBSwitchBody(configuration: configuration)
    }
}

private struct SBSwitchBody: View {
    let configuration: ToggleStyleConfiguration
    @State private var hovering = false

    var body: some View {
        let on = configuration.isOn
        HStack(spacing: 12) {
            ZStack(alignment: on ? .trailing : .leading) {
                Capsule()
                    .fill(on ? (hovering ? SB.blueHover : SB.blue) : (hovering ? SB.surface2 : SB.surface))
                    .overlay(Capsule().stroke(on ? Color.clear : SB.border, lineWidth: 1))
                    .frame(width: 36, height: 20)
                Circle()
                    .fill(on ? SB.fg : SB.fg2)
                    .frame(width: 12, height: 12)
                    .padding(.horizontal, 4)
            }
            .animation(.easeOut(duration: 0.15), value: on)
            configuration.label
                .font(SB.body)
                .foregroundColor(SB.fg)
            Spacer(minLength: 0)
        }
        .contentShape(Rectangle())
        .onTapGesture { configuration.isOn.toggle() }
        .onHover { hovering = $0 }
    }
}

extension ToggleStyle where Self == SBSwitchStyle {
    static var sbSwitch: SBSwitchStyle { SBSwitchStyle() }
}

// MARK: - Progress

/// Thin cyan progress bar on a border-coloured track.
struct SBProgressBar: View {
    let fraction: Double

    var body: some View {
        GeometryReader { geo in
            ZStack(alignment: .leading) {
                Capsule().fill(SB.border)
                Capsule()
                    .fill(SB.cyan)
                    .frame(width: max(3, geo.size.width * min(max(fraction, 0), 1)))
            }
        }
        .frame(height: 3)
    }
}
