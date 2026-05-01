import Foundation

enum Constants {
    static let appName = "OMNI Memory"
    static let appVersion = "0.1.0"

    // Audio
    static let audioSampleRate: Double = 16000
    static let audioChannels = 1

    // Floating Pill — Collapsed (3-button bar: capture | ask | mic)
    static let pillRestingWidth: CGFloat = 240
    static let pillRestingHeight: CGFloat = 40
    static let pillBottomInset: CGFloat = 6
    static let pillWindowHeight: CGFloat = pillRestingHeight + pillBottomInset * 2
    static let pillInputWidth: CGFloat = 420
    static let pillDockOffset: CGFloat = 10

    // Sub-button widths within the collapsed pill
    static let pillButtonHeight: CGFloat = 32
    static let pillCaptureButtonWidth: CGFloat = 44
    static let pillAskButtonWidth: CGFloat = 150
    static let pillMicButtonWidth: CGFloat = 24
    static let pillButtonSpacing: CGFloat = 6

    // Floating Pill — Minimized (tiny dot, click to restore)
    static let pillMinimizedSize: CGFloat = 34
    static let pillMinimizedWindowHeight: CGFloat = pillMinimizedSize + pillBottomInset * 2

    // Floating Pill — Expanded
    static let pillExpandedWidth: CGFloat = 480
    static let pillExpandedHeight: CGFloat = 520
    static let pillExpandedRadius: CGFloat = 16
    static let pillHeaderHeight: CGFloat = 44
    static let pillInputMinHeight: CGFloat = 52

    // Animation
    static let springResponse: Double = 0.35
    static let springDamping: Double = 0.78
    static let panelExpandDuration: Double = 0.28
    static let confirmationDisplayTime: Double = 3.0

    // Limits
    static let maxUserInputLength = 2000
    static let maxFeedItems = 50
    static let feedItemTruncationThreshold = 80
    static let maxAttachments = 5
}

// MARK: - Notification Names

extension Notification.Name {
    static let rememberThis = Notification.Name("com.omnimemory.rememberThis")
}
