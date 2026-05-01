"""LLM provider abstraction layer.

Each provider implements the same call() interface so the orchestrator
doesn't need to know which backend is active.
"""

from providers.registry import get_provider

__all__ = ["get_provider"]
