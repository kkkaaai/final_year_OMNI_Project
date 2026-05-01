import Foundation

/// HTTP client for the OMNI Memory backend.
final class BackendClient: Sendable {
    private let baseURL: String
    private let session: URLSession

    init(baseURL: String = "http://127.0.0.1:8100") {
        self.baseURL = baseURL
        self.session = URLSession.shared
    }

    // MARK: - Memory Ingestion

    @discardableResult
    func ingestMemory(content: String, source: MemorySource, metadata: CollectorMetadata? = nil) async throws -> IngestResponse {
        let url = URL(string: "\(baseURL)/ingest")!
        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")

        var body: [String: Any] = [
            "content": content,
            "source": source.rawValue,
        ]
        if let metadata {
            var context: [String: Any] = [
                "confidence": metadata.confidence,
                "user_confirmed": metadata.userConfirmed,
                "timestamp": ISO8601DateFormatter().string(from: metadata.timestamp),
            ]
            if let app = metadata.appContext { context["app"] = app }
            if let title = metadata.windowTitle { context["window_title"] = title }
            body["context"] = context
        }

        request.httpBody = try JSONSerialization.data(withJSONObject: body)

        let (data, response) = try await session.data(for: request)
        guard let http = response as? HTTPURLResponse, http.statusCode == 200 else {
            throw OMNIError.backendUnavailable
        }
        return try JSONDecoder().decode(IngestResponse.self, from: data)
    }

    // MARK: - File Upload

    @discardableResult
    func uploadFile(fileURL: URL, source: MemorySource) async throws -> IngestResponse {
        let url = URL(string: "\(baseURL)/ingest/file")!
        let boundary = UUID().uuidString
        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.setValue("multipart/form-data; boundary=\(boundary)", forHTTPHeaderField: "Content-Type")

        let fileData = try Data(contentsOf: fileURL)
        let filename = fileURL.lastPathComponent
        var body = Data()
        body.append("--\(boundary)\r\n".data(using: .utf8)!)
        body.append("Content-Disposition: form-data; name=\"file\"; filename=\"\(filename)\"\r\n".data(using: .utf8)!)
        body.append("Content-Type: application/octet-stream\r\n\r\n".data(using: .utf8)!)
        body.append(fileData)
        body.append("\r\n--\(boundary)--\r\n".data(using: .utf8)!)
        request.httpBody = body

        let (data, response) = try await session.data(for: request)
        guard let http = response as? HTTPURLResponse, http.statusCode == 200 else {
            throw OMNIError.backendUnavailable
        }
        return try JSONDecoder().decode(IngestResponse.self, from: data)
    }

    // MARK: - Screenshot Upload

    @discardableResult
    func uploadScreenshot(imageData: Data, activeApp: String?, windowTitle: String?) async throws -> IngestResponse {
        let url = URL(string: "\(baseURL)/ingest/file")!
        let boundary = UUID().uuidString
        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.setValue("multipart/form-data; boundary=\(boundary)", forHTTPHeaderField: "Content-Type")

        var body = Data()
        body.append("--\(boundary)\r\n".data(using: .utf8)!)
        body.append("Content-Disposition: form-data; name=\"file\"; filename=\"screenshot.png\"\r\n".data(using: .utf8)!)
        body.append("Content-Type: image/png\r\n\r\n".data(using: .utf8)!)
        body.append(imageData)
        body.append("\r\n--\(boundary)--\r\n".data(using: .utf8)!)
        request.httpBody = body

        let (data, response) = try await session.data(for: request)
        guard let http = response as? HTTPURLResponse, http.statusCode == 200 else {
            throw OMNIError.backendUnavailable
        }
        return try JSONDecoder().decode(IngestResponse.self, from: data)
    }

    // MARK: - Search

    func searchWiki(query: String, limit: Int = 10) async throws -> [WikiSearchResult] {
        guard var components = URLComponents(string: "\(baseURL)/wiki/search") else {
            throw OMNIError.backendUnavailable
        }
        components.queryItems = [
            URLQueryItem(name: "q", value: query),
            URLQueryItem(name: "limit", value: String(limit)),
        ]
        guard let url = components.url else { throw OMNIError.backendUnavailable }

        let (data, _) = try await session.data(from: url)
        let response = try JSONDecoder().decode(WikiSearchResponse.self, from: data)
        return response.results
    }

