import Foundation

@MainActor
final class PeekabooExecutor {

    // MARK: - Vision

    /// Capture screen + identify all interactive elements via AX tree.
    func see(app: String? = nil, annotate: Bool = false) async throws -> PeekabooSnapshot {
        var args = ["see", "--json"]
        if let app {
            args += ["--app", sanitize(app)]
        }
        if annotate {
            args.append("--annotate")
        }
        let result = try await run(args: args)
        guard let data = result.data else {
            throw PeekabooError.unexpectedResponse("see returned no data")
        }
        return try JSONDecoder().decode(PeekabooSnapshot.self, from: data)
    }

    // MARK: - Click

    /// Click by element ID (from see results) or by label text (fuzzy matched).
    func click(on target: String, app: String? = nil, snapshot: String? = nil) async throws {
        var args = ["click", "--on", sanitize(target)]
        if let app {
            args += ["--app", sanitize(app)]
        }
        if let snapshot {
            args += ["--snapshot", sanitize(snapshot)]
        }
        let result = try await run(args: args)
        guard result.success else {
            throw PeekabooError.commandFailed("click --on \(target)", result.errorMessage)
        }
    }

    /// Click by text query (fuzzy search for element).
    func click(query: String, app: String? = nil) async throws {
        var args = ["click", sanitize(query)]
        if let app {
            args += ["--app", sanitize(app)]
        }
        let result = try await run(args: args)
        guard result.success else {
            throw PeekabooError.commandFailed("click \(query)", result.errorMessage)
        }
    }

    /// Click at coordinates (Peekaboo will AX-snap to real element).
    func clickAt(x: Int, y: Int, app: String? = nil) async throws {
        guard x >= 0, x <= Constants.maxScreenCoordinate,
              y >= 0, y <= Constants.maxScreenCoordinateY else {
            throw PeekabooError.invalidInput("coordinates out of bounds: \(x),\(y)")
        }
        var args = ["click", "--coords", "\(x),\(y)"]
        if let app {
            args += ["--app", sanitize(app)]
        }
        let result = try await run(args: args)
        guard result.success else {
            throw PeekabooError.commandFailed("click --coords \(x),\(y)", result.errorMessage)
        }
    }

    /// Double-click at coordinates.
    func doubleClick(x: Int, y: Int, app: String? = nil) async throws {
        guard x >= 0, x <= Constants.maxScreenCoordinate,
              y >= 0, y <= Constants.maxScreenCoordinateY else {
            throw PeekabooError.invalidInput("coordinates out of bounds: \(x),\(y)")
        }
        var args = ["click", "--coords", "\(x),\(y)", "--double"]
        if let app {
            args += ["--app", sanitize(app)]
        }
        let result = try await run(args: args)
        guard result.success else {
            throw PeekabooError.commandFailed("double-click \(x),\(y)", result.errorMessage)
        }
    }

    // MARK: - Keyboard

    /// Type text into the focused element.
    func type(text: String, pressReturn: Bool = false) async throws {
        let cleaned = sanitizeText(text)
        guard !cleaned.isEmpty else {
            throw PeekabooError.invalidInput("empty text")
        }
        var args = ["type", cleaned]
        if pressReturn {
            args.append("--return")
        }
        let result = try await run(args: args)
        guard result.success else {
            throw PeekabooError.commandFailed("type", result.errorMessage)
        }
    }

    /// Press special keys (tab, escape, enter, etc.).
    func press(key: String, count: Int = 1) async throws {
        let lowered = key.lowercased()
        guard Self.allowedKeys.contains(lowered) else {
            throw PeekabooError.invalidInput("unknown key: \(key)")
        }
        var args = ["press", lowered]
        if count > 1 {
            args += ["--count", "\(min(count, 50))"]
        }
        let result = try await run(args: args)
        guard result.success else {
            throw PeekabooError.commandFailed("press \(key)", result.errorMessage)
        }
    }

