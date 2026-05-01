import SwiftUI
import UniformTypeIdentifiers

struct FloatingPillView: View {
    @ObservedObject var controller: FloatingPillWindowController
    @State private var inputText = ""
    @State private var isDropTargeted = false
    @State private var showActionMenu = false
    @FocusState private var isTextFieldFocused: Bool
    @Environment(\.colorScheme) var colorScheme

    private var trimmedInput: String {
        inputText.trimmingCharacters(in: .whitespacesAndNewlines)
    }

    var body: some View {
        VStack(spacing: 0) {
            if controller.isExpanded {
                expandedCard
            } else {
                Spacer()
                collapsedPill
                    .padding(.bottom, Constants.pillBottomInset)
            }
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .onDrop(of: [.fileURL], isTargeted: $isDropTargeted) { providers in
            handleDrop(providers)
        }
        .overlay {
            if isDropTargeted {
                dropOverlay
            }
        }
        .onChange(of: controller.isExpanded) { _, expanded in
            if expanded {
                Task { @MainActor in
                    try? await Task.sleep(for: .milliseconds(200))
                    isTextFieldFocused = true
                }
            } else {
                isTextFieldFocused = false
                inputText = ""
            }
        }
        .onChange(of: controller.mode) { _, newMode in
            if false { // interview mode removed
                Task { @MainActor in
                    try? await Task.sleep(for: .milliseconds(150))
                    isTextFieldFocused = true
                }
            }
        }
    }

    // MARK: - Collapsed Pill (3-button bar)

    private var collapsedPill: some View {
        Group {
            if controller.isMinimized {
                minimizedDot
            } else if case .processing = controller.mode {
                statusCapsule { processingContent }
            } else if let confirmation = controller.lastConfirmation {
                statusCapsule { confirmationContent(confirmation) }
            } else {
                threeButtonBar
                    .contextMenu {
                        Button("Minimize") { controller.minimize() }
                    }
            }
        }
        .frame(height: controller.isMinimized
               ? Constants.pillMinimizedSize
               : Constants.pillRestingHeight)
        .animation(
            .spring(response: Constants.springResponse, dampingFraction: Constants.springDamping),
            value: controller.mode
        )
        .animation(.easeOut(duration: 0.2), value: controller.lastConfirmation != nil)
        .animation(
            .spring(response: Constants.springResponse, dampingFraction: Constants.springDamping),
            value: controller.isMinimized
        )
    }

    /// Tiny circular button shown when the pill is minimized. Click to restore.
    private var minimizedDot: some View {
        Button(action: { controller.restore() }) {
            Image(systemName: "brain.head.profile")
                .font(.system(size: 14, weight: .semibold))
                .foregroundStyle(OMNITheme.accent)
                .frame(
                    width: Constants.pillMinimizedSize,
                    height: Constants.pillMinimizedSize
                )
                .background(
                    Circle()
                        .fill(Color.clear)
                        .background(OMNIGlassBackground())
                        .clipShape(Circle())
                )
        }
        .buttonStyle(.plain)
        .help("Click to reopen OMNI")
    }

    /// Single capsule used for processing / confirmation states (replaces the 3-button bar).
    private func statusCapsule<Content: View>(@ViewBuilder _ content: () -> Content) -> some View {
        HStack(spacing: OMNITheme.spacingS) {
            content()
        }
        .padding(.horizontal, OMNITheme.spacingM)
        .frame(height: Constants.pillRestingHeight)
        .background(OMNIGlassBackground())
    }

    /// The 3-button collapsed bar: capture | ask | mic.
    private var threeButtonBar: some View {
        HStack(spacing: Constants.pillButtonSpacing) {
            captureButton
            askButton
            micButton
        }
    }

    private var captureButton: some View {
        Button(action: { controller.onScreenCapture?() }) {
            Image(systemName: "camera.viewfinder")
                .font(.system(size: 14, weight: .medium))
                .foregroundStyle(OMNITheme.accent)
                .frame(
                    width: Constants.pillCaptureButtonWidth,
                    height: Constants.pillButtonHeight
                )
                .background(OMNIGlassBackground())
        }
        .buttonStyle(.plain)
        .help("Remember what's on screen")
    }

    private var askButton: some View {
        Button(action: { controller.expandToAsk() }) {
            HStack(spacing: OMNITheme.spacingXS) {
                ZStack(alignment: .topTrailing) {
                    Image(systemName: "brain.head.profile")
                        .font(.system(size: 13))
                        .foregroundStyle(OMNITheme.accent)
                    if hasRecentActivity {
                        PulsingDot(color: OMNITheme.green)
                            .offset(x: 3, y: -2)
                    }
                }
                Text("Ask OMNI")
                    .font(OMNITheme.label)
                    .foregroundStyle(OMNITheme.adaptiveTextPrimary(for: colorScheme))
                    .lineLimit(1)
            }
            .frame(
                width: Constants.pillAskButtonWidth,
                height: Constants.pillButtonHeight
            )
            .background(OMNIGlassBackground())
        }
        .buttonStyle(.plain)
        .help("Open chat with your memory")
    }

    private var micButton: some View {
        Button(action: { controller.toggleMicRecording() }) {
            ZStack {
                if controller.isRecording {
                    PulsingDot(color: OMNITheme.red)
                        .frame(width: 8, height: 8)
                } else {
                    Image(systemName: "mic.fill")
                        .font(.system(size: 11, weight: .medium))
                        .foregroundStyle(OMNITheme.accent)
                }
            }
            .frame(
                width: Constants.pillMicButtonWidth,
                height: Constants.pillButtonHeight
            )
            .background(
                Capsule(style: .continuous)
                    .fill(controller.isRecording
                        ? OMNITheme.red.opacity(0.18)
                        : Color.clear)
                    .background(OMNIGlassBackground())
                    .clipShape(Capsule(style: .continuous))
            )
        }
        .buttonStyle(.plain)
        .help(controller.isRecording ? "Stop recording" : "Record voice (or hold Fn)")
    }

    @ViewBuilder
    private var processingContent: some View {
        ProgressView()
            .controlSize(.mini)
            .scaleEffect(0.8)
        Text("Processing...")
            .font(OMNITheme.small)
            .foregroundStyle(OMNITheme.textSecondary)
        Spacer()
    }

    @ViewBuilder
    private func confirmationContent(_ text: String) -> some View {
        Image(systemName: "checkmark.circle.fill")
            .font(.system(size: 13))
            .foregroundStyle(OMNITheme.green)
        Text(text)
            .font(OMNITheme.small)
            .foregroundStyle(OMNITheme.adaptiveTextPrimary(for: colorScheme))
            .lineLimit(1)
        Spacer()
    }

    private var hasRecentActivity: Bool {
        guard let first = controller.feedItems.first else { return false }
        return Date().timeIntervalSince(first.timestamp) < 30
    }

    // MARK: - Expanded Card

    private var expandedCard: some View {
        VStack(spacing: 0) {
            cardHeader
            cardDivider
            cardContent
            cardDivider
            inputBar
        }
        .background(OMNIGlassBackground(radius: Constants.pillExpandedRadius))
        .clipShape(RoundedRectangle(cornerRadius: Constants.pillExpandedRadius))
        .shadow(color: OMNITheme.adaptiveShadow(for: colorScheme), radius: 20, y: 4)
        .padding(Constants.pillBottomInset)
        .onExitCommand {
            if false {
                return
            }
            controller.collapse()
            inputText = ""
        }
        .onKeyPress(phases: .down) { press in
            // Cmd+V: paste images as attachments
            if press.modifiers.contains(.command),
               press.characters == "v",
               !isInterviewMode {
                if controller.pasteFromClipboard() {
                    return .handled
                }
            }
            return .ignored
        }
    }

    // MARK: - Card Header

    private var cardHeader: some View {
        VStack(spacing: 0) {
            HStack(spacing: OMNITheme.spacingS) {
                // Feed / Ask tab switcher
                modeTab(label: "Feed", icon: "brain.head.profile", active: !controller.showAskMode) {
                    withAnimation(.easeOut(duration: 0.2)) { controller.showAskMode = false }
                }
                modeTab(label: "Ask", icon: "bubble.left.and.text.bubble.right", active: controller.showAskMode) {
                    withAnimation(.easeOut(duration: 0.2)) { controller.showAskMode = true }
                }

                Spacer()

                if controller.showAskMode && !controller.chatMessages.isEmpty {
                    Button(action: { controller.clearChat() }) {
                        Image(systemName: "arrow.counterclockwise")
                            .font(.system(size: 12))
                            .foregroundStyle(OMNITheme.textHint)
                    }
                    .buttonStyle(.plain)
                    .help("Clear chat")
                }
                Button(action: {
                    controller.collapse()
                    inputText = ""
                }) {
                    Image(systemName: "chevron.down.circle.fill")
                        .font(.system(size: 16))
                        .foregroundStyle(OMNITheme.textHint)
                        .symbolRenderingMode(.hierarchical)
                }
                .buttonStyle(.plain)
            }
            .padding(.horizontal, OMNITheme.spacingL)
            .frame(height: Constants.pillHeaderHeight)

            // (interview progress bar removed)
        }
    }

    private func modeTab(label: String, icon: String, active: Bool, action: @escaping () -> Void) -> some View {
        Button(action: action) {
            HStack(spacing: OMNITheme.spacingXS) {
                Image(systemName: icon)
                    .font(.system(size: 11))
                Text(label)
                    .font(OMNITheme.label)
            }
            .foregroundStyle(active
                ? OMNITheme.accent
                : OMNITheme.textHint)
            .padding(.horizontal, OMNITheme.spacingS)
            .padding(.vertical, OMNITheme.spacingXS)
            .background(
                active
                    ? OMNITheme.accentSubtle
                    : Color.clear
            )
            .clipShape(Capsule())
        }
        .buttonStyle(.plain)
    }

    // Interview progress bar removed (interview feature removed)

    // MARK: - Card Content (Feed, Ask, or Interview)

    @ViewBuilder
    private var cardContent: some View {
        if controller.showAskMode {
            chatContent
        } else {
            memoryFeed
        }
    }

    // MARK: - Memory Feed

    private var memoryFeed: some View {
        Group {
            if controller.feedItems.isEmpty {
                emptyFeedState
            } else {
                ScrollViewReader { proxy in
                    ScrollView {
                        LazyVStack(spacing: OMNITheme.spacingS) {
                            ForEach(controller.feedItems) { item in
                                feedItemRow(item)
                                    .id(item.id)
                                    .transition(
                                        .asymmetric(
                                            insertion: .opacity
                                                .combined(with: .scale(scale: 0.95, anchor: .top))
                                                .combined(with: .offset(y: -8)),
                                            removal: .opacity
                                        )
                                    )
                            }
                        }
                        .padding(.horizontal, OMNITheme.spacingM)
                        .padding(.vertical, OMNITheme.spacingS)
                    }
                    .onChange(of: controller.feedItems.first?.id) { _, _ in
                        if let first = controller.feedItems.first {
                            withAnimation(.easeOut(duration: 0.2)) {
                                proxy.scrollTo(first.id, anchor: .top)
                            }
                        }
                    }
                }
            }
        }
        .frame(maxHeight: .infinity)
    }

    private var emptyFeedState: some View {
        VStack(spacing: OMNITheme.spacingM) {
            Spacer()
            Image(systemName: "brain.head.profile")
                .font(.system(size: 36, weight: .ultraLight))
                .foregroundStyle(OMNITheme.textHint.opacity(0.5))
            Text("Your memories will appear here")
                .font(OMNITheme.small)
                .foregroundStyle(OMNITheme.textHint)
            Text("Type below, use voice (Fn), or drop a file")
                .font(OMNITheme.caption)
                .foregroundStyle(OMNITheme.textHint.opacity(0.7))
            Spacer()
        }
        .frame(maxWidth: .infinity)
    }

    private func feedItemRow(_ item: MemoryFeedItem) -> some View {
        FeedItemRowView(
            item: item,
            isItemExpanded: controller.expandedFeedItemId == item.id,
            onTap: {
                withAnimation(.easeOut(duration: 0.2)) {
                    if controller.expandedFeedItemId == item.id {
                        controller.expandedFeedItemId = nil
                    } else {
                        controller.expandedFeedItemId = item.id
                    }
                }
            },
            colorScheme: colorScheme
        )
    }

    // MARK: - Interview Content

    // MARK: - Chat Content (Ask Mode)

    private var chatContent: some View {
        Group {
            if controller.chatMessages.isEmpty {
                emptyChatState
            } else {
                ScrollViewReader { proxy in
                    ScrollView {
                        LazyVStack(spacing: OMNITheme.spacingS) {
                            ForEach(controller.chatMessages) { bubble in
                                chatBubbleView(bubble)
                                    .id(bubble.id)
                            }

                            if controller.isChatLoading {
                                chatLoadingIndicator
                                    .id("loading")
                            }
                        }
                        .padding(.horizontal, OMNITheme.spacingM)
                        .padding(.vertical, OMNITheme.spacingS)
                    }
                    .onChange(of: controller.chatMessages.count) { _, _ in
                        if let last = controller.chatMessages.last {
                            withAnimation(.easeOut(duration: 0.2)) {
                                proxy.scrollTo(last.id, anchor: .bottom)
                            }
                        }
                    }
                    .onChange(of: controller.isChatLoading) { _, loading in
                        if loading {
                            withAnimation(.easeOut(duration: 0.2)) {
                                proxy.scrollTo("loading", anchor: .bottom)
                            }
                        }
                    }
                }
            }
        }
        .frame(maxHeight: .infinity)
    }

    private var emptyChatState: some View {
        VStack(spacing: OMNITheme.spacingM) {
            Spacer()
            Image(systemName: "bubble.left.and.text.bubble.right")
                .font(.system(size: 36, weight: .ultraLight))
                .foregroundStyle(OMNITheme.textHint.opacity(0.5))
            Text("Talk to your memory")
                .font(OMNITheme.small)
                .foregroundStyle(OMNITheme.textHint)
            Text("Ask a question, or tell me what to remember")
                .font(OMNITheme.caption)
                .foregroundStyle(OMNITheme.textHint.opacity(0.7))
                .multilineTextAlignment(.center)
            Spacer()
        }
        .frame(maxWidth: .infinity)
    }

    @ViewBuilder
    private func chatBubbleView(_ bubble: ChatBubble) -> some View {
        if bubble.role == .user {
            HStack {
                Spacer(minLength: 60)
                Text(bubble.text)
                    .font(OMNITheme.small)
                    .foregroundStyle(.white)
                    .padding(.horizontal, OMNITheme.spacingM)
                    .padding(.vertical, OMNITheme.spacingS)
                    .background(
                        RoundedRectangle(cornerRadius: OMNITheme.radiusMedium)
                            .fill(OMNITheme.accent)
                    )
            }
        } else {
            VStack(alignment: .leading, spacing: OMNITheme.spacingXS) {
                HStack(alignment: .top, spacing: OMNITheme.spacingXS) {
                    if bubble.kind == .savedConfirmation {
                        Image(systemName: "checkmark.circle.fill")
                            .font(.system(size: 12))
                            .foregroundStyle(OMNITheme.green)
                            .padding(.top, 1)
                    } else if bubble.kind == .error {
                        Image(systemName: "exclamationmark.triangle.fill")
                            .font(.system(size: 12))
                            .foregroundStyle(OMNITheme.red)
                            .padding(.top, 1)
                    }
                    MarkdownText(bubble.text, color: OMNITheme.adaptiveTextPrimary(for: colorScheme))
                        .textSelection(.enabled)
                }

                if !bubble.sources.isEmpty {
                    HStack(spacing: OMNITheme.spacingXS) {
                        Image(systemName: bubble.kind == .savedConfirmation ? "tray.and.arrow.down" : "link")
                            .font(.system(size: 8))
                        Text(bubble.sources.map(\.title).joined(separator: " · "))
                            .lineLimit(1)
                    }
                    .font(OMNITheme.micro)
                    .foregroundStyle(OMNITheme.textHint)
                }
            }
            .padding(.horizontal, OMNITheme.spacingM)
            .padding(.vertical, OMNITheme.spacingS)
            .background(
                RoundedRectangle(cornerRadius: OMNITheme.radiusMedium)
                    .fill(bubble.kind == .savedConfirmation
                          ? OMNITheme.green.opacity(0.10)
                          : OMNITheme.adaptiveCardBg(for: colorScheme))
            )
            .frame(maxWidth: .infinity, alignment: .leading)
        }
    }

    private var chatLoadingIndicator: some View {
        HStack(spacing: OMNITheme.spacingXS) {
            ProgressView()
                .controlSize(.mini)
                .scaleEffect(0.8)
            Text("Thinking...")
                .font(OMNITheme.caption)
                .foregroundStyle(OMNITheme.textHint)
            Spacer()
        }
        .padding(.horizontal, OMNITheme.spacingM)
        .padding(.vertical, OMNITheme.spacingS)
    }

    // MARK: - Input Bar

    private var inputBar: some View {
        VStack(spacing: 0) {
            // Attachment chips (when files are staged)
            if !controller.attachments.isEmpty && !isInterviewMode {
                attachmentChips
            }

            HStack(alignment: .bottom, spacing: OMNITheme.spacingS) {
                // Action buttons (feed mode only)
                if !isInterviewMode && !controller.showAskMode {
                    actionButtons
                }

                // Text input
                TextField(
                    isInterviewMode ? "Your answer..." : (controller.showAskMode ? "Ask or tell me what to remember…" : "Capture a memory..."),
                    text: $inputText,
                    axis: .vertical
                )
                .lineLimit(1...6)
                .textFieldStyle(.plain)
                .font(OMNITheme.body)
                .foregroundStyle(OMNITheme.adaptiveTextPrimary(for: colorScheme))
                .focused($isTextFieldFocused)
                .onSubmit { handleSubmit() }
                .padding(.horizontal, OMNITheme.spacingM)
                .padding(.vertical, OMNITheme.spacingS)
                .background(
                    RoundedRectangle(cornerRadius: OMNITheme.radiusMedium)
                        .fill(OMNITheme.adaptiveInputBg(for: colorScheme))
                )

                // (skip button removed — interview feature removed)

                // Send button
                Button(action: { handleSubmit() }) {
                    Image(systemName: "arrow.up.circle.fill")
                        .font(.system(size: 24, weight: .light))
                        .foregroundStyle(canSubmit ? OMNITheme.accent : OMNITheme.textHint)
                        .scaleEffect(canSubmit ? 1.05 : 1.0)
                        .animation(.easeOut(duration: 0.15), value: canSubmit)
                }
                .buttonStyle(.plain)
                .disabled(!canSubmit)
            }
            .padding(.horizontal, OMNITheme.spacingM)
            .padding(.vertical, OMNITheme.spacingM)
        }
    }

    private var canSubmit: Bool {
        !trimmedInput.isEmpty || !controller.attachments.isEmpty
    }

    // MARK: - Attachment Chips

    private var attachmentChips: some View {
        ScrollView(.horizontal, showsIndicators: false) {
            HStack(spacing: OMNITheme.spacingS) {
                ForEach(controller.attachments) { attachment in
                    attachmentChip(attachment)
                        .transition(.asymmetric(
                            insertion: .scale(scale: 0.85).combined(with: .opacity),
                            removal: .scale(scale: 0.85).combined(with: .opacity)
                        ))
                }
            }
            .padding(.horizontal, OMNITheme.spacingM)
            .padding(.top, OMNITheme.spacingS)
        }
    }

    private func attachmentChip(_ attachment: PillAttachment) -> some View {
        AttachmentChipView(
            attachment: attachment,
            onRemove: { controller.removeAttachment(id: attachment.id) },
            colorScheme: colorScheme
        )
    }

    // MARK: - Action Buttons (fan-out)

    private var actionButtons: some View {
        ZStack(alignment: .bottom) {
            // Secondary buttons (visible when expanded)
            if showActionMenu {
                VStack(spacing: OMNITheme.spacingXS) {
                    actionButton(icon: "camera.viewfinder", label: "Screenshot") {
                        showActionMenu = false
                        controller.onScreenCapture?()
                    }
                    actionButton(icon: "doc.badge.plus", label: "File") {
                        showActionMenu = false
                        openFilePicker()
                    }
                }
                .transition(.opacity.combined(with: .offset(y: 8)))
                // Offset to position above the 22pt primary toggle + spacing
                .padding(.bottom, 36)
            }

            // Primary toggle button
            Button(action: {
                withAnimation(.spring(response: 0.25, dampingFraction: 0.75)) {
                    showActionMenu.toggle()
                }
            }) {
                Image(systemName: showActionMenu ? "xmark.circle.fill" : "plus.circle.fill")
                    .font(.system(size: 22, weight: .light))
                    .foregroundStyle(showActionMenu ? OMNITheme.textHint : OMNITheme.accent)
                    .rotationEffect(.degrees(showActionMenu ? 90 : 0))
                    .animation(.spring(response: 0.25, dampingFraction: 0.7), value: showActionMenu)
            }
            .buttonStyle(.plain)
        }
    }

    private func actionButton(icon: String, label: String, action: @escaping () -> Void) -> some View {
        Button(action: action) {
            HStack(spacing: OMNITheme.spacingXS) {
                Image(systemName: icon)
                    .font(.system(size: 11))
                Text(label)
                    .font(OMNITheme.caption)
            }
            .foregroundStyle(OMNITheme.adaptiveTextPrimary(for: colorScheme))
            .padding(.horizontal, OMNITheme.spacingS)
            .padding(.vertical, OMNITheme.spacingXS)
            .background(
                Capsule()
                    .fill(OMNITheme.adaptiveSurfaceBg(for: colorScheme))
                    .shadow(color: OMNITheme.adaptiveShadow(for: colorScheme), radius: 4, y: 2)
            )
        }
        .buttonStyle(.plain)
    }

    // MARK: - File Picker

    private func openFilePicker() {
        let panel = NSOpenPanel()
        panel.allowsMultipleSelection = true
        panel.canChooseDirectories = false
        panel.allowedContentTypes = PillAttachment.allowedTypes
        panel.begin { response in
            guard response == .OK else { return }
            for url in panel.urls {
                Task { @MainActor in
                    controller.addAttachment(url: url)
                }
            }
        }
    }

    // MARK: - Helpers

    private var isInterviewMode: Bool {
        return false
    }

    private var cardDivider: some View {
        Rectangle()
            .fill(OMNITheme.adaptiveDivider(for: colorScheme))
            .frame(height: 0.5)
    }

    private func handleSubmit() {
        if controller.showAskMode {
            guard !trimmedInput.isEmpty else { return }
            controller.submitChatQuestion(trimmedInput)
        } else {
            guard !trimmedInput.isEmpty || !controller.attachments.isEmpty else { return }
            controller.submitText(trimmedInput)
        }
        inputText = ""
    }

    // MARK: - Drop Overlay

    private var dropOverlay: some View {
        ZStack {
            RoundedRectangle(cornerRadius: controller.isExpanded
                ? Constants.pillExpandedRadius
                : OMNITheme.radiusLarge)
                .fill(OMNITheme.accent.opacity(0.08))
            RoundedRectangle(cornerRadius: controller.isExpanded
                ? Constants.pillExpandedRadius
                : OMNITheme.radiusLarge)
                .stroke(OMNITheme.accent, style: StrokeStyle(lineWidth: 2, dash: [6, 4]))

            VStack(spacing: OMNITheme.spacingS) {
                Image(systemName: "arrow.down.doc.fill")
                    .font(.system(size: 24))
                    .foregroundStyle(OMNITheme.accent)
                Text("Drop to remember")
                    .font(OMNITheme.label)
                    .foregroundStyle(OMNITheme.accent)
            }
        }
        .padding(controller.isExpanded ? Constants.pillBottomInset : 0)
        .allowsHitTesting(false)
    }

    // MARK: - Drag & Drop

    private func handleDrop(_ providers: [NSItemProvider]) -> Bool {
        var handled = false
        for provider in providers {
            if provider.hasItemConformingToTypeIdentifier(UTType.fileURL.identifier) {
                provider.loadItem(forTypeIdentifier: UTType.fileURL.identifier) { item, _ in
                    guard let data = item as? Data,
                          let url = URL(dataRepresentation: data, relativeTo: nil) else { return }
                    Task { @MainActor in
                        controller.addAttachment(url: url)
                    }
                }
                handled = true
            }
        }
        return handled
    }
}

// MARK: - Feed Item Row (separate struct for hover state)

private struct FeedItemRowView: View {
    let item: MemoryFeedItem
    let isItemExpanded: Bool
    let onTap: () -> Void
    let colorScheme: ColorScheme
    @State private var isHovered = false

