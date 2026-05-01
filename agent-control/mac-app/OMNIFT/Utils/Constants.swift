import Foundation

enum Constants {
    static let appName = "OMNI-FT"
    static let appVersion = "1.0.0"

    // Whisper API
    static let whisperAPIEndpoint = "https://api.openai.com/v1/audio/transcriptions"
    static let whisperModel = "whisper-1"

    // Audio
    static let audioFilename = "omnift_recording.m4a"
    static let audioSampleRate: Double = 16000
    static let audioChannels = 1

    // Security limits
    static let maxUserInputLength = 500
    static let maxLLMParamLength = 500
    static let maxLLMTextLength = 5000
    static let maxScreenCoordinate = 7680
    static let maxScreenCoordinateY = 4320

    // Timing
    static let interStepSettleNanos: UInt64 = 200_000_000 // 200ms between plan steps

    // Overlay UI
    static let overlayMinHeight: CGFloat = 60
    static let overlayMaxHeight: CGFloat = 400
    static let overlayMaxWidth: CGFloat = 700
    static let overlayCornerRadius: CGFloat = 16
    static let overlayPadding: CGFloat = 40
    static let overlayDismissDelay: TimeInterval = 4.0
    static let overlayConversationDismissDelay: TimeInterval = 6.0
    static let overlayConversationMaxHeight: CGFloat = 320
    static let maxAskUserOptions = 4

    // Pebble UI
    static let pebbleRestingWidth: CGFloat = 120
    static let pebbleRestingHeight: CGFloat = 36
    static let pebbleInputWidth: CGFloat = 320
    static let pebbleDockOffset: CGFloat = 24

    // WebSocket limits
    static let maxSystemWaitSeconds: Double = 30.0

    // Peekaboo CLI
    static let peekabooPath = "/opt/homebrew/bin/peekaboo"
}
