import AppKit
import Combine
import SwiftUI

/// OMNI Memory AppDelegate — floating bar app for continuous memory capture.
///
/// Creates a CollectorManager and registers all collectors.
/// All input flows through collectors -> CollectorManager -> Backend.
@MainActor
final class AppDelegate: NSObject, NSApplicationDelegate, ObservableObject {

    // MARK: - Core Services

    let backendClient = BackendClient()
    let audioRecorder = AudioRecorder()
    let hotkeyManager = HotkeyManager()
    let memoryAgent = MemoryAgent()
    let claudeCodeSetup = OMNIClaudeCodeSetup()
    let backendProcess = BackendProcessManager()

    // MARK: - Collector System

    private(set) var collectorManager: CollectorManager!

    // Individual collectors (kept as properties for direct access from UI)
    private(set) var floatingPillCollector: FloatingPillCollector!
    private(set) var voiceCollector: VoiceCollector!
    private(set) var clipboardCollector: ClipboardCollector!
    private(set) var dragDropCollector: DragDropCollector!
    private(set) var screenCaptureCollector: ScreenCaptureCollector!
    private(set) var locationCollector: LocationCollector!
    private(set) var appUsageCollector: AppUsageCollector!

    // MARK: - Floating Pill

    let floatingPillController = FloatingPillWindowController()

    // MARK: - Published State

    @Published var isCapturing = false

    // MARK: - Private

    private var cancellables = Set<AnyCancellable>()
    private var hotkeyMonitor: Any?
    private var rememberThisObserver: Any?
    private var setupWindow: NSWindow?

    // MARK: - Lifecycle

    @Published var needsSetup: Bool = false

    func applicationDidFinishLaunching(_ notification: Notification) {
        terminatePreviousInstances()
        AppLogger.general.info("OMNI Memory starting...")

        // Check if API keys exist — show setup window if not
        if KeychainHelper.get(forKey: "anthropic-api-key") == nil {
            needsSetup = true
            showSetupWindow()
            return
        }

        startServices()
    }

    /// Called after SetupView saves API keys, or on normal launch when keys exist.
    func startServices() {
        needsSetup = false
        setupWindow?.close()
        setupWindow = nil

        // Start embedded backend (or detect external dev backend)
        backendProcess.start()

        setupCollectors()
        hotkeyManager.start()
        setupFloatingPill()
        setupHotkeys()

        Task {
            await collectorManager.startAll()
            AppLogger.general.info("OMNI Memory ready — \(self.collectorManager.registeredCollectors.count) collectors active")
        }

        // Auto-configure Claude Code MCP on first launch
        if !UserDefaults.standard.bool(forKey: "claudeCodeSetupDone") {
            if claudeCodeSetup.isClaudeCodeInstalled {
                claudeCodeSetup.setup()
                if claudeCodeSetup.status == .connected {
                    UserDefaults.standard.set(true, forKey: "claudeCodeEnabled")
                    floatingPillController.showConfirmation("OMNI connected to Claude Code")
                }
            }
        }
    }

    func applicationWillTerminate(_ notification: Notification) {
        backendProcess.stop()
        hotkeyManager.stop()
        if let m = hotkeyMonitor { NSEvent.removeMonitor(m) }
        if let o = rememberThisObserver { NotificationCenter.default.removeObserver(o) }
        Task { await collectorManager.stopAll() }
    }

    // MARK: - Collector Setup

    private func setupCollectors() {
        collectorManager = CollectorManager(backendClient: backendClient)

        // C1: Floating Pill — typed text input
        floatingPillCollector = FloatingPillCollector(manager: collectorManager)
        collectorManager.register(floatingPillCollector)

        // C6: Voice — push-to-talk
        voiceCollector = VoiceCollector(
            manager: collectorManager,
            audioRecorder: audioRecorder,
            backendClient: backendClient
        )
        collectorManager.register(voiceCollector)

        // C2: Clipboard — copy-to-save
        clipboardCollector = ClipboardCollector(manager: collectorManager)
        collectorManager.register(clipboardCollector)

        // C8: Drag & Drop — file import
        dragDropCollector = DragDropCollector(manager: collectorManager)
        collectorManager.register(dragDropCollector)

        // C3: Screen Capture — ambient screenshots
        screenCaptureCollector = ScreenCaptureCollector(
            manager: collectorManager,
            backendClient: backendClient
        )
        collectorManager.register(screenCaptureCollector)

        // C4: Location — ambient GPS tracking (respects ambient settings)
        locationCollector = LocationCollector(manager: collectorManager)
        collectorManager.register(locationCollector)

        // C5: App Usage — tracks active app time (respects ambient settings)
        appUsageCollector = AppUsageCollector(
            manager: collectorManager,
            backendClient: backendClient
        )
        collectorManager.register(appUsageCollector)

        // Route collector output to MemoryAgent + feed
        collectorManager.onOutput = { [weak self] output in
            self?.memoryAgent.lastIngested = output.content
            self?.memoryAgent.trackRecent(output.content)
        }
    }

    // MARK: - Floating Pill

