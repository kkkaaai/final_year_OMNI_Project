
"""
Shared utility functions.
"""

import json
import re
from datetime import datetime


def strip_code_fences(text: str) -> str:
    """Remove markdown code fences and extract JSON from LLM output."""
    text = text.strip()

    # Try to find JSON object directly
    if text.startswith("{"):
        return text

    # Strip ```json ... ``` fences
    fence_pattern = r"```(?:json)?\s*\n?(.*?)\n?\s*```"
    match = re.search(fence_pattern, text, re.DOTALL)
    if match:
        return match.group(1).strip()

    # Try to find JSON object in the text
    brace_start = text.find("{")
    if brace_start != -1:
        # Find matching closing brace
        depth = 0
        for i in range(brace_start, len(text)):
            if text[i] == "{":
                depth += 1
            elif text[i] == "}":
                depth -= 1
                if depth == 0:
                    return text[brace_start:i + 1]

    return text


def sanitize_applescript_string(text: str) -> str:
    """Escape text for safe AppleScript string interpolation."""
    # Remove control characters (except newline/tab)
    cleaned = "".join(
        c for c in text
        if c in ("\n", "\t") or (ord(c) >= 32 and ord(c) != 127)
    )
    # Escape backslashes and quotes for AppleScript
    cleaned = cleaned.replace("\\", "\\\\").replace('"', '\\"')
    return cleaned


def validate_date_format(date_str: str) -> bool:
    """Validate YYYY-MM-DD date format."""
    try:
        datetime.strptime(date_str, "%Y-%m-%d")
        return True
    except ValueError:
        return False
