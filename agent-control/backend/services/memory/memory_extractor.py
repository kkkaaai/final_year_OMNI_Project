"""
Memory extraction and storage for conversations.

The fine-tuned orchestrator handles memory_store directly via tool calls,
so background LLM extraction is not needed. This module provides the
section manipulation methods used by the orchestrator's memory_store tool.
"""

class MemoryExtractor:
    """Section manipulation for MEMORY.md.

    The fine-tuned orchestrator handles memory storage directly via the
    memory_store action type. This class provides the section editing
    methods used by that action handler.
    """

    def add_to_section(self, memory: str, section: str, content: str) -> str:
        """Add a bullet point under the appropriate section in MEMORY.md."""
        section_header = f"# {section}"

        if section_header in memory:
            parts = memory.split(section_header)
            before = parts[0]
            after_section = parts[1]

            next_header_pos = after_section.find("\n# ")
            if next_header_pos == -1:
                return memory.rstrip() + f"\n- {content}\n"
            else:
                section_content = after_section[:next_header_pos]
                rest = after_section[next_header_pos:]
                return (
                    before
                    + section_header
                    + section_content.rstrip()
                    + f"\n- {content}\n"
                    + rest
                )
        else:
            return memory.rstrip() + f"\n\n# {section}\n\n- {content}\n"

    def _update_in_section(self, memory: str, old_line: str, new_content: str) -> str:
        """Replace an existing line in MEMORY.md."""
        if old_line and old_line in memory:
            return memory.replace(old_line, f"- {new_content}")
        return self.add_to_section(memory, "Preferences", new_content)
