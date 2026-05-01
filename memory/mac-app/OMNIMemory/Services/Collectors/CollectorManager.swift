import Foundation
import Combine

/// Manages all collector lifecycle and routes their output to the backend.
///
/// AppDelegate creates one CollectorManager, registers collectors, and calls start().
/// Each collector captures data independently and calls `emit(_:)` on the manager
/// to send output through the unified pipeline.
@MainActor
final class CollectorManager: ObservableObject {

    // MARK: - Published State

    @Published private(set) var activeCollectors: [String] = []
    @Published private(set) var totalIngested: Int = 0
    @Published private(set) var lastOutput: CollectorOutput?

    // MARK: - Dependencies

    private let backendClient: BackendClient
    private var collectors: [String: any MemoryCollector] = [:]

    /// Called whenever a collector emits output. Set by AppDelegate or MemoryAgent.
    var onOutput: ((CollectorOutput) async -> Void)?

    init(backendClient: BackendClient) {
        self.backendClient = backendClient
    }

    // MARK: - Registration

    /// Register a collector. Does not start it — call `startAll()` after registration.
    func register(_ collector: any MemoryCollector) {
        collectors[collector.id] = collector
        AppLogger.general.info("Registered collector: \(collector.id) (\(collector.displayName))")
    }

    // MARK: - Lifecycle

    /// Start all registered collectors.
    func startAll() async {
        for (id, collector) in collectors {
            await collector.start()
            if collector.isActive {
                activeCollectors.append(id)
            }
            AppLogger.general.info("Started collector: \(id)")
        }
    }

    /// Stop all collectors.
    func stopAll() async {
        for (_, collector) in collectors {
            await collector.stop()
        }
        activeCollectors.removeAll()
    }

    /// Start a specific collector by ID.
    func start(_ collectorId: String) async {
        guard let collector = collectors[collectorId] else { return }
        await collector.start()
        if collector.isActive, !activeCollectors.contains(collectorId) {
            activeCollectors.append(collectorId)
        }
    }

    /// Stop a specific collector by ID.
    func stop(_ collectorId: String) async {
        guard let collector = collectors[collectorId] else { return }
        await collector.stop()
        activeCollectors.removeAll { $0 == collectorId }
    }

    // MARK: - Output Pipeline

    /// Called by collectors when they produce output.
    /// Routes to backend via the unified ingest endpoint.
    func emit(_ output: CollectorOutput) async {
        lastOutput = output
        totalIngested += 1

        AppLogger.general.info(
            "[\(output.source.rawValue)] Collected \(output.content.count) chars"
        )

        // Send to backend and capture response
        do {
            let response = try await backendClient.ingestMemory(
                content: output.content,
                source: output.source,
                metadata: output.metadata
            )
            AppLogger.general.info("Ingested: \(response.confirmationText)")
        } catch {
            AppLogger.general.error("Ingest failed for \(output.source.rawValue): \(error)")
        }

        // Notify any additional handlers
        await onOutput?(output)
    }

    /// Emit with media attachment — uploads files then runs standard emit pipeline.
    func emitWithMedia(_ output: CollectorOutput) async {
        for attachment in output.media {
            do {
                try await backendClient.uploadFile(
                    fileURL: attachment.url,
                    source: output.source
                )
            } catch {
                AppLogger.general.error("File upload failed: \(error)")
            }
        }
        await emit(output)
    }

    // MARK: - Query

    func collector(for id: String) -> (any MemoryCollector)? {
        collectors[id]
    }

    var registeredCollectors: [(id: String, collector: any MemoryCollector)] {
        collectors.map { ($0.key, $0.value) }.sorted { $0.id < $1.id }
    }
}
