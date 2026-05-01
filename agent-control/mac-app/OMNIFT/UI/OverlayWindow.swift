import AppKit
import SwiftUI

// MARK: - Overlay State

enum OverlayState: Equatable {
    case idle
    case listening
    case processing
    case executingStep(step: Int, total: Int, description: String)
    case waiting(condition: String)
    case askingUser(question: String, options: [String])
    case conversing(message: String)
    case result(message: String)
    case error(message: String)

    var isInteractive: Bool {
        switch self {
        case .askingUser, .result: return true
        default: return false
        }
    }

    var shouldAutoDismiss: Bool {
        switch self {
        case .result, .error, .conversing: return true
        default: return false
        }
    }
}

// MARK: - Feedback State

enum FeedbackState: Equatable {
    case idle
    case showingQuestion
    case submitting
    case confirmed
    case failed(String)
}

// MARK: - Controller

@MainActor
final class OverlayWindowController: ObservableObject {
    @Published var transcriptionText = ""
    @Published private(set) var state: OverlayState = .idle
    @Published var isVisible = false
    @Published var feedbackState: FeedbackState = .idle
    @Published var currentExecutionId: Int?

    /// Backend client for feedback API calls
    var backendClient: BackendClient?

    /// Callback for ask_user answers. Set internally by showAskUser().
    private var onUserAnswer: ((String) -> Void)?

    private var window: NSPanel?
    private var dismissTask: Task<Void, Never>?

    // MARK: - Public API

    func showListening() {
        transcriptionText = ""
        transition(to: .listening)
        showWindow()
    }

    func showProcessing() {
        transition(to: .processing)
    }

    func showStep(step: Int, total: Int, description: String) {
        transition(to: .executingStep(step: step, total: total, description: description))
        showWindow()
    }

    func showWaiting(condition: String) {
        transition(to: .waiting(condition: condition))
    }

    func showAskUser(question: String, options: [String]?, onAnswer: @escaping (String) -> Void) {
        self.onUserAnswer = onAnswer
        let opts = options ?? ["Yes", "No"]
        transition(to: .askingUser(question: question, options: opts))
        showWindow()
    }

    func showConversation(_ message: String) {
        transcriptionText = ""
        feedbackState = .idle
        currentExecutionId = nil
        transition(to: .conversing(message: message))
        showWindow()
        scheduleDismiss(delay: Constants.overlayConversationDismissDelay)
    }

    func showResult(transcription: String, result: String, executionId: Int? = nil) {
        transcriptionText = transcription
        currentExecutionId = executionId
        feedbackState = .idle
        transition(to: .result(message: result))
        scheduleDismiss()
    }

    func showError(_ message: String) {
        transcriptionText = ""
        transition(to: .error(message: message))
        scheduleDismiss()
    }

    func hide() {
        dismissTask?.cancel()
        window?.orderOut(nil)
        isVisible = false
        transition(to: .idle)
        feedbackState = .idle
        currentExecutionId = nil
        // Resume any pending ask_user continuation before clearing
        onUserAnswer?("Cancel")
        onUserAnswer = nil
    }

    /// Called when user taps an option in the ask_user overlay.
    func selectAnswer(_ answer: String) {
        let callback = onUserAnswer
        onUserAnswer = nil
        callback?(answer)
        transition(to: .processing)
    }

    func showFeedbackQuestion() {
        dismissTask?.cancel()
        feedbackState = .showingQuestion
    }

    func submitFeedback(_ failureType: String) {
        guard let execId = currentExecutionId else { return }
        feedbackState = .submitting

        Task { [weak self] in
            guard let self else { return }
            if let client = self.backendClient {
                let sent = await client.submitFeedback(executionId: execId, failureType: failureType)
                if sent {
                    self.feedbackState = .confirmed
                } else {
                    // Queue for retry
                    FeedbackQueue.enqueue(PendingFeedback(
                        executionId: execId, failureType: failureType,
                        skillName: nil, timestamp: Date()
                    ))
                    self.feedbackState = .confirmed
                }
            } else {
                self.feedbackState = .failed("Backend unavailable")
            }
            // Auto-dismiss after confirmation
            try? await Task.sleep(for: .seconds(1.5))
            self.feedbackState = .idle
            self.scheduleDismiss()
        }
    }

    // MARK: - Private