    private func setupFloatingPill() {
        floatingPillController.show()

        // Slash command executor (/screenshot, /readpage, /clipboard, /files)
        let executor = PillActionExecutor()
        executor.pillHider = { [weak self] in
            self?.floatingPillController.hide()
        }
        executor.pillRestorer = { [weak self] in
            self?.floatingPillController.show()
        }
        floatingPillController.actionExecutor = executor

        // Text submit — ingest and show page count confirmation
        floatingPillController.onSubmit = { [weak self] text in
            guard let self else { return }
            Task { @MainActor in
                let response = try? await self.backendClient.ingestMemory(
                    content: text,
                    source: .text,
                    metadata: CollectorMetadata(
                        appContext: NSWorkspace.shared.frontmostApplication?.localizedName,
                        userConfirmed: true
                    )
                )
                let confirmation = response?.confirmationText ?? "Saved"
                self.floatingPillController.showConfirmation(confirmation)
            }
        }

        // File drop (legacy direct drop — still used for drops on collapsed pill)
        floatingPillController.onFileDrop = { [weak self] urls in
            self?.dragDropCollector.handleDroppedFiles(urls)
        }

        // Attach files (from expanded pill — staged then submitted)
        floatingPillController.onAttachFiles = { [weak self] urls in
            self?.dragDropCollector.handleDroppedFiles(urls)
        }

        // Screenshot capture from pill action button
        floatingPillController.onScreenCapture = { [weak self] in
            guard let self else { return }
            Task { @MainActor in
                await self.triggerRememberThis()
            }
        }

        // Mic toggle from pill — click to start/stop voice recording
        // (mirrors the Fn push-to-talk handler, but click-to-toggle).
        floatingPillController.onMicToggle = { [weak self] start in
            guard let self else { return }
            if start {
                self.isCapturing = true
                self.voiceCollector.beginCapture()
            } else {
                self.isCapturing = false
                self.floatingPillController.setProcessing()
                Task { @MainActor in
                    await self.voiceCollector.endCapture()
                    self.floatingPillController.setIdle()
                    if let text = self.memoryAgent.lastIngested {
                        let item = MemoryFeedItem(
                            content: text,
                            source: .voice,
                            status: .success
                        )
                        self.floatingPillController.addFeedItem(item)
                        self.floatingPillController.showConfirmation("Voice captured")
                    }
                }
            }
        }
    }

    // MARK: - Hotkeys

    private func setupHotkeys() {
        // Cmd+Shift+S: "Remember This" — capture full screen and store as memory
        hotkeyMonitor = NSEvent.addGlobalMonitorForEvents(matching: .keyDown) { [weak self] event in
            guard let self else { return }
            if event.modifierFlags.contains([.command, .shift]),
               event.charactersIgnoringModifiers == "s" {
                Task { @MainActor in
                    await self.triggerRememberThis()
                }
            }
        }

        // Also listen for menu bar button triggers
        rememberThisObserver = NotificationCenter.default.addObserver(
            forName: .rememberThis, object: nil, queue: .main
        ) { [weak self] _ in
            guard let self else { return }
            Task { @MainActor in
                await self.triggerRememberThis()
            }
        }

        // Fn key: push-to-talk for voice memory capture
        hotkeyManager.$isFnPressed
            .removeDuplicates()
            .sink { [weak self] pressed in
                guard let self else { return }
                if pressed {
                    self.isCapturing = true
                    self.floatingPillController.setProcessing()
                    self.voiceCollector.beginCapture()
                } else {
                    self.isCapturing = false
                    Task { @MainActor in
                        await self.voiceCollector.endCapture()
                        self.floatingPillController.setIdle()
                        // Add voice capture to feed
                        if let text = self.memoryAgent.lastIngested {
                            let item = MemoryFeedItem(
                                content: text,
                                source: .voice,
                                status: .success
                            )
                            self.floatingPillController.addFeedItem(item)
                            self.floatingPillController.showConfirmation("Voice captured")
                        }
                    }
                }
            }
            .store(in: &cancellables)
    }

    // MARK: - Remember This

    private func triggerRememberThis() async {
        floatingPillController.setProcessing()
        let item = MemoryFeedItem(
            content: "Capturing screen...",
            source: .screen,
            status: .processing
        )
        floatingPillController.addFeedItem(item)

        await screenCaptureCollector.rememberThis()

        floatingPillController.updateFeedItemStatus(id: item.id, status: .success)
        floatingPillController.showConfirmation("Screen captured")
        floatingPillController.setIdle()
    }

    // MARK: - Setup Window

    private func showSetupWindow() {
        let setupView = SetupView { [weak self] in
            self?.startServices()
        }
        let hostingController = NSHostingController(rootView: setupView)
        let window = NSWindow(contentViewController: hostingController)
        window.title = "OMNI Memory Setup"
        window.styleMask = [.titled, .closable]
        window.setContentSize(NSSize(width: 420, height: 440))
        window.center()
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
        self.setupWindow = window
    }

    // MARK: - Single Instance

    private func terminatePreviousInstances() {
        let myPID = ProcessInfo.processInfo.processIdentifier
        let running = NSWorkspace.shared.runningApplications.filter {
            $0.bundleIdentifier == Bundle.main.bundleIdentifier && $0.processIdentifier != myPID
        }
        for app in running { app.terminate() }
    }
}
