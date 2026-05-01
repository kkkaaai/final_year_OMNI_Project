import AppKit
import SwiftUI

// MARK: - Pebble State

enum PebbleState: Equatable {
    case idle(backendConnected: Bool)
    case processing
    case inputMode
}

// MARK: - Key-Accepting Panel

/// NSPanel subclass that can become key window on demand.
/// Borderless + nonActivating panels return false for canBecomeKey by default,
/// which prevents TextFields from receiving keyboard input.
private class KeyablePanel: NSPanel {
    var allowsKeyInput = false

    override var canBecomeKey: Bool { allowsKeyInput }
}

// MARK: - Controller

@MainActor
final class PebbleWindowController: ObservableObject {
    @Published var state: PebbleState = .idle(backendConnected: false)

    /// Called when the user submits text from the pebble input.
    var onSubmit: ((String) -> Void)?

    private var panel: KeyablePanel?

    // MARK: - Public API

    func show() {
        if panel == nil { createPanel() }
        panel?.orderFront(nil)
    }

    func hide() {
        panel?.orderOut(nil)
    }

    func updateBackendConnected(_ connected: Bool) {
        if case .inputMode = state { return }
        if case .processing = state { return }
        state = .idle(backendConnected: connected)
    }

    func setProcessing() {
        state = .processing
    }

    func setIdle(connected: Bool) {
        state = .idle(backendConnected: connected)
    }

    func activateInput() {
        state = .inputMode
        panel?.ignoresMouseEvents = false
        panel?.hasShadow = true
        panel?.allowsKeyInput = true
        panel?.makeKey()
        resizeForInput(expanded: true)
    }

    func deactivateInput(connected: Bool = true) {
        state = .idle(backendConnected: connected)
        panel?.allowsKeyInput = false
        panel?.resignKey()
        panel?.hasShadow = false
        panel?.ignoresMouseEvents = false
        resizeForInput(expanded: false)
    }

    func submitText(_ text: String) {
        let trimmed = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else {
            deactivateInput()
            return
        }
        panel?.allowsKeyInput = false
        panel?.resignKey()
        panel?.hasShadow = false
        state = .processing
        resizeForInput(expanded: false)
        onSubmit?(trimmed)
    }

    // MARK: - Private

    private func createPanel() {
        guard let screen = NSScreen.main else { return }

        let screenFrame = screen.visibleFrame
        let width = Constants.pebbleRestingWidth
        let height = Constants.pebbleRestingHeight
        let x = screenFrame.origin.x + (screenFrame.width - width) / 2
        let y = screenFrame.origin.y + Constants.pebbleDockOffset

        let p = KeyablePanel(
            contentRect: NSRect(x: x, y: y, width: width, height: height),
            styleMask: [.borderless, .nonactivatingPanel],
            backing: .buffered,
            defer: false
        )
        p.level = .floating
        p.isOpaque = false
        p.backgroundColor = .clear
        p.hasShadow = false
        p.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary]
        p.ignoresMouseEvents = false
        p.hidesOnDeactivate = false

        p.contentView = NSHostingView(rootView: PebbleInputView(controller: self))

        self.panel = p
    }

    private func resizeForInput(expanded: Bool) {
        guard let panel, let screen = NSScreen.main else { return }

        let screenFrame = screen.visibleFrame
        let width = expanded ? Constants.pebbleInputWidth : Constants.pebbleRestingWidth
        let height = Constants.pebbleRestingHeight
        let x = screenFrame.origin.x + (screenFrame.width - width) / 2
        let y = screenFrame.origin.y + Constants.pebbleDockOffset

        NSAnimationContext.runAnimationGroup { ctx in
            ctx.duration = 0.25
            ctx.timingFunction = CAMediaTimingFunction(name: .easeInEaseOut)
            panel.animator().setFrame(NSRect(x: x, y: y, width: width, height: height), display: true)
        }
    }
}
