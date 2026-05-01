import SwiftUI

struct MenuBarView: View {
    @ObservedObject var agentWebSocket: AgentWebSocket
    @ObservedObject var bleMicManager: BLEMicManager

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            HStack(spacing: 8) {
                PebbleLogo(size: 20)
                Text("OMNI")
                    .font(.omniDisplay(16, weight: .bold))
                    .foregroundStyle(Color.night)
            }

            Text("Hold Fn or press wearable button")
                .font(.omniBody(11))
                .foregroundStyle(Color.bark)

            Divider()
                .background(Color.sand)

            HStack(spacing: 6) {
                Circle()
                    .fill(agentWebSocket.isConnected ? Color.sage : Color.berry)
                    .frame(width: 6, height: 6)
                Text(agentWebSocket.isConnected ? "Backend connected" : "Backend offline")
                    .font(.omniBody(11))
                    .foregroundStyle(Color.bark)
            }

            HStack(spacing: 6) {
                Circle()
                    .fill(bleStatusColor)
                    .frame(width: 6, height: 6)
                Text(bleStatusText)
                    .font(.omniBody(11))
                    .foregroundStyle(Color.bark)
            }

            Divider()
                .background(Color.sand)

            SettingsLink {
                Text("Settings...")
                    .font(.omniBody(12))
            }
            .keyboardShortcut(",", modifiers: .command)

            Divider()
                .background(Color.sand)

            Button("Quit OMNI") {
                NSApplication.shared.terminate(nil)
            }
            .font(.omniBody(12))
            .keyboardShortcut("q", modifiers: .command)
        }
        .padding(10)
    }

    private var bleStatusColor: Color {
        switch bleMicManager.state {
        case .connected, .listening, .recording: return .sage
        case .scanning, .connecting:  return .amber
        case .disconnected, .error:   return .berry
        }
    }

    private var bleStatusText: String {
        switch bleMicManager.state {
        case .disconnected:     return "Wearable disconnected"
        case .scanning:         return "Scanning for wearable..."
        case .connecting:       return "Connecting to wearable..."
        case .connected:        return "Wearable connected"
        case .listening:        return "Listening..."
        case .recording:        return "Wearable recording..."
        case .error(let msg):   return "Wearable: \(msg)"
        }
    }

}
