import AppKit
import CryptoKit
import Foundation

/// WebSocket client for the OMNI-FT cognitive loop.
///
/// Protocol: Backend thinks AND acts. Mac app is a thin UI layer:
/// - Receives step_update messages for overlay progress
/// - Handles ask_user dialogs for user interaction
/// - Handles observe/wait_for for screen capture when backend requests it
/// - Displays done/failed results
///
/// The backend executes ALL actions locally (same as HTTP flow).
/// This eliminates the per-action round-trip overhead.
@MainActor
final class AgentWebSocket: ObservableObject {

    // MARK: - Published State

    @Published private(set) var isConnected = false
    @Published private(set) var currentTaskId: String?
    @Published private(set) var currentStep: String?

    // MARK: - Dependencies

    private let peekaboo = PeekabooExecutor()
    private lazy var screenAnalyzer = ScreenAnalyzer()

    // MARK: - Connection State

    private let baseURL: String
    private var webSocketTask: URLSessionWebSocketTask?
    private var heartbeatTask: Task<Void, Never>?
    private var receiveTask: Task<Void, Never>?
    private var wakeObserver: Any?
    private var connectionTimeoutTask: Task<Void, Never>?
    private var authToken: String?
    private var reconnectAttempts = 0
    private static let maxReconnectAttempts = 5
    private var lastTaskId: String?
    private var lastScreenshotHash: String?
    private var conversationHandled = false

    /// Transcript of the current task (for pairing with conversation reply).
    private var pendingTranscript: String?

    /// Last conversational exchange for context carryover.
    /// Cleared after 60s or after being consumed by the next task.
    private var lastExchange: (userInput: String, omniReply: String, timestamp: Date)?

    /// Callback invoked per-action for overlay updates.
    /// Parameters: (step description, is final message)
    var onStepUpdate: ((String, Bool) -> Void)?

    /// Callback for task completion.
    /// Parameters: (success, message)
    var onTaskComplete: ((Bool, String) -> Void)?

    /// Callback for ask_user questions — shows in overlay instead of NSAlert.
    /// Parameters: (question, options, answer callback)
    var onAskUser: ((String, [String]?, @escaping (String) -> Void) -> Void)?

    /// Callback for narration text — spoken aloud via TTS for accessibility.
    var onNarration: ((String) -> Void)?

    /// Callback for conversational replies (fire-and-forget, not blocking like ask_user).
    var onConversation: ((String) -> Void)?

    init(baseURL: String = "http://localhost:8000") {
        self.baseURL = baseURL
    }

    // MARK: - Connection Lifecycle

    func connect(authToken: String? = nil) {
        if let token = authToken { self.authToken = token }
        guard webSocketTask == nil else { return }

        let wsURL = baseURL
            .replacingOccurrences(of: "http://", with: "ws://")
            .replacingOccurrences(of: "https://", with: "wss://")
        guard let url = URL(string: "\(wsURL)/ws/agent") else {
            AppLogger.network.error("Invalid WebSocket URL")
            return
        }

        let task = URLSession.shared.webSocketTask(with: url)
        task.resume()

        self.webSocketTask = task
        self.reconnectAttempts = 0
        AppLogger.network.info("Agent WebSocket connecting to \(url.absoluteString)")

        startReceiveLoop()
        startHeartbeat()
        observeSystemWake()

        // Send auth token as first message (not in URL to avoid log exposure)
        if let token = self.authToken {
            Task {
                await sendJSON(["type": "auth", "token": token])
            }
        }

        // Verify connection by sending a heartbeat — isConnected set on ack.
        // If no ack within 5s, mark as disconnected.
        connectionTimeoutTask?.cancel()
        connectionTimeoutTask = Task { [weak self] in
            guard let self else { return }
            await self.sendJSON(["type": "heartbeat"])
            try? await Task.sleep(for: .seconds(5))
            guard !Task.isCancelled, !self.isConnected else { return }
            AppLogger.network.warning("Connection timeout — no heartbeat ack within 5s")
            await self.handleDisconnect()
        }
    }

    func disconnect() {
        connectionTimeoutTask?.cancel()
        connectionTimeoutTask = nil
        heartbeatTask?.cancel()
        heartbeatTask = nil
        receiveTask?.cancel()
        receiveTask = nil
        removeWakeObserver()
        webSocketTask?.cancel(with: .normalClosure, reason: nil)
        webSocketTask = nil
        isConnected = false
        currentTaskId = nil
        currentStep = nil
        AppLogger.network.info("Agent WebSocket disconnected")
    }

    // MARK: - Send Task

