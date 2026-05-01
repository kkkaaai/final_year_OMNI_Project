import AppKit
import Foundation

/// Collector #2 — Consumed content via clipboard monitoring.
///
/// Targets: NEW → Active → Consumed (highlights from reading, watching, listening)
/// Category: Real-time (monitors clipboard) + Event-driven (hotkey to confirm save)
///
/// Two modes:
/// 1. Hotkey mode (primary): User copies text normally, then presses Cmd+Shift+V
///    to save current clipboard content as a memory.
/// 2. Auto mode (optional): Monitors clipboard changes and queues them.
///    User reviews and confirms before saving.
@MainActor
final class ClipboardCollector: MemoryCollector {

    let id = "clipboard"
    let displayName = "Clipboard Capture"
    let targetMemoryTypes: [MemoryTargetType] = [.consumed]
    let category: CollectorCategory = .realTime

    private(set) var isActive = false
    private weak var manager: CollectorManager?

    private var changeCount: Int = 0
    private var monitorTimer: Timer?

    /// Pending clipboard content waiting for user confirmation.
    @Published var pendingContent: String?

    init(manager: CollectorManager) {
        self.manager = manager
    }

    func start() async {
        isActive = true
        changeCount = NSPasteboard.general.changeCount
        startMonitoring()
    }

    func stop() async {
        isActive = false
        monitorTimer?.invalidate()
        monitorTimer = nil
    }

    // MARK: - Hotkey Save (Primary Mode)

    /// Save whatever is currently on the clipboard as a memory.
    /// Called when user presses the clipboard-save hotkey.
    func saveCurrentClipboard() {
        guard isActive else { return }
        guard let text = NSPasteboard.general.string(forType: .string),
              !text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else {
            AppLogger.general.info("Clipboard save: nothing to save")
            return
        }

        let output = CollectorOutput(
            content: text,
            source: .clipboard,
            metadata: CollectorMetadata(
                appContext: NSWorkspace.shared.frontmostApplication?.localizedName,
                userConfirmed: true
            )
        )

        Task {
            await manager?.emit(output)
        }
    }

    // MARK: - Auto Monitoring (Secondary Mode)

    /// Polls clipboard for changes. When new text is detected, stores it
    /// as pending for user confirmation.
    private func startMonitoring() {
        monitorTimer = Timer.scheduledTimer(withTimeInterval: 1.5, repeats: true) { [weak self] _ in
            Task { @MainActor in
                self?.checkClipboard()
            }
        }
    }

    private func checkClipboard() {
        let currentCount = NSPasteboard.general.changeCount
        guard currentCount != changeCount else { return }
        changeCount = currentCount

        guard let text = NSPasteboard.general.string(forType: .string),
              !text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty,
              text.count >= 10 else { return } // ignore very short clips

        pendingContent = text
        AppLogger.general.info("Clipboard changed: \(text.count) chars")
    }

    /// Confirm and save the pending clipboard content.
    func confirmPending() {
        guard let text = pendingContent else { return }
        pendingContent = nil

        let output = CollectorOutput(
            content: text,
            source: .clipboard,
            metadata: CollectorMetadata(
                appContext: NSWorkspace.shared.frontmostApplication?.localizedName,
                userConfirmed: true
            )
        )

        Task {
            await manager?.emit(output)
        }
    }

    /// Dismiss the pending clipboard content without saving.
    func dismissPending() {
        pendingContent = nil
    }
}
