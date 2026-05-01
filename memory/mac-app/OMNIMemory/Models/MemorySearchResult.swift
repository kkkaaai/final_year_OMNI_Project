import Foundation

struct WikiSearchResult: Codable, Identifiable {
    let title: String
    let path: String
    let type: String
    let summary: String
    let tags: [String]
    let score: Double
    let created: String
    let updated: String

    var id: String { path }

    var typeIcon: String {
        switch type {
        case "person":  return "person.circle"
        case "place":   return "mappin.circle"
        case "concept": return "lightbulb"
        case "project": return "folder"
        case "event":   return "calendar"
        case "topic":   return "text.book.closed"
        case "source":  return "doc"
        case "daily":   return "clock"
        default:        return "brain"
        }
    }
}

struct WikiSearchResponse: Codable {
    let results: [WikiSearchResult]
    let total: Int
    let query: String
}
