import SwiftUI

@main
struct OMNIMemoryApp: App {
    @NSApplicationDelegateAdaptor(AppDelegate.self) var appDelegate

    var body: some Scene {
        MenuBarExtra {
            MenuBarView()
                .environmentObject(appDelegate.memoryAgent)
        } label: {
            MenuBarLabel(isCapturing: appDelegate.isCapturing)
        }
        .menuBarExtraStyle(.window)

        Settings {
            SettingsView()
        }
    }
}

private struct MenuBarLabel: View {
    let isCapturing: Bool

    var body: some View {
        if isCapturing {
            Image(systemName: "brain.head.profile.fill")
                .symbolRenderingMode(.hierarchical)
        } else {
            Image(systemName: "brain.head.profile")
        }
    }
}