    /// Start a new cognitive loop task.
    /// Returns immediately — results come asynchronously via callbacks.
    func startTask(
        transcript: String,
        activeApp: String,
        browserURL: String?,
        screenshotBase64: String?,
        domSnapshot: String? = nil,
        authToken: String? = nil
    ) async {
        // Update stored token if a fresh one is provided
        if let token = authToken { self.authToken = token }

        guard isConnected, webSocketTask != nil else {
            await connectAndRetry(
                transcript: transcript,
                activeApp: activeApp,
                browserURL: browserURL,
                screenshotBase64: screenshotBase64,
                domSnapshot: domSnapshot
            )
            return
        }

        // Store transcript for pairing with conversation reply
        pendingTranscript = transcript

        // Build transcript with prior conversation context if recent (within 60s)
        var effectiveTranscript = transcript
        if let exchange = lastExchange,
           Date().timeIntervalSince(exchange.timestamp) < 60 {
            effectiveTranscript = """
            [Previous exchange]
            User: \(exchange.userInput)
            OMNI: \(exchange.omniReply)

            [New input]
            \(transcript)
            """
            lastExchange = nil  // Consume — one-shot context
        }

        let context: [String: Any?] = [
            "active_app": activeApp,
            "browser_url": browserURL,
            "screenshot_b64": screenshotBase64,
            "dom_snapshot": domSnapshot,
        ]

        var message: [String: Any] = [
            "type": "start_task",
            "transcript": effectiveTranscript,
            "context": context.compactMapValues { $0 },
        ]

        // Include fresh auth token with each task so the backend
        // always has a valid JWT, even if the original one expired.
        if let token = self.authToken {
            message["auth_token"] = token
        }

        await sendJSON(message)
    }

    /// Cancel the currently running task.
    func cancelTask() async {
        guard let taskId = currentTaskId else { return }
        let message: [String: Any] = [
            "type": "cancel_task",
            "task_id": taskId,
        ]
        await sendJSON(message)
        currentTaskId = nil
        currentStep = nil
    }

    // MARK: - Receive Loop

    private func startReceiveLoop() {
        receiveTask?.cancel()
        receiveTask = Task { [weak self] in
            guard let self else { return }
            while !Task.isCancelled {
                do {
                    guard let ws = self.webSocketTask else { break }
                    let message = try await ws.receive()
                    switch message {
                    case .string(let text):
                        await self.handleMessage(text)
                    case .data(let data):
                        if let text = String(data: data, encoding: .utf8) {
                            await self.handleMessage(text)
                        }
                    @unknown default:
                        break
                    }
                } catch {
                    if !Task.isCancelled {
                        AppLogger.network.error("WebSocket receive error: \(error.localizedDescription)")
                        await self.handleDisconnect()
                    }
                    break
                }
            }
        }
    }

    private func handleMessage(_ text: String) async {
        guard let data = text.data(using: .utf8),
              let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              let type = json["type"] as? String else {
            AppLogger.network.warning("Invalid WebSocket message received")
            return
        }

        let taskId = json["task_id"] as? String

        switch type {
        case "task_started":
            currentTaskId = taskId
            lastTaskId = taskId
            conversationHandled = false
            currentStep = "Planning..."
            onStepUpdate?("Planning...", false)
            AppLogger.network.info("Task started: \(taskId ?? "?")")

        case "step_update":
            let step = json["step"] as? Int ?? 0
            let description = String((json["description"] as? String ?? "Working...").prefix(200))
            currentStep = description
            onStepUpdate?(description, false)
            AppLogger.command.info("Step \(step): \(description)")

        case "narration":
            let text = json["text"] as? String ?? ""
            if !text.isEmpty {
                onNarration?(text)
            }

        case "conversation":
            let message = json["message"] as? String ?? ""
            if !message.isEmpty {
                currentStep = message
                conversationHandled = true
                // Store exchange for context carryover to next task
                if let lastTranscript = pendingTranscript {
                    lastExchange = (userInput: lastTranscript, omniReply: message, timestamp: Date())
                }
                onConversation?(message)
                AppLogger.network.info("Conversation: \(message)")
            }

        case "observe":
            await handleObserve(json)

        case "wait_for":
            await handleWaitFor(json)

        case "ask_user":
            await handleAskUser(json)

        case "done":
            let message = json["message"] as? String ?? "Task completed"
            currentStep = message
            currentTaskId = nil
            // If conversation already showed its reply, don't overwrite with done
            if conversationHandled {
                conversationHandled = false
                AppLogger.network.info("Task done (conversation already shown): \(message)")
            } else {
                onStepUpdate?(message, true)
                onTaskComplete?(true, message)
                AppLogger.network.info("Task done: \(message)")
            }

        case "failed":
            let reason = json["reason"] as? String ?? "Task failed"
            currentStep = reason
            currentTaskId = nil
            onStepUpdate?(reason, true)
            onTaskComplete?(false, reason)
            AppLogger.network.warning("Task failed: \(reason)")

        case "error":
            let error = json["error"] as? String ?? "Unknown error"
            AppLogger.network.error("Server error: \(error)")
            onStepUpdate?("Error: \(error)", true)
            onTaskComplete?(false, error)

        case "heartbeat_ack":
            if !isConnected {
                isConnected = true
                AppLogger.network.info("Agent WebSocket connected")
            }

        default:
            AppLogger.network.warning("Unknown message type: \(type)")
        }
    }

