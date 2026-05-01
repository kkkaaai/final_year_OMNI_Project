import Foundation

/// A single item in the floating pill's memory feed.
struct MemoryFeedItem: Identifiable, Equatable {
    let id: UUID
    let content: String
    let source: MemorySource
    let timestamp: Date
    var status: Status

    init(
        id: UUID = UUID(),
        content: String,
        source: MemorySource,
        timestamp: Date = Date(),
        status: Status = .success
    ) {
        self.id = id
        self.content = content
        self.source = source
        self.timestamp = timestamp
        self.status = status
    }

    enum Status: Equatable {
        case processing
        case success
        case error(String)
    }

    var sourceIcon: String {
        switch source {
        case .text:      return "keyboard"
        case .voice:     return "mic.fill"
        case .clipboard: return "doc.on.clipboard"
        case .screen:    return "camera.viewfinder"
        case .file:      return "doc.fill"
        case .api:       return "arrow.down.circle"
        }
    }

    var sourceLabel: String {
        switch source {
        case .text:      return "text"
        case .voice:     return "voice"
        case .clipboard: return "clipboard"
        case .screen:    return "screen"
        case .file:      return "file"
        case .api:       return "api"
        }
    }

    var relativeTime: String {
        let interval = Date().timeIntervalSince(timestamp)
        if interval < 5 { return "just now" }
        if interval < 60 { return "\(Int(interval))s ago" }
        if interval < 3600 { return "\(Int(interval / 60))m ago" }
        if interval < 86400 { return "\(Int(interval / 3600))h ago" }
        return "\(Int(interval / 86400))d ago"
    }
}
