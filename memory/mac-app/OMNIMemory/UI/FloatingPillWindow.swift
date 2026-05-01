import AppKit
import SwiftUI

// MARK: - Pill Mode (content mode, independent of expansion)

enum PillMode: Equatable {
    case idle
    case processing
}

// MARK: - Chat Bubble

struct ChatBubble: Identifiable {
    let id = UUID()
    let role: ChatBubbleRole
    let kind: ChatBubbleKind
    let text: String
    let sources: [ChatSource]
    let timestamp = Date()

    enum ChatBubbleRole {
        case user
        case assistant
    }

    enum ChatBubbleKind {
        case userMessage
        case answer              // assistant retrieved info from wiki
        case savedConfirmation   // assistant memorised the message
        case error
    }

    init(role: ChatBubbleRole,
         text: String,
         kind: ChatBubbleKind = .answer,
         sources: [ChatSource] = []) {
        self.role = role
        self.kind = kind
        self.text = text
        self.sources = sources
    }
}

// MARK: - Key-Accepting Panel

private class KeyablePanel: NSPanel {
    var allowsKeyInput = false
    override var canBecomeKey: Bool { allowsKeyInput }
}

// MARK: - Controller

@MainActor
final class FloatingPillWindowController: ObservableObject {

    // MARK: - State

    @Published var isExpanded = false
    @Published var isMinimized = false
    @Published var mode: PillMode = .idle
    @Published var feedItems: [MemoryFeedItem] = []
    @Published var lastConfirmation: String?
    @Published var isRecording = false

    @Published var expandedFeedItemId: UUID?

    // MARK: - Chat (Ask) State

    @Published var chatMessages: [ChatBubble] = []
    @Published var isChatLoading = false
    @Published var showAskMode = false
    private let backend = BackendClient()
    private var chatHistory: [[String: String]] = []

    // MARK: - Attachments

    @Published var attachments: [PillAttachment] = []

    // MARK: - Callbacks

    var onSubmit: ((String) -> Void)?
    var onFileDrop: (([URL]) -> Void)?
    var onScreenCapture: (() -> Void)?
    var onAttachFiles: (([URL]) -> Void)?
    var onMicToggle: ((Bool) -> Void)?  // true = start recording, false = stop

    /// Expand the pill and switch directly into Ask (chat) mode.
    func expandToAsk() {
        showAskMode = true
        expand()
    }

    /// Toggle voice recording from the pill mic button.
    func toggleMicRecording() {
        let newState = !isRecording
        isRecording = newState
        onMicToggle?(newState)
    }

    // MARK: - Slash Command Executor

    var actionExecutor: PillActionExecutor?

    // MARK: - Private

    private var panel: KeyablePanel?
    private var clickOutsideMonitor: Any?

    // MARK: - Show / Hide

    func show() {
        if panel == nil { createPanel() }
        panel?.orderFront(nil)
    }

    func hide() {
        panel?.orderOut(nil)
    }

    // MARK: - Expansion

    func expand() {
        guard !isExpanded else { return }
        isExpanded = true
        panel?.ignoresMouseEvents = false
        panel?.hasShadow = true
        panel?.allowsKeyInput = true
        panel?.makeKey()
        animatePanelFrame(
            width: Constants.pillExpandedWidth,
            height: Constants.pillExpandedHeight
        )
        installClickOutsideMonitor()
    }

    func collapse() {
        guard isExpanded else { return }
        isExpanded = false
        panel?.allowsKeyInput = false
        panel?.resignKey()
        panel?.hasShadow = false
        mode = .idle
        let width = isMinimized ? Constants.pillMinimizedSize : Constants.pillRestingWidth
        let height = isMinimized ? Constants.pillMinimizedWindowHeight : Constants.pillWindowHeight
        animatePanelFrame(width: width, height: height)
        removeClickOutsideMonitor()
    }

    // MARK: - Minimize

    /// Shrink the pill to a tiny dot. Click the dot (or call `restore()`) to reopen.
    func minimize() {
        if isExpanded { collapse() }
        guard !isMinimized else { return }
        isMinimized = true
        mode = .idle
        lastConfirmation = nil
        animatePanelFrame(
            width: Constants.pillMinimizedSize,
            height: Constants.pillMinimizedWindowHeight
        )
    }

    /// Restore the pill from the minimized dot back to the 3-button bar.
    func restore() {
        guard isMinimized else { return }
        isMinimized = false
        animatePanelFrame(
            width: Constants.pillRestingWidth,
            height: Constants.pillWindowHeight
        )
    }

    // MARK: - Processing

    func setProcessing() {
        mode = .processing
        if !isExpanded {
            animatePanelFrame(
                width: Constants.pillRestingWidth,
                height: Constants.pillWindowHeight
            )
        }
    }