    var body: some View {
        HStack(alignment: .top, spacing: OMNITheme.spacingS) {
            StatusIcon(status: item.status)
                .padding(.top, 2)

            VStack(alignment: .leading, spacing: 3) {
                Text(item.content)
                    .font(OMNITheme.small)
                    .foregroundStyle(OMNITheme.adaptiveTextPrimary(for: colorScheme))
                    .lineLimit(isItemExpanded ? nil : 2)
                    .multilineTextAlignment(.leading)

                HStack(spacing: 4) {
                    Image(systemName: item.sourceIcon)
                        .font(.system(size: 9))
                    Text(item.sourceLabel)
                        .font(OMNITheme.caption)
                    Text("·")
                    Text(item.relativeTime)
                        .font(OMNITheme.caption)
                }
                .foregroundStyle(OMNITheme.textHint)
            }

            Spacer()

            if item.content.count > Constants.feedItemTruncationThreshold {
                Image(systemName: isItemExpanded ? "chevron.up" : "chevron.down")
                    .font(.system(size: 9, weight: .medium))
                    .foregroundStyle(OMNITheme.textHint)
                    .padding(.top, 4)
            }
        }
        .padding(.horizontal, OMNITheme.spacingM)
        .padding(.vertical, OMNITheme.spacingS)
        .background(
            RoundedRectangle(cornerRadius: OMNITheme.radiusMedium)
                .fill(isHovered
                    ? OMNITheme.adaptiveCardHoverBg(for: colorScheme)
                    : OMNITheme.adaptiveCardBg(for: colorScheme))
        )
        .contentShape(Rectangle())
        .onHover { hovering in
            withAnimation(.easeOut(duration: 0.12)) { isHovered = hovering }
        }
        .onTapGesture(perform: onTap)
    }
}

// MARK: - Markdown Renderer
//
// Lightweight per-line markdown for chat bubbles. Handles the common Claude
// output: `**bold**`, `*italic*`, `` `code` ``, headings (`#`, `##`, `###`),
// list items, and `[[Wiki Links]]` (rendered as accent-colored plain text).
private struct MarkdownText: View {
    let raw: String
    let color: Color

