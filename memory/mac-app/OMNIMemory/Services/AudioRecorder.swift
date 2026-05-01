import AVFoundation
import Foundation

/// Simple push-to-talk audio recorder for voice memory capture.
@MainActor
final class AudioRecorder: ObservableObject {

    @Published var isRecording = false

    private var recorder: AVAudioRecorder?
    private var outputURL: URL?

    func requestPermission() async -> Bool {
        await withCheckedContinuation { continuation in
            AVCaptureDevice.requestAccess(for: .audio) { granted in
                continuation.resume(returning: granted)
            }
        }
    }

    func startRecording() throws {
        let url = FileManager.default.temporaryDirectory
            .appendingPathComponent("omni_recording_\(UUID().uuidString).m4a")

        let settings: [String: Any] = [
            AVFormatIDKey: Int(kAudioFormatMPEG4AAC),
            AVSampleRateKey: 16000.0,
            AVNumberOfChannelsKey: 1,
            AVEncoderAudioQualityKey: AVAudioQuality.high.rawValue,
        ]

        let rec = try AVAudioRecorder(url: url, settings: settings)
        rec.record()

        self.recorder = rec
        self.outputURL = url
        self.isRecording = true
    }

    func stopRecording() -> URL? {
        recorder?.stop()
        isRecording = false
        let url = outputURL
        recorder = nil
        outputURL = nil
        return url
    }
}
