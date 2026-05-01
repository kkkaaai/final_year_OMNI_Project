import SwiftUI

// MARK: - OMNI Brand Design System
//
// Warm, earthy palette inspired by river pebbles.
// Canonical reference: ~/OMNI_APP/OMNI_design.md
// Tokens match globals.css in the OMNI website.
//
// Principles:
//  - Cream backgrounds, white surfaces (never pure #FFF pages)
//  - Borders over shadows (1px sand, shadows only on hover/active)
//  - Generous radii (12 default, 14–16 cards)
//  - Warmth (#A86B6B) is the single accent — no purple, no blue
//  - Darkest text is Night (#1E1A15), never pure black

struct OMNITheme {
    // MARK: - Backgrounds
    static let bgPrimary = Color(red: 249/255, green: 246/255, blue: 242/255)      // Cream #F9F6F2
    static let bgSecondary = Color(red: 240/255, green: 236/255, blue: 230/255)    // Cream Mid #F0ECE6
    static let bgDark = Color(red: 30/255,  green: 26/255,  blue: 21/255)          // Night #1E1A15
    static let bgDarkSecondary = Color(red: 58/255, green: 50/255, blue: 42/255)   // Earth-warm dark
    static let bgInputLight = Color(red: 30/255, green: 26/255, blue: 21/255).opacity(0.04)
    static let bgInputDark = Color.white.opacity(0.08)

    // Surface (used for pill / cards on cream pages)
    static let surface = Color.white

    // MARK: - Text
    static let textPrimary = Color(red: 30/255,  green: 26/255,  blue: 21/255)     // Night #1E1A15
    static let textSecondary = Color(red: 122/255, green: 112/255, blue: 98/255)   // Bark #7A7062
    static let textHint = Color(red: 176/255, green: 168/255, blue: 153/255)       // Stone #B0A899
    static let textBody = Color(red: 74/255, green: 66/255, blue: 56/255)          // Earth #4A4238

    // MARK: - Accent (Warmth — primary brand)
    static let accent = Color(red: 168/255, green: 107/255, blue: 107/255)         // Warmth #A86B6B
    static let accentLight = Color(red: 196/255, green: 144/255, blue: 144/255)    // Warmth Light #C49090
    static let accentDeep = Color(red: 139/255, green: 82/255, blue: 82/255)       // Warmth Deep #8B5252
    static let accentGlow = Color(red: 240/255, green: 222/255, blue: 222/255)     // Warmth Glow #F0DEDE
    static let accentSubtle = Color(red: 168/255, green: 107/255, blue: 107/255).opacity(0.12)

    // MARK: - Status (Semantic)
    static let green = Color(red: 107/255, green: 158/255, blue: 115/255)          // Sage #6B9E73
    static let greenLight = Color(red: 194/255, green: 223/255, blue: 198/255)     // Sage Light #C2DFC6
    static let orange = Color(red: 196/255, green: 168/255, blue: 78/255)          // Amber #C4A84E
    static let red = Color(red: 196/255, green: 122/255, blue: 80/255)             // Berry (terracotta) #C47A50
    static let info = Color(red: 90/255, green: 143/255, blue: 168/255)            // Sky #5A8FA8

    // MARK: - Borders & Shadows
    static let border = Color(red: 224/255, green: 217/255, blue: 208/255)         // Sand #E0D9D0
    static let shadowLight = Color(red: 74/255, green: 66/255, blue: 56/255).opacity(0.04)
    static let shadowMedium = Color(red: 74/255, green: 66/255, blue: 56/255).opacity(0.07)

    // MARK: - Radii (Soft-side of spectrum — never sharp)
    static let radiusSmall: CGFloat = 6
    static let radiusMedium: CGFloat = 10
    static let radiusLarge: CGFloat = 14
    static let radiusXL: CGFloat = 16

    // MARK: - Typography
    static let title = Font.system(size: 15, weight: .semibold)
    static let body = Font.system(size: 14, weight: .regular)
    static let label = Font.system(size: 14, weight: .medium)
    static let small = Font.system(size: 12, weight: .regular)
    static let caption = Font.system(size: 11, weight: .regular)
    static let micro = Font.system(size: 10, weight: .medium)

    // Serif display for brand moments (logo/headings). Georgia ships with macOS
    // and echoes Fraunces from the canonical design system.
    static let displayLarge = Font.custom("Georgia", size: 22).weight(.semibold)
    static let displayMedium = Font.custom("Georgia", size: 17).weight(.semibold)

    // MARK: - Spacing
    static let spacingXS: CGFloat = 4
    static let spacingS: CGFloat = 8
    static let spacingM: CGFloat = 12
    static let spacingL: CGFloat = 16
    static let spacingXL: CGFloat = 24

    // MARK: - Dark Mode Helpers

    static func adaptiveTextPrimary(for colorScheme: ColorScheme) -> Color {
        colorScheme == .dark ? Color(red: 249/255, green: 246/255, blue: 242/255) : textPrimary
    }

    static func adaptiveTextSecondary(for colorScheme: ColorScheme) -> Color {
        colorScheme == .dark ? Color.white.opacity(0.55) : textSecondary
    }

    static func adaptiveInputBg(for colorScheme: ColorScheme) -> Color {
        colorScheme == .dark ? bgInputDark : bgInputLight
    }

    static func adaptiveDivider(for colorScheme: ColorScheme) -> Color {
        colorScheme == .dark ? Color.white.opacity(0.08) : border.opacity(0.7)
    }

    static func adaptiveCardBg(for colorScheme: ColorScheme) -> Color {
        colorScheme == .dark ? Color.white.opacity(0.03) : bgPrimary
    }

