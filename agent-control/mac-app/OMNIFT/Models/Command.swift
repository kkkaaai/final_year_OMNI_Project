import Foundation

enum CommandType: Sendable {
    case openApp(name: String)
    case search(query: String)
    case volumeUp
    case volumeDown
    case volumeSet(level: Int)
    case mute
    case screenshot
    case minimize
    case quit(app: String)
    case unknown(text: String)
}

struct ParsedCommand: Sendable {
    let type: CommandType
    let rawText: String
}
