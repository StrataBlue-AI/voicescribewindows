import SwiftUI
import AppKit
import ServiceManagement
import VoiceScribeCore

struct SettingsView: View {
    @ObservedObject var appState: AppState
    @ObservedObject var transcriptionEngine: TranscriptionEngine
    @State private var showDeleteConfirmation = false
    @State private var modelToDelete: String?
    @State private var launchAtLogin = SMAppService.mainApp.status == .enabled
    @State private var showResetConfirmation = false
    @AppStorage(OverlayPrefs.key) private var showOverlay = true
    @AppStorage(Vocabulary.defaultsKey) private var vocabularyText = ""
    @FocusState private var vocabularyFocused: Bool

    init(appState: AppState) {
        self.appState = appState
        self.transcriptionEngine = appState.transcriptionEngine
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            SBHeader(eyebrow: "Settings",
                     subtitle: "Hold a key, speak, let go. Your words land where you type.")
                .padding(.horizontal, 28)
                .padding(.top, 24)

            ScrollView {
                VStack(alignment: .leading, spacing: 10) {
                    modelSection
                    inputSection
                    vocabularySection
                    behaviorSection
                    permissionsSection
                }
                .padding(.horizontal, 28)
                .padding(.bottom, 8)
            }

            footer
        }
        .frame(width: 500, height: 720)
        .sbWindow()
        .onReceive(NotificationCenter.default.publisher(for: NSApplication.didBecomeActiveNotification)) { _ in
            appState.permissionManager.checkAllPermissions()
        }
        .alert("Delete Model?", isPresented: $showDeleteConfirmation) {
            Button("Cancel", role: .cancel) {}
            Button("Delete", role: .destructive) {
                if let model = modelToDelete {
                    try? transcriptionEngine.deleteModel(model)
                }
            }
        } message: {
            if let model = modelToDelete {
                Text("This will delete the \(model) model and free up disk space.")
            }
        }
        .alert("Reset & Restart Onboarding?", isPresented: $showResetConfirmation) {
            Button("Cancel", role: .cancel) {}
            Button("Reset & Quit", role: .destructive) {
                resetAndRestartOnboarding()
            }
        } message: {
            Text("This will reset app settings and quit. You'll need to re-grant permissions in System Settings before relaunching.")
        }
    }

    // MARK: Transcription

    @ViewBuilder
    private var modelSection: some View {
        SBSection(icon: "globe", title: "Transcription")

        HStack {
            Text("Model")
                .foregroundColor(SB.fg2)
            Spacer()
            if transcriptionEngine.isDownloading {
                Text("Downloading \(transcriptionEngine.downloadingModel ?? "")...")
                    .font(SB.caption)
                    .foregroundColor(SB.fg3)
            } else if transcriptionEngine.isLoading {
                HStack(spacing: 6) {
                    ProgressView().controlSize(.small)
                    Text("Loading model...")
                        .font(SB.caption)
                        .foregroundColor(SB.fg3)
                }
            }
        }

        VStack(spacing: 6) {
            ForEach(transcriptionEngine.modelInfos, id: \.name) { info in
                ModelRowView(
                    info: info,
                    isSelected: transcriptionEngine.selectedModel == info.name,
                    isDownloading: transcriptionEngine.downloadingModel == info.name,
                    isAnyDownloading: transcriptionEngine.isDownloading,
                    downloadProgress: transcriptionEngine.downloadProgress,
                    onSelect: {
                        Task {
                            try? await transcriptionEngine.changeModel(to: info.name)
                        }
                    },
                    onDownload: {
                        Task {
                            try? await transcriptionEngine.downloadModel(info.name)
                        }
                    },
                    onDelete: {
                        modelToDelete = info.name
                        showDeleteConfirmation = true
                    }
                )
            }
        }

        SBHint(text: "Models download once, then run entirely on this Mac.")
    }

    // MARK: Input

    @ViewBuilder
    private var inputSection: some View {
        SBSection(icon: "mic", title: "Input")

        HStack(spacing: 14) {
            KeyCap(label: appState.triggerKey.keyLabel)

            VStack(alignment: .leading, spacing: 2) {
                Text("Hold \(appState.triggerKey.displayName) to talk")
                    .font(SB.bodySemi)
                Text(appState.triggerKey == .spacebar
                     ? "Release to transcribe. Quick taps still type a space."
                     : "Release to transcribe into any app.")
                    .font(SB.caption)
                    .foregroundColor(SB.fg3)
            }

            Spacer()

            Picker("", selection: $appState.triggerKey) {
                ForEach(TriggerKey.allCases, id: \.self) { key in
                    Text(key.displayName).tag(key)
                }
            }
            .labelsHidden()
            .frame(width: 110)
        }
    }

    // MARK: Vocabulary

    @ViewBuilder
    private var vocabularySection: some View {
        SBSection(icon: "book", title: "Vocabulary")

        TextEditor(text: $vocabularyText)
            .font(SB.body)
            .foregroundColor(SB.fg)
            .scrollContentBackground(.hidden)
            .focused($vocabularyFocused)
            .padding(.horizontal, 6)
            .padding(.vertical, 6)
            .frame(height: 92)
            .background(RoundedRectangle(cornerRadius: 6, style: .continuous).fill(SB.surface))
            .overlay(
                RoundedRectangle(cornerRadius: 6, style: .continuous)
                    .stroke(vocabularyFocused ? SB.cyan : SB.border, lineWidth: 1)
            )
            .animation(.easeOut(duration: 0.12), value: vocabularyFocused)

        SBHint(text: "One per line. A name like StrataBlue also fixes \"strata blue\".\nFor other fixes use  heard words => Correct Words")
    }

    // MARK: Behavior

    @ViewBuilder
    private var behaviorSection: some View {
        SBSection(icon: "gearshape", title: "Behavior")

        Toggle("Show the recording overlay", isOn: $showOverlay)
            .toggleStyle(.sbSwitch)

        Toggle("Start VoiceScribe when I log in", isOn: Binding(
            get: { launchAtLogin },
            set: { enable in
                do {
                    if enable {
                        try SMAppService.mainApp.register()
                    } else {
                        try SMAppService.mainApp.unregister()
                    }
                } catch {
                    // Leave the switch where macOS says it is
                }
                launchAtLogin = SMAppService.mainApp.status == .enabled
            }
        ))
        .toggleStyle(.sbSwitch)
    }

    // MARK: Permissions

    @ViewBuilder
    private var permissionsSection: some View {
        SBSection(icon: "lock", title: "Permissions")

        VStack(spacing: 8) {
            PermissionRowView(
                title: "Microphone",
                status: appState.permissionManager.microphoneStatus,
                action: { appState.permissionManager.openSystemPreferences(for: "microphone") }
            )
            PermissionRowView(
                title: "Input Monitoring",
                status: appState.permissionManager.inputMonitoringStatus,
                action: { appState.permissionManager.openSystemPreferences(for: "inputMonitoring") }
            )
            PermissionRowView(
                title: "Accessibility",
                status: appState.permissionManager.accessibilityStatus,
                action: { appState.permissionManager.openSystemPreferences(for: "accessibility") }
            )
            PermissionRowView(
                title: "Files & Folders",
                status: appState.permissionManager.filesAndFoldersStatus,
                action: { appState.permissionManager.openSystemPreferences(for: "filesAndFolders") }
            )
        }

        HStack {
            SBHint(text: "Start over: clears settings and permissions, then quits.")
            Spacer()
            Button("Reset All") {
                showResetConfirmation = true
            }
            .buttonStyle(.sbSmallDanger)
        }
        .padding(.top, 4)
    }

    // MARK: Footer

    @ViewBuilder
    private var footer: some View {
        VStack(spacing: 16) {
            SBRule(tick: false)
            HStack {
                HStack(spacing: 6) {
                    Image(systemName: "lock.fill").font(.system(size: 10))
                    Text("Runs offline. Audio never leaves this Mac.")
                }
                .font(SB.caption)
                .foregroundColor(SB.fg3)

                Spacer()

                Button("Done") {
                    NSApp.keyWindow?.close()
                }
                .buttonStyle(.sbPrimary)
                .keyboardShortcut(.escape, modifiers: [])
            }
        }
        .padding(.horizontal, 28)
        .padding(.top, 8)
        .padding(.bottom, 20)
    }

    private func resetAndRestartOnboarding() {
        let bundleId = Bundle.main.bundleIdentifier ?? "com.voicescribe.stratablue"

        UserDefaults.standard.removeObject(forKey: "hasCompletedOnboarding")
        UserDefaults.standard.removeObject(forKey: "inputMonitoringRequested")
        UserDefaults.standard.removeObject(forKey: "accessibilityRequested")

        let permissions = ["Microphone", "Accessibility", "ListenEvent", "SystemPolicyDocumentsFolder"]
        for permission in permissions {
            let process = Process()
            process.executableURL = URL(fileURLWithPath: "/usr/bin/tccutil")
            process.arguments = ["reset", permission, bundleId]
            try? process.run()
            process.waitUntilExit()
        }

        NSApplication.shared.terminate(nil)
    }
}