    static func adaptiveCardHoverBg(for colorScheme: ColorScheme) -> Color {
        colorScheme == .dark ? Color.white.opacity(0.06) : bgSecondary
    }

    static func adaptiveChipBg(for colorScheme: ColorScheme) -> Color {
        colorScheme == .dark ? Color.white.opacity(0.06) : bgSecondary
    }

    static func adaptiveSurfaceBg(for colorScheme: ColorScheme) -> Color {
        colorScheme == .dark ? Color.white.opacity(0.08) : Color.white
    }

    static func adaptiveShadow(for colorScheme: ColorScheme) -> Color {
        colorScheme == .dark ? Color.black.opacity(0.3) : shadowMedium
    }
}

// MARK: - Glass Background

struct OMNIGlassBackground: View {
    var radius: CGFloat = OMNITheme.radiusLarge
    @Environment(\.colorScheme) var colorScheme

    var body: some View {
        ZStack {
            RoundedRectangle(cornerRadius: radius)
                .fill(.ultraThinMaterial)
            RoundedRectangle(cornerRadius: radius)
                .fill(colorScheme == .dark
                    ? OMNITheme.bgDark.opacity(0.85)
                    : Color.white.opacity(0.9))
            RoundedRectangle(cornerRadius: radius)
                .strokeBorder(OMNITheme.adaptiveDivider(for: colorScheme), lineWidth: 0.5)
        }
    }
}

// MARK: - Keyboard Hint Badge

struct KeyboardHintBadge: View {
    let key: String
    @Environment(\.colorScheme) var colorScheme

    var body: some View {
        Text(key)
            .font(OMNITheme.caption)
            .foregroundStyle(OMNITheme.textHint)
            .padding(.horizontal, 6)
            .padding(.vertical, 2)
            .background(
                RoundedRectangle(cornerRadius: 4)
                    .fill(OMNITheme.adaptiveChipBg(for: colorScheme))
            )
    }
}

// MARK: - Status Icon

struct StatusIcon: View {
    let status: MemoryFeedItem.Status

    var body: some View {
        switch status {
        case .processing:
            ProgressView()
                .controlSize(.mini)
                .scaleEffect(0.7)
                .frame(width: 14, height: 14)
        case .success:
            Image(systemName: "checkmark.circle.fill")
                .font(.system(size: 12))
                .foregroundStyle(OMNITheme.green)
        case .error:
            Image(systemName: "exclamationmark.circle.fill")
                .font(.system(size: 12))
                .foregroundStyle(OMNITheme.red)
        }
    }
}

// MARK: - Scale Button Style (press-to-shrink feedback)

struct ScaleButtonStyle: ButtonStyle {
    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .scaleEffect(configuration.isPressed ? 0.94 : 1.0)
            .opacity(configuration.isPressed ? 0.8 : 1.0)
            .animation(.easeOut(duration: 0.12), value: configuration.isPressed)
    }
}

// MARK: - Pulsing Activity Dot

struct PulsingDot: View {
    let color: Color
    @State private var isPulsing = false

    var body: some View {
        Circle()
            .fill(color)
            .frame(width: 6, height: 6)
            .overlay(
                Circle()
                    .fill(color.opacity(0.4))
                    .frame(width: 6, height: 6)
                    .scaleEffect(isPulsing ? 2.2 : 1.0)
                    .opacity(isPulsing ? 0 : 0.6)
            )
            .onAppear {
                withAnimation(.easeOut(duration: 1.2).repeatForever(autoreverses: false)) {
                    isPulsing = true
                }
            }
    }
}

// MARK: - Connection Status Indicator

struct ConnectionStatusDot: View {
    let isConnected: Bool

    var body: some View {
        Circle()
            .fill(isConnected ? OMNITheme.green : OMNITheme.red)
            .frame(width: 7, height: 7)
    }
}

// MARK: - Flow Layout (wrapping horizontal layout)

struct FlowLayout: Layout {
    var spacing: CGFloat = 4

    func sizeThatFits(proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) -> CGSize {
        let rows = computeRows(proposal: proposal, subviews: subviews)
        let height = rows.reduce(CGFloat.zero) { sum, row in
            sum + row.height + (sum > 0 ? spacing : 0)
        }
        return CGSize(width: proposal.width ?? 0, height: height)
    }

    func placeSubviews(in bounds: CGRect, proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) {
        let rows = computeRows(proposal: proposal, subviews: subviews)
        var y = bounds.minY
        var subviewIndex = 0

        for row in rows {
            var x = bounds.minX
            for _ in 0..<row.count {
                let size = subviews[subviewIndex].sizeThatFits(.unspecified)
                subviews[subviewIndex].place(at: CGPoint(x: x, y: y), proposal: .unspecified)
                x += size.width + spacing
                subviewIndex += 1
            }
            y += row.height + spacing
        }
    }

    private struct Row {
        var count: Int
        var height: CGFloat
    }

    private func computeRows(proposal: ProposedViewSize, subviews: Subviews) -> [Row] {
        let maxWidth = proposal.width ?? .infinity
        var rows: [Row] = []
        var currentRow = Row(count: 0, height: 0)
        var x: CGFloat = 0

        for subview in subviews {
            let size = subview.sizeThatFits(.unspecified)
            if x + size.width > maxWidth && currentRow.count > 0 {
                rows.append(currentRow)
                currentRow = Row(count: 0, height: 0)
                x = 0
            }
            currentRow.count += 1
            currentRow.height = max(currentRow.height, size.height)
            x += size.width + spacing
        }

        if currentRow.count > 0 {
            rows.append(currentRow)
        }
        return rows
    }
}