    func setIdle() {
        mode = .idle
        if !isExpanded {
            panel?.allowsKeyInput = false
            panel?.resignKey()
            panel?.hasShadow = false
        }
    }

    // MARK: - Legacy Input Mode (for backward compat with voice/screen capture)

    func activateInput() {
        expand()
    }

    func deactivateInput() {
        collapse()
    }

    // MARK: - Interview

    // MARK: - Attachments

    func addAttachment(url: URL) {
        guard attachments.count < Constants.maxAttachments else { return }
        guard PillAttachment.isAllowedType(url: url) else { return }
        guard let attachment = PillAttachment(url: url) else { return }
        withAnimation(.spring(response: 0.25, dampingFraction: 0.8)) {
            attachments.append(attachment)
        }
        // Auto-expand if collapsed
        if !isExpanded { expand() }
    }

    func removeAttachment(id: UUID) {
        withAnimation(.easeOut(duration: 0.15)) {
            attachments.removeAll { $0.id == id }
        }
    }

    func clearAttachments() {
        withAnimation(.easeOut(duration: 0.15)) {
            attachments.removeAll()
        }
    }

    /// Check the pasteboard for images and stage them as attachments.
    /// Returns true if an image was found and attached.
    @discardableResult
    func pasteFromClipboard() -> Bool {
        let pasteboard = NSPasteboard.general
        guard let types = pasteboard.types else { return false }

        // Check for image data (PNG, TIFF, JPEG)
        let imageTypes: [NSPasteboard.PasteboardType] = [.png, .tiff]
        for imageType in imageTypes {
            if types.contains(imageType), let data = pasteboard.data(forType: imageType) {
                let ext = imageType == .png ? "png" : "tiff"
                let tempURL = FileManager.default.temporaryDirectory
                    .appendingPathComponent("paste-\(UUID().uuidString).\(ext)")
                do {
                    try data.write(to: tempURL)
                    addAttachment(url: tempURL)
                    return true
                } catch {
                    continue
                }
            }
        }

        // Check for file URLs
        if let urls = pasteboard.readObjects(forClasses: [NSURL.self]) as? [URL] {
            for url in urls where url.isFileURL {
                addAttachment(url: url)
            }
            return !urls.isEmpty
        }

        return false
    }

    // MARK: - Submit

    func submitText(_ text: String) {
        let trimmed = text.trimmingCharacters(in: .whitespacesAndNewlines)
        let parsed = PillActionParser.parse(trimmed)

        if !parsed.commands.isEmpty, let executor = actionExecutor {
            Task { @MainActor in
                await executeCommandsAndSubmit(parsed: parsed, executor: executor)
            }
            return
        }

        performSubmit(trimmed)
    }

    private func performSubmit(_ trimmed: String) {
        let hasAttachments = !attachments.isEmpty
        guard !trimmed.isEmpty || hasAttachments else { return }

        // Submit attachments first
        if hasAttachments {
            let urls = attachments.map(\.url)
            onAttachFiles?(urls)
            let names = attachments.map(\.filename).joined(separator: ", ")
            let item = MemoryFeedItem(
                content: trimmed.isEmpty ? "Attached: \(names)" : trimmed,
                source: .file,
                status: .success
            )
            addFeedItem(item)
            clearAttachments()
            showConfirmation("\(urls.count) file\(urls.count == 1 ? "" : "s") imported")
        }

        // Submit text if present (feed item already created above when attachments included)
        if !trimmed.isEmpty {
            if !hasAttachments {
                let item = MemoryFeedItem(content: trimmed, source: .text, status: .success)
                addFeedItem(item)
                showConfirmation("Saving...")
            }
            onSubmit?(trimmed)
        }
    }

    private func executeCommandsAndSubmit(parsed: ParsedPillInput, executor: PillActionExecutor) async {
        setProcessing()
        let summary = parsed.commands
            .map { "/\($0.rawValue)" }
            .joined(separator: " ")
        showConfirmation("Running \(summary)...")

        let result = await executor.execute(parsed.commands)

        for url in result.attachmentURLs {
            guard attachments.count < Constants.maxAttachments,
                  let attachment = PillAttachment(url: url) else { continue }
            attachments.append(attachment)
        }

        let composed = (parsed.residualText + result.appendedText)
            .trimmingCharacters(in: .whitespacesAndNewlines)

        setIdle()
        performSubmit(composed)
    }

    // MARK: - Chat (Ask)

