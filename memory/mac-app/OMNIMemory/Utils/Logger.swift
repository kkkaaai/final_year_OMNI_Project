import Foundation
import os

enum AppLogger {
    private static let subsystem = Bundle.main.bundleIdentifier ?? "com.omnimemory.app"

    static let general = os.Logger(subsystem: subsystem, category: "general")
    static let audio   = os.Logger(subsystem: subsystem, category: "audio")
    static let network = os.Logger(subsystem: subsystem, category: "network")
    static let graph   = os.Logger(subsystem: subsystem, category: "graph")
}
