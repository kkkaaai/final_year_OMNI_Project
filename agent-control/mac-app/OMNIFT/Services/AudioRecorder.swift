import AVFoundation

@MainActor
final class AudioRecorder: ObservableObject {
    @Published var isRecording = false

    private var recorder: AVAudioRecorder?
    private var fileURL: URL?

    func requestPermission() async -> Bool {
        await AVCaptureDevice.requestAccess(for: .audio)
    }

    func startRecording() throws {
        let tempDir = FileManager.default.temporaryDirectory
        let url = tempDir.appendingPathComponent(Constants.audioFilename)

        let settings: [String: Any] = [
            AVFormatIDKey: Int(kAudioFormatMPEG4AAC),
            AVSampleRateKey: Constants.audioSampleRate,
            AVNumberOfChannelsKey: Constants.audioChannels,
            AVEncoderAudioQualityKey: AVAudioQuality.high.rawValue
        ]

        recorder = try AVAudioRecorder(url: url, settings: settings)
        recorder?.record()
        fileURL = url
        isRecording = true
        AppLogger.audio.info("Recording started")
    }

    func stopRecording() -> URL? {
        guard let recorder, recorder.isRecording else { return nil }
        recorder.stop()
        isRecording = false
        AppLogger.audio.info("Recording stopped")
        return fileURL
    }
}
