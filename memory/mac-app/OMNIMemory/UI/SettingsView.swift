import SwiftUI

struct SettingsView: View {
    var body: some View {
        TabView {
            GeneralSettingsView()
                .tabItem {
                    Label("General", systemImage: "gear")
                }

            InputSettingsView()
                .tabItem {
                    Label("Input", systemImage: "square.and.pencil")
                }

            AmbientSettingsView()
                .tabItem {
                    Label("Ambient", systemImage: "eye")
                }

            ClaudeCodeSettingsView()
                .tabItem {
                    Label("Claude Code", systemImage: "terminal")
                }
        }
        .frame(width: 480, height: 420)
    }
}

// MARK: - Claude Code Settings

private struct ClaudeCodeSettingsView: View {
    @StateObject private var setup = OMNIClaudeCodeSetup()
    @AppStorage("claudeCodeEnabled") private var claudeCodeEnabled = false

    var body: some View {
        Form {
            Section("MCP Integration") {
                Toggle("Connect to Claude Code", isOn: $claudeCodeEnabled)
                    .onChange(of: claudeCodeEnabled) { enabled in
                        if enabled {
                            setup.setup()
                        }
                    }

                Text("Exposes your OMNI wiki as MCP tools so Claude Code can search, save, and recall your knowledge automatically.")
                    .font(.caption)
                    .foregroundStyle(.secondary)
            }

            Section("Status") {
                HStack {
                    statusLabel
                    Spacer()
                    if setup.status == .connected {
                        Image(systemName: "checkmark.circle.fill")
                            .foregroundStyle(.green)
                    }
                }

                if setup.status != .connected && claudeCodeEnabled {
                    Button("Reconnect") {
                        setup.setup()
                    }
                }
            }

            Section("Tools") {
                toolRow(name: "omni_search", description: "Search wiki for context")
                toolRow(name: "omni_save", description: "Save decisions & insights")
                toolRow(name: "omni_recall", description: "Read full wiki pages")
                toolRow(name: "omni_capture", description: "Capture working context")
            }
        }
        .padding()
        .onAppear {
            setup.refreshStatus()
        }
    }

    @ViewBuilder
    private var statusLabel: some View {
        switch setup.status {
        case .unknown:
            Label("Not connected", systemImage: "circle")
                .foregroundStyle(.secondary)
        case .notInstalled:
            Label("Claude Code not found", systemImage: "xmark.circle")
                .foregroundStyle(.orange)
        case .connected:
            Label("Connected", systemImage: "checkmark.circle.fill")
                .foregroundStyle(.green)
        case .failed(let message):
            Label("Failed: \(message)", systemImage: "exclamationmark.triangle")
                .foregroundStyle(.red)
        }
    }

    private func toolRow(name: String, description: String) -> some View {
        HStack {
            Text(name)
                .font(.system(.body, design: .monospaced))
            Spacer()
            Text(description)
                .font(.caption)
                .foregroundStyle(.secondary)
        }
    }
}

// MARK: - General Settings

private struct GeneralSettingsView: View {
    @AppStorage("backendURL") private var backendURL = "http://127.0.0.1:8100"
    @State private var connectionStatus: ConnectionState = .unknown

    enum ConnectionState {
        case unknown, checking, connected, failed
    }

    var body: some View {
        Form {
            Section("Backend") {
                HStack {
                    TextField("Backend URL", text: $backendURL)
                        .textFieldStyle(.roundedBorder)

                    connectionStatusView
                }

                HStack(spacing: 8) {
                    Button("Test Connection") {
                        testConnection()
                    }
                    .disabled(connectionStatus == .checking)

                    if connectionStatus == .connected {
                        Label("Connected", systemImage: "checkmark.circle.fill")
                            .font(.caption)
                            .foregroundStyle(.green)
                    } else if connectionStatus == .failed {
                        Label("Failed", systemImage: "xmark.circle.fill")
                            .font(.caption)
                            .foregroundStyle(.red)
                    }
                }
            }

            Section("Links") {
                Button("Open Graph Dashboard") {
                    if let url = URL(string: "\(backendURL)/dashboard/"),
                       url.scheme == "http" || url.scheme == "https" {
                        NSWorkspace.shared.open(url)
                    }
                }
                Button("Open API Docs") {
                    if let url = URL(string: "\(backendURL)/docs"),
                       url.scheme == "http" || url.scheme == "https" {
                        NSWorkspace.shared.open(url)
                    }
                }
            }
        }
        .padding()
        .onAppear { testConnection() }
    }

    @ViewBuilder
    private var connectionStatusView: some View {
        switch connectionStatus {
        case .unknown:
            Circle().fill(.gray).frame(width: 8, height: 8)
        case .checking:
            ProgressView().controlSize(.mini)
        case .connected:
            Circle().fill(.green).frame(width: 8, height: 8)
        case .failed:
            Circle().fill(.red).frame(width: 8, height: 8)
        }
    }

