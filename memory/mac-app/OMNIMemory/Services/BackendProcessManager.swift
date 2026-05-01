import Foundation
import Combine

private let kBackendPort = 8100

/// Manages the embedded Python/FastAPI backend process lifecycle.
///
/// Lifecycle: spawn on app launch -> health check loop -> monitor -> restart on crash -> terminate on quit.
/// In dev mode (external backend already running on :8100), skips spawn and uses existing instance.
@MainActor
final class BackendProcessManager: ObservableObject {

    // MARK: - Published State

    @Published private(set) var isReady = false
    @Published private(set) var isStarting = true
    @Published private(set) var lastError: String?

    // MARK: - Private State

    private var process: Process?
    private var stderrPipe: Pipe?
    private var healthCheckTask: Task<Void, Never>?
    private var monitorTask: Task<Void, Never>?
    private var restartCount = 0

    private static let maxRestarts = 3
    private static let healthCheckInterval: UInt64 = 500_000_000  // 500ms
    private static let healthCheckTimeout: TimeInterval = 30.0
    private static let terminationGracePeriod: TimeInterval = 3.0

    // MARK: - Resource Paths

    private var pythonPath: String? {
        Bundle.main.resourcePath.map { $0 + "/python-env/bin/python3" }
    }

    private var backendDir: String? {
        Bundle.main.resourcePath.map { $0 + "/backend" }
    }

    private var hasBundledBackend: Bool {
        guard let path = pythonPath else { return false }
        return FileManager.default.fileExists(atPath: path)
    }

    // MARK: - Lifecycle

    func start() {
        guard process == nil else { return }
        restartCount = 0
        isStarting = true
        lastError = nil

        Task {
            // Dev mode: if an external backend is already running, use it
            if await pingHealth() {
                AppLogger.general.info("External backend on port \(kBackendPort) — using it")
                isReady = true
                isStarting = false
                return
            }

            guard hasBundledBackend else {
                AppLogger.general.warning("No bundled Python — dev mode")
                lastError = "Backend not running. Start: uvicorn main:app --port \(kBackendPort)"
                isStarting = false
                return
            }

            spawnBackend()
        }
    }

    func stop() {
        healthCheckTask?.cancel()
        healthCheckTask = nil
        monitorTask?.cancel()
        monitorTask = nil
        terminateProcess()
        isReady = false
        isStarting = false
    }

    // MARK: - Spawn

    private func spawnBackend() {
        guard let pythonPath, let backendDir else {
            lastError = "Bundle resources missing"
            isStarting = false
            return
        }

        let proc = Process()
        proc.executableURL = URL(fileURLWithPath: pythonPath)
        proc.arguments = [
            "-m", "uvicorn",
            "main:app",
            "--host", "127.0.0.1",
            "--port", "\(kBackendPort)",
            "--log-level", "warning",
        ]
        proc.currentDirectoryURL = URL(fileURLWithPath: backendDir)

        // Minimal allowlist environment — never inherit parent env wholesale
        let resourcesDir = Bundle.main.resourcePath ?? ""
        var env: [String: String] = [
            "PATH": "\(resourcesDir)/python-env/bin:/usr/bin:/bin",
            "HOME": NSHomeDirectory(),
            "TMPDIR": NSTemporaryDirectory(),
            "PYTHONDONTWRITEBYTECODE": "1",    // No .pyc inside signed bundle
            "PYTHONUNBUFFERED": "1",            // Real-time log output
            "WIKI_ROOT": NSHomeDirectory() + "/OMNI",
        ]

        // Inject API keys from Keychain as env vars
        if let anthropicKey = KeychainHelper.get(forKey: "anthropic-api-key") {
            env["ANTHROPIC_API_KEY"] = anthropicKey
        }
        if let openaiKey = KeychainHelper.get(forKey: "openai-api-key") {
            env["OPENAI_API_KEY"] = openaiKey
        }

        proc.environment = env

        // Capture stderr for logging
        let pipe = Pipe()
        proc.standardError = pipe
        proc.standardOutput = FileHandle.nullDevice
        self.stderrPipe = pipe

        pipe.fileHandleForReading.readabilityHandler = { handle in
            let data = handle.availableData
            guard !data.isEmpty, let line = String(data: data, encoding: .utf8) else { return }
            AppLogger.network.debug("[backend] \(line.trimmingCharacters(in: .whitespacesAndNewlines))")
        }

        do {
            try proc.run()
            self.process = proc
            AppLogger.general.info("Backend spawned (PID \(proc.processIdentifier))")
            startHealthCheckLoop()
            startProcessMonitor()
        } catch {
            AppLogger.general.error("Failed to spawn backend: \(error)")
            lastError = "Failed to start backend: \(error.localizedDescription)"
            isStarting = false
        }
    }

    // MARK: - Health Check

    private func startHealthCheckLoop() {
        healthCheckTask?.cancel()
        healthCheckTask = Task { [weak self] in
            guard let self else { return }
            let deadline = Date().addingTimeInterval(Self.healthCheckTimeout)

            while !Task.isCancelled && Date() < deadline {
                if await self.pingHealth() {
                    self.isReady = true
                    self.isStarting = false
                    self.lastError = nil
                    AppLogger.general.info("Backend is ready")
                    return
                }
                try? await Task.sleep(nanoseconds: Self.healthCheckInterval)
            }

            if !Task.isCancelled {
                AppLogger.general.error("Backend health check timed out")
                self.lastError = "Backend failed to start within \(Int(Self.healthCheckTimeout))s"
                self.isStarting = false
            }
        }
    }

    private nonisolated func pingHealth() async -> Bool {
        guard let url = URL(string: "http://127.0.0.1:\(kBackendPort)/health") else { return false }
        do {
            let (_, response) = try await URLSession.shared.data(from: url)
            return (response as? HTTPURLResponse)?.statusCode == 200
        } catch {
            return false
        }
    }

    // MARK: - Process Monitor (Crash Recovery)

    private func startProcessMonitor() {
        monitorTask?.cancel()
        monitorTask = Task { [weak self] in
            guard let self else { return }
            let proc = self.process

            await withCheckedContinuation { (continuation: CheckedContinuation<Void, Never>) in
                DispatchQueue.global(qos: .utility).async {
                    proc?.waitUntilExit()
                    continuation.resume()
                }
            }

            guard !Task.isCancelled else { return }

            let exitCode = proc?.terminationStatus ?? -1
            AppLogger.general.warning("Backend exited (code \(exitCode))")

            self.process = nil
            self.isReady = false

            if self.restartCount < Self.maxRestarts {
                self.restartCount += 1
                AppLogger.general.info("Restarting backend (\(self.restartCount)/\(Self.maxRestarts))")
                self.isStarting = true
                try? await Task.sleep(nanoseconds: 1_000_000_000)
                guard !Task.isCancelled else { return }
                self.spawnBackend()
            } else {
                self.lastError = "Backend crashed \(Self.maxRestarts) times. Restart the app."
                self.isStarting = false
            }
        }
    }

    // MARK: - Terminate

    private func terminateProcess() {
        stderrPipe?.fileHandleForReading.readabilityHandler = nil
        stderrPipe = nil

        guard let proc = process, proc.isRunning else {
            process = nil
            return
        }

        proc.terminate()
        DispatchQueue.global().asyncAfter(deadline: .now() + Self.terminationGracePeriod) {
            if proc.isRunning { proc.interrupt() }
        }

        process = nil
        AppLogger.general.info("Backend terminated")
    }
}
