import SwiftUI

// MARK: - OMNI Brand Colors
// Source: OMNI_design.md — keep in sync with website design tokens

extension Color {
    // Primary (Berry)
    static let warmth      = Color(red: 168/255, green: 107/255, blue: 107/255) // #A86B6B
    static let warmthLight = Color(red: 196/255, green: 144/255, blue: 144/255) // #C49090
    static let warmthGlow  = Color(red: 240/255, green: 222/255, blue: 222/255) // #F0DEDE
    static let warmthDeep  = Color(red: 139/255, green: 82/255,  blue: 82/255)  // #8B5252

    // Neutrals (Earth)
    static let cream    = Color(red: 249/255, green: 246/255, blue: 242/255) // #F9F6F2
    static let creamMid = Color(red: 240/255, green: 236/255, blue: 230/255) // #F0ECE6
    static let sand     = Color(red: 224/255, green: 217/255, blue: 208/255) // #E0D9D0
    static let stone    = Color(red: 176/255, green: 168/255, blue: 153/255) // #B0A899
    static let bark     = Color(red: 122/255, green: 112/255, blue: 98/255)  // #7A7062
    static let earth    = Color(red: 74/255,  green: 66/255,  blue: 56/255)  // #4A4238
    static let night    = Color(red: 30/255,  green: 26/255,  blue: 21/255)  // #1E1A15

    // Semantic
    static let sage  = Color(red: 107/255, green: 158/255, blue: 115/255) // #6B9E73
    static let sky   = Color(red: 90/255,  green: 143/255, blue: 168/255) // #5A8FA8
    static let berry = Color(red: 196/255, green: 122/255, blue: 80/255)  // #C47A50
    static let error = berry
    static let amber = Color(red: 196/255, green: 168/255, blue: 78/255)  // #C4A84E
}

// MARK: - OMNI Brand Fonts

extension Font {
    /// Fraunces display serif — headings, logo, feature titles
    static func omniDisplay(_ size: CGFloat, weight: Font.Weight = .semibold) -> Font {
        .custom("Fraunces", size: size).weight(weight)
    }

    /// General Sans body — UI text, buttons, labels
    static func omniBody(_ size: CGFloat, weight: Font.Weight = .regular) -> Font {
        .custom("General Sans", size: size).weight(weight)
    }
}

// MARK: - Pebble Logo Shape

/// The OMNI pebble logo as a native SwiftUI view.
/// Matches the SVG in website/src/app/icon.svg exactly.
struct PebbleLogo: View {
    var size: CGFloat = 28
    var filled: Bool = false

    var body: some View {
        Canvas { context, canvasSize in
            let scale = canvasSize.width / 64

            // Main pebble shape
            var pebble = Path()
            pebble.move(to: CGPoint(x: 32 * scale, y: 6 * scale))
            pebble.addCurve(
                to: CGPoint(x: 8 * scale, y: 30 * scale),
                control1: CGPoint(x: 18 * scale, y: 5 * scale),
                control2: CGPoint(x: 7 * scale, y: 15 * scale)
            )
            pebble.addCurve(
                to: CGPoint(x: 32 * scale, y: 52 * scale),
                control1: CGPoint(x: 9 * scale, y: 44 * scale),
                control2: CGPoint(x: 19 * scale, y: 52 * scale)
            )
            pebble.addCurve(
                to: CGPoint(x: 56 * scale, y: 30 * scale),
                control1: CGPoint(x: 45 * scale, y: 52 * scale),
                control2: CGPoint(x: 55 * scale, y: 43 * scale)
            )
            pebble.addCurve(
                to: CGPoint(x: 32 * scale, y: 6 * scale),
                control1: CGPoint(x: 57 * scale, y: 17 * scale),
                control2: CGPoint(x: 46 * scale, y: 7 * scale)
            )
            pebble.closeSubpath()

            if filled {
                context.fill(pebble, with: .color(.warmth))
            } else {
                context.fill(pebble, with: .color(.warmth.opacity(0.15)))
            }
            context.stroke(pebble, with: .color(.warmth), lineWidth: 2 * scale)

            // Shine mark 1
            var shine1 = Path()
            shine1.move(to: CGPoint(x: 22 * scale, y: 22 * scale))
            shine1.addCurve(
                to: CGPoint(x: 23 * scale, y: 23 * scale),
                control1: CGPoint(x: 23 * scale, y: 21 * scale),
                control2: CGPoint(x: 24 * scale, y: 22 * scale)
            )
            context.stroke(shine1, with: .color(.warmth.opacity(0.5)), lineWidth: 1.2 * scale)

            // Shine mark 2
            var shine2 = Path()
            shine2.move(to: CGPoint(x: 20 * scale, y: 25 * scale))
            shine2.addCurve(
                to: CGPoint(x: 20.5 * scale, y: 25.8 * scale),
                control1: CGPoint(x: 21 * scale, y: 24.5 * scale),
                control2: CGPoint(x: 21.5 * scale, y: 25.5 * scale)
            )
            context.stroke(shine2, with: .color(.warmth.opacity(0.4)), lineWidth: 1 * scale)
        }
        .frame(width: size, height: size * 58 / 64)
    }
}

