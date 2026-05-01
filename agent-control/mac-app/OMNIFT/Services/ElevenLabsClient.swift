import AVFoundation
import Foundation

/// ElevenLabs text-to-speech client for accessibility narration.
/// Mirrors WhisperClient pattern: external API call, API key from Secrets.
@MainActor
final class ElevenLabsClient {

    private let apiKey: String
    private let voiceId: String
    private let modelId: String
    private var player: AVAudioPlayer?
    private var currentTask: Task<Void, Never>?

    init(
        apiKey: String,
        voiceId: String = "JBFqnCBsd6RMkjVDRZzb",  // "George" — clear, neutral male
        modelId: String = "eleven_turbo_v2_5"     // Lowest latency model
    ) {
        self.apiKey = apiKey
        self.voiceId = voiceId
        self.modelId = modelId
    }

    /// Speak text aloud. Interrupts any currently playing narration.
    func speak(_ text: String) {
        currentTask?.cancel()
        player?.stop()
        player = nil

        guard !text.isEmpty else { return }

        currentTask = Task { [weak self] in
            guard let self else { return }
            do {
                let audioData = try await self.synthesize(text)
                guard !Task.isCancelled else { return }
                let audioPlayer = try AVAudioPlayer(data: audioData)
                self.player = audioPlayer
                audioPlayer.play()
            } catch {
                if !Task.isCancelled {
                    AppLogger.network.error("TTS failed: \(error.localizedDescription)")
                }
            }
        }
    }

    /// Stop current playback.
    func stop() {
        currentTask?.cancel()
        currentTask = nil
        player?.stop()
        player = nil
    }

    // MARK: - Private

    private func synthesize(_ text: String) async throws -> Data {
        let urlString = "https://api.elevenlabs.io/v1/text-to-speech/\(voiceId)"
        guard let url = URL(string: urlString) else {
            throw ElevenLabsError.invalidURL
        }

        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.setValue(apiKey, forHTTPHeaderField: "xi-api-key")
        request.timeoutInterval = 10

        let body: [String: Any] = [
            "text": String(text.prefix(500)),
            "model_id": modelId,
            "voice_settings": [
                "stability": 0.5,
                "similarity_boost": 0.75,
            ],
        ]
        request.httpBody = try JSONSerialization.data(withJSONObject: body)

        let (data, response) = try await URLSession.shared.data(for: request)

        guard let httpResponse = response as? HTTPURLResponse,
              httpResponse.statusCode == 200 else {
            let statusCode = (response as? HTTPURLResponse)?.statusCode ?? -1
            throw ElevenLabsError.synthesizeFailed(statusCode: statusCode)
        }

        return data
    }
}

enum ElevenLabsError: Error, LocalizedError {
    case invalidURL
    case synthesizeFailed(statusCode: Int)

    var errorDescription: String? {
        switch self {
        case .invalidURL:
            return "Invalid ElevenLabs URL"
        case .synthesizeFailed(let code):
            return "ElevenLabs TTS failed (HTTP \(code))"
        }
    }
}
