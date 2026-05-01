import SwiftUI

struct MenuBarView: View {
    @EnvironmentObject var memoryAgent: MemoryAgent
    @State private var searchQuery = ""
    @State private var searchResults: [WikiSearchResult] = []
    @State private var isSearching = false

    private let backendClient = BackendClient()

    var body: some View {
        VStack(spacing: 0) {
            // Header
            header
                .padding(.horizontal, OMNITheme.spacingL)
                .padding(.top, OMNITheme.spacingM)
                .padding(.bottom, OMNITheme.spacingS)

            // Search
            searchBar
                .padding(.horizontal, OMNITheme.spacingM)
                .padding(.bottom, OMNITheme.spacingS)

            if !searchResults.isEmpty {
                searchResultsList
                menuDivider
            } else if !searchQuery.isEmpty && !isSearching {
                noResultsView
                menuDivider
            } else if searchQuery.isEmpty {
                // Recent memories (when not searching)
                if let recent = memoryAgent.recentMemories, !recent.isEmpty {
                    sectionHeader("Recent")
                    recentMemoriesList(recent)
                    menuDivider
                }

                // Quick Actions
                sectionHeader("Quick Actions")
                menuButton("Remember This Page", icon: "camera.viewfinder", shortcut: "Cmd+Shift+S") {
                    NotificationCenter.default.post(name: .rememberThis, object: nil)
                }
                menuDivider

                // Views
                sectionHeader("Views")
                menuButton("Graph Dashboard", icon: "circle.grid.cross") {
                    openURL("http://127.0.0.1:8100/dashboard/")
                }
                menuButton("API Docs", icon: "doc.text") {
                    openURL("http://127.0.0.1:8100/docs")
                }

                menuDivider
            }

            // System
            SettingsLink {
                HStack(spacing: OMNITheme.spacingS) {
                    Image(systemName: "gear")
                        .font(.system(size: 12))
                        .foregroundStyle(OMNITheme.textSecondary)
                        .frame(width: 16)
                    Text("Settings...")
                        .font(OMNITheme.small)
                    Spacer()
                }
                .padding(.horizontal, OMNITheme.spacingM)
                .padding(.vertical, OMNITheme.spacingXS)
            }
            .keyboardShortcut(",")

            Button("Quit OMNI Memory") {
                NSApplication.shared.terminate(nil)
            }
            .font(OMNITheme.small)
            .keyboardShortcut("q")
            .padding(.horizontal, OMNITheme.spacingM)
            .padding(.vertical, OMNITheme.spacingS)
        }
        .padding(.vertical, OMNITheme.spacingS)
        .frame(width: 280)
    }

    // MARK: - Header

    private var header: some View {
        HStack(spacing: OMNITheme.spacingS) {
            Image(systemName: "brain.head.profile")
                .font(.system(size: 16))
                .foregroundStyle(OMNITheme.accent)

            VStack(alignment: .leading, spacing: 2) {
                Text("OMNI Memory")
                    .font(OMNITheme.label)

                if let last = memoryAgent.lastIngested {
                    Text(last.prefix(50) + (last.count > 50 ? "..." : ""))
                        .font(OMNITheme.caption)
                        .foregroundStyle(OMNITheme.textHint)
                        .lineLimit(1)
                } else {
                    Text("Ready to capture")
                        .font(OMNITheme.caption)
                        .foregroundStyle(OMNITheme.textHint)
                }
            }

            Spacer()

            Circle()
                .fill(OMNITheme.green)
                .frame(width: 7, height: 7)
        }
    }

    // MARK: - Search

    private var searchBar: some View {
        HStack(spacing: OMNITheme.spacingS) {
            Image(systemName: "magnifyingglass")
                .font(.system(size: 11))
                .foregroundStyle(OMNITheme.textHint)

            TextField("Search memories...", text: $searchQuery)
                .textFieldStyle(.plain)
                .font(OMNITheme.small)
                .onSubmit { performSearch() }
                .onChange(of: searchQuery) { _, newValue in
                    if newValue.isEmpty {
                        searchResults.removeAll()
                    }
                }

            if isSearching {
                ProgressView()
                    .controlSize(.mini)
                    .scaleEffect(0.7)
            } else if !searchQuery.isEmpty {
                Button(action: {
                    searchQuery = ""
                    searchResults.removeAll()
                }) {
                    Image(systemName: "xmark.circle.fill")
                        .font(.system(size: 11))
                        .foregroundStyle(OMNITheme.textHint)
                }
                .buttonStyle(.plain)
            }
        }
        .padding(.horizontal, OMNITheme.spacingS)
        .padding(.vertical, OMNITheme.spacingXS + 2)
        .background(
            RoundedRectangle(cornerRadius: OMNITheme.radiusSmall)
                .fill(OMNITheme.bgSecondary)
        )
    }

