import AppKit
import CoreGraphics
import Foundation
import ImageIO
import UniformTypeIdentifiers

/// An attachment staged in the floating pill before submission.
struct PillAttachment: Identifiable, Equatable {
    let id: UUID
    let url: URL
    let filename: String
    let fileType: FileType
    let thumbnail: NSImage?
    let fileSize: Int64

    /// Maximum file size allowed per attachment (50 MB).
    static let maxFileSize: Int64 = 50_000_000

    init?(url: URL) {
        let size = (try? FileManager.default.attributesOfItem(atPath: url.path)[.size] as? Int64) ?? 0
        guard size <= Self.maxFileSize else { return nil }

        self.id = UUID()
        self.url = url
        self.filename = url.lastPathComponent
        self.fileType = FileType.detect(from: url)
        self.fileSize = size
        self.thumbnail = Self.generateThumbnail(url: url, type: self.fileType)
    }

    var fileSizeLabel: String {
        ByteCountFormatter.string(fromByteCount: fileSize, countStyle: .file)
    }

    var typeIcon: String {
        switch fileType {
        case .image:  return "photo"
        case .pdf:    return "doc.richtext"
        case .text:   return "doc.text"
        case .other:  return "doc"
        }
    }

    // MARK: - File Type

    /// Accepted file types for attachment.
    static let allowedTypes: [UTType] = [.image, .pdf, .plainText, .sourceCode, .rtf, .json]

    static func isAllowedType(url: URL) -> Bool {
        guard let utType = UTType(filenameExtension: url.pathExtension) else { return false }
        return allowedTypes.contains { utType.conforms(to: $0) }
    }

    enum FileType: Equatable {
        case image
        case pdf
        case text
        case other

        static func detect(from url: URL) -> FileType {
            guard let utType = UTType(filenameExtension: url.pathExtension) else { return .other }
            if utType.conforms(to: .image) { return .image }
            if utType.conforms(to: .pdf) { return .pdf }
            if utType.conforms(to: .plainText) || utType.conforms(to: .sourceCode) { return .text }
            return .other
        }
    }

    // MARK: - Thumbnail (uses CGImageSource to avoid full image decode)

    private static func generateThumbnail(url: URL, type: FileType) -> NSImage? {
        guard type == .image else { return nil }
        guard let source = CGImageSourceCreateWithURL(url as CFURL, nil) else { return nil }

        let options: [CFString: Any] = [
            kCGImageSourceThumbnailMaxPixelSize: 48,
            kCGImageSourceCreateThumbnailFromImageAlways: true,
            kCGImageSourceCreateThumbnailWithTransform: true,
        ]
        guard let cgImage = CGImageSourceCreateThumbnailAtIndex(source, 0, options as CFDictionary) else {
            return nil
        }
        return NSImage(cgImage: cgImage, size: NSSize(width: 24, height: 24))
    }

    // MARK: - Equatable (ignore thumbnail for comparison)

    static func == (lhs: PillAttachment, rhs: PillAttachment) -> Bool {
        lhs.id == rhs.id
    }
}
