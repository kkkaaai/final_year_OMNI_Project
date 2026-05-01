import Cocoa
@preconcurrency import ScreenCaptureKit

@MainActor
final class ScreenAnalyzer {

    init() {}

    // MARK: - Screen Capture (ScreenCaptureKit)

    func captureScreen() async -> NSImage? {
        do {
            let content = try await SCShareableContent.excludingDesktopWindows(false, onScreenWindowsOnly: true)
            guard let display = content.displays.first else {
                AppLogger.general.error("No display found")
                return nil
            }

            let filter = SCContentFilter(display: display, excludingWindows: [])
            let config = SCStreamConfiguration()
            config.width = display.width
            config.height = display.height
            config.captureResolution = .best
            config.showsCursor = false

            let image = try await SCScreenshotManager.captureImage(contentFilter: filter, configuration: config)
            let nsImage = NSImage(cgImage: image, size: NSSize(width: display.width, height: display.height))
            AppLogger.general.info("Screen captured: \(display.width)x\(display.height)")
            return nsImage
        } catch {
            AppLogger.general.error("Screen capture failed: \(error)")
            return nil
        }
    }

    // MARK: - Context Detection

    func getActiveApp() -> String? {
        let appName = NSWorkspace.shared.frontmostApplication?.localizedName
        AppLogger.general.info("Active app: \(appName ?? "Unknown")")
        return appName
    }

    func getBrowserURL() -> String? {
        if let url = getURL(from: "Google Chrome") { return url }
        if let url = getURL(from: "Safari") { return url }
        return nil
    }

    private func getURL(from browser: String) -> String? {
        let script: String
        if browser == "Safari" {
            script = """
            tell application "Safari"
                get URL of current tab of front window
            end tell
            """
        } else {
            script = """
            tell application "Google Chrome"
                get URL of active tab of first window
            end tell
            """
        }

        guard let scriptObject = NSAppleScript(source: script) else { return nil }
        var error: NSDictionary?
        let output = scriptObject.executeAndReturnError(&error)
        if error == nil, let url = output.stringValue, !url.isEmpty {
            AppLogger.general.info("Browser URL: \(url)")
            return url
        }
        return nil
    }

    // MARK: - Base64 Screenshot

    func captureScreenBase64() async -> String? {
        guard let screenshot = await captureScreen() else { return nil }
        return imageToBase64(screenshot)
    }

    func imageToBase64(_ image: NSImage) -> String? {
        guard let tiffData = image.tiffRepresentation,
              let bitmap = NSBitmapImageRep(data: tiffData) else {
            return nil
        }

        // Resize to max 1280px wide to keep payload reasonable
        let maxWidth: CGFloat = 1280
        let targetBitmap: NSBitmapImageRep
        if bitmap.pixelsWide > Int(maxWidth) {
            let scale = maxWidth / CGFloat(bitmap.pixelsWide)
            let newWidth = Int(maxWidth)
            let newHeight = Int(CGFloat(bitmap.pixelsHigh) * scale)
            guard let resized = NSBitmapImageRep(
                bitmapDataPlanes: nil,
                pixelsWide: newWidth,
                pixelsHigh: newHeight,
                bitsPerSample: 8,
                samplesPerPixel: 4,
                hasAlpha: true,
                isPlanar: false,
                colorSpaceName: .deviceRGB,
                bytesPerRow: 0,
                bitsPerPixel: 0
            ) else { return nil }
            NSGraphicsContext.saveGraphicsState()
            NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: resized)
            let rect = NSRect(x: 0, y: 0, width: newWidth, height: newHeight)
            image.draw(in: rect)
            NSGraphicsContext.restoreGraphicsState()
            targetBitmap = resized
        } else {
            targetBitmap = bitmap
        }

        // JPEG for smaller payload (~3-5x smaller than PNG)
        guard let jpegData = targetBitmap.representation(
            using: .jpeg,
            properties: [.compressionFactor: 0.7]
        ) else { return nil }

        AppLogger.general.info("Screenshot base64: \(jpegData.count / 1024)KB JPEG")
        return jpegData.base64EncodedString()
    }
}

// MARK: - Errors

enum ScreenError: LocalizedError {
    case screenshotFailed
    case conversionFailed

    var errorDescription: String? {
        switch self {
        case .screenshotFailed: return "Failed to capture screen"
        case .conversionFailed: return "Failed to convert screenshot"
        }
    }
}
