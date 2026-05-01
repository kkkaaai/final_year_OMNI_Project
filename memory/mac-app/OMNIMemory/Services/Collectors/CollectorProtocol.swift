import Foundation

// MARK: - Collector Output

/// Unified output format from any collector. Every collector produces these,
/// regardless of whether the source is typed text, a screenshot, or an imported file.
struct CollectorOutput: Sendable {
    let content: String
    let source: MemorySource
    let media: [MediaAttachment]
    let metadata: CollectorMetadata

    init(
        content: String,
        source: MemorySource,
        media: [MediaAttachment] = [],
        metadata: CollectorMetadata = CollectorMetadata()
    ) {
        self.content = content
        self.source = source
        self.media = media
        self.metadata = metadata
    }
}

/// File or media attachment alongside a collector output.
struct MediaAttachment: Sendable {
    enum MediaType: String, Sendable {
        case image, audio, pdf, text, other
    }

    let url: URL
    let type: MediaType
    let mimeType: String?
}

/// Metadata enriching every collector output.
struct CollectorMetadata: Sendable {
    let timestamp: Date
    let appContext: String?        // which app was active
    let windowTitle: String?       // window title if available
    let confidence: Float          // 0-1, how sure we are this is worth keeping
    let userConfirmed: Bool        // explicit save vs ambient capture

    init(
        timestamp: Date = .now,
        appContext: String? = nil,
        windowTitle: String? = nil,
        confidence: Float = 1.0,
        userConfirmed: Bool = true
    ) {
        self.timestamp = timestamp
        self.appContext = appContext
        self.windowTitle = windowTitle
        self.confidence = confidence
        self.userConfirmed = userConfirmed
    }
}

// MARK: - Collector Protocol

/// Every data collector conforms to this protocol.
///
/// Collectors are independent modules that capture memory from a single channel.
/// They can be real-time (continuous), event-driven (user-triggered), or batch (periodic).
@MainActor
protocol MemoryCollector: AnyObject {
    /// Unique identifier for this collector.
    var id: String { get }

    /// Human-readable name shown in settings UI.
    var displayName: String { get }

    /// Whether this collector is currently active and capturing.
    var isActive: Bool { get }

    /// Which MECE memory types this collector targets.
    var targetMemoryTypes: [MemoryTargetType] { get }

    /// How this collector operates.
    var category: CollectorCategory { get }

    /// Called once when the collector is registered. Setup resources here.
    func start() async

    /// Called when the collector should stop capturing. Clean up resources.
    func stop() async
}

// MARK: - MECE Memory Target Types

/// The 15 MECE memory types from the architecture plan.
/// Each collector declares which types it targets.
enum MemoryTargetType: String, Sendable {
    // NEW → Active
    case selfGenerated = "self-generated"
    case consumed = "consumed"
    case conversational = "conversational"
    // NEW → Passive
    case screenActivity = "screen-activity"
    case locationContext = "location-context"
    case behavioralPatterns = "behavioral-patterns"
    // OLD → Internal
    case accessible = "accessible"
    case latent = "latent"
    case forgotten = "forgotten"
    // OLD → External → Digital
    case structured = "structured"
    case semiStructured = "semi-structured"
    case unstructured = "unstructured"
    // OLD → External → Physical
    case written = "written"
    case printed = "printed"
    case artifacts = "artifacts"
}

// MARK: - Collector Category

/// How a collector operates — determines lifecycle and UI treatment.
enum CollectorCategory: String, Sendable {
    case realTime       // continuous, always running (clipboard, screen, location)
    case eventDriven    // triggered by user action (voice, drag-drop, camera)
    case batchImport    // one-time or periodic sync (file scan, API import)
    case intelligent    // AI-driven, runs on backend (pattern detection, prompting)
}