    private func testConnection() {
        connectionStatus = .checking
        guard let url = URL(string: "\(backendURL)/wiki/stats") else {
            connectionStatus = .failed
            return
        }
        Task {
            do {
                let (_, response) = try await URLSession.shared.data(from: url)
                if let http = response as? HTTPURLResponse, http.statusCode == 200 {
                    connectionStatus = .connected
                } else {
                    connectionStatus = .failed
                }
            } catch {
                connectionStatus = .failed
            }
        }
    }
}

// MARK: - Input Settings

private struct InputSettingsView: View {
    @AppStorage("voiceCaptureEnabled") private var voiceEnabled = true
    @AppStorage("clipboardCaptureEnabled") private var clipboardEnabled = false

    var body: some View {
        Form {
            Section("Input Channels") {
                Toggle("Voice capture (Fn key)", isOn: $voiceEnabled)
                Text("Hold Fn to record a voice memo. Transcribed via Whisper and stored as memory.")
                    .font(.caption)
                    .foregroundStyle(.secondary)

                Divider()

                Toggle("Clipboard monitoring", isOn: $clipboardEnabled)
                Text("Automatically captures text you copy to the clipboard.")
                    .font(.caption)
                    .foregroundStyle(.secondary)
            }

            Section("Shortcuts") {
                HStack {
                    Text("Remember This (screen capture)")
                    Spacer()
                    Text("Cmd+Shift+S")
                        .font(.caption)
                        .foregroundStyle(.secondary)
                        .padding(.horizontal, 6)
                        .padding(.vertical, 2)
                        .background(RoundedRectangle(cornerRadius: 4).fill(.quaternary))
                }
                HStack {
                    Text("Open pill input")
                    Spacer()
                    Text("Click pill")
                        .font(.caption)
                        .foregroundStyle(.secondary)
                        .padding(.horizontal, 6)
                        .padding(.vertical, 2)
                        .background(RoundedRectangle(cornerRadius: 4).fill(.quaternary))
                }
            }
        }
        .padding()
    }
}

// MARK: - Ambient Settings

private struct AmbientSettingsView: View {
    @AppStorage("ambient.screenCapture") private var screenCaptureEnabled = false
    @AppStorage("ambient.screenCaptureInterval") private var captureInterval: Double = 300
    @AppStorage("ambient.location") private var locationEnabled = false
    @AppStorage("ambient.appUsage") private var appUsageEnabled = false

    var body: some View {
        Form {
            Section {
                VStack(alignment: .leading, spacing: 4) {
                    Text("Ambient Intelligence")
                        .font(.headline)
                    Text("Passive collectors run in the background. Each requires system permission the first time you enable it.")
                        .font(.caption)
                        .foregroundStyle(.secondary)
                }
            }

            Section("Screen Capture") {
                Toggle("Enable screen capture", isOn: $screenCaptureEnabled)
                if screenCaptureEnabled {
                    HStack {
                        Text("Capture every")
                        Picker("", selection: $captureInterval) {
                            Text("1 min").tag(60.0)
                            Text("2 min").tag(120.0)
                            Text("5 min").tag(300.0)
                            Text("10 min").tag(600.0)
                            Text("15 min").tag(900.0)
                        }
                        .labelsHidden()
                        .frame(width: 80)
                    }
                    Text("Takes periodic screenshots, extracts text via OCR, and stores as memories.")
                        .font(.caption)
                        .foregroundStyle(.secondary)
                    permissionNote("Screen Recording permission required — grant in System Settings > Privacy & Security > Screen Recording.")
                }
            }

            Section("Location") {
                Toggle("Enable location tracking", isOn: $locationEnabled)
                if locationEnabled {
                    Text("Tracks where you are and enriches episodic memories with location context.")
                        .font(.caption)
                        .foregroundStyle(.secondary)
                    permissionNote("Location permission required — grant in System Settings > Privacy & Security > Location Services.")
                }
            }

            Section("App Usage") {
                Toggle("Enable app usage tracking", isOn: $appUsageEnabled)
                if appUsageEnabled {
                    Text("Tracks which apps you use and for how long. Detects work patterns over time.")
                        .font(.caption)
                        .foregroundStyle(.secondary)
                }
            }
        }
        .padding()
    }

    private func permissionNote(_ text: String) -> some View {
        HStack(alignment: .top, spacing: 4) {
            Image(systemName: "lock.shield")
                .font(.caption)
                .foregroundStyle(.orange)
            Text(text)
                .font(.caption)
                .foregroundStyle(.orange)
        }
    }
}
