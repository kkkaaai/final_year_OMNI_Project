import AppKit
import Combine
import SwiftUI

/// OMNI-FT AppDelegate — backend-only orchestration via fine-tuned Ministral 8B.
///
/// Routing: WebSocket-first -> HTTP fallback -> show error.
/// No on-device LLM fallback — backend handles all planning.
@MainActor
final class AppDelegate: NSObject, NSApplicationDelegate, ObservableObject {

    // MARK: - Core Services

    let settingsManager = SettingsManager()
    let authManager = AuthManager()
    let hotkeyManager = HotkeyManager()
    let audioRecorder = AudioRecorder()
    let localExecutor = LocalExecutor()
    let overlayController = OverlayWindowController()
    let bleMicManager = BLEMicManager()

    // MARK: - Backend Services

    let backendProcess = BackendProcessManager()
    let backendClient = BackendClient()
    let screenAnalyzer = ScreenAnalyzer()
    let peekaboo = PeekabooExecutor()

    // MARK: - WebSocket Cognitive Loop

    let agentWebSocket = AgentWebSocket()

    // MARK: - Pebble (Persistent Input Pill)

    let pebbleController = PebbleWindowController()

    // MARK: - TTS (Accessibility)

    private var ttsClient: ElevenLabsClient?

    // MARK: - Private State

    private var cancellables = Set<AnyCancellable>()
    private var isProcessingCommand = false
    private var activeHTTPTask: Task<Void, Never>?

    // MARK: - Application Lifecycle

    func applicationDidFinishLaunching(_ notification: Notification) {
        terminatePreviousInstances()
        AppLogger.general.info("OMNI-FT starting...")

        // Initialize TTS client for accessibility narration (dev mode only)
        if !Secrets.elevenLabsAPIKey.isEmpty && settingsManager.settings.ttsEnabled {
            ttsClient = ElevenLabsClient(apiKey: Secrets.elevenLabsAPIKey)
            AppLogger.general.info("TTS narration enabled")
        }

        // Flush queued feedback from previous sessions
        Task { await FeedbackQueue.flush(using: backendClient) }

        // Request microphone permission
        Task {
            let granted = await audioRecorder.requestPermission()
            if granted {
                AppLogger.general.info("Microphone permission granted")
            } else {
                AppLogger.general.error("Microphone permission denied")
                showPermissionAlert()
            }
        }

        // Start hotkey listener
        hotkeyManager.start()

        // React to Fn key state changes
        hotkeyManager.$isFnPressed
            .removeDuplicates()
            .sink { [weak self] pressed in
                guard let self else { return }
                if pressed {
                    Task { @MainActor in self.onFnPressed() }
                } else {
                    // Wrap in activeHTTPTask so Fn press can cancel it
                    let task = Task { @MainActor in await self.onFnReleased() }
                    Task { @MainActor in self.activeHTTPTask = task }
                }
            }
            .store(in: &cancellables)

        // Forward nested objectWillChange so SwiftUI MenuBarExtra icon updates
        hotkeyManager.objectWillChange
            .sink { [weak self] _ in self?.objectWillChange.send() }
            .store(in: &cancellables)

        // React to TTS setting changes
        settingsManager.$settings
            .map(\.ttsEnabled)
            .removeDuplicates()
            .sink { [weak self] enabled in
                guard let self else { return }
                if enabled && !Secrets.elevenLabsAPIKey.isEmpty {
                    if self.ttsClient == nil {
                        self.ttsClient = ElevenLabsClient(apiKey: Secrets.elevenLabsAPIKey)
                    }
                } else {
                    self.ttsClient?.stop()
                    self.ttsClient = nil
                }
            }
            .store(in: &cancellables)

        // BLE wearable mic
        setupBLEMic()

        // Start backend process (bundled mode) or detect existing (dev mode)
        overlayController.showProcessing()
        backendProcess.start()

        // When backend becomes ready (or recovers after crash), connect WebSocket
        backendProcess.$isReady
            .removeDuplicates()
            .filter { $0 }
            .sink { [weak self] _ in
                guard let self else { return }
                AppLogger.general.info("Backend ready — connecting WebSocket")
                self.overlayController.hide()
                Task {
                    let token = await self.authManager.validToken()
                    self.agentWebSocket.connect(authToken: token)
                }
            }
            .store(in: &cancellables)

        // Show backend errors in overlay
        backendProcess.$lastError
            .compactMap { $0 }
            .sink { [weak self] error in
                self?.overlayController.showError(error)
            }
            .store(in: &cancellables)

        // Set up pebble (persistent floating input pill)
        setupPebble()

        AppLogger.general.info("OMNI-FT ready — hold Fn to speak")
    }