    init(_ raw: String, color: Color) {
        self.raw = raw
        self.color = color
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 3) {
            ForEach(Array(lines.enumerated()), id: \.offset) { _, line in
                renderLine(line)
            }
        }
    }

    private var lines: [String] {
        raw.components(separatedBy: "\n")
    }

    @ViewBuilder
    private func renderLine(_ line: String) -> some View {
        if line.hasPrefix("### ") {
            Text(parseInline(String(line.dropFirst(4))))
                .font(.system(size: 12, weight: .semibold))
                .foregroundStyle(color)
                .padding(.top, 2)
        } else if line.hasPrefix("## ") {
            Text(parseInline(String(line.dropFirst(3))))
                .font(.system(size: 13, weight: .semibold))
                .foregroundStyle(color)
                .padding(.top, 4)
        } else if line.hasPrefix("# ") {
            Text(parseInline(String(line.dropFirst(2))))
                .font(.system(size: 14, weight: .bold))
                .foregroundStyle(color)
                .padding(.top, 4)
        } else if line.trimmingCharacters(in: .whitespaces).isEmpty {
            // Preserve paragraph breaks with a small spacer
            Spacer().frame(height: 2)
        } else {
            Text(parseInline(line))
                .font(OMNITheme.small)
                .foregroundStyle(color)
        }
    }

