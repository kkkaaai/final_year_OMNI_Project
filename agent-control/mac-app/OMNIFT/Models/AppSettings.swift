import Foundation

struct AppSettings: Codable, Sendable {
    var pushToTalkEnabled: Bool
    var overlayEnabled: Bool
    var bleWearableEnabled: Bool
    /// OS-assigned peripheral UUID from first trusted connection. Empty = trust-on-first-connect.
    var bleTrustedPeripheralID: String
    var ttsEnabled: Bool

    static let `default` = AppSettings(
        pushToTalkEnabled: true,
        overlayEnabled: true,
        bleWearableEnabled: true,
        bleTrustedPeripheralID: "",
        ttsEnabled: false
    )

    init(pushToTalkEnabled: Bool = true, overlayEnabled: Bool = true, bleWearableEnabled: Bool = true, bleTrustedPeripheralID: String = "", ttsEnabled: Bool = false) {
        self.pushToTalkEnabled = pushToTalkEnabled
        self.overlayEnabled = overlayEnabled
        self.bleWearableEnabled = bleWearableEnabled
        self.bleTrustedPeripheralID = bleTrustedPeripheralID
        self.ttsEnabled = ttsEnabled
    }

    init(from decoder: Decoder) throws {
        let container = try decoder.container(keyedBy: CodingKeys.self)
        // Migration: ignore legacy whisperAPIKey if present
        pushToTalkEnabled = try container.decode(Bool.self, forKey: .pushToTalkEnabled)
        overlayEnabled = try container.decode(Bool.self, forKey: .overlayEnabled)
        bleWearableEnabled = try container.decodeIfPresent(Bool.self, forKey: .bleWearableEnabled) ?? true
        bleTrustedPeripheralID = try container.decodeIfPresent(String.self, forKey: .bleTrustedPeripheralID) ?? ""
        ttsEnabled = try container.decodeIfPresent(Bool.self, forKey: .ttsEnabled) ?? false
    }
}
