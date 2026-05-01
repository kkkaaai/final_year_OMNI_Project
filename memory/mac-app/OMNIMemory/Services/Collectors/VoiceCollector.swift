import AppKit
import AVFoundation
import Foundation

/// Collector #6 — Self-generated memory via voice (push-to-talk).
///
/// Targets: NEW → Active → Self-generated (thoughts, ideas, decisions, plans)
/// Category: Event-driven (user holds Fn to speak)
///
/// Records audio while Fn is held, sends to backend for Whisper transcription,
/// then emits the transcribed text as a CollectorOutput.
@MainActor
final class VoiceCollector: MemoryCollector {

    let id = "voice"
    let displayName = "Voice Input"
    let targetMemoryTypes: [MemoryTargetType] = [.selfGenerated]
    let category: CollectorCategory = .eventDriven

    private(set) var isActive = false
    @Published var isRecording = false

    private weak var manager: CollectorManager?
    private let audioRecorder: AudioRecorder
    private let backendClient: BackendClient

    init(manager: CollectorManager, audioRecorder: AudioRecorder, backendClient: BackendClient) {
        self.manager = manager
        self.audioRecorder = audioRecorder
        self.backendClient = backendClient
    }

    func start() async {
        isActive = true
    }

    func stop() async {
        isActive = false
        if isRecording {
            _ = audioRecorder.stopRecording()
            isRecording = false
        }
    }

    /// Start recording — called when Fn is pressed.
    func beginCapture() {
        guard isActive else { return }
        do {
            try audioRecorder.startRecording()
            isRecording = true
        } catch {
            AppLogger.audio.error("Voice recording failed to start: \(error)")
        }
    }

    /// Stop recording and process — called when Fn is released.
    func endCapture() async {
        guard isRecording else { return }
        isRecording = false

        guard let fileURL = audioRecorder.stopRecording() else {
            AppLogger.audio.error("No audio file after recording")
            return
        }

        defer { try? FileManager.default.removeItem(at: fileURL) }

        do {
            let transcription = try await backendClient.transcribe(audioFileURL: fileURL)
            guard !transcription.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else { return }

            let output = CollectorOutput(
                content: transcription,
                source: .voice,
                metadata: CollectorMetadata(
                    appContext: NSWorkspace.shared.frontmostApplication?.localizedName,
                    userConfirmed: true
                )
            )
            await manager?.emit(output)
        } catch {
            AppLogger.audio.error("Voice transcription failed: \(error)")
        }
    }
}
