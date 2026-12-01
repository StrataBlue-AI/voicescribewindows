import SwiftUI
import ServiceManagement
import VoiceScribeCore

struct OnboardingView: View {
    @ObservedObject var appState: AppState
    @ObservedObject var transcriptionEngine: TranscriptionEngine
    @ObservedObject var permissionManager: PermissionManager
    @Environment(\.dismiss) private var dismiss
    @State private var currentStep = 0
    @State private var hasStartedTinyDownload = false
    @State private var launchAtLogin = SMAppService.mainApp.status == .enabled

    init(appState: AppState) {
        self.appState = appState
        self.transcriptionEngine = appState.transcriptionEngine
        self.permissionManager = appState.permissionManager
    }

    private let permissionSteps = [
        OnboardingStep(
            icon: "folder",
            title: "Files & Folders",
            description: "Required to download and store Whisper speech recognition models locally on your Mac. Allow access when prompted.",
            permissionKey: "storage"
        ),
        OnboardingStep(
            icon: "mic",
            title: "Microphone Access",
            description: "Required to capture your voice for transcription. Audio is processed entirely on-device and never sent anywhere.",
            permissionKey: "microphone"
        ),
        OnboardingStep(
            icon: "accessibility",
            title: "Accessibility",
            description: "Required to automatically type the transcribed text into whatever app you're using. Without this, text cannot be inserted.",
            permissionKey: "accessibility"
        ),
        OnboardingStep(
            icon: "power",
            title: "Launch at Login",
            description: "Start VoiceScribe automatically when you log in. You can change this anytime in Settings.",
            permissionKey: "launchAtLogin"
        ),
        OnboardingStep(
            icon: "keyboard",
            title: "Input Monitoring",
            description: "Required to detect when you press and release the trigger key to start/stop recording. Click + in System Settings, select VoiceScribe from Applications, and toggle it on. This will restart the app.",
            permissionKey: "inputMonitoring"
        )
    ]

    private let totalSteps = 6 // 1 welcome + 5 permissions (including launch at login)

    var body: some View {
        VStack(alignment: .leading, spacing: 20) {
            headerSection

            SBRule()

            if currentStep == 0 {
                welcomeContent
            } else {
                permissionStepContent
            }

            Spacer(minLength: 0)

            navigationButtons
        }
        .padding(28)
        .frame(width: 480, height: 600)
        .sbWindow()
        .onAppear {
            permissionManager.checkAllPermissions()
            startTinyDownloadIfNeeded()
        }
    }

    private func startTinyDownloadIfNeeded() {
        guard !hasStartedTinyDownload else { return }
        let model = TranscriptionEngine.defaultModel
        guard !appState.transcriptionEngine.isModelDownloaded(model) else { return }

        hasStartedTinyDownload = true
        Task {
            try? await appState.transcriptionEngine.downloadModel(model)
        }
    }

    // MARK: Header

    @ViewBuilder
    private var headerSection: some View {
        HStack(alignment: .top) {
            SBHeader(
                eyebrow: currentStep == 0 ? "Welcome" : "Setup \(currentStep) of \(totalSteps - 1)",
                subtitle: currentStep == 0
                    ? "Private, on-device dictation for your Mac."
                    : "A few permissions so VoiceScribe can hear you and type for you."
            )
            Spacer()
            ZStack {
                Hexagon().fill(SB.cyan.opacity(0.15))
                Hexagon().stroke(SB.cyan, lineWidth: 1.5).padding(4)
                Image(systemName: "waveform")
                    .font(.system(size: 16, weight: .semibold))
                    .foregroundColor(SB.cyan)
            }
            .frame(width: 44, height: 44)
        }
    }

    // MARK: Welcome

    @ViewBuilder
    private var welcomeContent: some View {
        VStack(alignment: .leading, spacing: 18) {
            SBCard {
                HStack(spacing: 16) {
                    KeyCap(label: appState.triggerKey.keyLabel, size: 44)
                    VStack(alignment: .leading, spacing: 2) {
                        Text("Hold \(appState.triggerKey.displayName) to talk")
                            .font(SB.heading)
                        Text("Let go and your words are typed into any app.")
                            .font(SB.caption)
                            .foregroundColor(SB.fg3)
                    }
                    Spacer(minLength: 0)
                }
            }

            Text("Speech recognition runs entirely on this Mac. Nothing you say is sent anywhere.")
                .foregroundColor(SB.fg2)
                .fixedSize(horizontal: false, vertical: true)

            VStack(alignment: .leading, spacing: 10) {
                Eyebrow(text: "Setup steps", color: SB.fg3)
                stepsOverviewRow(number: 1, text: "Files & Folders", icon: "folder")
                stepsOverviewRow(number: 2, text: "Microphone", icon: "mic")
                stepsOverviewRow(number: 3, text: "Accessibility", icon: "accessibility")
                stepsOverviewRow(number: 4, text: "Launch at Login", icon: "power")
                stepsOverviewRow(number: 5, text: "Input Monitoring", icon: "keyboard")
            }
        }
    }

    @ViewBuilder
    private func stepsOverviewRow(number: Int, text: String, icon: String) -> some View {
        HStack(spacing: 10) {
            Text("\(number)")
                .font(SB.mono)
                .foregroundColor(SB.fg3)
                .frame(width: 14, alignment: .trailing)
            Image(systemName: icon)
                .font(.system(size: 12))
                .foregroundColor(SB.cyan)
                .frame(width: 18)
            Text(text)
                .foregroundColor(SB.fg)
        }
    }