// MARK: - Menu Bar Template Image

extension PebbleLogo {
    /// 18x18 template NSImage for menu bar use.
    /// macOS handles light/dark tinting automatically via isTemplate.
    static let menuBarImage: NSImage = {
        let size = NSSize(width: 18, height: 18)
        let image = NSImage(size: size, flipped: true) { rect in
            let scale = rect.width / 64

            let path = NSBezierPath()
            path.move(to: NSPoint(x: 32 * scale, y: 6 * scale))
            path.curve(
                to: NSPoint(x: 8 * scale, y: 30 * scale),
                controlPoint1: NSPoint(x: 18 * scale, y: 5 * scale),
                controlPoint2: NSPoint(x: 7 * scale, y: 15 * scale)
            )
            path.curve(
                to: NSPoint(x: 32 * scale, y: 52 * scale),
                controlPoint1: NSPoint(x: 9 * scale, y: 44 * scale),
                controlPoint2: NSPoint(x: 19 * scale, y: 52 * scale)
            )
            path.curve(
                to: NSPoint(x: 56 * scale, y: 30 * scale),
                controlPoint1: NSPoint(x: 45 * scale, y: 52 * scale),
                controlPoint2: NSPoint(x: 55 * scale, y: 43 * scale)
            )
            path.curve(
                to: NSPoint(x: 32 * scale, y: 6 * scale),
                controlPoint1: NSPoint(x: 57 * scale, y: 17 * scale),
                controlPoint2: NSPoint(x: 46 * scale, y: 7 * scale)
            )
            path.close()

            NSColor.black.setFill()
            path.fill()
            return true
        }
        image.isTemplate = true
        return image
    }()
}

// MARK: - Branded Button Styles

struct WarmthButtonStyle: ButtonStyle {
    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(.omniBody(14, weight: .semibold))
            .foregroundStyle(.white)
            .padding(.horizontal, 24)
            .padding(.vertical, 12)
            .background(
                RoundedRectangle(cornerRadius: 12)
                    .fill(configuration.isPressed ? Color.warmthDeep : .warmth)
            )
            .shadow(color: .warmth.opacity(configuration.isPressed ? 0.3 : 0.18), radius: configuration.isPressed ? 8 : 4, y: 2)
            .scaleEffect(configuration.isPressed ? 0.98 : 1)
            .animation(.easeOut(duration: 0.15), value: configuration.isPressed)
    }
}

struct GhostButtonStyle: ButtonStyle {
    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(.omniBody(14, weight: .semibold))
            .foregroundStyle(Color.earth)
            .padding(.horizontal, 24)
            .padding(.vertical, 12)
            .background(
                RoundedRectangle(cornerRadius: 12)
                    .fill(configuration.isPressed ? Color.sand : Color.creamMid)
            )
            .animation(.easeOut(duration: 0.15), value: configuration.isPressed)
    }
}

extension ButtonStyle where Self == WarmthButtonStyle {
    static var warmth: WarmthButtonStyle { WarmthButtonStyle() }
}

extension ButtonStyle where Self == GhostButtonStyle {
    static var ghost: GhostButtonStyle { GhostButtonStyle() }
}
