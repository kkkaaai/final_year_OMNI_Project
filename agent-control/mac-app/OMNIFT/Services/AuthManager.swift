import AuthenticationServices
import Foundation

/// Manages Supabase authentication: email/password + Sign in with Apple.
/// Stores tokens in Keychain via KeychainHelper.
@MainActor
final class AuthManager: NSObject, ObservableObject {

    @Published private(set) var isAuthenticated = false
    @Published private(set) var userEmail: String?
    @Published var errorMessage: String?

    private(set) var accessToken: String?
    private var refreshToken: String?
    private var tokenExpiresAt: Date?
    private var refreshTask: Task<Void, Never>?

    private let supabaseURL: String
    private let supabaseAnonKey: String

    override init() {
        self.supabaseURL = Secrets.supabaseURL
        self.supabaseAnonKey = Secrets.supabaseAnonKey
        super.init()
        restoreSession()
    }

    // MARK: - Email/Password Auth

    func signIn(email: String, password: String) async {
        errorMessage = nil
        let url = URL(string: "\(supabaseURL)/auth/v1/token?grant_type=password")!

        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.setValue(supabaseAnonKey, forHTTPHeaderField: "apikey")
        request.httpBody = try? JSONEncoder().encode(["email": email, "password": password])

        do {
            let (data, response) = try await URLSession.shared.data(for: request)
            guard let http = response as? HTTPURLResponse else { return }

            if http.statusCode == 200 {
                try handleAuthResponse(data)
            } else {
                let error = try? JSONDecoder().decode(AuthError.self, from: data)
                let msg = error?.error_description ?? error?.msg ?? String(data: data, encoding: .utf8) ?? "Unknown"
                errorMessage = "Sign in failed: \(msg)"
            }
        } catch {
            errorMessage = "Network error: \(error.localizedDescription)"
        }
    }

    func signUp(email: String, password: String) async {
        errorMessage = nil
        let url = URL(string: "\(supabaseURL)/auth/v1/signup")!

        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.setValue(supabaseAnonKey, forHTTPHeaderField: "apikey")
        request.httpBody = try? JSONEncoder().encode(["email": email, "password": password])

        do {
            let (data, response) = try await URLSession.shared.data(for: request)
            guard let http = response as? HTTPURLResponse else { return }

            if http.statusCode == 200 {
                try handleAuthResponse(data)
            } else {
                let error = try? JSONDecoder().decode(AuthError.self, from: data)
                errorMessage = error?.error_description ?? "Sign up failed (HTTP \(http.statusCode))"
            }
        } catch {
            errorMessage = "Network error: \(error.localizedDescription)"
        }
    }

    // MARK: - Sign in with Apple

    func signInWithApple() {
        let request = ASAuthorizationAppleIDProvider().createRequest()
        request.requestedScopes = [.email, .fullName]

        let controller = ASAuthorizationController(authorizationRequests: [request])
        controller.delegate = self
        controller.performRequests()
    }

    // MARK: - Sign Out

    func signOut() {
        refreshTask?.cancel()
        refreshTask = nil
        accessToken = nil
        refreshToken = nil
        tokenExpiresAt = nil
        userEmail = nil
        isAuthenticated = false
        KeychainHelper.delete(forKey: "access-token")
        KeychainHelper.delete(forKey: "refresh-token")
        KeychainHelper.delete(forKey: "user-email")
        AppLogger.general.info("Signed out")
    }

    // MARK: - Token Management

    /// Returns a valid access token, refreshing if needed.
    func validToken() async -> String? {
        if let expiresAt = tokenExpiresAt, Date() > expiresAt.addingTimeInterval(-60) {
            await refreshAccessToken()
        }
        return accessToken
    }

    private func refreshAccessToken() async {
        guard let refresh = refreshToken else { return }

        let url = URL(string: "\(supabaseURL)/auth/v1/token?grant_type=refresh_token")!

        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.setValue(supabaseAnonKey, forHTTPHeaderField: "apikey")
        request.httpBody = try? JSONEncoder().encode(["refresh_token": refresh])

        do {
            let (data, response) = try await URLSession.shared.data(for: request)
            guard let http = response as? HTTPURLResponse, http.statusCode == 200 else {
                AppLogger.general.warning("Token refresh failed — signing out")
                signOut()
                return
            }
            try handleAuthResponse(data)
        } catch {
            AppLogger.general.error("Token refresh error: \(error)")
        }
    }