    // MARK: Permission steps

    @ViewBuilder
    private var permissionStepContent: some View {
        let step = permissionSteps[currentStep - 1]
        let status = permissionStatus(for: step.permissionKey)

        VStack(alignment: .leading, spacing: 16) {
            stepIndicator

            HStack(spacing: 14) {
                ZStack {
                    Hexagon().fill(SB.surface2)
                    Hexagon().stroke(SB.border, lineWidth: 1)
                    Image(systemName: step.icon)
                        .font(.system(size: 18))
                        .foregroundColor(SB.cyan)
                }
                .frame(width: 48, height: 48)

                Text(step.title)
                    .font(SB.heading)
            }

            Text(step.description)
                .foregroundColor(SB.fg2)
                .fixedSize(horizontal: false, vertical: true)

            if step.permissionKey == "storage" {
                // No button needed - just use bottom Next button
            } else if step.permissionKey == "launchAtLogin" {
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
                            // Failed to change state
                        }
                        launchAtLogin = SMAppService.mainApp.status == .enabled
                    }
                ))
                .toggleStyle(.sbSwitch)
            } else if step.permissionKey == "inputMonitoring" {
                if status == .granted {
                    statusView(for: status)
                } else {
                    VStack(alignment: .leading, spacing: 10) {
                        Button(action: {
                            // Mark onboarding as completed before opening System Settings
                            // since Input Monitoring will restart the app
                            UserDefaults.standard.set(true, forKey: "hasCompletedOnboarding")
                            UserDefaults.standard.set(true, forKey: "inputMonitoringRequested")
                            appState.transcriptionEngine.selectedModel = TranscriptionEngine.defaultModel
                            permissionManager.openSystemPreferences(for: "inputMonitoring")
                        }) {
                            Label("Open System Settings", systemImage: "gearshape")
                        }
                        .buttonStyle(.sbPrimary)

                        SBHint(text: "After adding VoiceScribe, the app restarts automatically.")
                    }
                }
            } else {
                statusView(for: status)

                if status != .granted {
                    Button(action: { grantPermission(for: step.permissionKey) }) {
                        Label("Grant Permission", systemImage: "lock.open")
                    }
                    .buttonStyle(.sbPrimary)
                }
            }
        }
    }

    @ViewBuilder
    private var stepIndicator: some View {
        HStack(spacing: 6) {
            ForEach(1..<totalSteps, id: \.self) { index in
                Capsule()
                    .fill(index == currentStep ? SB.cyan : (index < currentStep ? SB.cyan.opacity(0.4) : SB.border))
                    .frame(width: index == currentStep ? 20 : 8, height: 4)
            }
        }
        .animation(.easeOut(duration: 0.2), value: currentStep)
    }

    @ViewBuilder
    private func statusView(for status: PermissionStatus) -> some View {
        switch status {
        case .granted:
            StatusTag(text: "Permission granted", color: SB.success)
        case .requested:
            StatusTag(text: "Permission requested", color: SB.cyan)
        case .denied, .notDetermined:
            StatusTag(text: "Permission required", color: SB.warn)
        }
    }

    @ViewBuilder
    private var navigationButtons: some View {
        HStack {
            if currentStep > 0 {
                Button("Back") {
                    withAnimation {
                        currentStep -= 1
                    }
                }
                .buttonStyle(.sbGhost)
            }

            Spacer()

            // Don't show Next on Input Monitoring (last step) - user clicks "Open System Settings" instead
            let isInputMonitoring = currentStep > 0 && permissionSteps[currentStep - 1].permissionKey == "inputMonitoring"

            if !isInputMonitoring {
                Button(currentStep == 0 ? "Get Started" : "Next") {
                    withAnimation {
                        currentStep += 1
                    }
                    permissionManager.checkAllPermissions()
                }
                .buttonStyle(.sbPrimary)
            }
        }
    }

    private func relaunchApp() {
        let url = URL(fileURLWithPath: Bundle.main.resourcePath!)
        let path = url.deletingLastPathComponent().deletingLastPathComponent().absoluteString
        let task = Process()
        task.launchPath = "/usr/bin/open"
        task.arguments = [path]
        task.launch()
        NSApplication.shared.terminate(nil)
    }

    private func permissionStatus(for key: String) -> PermissionStatus {
        switch key {
        case "microphone":
            return permissionManager.microphoneStatus
        case "inputMonitoring":
            return permissionManager.inputMonitoringStatus
        case "accessibility":
            return permissionManager.accessibilityStatus
        default:
            return .notDetermined
        }
    }

    private func grantPermission(for key: String) {
        switch key {
        case "microphone":
            permissionManager.requestMicrophonePermission()
            DispatchQueue.main.asyncAfter(deadline: .now() + 1.0) {
                permissionManager.checkAllPermissions()
            }
        case "accessibility":
            permissionManager.requestAccessibilityPermission()
            DispatchQueue.main.asyncAfter(deadline: .now() + 1.0) {
                withAnimation {
                    currentStep += 1
                }
            }
        default:
            break
        }
    }
}

private struct OnboardingStep {
    let icon: String
    let title: String
    let description: String
    let permissionKey: String
}
