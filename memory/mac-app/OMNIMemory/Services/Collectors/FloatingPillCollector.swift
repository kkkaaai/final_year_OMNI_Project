import AppKit
import Foundation

/// Collector #1 — Self-generated memory via typed text input.
///
/// Targets: NEW → Active → Self-generated (thoughts, ideas, decisions, plans)
/// Category: Event-driven (user types and submits)
///
/// The floating pill is the primary input surface. User clicks the pill,
/// types a thought, and hits enter. The text is emitted as a CollectorOutput.
@MainActor
final class FloatingPillCollector: MemoryCollector {

    let id = "floating-pill"
    let displayName = "Text Input"
    let targetMemoryTypes: [MemoryTargetType] = [.selfGenerated]
    let category: CollectorCategory = .eventDriven

    private(set) var isActive = false
    private weak var manager: CollectorManager?

    init(manager: CollectorManager) {
        self.manager = manager
    }

    func start() async {
        isActive = true
    }

    func stop() async {
        isActive = false
    }

    /// Called by FloatingPillWindowController when user submits text.
    func handleTextSubmit(_ text: String) {
        guard isActive, !text.isEmpty else { return }

        let output = CollectorOutput(
            content: text,
            source: .text,
            metadata: CollectorMetadata(
                appContext: activeAppName(),
                userConfirmed: true
            )
        )

        Task {
            await manager?.emit(output)
        }
    }

    private func activeAppName() -> String? {
        NSWorkspace.shared.frontmostApplication?.localizedName
    }
}