    private func transition(to newState: OverlayState) {
        state = newState
        // Toggle mouse events for interactive states
        window?.ignoresMouseEvents = !newState.isInteractive
    }

    private func showWindow() {
        if window == nil { createWindow() }
        dismissTask?.cancel()
        window?.orderFront(nil)
        isVisible = true
    }

    private func scheduleDismiss(delay: TimeInterval = Constants.overlayDismissDelay) {
        dismissTask?.cancel()
        dismissTask = Task { @MainActor [weak self] in
            try? await Task.sleep(for: .seconds(delay))
            self?.hide()
        }
    }

    private func createWindow() {
        guard let screen = NSScreen.main else { return }

        let screenFrame = screen.visibleFrame
        let width = min(screenFrame.width - (Constants.overlayPadding * 2), Constants.overlayMaxWidth)
        let x = screenFrame.origin.x + (screenFrame.width - width) / 2
        let y = screenFrame.origin.y + Constants.overlayPadding

        let hostingView = NSHostingView(rootView: OverlayContentView(controller: self))

        let panel = NSPanel(
            contentRect: NSRect(x: x, y: y, width: width, height: Constants.overlayMinHeight),
            styleMask: [.borderless, .nonactivatingPanel],
            backing: .buffered,
            defer: false
        )
        panel.level = .floating
        panel.isOpaque = false
        panel.backgroundColor = .clear
        panel.hasShadow = true
        panel.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary]
        panel.ignoresMouseEvents = true
        panel.contentView = hostingView

        self.window = panel
    }

    /// Resize the panel to fit its content, anchored to the bottom of the screen.
    fileprivate func resizeToFit() {
        guard let panel = window, let hostingView = panel.contentView as? NSHostingView<OverlayContentView>,
              let screen = NSScreen.main else { return }

        let fittingSize = hostingView.fittingSize
        let screenFrame = screen.visibleFrame
        let width = panel.frame.width
        let height = min(max(fittingSize.height, Constants.overlayMinHeight), Constants.overlayMaxHeight)
        let x = panel.frame.origin.x
        let y = screenFrame.origin.y + Constants.overlayPadding

        panel.setFrame(NSRect(x: x, y: y, width: width, height: height), display: true, animate: true)
    }
}

// MARK: - SwiftUI View

private struct OverlayContentView: View {
    @ObservedObject var controller: OverlayWindowController

    var body: some View {
        VStack(spacing: 8) {
            // Transcription text (shown when we have it)
            if !controller.transcriptionText.isEmpty {
                Text(controller.transcriptionText)
                    .font(.omniDisplay(15, weight: .medium))
                    .foregroundStyle(.white)
                    .lineLimit(4)
                    .fixedSize(horizontal: false, vertical: true)
            }

            // State-specific content
            stateView
        }
        .padding(.horizontal, 24)
        .padding(.vertical, 14)
        .frame(maxWidth: .infinity)
        .background(
            ZStack {
                RoundedRectangle(cornerRadius: Constants.overlayCornerRadius)
                    .fill(.ultraThinMaterial)
                    .environment(\.colorScheme, .dark)
                RoundedRectangle(cornerRadius: Constants.overlayCornerRadius)
                    .fill(Color.night.opacity(0.3))
                RoundedRectangle(cornerRadius: Constants.overlayCornerRadius)
                    .strokeBorder(Color.warmth.opacity(0.15), lineWidth: 1)
            }
        )
        .frame(maxHeight: Constants.overlayMaxHeight)
        .animation(.easeInOut(duration: 0.2), value: controller.state)
        .onChange(of: controller.state) { _ in
            controller.resizeToFit()
        }
        .onChange(of: controller.feedbackState) { _ in
            controller.resizeToFit()
        }
    }

