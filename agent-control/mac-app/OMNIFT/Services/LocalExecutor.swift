@preconcurrency import AppKit
import Foundation

/// Handles system commands that Peekaboo doesn't cover: volume, screenshot, search (URL-based).
/// App launch/quit/minimize/window management are now handled by PeekabooExecutor.
@MainActor
final class LocalExecutor {

    func execute(_ command: ParsedCommand) async -> String {
        AppLogger.command.info("LocalExecutor: \(command.rawText)")

        switch command.type {
        case .search(let query):
            return search(query: query)
        case .volumeUp:
            return runAppleScript("set volume output volume ((output volume of (get volume settings)) + 10)")
                ? "Volume increased" : "Failed to adjust volume"
        case .volumeDown:
            return runAppleScript("set volume output volume ((output volume of (get volume settings)) - 10)")
                ? "Volume decreased" : "Failed to adjust volume"
        case .volumeSet(let level):
            return runAppleScript("set volume output volume \(max(0, min(100, level)))")
                ? "Volume set to \(level)" : "Failed to set volume"
        case .mute:
            return runAppleScript("set volume with output muted")
                ? "Muted" : "Failed to mute"
        case .screenshot:
            return takeScreenshot()
        case .openApp(let name):
            // Fallback if PeekabooExecutor is unavailable
            return await openAppFallback(name: name)
        case .minimize:
            return runAppleScript(
                "tell application \"System Events\" to tell (first process whose frontmost is true) to set value of attribute \"AXMinimized\" of window 1 to true"
            ) ? "Window minimized" : "Failed to minimize"
        case .quit(let app):
            let sanitized = sanitizeForAppleScript(app)
            return runAppleScript("tell application \"\(sanitized)\" to quit")
                ? "Quit \(sanitized)" : "Failed to quit \(sanitized)"
        case .unknown(let text):
            return "Not recognized: \(text)"
        }
    }

    // MARK: - Search

    private func search(query: String) -> String {
        let encoded = query.addingPercentEncoding(withAllowedCharacters: .urlQueryAllowed) ?? query
        if let url = URL(string: "https://www.google.com/search?q=\(encoded)") {
            NSWorkspace.shared.open(url)
            return "Searching for: \(query)"
        }
        return "Failed to search"
    }

    // MARK: - Screenshot

    private func takeScreenshot() -> String {
        let desktopURL = FileManager.default.urls(for: .desktopDirectory, in: .userDomainMask).first!
        let timestamp = Int(Date().timeIntervalSince1970)
        let filePath = desktopURL.appendingPathComponent("screenshot-\(timestamp).png").path

        let process = Process()
        process.executableURL = URL(fileURLWithPath: "/usr/sbin/screencapture")
        process.arguments = ["-x", filePath]
        do {
            try process.run()
            process.waitUntilExit()
            return "Screenshot saved to Desktop"
        } catch {
            AppLogger.command.error("Screenshot failed: \(error)")
            return "Screenshot failed"
        }
    }

    // MARK: - Fallback App Launch

    private func openAppFallback(name: String) async -> String {
        let workspace = NSWorkspace.shared
        let candidates = [
            "/Applications/\(name).app",
            "/Applications/\(name.capitalized).app",
            "/System/Applications/\(name).app",
            "/System/Applications/\(name.capitalized).app"
        ]
        for path in candidates {
            let url = URL(fileURLWithPath: path)
            if FileManager.default.fileExists(atPath: path) {
                do {
                    try await workspace.openApplication(at: url, configuration: .init())
                    return "Opened \(name)"
                } catch {
                    AppLogger.command.error("Failed to open \(path): \(error)")
                }
            }
        }
        return "Could not find app: \(name)"
    }

    // MARK: - Sanitization

    private func sanitizeForAppleScript(_ input: String) -> String {
        let stripped = String(input.unicodeScalars.filter {
            !CharacterSet.controlCharacters.contains($0)
        })
        return stripped
            .replacingOccurrences(of: "\\", with: "\\\\")
            .replacingOccurrences(of: "\"", with: "\\\"")
    }

    // MARK: - AppleScript

    @discardableResult
    private func runAppleScript(_ source: String) -> Bool {
        guard let script = NSAppleScript(source: source) else { return false }
        var error: NSDictionary?
        script.executeAndReturnError(&error)
        if let error {
            AppLogger.command.error("AppleScript error: \(error)")
            return false
        }
        return true
    }
}
