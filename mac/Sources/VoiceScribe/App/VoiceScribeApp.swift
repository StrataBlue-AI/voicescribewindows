import AppKit
import SwiftUI

@main
struct VoiceScribeApp: App {
    @NSApplicationDelegateAdaptor(AppDelegate.self) var appDelegate
    @ObservedObject private var appState = AppState.shared
    @Environment(\.openWindow) private var openWindow

    var body: some Scene {
        MenuBarExtra {
            MenuBarView(appState: appState)
        } label: {
            Image(nsImage: menuBarIcon)
        }
        .menuBarExtraStyle(.window)

        Window("Onboarding", id: "onboarding") {
            OnboardingView(appState: appState)
        }
        .windowStyle(.hiddenTitleBar)
        .windowResizability(.contentSize)

        Window("VoiceScribe", id: "settings") {
            SettingsView(appState: appState)
        }
        .windowResizability(.contentSize)
    }

    private var menuBarIcon: NSImage {
        // Check if we need to show onboarding or settings
        if appState.showOnboarding {
            DispatchQueue.main.async {
                self.openWindow(id: "onboarding")
                NSApp.activate(ignoringOtherApps: true)
            }
        } else if !AppState.shared.hasShownSettingsOnLaunch {
            DispatchQueue.main.async {
                AppState.shared.hasShownSettingsOnLaunch = true
                self.openWindow(id: "settings")
                NSApp.activate(ignoringOtherApps: true)
            }
        }

        return MenuBarIcon.image(for: appState.state,
                                 modelReady: appState.transcriptionEngine.isModelLoaded)
    }
}