    /// Keyboard shortcuts (e.g., "cmd,c" or "cmd,shift,t").
    func hotkey(keys: String) async throws {
        // Validate each key component is in the allowlist
        let parts = keys.lowercased()
            .replacingOccurrences(of: " ", with: ",")
            .split(separator: ",")
            .map(String.init)
        guard !parts.isEmpty, parts.allSatisfy({ Self.allowedHotkeyParts.contains($0) }) else {
            throw PeekabooError.invalidInput("invalid hotkey: \(keys)")
        }
        let args = ["hotkey", parts.joined(separator: ",")]
        let result = try await run(args: args)
        guard result.success else {
            throw PeekabooError.commandFailed("hotkey \(keys)", result.errorMessage)
        }
    }

    // MARK: - Scroll

    /// Scroll in a direction.
    func scroll(direction: String, amount: Int = 3, app: String? = nil) async throws {
        let dir = direction.lowercased()
        guard ["up", "down", "left", "right"].contains(dir) else {
            throw PeekabooError.invalidInput("invalid scroll direction: \(direction)")
        }
        var args = ["scroll", "--direction", dir, "--amount", "\(min(max(amount, 1), 100))"]
        if let app {
            args += ["--app", sanitize(app)]
        }
        let result = try await run(args: args)
        guard result.success else {
            throw PeekabooError.commandFailed("scroll \(direction)", result.errorMessage)
        }
    }

    // MARK: - Menu

    /// Click a menu item by path (e.g., "Format > Font > Show Fonts").
    func menuClick(app: String, path: String) async throws {
        let args = ["menu", "click", "--app", sanitize(app), "--path", sanitize(path)]
        let result = try await run(args: args)
        guard result.success else {
            throw PeekabooError.commandFailed("menu click \(path)", result.errorMessage)
        }
    }

    /// Click a menu item by name.
    func menuClick(app: String, item: String) async throws {
        let args = ["menu", "click", "--app", sanitize(app), "--item", sanitize(item)]
        let result = try await run(args: args)
        guard result.success else {
            throw PeekabooError.commandFailed("menu click \(item)", result.errorMessage)
        }
    }

    // MARK: - App Control

    /// Launch an application.
    func appLaunch(name: String, url: String? = nil) async throws {
        var args = ["app", "launch", sanitize(name)]
        if let url {
            guard let parsed = URL(string: url),
                  let scheme = parsed.scheme?.lowercased(),
                  ["http", "https"].contains(scheme) else {
                throw PeekabooError.invalidInput("disallowed URL scheme")
            }
            args += ["--open", url]
        }
        let result = try await run(args: args)
        guard result.success else {
            throw PeekabooError.commandFailed("app launch \(name)", result.errorMessage)
        }
    }

    /// Quit an application.
    func appQuit(name: String) async throws {
        let args = ["app", "quit", "--app", sanitize(name)]
        let result = try await run(args: args)
        guard result.success else {
            throw PeekabooError.commandFailed("app quit \(name)", result.errorMessage)
        }
    }

    /// Switch to an application.
    func appSwitch(to name: String) async throws {
        let args = ["app", "switch", "--to", sanitize(name)]
        let result = try await run(args: args)
        guard result.success else {
            throw PeekabooError.commandFailed("app switch \(name)", result.errorMessage)
        }
    }

    // MARK: - Window Management

    /// Focus a window.
    func windowFocus(app: String, title: String? = nil) async throws {
        var args = ["window", "focus", "--app", sanitize(app)]
        if let title {
            args += ["--window-title", sanitize(title)]
        }
        let result = try await run(args: args)
        guard result.success else {
            throw PeekabooError.commandFailed("window focus \(app)", result.errorMessage)
        }
    }

    /// Minimize a window.
    func windowMinimize(app: String) async throws {
        let args = ["window", "minimize", "--app", sanitize(app)]
        let result = try await run(args: args)
        guard result.success else {
            throw PeekabooError.commandFailed("window minimize \(app)", result.errorMessage)
        }
    }

