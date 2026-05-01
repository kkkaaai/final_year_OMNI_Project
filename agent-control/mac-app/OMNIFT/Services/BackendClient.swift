import Foundation

@MainActor
final class BackendClient: ObservableObject {
    private let baseURL: String

    init(baseURL: String = "http://localhost:8000") {
        self.baseURL = baseURL
    }

    // MARK: - Orchestration

    /// Send transcript + context to backend.
    /// When auth token is present, it's forwarded to the proxy for billing.
    func orchestrateV2(
        transcript: String,
        frontmostApp: String,
        screenContext: String? = nil,
        screenshotBase64: String? = nil,
        authToken: String? = nil
    ) async throws -> BackendOrchestrateResponse {
        let endpoint = "\(baseURL)/orchestrate/"

        guard let url = URL(string: endpoint) else {
            throw BackendError.invalidResponse
        }

        let requestBody = BackendOrchestrateRequest(
            transcript: transcript,
            frontmost_app: frontmostApp,
            screen_context: screenContext,
            screenshot_b64: screenshotBase64
        )

        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        if let token = authToken {
            request.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization")
        }
        request.timeoutInterval = 90  // Agentic loop = multiple LLM turns + execution
        request.httpBody = try JSONEncoder().encode(requestBody)

        let (data, response) = try await URLSession.shared.data(for: request)

        guard let httpResponse = response as? HTTPURLResponse else {
            throw BackendError.invalidResponse
        }

        guard httpResponse.statusCode == 200 else {
            throw BackendError.serverError(httpResponse.statusCode)
        }

        let result = try JSONDecoder().decode(BackendOrchestrateResponse.self, from: data)

        AppLogger.network.info("Backend v2: \(result.actions_executed)/\(result.actions_planned) actions, success=\(result.success)")
        return result
    }

    // MARK: - Health Check

    func ping() async -> Bool {
        guard let url = URL(string: "\(baseURL)/health") else { return false }

        do {
            let (data, response) = try await URLSession.shared.data(from: url)
            guard let httpResponse = response as? HTTPURLResponse,
                  httpResponse.statusCode == 200 else {
                AppLogger.network.warning("Backend is offline")
                return false
            }

            let health = try JSONDecoder().decode(BackendHealthResponse.self, from: data)
            AppLogger.network.info("Backend v\(health.version) reachable (browser: \(health.browser_connected))")
            return true
        } catch {
            AppLogger.network.error("Backend is offline: \(error)")
            return false
        }
    }
}

// MARK: - Request/Response Models

struct BackendOrchestrateRequest: Codable, Sendable {
    let transcript: String
    let frontmost_app: String
    let screen_context: String?
    let screenshot_b64: String?
}

struct BackendOrchestrateResponse: Codable, Sendable {
    let transcript: String
    let actions_planned: Int
    let actions_executed: Int
    let success: Bool
    let message: String
    let results: [BackendActionResult]
    let memories_recalled: Int
    let execution_id: Int?
}

struct BackendActionResult: Codable, Sendable {
    let action_type: String
    let target: String?
    let success: Bool
    let message: String
    let verified: Bool?
    let verification_details: String?
}

struct BackendHealthResponse: Codable, Sendable {
    let status: String
    let version: String
    let workspace_exists: Bool
    let memory_file_exists: Bool
    let browser_connected: Bool
    let peekaboo_available: Bool
}

// MARK: - Feedback

extension BackendClient {
    func submitFeedback(executionId: Int, failureType: String, skillName: String? = nil) async -> Bool {
        guard let url = URL(string: "\(baseURL)/feedback/submit/\(executionId)") else { return false }

        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.timeoutInterval = 10

        var body: [String: Any] = ["failure_type": failureType]
        if let skill = skillName { body["skill_name"] = skill }

        request.httpBody = try? JSONSerialization.data(withJSONObject: body)

        do {
            let (_, response) = try await URLSession.shared.data(for: request)
            let status = (response as? HTTPURLResponse)?.statusCode ?? 0
            return status == 200
        } catch {
            AppLogger.network.warning("Feedback submit failed: \(error.localizedDescription)")
            return false
        }
    }
}

// MARK: - Feedback Queue (offline resilience)

struct PendingFeedback: Codable {
    let executionId: Int
    let failureType: String
    let skillName: String?
    let timestamp: Date
}

enum FeedbackQueue {
    private static let key = "com.omnift.pendingFeedback"

    static func enqueue(_ item: PendingFeedback) {
        var queue = load()
        queue.append(item)
        save(queue)
    }

    static func flush(using client: BackendClient) async {
        let queue = load()
        guard !queue.isEmpty else { return }

        var remaining: [PendingFeedback] = []
        for item in queue {
            let sent = await client.submitFeedback(
                executionId: item.executionId,
                failureType: item.failureType,
                skillName: item.skillName
            )
            if !sent { remaining.append(item) }
        }
        save(remaining)
    }

    private static func load() -> [PendingFeedback] {
        guard let data = UserDefaults.standard.data(forKey: key) else { return [] }
        return (try? JSONDecoder().decode([PendingFeedback].self, from: data)) ?? []
    }

    private static func save(_ queue: [PendingFeedback]) {
        let data = try? JSONEncoder().encode(queue)
        UserDefaults.standard.set(data, forKey: key)
    }
}

enum BackendError: LocalizedError {
    case invalidResponse
    case serverError(Int)

    var errorDescription: String? {
        switch self {
        case .invalidResponse: return "Invalid response from backend"
        case .serverError(let code): return "Backend returned status \(code)"
        }
    }
}
