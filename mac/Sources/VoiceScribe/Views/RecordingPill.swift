// The floating status pill at the bottom of the screen, ported from the
// Windows app's _Pill (ui.py): a live waveform while you talk, a spinner
// while transcribing, and a progress bar while a model downloads.
//
// It lives in a borderless, non-activating panel so it never takes focus
// from the app you're dictating into, and ignores the mouse entirely.

import AppKit
import Combine
import SwiftUI
import VoiceScribeCore

enum OverlayPrefs {
    /// UserDefaults key for Settings > "Show the recording overlay".
    static let key = "showOverlay"

    static var enabled: Bool {
        UserDefaults.standard.object(forKey: key) as? Bool ?? true
    }
}

@MainActor
final class PillModel: ObservableObject {
    enum Mode: Equatable {
        case recording
        case transcribing
        case progress(String)
    }

    static let bars = 14

    @Published var mode: Mode = .recording
    @Published var levels = [CGFloat](repeating: 0, count: PillModel.bars)
    @Published var fraction: Double = 0
    @Published var isVisible = false
    var modeSince = Date()

    func setMode(_ newMode: Mode) {
        guard newMode != mode else { return }
        mode = newMode
        modeSince = Date()
        if newMode == .recording {
            levels = [CGFloat](repeating: 0, count: Self.bars)
        }
    }

    func push(level: Float) {
        levels.removeFirst()
        levels.append(CGFloat(min(max(level, 0), 1)))
    }
}

@MainActor
final class RecordingPillController {
    static let shared = RecordingPillController()

    static let size = CGSize(width: 260, height: 48)
    private static let bottomGap: CGFloat = 28

    private let model = PillModel()
    private var panel: NSPanel?
    private var cancellables = Set<AnyCancellable>()

    func start(appState: AppState) {
        guard cancellables.isEmpty else { return }
        let engine = appState.transcriptionEngine

        Publishers.CombineLatest3(appState.$state, engine.$isDownloading, engine.$downloadProgress)
            .receive(on: RunLoop.main)
            .sink { [weak self] state, downloading, progress in
                self?.update(state: state, downloading: downloading, progress: progress)
            }
            .store(in: &cancellables)

        appState.$audioLevel
            .receive(on: RunLoop.main)
            .sink { [weak self] level in
                guard let self, self.model.isVisible, self.model.mode == .recording else { return }
                self.model.push(level: level)
            }
            .store(in: &cancellables)
    }

    private func update(state: RecordingState, downloading: Bool, progress: Double) {
        if downloading {
            // Shown even with the overlay off: a first-run download must be visible.
            model.setMode(.progress("Downloading speech model · \(Int(progress * 100))%"))
            model.fraction = progress
            show()
        } else if state.isRecording && OverlayPrefs.enabled {
            model.setMode(.recording)
            show()
        } else if state.isProcessing && OverlayPrefs.enabled {
            model.setMode(.transcribing)
            show()
        } else {
            hide()
        }
    }

    // MARK: Window

    private func makePanel() -> NSPanel {
        let panel = NSPanel(
            contentRect: NSRect(origin: .zero, size: Self.size),
            styleMask: [.borderless, .nonactivatingPanel],
            backing: .buffered,
            defer: false
        )
        panel.isOpaque = false
        panel.backgroundColor = .clear
        panel.hasShadow = true
        panel.level = .statusBar
        panel.ignoresMouseEvents = true
        panel.hidesOnDeactivate = false
        panel.isReleasedWhenClosed = false
        panel.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .stationary, .ignoresCycle]
        panel.contentView = NSHostingView(rootView: PillView(model: model))
        return panel
    }

    private func position(_ panel: NSPanel) {
        guard let screen = NSScreen.main ?? NSScreen.screens.first else { return }
        let area = screen.visibleFrame
        panel.setFrameOrigin(NSPoint(x: area.midX - Self.size.width / 2,
                                     y: area.minY + Self.bottomGap))
    }

    private func show() {
        let panel = self.panel ?? makePanel()
        self.panel = panel
        guard !model.isVisible else { return }
        model.isVisible = true
        position(panel)
        panel.alphaValue = 0
        panel.orderFrontRegardless()
        NSAnimationContext.runAnimationGroup { context in
            context.duration = 0.18
            context.timingFunction = CAMediaTimingFunction(name: .easeOut)
            panel.animator().alphaValue = 1
        }
    }

    private func hide() {
        guard let panel, model.isVisible else { return }
        model.isVisible = false
        NSAnimationContext.runAnimationGroup({ context in
            context.duration = 0.14
            panel.animator().alphaValue = 0
        }, completionHandler: { [weak self] in
            Task { @MainActor in
                // Shown again while fading out: leave it up.
                guard let self, !self.model.isVisible else { return }
                panel.orderOut(nil)
            }
        })
    }
}