    @ViewBuilder
    private var stateView: some View {
        switch controller.state {
        case .idle:
            EmptyView()

        case .listening:
            HStack(spacing: 8) {
                WarmthPulsingDot()
                Text("Listening...")
                    .font(.omniBody(13))
                    .foregroundStyle(.white.opacity(0.7))
            }

        case .processing:
            HStack(spacing: 8) {
                ProgressView()
                    .controlSize(.small)
                    .tint(Color.warmthLight)
                Text("Planning...")
                    .font(.omniBody(13))
                    .foregroundStyle(.white.opacity(0.7))
            }

        case .executingStep(let step, let total, let description):
            VStack(spacing: 6) {
                HStack(spacing: 8) {
                    ProgressView()
                        .controlSize(.small)
                        .tint(Color.warmthLight)
                    Text(description)
                        .font(.omniBody(13))
                        .foregroundStyle(.white.opacity(0.9))
                        .lineLimit(2)
                    Spacer()
                    Text("\(step)/\(total)")
                        .font(.omniBody(11, weight: .medium))
                        .foregroundStyle(.white.opacity(0.5))
                }

                // Progress bar
                GeometryReader { geo in
                    ZStack(alignment: .leading) {
                        RoundedRectangle(cornerRadius: 2)
                            .fill(Color.warmth.opacity(0.2))
                        RoundedRectangle(cornerRadius: 2)
                            .fill(Color.warmthLight)
                            .frame(width: total > 0
                                ? geo.size.width * CGFloat(step) / CGFloat(total)
                                : 0)
                    }
                }
                .frame(height: 3)
            }

        case .waiting(let condition):
            HStack(spacing: 8) {
                ProgressView()
                    .controlSize(.small)
                    .tint(Color.warmthLight)
                Text("Waiting: \(condition)")
                    .font(.omniBody(13))
                    .foregroundStyle(.white.opacity(0.7))
                    .lineLimit(2)
            }

        case .askingUser(let question, let options):
            VStack(spacing: 10) {
                Text(question)
                    .font(.omniBody(14, weight: .medium))
                    .foregroundStyle(.white)
                    .multilineTextAlignment(.center)
                    .fixedSize(horizontal: false, vertical: true)

                WrappingHStack(spacing: 8) {
                    ForEach(options.prefix(Constants.maxAskUserOptions), id: \.self) { option in
                        Button(action: { controller.selectAnswer(option) }) {
                            Text(option)
                                .font(.omniBody(12, weight: .medium))
                                .foregroundStyle(.white)
                                .lineLimit(2)
                                .fixedSize(horizontal: false, vertical: true)
                                .padding(.horizontal, 12)
                                .padding(.vertical, 6)
                                .background(
                                    RoundedRectangle(cornerRadius: 8)
                                        .fill(Color.warmth.opacity(0.3))
                                )
                        }
                        .buttonStyle(.plain)
                    }
                }
            }

        case .conversing(let message):
            Text(message)
                .font(.omniBody(13))
                .foregroundStyle(.white.opacity(0.7))
                .fixedSize(horizontal: false, vertical: true)

        case .result(let message):
            VStack(spacing: 8) {
                HStack(alignment: .top) {
                    Text(message)
                        .font(.omniBody(13))
                        .foregroundStyle(.white.opacity(0.7))
                        .fixedSize(horizontal: false, vertical: true)

                    Spacer()

                    if controller.currentExecutionId != nil {
                        HStack(spacing: 12) {
                            Image(systemName: "hand.thumbsup")
                                .font(.system(size: 14))
                                .foregroundStyle(Color.warmthLight.opacity(0.5))

                            Button(action: {
                                if controller.feedbackState == .idle {
                                    controller.showFeedbackQuestion()
                                }
                            }) {
                                Image(systemName: controller.feedbackState == .confirmed
                                    ? "hand.thumbsdown.fill"
                                    : "hand.thumbsdown")
                                    .font(.system(size: 14))
                                    .foregroundStyle(controller.feedbackState == .confirmed
                                        ? Color.warmthLight
                                        : Color.warmthLight.opacity(0.5))
                            }
                            .buttonStyle(.plain)
                            .disabled(controller.feedbackState == .confirmed)
                        }
                    }
                }

                // Feedback sheet (inline, compact)
                if controller.feedbackState == .showingQuestion {
                    FeedbackQuestionView(controller: controller)
                        .transition(.opacity.combined(with: .move(edge: .bottom)))
                } else if controller.feedbackState == .confirmed {
                    Text("Got it, I'll do better")
                        .font(.omniBody(12))
                        .foregroundStyle(Color.warmthLight.opacity(0.6))
                        .transition(.opacity)
                } else if case .failed = controller.feedbackState {
                    Text("Couldn't save feedback")
                        .font(.omniBody(11))
                        .foregroundStyle(.white.opacity(0.3))
                        .transition(.opacity)
                }
            }
            .animation(.easeInOut(duration: 0.2), value: controller.feedbackState)

        case .error(let message):
            HStack(spacing: 6) {
                Image(systemName: "exclamationmark.triangle.fill")
                    .font(.system(size: 12))
                    .foregroundStyle(Color.berry)
                Text(message)
                    .font(.omniBody(13))
                    .foregroundStyle(.white.opacity(0.7))
                    .lineLimit(2)
            }
        }
    }
}

