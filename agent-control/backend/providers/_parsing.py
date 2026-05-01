"""Shared response parsing utilities for LLM providers."""

import json
import logging
import re

from utils import strip_code_fences

logger = logging.getLogger("omnift.providers")


def parse_model_response(data: dict) -> dict:
    """Extract and parse JSON action from an OpenAI-compatible response."""
    content = data["choices"][0]["message"]["content"]
    cleaned = strip_code_fences(content)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        logger.warning("Failed to parse model output as JSON: %s", content[:200])
        return {"action_type": "done", "thought": "Parse error", "parameters": {"summary": content[:500]}}


def parse_raw_content(content: str, provider_name: str) -> dict:
    """Parse raw text content from a model, stripping common artifacts."""
    # Strip [TOOL_CALLS] prefix (Mistral chat template artifact)
    tool_calls_idx = content.find("[TOOL_CALLS]")
    if tool_calls_idx != -1:
        content = content[tool_calls_idx + len("[TOOL_CALLS]"):]

    cleaned = strip_code_fences(content.strip())
    try:
        parsed = json.loads(cleaned)
        if "action_type" in parsed:
            parsed["action_type"] = parsed["action_type"].lower()
        return parsed
    except json.JSONDecodeError:
        logger.warning("%s parse error: %s", provider_name, content[:200])
        return {"action_type": "done", "thought": "Parse error", "parameters": {"summary": content[:500]}}


def reformat_for_training(messages: list[dict]) -> list[dict]:
    """Reformat orchestrator messages to match the fine-tuning training data format.

    Training format (single user message, no system role):
      COMPACT_SYSTEM_PROMPT

      User command: '...'
      Active app: ...
      Browser URL: ...
      Screen elements:
        ...

    Orchestrator format:
      system: COMPACT_SYSTEM_PROMPT + context (memory, screen state)
      user: <user_voice_command>...</user_voice_command> ...
    """
    system_content = ""
    result = []
    first_user_done = False

    for msg in messages:
        if msg["role"] == "system":
            system_content = msg["content"]
        elif msg["role"] == "user":
            if not first_user_done:
                first_user_done = True
                user_content = msg["content"]

                cmd_match = re.search(
                    r"<user_voice_command>(.*?)</user_voice_command>",
                    user_content, re.DOTALL,
                )
                app_match = re.search(
                    r"<active_app>(.*?)</active_app>",
                    system_content + user_content,
                )

                command = cmd_match.group(1) if cmd_match else user_content
                app = app_match.group(1) if app_match else "Finder"

                browser_url = "none"
                url_match = re.search(
                    r"Browser URL:\s*(https?://\S+)",
                    system_content,
                )
                if url_match:
                    browser_url = url_match.group(1)

                screen_elements = "(voice command)"
                ctx_match = re.search(
                    r"<screen_context>(.*?)</screen_context>",
                    system_content, re.DOTALL,
                )
                if ctx_match:
                    ctx = ctx_match.group(1).strip()
                    if ctx and ctx != "No screen context provided.":
                        screen_elements = ctx

                merged = (
                    f"{system_content}\n\n"
                    f"User command: '{command}'\n"
                    f"Active app: {app}\n"
                    f"Browser URL: {browser_url}\n"
                    f"Screen elements:\n  {screen_elements}"
                )
                result.append({"role": "user", "content": merged})
            else:
                result.append(msg)
        elif msg["role"] == "assistant":
            result.append(msg)

    return result
