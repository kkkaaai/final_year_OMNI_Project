import Foundation
import os

enum AppLogger {
    private static let subsystem = Bundle.main.bundleIdentifier ?? "com.omnift.app"

    static let general = os.Logger(subsystem: subsystem, category: "general")
    static let audio   = os.Logger(subsystem: subsystem, category: "audio")
    static let hotkey  = os.Logger(subsystem: subsystem, category: "hotkey")
    static let network = os.Logger(subsystem: subsystem, category: "network")
    static let command = os.Logger(subsystem: subsystem, category: "command")
    static let ble     = os.Logger(subsystem: subsystem, category: "ble")
}