struct ModelRowView: View {
    let info: ModelInfo
    let isSelected: Bool
    let isDownloading: Bool
    let isAnyDownloading: Bool
    let downloadProgress: Double
    let onSelect: () -> Void
    let onDownload: () -> Void
    let onDelete: () -> Void

    var body: some View {
        SBCard(highlighted: isSelected) {
            HStack(spacing: 12) {
                VStack(alignment: .leading, spacing: 3) {
                    HStack(spacing: 8) {
                        Text(info.displayName)
                            .font(isSelected ? SB.bodySemi : SB.body)
                            .foregroundColor(SB.fg)
                        if isSelected {
                            Text("IN USE")
                                .font(SB.eyebrow)
                                .tracking(1.2)
                                .foregroundColor(SB.cyan)
                        }
                    }
                    Text("\(info.description) · \(info.isDownloaded ? (info.downloadedSize ?? info.estimatedSize) : info.estimatedSize)")
                        .font(SB.caption)
                        .foregroundColor(SB.fg3)
                }

                Spacer()

                if isDownloading {
                    HStack(spacing: 8) {
                        SBProgressBar(fraction: downloadProgress)
                            .frame(width: 80)
                        Text("\(Int(downloadProgress * 100))%")
                            .font(SB.mono)
                            .foregroundColor(SB.fg2)
                            .frame(width: 38, alignment: .trailing)
                    }
                } else if info.isDownloaded {
                    HStack(spacing: 6) {
                        if !isSelected {
                            Button("Use", action: onSelect)
                                .buttonStyle(.sbSmall)
                        }
                        Button(action: onDelete) {
                            Image(systemName: "trash")
                                .font(.system(size: 11))
                        }
                        .buttonStyle(SBIconButtonStyle(color: SB.fg3))
                        .disabled(isAnyDownloading)
                        .help("Delete this model")
                    }
                } else {
                    Button("Download", action: onDownload)
                        .buttonStyle(.sbSmallPrimary)
                        .disabled(isAnyDownloading)
                }
            }
        }
    }
}

struct PermissionRowView: View {
    let title: String
    let status: PermissionStatus
    let action: () -> Void

    var body: some View {
        HStack {
            Text(title)
                .foregroundColor(SB.fg2)
            Spacer()
            StatusTag(text: status == .granted ? "Granted" : "Not granted",
                      color: status == .granted ? SB.success : SB.warn)
            if status != .granted {
                Button("Fix", action: action)
                    .buttonStyle(.sbSmall)
            }
        }
    }
}
