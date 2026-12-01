// The menu bar icon: the brand mark (three sound bars and a text cursor),
// drawn from the same geometry as brand/tools/build_kit.py's MARK_BARS.
//
// Idle it's a template image, so macOS tints it for light and dark menu bars.
// Like the Windows tray icon it changes colour with state: red while
// recording, amber while transcribing, and dimmed when no model is ready.

import AppKit
import VoiceScribeCore

enum MenuBarIcon {
    /// x, y, width, height, corner radius in the 632 x 560 mark
    private static let bars: [(CGFloat, CGFloat, CGFloat, CGFloat, CGFloat)] = [
        (0, 170, 84, 220, 42), (144, 60, 84, 440, 42), (288, 130, 84, 300, 42),
        (490, 32, 84, 496, 0), (432, 0, 200, 64, 32), (432, 496, 200, 64, 32),
    ]
    private static let markSize = CGSize(width: 632, height: 560)
    private static let canvas = NSSize(width: 18, height: 16)

    private static let recording = NSColor(srgbRed: 0xE6 / 255.0, green: 0x44 / 255.0, blue: 0x3A / 255.0, alpha: 1)
    private static let transcribing = NSColor(srgbRed: 0xE8 / 255.0, green: 0xAB / 255.0, blue: 0x3E / 255.0, alpha: 1)

    static func image(for state: RecordingState, modelReady: Bool) -> NSImage {
        let tint: NSColor?
        var alpha: CGFloat = 1
        switch state {
        case .recording: tint = recording
        case .processing: tint = transcribing
        case .error: tint = nil; alpha = 0.45
        case .idle: tint = nil; alpha = modelReady ? 1 : 0.45
        }

        let image = NSImage(size: canvas, flipped: true) { _ in
            let scale = 14 / markSize.height
            let origin = CGPoint(x: (canvas.width - markSize.width * scale) / 2,
                                 y: (canvas.height - markSize.height * scale) / 2)
            (tint ?? .black).withAlphaComponent(alpha).setFill()
            for (x, y, w, h, r) in bars {
                let rect = NSRect(x: origin.x + x * scale, y: origin.y + y * scale,
                                  width: w * scale, height: h * scale)
                NSBezierPath(roundedRect: rect, xRadius: r * scale, yRadius: r * scale).fill()
            }
            return true
        }
        image.isTemplate = (tint == nil)
        image.accessibilityDescription = "VoiceScribe"
        return image
    }
}
