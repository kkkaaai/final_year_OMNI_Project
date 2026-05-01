import SwiftUI

struct PebbleInputView: View {
    @ObservedObject var controller: PebbleWindowController
    @State private var inputText = ""
    @FocusState private var isTextFieldFocused: Bool

    var body: some View {
        HStack(spacing: 8) {
            if case .inputMode = controller.state {
                // Expanded: text field + send button
                TextField("Type a command...", text: $inputText)
                    .textFieldStyle(.plain)
                    .font(.omniBody(13))
                    .foregroundStyle(.white)
                    .focused($isTextFieldFocused)
                    .onSubmit { controller.submitText(inputText); inputText = "" }
                    .onExitCommand { controller.deactivateInput(); inputText = "" }

                Button(action: { controller.submitText(inputText); inputText = "" }) {
                    Image(systemName: "arrow.up.circle.fill")
                        .font(.system(size: 16))
                        .foregroundStyle(inputText.isEmpty ? Color.white.opacity(0.3) : Color.warmthLight)
                }
                .buttonStyle(.plain)
                .accessibilityLabel("Send command")
                .disabled(inputText.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
            } else {
                // Resting: pebble logo with state-based styling
                pebbleIcon

                if case .processing = controller.state {
                    ProgressView()
                        .controlSize(.mini)
                        .tint(Color.warmthLight)
                }
            }
        }
        .padding(.horizontal, 14)
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .background(
            Group {
                if case .inputMode = controller.state {
                    // Show pill background only in input mode so the text field is readable
                    ZStack {
                        RoundedRectangle(cornerRadius: Constants.pebbleRestingHeight / 2)
                            .fill(.ultraThinMaterial)
                            .environment(\.colorScheme, .dark)
                        RoundedRectangle(cornerRadius: Constants.pebbleRestingHeight / 2)
                            .fill(Color.night.opacity(0.3))
                        RoundedRectangle(cornerRadius: Constants.pebbleRestingHeight / 2)
                            .strokeBorder(Color.warmth.opacity(0.15), lineWidth: 0.5)
                    }
                } else {
                    // Resting/processing: fully transparent — just the logo floating
                    Color.clear
                }
            }
        )
        .contentShape(Rectangle())
        .onTapGesture {
            if case .inputMode = controller.state { return }
            if case .processing = controller.state { return }
            controller.activateInput()
        }
        .onChange(of: controller.state) { _, newState in
            if case .inputMode = newState {
                // Delay focus slightly to let the animation start
                Task { @MainActor in
                    try? await Task.sleep(for: .milliseconds(150))
                    isTextFieldFocused = true
                }
            } else {
                isTextFieldFocused = false
            }
        }
        .animation(.spring(response: 0.35, dampingFraction: 0.8), value: controller.state)
    }

    @ViewBuilder
    private var pebbleIcon: some View {
        switch controller.state {
        case .idle(let connected):
            FloatingPebble(filled: connected)
                .opacity(connected ? 0.6 : 0.25)

        case .processing:
            PebblePulsingLogo()

        case .inputMode:
            EmptyView()
        }
    }
}

// MARK: - Wide Organic Pebble Shape

/// A horizontally elongated pebble with organic asymmetry.
/// Drawn natively with bezier curves — not a stretched logo.
private struct FloatingPebble: View {
    var filled: Bool = true

    var body: some View {
        Canvas { context, size in
            let w = size.width
            let h = size.height

            // Organic wide pebble — slightly asymmetric, flatter on bottom
            var path = Path()
            path.move(to: CGPoint(x: w * 0.50, y: h * 0.05))
            // Top-right curve (slightly higher)
            path.addCurve(
                to: CGPoint(x: w * 0.95, y: h * 0.42),
                control1: CGPoint(x: w * 0.72, y: h * 0.02),
                control2: CGPoint(x: w * 0.92, y: h * 0.15)
            )
            // Right-bottom curve
            path.addCurve(
                to: CGPoint(x: w * 0.52, y: h * 0.95),
                control1: CGPoint(x: w * 0.98, y: h * 0.70),
                control2: CGPoint(x: w * 0.76, y: h * 0.93)
            )
            // Bottom-left curve (flatter)
            path.addCurve(
                to: CGPoint(x: w * 0.06, y: h * 0.48),
                control1: CGPoint(x: w * 0.28, y: h * 0.97),
                control2: CGPoint(x: w * 0.04, y: h * 0.75)
            )
            // Left-top curve back to start
            path.addCurve(
                to: CGPoint(x: w * 0.50, y: h * 0.05),
                control1: CGPoint(x: w * 0.08, y: h * 0.20),
                control2: CGPoint(x: w * 0.28, y: h * 0.04)
            )
            path.closeSubpath()

            if filled {
                context.fill(path, with: .color(.warmth.opacity(0.08)))
            } else {
                context.fill(path, with: .color(.warmth.opacity(0.03)))
            }
            context.stroke(path, with: .color(.warmth), lineWidth: 1.5)

            // Subtle shine mark
            var shine = Path()
            shine.move(to: CGPoint(x: w * 0.30, y: h * 0.30))
            shine.addCurve(
                to: CGPoint(x: w * 0.35, y: h * 0.34),
                control1: CGPoint(x: w * 0.33, y: h * 0.28),
                control2: CGPoint(x: w * 0.36, y: h * 0.31)
            )
            context.stroke(shine, with: .color(.warmth.opacity(0.4)), lineWidth: 1)
        }
        .frame(width: 44, height: 24)
    }
}

// MARK: - Pulsing Pebble for Processing State

private struct PebblePulsingLogo: View {
    @State private var isPulsing = false

    var body: some View {
        FloatingPebble(filled: true)
            .scaleEffect(isPulsing ? 1.08 : 1.0)
            .opacity(isPulsing ? 0.4 : 0.7)
            .animation(.easeInOut(duration: 0.7).repeatForever(autoreverses: true), value: isPulsing)
            .onAppear { isPulsing = true }
    }
}
