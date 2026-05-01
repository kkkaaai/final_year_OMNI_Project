"""Abstract base for LLM providers."""

from typing import Protocol


class ModelProvider(Protocol):
    """Interface that all LLM providers must implement."""

    async def call(self, messages: list[dict], auth_token: str | None = None) -> dict:
        """Send messages to the LLM and return the parsed action dict.

        Returns:
            A dict with keys: thought, action_type, parameters.
            On parse errors, returns a safe "done" action.
        """
        ...
