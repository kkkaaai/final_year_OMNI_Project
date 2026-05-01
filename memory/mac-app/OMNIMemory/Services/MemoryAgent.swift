import Foundation

/// Source channel for incoming memory.
enum MemorySource: String, Codable, Sendable {
    case text       // typed input
    case voice      // transcribed speech
    case clipboard  // clipboard capture
    case screen     // screen context
    case file       // file/document import
    case api        // external API push
}

/// The core memory agent — observable state for the UI layer.
///
/// In the new collector architecture, the actual ingestion flows through
/// CollectorManager → BackendClient. MemoryAgent provides UI-observable
/// state (isProcessing, lastIngested) and the legacy ingest() method
/// for any direct calls that bypass collectors.
@MainActor
final class MemoryAgent: ObservableObject {

    @Published var isProcessing = false
    @Published var lastIngested: String?
    @Published var recentMemories: [String]?

    private static let maxRecentMemories = 5

    private let backendClient = BackendClient()

    /// Direct ingest — bypasses collectors. Use collectors when possible.
    @discardableResult
    func ingest(text: String, source: MemorySource = .text) async -> IngestResponse? {
        isProcessing = true
        defer { isProcessing = false }

        do {
            let response = try await backendClient.ingestMemory(
                content: text,
                source: source
            )
            lastIngested = text
            trackRecent(text)
            AppLogger.general.info("Memory ingested from \(source.rawValue): \(response.confirmationText)")
            return response
        } catch {
            AppLogger.general.error("Ingest failed: \(error)")
            return nil
        }
    }

    func trackRecent(_ text: String) {
        var list = recentMemories ?? []
        list.insert(text, at: 0)
        if list.count > Self.maxRecentMemories {
            list.removeLast()
        }
        recentMemories = list
    }
}