    /// Set window bounds.
    func windowSetBounds(app: String, x: Int, y: Int, width: Int, height: Int) async throws {
        let args = [
            "window", "set-bounds", "--app", sanitize(app),
            "--x", "\(x)", "--y", "\(y)",
            "--width", "\(width)", "--height", "\(height)"
        ]
        let result = try await run(args: args)
        guard result.success else {
            throw PeekabooError.commandFailed("window set-bounds \(app)", result.errorMessage)
        }
    }

    // MARK: - Open URL/File

    /// Open a URL or file with default application.
    func open(target: String) async throws {
        guard let parsed = URL(string: target),
              let scheme = parsed.scheme?.lowercased(),
              ["http", "https", "file"].contains(scheme) else {
            throw PeekabooError.invalidInput("disallowed URL scheme in open()")
        }
        let args = ["open", target]
        let result = try await run(args: args)
        guard result.success else {
            throw PeekabooError.commandFailed("open \(target)", result.errorMessage)
        }
    }

    // MARK: - Input Sanitization

    private static let maxArgLength = 500

    /// Strip control characters and enforce length limit.
    private func sanitize(_ input: String) -> String {
        let stripped = String(input.unicodeScalars.filter {
            !CharacterSet.controlCharacters.contains($0)
        })
        return String(stripped.prefix(Self.maxArgLength))
    }

    /// Sanitize text for typing — allow newlines/tabs but strip other control chars.
    private func sanitizeText(_ input: String) -> String {
        let allowed = CharacterSet.controlCharacters
            .subtracting(CharacterSet(charactersIn: "\n\t\r"))
        let stripped = String(input.unicodeScalars.filter { !allowed.contains($0) })
        return String(stripped.prefix(Constants.maxLLMTextLength))
    }

    // MARK: - Key Allowlists

    private static let allowedKeys: Set<String> = [
        "return", "enter", "tab", "escape", "space", "delete", "backspace",
        "forward_delete", "clear",
        "up", "down", "left", "right", "home", "end", "pageup", "pagedown",
        "f1", "f2", "f3", "f4", "f5", "f6", "f7", "f8", "f9", "f10", "f11", "f12"
    ]

    private static let allowedHotkeyParts: Set<String> = [
        "cmd", "shift", "alt", "option", "ctrl", "fn",
        "a", "b", "c", "d", "e", "f", "g", "h", "i", "j", "k", "l", "m",
        "n", "o", "p", "q", "r", "s", "t", "u", "v", "w", "x", "y", "z",
        "0", "1", "2", "3", "4", "5", "6", "7", "8", "9",
        "space", "return", "tab", "escape", "delete",
        "arrow_up", "arrow_down", "arrow_left", "arrow_right",
        "f1", "f2", "f3", "f4", "f5", "f6", "f7", "f8", "f9", "f10", "f11", "f12"
    ]

    // MARK: - Process Runner

    private static let processTimeout: UInt64 = 30_000_000_000 // 30s in nanoseconds