    // MARK: - Chat

    func chatWithMemory(question: String, history: [[String: String]] = []) async throws -> ChatResponse {
        let url = URL(string: "\(baseURL)/memory/chat")!
        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")

        var body: [String: Any] = ["question": question]
        if !history.isEmpty {
            body["history"] = history
        }
        request.httpBody = try JSONSerialization.data(withJSONObject: body)

        let (data, response) = try await session.data(for: request)
        guard let http = response as? HTTPURLResponse, http.statusCode == 200 else {
            throw OMNIError.backendUnavailable
        }
        return try JSONDecoder().decode(ChatResponse.self, from: data)
    }

    /// Unified chat turn — backend classifies intent then either saves to the
    /// wiki or answers from it. Frontend renders the bubble based on `kind`.
    func chatTurn(question: String, history: [[String: String]] = []) async throws -> ChatTurnResponse {
        let url = URL(string: "\(baseURL)/memory/turn")!
        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")

        var body: [String: Any] = ["question": question]
        if !history.isEmpty {
            body["history"] = history
        }
        request.httpBody = try JSONSerialization.data(withJSONObject: body)

        let (data, response) = try await session.data(for: request)
        guard let http = response as? HTTPURLResponse, http.statusCode == 200 else {
            throw OMNIError.backendUnavailable
        }
        return try JSONDecoder().decode(ChatTurnResponse.self, from: data)
    }

    // MARK: - Transcription

    func transcribe(audioFileURL: URL) async throws -> String {
        let url = URL(string: "\(baseURL)/transcribe")!
        let boundary = UUID().uuidString
        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.setValue("multipart/form-data; boundary=\(boundary)", forHTTPHeaderField: "Content-Type")

        let audioData = try Data(contentsOf: audioFileURL)
        var body = Data()
        body.append("--\(boundary)\r\n".data(using: .utf8)!)
        body.append("Content-Disposition: form-data; name=\"file\"; filename=\"recording.m4a\"\r\n".data(using: .utf8)!)
        body.append("Content-Type: audio/m4a\r\n\r\n".data(using: .utf8)!)
        body.append(audioData)
        body.append("\r\n--\(boundary)--\r\n".data(using: .utf8)!)
        request.httpBody = body

        let (data, _) = try await session.data(for: request)
        let result = try JSONDecoder().decode(TranscriptionResponse.self, from: data)
        return result.text
    }

    // MARK: - Health

    func healthCheck() async -> Bool {
        guard let url = URL(string: "\(baseURL)/health") else { return false }
        do {
            let (_, response) = try await session.data(from: url)
            return (response as? HTTPURLResponse)?.statusCode == 200
        } catch {
            return false
        }
    }
}

// MARK: - Response Types

struct IngestResponse: Codable {
    let success: Bool
    let rawFile: String
    let pagesCreated: Int
    let pagesUpdated: Int
    let summary: String

    enum CodingKeys: String, CodingKey {
        case success, summary
        case rawFile = "raw_file"
        case pagesCreated = "pages_created"
        case pagesUpdated = "pages_updated"
    }

    /// Human-readable confirmation string for the floating pill.
    var confirmationText: String {
        let total = pagesCreated + pagesUpdated
        if total == 0 { return "Saved to raw" }
        var parts: [String] = []
        if pagesCreated > 0 {
            parts.append("\(pagesCreated) page\(pagesCreated == 1 ? "" : "s") created")
        }
        if pagesUpdated > 0 {
            parts.append("\(pagesUpdated) updated")
        }
        return parts.joined(separator: ", ")
    }
}

struct TranscriptionResponse: Codable {
    let text: String
}

// MARK: - Errors

enum OMNIError: Error, LocalizedError {
    case backendUnavailable
    case transcriptionFailed

    var errorDescription: String? {
        switch self {
        case .backendUnavailable: return "OMNI Memory backend is not reachable"
        case .transcriptionFailed: return "Audio transcription failed"
        }
    }
}
