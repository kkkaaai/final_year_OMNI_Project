import AppKit
import Foundation
import ScreenCaptureKit

/// Collector #3 — Ambient screen activity capture.
///
/// Targets: NEW → Passive → Screen activity (what you saw/did)
/// Category: Real-time (periodic screenshots at configurable interval)
///
/// Takes periodic screenshots, captures the active app and window title,
/// and sends to backend for OCR and context extraction.
/// Respects ambient settings — only runs when screen capture is enabled.
@MainActor
final class ScreenCaptureCollector: MemoryCollector {

    let id = "screen-capture"
    let displayName = "Screen Capture"
    let targetMemoryTypes: [MemoryTargetType] = [.screenActivity]
    let category: CollectorCategory = .realTime

    private(set) var isActive = false
    @Published var isPaused = false

    private weak var manager: CollectorManager?
    private var captureTimer: Timer?
    private let backendClient: BackendClient

    /// Capture interval in seconds. Synced from ambient settings.
    var captureInterval: TimeInterval = 300

    /// Track last active app to avoid duplicate captures when nothing changes.
    private var lastActiveApp: String?
    private var lastWindowTitle: String?
    private var lastCaptureTime: Date?

    /// Apps to skip capturing (e.g. password managers, banking)
    static let skipApps: Set<String> = ["1Password", "Keychain Access", "Terminal"]

    init(manager: CollectorManager, backendClient: BackendClient) {
        self.manager = manager
        self.backendClient = backendClient
    }

    func start() async {
        // Check ambient settings before starting
        let enabled = UserDefaults.standard.bool(forKey: "ambient.screenCapture")
        guard enabled else {
            AppLogger.general.info("Screen capture disabled in ambient settings")
            isActive = false
            return
        }

        // Sync interval from settings
        let savedInterval = UserDefaults.standard.double(forKey: "ambient.screenCaptureInterval")
        if savedInterval > 0 { captureInterval = savedInterval }

        isActive = true
        isPaused = false
        startTimer()
        AppLogger.general.info("Screen capture started (interval: \(self.captureInterval)s)")
    }

    func stop() async {
        isActive = false
        captureTimer?.invalidate()
        captureTimer = nil
    }

    func pause() {
        isPaused = true
        captureTimer?.invalidate()
        captureTimer = nil
    }

    func resume() {
        let enabled = UserDefaults.standard.bool(forKey: "ambient.screenCapture")
        guard enabled else { return }
        isPaused = false
        startTimer()
    }

    /// Re-check settings and restart/stop accordingly.
    func refreshFromSettings() async {
        let enabled = UserDefaults.standard.bool(forKey: "ambient.screenCapture")
        if enabled && !isActive {
            await start()
        } else if !enabled && isActive {
            await stop()
        } else if enabled && isActive {
            // Update interval
            let savedInterval = UserDefaults.standard.double(forKey: "ambient.screenCaptureInterval")
            if savedInterval > 0 && savedInterval != captureInterval {
                captureInterval = savedInterval
                startTimer()
            }
        }
    }

    // MARK: - Timer

    private func startTimer() {
        captureTimer?.invalidate()
        captureTimer = Timer.scheduledTimer(withTimeInterval: captureInterval, repeats: true) { [weak self] _ in
            Task { @MainActor in
                await self?.capture()
            }
        }
    }

    // MARK: - Capture

    private func capture() async {
        guard isActive, !isPaused else { return }

        // Re-check setting in case user toggled it off
        guard UserDefaults.standard.bool(forKey: "ambient.screenCapture") else {
            await stop()
            return
        }

        let activeApp = NSWorkspace.shared.frontmostApplication?.localizedName

        // Skip sensitive apps
        if let app = activeApp, Self.skipApps.contains(app) { return }

        let windowTitle = frontWindowTitle()

        // Skip if nothing changed since last capture
        if activeApp == lastActiveApp && windowTitle == lastWindowTitle,
           let lastTime = lastCaptureTime, Date().timeIntervalSince(lastTime) < captureInterval * 0.9 {
            return
        }

        lastActiveApp = activeApp
        lastWindowTitle = windowTitle
        lastCaptureTime = Date()

        // Capture screenshot
        guard let imageData = await captureScreen() else {
            AppLogger.general.error("Screen capture failed")
            return
        }

        // Send to backend — backend handles OCR + pipeline
        do {
            try await backendClient.uploadScreenshot(
                imageData: imageData,
                activeApp: activeApp,
                windowTitle: windowTitle
            )
            AppLogger.general.info("Screen captured: \(activeApp ?? "unknown") — \(windowTitle ?? "untitled")")
        } catch {
            AppLogger.general.error("Screen upload failed: \(error)")
        }
    }

    // MARK: - Manual "Remember This" Capture

    /// Manually triggered full-page capture — reads everything on screen
    /// and stores it as a detailed memory. Called by hotkey (Cmd+Shift+S).
    func rememberThis() async {
        let activeApp = NSWorkspace.shared.frontmostApplication?.localizedName
        let windowTitle = frontWindowTitle()

        guard let imageData = await captureScreen() else {
            AppLogger.general.error("Remember This: screenshot failed")
            return
        }

        // Send to backend with a special context flag so the classifier
        // knows to extract ALL details thoroughly
        do {
            try await backendClient.uploadScreenshot(
                imageData: imageData,
                activeApp: activeApp,
                windowTitle: windowTitle
            )
            AppLogger.general.info("Remember This: captured \(activeApp ?? "unknown") — \(windowTitle ?? "untitled")")
        } catch {
            AppLogger.general.error("Remember This: upload failed: \(error)")
        }
    }

    /// Capture the main display as PNG data using ScreenCaptureKit.
    nonisolated private func captureScreen() async -> Data? {
        do {
            let content = try await SCShareableContent.current
            let displays = content.displays
            guard let display = displays.first else { return nil }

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
            return bitmap.representation(using: .png, properties: [.compressionFactor: 0.6])
        } catch {
            return nil
        }
    }

    /// Get the title of the frontmost window.
    private func frontWindowTitle() -> String? {
        guard let app = NSWorkspace.shared.frontmostApplication else { return nil }
        let pid = app.processIdentifier

        let windowList = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID) as? [[String: Any]]
        return windowList?
            .first { ($0[kCGWindowOwnerPID as String] as? Int32) == pid }
            .flatMap { $0[kCGWindowName as String] as? String }
    }
}