    func applicationWillTerminate(_ notification: Notification) {
        backendProcess.stop()
        hotkeyManager.stop()
        agentWebSocket.disconnect()
        bleMicManager.disconnect()
    }

    // MARK: - Push-to-Talk Flow

    private func onFnPressed() {
        guard settingsManager.settings.pushToTalkEnabled else { return }
        guard backendProcess.isReady else {
            overlayController.showError("Backend starting up…")
            return
        }

        // If a WebSocket task is running, Fn press = cancel
        if agentWebSocket.currentTaskId != nil {
            AppLogger.command.info("Cancelling active WebSocket task via Fn key")
            Task { await agentWebSocket.cancelTask() }
            overlayController.showError("Task cancelled")
            return
        }

        // If an HTTP request is in progress, Fn press = cancel
        if isProcessingCommand {
            AppLogger.command.info("Cancelling active HTTP task via Fn key")
            activeHTTPTask?.cancel()
            activeHTTPTask = nil
            isProcessingCommand = false
            overlayController.showError("Task cancelled")
            return
        }

        if settingsManager.settings.overlayEnabled {
            overlayController.showListening()
        }

        do {
            try audioRecorder.startRecording()
        } catch {
            AppLogger.audio.error("Failed to start recording: \(error)")
            overlayController.showError("Recording failed")
        }
    }

    private func onFnReleased() async {
        guard settingsManager.settings.pushToTalkEnabled else { return }
        guard !isProcessingCommand else {
            AppLogger.general.warning("Command already in progress, ignoring duplicate Fn release")
            return
        }
        // If a WebSocket task is still active (just cancelled via Fn press), don't start a new one
        guard agentWebSocket.currentTaskId == nil else {
            AppLogger.general.info("Task still winding down after cancel, ignoring Fn release")
            _ = audioRecorder.stopRecording()
            return
        }
        guard let fileURL = audioRecorder.stopRecording() else { return }

        isProcessingCommand = true

        if settingsManager.settings.overlayEnabled {
            overlayController.showProcessing()
        }

        guard let resolved = await resolveWhisperClient() else {
            AppLogger.general.warning("No auth token or API key — cannot transcribe")
            overlayController.showError("Please sign in to use OMNI-FT")
            isProcessingCommand = false
            return
        }
        let (client, authToken) = resolved

        do {
            let transcription = try await client.transcribe(audioFileURL: fileURL)

            // Check if cancelled during transcription
            guard isProcessingCommand else {
                try? FileManager.default.removeItem(at: fileURL)
                return
            }

            AppLogger.general.info("Transcription: \(transcription)")

            if settingsManager.settings.overlayEnabled {
                overlayController.transcriptionText = transcription
            }

            // Route via backend (WebSocket -> HTTP -> error)
            await routeCommand(transcription, authToken: authToken)

        } catch is CancellationError {
            AppLogger.general.info("Command processing cancelled")
        } catch {
            AppLogger.network.error("Transcription failed: \(error)")
            if settingsManager.settings.overlayEnabled {
                overlayController.showError("Transcription failed")
            }
        }

        isProcessingCommand = false
        activeHTTPTask = nil

        // Clean up temp audio file
        try? FileManager.default.removeItem(at: fileURL)
    }

    // MARK: - Auth + WhisperClient