    private func handleAuthResponse(_ data: Data) throws {
        let session = try JSONDecoder().decode(AuthSession.self, from: data)
        accessToken = session.access_token
        refreshToken = session.refresh_token
        tokenExpiresAt = Date().addingTimeInterval(TimeInterval(session.expires_in))
        userEmail = session.user?.email

        isAuthenticated = true
        errorMessage = nil

        // Persist to Keychain
        KeychainHelper.save(token: session.access_token, forKey: "access-token")
        if let refresh = session.refresh_token {
            KeychainHelper.save(token: refresh, forKey: "refresh-token")
        }
        if let email = session.user?.email {
            KeychainHelper.save(token: email, forKey: "user-email")
        }

        scheduleTokenRefresh(expiresIn: session.expires_in)
        AppLogger.general.info("Authenticated: \(session.user?.email ?? "unknown")")
    }

    private func restoreSession() {
        // Skip Keychain access entirely when Supabase isn't configured (dev mode)
        guard !supabaseURL.isEmpty else { return }

        guard let token = KeychainHelper.get(forKey: "access-token"), !token.isEmpty,
              let refresh = KeychainHelper.get(forKey: "refresh-token"), !refresh.isEmpty else {
            return
        }

        accessToken = token
        refreshToken = refresh
        userEmail = KeychainHelper.get(forKey: "user-email")
        // Don't set isAuthenticated yet — validate via refresh first

        Task {
            await refreshAccessToken()
            // If refresh failed, signOut() was called (clears state).
            // If refresh succeeded, handleAuthResponse() set isAuthenticated = true.
        }
    }

    private func scheduleTokenRefresh(expiresIn: Int) {
        refreshTask?.cancel()
        let refreshDelay = max(Double(expiresIn) - 60, 10)
        refreshTask = Task { [weak self] in
            try? await Task.sleep(for: .seconds(refreshDelay))
            guard !Task.isCancelled else { return }
            await self?.refreshAccessToken()
        }
    }
}

// MARK: - Sign in with Apple Delegate

extension AuthManager: ASAuthorizationControllerDelegate {
    nonisolated func authorizationController(
        controller: ASAuthorizationController,
        didCompleteWithAuthorization authorization: ASAuthorization
    ) {
        guard let credential = authorization.credential as? ASAuthorizationAppleIDCredential,
              let identityToken = credential.identityToken,
              let tokenString = String(data: identityToken, encoding: .utf8) else {
            return
        }

        Task { @MainActor in
            await exchangeAppleToken(tokenString)
        }
    }

    nonisolated func authorizationController(
        controller: ASAuthorizationController,
        didCompleteWithError error: Error
    ) {
        Task { @MainActor in
            self.errorMessage = "Apple Sign-In failed: \(error.localizedDescription)"
        }
    }

    @MainActor
    private func exchangeAppleToken(_ idToken: String) async {
        let url = URL(string: "\(supabaseURL)/auth/v1/token?grant_type=id_token")!

        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.setValue(supabaseAnonKey, forHTTPHeaderField: "apikey")

        let body: [String: String] = [
            "provider": "apple",
            "id_token": idToken,
        ]
        request.httpBody = try? JSONEncoder().encode(body)

        do {
            let (data, response) = try await URLSession.shared.data(for: request)
            guard let http = response as? HTTPURLResponse, http.statusCode == 200 else {
                errorMessage = "Apple Sign-In exchange failed"
                return
            }
            try handleAuthResponse(data)
        } catch {
            errorMessage = "Network error: \(error.localizedDescription)"
        }
    }
}

// MARK: - Response Models

private struct AuthSession: Decodable {
    let access_token: String
    let refresh_token: String?
    let expires_in: Int
    let user: AuthUser?
}

private struct AuthUser: Decodable {
    let id: String
    let email: String?
}

private struct AuthError: Decodable {
    let error: String?
    let error_description: String?
    let msg: String?
}