    private func run(args: [String]) async throws -> PeekabooRawResult {
        let process = Process()
        process.executableURL = URL(fileURLWithPath: Constants.peekabooPath)
        process.arguments = args

        let stdout = Pipe()
        let stderr = Pipe()
        process.standardOutput = stdout
        process.standardError = stderr

        AppLogger.command.info("peekaboo \(args.joined(separator: " "))")

        // Launch process before entering continuation to avoid double-resume race
        do {
            try process.run()
        } catch {
            throw PeekabooError.launchFailed(error.localizedDescription)
        }

        return try await withThrowingTaskGroup(of: PeekabooRawResult.self) { group in
            // Task 1: Await process termination
            group.addTask { @Sendable in
                await withCheckedContinuation { continuation in
                    process.terminationHandler = { _ in
                        let outData = stdout.fileHandleForReading.readDataToEndOfFile()
                        let errData = stderr.fileHandleForReading.readDataToEndOfFile()
                        let errString = String(data: errData, encoding: .utf8) ?? ""

                        if let json = try? JSONSerialization.jsonObject(with: outData) as? [String: Any] {
                            let success = json["success"] as? Bool ?? false
                            var dataPayload: Data?
                            if let dataDict = json["data"] {
                                dataPayload = try? JSONSerialization.data(withJSONObject: dataDict)
                            }
                            var errorMsg: String?
                            if let errDict = json["error"] as? [String: Any] {
                                errorMsg = errDict["message"] as? String
                            }
                            continuation.resume(returning: PeekabooRawResult(
                                success: success,
                                data: dataPayload,
                                errorMessage: errorMsg ?? (success ? nil : errString)
                            ))
                        } else if process.terminationStatus == 0 {
                            continuation.resume(returning: PeekabooRawResult(
                                success: true, data: outData, errorMessage: nil
                            ))
                        } else {
                            continuation.resume(returning: PeekabooRawResult(
                                success: false, data: nil, errorMessage: errString
                            ))
                        }
                    }
                }
            }

            // Task 2: Timeout watchdog
            group.addTask { @Sendable in
                try await Task.sleep(nanoseconds: Self.processTimeout)
                throw PeekabooError.commandFailed("timeout", "Process exceeded 30s timeout")
            }

            // Return whichever finishes first
            let result = try await group.next()!
            group.cancelAll()

            // Kill process if still running after timeout
            if process.isRunning {
                process.terminate()
            }

            return result
        }
    }
}

// MARK: - Response Models

private struct PeekabooRawResult: Sendable {
    let success: Bool
    let data: Data?
    let errorMessage: String?
}

struct PeekabooSnapshot: Sendable {
    let snapshotId: String?
    let uiMap: String?
    let elements: [PeekabooElement]
    let elementCount: Int
    let interactableCount: Int
}

extension PeekabooSnapshot: Decodable {
    private enum CodingKeys: String, CodingKey {
        case snapshotId = "snapshot_id"
        case uiMap = "ui_map"
        case elements = "ui_elements"
        case elementCount = "element_count"
        case interactableCount = "interactable_count"
    }

    init(from decoder: Decoder) throws {
        let container = try decoder.container(keyedBy: CodingKeys.self)
        snapshotId = try container.decodeIfPresent(String.self, forKey: .snapshotId)
        uiMap = try container.decodeIfPresent(String.self, forKey: .uiMap)
        elements = try container.decodeIfPresent([PeekabooElement].self, forKey: .elements) ?? []
        elementCount = try container.decodeIfPresent(Int.self, forKey: .elementCount) ?? 0
        interactableCount = try container.decodeIfPresent(Int.self, forKey: .interactableCount) ?? 0
    }
}

struct PeekabooElement: Codable, Sendable {
    let id: String?
    let role: String?
    let title: String?
    let label: String?
    let description: String?
    let roleDescription: String?
    let help: String?
    let identifier: String?
    let enabled: Bool?
    let position: PeekabooPoint?
    let size: PeekabooSize?

    private enum CodingKeys: String, CodingKey {
        case id, role, title, label, description
        case roleDescription = "role_description"
        case help, identifier, enabled, position, size
    }

    /// Center point for clicking.
    var center: (x: Int, y: Int)? {
        guard let pos = position, let sz = size else { return nil }
        return (x: pos.x + sz.width / 2, y: pos.y + sz.height / 2)
    }
}

struct PeekabooPoint: Codable, Sendable {
    let x: Int
    let y: Int
}

struct PeekabooSize: Codable, Sendable {
    let width: Int
    let height: Int
}

// MARK: - Errors

enum PeekabooError: LocalizedError {
    case launchFailed(String)
    case commandFailed(String, String?)
    case unexpectedResponse(String)
    case invalidInput(String)

    var errorDescription: String? {
        switch self {
        case .launchFailed(let reason):
            return "Peekaboo launch failed: \(reason)"
        case .commandFailed(let cmd, let msg):
            return "Peekaboo \(cmd) failed: \(msg ?? "unknown error")"
        case .unexpectedResponse(let detail):
            return "Peekaboo unexpected response: \(detail)"
        case .invalidInput(let detail):
            return "Peekaboo invalid input: \(detail)"
        }
    }
}
