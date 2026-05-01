import SwiftUI

struct SignInView: View {
    @EnvironmentObject var authManager: AuthManager

    @State private var email = ""
    @State private var password = ""
    @State private var isSignUp = false
    @State private var isLoading = false

    var body: some View {
        VStack(spacing: 20) {
            VStack(spacing: 8) {
                PebbleLogo(size: 44)
                Text("OMNI")
                    .font(.omniDisplay(28, weight: .bold))
                    .foregroundStyle(Color.night)
            }

            Text(isSignUp ? "Create your account" : "Sign in to continue")
                .font(.omniBody(13))
                .foregroundStyle(Color.bark)

            VStack(spacing: 12) {
                TextField("Email", text: $email)
                    .textFieldStyle(.roundedBorder)
                    .textContentType(.emailAddress)

                SecureField("Password", text: $password)
                    .textFieldStyle(.roundedBorder)
                    .textContentType(isSignUp ? .newPassword : .password)
            }

            if let error = authManager.errorMessage {
                Text(error)
                    .font(.caption)
                    .foregroundStyle(Color.berry)
                    .multilineTextAlignment(.center)
            }

            Button(action: submit) {
                if isLoading {
                    ProgressView()
                        .controlSize(.small)
                        .frame(maxWidth: .infinity)
                } else {
                    Text(isSignUp ? "Create Account" : "Sign In")
                        .frame(maxWidth: .infinity)
                }
            }
            .buttonStyle(.warmth)
            .disabled(email.isEmpty || password.isEmpty || isLoading)
            .opacity(email.isEmpty || password.isEmpty || isLoading ? 0.5 : 1)

            Divider()
                .background(Color.sand)

            Button(action: { authManager.signInWithApple() }) {
                HStack {
                    Image(systemName: "apple.logo")
                    Text("Sign in with Apple")
                }
                .frame(maxWidth: .infinity)
            }
            .buttonStyle(.ghost)
            .controlSize(.large)

            Button(isSignUp ? "Already have an account? Sign In" : "Don't have an account? Sign Up") {
                isSignUp.toggle()
                authManager.errorMessage = nil
            }
            .buttonStyle(.plain)
            .font(.omniBody(12))
            .foregroundStyle(Color.warmth)
        }
        .padding(32)
        .frame(width: 320)
    }

    private func submit() {
        isLoading = true
        Task {
            if isSignUp {
                await authManager.signUp(email: email, password: password)
            } else {
                await authManager.signIn(email: email, password: password)
            }
            isLoading = false
        }
    }
}