// MARK: - View

private func easeOut(_ x: Double) -> Double {
    1 - Darwin.pow(1 - min(max(x, 0), 1), 4)  // ease-out-quart, as on Windows
}

struct PillView: View {
    @ObservedObject var model: PillModel

    var body: some View {
        TimelineView(.animation(minimumInterval: 1.0 / 60, paused: !model.isVisible)) { context in
            let t = context.date.timeIntervalSince(model.modeSince)
            HStack(spacing: 12) {
                mark(t: t)
                    .frame(width: 22, height: 22)
                content(t: t)
            }
            .padding(.leading, 13)
            .padding(.trailing, 20)
        }
        .frame(width: RecordingPillController.size.width, height: RecordingPillController.size.height)
        .background(Capsule().fill(SB.surface))
        .overlay(Capsule().stroke(SB.border, lineWidth: 1))
        .preferredColorScheme(.dark)
    }

    @ViewBuilder
    private func mark(t: Double) -> some View {
        switch model.mode {
        case .recording:
            // Solid red hexagon with a ring pulsing out of it
            let phase = t.truncatingRemainder(dividingBy: 1.4) / 1.4
            ZStack {
                Hexagon()
                    .fill(SB.danger.opacity(0.35 * (1 - phase)))
                    .frame(width: 12 + 18 * easeOut(phase), height: 12 + 18 * easeOut(phase))
                Hexagon()
                    .fill(SB.danger)
                    .frame(width: 12, height: 12)
            }
        case .transcribing:
            Hexagon()
                .stroke(SB.cyan, lineWidth: 1.8)
                .frame(width: 14, height: 14)
                .rotationEffect(.degrees(t * 120))
        case .progress:
            Hexagon()
                .stroke(SB.cyan, lineWidth: 1.8)
                .frame(width: 12, height: 12)
                .rotationEffect(.degrees(t * 60))
        }
    }

    @ViewBuilder
    private func content(t: Double) -> some View {
        switch model.mode {
        case .recording:
            HStack(spacing: 8) {
                Text("Listening")
                    .font(SB.bodySemi)
                    .foregroundColor(SB.fg)
                Text(String(format: "%d:%02d", Int(t) / 60, Int(t) % 60))
                    .font(SB.mono)
                    .foregroundColor(SB.fg3)
                Spacer(minLength: 0)
                waveform
            }
        case .transcribing:
            HStack {
                Text("Transcribing")
                    .font(SB.bodySemi)
                    .foregroundColor(SB.fg)
                Spacer(minLength: 0)
                HStack(spacing: 5.8) {
                    ForEach(0..<3, id: \.self) { i in
                        let wave = t * 2 * .pi * 1.1 - Double(i) * 0.7
                        Circle()
                            .fill(SB.cyan.opacity(0.45 + 0.55 * (Darwin.sin(wave) + 1) / 2))
                            .frame(width: 5.2, height: 5.2)
                            .offset(y: CGFloat(-Darwin.sin(wave) * 3.5))
                    }
                }
            }
        case .progress(let text):
            VStack(alignment: .leading, spacing: 6) {
                Text(text)
                    .font(SB.caption)
                    .foregroundColor(SB.fg)
                    .lineLimit(1)
                SBProgressBar(fraction: model.fraction)
            }
        }
    }

    /// Scrolling waveform: newest bar on the right, older bars fade out.
    private var waveform: some View {
        HStack(spacing: 2.5) {
            ForEach(Array(model.levels.enumerated()), id: \.offset) { i, level in
                Capsule()
                    .fill(SB.cyan.opacity(0.3 + 0.7 * Double(i) / Double(PillModel.bars - 1)))
                    .frame(width: 3, height: max(3, CGFloat(Darwin.pow(Double(level), 0.7)) * 28))
            }
        }
        .frame(height: 28)
    }
}