    private var searchResultsList: some View {
        VStack(spacing: 2) {
            sectionHeader("Results")
            ForEach(searchResults) { result in
                searchResultRow(result)
            }
        }
    }

    private func searchResultRow(_ result: WikiSearchResult) -> some View {
        HStack(alignment: .top, spacing: OMNITheme.spacingS) {
            Image(systemName: result.typeIcon)
                .font(.system(size: 10))
                .foregroundStyle(OMNITheme.accent)
                .frame(width: 16)
                .padding(.top, 2)

            VStack(alignment: .leading, spacing: 2) {
                Text(result.title)
                    .font(OMNITheme.small)
                    .lineLimit(1)
                if !result.summary.isEmpty {
                    Text(result.summary.prefix(80) + (result.summary.count > 80 ? "..." : ""))
                        .font(OMNITheme.caption)
                        .foregroundStyle(OMNITheme.textHint)
                        .lineLimit(1)
                }
            }
            Spacer()
        }
        .padding(.horizontal, OMNITheme.spacingM)
        .padding(.vertical, OMNITheme.spacingXS)
    }

    private var noResultsView: some View {
        Text("No results for \"\(searchQuery)\"")
            .font(OMNITheme.caption)
            .foregroundStyle(OMNITheme.textHint)
            .padding(.horizontal, OMNITheme.spacingM)
            .padding(.vertical, OMNITheme.spacingS)
    }

    private func performSearch() {
        let query = searchQuery.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !query.isEmpty else { return }
        isSearching = true
        Task {
            do {
                searchResults = try await backendClient.searchWiki(query: query, limit: 5)
            } catch {
                searchResults = []
            }
            isSearching = false
        }
    }

    // MARK: - Recent Memories

    private func recentMemoriesList(_ memories: [String]) -> some View {
        VStack(spacing: 2) {
            ForEach(Array(memories.prefix(3).enumerated()), id: \.offset) { _, memory in
                HStack(spacing: OMNITheme.spacingS) {
                    Image(systemName: "clock")
                        .font(.system(size: 10))
                        .foregroundStyle(OMNITheme.textHint)
                        .frame(width: 16)
                    Text(memory.prefix(50) + (memory.count > 50 ? "..." : ""))
                        .font(OMNITheme.caption)
                        .foregroundStyle(OMNITheme.textSecondary)
                        .lineLimit(1)
                    Spacer()
                }
                .padding(.horizontal, OMNITheme.spacingM)
                .padding(.vertical, OMNITheme.spacingXS)
            }
        }
    }

    // MARK: - Helpers

    private func sectionHeader(_ title: String) -> some View {
        Text(title)
            .font(OMNITheme.micro)
            .foregroundStyle(OMNITheme.textHint)
            .tracking(0.5)
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(.horizontal, OMNITheme.spacingM)
            .padding(.top, OMNITheme.spacingS)
            .padding(.bottom, OMNITheme.spacingXS)
    }

    private func menuButton(
        _ title: String,
        icon: String,
        shortcut: String? = nil,
        action: @escaping () -> Void
    ) -> some View {
        Button(action: action) {
            HStack(spacing: OMNITheme.spacingS) {
                Image(systemName: icon)
                    .font(.system(size: 12))
                    .foregroundStyle(OMNITheme.textSecondary)
                    .frame(width: 16)
                Text(title)
                    .font(OMNITheme.small)
                Spacer()
                if let shortcut {
                    Text(shortcut)
                        .font(OMNITheme.caption)
                        .foregroundStyle(OMNITheme.textHint)
                }
            }
            .padding(.horizontal, OMNITheme.spacingM)
            .padding(.vertical, OMNITheme.spacingXS)
        }
        .buttonStyle(.plain)
    }

    private var menuDivider: some View {
        Divider()
            .padding(.horizontal, OMNITheme.spacingM)
            .padding(.vertical, OMNITheme.spacingXS)
    }

    private func openURL(_ urlString: String) {
        guard let url = URL(string: urlString),
              url.scheme == "http" || url.scheme == "https" else { return }
        NSWorkspace.shared.open(url)
    }
}
