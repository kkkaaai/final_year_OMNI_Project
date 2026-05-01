import Foundation

/// Whisper transcription client.
/// In proxy mode: calls Supabase edge function with user's JWT.
/// In dev mode: calls OpenAI directly with API key.
actor WhisperClient {
    private let endpointURL: String
    private let authHeader: String

    /// Create a WhisperClient that routes through the Supabase proxy.
    init(supabaseToken: String) {
        self.endpointURL = "\(Secrets.supabaseURL)/functions/v1/whisper"
        self.authHeader = "Bearer \(supabaseToken)"
    }

    /// Create a WhisperClient for dev mode (direct OpenAI).
    init(apiKey: String) {
        self.endpointURL = Constants.whisperAPIEndpoint
        self.authHeader = "Bearer \(apiKey)"
    }

    func transcribe(audioFileURL: URL) async throws -> String {
        var request = URLRequest(url: URL(string: endpointURL)!)
        request.httpMethod = "POST"
        request.setValue(authHeader, forHTTPHeaderField: "Authorization")

        let boundary = UUID().uuidString
        request.setValue("multipart/form-data; boundary=\(boundary)", forHTTPHeaderField: "Content-Type")

        var body = Data()

        // File field
        body.appendString("--\(boundary)\r\n")
        body.appendString("Content-Disposition: form-data; name=\"file\"; filename=\"\(audioFileURL.lastPathComponent)\"\r\n")
        let contentType = audioFileURL.pathExtension.lowercased() == "wav" ? "audio/wav" : "audio/m4a"
        body.appendString("Content-Type: \(contentType)\r\n\r\n")
        body.append(try Data(contentsOf: audioFileURL))
        body.appendString("\r\n")

        // Model field
        body.appendString("--\(boundary)\r\n")
        body.appendString("Content-Disposition: form-data; name=\"model\"\r\n\r\n")
        body.appendString("\(Constants.whisperModel)\r\n")

        // Closing boundary
        body.appendString("--\(boundary)--\r\n")

        request.httpBody = body

        let (data, response) = try await URLSession.shared.data(for: request)

        guard let httpResponse = response as? HTTPURLResponse, httpResponse.statusCode == 200 else {
            let statusCode = (response as? HTTPURLResponse)?.statusCode ?? -1
            AppLogger.network.error("Whisper API returned status \(statusCode)")
            throw WhisperError.transcriptionFailed(statusCode: statusCode)
        }

        let result = try JSONDecoder().decode(WhisperResponse.self, from: data)
        AppLogger.network.info("Transcription received: \(result.text)")
        return result.text
    }
}

private struct WhisperResponse: Decodable {
    let text: String
}

enum WhisperError: Error, LocalizedError {
    case transcriptionFailed(statusCode: Int)

    var errorDescription: String? {
        switch self {
        case .transcriptionFailed(let code):
            return "Whisper transcription failed (HTTP \(code))"
        }
    }
}

private extension Data {
    mutating func appendString(_ string: String) {
        if let data = string.data(using: .utf8) {
            append(data)
        }
    }
}