    // MARK: - Observation Handling

    private func handleObserve(_ json: [String: Any]) async {
        guard let taskId = json["task_id"] as? String,
              taskId == currentTaskId else { return }

        currentStep = "Observing screen..."
        onStepUpdate?("Observing screen...", false)

        let observation = await captureObservation(success: true, message: "Screen captured")
        let response: [String: Any] = [
            "type": "observation",
            "task_id": taskId,
            "observation": observation,
        ]
        await sendJSON(response)
    }

    private func handleWaitFor(_ json: [String: Any]) async {
        guard let taskId = json["task_id"] as? String,
              taskId == currentTaskId else { return }
        let condition = json["condition"] as? String ?? "condition"
        let pollIntervalMs = min(max(json["poll_interval_ms"] as? Int ?? 2_000, 500), 30_000)

        currentStep = "Waiting: \(condition)"
        onStepUpdate?("Waiting: \(condition)", false)

        // Wait one poll interval, then send a single observation.
        // The backend evaluates the condition and either sends another
        // wait_for (keep polling) or proceeds to the next decision.
        try? await Task.sleep(for: .milliseconds(pollIntervalMs))
        guard !Task.isCancelled, currentTaskId != nil else { return }

        let observation = await captureObservation(success: true, message: "Poll for: \(condition)")
        let response: [String: Any] = [
            "type": "observation",
            "task_id": taskId,
            "observation": observation,
        ]
        await sendJSON(response)
    }

    private func handleAskUser(_ json: [String: Any]) async {
        guard let taskId = json["task_id"] as? String else { return }
        let question = String((json["question"] as? String ?? "Please confirm").prefix(300))
        let options: [String]? = (json["options"] as? [String])?
            .prefix(Constants.maxAskUserOptions)
            .map { String($0.prefix(60)) }

        currentStep = "Question: \(question)"
        onStepUpdate?("Question: \(question)", false)

        // Prefer overlay callback (non-blocking, styled). Fall back to NSAlert.
        let answer: String
        if let onAskUser {
            answer = await withCheckedContinuation { continuation in
                onAskUser(question, options) { selectedAnswer in
                    continuation.resume(returning: selectedAnswer)
                }
            }
        } else {
            answer = await showUserDialog(question: question, options: options)
        }

        let response: [String: Any] = [
            "type": "user_reply",
            "task_id": taskId,
            "answer": answer,
        ]
        await sendJSON(response)
    }

    // MARK: - Observation Capture

    private func captureObservation(
        success: Bool,
        message: String
    ) async -> [String: Any] {
        let activeApp = screenAnalyzer.getActiveApp() ?? "Unknown"
        let browserURL = screenAnalyzer.getBrowserURL()
        let windowTitle = NSWorkspace.shared.frontmostApplication?.localizedName

        var observation: [String: Any] = [
            "success": success,
            "message": String(message.prefix(3000)),
            "active_app": activeApp,
        ]

        if let title = windowTitle {
            observation["window_title"] = title
        }

        if let url = browserURL {
            observation["browser_url"] = String(url.prefix(2000))
        }

        if let screenshot = await screenAnalyzer.captureScreenBase64() {
            observation["screenshot_b64"] = screenshot

            let hash = computeScreenshotHash(screenshot)
            observation["changed"] = (hash != lastScreenshotHash)
            lastScreenshotHash = hash
        }

        // Capture AX snapshot via Peekaboo for the current app
        if let axSnapshot = await captureAXSnapshot(app: activeApp) {
            observation["dom_snapshot"] = axSnapshot
        }

        return observation
    }

    private func captureAXSnapshot(app: String) async -> String? {
        do {
            let snapshot = try await peekaboo.see(app: app)
            guard let uiMap = snapshot.uiMap else { return nil }
            return String(uiMap.prefix(8000))
        } catch {
            AppLogger.command.info("AX snapshot failed (non-critical): \(error.localizedDescription)")
            return nil
        }
    }

