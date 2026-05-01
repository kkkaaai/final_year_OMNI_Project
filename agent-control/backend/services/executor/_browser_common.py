"""Shared utilities for browser executors (Chrome Extension + Safari).

Both browser_executor.py and safari_executor.py use the same selector
normalization logic. This module provides the shared implementation.
"""

import re


def normalize_selector(selector: str) -> str:
    """Strip orchestrator prefixes and extract readable names from selectors.

    Converts:
      "text=Play Video"                                    -> "Play Video"
      "[aria-label='Compose']"                             -> "Compose"
      "role=textbox[name=\"Text editor for content\"]"     -> "Text editor for content"
      "#video-title"                                       -> "#video-title" (unchanged)
    """
    if selector.startswith("text="):
        return selector[5:]
    m = re.match(r"\[aria-label=['\"](.+?)['\"]\]", selector)
    if m:
        return m.group(1)
    m = re.search(r'\[name=["\'](.+?)["\']\]', selector)
    if m:
        return m.group(1)
    if selector.startswith("role="):
        return re.sub(r'^role=\w+', '', selector).strip('[]')
    return selector