// MARK: - Feedback Question View

private struct FeedbackQuestionView: View {
    @ObservedObject var controller: OverlayWindowController

    private let options: [(label: String, type: String)] = [
        ("Wrong app", "wrong_app"),
        ("Wrong action", "wrong_action"),
        ("Wrong content", "wrong_content"),
        ("Ignored preference", "ignored_preference"),
    ]

    var body: some View {
        VStack(spacing: 8) {
            Text("What went wrong?")
                .font(.omniBody(12, weight: .medium))
                .foregroundStyle(.white.opacity(0.6))

            HStack(spacing: 6) {
                ForEach(options, id: \.type) { option in
                    Button(action: { controller.submitFeedback(option.type) }) {
                        Text(option.label)
                            .font(.omniBody(11, weight: .medium))
                            .foregroundStyle(.white)
                            .lineLimit(1)
                            .padding(.horizontal, 10)
                            .padding(.vertical, 5)
                            .background(
                                RoundedRectangle(cornerRadius: 8)
                                    .fill(Color.warmth.opacity(0.25))
                            )
                    }
                    .buttonStyle(.plain)
                }
            }
        }
        .padding(.top, 4)
    }
}

// MARK: - Wrapping HStack (Flow Layout)

private struct WrappingHStack: Layout {
    var spacing: CGFloat = 8

    func sizeThatFits(proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) -> CGSize {
        let rows = computeRows(proposal: proposal, subviews: subviews)
        guard !rows.isEmpty else { return .zero }
        let height = rows.reduce(CGFloat(0)) { $0 + $1.height } + CGFloat(rows.count - 1) * spacing
        return CGSize(width: proposal.width ?? 0, height: height)
    }

    func placeSubviews(in bounds: CGRect, proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) {
        let rows = computeRows(proposal: proposal, subviews: subviews)
        var y = bounds.minY
        for row in rows {
            // Center the row horizontally
            let totalWidth = row.widths.reduce(0, +) + CGFloat(row.widths.count - 1) * spacing
            var x = bounds.minX + (bounds.width - totalWidth) / 2
            for index in row.indices {
                let size = subviews[index].sizeThatFits(.unspecified)
                subviews[index].place(at: CGPoint(x: x, y: y), proposal: .unspecified)
                x += size.width + spacing
            }
            y += row.height + spacing
        }
    }

    private struct Row {
        var indices: [Int]
        var widths: [CGFloat]
        var height: CGFloat
    }

    private func computeRows(proposal: ProposedViewSize, subviews: Subviews) -> [Row] {
        let maxWidth = proposal.width ?? .infinity
        var rows: [Row] = []
        var currentRow = Row(indices: [], widths: [], height: 0)
        var currentWidth: CGFloat = 0

        for (index, subview) in subviews.enumerated() {
            let size = subview.sizeThatFits(.unspecified)
            let neededWidth = currentRow.indices.isEmpty ? size.width : size.width + spacing
            if currentWidth + neededWidth > maxWidth && !currentRow.indices.isEmpty {
                rows.append(currentRow)
                currentRow = Row(indices: [], widths: [], height: 0)
                currentWidth = 0
            }
            currentRow.indices.append(index)
            currentRow.widths.append(size.width)
            currentRow.height = max(currentRow.height, size.height)
            currentWidth += currentRow.indices.count == 1 ? size.width : size.width + spacing
        }
        if !currentRow.indices.isEmpty { rows.append(currentRow) }
        return rows
    }
}

// MARK: - Pulsing Dot (Listening Indicator)

private struct WarmthPulsingDot: View {
    @State private var isPulsing = false

    var body: some View {
        Circle()
            .fill(Color.warmth)
            .frame(width: 8, height: 8)
            .scaleEffect(isPulsing ? 1.3 : 1.0)
            .opacity(isPulsing ? 0.6 : 1.0)
            .animation(.easeInOut(duration: 0.8).repeatForever(autoreverses: true), value: isPulsing)
            .onAppear { isPulsing = true }
    }
}