    func submitChatQuestion(_ question: String) {
        let trimmed = question.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else { return }

        let userBubble = ChatBubble(role: .user, text: trimmed, kind: .userMessage)
        withAnimation(.easeOut(duration: 0.2)) {
            chatMessages.append(userBubble)
            isChatLoading = true
        }

        Task {
            do {
                let response = try await backend.chatTurn(
                    question: trimmed,
                    history: chatHistory
                )

                // Multi-turn history (cap at 12 messages / 6 turns).
                // For "saved" turns the assistant doesn't really answer, but
                // keeping the confirmation in history helps Claude understand
                // what the user has been adding to the wiki.
                chatHistory.append(["role": "user", "content": trimmed])
                chatHistory.append(["role": "assistant", "content": String(response.message.prefix(2000))])
                if chatHistory.count > 12 {
                    chatHistory = Array(chatHistory.suffix(12))
                }

                let bubble = ChatBubble(
                    role: .assistant,
                    text: response.message,
                    kind: response.isSaved ? .savedConfirmation : .answer,
                    sources: response.sources
                )
                withAnimation(.easeOut(duration: 0.2)) {
                    chatMessages.append(bubble)
                    isChatLoading = false
                }

                // When the chat turn saved a memory, also add it to the
                // chronological feed so the Feed tab stays the source of truth.
                if response.isSaved {
                    let item = MemoryFeedItem(
                        content: trimmed,
                        source: .text,
                        status: .success
                    )
                    addFeedItem(item)
                }
            } catch {
                print("[OMNI Chat] Error: \(error)")
                let errorBubble = ChatBubble(
                    role: .assistant,
                    text: "Sorry, I couldn't reach the memory backend. Make sure it's running.",
                    kind: .error
                )
                withAnimation(.easeOut(duration: 0.2)) {
                    chatMessages.append(errorBubble)
                    isChatLoading = false
                }
            }
        }
    }

    func clearChat() {
        withAnimation(.easeOut(duration: 0.2)) {
            chatMessages.removeAll()
        }
        chatHistory.removeAll()
    }

    // MARK: - Feed

    func addFeedItem(_ item: MemoryFeedItem) {
        withAnimation(.spring(response: 0.3, dampingFraction: 0.8)) {
            feedItems.insert(item, at: 0)
            if feedItems.count > Constants.maxFeedItems {
                feedItems.removeLast()
            }
        }
    }

    func updateFeedItemStatus(id: UUID, status: MemoryFeedItem.Status) {
        if let idx = feedItems.firstIndex(where: { $0.id == id }) {
            withAnimation(.easeInOut(duration: 0.2)) {
                feedItems[idx].status = status
            }
        }
    }

    // MARK: - Confirmation Toast

    func showConfirmation(_ text: String) {
        withAnimation(.easeOut(duration: 0.2)) {
            lastConfirmation = text
        }
        Task { @MainActor in
            try? await Task.sleep(for: .seconds(Constants.confirmationDisplayTime))
            if self.lastConfirmation == text {
                withAnimation(.easeIn(duration: 0.3)) {
                    self.lastConfirmation = nil
                }
            }
        }
    }

    // MARK: - Private — Panel

    private func createPanel() {
        guard let screen = NSScreen.main else { return }

        let screenFrame = screen.visibleFrame
        let width = Constants.pillRestingWidth
        let height = Constants.pillWindowHeight
        let x = screenFrame.origin.x + (screenFrame.width - width) / 2
        let y = screenFrame.origin.y + Constants.pillDockOffset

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

        p.contentView = NSHostingView(rootView: FloatingPillView(controller: self))
        self.panel = p
    }

    private func animatePanelFrame(width: CGFloat, height: CGFloat) {
        guard let panel, let screen = NSScreen.main else { return }

        let screenFrame = screen.visibleFrame
        let x = screenFrame.origin.x + (screenFrame.width - width) / 2
        let y = screenFrame.origin.y + Constants.pillDockOffset

        NSAnimationContext.runAnimationGroup { ctx in
            ctx.duration = Constants.panelExpandDuration
            ctx.timingFunction = CAMediaTimingFunction(name: .easeInEaseOut)
            panel.animator().setFrame(
                NSRect(x: x, y: y, width: width, height: height),
                display: true
            )
        }
    }

    // MARK: - Click Outside

    private func installClickOutsideMonitor() {
        removeClickOutsideMonitor()
        clickOutsideMonitor = NSEvent.addGlobalMonitorForEvents(matching: .leftMouseDown) {
            [weak self] _ in
            guard let self, let panel = self.panel, self.isExpanded else { return }
            let mouse = NSEvent.mouseLocation
            if !panel.frame.contains(mouse) {
                self.collapse()
            }
        }
    }

    private func removeClickOutsideMonitor() {
        if let monitor = clickOutsideMonitor {
            NSEvent.removeMonitor(monitor)
            clickOutsideMonitor = nil
        }
    }
}
