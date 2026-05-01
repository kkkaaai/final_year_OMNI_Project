import Foundation

enum WAVWriter {

    /// Writes raw PCM data to a temporary WAV file.
    /// Returns the file URL on success, nil on failure.
    static func write(
        pcmData: Data,
        sampleRate: Int,
        bitsPerSample: Int,
        channels: Int
    ) -> URL? {
        let byteRate = sampleRate * channels * (bitsPerSample / 8)
        let blockAlign = channels * (bitsPerSample / 8)
        let dataSize = UInt32(pcmData.count)
        let fileSize = 36 + dataSize

        var header = Data(capacity: 44)

        // RIFF header
        header.append(contentsOf: [0x52, 0x49, 0x46, 0x46]) // "RIFF"
        header.appendLittleEndian(fileSize)
        header.append(contentsOf: [0x57, 0x41, 0x56, 0x45]) // "WAVE"

        // fmt sub-chunk
        header.append(contentsOf: [0x66, 0x6D, 0x74, 0x20]) // "fmt "
        header.appendLittleEndian(UInt32(16))                 // Sub-chunk size
        header.appendLittleEndian(UInt16(1))                  // PCM format
        header.appendLittleEndian(UInt16(channels))
        header.appendLittleEndian(UInt32(sampleRate))
        header.appendLittleEndian(UInt32(byteRate))
        header.appendLittleEndian(UInt16(blockAlign))
        header.appendLittleEndian(UInt16(bitsPerSample))

        // data sub-chunk
        header.append(contentsOf: [0x64, 0x61, 0x74, 0x61]) // "data"
        header.appendLittleEndian(dataSize)

        var wavData = header
        wavData.append(pcmData)

        let url = FileManager.default.temporaryDirectory
            .appendingPathComponent("omnift_ble_recording.wav")

        do {
            try wavData.write(to: url)
            return url
        } catch {
            AppLogger.audio.error("WAVWriter: failed to write file — \(error.localizedDescription)")
            return nil
        }
    }
}

// MARK: - Little-Endian Data Helpers

private extension Data {

    mutating func appendLittleEndian(_ value: UInt16) {
        var le = value.littleEndian
        append(Data(bytes: &le, count: 2))
    }

    mutating func appendLittleEndian(_ value: UInt32) {
        var le = value.littleEndian
        append(Data(bytes: &le, count: 4))
    }
}
