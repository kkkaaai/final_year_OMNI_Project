import Foundation

struct ChatResponse: Codable {
    let answer: String
    let sources: [ChatSource]
}

/// Unified response from POST /memory/turn — Claude classified the user's
/// message as either a save (memorise) or an answer (retrieve from wiki).
struct ChatTurnResponse: Codable {
    let kind: String          // "saved" or "answer"
    let message: String
    let sources: [ChatSource]
    let saved: SavedSummary?

    var isSaved: Bool { kind == "saved" }
}

struct SavedSummary: Codable {
    let rawFile: String
    let pagesCreated: Int
    let pagesUpdated: Int
    let tasksAdded: Int

    enum CodingKeys: String, CodingKey {
        case rawFile = "raw_file"
        case pagesCreated = "pages_created"
        case pagesUpdated = "pages_updated"
        case tasksAdded = "tasks_added"
    }
}

struct ChatSource: Codable, Identifiable {
    let title: String
    let path: String
    let type: String
    let summary: String

    var id: String { path }

    var typeIcon: String {
        switch type {
        case "person":  return "person.circle"
        case "place":   return "mappin.circle"
        case "concept": return "lightbulb"
        case "project": return "folder"
        case "event":   return "calendar"
        case "topic":   return "text.book.closed"
        default:        return "brain"
        }
    }
}