    /// Create a WhisperClient on-demand with a fresh auth token.
    /// Returns nil if no auth and no dev-mode API key is available.
    private func resolveWhisperClient() async -> (client: WhisperClient, authToken: String?)? {
        // Dev mode: prefer direct OpenAI key when available (no proxy needed)
        if !Secrets.openAIAPIKey.isEmpty {
            let token = await authManager.validToken()
            return (WhisperClient(apiKey: Secrets.openAIAPIKey), token)
        } else if let token = await authManager.validToken() {
            return (WhisperClient(supabaseToken: token), token)
        }
        return nil
    }

    // MARK: - Command Routing (Backend-Only)
    //
    // Try WebSocket cognitive loop (real-time, multi-step) first.
    // Fall back to HTTP POST if WebSocket unavailable.
    // No on-device fallback — show error if backend is unreachable.

    private func routeCommand(_ message: String, authToken: String? = nil) async {
        // Voice mode activation/deactivation — handle locally, no backend call
        let normalized = message.lowercased().trimmingCharacters(in: .whitespacesAndNewlines)
        if normalized.contains("activate voice mode") {
            settingsManager.settings.ttsEnabled = true
            overlayController.showResult(transcription: message, result: "Voice mode activated")
            // Speak confirmation (ttsClient is created reactively via the settings subscriber)
            try? await Task.sleep(nanoseconds: 200_000_000)
            ttsClient?.speak("Voice mode activated")
            return
        }
        if normalized.contains("deactivate voice mode") {
            let client = ttsClient  // capture before disabling
            client?.speak("Voice mode deactivated")
            try? await Task.sleep(nanoseconds: 1_500_000_000)
            settingsManager.settings.ttsEnabled = false
            overlayController.showResult(transcription: message, result: "Voice mode deactivated")
            return
        }

        if settingsManager.settings.overlayEnabled {
            overlayController.showProcessing()
        }

        // Gather context + capture what's on screen
        let activeApp = screenAnalyzer.getActiveApp()
        let browserURL = screenAnalyzer.getBrowserURL()
        let screenshotBase64 = await screenAnalyzer.captureScreenBase64()

        // --- Try WebSocket first (real-time, cancellable, ask_user support) ---
        let wsSuccess = await tryWebSocketRoute(
            transcript: message,
            activeApp: activeApp ?? "Unknown",
            browserURL: browserURL,
            screenshotBase64: screenshotBase64,
            authToken: authToken
        )
        if wsSuccess { return }

        // --- Fall back to HTTP orchestration ---
        if let result = await tryBackendOrchestrate(
            transcript: message,
            activeApp: activeApp ?? "Unknown",
            browserURL: browserURL,
            screenshotBase64: screenshotBase64,
            authToken: authToken
        ) {
            displayBackendResult(result, transcription: message)
            return
        }

        // --- No fallback — backend is required ---
        AppLogger.command.error("Backend unavailable — no fallback available")
        if settingsManager.settings.overlayEnabled {
            overlayController.showError("Backend unavailable — please start the OMNI-FT server")
        }
    }

