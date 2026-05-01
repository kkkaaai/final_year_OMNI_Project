import AppKit
import Foundation

/// Collector #5 — App usage tracking for behavioral pattern detection.
///
/// Targets: NEW → Passive → Behavioral patterns (#6)
/// Category: Real-time (monitors frontmost app changes)
///
/// Tracks which apps are active, how long each is used, and transitions.
/// Accumulates usage data locally and periodically sends summaries to backend.
/// Backend pattern detector analyzes this over time to find routines.
/// Respects ambient settings — only runs when app usage tracking is enabled.
@MainActor
final class AppUsageCollector: MemoryCollector {

    let id = "app-usage"
    let displayName = "App Usage Tracking"
    let targetMemoryTypes: [MemoryTargetType] = [.behavioralPatterns]
    let category: CollectorCategory = .realTime

    private(set) var isActive = false

    private weak var manager: CollectorManager?
    private let backendClient: BackendClient

    /// How often to send usage reports to backend (default: 30 min).
    var reportInterval: TimeInterval = 1800

    private var appObserver: NSObjectProtocol?
    private var reportTimer: Timer?

    /// Current session tracking
    private var currentApp: String?
    private var currentAppStart: Date?
    private var usageSessions: [AppSession] = []

    init(manager: CollectorManager, backendClient: BackendClient) {
        self.manager = manager
        self.backendClient = backendClient
    }

    func start() async {
        let enabled = UserDefaults.standard.bool(forKey: "ambient.appUsage")
        guard enabled else {
            AppLogger.general.info("App usage tracking disabled in ambient settings")
            isActive = false
            return
        }

        isActive = true
        startObserving()
        startReportTimer()

        // Record initial app
        if let app = NSWorkspace.shared.frontmostApplication?.localizedName {
            currentApp = app
            currentAppStart = Date()
        }

        AppLogger.general.info("App usage tracking started")
    }

    func stop() async {
        // Flush current session
        endCurrentSession()

        isActive = false
        if let observer = appObserver {
            NSWorkspace.shared.notificationCenter.removeObserver(observer)
            appObserver = nil
        }
        reportTimer?.invalidate()
        reportTimer = nil
    }

    /// Re-check settings and restart/stop accordingly.
    func refreshFromSettings() async {
        let enabled = UserDefaults.standard.bool(forKey: "ambient.appUsage")
        if enabled && !isActive {
            await start()
        } else if !enabled && isActive {
            await stop()
        }
    }

    // MARK: - App Monitoring

    private func startObserving() {
        appObserver = NSWorkspace.shared.notificationCenter.addObserver(
            forName: NSWorkspace.didActivateApplicationNotification,
            object: nil,
            queue: .main
        ) { [weak self] notification in
            let appName = (notification.userInfo?[NSWorkspace.applicationUserInfoKey] as? NSRunningApplication)?.localizedName
            Task { @MainActor in
                guard let self else { return }
                self.handleAppSwitch(to: appName)
            }
        }
    }

    private func handleAppSwitch(to appName: String?) {
        guard isActive else { return }

        // Re-check setting
        guard UserDefaults.standard.bool(forKey: "ambient.appUsage") else {
            Task { await self.stop() }
            return
        }

        // End previous session
        endCurrentSession()

        // Start new session
        if let app = appName {
            currentApp = app
            currentAppStart = Date()
        }
    }

    private func endCurrentSession() {
        guard let app = currentApp, let start = currentAppStart else { return }
        let duration = Date().timeIntervalSince(start)

        // Only record if used for more than 5 seconds
        if duration >= 5 {
            usageSessions.append(AppSession(
                app: app,
                startTime: start,
                duration: duration
            ))
        }

        currentApp = nil
        currentAppStart = nil
    }

    // MARK: - Reporting

    private func startReportTimer() {
        reportTimer?.invalidate()
        reportTimer = Timer.scheduledTimer(withTimeInterval: reportInterval, repeats: true) { [weak self] _ in
            Task { @MainActor in
                await self?.sendReport()
            }
        }
    }

    private func sendReport() async {
        guard isActive, !usageSessions.isEmpty else { return }

        // End current session to include it, then restart tracking
        endCurrentSession()
        if let app = NSWorkspace.shared.frontmostApplication?.localizedName {
            currentApp = app
            currentAppStart = Date()
        }

        let sessions = usageSessions
        usageSessions.removeAll()

        // Build a summary for the memory pipeline
        let totalMinutes = sessions.reduce(0.0) { $0 + $1.duration } / 60
        let appTimes = Dictionary(grouping: sessions, by: \.app)
            .mapValues { sessions in sessions.reduce(0.0) { $0 + $1.duration } / 60 }
            .sorted { $0.value > $1.value }

        let summary = appTimes
            .prefix(5)
            .map { "\($0.key): \(Int($0.value))m" }
            .joined(separator: ", ")

        let contentText = "App usage (last \(Int(reportInterval / 60))min): \(summary). Total: \(Int(totalMinutes))min active."

        // Send as a text-based ingest (avoids Sendable issues with [String: Any])
        let output = CollectorOutput(
            content: contentText,
            source: .api,
            metadata: CollectorMetadata(
                confidence: 0.7,
                userConfirmed: false
            )
        )

        await manager?.emit(output)
        AppLogger.general.info("App usage report sent: \(sessions.count) sessions")
    }
}

// MARK: - App Session

private struct AppSession {
    let app: String
    let startTime: Date
    let duration: TimeInterval
}
