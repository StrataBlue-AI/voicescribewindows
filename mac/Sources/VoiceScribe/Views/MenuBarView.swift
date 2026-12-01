import SwiftUI
import AppKit

struct MenuBarView: View {
    @ObservedObject var appState: AppState
    @ObservedObject var transcriptionEngine: TranscriptionEngine
    @Environment(\.openWindow) private var openWindow
    @State private var showCopiedFeedback = false

    init(appState: AppState) {
        self.appState = appState
        self.transcriptionEngine = appState.transcriptionEngine
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            statusSection
            SBRule(tick: false)
            modelSection
            lastTranscriptionSection
            SBRule(tick: false)
            controlsSection
        }
        .padding(16)
        .frame(width: 300)
        .sbWindow()
        .onChange(of: appState.showOnboarding) { showOnboarding in
            if showOnboarding {
                openWindow(id: "onboarding")
            }
        }
    }

    // MARK: Status

    @ViewBuilder
    private var statusSection: some View {
        HStack(spacing: 12) {
            statusMark
            VStack(alignment: .leading, spacing: 2) {
                Text(statusText)
                    .font(SB.heading)
                    .foregroundColor(SB.fg)
                Text(statusDescription)
                    .font(SB.caption)
                    .foregroundColor(SB.fg3)
                    .fixedSize(horizontal: false, vertical: true)
            }
            Spacer(minLength: 0)
            if case .recording = appState.state {
                AudioLevelIndicator(level: appState.audioLevel)
            }
        }
    }

    /// The brand hexagon, coloured by state like the Windows tray icon:
    /// blue ready, red recording, amber transcribing, grey loading.
    @ViewBuilder
    private var statusMark: some View {
        ZStack {
            Hexagon()
                .fill(statusColor.opacity(0.18))
            Hexagon()
                .stroke(statusColor, lineWidth: 1.5)
                .padding(3)
            if transcriptionEngine.isDownloading || transcriptionEngine.isLoading {
                ProgressView().controlSize(.mini)
            } else {
                Image(systemName: statusSymbol)
                    .font(.system(size: 12, weight: .semibold))
                    .foregroundColor(statusColor)
            }
        }
        .frame(width: 30, height: 30)
    }

    private var statusColor: Color {
        if transcriptionEngine.isDownloading || transcriptionEngine.isLoading {
            return SB.fg3
        }
        if appState.needsModelDownload || !transcriptionEngine.isModelLoaded {
            return SB.cyan
        }
        switch appState.state {
        case .idle: return SB.cyan
        case .recording: return SB.danger
        case .processing: return SB.warn
        case .error: return SB.warn
        }
    }

    private var statusSymbol: String {
        if appState.needsModelDownload || !transcriptionEngine.isModelLoaded {
            return "arrow.down"
        }
        switch appState.state {
        case .idle, .recording: return "mic.fill"
        case .processing: return "ellipsis"
        case .error: return "exclamationmark"
        }
    }

    private var statusText: String {
        if transcriptionEngine.isDownloading { return "Downloading" }
        if transcriptionEngine.isLoading { return "Loading model" }
        if appState.needsModelDownload { return "Setup required" }
        if !transcriptionEngine.isModelLoaded { return "No model" }
        switch appState.state {
        case .idle: return "Ready"
        case .recording: return "Listening"
        case .processing: return "Transcribing"
        case .error: return "Something went wrong"
        }
    }

    private var statusDescription: String {
        if transcriptionEngine.isDownloading {
            let model = transcriptionEngine.downloadingModel ?? "model"
            let progress = Int(transcriptionEngine.downloadProgress * 100)
            return "\(modelDisplayName(model)) · \(progress)%"
        }
        if transcriptionEngine.isLoading { return "One moment..." }
        if appState.needsModelDownload { return "Open Settings to download a model" }
        if !transcriptionEngine.isModelLoaded { return "Pick a model in Settings" }
        switch appState.state {
        case .idle: return "Hold \(appState.triggerKey.displayName) to talk"
        case .recording: return "Release \(appState.triggerKey.displayName) to stop"
        case .processing: return "Turning speech into text"
        case .error(let message): return message
        }
    }

    // MARK: Model

    @ViewBuilder
    private var modelSection: some View {
        HStack {
            Eyebrow(text: "Model", color: SB.fg3)
            Spacer()
            if transcriptionEngine.isLoading {
                ProgressView().controlSize(.small)
            } else if downloadedModels.isEmpty {
                Text("None downloaded")
                    .font(SB.caption)
                    .foregroundColor(SB.fg3)
            } else {
                Picker("", selection: Binding(
                    get: { transcriptionEngine.selectedModel },
                    set: { newModel in
                        Task {
                            try? await transcriptionEngine.changeModel(to: newModel)
                            if transcriptionEngine.isModelLoaded {
                                appState.state = .idle
                            }
                        }
                    }
                )) {
                    ForEach(downloadedModels, id: \.self) { model in
                        Text(modelDisplayName(model)).tag(model)
                    }
                }
                .labelsHidden()
                .frame(width: 120)
            }
        }
    }

    private var downloadedModels: [String] {
        transcriptionEngine.modelInfos
            .filter { $0.isDownloaded }
            .map { $0.name }
    }

    private func modelDisplayName(_ model: String) -> String {
        switch model {
        case "tiny": return "Tiny"
        case "base": return "Base"
        case "small": return "Small"
        case "medium": return "Medium"
        case "large-v3": return "Large v3"
        default: return model.capitalized
        }
    }

    // MARK: Last transcription

    @ViewBuilder
    private var lastTranscriptionSection: some View {
        VStack(alignment: .leading, spacing: 6) {
            HStack {
                Eyebrow(text: "Last transcription", color: SB.fg3)
                Spacer()
                if !appState.lastTranscription.isEmpty {
                    Button(action: copyTranscription) {
                        Image(systemName: showCopiedFeedback ? "checkmark" : "doc.on.doc")
                            .font(.system(size: 11))
                    }
                    .buttonStyle(SBIconButtonStyle(color: showCopiedFeedback ? SB.success : SB.fg2))
                    .help("Copy to clipboard")
                }
            }

            SBCard {
                Group {
                    if appState.lastTranscription.isEmpty {
                        Text("Nothing yet. Hold \(appState.triggerKey.displayName) and speak.")
                            .foregroundColor(SB.fg3)
                    } else {
                        Text(appState.lastTranscription)
                            .foregroundColor(SB.fg)
                            .lineLimit(3)
                    }
                }
                .font(SB.body)
                .frame(maxWidth: .infinity, alignment: .leading)
            }
        }
    }

    private func copyTranscription() {
        NSPasteboard.general.clearContents()
        NSPasteboard.general.setString(appState.lastTranscription, forType: .string)

        withAnimation { showCopiedFeedback = true }
        DispatchQueue.main.asyncAfter(deadline: .now() + 1.5) {
            withAnimation { showCopiedFeedback = false }
        }
    }

    // MARK: Controls

    @ViewBuilder
    private var controlsSection: some View {
        HStack {
            HStack(spacing: 6) {
                Image(systemName: "lock.fill").font(.system(size: 9))
                Text("On-device")
            }
            .font(SB.caption)
            .foregroundColor(SB.fg3)

            Spacer()

            Button("Quit") {
                NSApplication.shared.terminate(nil)
            }
            .buttonStyle(.sbSmall)

            Button("Settings") {
                openWindow(id: "settings")
                NSApp.activate(ignoringOtherApps: true)
            }
            .buttonStyle(.sbSmallPrimary)
        }
    }
}

struct AudioLevelIndicator: View {
    let level: Float

    var body: some View {
        GeometryReader { geometry in
            ZStack(alignment: .leading) {
                Capsule().fill(SB.border)
                Capsule()
                    .fill(level > 0.85 ? SB.warn : SB.cyan)
                    .frame(width: geometry.size.width * CGFloat(min(max(level, 0), 1)))
            }
        }
        .frame(width: 40, height: 4)
    }
}
