import Foundation

/// Configures Claude Code to use OMNI's MCP server and slash commands.
///
/// On first launch (or when the user enables the toggle in Settings):
/// 1. Checks if Claude Code is installed (~/.claude/ or /usr/local/bin/claude)
/// 2. Merges MCP config into ~/.claude/claude.json
/// 3. Writes slash commands to ~/.claude/commands/
/// 4. Appends OMNI tools section to ~/OMNI/CLAUDE.md
@MainActor
final class OMNIClaudeCodeSetup: ObservableObject {

    enum Status: Equatable {
        case unknown
        case notInstalled
        case connected
        case failed(String)
    }

    @Published private(set) var status: Status = .unknown

    private let claudeDir = FileManager.default.homeDirectoryForCurrentUser
        .appendingPathComponent(".claude")
    private let claudeConfigFile = FileManager.default.homeDirectoryForCurrentUser
        .appendingPathComponent(".claude.json")
    private let claudeBinary = URL(fileURLWithPath: "/usr/local/bin/claude")
    private let wikiRoot = FileManager.default.homeDirectoryForCurrentUser
        .appendingPathComponent("OMNI")

    // MARK: - Public

    /// Returns true if Claude Code appears to be installed.
    var isClaudeCodeInstalled: Bool {
        FileManager.default.fileExists(atPath: claudeDir.path)
            || FileManager.default.fileExists(atPath: claudeBinary.path)
    }

    /// Run full setup: detect Claude Code, write MCP config, update CLAUDE.md.
    func setup() {
        guard isClaudeCodeInstalled else {
            status = .notInstalled
            return
        }

        do {
            try writeMCPConfig()
            try writeSlashCommands()
            try appendClaudeMDSection()
            status = .connected
            UserDefaults.standard.set(true, forKey: "claudeCodeSetupDone")
        } catch {
            status = .failed(error.localizedDescription)
        }
    }

    /// Re-check status without writing anything.
    func refreshStatus() {
        guard isClaudeCodeInstalled else {
            status = .notInstalled
            return
        }

        guard let data = try? Data(contentsOf: claudeConfigFile),
              let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              let servers = json["mcpServers"] as? [String: Any],
              servers["omni"] != nil else {
            status = .unknown
            return
        }

        status = .connected
    }

    // MARK: - MCP Config

    /// Merge OMNI MCP server into ~/.claude.json, preserving existing config.
    /// Note: Claude Code reads ~/.claude.json (file), NOT ~/.claude/claude.json.
    private func writeMCPConfig() throws {
        var config: [String: Any] = [:]
        if let data = try? Data(contentsOf: claudeConfigFile),
           let existing = try? JSONSerialization.jsonObject(with: data) as? [String: Any] {
            config = existing
        }

        var servers = config["mcpServers"] as? [String: Any] ?? [:]
        servers["omni"] = [
            "type": "sse",
            "url": "http://localhost:8100/mcp/sse",
        ]
        config["mcpServers"] = servers

        let jsonData = try JSONSerialization.data(
            withJSONObject: config, options: [.prettyPrinted, .sortedKeys])
        try jsonData.write(to: claudeConfigFile, options: .atomic)
    }

    // MARK: - Slash Commands

    private static let slashCommands: [(filename: String, content: String)] = [
        ("omni-search.md", """
        Search the user's OMNI personal wiki using the omni_search MCP tool for: $ARGUMENTS

        Show results as a clean list with title, type, and summary.
        If any results look relevant to the current work, ask if the user wants you to read the full page with omni_recall.
        """),
        ("omni-save.md", """
        Save important context to the user's OMNI personal wiki using the omni_save MCP tool.

        What to save: $ARGUMENTS

        If no arguments were provided, look at the current conversation and save any architectural decisions, key insights, people or tools discussed, or anything that would help in future sessions. Summarize what you saved.
        """),
        ("omni-context.md", """
        Load context from the user's OMNI personal wiki for the current work.

        Use omni_search to find pages related to: $ARGUMENTS

        If no arguments were provided, search for the current project name and directory.

        For each relevant result, use omni_recall to read the full page content. Then give a brief summary of what you found that's relevant to the current session.
        """),
        ("omni-recall.md", """
        Read a specific page from the user's OMNI personal wiki using the omni_recall MCP tool.

        Page to read: $ARGUMENTS

        If a wiki path was given (e.g. wiki/projects/mosaic.md), read it directly.
        If a page title or topic was given, use omni_search first to find the right path, then read it with omni_recall.

        Display the full page content.
        """),
        ("omni-capture.md", """
        Capture the current working context to the user's OMNI personal wiki using the omni_capture MCP tool.

        Additional context: $ARGUMENTS

        Automatically include:
        - Current project/repo name (from the working directory)
        - What's being built or debugged in this session
        - Any key decisions made so far

        This helps future Claude Code sessions pick up where this one left off.
        """),
    ]

    /// Write OMNI slash commands to ~/.claude/commands/.
    private func writeSlashCommands() throws {
        let commandsDir = claudeDir.appendingPathComponent("commands")
        try FileManager.default.createDirectory(
            at: commandsDir, withIntermediateDirectories: true)

        for cmd in Self.slashCommands {
            let url = commandsDir.appendingPathComponent(cmd.filename)
            try cmd.content.write(to: url, atomically: true, encoding: .utf8)
        }
    }

    // MARK: - CLAUDE.md

    private static let toolsSectionMarker = "## OMNI Wiki Tools"

    private static let toolsSection = """

    ## OMNI Wiki Tools

    You have access to the user's personal OMNI wiki. Use these slash commands:

    - `/user:omni-search <query>` — Search wiki for context, past decisions, knowledge
    - `/user:omni-save [what to save]` — Save decisions, insights, concepts to wiki
    - `/user:omni-context [topic]` — Load full context from wiki for current work
    - `/user:omni-recall <page>` — Read a specific wiki page
    - `/user:omni-capture [notes]` — Snapshot current session context to wiki

    These commands use MCP tools (omni_search, omni_save, omni_recall, omni_capture)
    to read and write the user's personal wiki at ~/OMNI/.
    """

    /// Append the OMNI tools section to ~/OMNI/CLAUDE.md if not already present.
    private func appendClaudeMDSection() throws {
        let claudeMD = wikiRoot.appendingPathComponent("CLAUDE.md")

        var content = ""
        if FileManager.default.fileExists(atPath: claudeMD.path) {
            content = try String(contentsOf: claudeMD, encoding: .utf8)
        }

        // Don't duplicate
        if content.contains(Self.toolsSectionMarker) {
            return
        }

        content += Self.toolsSection
        try content.write(to: claudeMD, atomically: true, encoding: .utf8)
    }
}
