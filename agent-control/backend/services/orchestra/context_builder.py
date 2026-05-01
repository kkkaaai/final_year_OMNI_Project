"""
Builds the full context for the orchestrator.
Assembles: user identity + semantic search results + today's session + skills + screen state.
"""

import logging
from typing import Optional

from config import settings
from services.memory.memory_files import MemoryFiles
from services.memory.memory_search import MemorySearch
from services.skills.profile_manager import ProfileManager
from services.skills.retriever import SkillRetriever
from services.skills.store import SkillStore

logger = logging.getLogger("omnift.context")


class ContextBuilder:
    """Assemble all context for the orchestrator prompt."""

    def __init__(
        self,
        skill_store: Optional[SkillStore] = None,
        profile_manager: Optional[ProfileManager] = None,
    ) -> None:
        self.memory_files = MemoryFiles()
        self.memory_search = MemorySearch()
        self.skill_store = skill_store
        self.profile_manager = profile_manager
        self.skill_retriever = SkillRetriever(
            token_budget=2500,
            embed_fn=None,  # Uses keyword matching; embeddings wired up when store has them
        )

    def build(
        self,
        transcript: str,
        frontmost_app: str,
        screen_context: str | None = None,
    ) -> tuple[str, int]:
        """Build the full context string.

        Returns:
            (context_string, memories_recalled_count)
        """
        identity = self._extract_identity_section()

        search_results = self.memory_search.hybrid_search(
            transcript, limit=settings.memory_max_recall
        )
        memories_recalled = len(search_results)

        today = self.memory_files.read_today_session()
        today_trimmed = today[-2000:] if today else ""

        commands = self.memory_files.read_commands()
        commands_trimmed = commands[-1000:] if commands else ""

        # Retrieve relevant skills
        skills_context = self._build_skills_context(transcript)

        # Always-loaded user profile
        profile_context = self._build_profile_context()

        context = (
            f"## User Identity\n{identity}\n\n"
            f"{profile_context}"
            f"## Relevant Memories\n"
            f"{self._format_search_results(search_results) if search_results else 'No relevant memories found.'}\n\n"
            f"## Today's Session\n"
            f"{today_trimmed if today_trimmed else 'No previous commands today.'}\n\n"
            f"## Learned Command Patterns\n"
            f"{commands_trimmed if commands_trimmed else 'No learned patterns yet.'}\n\n"
            f"## Runtime Guidelines\n"
            f"- For native Mac apps (Mail, Outlook), prefer system_key shortcuts: Cmd+N (new), Cmd+W (close/save draft), Cmd+S (save), Tab (next field).\n"
            f"- In compose/form windows, use Tab between fields (To > Subject > Body). Type each field separately.\n"
            f"- NEVER auto-send emails or messages. For native mail apps: 'Write a draft' = compose + Cmd+W (auto-saves). Do NOT Cmd+Return.\n"
            f"- For browser-based apps (LinkedIn, Twitter, Gmail web): NEVER use Cmd+W (closes the tab). 'Write a draft' = click compose area + type content + call done. Do NOT post/submit.\n"
            f"- Use ask_user before destructive or irreversible actions.\n\n"
            f"{skills_context}"
            f"## Current Screen State\n"
            f"Active app: <active_app>{frontmost_app}</active_app>\n"
            f"<screen_context>{screen_context if screen_context else 'No screen context provided.'}</screen_context>\n"
        )

        logger.info(
            "Built context: %d chars identity, %d memories recalled",
            len(identity), memories_recalled,
        )
        return context, memories_recalled

    def _extract_identity_section(self) -> str:
        """Extract the 'About the User' section from MEMORY.md."""
        memory = self.memory_files.read_memory()
        if not memory:
            return "No user profile yet."

        marker = "# About the User"
        start = memory.find(marker)
        if start == -1:
            return "No user profile yet."

        after_marker = memory[start + len(marker):]
        next_header = after_marker.find("\n# ")
        if next_header == -1:
            section = after_marker.strip()
        else:
            section = after_marker[:next_header].strip()

        return section if section else "No user profile yet."

    def _build_profile_context(self) -> str:
        """Load the always-present user profile."""
        if not self.profile_manager:
            return ""
        try:
            return self.profile_manager.build_context()
        except Exception as e:
            logger.warning("Profile load failed: %s", e)
            return ""

    def _build_skills_context(self, transcript: str) -> str:
        """Retrieve and format relevant skills for the prompt."""
        if not self.skill_store:
            return ""
        try:
            all_skills = self.skill_store.list_all(status="active")
            if not all_skills:
                return ""
            context = self.skill_retriever.build_skills_context(transcript, all_skills)
            if context:
                return context + "\n"
            return ""
        except Exception as e:
            logger.warning("Skill retrieval failed: %s", e)
            return ""

    def _format_search_results(self, results: list[dict]) -> str:
        """Format search results for inclusion in the prompt."""
        lines = []
        for r in results:
            source = r["source"].split("/")[-1]
            lines.append(f"- [{source}] {r['text'][:1500]}")
        return "\n".join(lines)