    private func parseInline(_ text: String) -> AttributedString {
        // Render [[Wiki Links]] as accent-colored bold inline.
        let withLinks = text.replacingOccurrences(
            of: #"\[\[([^\]]+)\]\]"#,
            with: "**$1**",
            options: .regularExpression
        )
        do {
            var attr = try AttributedString(
                markdown: withLinks,
                options: .init(interpretedSyntax: .inlineOnlyPreservingWhitespace)
            )
            // Tint inline code so it stands out against the bubble bg.
            for run in attr.runs where run.inlinePresentationIntent?.contains(.code) == true {
                attr[run.range].foregroundColor = OMNITheme.accent
            }
            return attr
        } catch {
            return AttributedString(text)
        }
    }
}

// MARK: - Attachment Chip (separate struct for hover state)

private struct AttachmentChipView: View {
    let attachment: PillAttachment
    let onRemove: () -> Void
    let colorScheme: ColorScheme
    @State private var isHovered = false

    var body: some View {
        HStack(spacing: OMNITheme.spacingXS) {
            if let thumbnail = attachment.thumbnail {
                Image(nsImage: thumbnail)
                    .resizable()
                    .frame(width: 20, height: 20)
                    .clipShape(RoundedRectangle(cornerRadius: 3))
            } else {
                Image(systemName: attachment.typeIcon)
                    .font(.system(size: 11))
                    .foregroundStyle(OMNITheme.accent)
                    .frame(width: 20, height: 20)
            }

            VStack(alignment: .leading, spacing: 0) {
                Text(attachment.filename)
                    .font(OMNITheme.caption)
                    .foregroundStyle(OMNITheme.adaptiveTextPrimary(for: colorScheme))
                    .lineLimit(1)
                Text(attachment.fileSizeLabel)
                    .font(.system(size: 9))
                    .foregroundStyle(OMNITheme.textHint)
            }

            // Remove button — visible on hover
            Button(action: onRemove) {
                Image(systemName: "xmark.circle.fill")
                    .font(.system(size: 12))
                    .foregroundStyle(isHovered ? OMNITheme.textSecondary : OMNITheme.textHint)
            }
            .buttonStyle(ScaleButtonStyle())
            .opacity(isHovered ? 1 : 0.5)
        }
        .padding(.horizontal, OMNITheme.spacingS)
        .padding(.vertical, OMNITheme.spacingXS)
        .background(
            RoundedRectangle(cornerRadius: OMNITheme.radiusSmall)
                .fill(isHovered
                    ? OMNITheme.adaptiveCardHoverBg(for: colorScheme)
                    : OMNITheme.adaptiveChipBg(for: colorScheme))
        )
        .onHover { hovering in
            withAnimation(.easeOut(duration: 0.12)) { isHovered = hovering }
        }
    }
}

