import AppKit
import Carbon
import Combine

/// Monitors Fn key for push-to-talk voice capture.
@MainActor
final class HotkeyManager: ObservableObject {

    @Published var isFnPressed = false

    private var monitor: Any?

    func start() {
        monitor = NSEvent.addGlobalMonitorForEvents(matching: .flagsChanged) { [weak self] event in
            let fnDown = event.modifierFlags.contains(.function)
            Task { @MainActor in
                self?.isFnPressed = fnDown
            }
        }
    }

    func stop() {
        if let monitor {
            NSEvent.removeMonitor(monitor)
        }
        monitor = nil
    }
}
