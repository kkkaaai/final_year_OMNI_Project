import AppKit
import Foundation
import ScreenCaptureKit
import UniformTypeIdentifiers

/// Slash commands a user can embed in the floating pill's text field.
///
/// Each command produces either inline markdown text that is appended to the
/// composed memory body, or a file attachment that rides along on the submit.
enum PillCommand: String, CaseIterable {
    case screenshot
    case readpage
    case clipboard
    case files
}

struct ParsedPillInput {
    let residualText: String
    let commands: [PillCommand]
}

/// Extracts slash commands from pill input text.
///
/// Matches `/command` tokens at word boundaries. Unknown slash tokens are left
/// in the residual text so the user can still use "/" in free-form writing.
enum PillActionParser {
    private static let pattern: String = {
        let names = PillCommand.allCases.map(\.rawValue).joined(separator: "|")
        return "/(\(names))\\b"
    }()

    static func parse(_ text: String) -> ParsedPillInput {
        guard let regex = try? NSRegularExpression(pattern: pattern, options: []) else {
            return ParsedPillInput(residualText: text, commands: [])
        }
        let fullRange = NSRange(text.startIndex..., in: text)
        let matches = regex.matches(in: text, range: fullRange)
        guard !matches.isEmpty else {
            return ParsedPillInput(residualText: text, commands: [])
        }

        var commands: [PillCommand] = []
        var residual = text
        for match in matches.reversed() {
            guard let matchRange = Range(match.range, in: residual),
                  let captureRange = Range(match.range(at: 1), in: residual) else { continue }
            let name = String(residual[captureRange])
            if let command = PillCommand(rawValue: name) {
                commands.insert(command, at: 0)
            }
            residual.removeSubrange(matchRange)
        }

        let cleaned = residual
            .replacingOccurrences(of: " {2,}", with: " ", options: .regularExpression)
            .trimmingCharacters(in: .whitespacesAndNewlines)

        return ParsedPillInput(residualText: cleaned, commands: commands)
    }
}

// MARK: - Executor

@MainActor
final class PillActionExecutor {
    struct Result {
        var appendedText: String
        var attachmentURLs: [URL]
    }

    /// Called before any screenshot capture so the pill does not appear in the image.
    var pillHider: (() -> Void)?
    /// Called after screenshot capture to restore pill visibility.
    var pillRestorer: (() -> Void)?

    func execute(_ commands: [PillCommand]) async -> Result {
        var sections: [String] = []
        var urls: [URL] = []

        for command in commands {
            switch command {
            case .clipboard:
                if let section = captureClipboardSection() {
                    sections.append(section)
                }
                if let imageURL = captureClipboardImage() {
                    urls.append(imageURL)
                }
            case .readpage:
                if let section = await readActiveBrowserPage() {
                    sections.append(section)
                }
            case .screenshot:
                pillHider?()
                try? await Task.sleep(nanoseconds: 250_000_000)
                let url = await captureScreenshotToTempFile()
                pillRestorer?()
                if let url { urls.append(url) }
            case .files:
                urls.append(contentsOf: await presentFilePicker())
            }
        }

        let appended = sections.isEmpty ? "" : "\n\n" + sections.joined(separator: "\n\n")
        return Result(appendedText: appended, attachmentURLs: urls)
    }

    // MARK: - /clipboard

    private func captureClipboardSection() -> String? {
        guard let text = NSPasteboard.general.string(forType: .string),
              !text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else {
            return nil
        }
        return "## Clipboard\n\n\(text)"
    }

    private func captureClipboardImage() -> URL? {
        let pb = NSPasteboard.general
        guard let types = pb.types else { return nil }
        let candidates: [NSPasteboard.PasteboardType] = [.png, .tiff]
        for type in candidates {
            guard types.contains(type), let data = pb.data(forType: type) else { continue }
            let ext = type == .png ? "png" : "tiff"
            let url = FileManager.default.temporaryDirectory
                .appendingPathComponent("omni-clipboard-\(UUID().uuidString).\(ext)")
            if (try? data.write(to: url)) != nil {
                return url
            }
        }
        return nil
    }

    // MARK: - /readpage

    nonisolated private func readActiveBrowserPage() async -> String? {
        let script = """
        tell application "System Events"
            set frontApp to name of first application process whose frontmost is true
        end tell

        if frontApp is "Safari" then
            tell application "Safari"
                set theURL to URL of front document
                set theTitle to name of front document
                return theTitle & "|~|" & theURL
            end tell
        else if frontApp is in {"Google Chrome", "Arc", "Brave Browser", "Microsoft Edge"} then
            tell application frontApp
                set theURL to URL of active tab of front window
                set theTitle to title of active tab of front window
                return theTitle & "|~|" & theURL
            end tell
        else
            return ""
        end if
        """

        return await Task.detached(priority: .userInitiated) { () -> String? in
            var error: NSDictionary?
            guard let appleScript = NSAppleScript(source: script) else { return nil }
            let descriptor = appleScript.executeAndReturnError(&error)
            if let error {
                AppLogger.general.error("/readpage AppleScript error: \(error)")
                return nil
            }
            guard let output = descriptor.stringValue,
                  !output.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else {
                return nil
            }
            let parts = output.components(separatedBy: "|~|")
            let title = parts.first?.trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
            let url = parts.count > 1 ? parts[1].trimmingCharacters(in: .whitespacesAndNewlines) : ""
            let body: String
            if title.isEmpty && url.isEmpty {
                return nil
            } else if title.isEmpty {
                body = url
            } else if url.isEmpty {
                body = "**\(title)**"
            } else {
                body = "**\(title)**\n\(url)"
            }
            return "## Active page\n\n\(body)"
        }.value
    }

    // MARK: - /screenshot

    nonisolated private func captureScreenshotToTempFile() async -> URL? {
        do {
            let content = try await SCShareableContent.current
            guard let display = content.displays.first else { return nil }
            let filter = SCContentFilter(display: display, excludingWindows: [])
            let config = SCStreamConfiguration()
            config.width = display.width
            config.height = display.height
            config.pixelFormat = kCVPixelFormatType_32BGRA

            let image = try await SCScreenshotManager.captureImage(
                contentFilter: filter,
                configuration: config
            )
            let bitmap = NSBitmapImageRep(cgImage: image)
            guard let data = bitmap.representation(
                using: .png,
                properties: [.compressionFactor: 0.6]
            ) else { return nil }

            let url = FileManager.default.temporaryDirectory
                .appendingPathComponent("omni-screenshot-\(UUID().uuidString).png")
            try data.write(to: url)
            return url
        } catch {
            AppLogger.general.error("/screenshot capture failed: \(error)")
            return nil
        }
    }

    // MARK: - /files

    private func presentFilePicker() async -> [URL] {
        await withCheckedContinuation { continuation in
            DispatchQueue.main.async {
                let panel = NSOpenPanel()
                panel.allowsMultipleSelection = true
                panel.canChooseDirectories = false
                panel.allowedContentTypes = PillAttachment.allowedTypes
                panel.begin { response in
                    continuation.resume(returning: response == .OK ? panel.urls : [])
                }
            }
        }
    }
}
