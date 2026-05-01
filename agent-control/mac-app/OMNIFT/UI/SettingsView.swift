import SwiftUI

struct SettingsView: View {
    @EnvironmentObject var settingsManager: SettingsManager
    @EnvironmentObject var authManager: AuthManager

    var body: some View {
        Form {
            if authManager.isAuthenticated {
                Section("Account") {
                    AccountView()
                        .environmentObject(authManager)
                }
            } else {
                Section("Sign In") {
                    SignInView()
                        .environmentObject(authManager)
                }
            }

            Section("Behavior") {
                Toggle("Push-to-talk (Fn key)", isOn: $settingsManager.settings.pushToTalkEnabled)
                    .tint(Color.warmth)
                Toggle("BLE wearable mic", isOn: $settingsManager.settings.bleWearableEnabled)
                    .tint(Color.warmth)
                if !settingsManager.settings.bleTrustedPeripheralID.isEmpty {
                    HStack {
                        Text("Paired wearable")
                            .font(.omniBody(12))
                            .foregroundStyle(Color.bark)
                        Spacer()
                        Button("Forget") {
                            settingsManager.settings.bleTrustedPeripheralID = ""
                        }
                        .font(.omniBody(12))
                        .foregroundStyle(Color.warmth)
                    }
                }
                Toggle("Show overlay", isOn: $settingsManager.settings.overlayEnabled)
                    .tint(Color.warmth)
                Toggle("Voice narration (TTS)", isOn: $settingsManager.settings.ttsEnabled)
                    .tint(Color.warmth)
            }

            Section("Permissions") {
                PermissionButton("Bluetooth", privacyKey: "Privacy_Bluetooth")
                PermissionButton("Input Monitoring", privacyKey: "Privacy_ListenEvent")
                PermissionButton("Microphone", privacyKey: "Privacy_Microphone")
                PermissionButton("Screen Recording", privacyKey: "Privacy_ScreenCapture")
                PermissionButton("Accessibility", privacyKey: "Privacy_Accessibility")
            }
        }
        .formStyle(.grouped)
        .frame(width: 450, height: authManager.isAuthenticated ? 400 : 520)
    }
}

private struct PermissionButton: View {
    let label: String
    let privacyKey: String

    init(_ label: String, privacyKey: String) {
        self.label = label
        self.privacyKey = privacyKey
    }

    var body: some View {
        Button {
            if let url = URL(string: "x-apple.systempreferences:com.apple.preference.security?\(privacyKey)") {
                NSWorkspace.shared.open(url)
            }
        } label: {
            HStack {
                Text("Open \(label) Settings")
                    .font(.omniBody(13))
                Spacer()
                Image(systemName: "arrow.up.right")
                    .font(.system(size: 10))
                    .foregroundStyle(Color.stone)
            }
        }
        .foregroundStyle(Color.earth)
    }
}
