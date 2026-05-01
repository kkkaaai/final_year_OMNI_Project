import Foundation

/// A node in the personal ontology graph.
struct MemoryNode: Codable, Identifiable, Hashable {
    let id: String
    let label: String
    let type: MemoryNodeType
    let content: String
    let createdAt: Date
    let source: MemorySource

    enum CodingKeys: String, CodingKey {
        case id, label, type, content, source
        case createdAt = "created_at"
    }
}

/// MECE memory type classification.
enum MemoryNodeType: String, Codable {
    // Knowledge types
    case factual        // what — facts, data points, definitions
    case procedural     // how — processes, methods, skills
    case episodic       // when/where — events, experiences, stories
    case relational     // who — people, relationships, connections

    // Structural types
    case entity         // named entity (person, place, org, project)
    case concept        // abstract idea or topic
    case preference     // personal preference or opinion
    case goal           // aspiration, plan, intention
}

/// An edge connecting two memory nodes.
struct MemoryEdge: Codable, Hashable {
    let source: String
    let target: String
    let relationship: String
    let weight: Double
    let createdAt: Date

    enum CodingKeys: String, CodingKey {
        case source, target, relationship, weight
        case createdAt = "created_at"
    }
}
