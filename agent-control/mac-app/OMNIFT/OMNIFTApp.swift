import SwiftUI

@main
struct OMNIFTApp: App {
    @NSApplicationDelegateAdaptor(AppDelegate.self) var appDelegate

    var body: some Scene {
        MenuBarExtra {
            MenuBarView(
                agentWebSocket: appDelegate.agentWebSocket,
                bleMicManager: appDelegate.bleMicManager
            )
                .environmentObject(appDelegate.settingsManager)
        } label: {
            MenuBarLabel(
                isActive: appDelegate.hotkeyManager.isFnPressed || appDelegate.bleMicManager.state == .recording
            )
        }
        .menuBarExtraStyle(.window)

        Settings {
            SettingsView()
                .environmentObject(appDelegate.settingsManager)
                .environmentObject(appDelegate.authManager)
        }
    }
}

/// Menu bar icon: pebble logo when idle, mic when actively recording.
private struct MenuBarLabel: View {
    let isActive: Bool

    var body: some View {
        if isActive {
            Image(systemName: "mic.fill")
                .symbolRenderingMode(.hierarchical)
        } else {
            Image(nsImage: PebbleLogo.menuBarImage)
        }
    }
}
