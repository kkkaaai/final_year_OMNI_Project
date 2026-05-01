import AppKit
import Foundation
import UniformTypeIdentifiers

/// Collector #8 — Unstructured file ingest via drag-and-drop.
///
/// Targets: OLD → External → Digital → Unstructured (files, screenshots, voice memos)
/// Category: Event-driven (user drops files onto the floating pill)
///
/// Accepts files dropped onto the floating pill window. Reads text files directly,
/// sends images and PDFs to the backend for processing (OCR, extraction).
@MainActor
final class DragDropCollector: MemoryCollector {

    let id = "drag-drop"
    let displayName = "File Drop"
    let targetMemoryTypes: [MemoryTargetType] = [.unstructured]
    let category: CollectorCategory = .eventDriven

    private(set) var isActive = false
    private weak var manager: CollectorManager?

    /// Supported file extensions and their handling.
    static let textExtensions: Set<String> = ["txt", "md", "json", "csv", "swift", "py", "js", "ts", "html", "css", "yml", "yaml"]
    static let imageExtensions: Set<String> = ["png", "jpg", "jpeg", "heic", "webp", "gif", "bmp", "tiff"]
    static let documentExtensions: Set<String> = ["pdf", "doc", "docx", "rtf"]

    init(manager: CollectorManager) {
        self.manager = manager
    }

    func start() async {
        isActive = true
    }

    func stop() async {
        isActive = false
    }

    // MARK: - File Handling

    /// Process dropped file URLs. Called by the floating pill's drop delegate.
    func handleDroppedFiles(_ urls: [URL]) {
        guard isActive else { return }

        for url in urls {
            Task {
                await processFile(url)
            }
        }
    }

    private func processFile(_ url: URL) async {
        let ext = url.pathExtension.lowercased()
        let filename = url.lastPathComponent

        if Self.textExtensions.contains(ext) {
            await processTextFile(url, filename: filename)
        } else if Self.imageExtensions.contains(ext) {
            await processMediaFile(url, filename: filename, type: .image)
        } else if Self.documentExtensions.contains(ext) {
            await processMediaFile(url, filename: filename, type: .pdf)
        } else {
            AppLogger.general.info("Unsupported file type: \(ext) (\(filename))")
        }
    }

    /// Text files: read content directly and emit.
    private func processTextFile(_ url: URL, filename: String) async {
        do {
            let content = try String(contentsOf: url, encoding: .utf8)
            guard !content.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else { return }

            let output = CollectorOutput(
                content: "[\(filename)]\n\(content)",
                source: .file,
                metadata: CollectorMetadata(userConfirmed: true)
            )
            await manager?.emit(output)
        } catch {
            AppLogger.general.error("Failed to read text file \(filename): \(error)")
        }
    }

    /// Images and documents: upload to backend for processing.
    private func processMediaFile(_ url: URL, filename: String, type: MediaAttachment.MediaType) async {
        let attachment = MediaAttachment(
            url: url,
            type: type,
            mimeType: mimeType(for: url.pathExtension)
        )

        let output = CollectorOutput(
            content: "Imported file: \(filename)",
            source: .file,
            media: [attachment],
            metadata: CollectorMetadata(userConfirmed: true)
        )
        await manager?.emitWithMedia(output)
    }

    private func mimeType(for ext: String) -> String {
        if let utType = UTType(filenameExtension: ext) {
            return utType.preferredMIMEType ?? "application/octet-stream"
        }
        return "application/octet-stream"
    }
}