    private func tryWebSocketRoute(
        transcript: String,
        activeApp: String,
        browserURL: String?,
        screenshotBase64: String?,
        authToken: String? = nil
    ) async -> Bool {
        // Wire overlay callbacks for real-time step updates
        var stepIndex = 0
        agentWebSocket.onStepUpdate = { [weak self] step, isFinal in
            guard let self, self.settingsManager.settings.overlayEnabled else { return }
            if isFinal {
                self.overlayController.showResult(transcription: transcript, result: step)
            } else {
                stepIndex += 1
                self.overlayController.showStep(
                    step: stepIndex,
                    total: 0,  // Total unknown upfront — shows "Step N" without denominator
                    description: step
                )
            }
        }
        agentWebSocket.onTaskComplete = { [weak self] success, message in
            guard let self, self.settingsManager.settings.overlayEnabled else { return }
            if success {
                self.overlayController.showResult(transcription: transcript, result: message)
            } else {
                self.overlayController.showError(message)
            }
        }

        // Wire ask_user callback to overlay
        agentWebSocket.onAskUser = { [weak self] question, options, answerCallback in
            guard let self else { return }
            self.overlayController.showAskUser(
                question: question,
                options: options,
                onAnswer: answerCallback
            )
        }

        // Wire narration callback for TTS accessibility
        agentWebSocket.onNarration = { [weak self] text in
            self?.ttsClient?.speak(text)
        }

        // Wire conversation callback to show conversational replies in overlay
        agentWebSocket.onConversation = { [weak self] message in
            guard let self, self.settingsManager.settings.overlayEnabled else { return }
            self.overlayController.showConversation(message)
            self.ttsClient?.speak(message)
        }

        // Try to connect if not already
        if !agentWebSocket.isConnected {
            agentWebSocket.connect(authToken: authToken)
            // Wait for connection with timeout
            let deadline = Date().addingTimeInterval(2.0)
            while !agentWebSocket.isConnected && Date() < deadline {
                try? await Task.sleep(nanoseconds: 100_000_000)  // 100ms poll
            }
        }

        guard agentWebSocket.isConnected else {
            AppLogger.network.info("WebSocket unavailable, falling back to HTTP")
            return false
        }

        await agentWebSocket.startTask(
            transcript: transcript,
            activeApp: activeApp,
            browserURL: browserURL,
            screenshotBase64: screenshotBase64,
            authToken: authToken
        )
        return true
    }

    private func tryBackendOrchestrate(
        transcript: String,
        activeApp: String,
        browserURL: String?,
        screenshotBase64: String?,
        authToken: String? = nil
    ) async -> BackendOrchestrateResponse? {
        do {
            let result = try await backendClient.orchestrateV2(
                transcript: transcript,
                frontmostApp: activeApp,
                screenContext: browserURL.map { "Browser URL: \($0)" },
                screenshotBase64: screenshotBase64,
                authToken: authToken
            )
            return result
        } catch {
            AppLogger.network.warning("Backend HTTP unavailable: \(error.localizedDescription)")
            return nil
        }
    }

    private func displayBackendResult(_ result: BackendOrchestrateResponse, transcription: String) {
        guard settingsManager.settings.overlayEnabled else { return }

        // Show per-step progress for multi-action results
        if result.results.count > 1 {
            for (i, step) in result.results.enumerated() {
                let stepNum = i + 1
                let desc = step.message
                overlayController.showStep(
                    step: stepNum,
                    total: result.results.count,
                    description: desc
                )
            }
        }

        // Show final result
        var detail = result.message
        if !result.success && result.actions_executed > 0 {
            detail += " (\(result.actions_executed)/\(result.actions_planned) steps completed)"
        }

        overlayController.backendClient = backendClient
        overlayController.showResult(transcription: transcription, result: detail, executionId: result.execution_id)

        // Narrate the result via TTS for accessibility
        ttsClient?.speak(detail)
    }

    // MARK: - Pebble Setup

    private func setupPebble() {
        pebbleController.show()

        // Wire submit: route typed input through the same pipeline as voice
        pebbleController.onSubmit = { [weak self] text in
            guard let self else { return }
            Task { @MainActor in
                let authToken = await self.authManager.validToken()
                self.pebbleController.setProcessing()
                self.overlayController.transcriptionText = text
                await self.routeCommand(text, authToken: authToken)
                self.pebbleController.setIdle(connected: self.agentWebSocket.isConnected)
            }
        }

        // Sync backend connection state to pebble
        agentWebSocket.$isConnected
            .removeDuplicates()
            .sink { [weak self] connected in
                self?.pebbleController.updateBackendConnected(connected)
            }
            .store(in: &cancellables)
    }

    // MARK: - Single Instance Guard

    private func terminatePreviousInstances() {
        let myPID = ProcessInfo.processInfo.processIdentifier
        let runningApps = NSWorkspace.shared.runningApplications.filter {
            $0.bundleIdentifier == Bundle.main.bundleIdentifier && $0.processIdentifier != myPID
        }
        for app in runningApps {
            AppLogger.general.warning("Terminating previous OMNI-FT instance (PID \(app.processIdentifier))")
            app.terminate()
        }
    }

