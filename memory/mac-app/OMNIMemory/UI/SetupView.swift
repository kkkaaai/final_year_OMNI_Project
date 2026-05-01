import SwiftUI

struct SetupView: View {
    @State private var anthropicKey = ""
    @State private var openaiKey = ""
    @State private var skipOpenAI = false
    @State private var isSaving = false

    var onComplete: () -> Void

    var body: some View {
        VStack(spacing: 0) {
            // Header
            VStack(spacing: 8) {
                Image(systemName: "brain.head.profile")
                    .font(.system(size: 40))
                    .foregroundStyle(OMNITheme.accent)

                Text("Welcome to OMNI Memory")
                    .font(.system(size: 20, weight: .semibold))

                Text("Enter your API keys to get started.\nKeys are stored securely in your Mac's Keychain.")
                    .font(OMNITheme.body)
                    .foregroundStyle(.secondary)
                    .multilineTextAlignment(.center)
                    .frame(maxWidth: 340)
            }
            .padding(.top, 32)
            .padding(.bottom, 24)

            // Form
            VStack(alignment: .leading, spacing: 16) {
                // Anthropic (required)
                VStack(alignment: .leading, spacing: 4) {
                    Text("Anthropic API Key")
                        .font(OMNITheme.label)
                    SecureField("sk-ant-...", text: $anthropicKey)
                        .textFieldStyle(.roundedBorder)
                    Text("Required — powers wiki ingestion and chat.")
                        .font(OMNITheme.caption)
                        .foregroundStyle(.secondary)
                }

                // OpenAI (optional)
                VStack(alignment: .leading, spacing: 4) {
                    HStack {
                        Text("OpenAI API Key")
                            .font(OMNITheme.label)
                        if skipOpenAI {
                            Text("skipped")
                                .font(OMNITheme.caption)
                                .foregroundStyle(.secondary)
                        }
                    }

                    if !skipOpenAI {
                        SecureField("sk-...", text: $openaiKey)
                            .textFieldStyle(.roundedBorder)
                    }

                    Button {
                        skipOpenAI.toggle()
                        if skipOpenAI { openaiKey = "" }
                    } label: {
                        Text(skipOpenAI ? "Add OpenAI key" : "Skip for now")
                            .font(OMNITheme.caption)
                    }
                    .buttonStyle(.plain)
                    .foregroundStyle(OMNITheme.accent)

                    if skipOpenAI {
                        Text("You can add this later in Settings if you need voice capture.")
                            .font(OMNITheme.caption)
                            .foregroundStyle(.secondary)
                    } else {
                        Text("Used for voice capture (Whisper transcription).")
                            .font(OMNITheme.caption)
                            .foregroundStyle(.secondary)
                    }
                }
            }
            .padding(.horizontal, 32)

            Spacer()

            // Button
            Button {
                save()
            } label: {
                Text(isSaving ? "Setting up..." : "Get Started")
                    .frame(maxWidth: .infinity)
                    .padding(.vertical, 8)
            }
            .buttonStyle(.borderedProminent)
            .tint(OMNITheme.accent)
            .disabled(!isValid || isSaving)
            .padding(.horizontal, 32)
            .padding(.bottom, 24)
        }
        .frame(width: 420, height: 440)
    }

    private var isValid: Bool {
        !anthropicKey.trimmingCharacters(in: .whitespaces).isEmpty
            && (skipOpenAI || !openaiKey.trimmingCharacters(in: .whitespaces).isEmpty)
    }

    private func save() {
        isSaving = true
        KeychainHelper.save(token: anthropicKey.trimmingCharacters(in: .whitespaces),
                            forKey: "anthropic-api-key")
        if !openaiKey.trimmingCharacters(in: .whitespaces).isEmpty {
            KeychainHelper.save(token: openaiKey.trimmingCharacters(in: .whitespaces),
                                forKey: "openai-api-key")
        }
        onComplete()
    }
}