    /// SHA256 hash of screenshot base64 to detect visual changes between observations.
    private func computeScreenshotHash(_ base64: String) -> String {
        let data = Data(base64.utf8)
        let digest = SHA256.hash(data: data)
        return digest.prefix(8).map { String(format: "%02x", $0) }.joined()
    }

    // MARK: - User Dialog

    private func showUserDialog(question: String, options: [String]?) async -> String {
        let alert = NSAlert()
        alert.messageText = "OMNI-FT needs your input:"
        alert.informativeText = String(question.prefix(500))
        alert.alertStyle = .informational

        if let options, !options.isEmpty {
            for option in options.prefix(Constants.maxAskUserOptions) {
                alert.addButton(withTitle: String(option.prefix(60)))
            }
            alert.addButton(withTitle: "Cancel")
        } else {
            alert.addButton(withTitle: "Yes")
            alert.addButton(withTitle: "No")
        }

        let response = alert.runModal()
        let buttonIndex = response.rawValue - NSApplication.ModalResponse.alertFirstButtonReturn.rawValue

        if let options, !options.isEmpty {
            if buttonIndex < options.count {
                return options[buttonIndex]
            }
            return "Cancel"
        }

        return buttonIndex == 0 ? "Yes" : "No"
    }

    // MARK: - Heartbeat

    private func startHeartbeat() {
        heartbeatTask?.cancel()
        heartbeatTask = Task { [weak self] in
            while !Task.isCancelled {
                try? await Task.sleep(for: .seconds(30))
                guard let self, !Task.isCancelled else { break }
                await self.sendJSON(["type": "heartbeat"])
            }
        }
    }

    // MARK: - System Wake Observer

    private func observeSystemWake() {
        removeWakeObserver()
        wakeObserver = NSWorkspace.shared.notificationCenter.addObserver(
            forName: NSWorkspace.didWakeNotification,
            object: nil,
            queue: .main
        ) { [weak self] _ in
            Task { @MainActor [weak self] in
                guard let self else { return }
                AppLogger.network.info("System woke — reconnecting WebSocket")
                self.disconnect()
                self.connect()
            }
        }
    }

    private func removeWakeObserver() {
        if let observer = wakeObserver {
            NSWorkspace.shared.notificationCenter.removeObserver(observer)
            wakeObserver = nil
        }
    }

    // MARK: - Reconnection

    private func handleDisconnect() async {
        webSocketTask = nil
        isConnected = false
        currentTaskId = nil
        heartbeatTask?.cancel()

        guard reconnectAttempts < Self.maxReconnectAttempts else {
            AppLogger.network.warning("Max reconnection attempts reached")
            onTaskComplete?(false, "WebSocket connection lost")
            lastTaskId = nil
            return
        }

        reconnectAttempts += 1
        // Exponential backoff: 2s, 4s, 8s, 16s, 32s
        let delaySec = Int(pow(2.0, Double(reconnectAttempts)))
        let attempt = reconnectAttempts
        AppLogger.network.info("Reconnecting in \(delaySec)s (attempt \(attempt)/\(Self.maxReconnectAttempts))")

        try? await Task.sleep(for: .seconds(delaySec))
        guard !Task.isCancelled else { return }

        connect()

        // Resume task if one was in progress before disconnect
        if let taskId = lastTaskId {
            try? await Task.sleep(for: .milliseconds(500))
            let message: [String: Any] = [
                "type": "resume_task",
                "task_id": taskId,
            ]
            await sendJSON(message)
            lastTaskId = nil // Only attempt once
            AppLogger.network.info("Sent resume_task for \(taskId.prefix(8))")
        }
    }

    private func connectAndRetry(
        transcript: String,
        activeApp: String,
        browserURL: String?,
        screenshotBase64: String?,
        domSnapshot: String?
    ) async {
        connect()
        // Wait for connection with timeout
        let deadline = Date().addingTimeInterval(2.0)
        while !isConnected && Date() < deadline {
            try? await Task.sleep(for: .milliseconds(100))
        }
        guard isConnected else {
            onTaskComplete?(false, "Could not connect to backend WebSocket")
            return
        }
        await startTask(
            transcript: transcript,
            activeApp: activeApp,
            browserURL: browserURL,
            screenshotBase64: screenshotBase64,
            domSnapshot: domSnapshot
        )
    }

    // MARK: - Send Helper

    private func sendJSON(_ dict: [String: Any]) async {
        guard let data = try? JSONSerialization.data(withJSONObject: dict),
              let text = String(data: data, encoding: .utf8) else {
            AppLogger.network.error("Failed to serialize WebSocket message")
            return
        }

        do {
            try await webSocketTask?.send(.string(text))
        } catch {
            AppLogger.network.error("WebSocket send failed: \(error.localizedDescription)")
        }
    }
}