    // MARK: - Permission Alert

    private func showPermissionAlert() {
        let alert = NSAlert()
        alert.messageText = "Microphone Permission Required"
        alert.informativeText = "OMNI-FT needs microphone access to hear your voice commands. Please grant permission in System Settings > Privacy & Security > Microphone."
        alert.alertStyle = .warning
        alert.addButton(withTitle: "Open System Settings")
        alert.addButton(withTitle: "Continue Anyway")

        if alert.runModal() == .alertFirstButtonReturn {
            if let url = URL(string: "x-apple.systempreferences:com.apple.preference.security?Privacy_Microphone") {
                NSWorkspace.shared.open(url)
            }
        }
    }

    // MARK: - BLE Wearable Mic

    private func setupBLEMic() {
        // Load trusted peripheral ID and wire trust-on-first-connect callback
        bleMicManager.trustedPeripheralID = settingsManager.settings.bleTrustedPeripheralID
        bleMicManager.onTrustedPeripheral = { [weak self] peripheralID in
            self?.settingsManager.settings.bleTrustedPeripheralID = peripheralID
        }

        if settingsManager.settings.bleWearableEnabled {
            bleMicManager.startScanning()
        }

        // React to BLE setting changes
        settingsManager.$settings
            .map(\.bleWearableEnabled)
            .removeDuplicates()
            .sink { [weak self] enabled in
                guard let self else { return }
                if enabled {
                    self.bleMicManager.startScanning()
                } else {
                    self.bleMicManager.disconnect()
                }
            }
            .store(in: &cancellables)

        // Show overlay for BLE state changes
        bleMicManager.$state
            .removeDuplicates()
            .sink { [weak self] state in
                guard let self, self.settingsManager.settings.overlayEnabled else { return }
                switch state {
                case .listening:
                    self.overlayController.showListening()
                case .recording:
                    self.overlayController.showProcessing()
                default:
                    break
                }
            }
            .store(in: &cancellables)

        // React to completed BLE recordings
        bleMicManager.$completedRecordingURL
            .compactMap { $0 }
            .sink { [weak self] fileURL in
                guard let self else { return }
                self.bleMicManager.completedRecordingURL = nil
                Task { @MainActor in
                    await self.handleBLERecording(fileURL: fileURL)
                }
            }
            .store(in: &cancellables)

        // Forward objectWillChange so SwiftUI updates menu bar icon during BLE recording
        bleMicManager.objectWillChange
            .sink { [weak self] _ in self?.objectWillChange.send() }
            .store(in: &cancellables)
    }

    private func handleBLERecording(fileURL: URL) async {
        guard !isProcessingCommand else {
            AppLogger.ble.warning("BLE recording ignored — command already in progress")
            try? FileManager.default.removeItem(at: fileURL)
            return
        }

        guard let resolved = await resolveWhisperClient() else {
            AppLogger.general.warning("No auth — cannot transcribe BLE recording")
            overlayController.showError("Please sign in to use OMNI-FT")
            try? FileManager.default.removeItem(at: fileURL)
            return
        }
        let (client, authToken) = resolved

        isProcessingCommand = true
        defer { isProcessingCommand = false }

        if settingsManager.settings.overlayEnabled {
            overlayController.showProcessing()
        }

        do {
            let transcription = try await client.transcribe(audioFileURL: fileURL)
            AppLogger.general.info("BLE transcription: \(transcription)")

            if settingsManager.settings.overlayEnabled {
                overlayController.transcriptionText = transcription
            }

            await routeCommand(transcription, authToken: authToken)
        } catch {
            AppLogger.network.error("BLE transcription failed: \(error)")
            if settingsManager.settings.overlayEnabled {
                overlayController.showError("Transcription failed")
            }
        }

        try? FileManager.default.removeItem(at: fileURL)
    }
}
