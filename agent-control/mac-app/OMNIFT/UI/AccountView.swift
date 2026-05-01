import SwiftUI

struct AccountView: View {
    @EnvironmentObject var authManager: AuthManager

    @State private var balanceCents: Int?
    @State private var plan: String?

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            if let email = authManager.userEmail {
                HStack {
                    Text(email)
                        .font(.omniBody(13))
                        .foregroundStyle(Color.earth)
                    Spacer()
                    if let plan {
                        Text(plan.capitalized)
                            .font(.omniBody(11, weight: .semibold))
                            .foregroundStyle(Color.warmthDeep)
                            .padding(.horizontal, 10)
                            .padding(.vertical, 3)
                            .background(Color.warmthGlow)
                            .clipShape(Capsule())
                    }
                }
            }

            if let balance = balanceCents {
                Text("Credits: $\(String(format: "%.2f", Double(balance) / 100.0))")
                    .font(.omniBody(12))
                    .foregroundStyle(Color.bark)
            }

            Button("Sign Out") {
                authManager.signOut()
            }
            .font(.omniBody(12))
            .foregroundStyle(Color.warmth)
        }
        .task {
            await fetchAccount()
        }
    }

    private func fetchAccount() async {
        guard let token = await authManager.validToken() else { return }

        let urlString = "\(Secrets.supabaseURL)/functions/v1/account"
        guard let url = URL(string: urlString) else { return }

        var request = URLRequest(url: url)
        request.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization")

        do {
            let (data, response) = try await URLSession.shared.data(for: request)
            guard let http = response as? HTTPURLResponse, http.statusCode == 200 else { return }
            let account = try JSONDecoder().decode(AccountInfo.self, from: data)
            balanceCents = account.balance_cents
            plan = account.plan
        } catch {
            AppLogger.network.error("Failed to fetch account: \(error)")
        }
    }
}

private struct AccountInfo: Decodable {
    let balance_cents: Int
    let plan: String
}
