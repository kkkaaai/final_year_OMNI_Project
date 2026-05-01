import Foundation
import Combine

private let kBackendPort = 8000

/// Manages the embedded Python/FastAPI backend process lifecycle.
///
/// Lifecycle: spawn on app launch → health check loop → monitor → restart on crash → terminate on quit.
/// In dev mode (external backend already running on :8000), skips spawn and uses existing instance.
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
                AppLogger.general.info("External backend detected on port \(kBackendPort) — using existing instance")
                isReady = true
                isStarting = false
                return
            }

            guard hasBundledBackend else {
                AppLogger.general.warning("No bundled Python found — running in dev mode (start backend manually)")
                lastError = "Backend not running. Start it with: uvicorn main:app --port 8000"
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
        // (prevents PYTHONPATH/DYLD_* injection from compromised parent)
        let resourcesDir = Bundle.main.resourcePath ?? ""
        let env: [String: String] = [
            "PATH": "\(resourcesDir)/python-env/bin:/usr/bin:/bin",
            "HOME": NSHomeDirectory(),
            "TMPDIR": NSTemporaryDirectory(),
            // Route API calls through Supabase Edge Functions (proxy handles auth + billing)
            "PROXY_ENABLED": "true",
            "PROXY_BASE_URL": Secrets.supabaseURL + "/functions/v1",
            "MODEL_PROVIDER": "mistral",
            "PYTHONDONTWRITEBYTECODE": "1",    // Don't write .pyc inside signed bundle
            "PYTHONUNBUFFERED": "1",            // Real-time log output
            // Backend creates this directory on first launch if it doesn't exist
            "OMNI_WORKSPACE": NSHomeDirectory() + "/.omnift/workspace",
            "OMNI_RESOURCES_DIR": resourcesDir,
        ]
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
            AppLogger.general.info("Backend process spawned (PID \(proc.processIdentifier))")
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
                AppLogger.general.error("Backend health check timed out after \(Self.healthCheckTimeout)s")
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

            // waitUntilExit is synchronous — run on background queue
            await withCheckedContinuation { (continuation: CheckedContinuation<Void, Never>) in
                DispatchQueue.global(qos: .utility).async {
                    proc?.waitUntilExit()
                    continuation.resume()
                }
            }

            guard !Task.isCancelled else { return }

            let exitCode = proc?.terminationStatus ?? -1
            AppLogger.general.warning("Backend process exited (code \(exitCode))")

            self.process = nil
            self.isReady = false

            if self.restartCount < Self.maxRestarts {
                self.restartCount += 1
                AppLogger.general.info("Restarting backend (attempt \(self.restartCount)/\(Self.maxRestarts))")
                self.isStarting = true
                try? await Task.sleep(nanoseconds: 1_000_000_000)  // 1s delay
                guard !Task.isCancelled else { return }
                self.spawnBackend()
            } else {
                self.lastError = "Backend crashed \(Self.maxRestarts) times. Please restart the app."
                self.isStarting = false
                AppLogger.general.error("Max backend restart attempts reached")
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

        // Graceful: SIGTERM first, escalate to SIGINT after grace period
        proc.terminate()
        DispatchQueue.global().asyncAfter(deadline: .now() + Self.terminationGracePeriod) {
            if proc.isRunning { proc.interrupt() }
        }

        process = nil
        AppLogger.general.info("Backend process terminated")
    }
}
