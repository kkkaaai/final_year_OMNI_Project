"""OMNI MCP server — exposes wiki tools to an MCP-compatible LLM client.

Mounts on the FastAPI app at /mcp using SSE transport.
Tools call WikiStore and run_pipeline directly (no HTTP round-trip).
"""

import logging
import re

from mcp.server.fastmcp import FastMCP

from services.wiki.ingest import get_wiki_store, run_pipeline

logger = logging.getLogger("omnimemory.mcp")

mcp = FastMCP(
    "OMNI Memory",
    instructions="Personal knowledge wiki — save, search, and recall your memories",
)


def _sanitize_short(value: str, max_len: int = 64) -> str:
    """Strip a user-supplied short field to safe characters."""
    return re.sub(r"[^\w\-]", "", value)[:max_len]


def _pipeline_summary(result: dict) -> dict:
    """Extract the standard pipeline response fields."""
    return {
        "pages_created": result["pages_created"],
        "pages_updated": result["pages_updated"],
        "summary": result["summary"],
    }


@mcp.tool()
async def omni_save(content: str, source: str = "claude_code") -> dict:
    """Save something important to your OMNI wiki — a decision, insight,
    person met, concept learned, or anything worth remembering.

    Args:
        content: The text to save — what happened, what was decided, who you met, etc.
        source: Where this came from (default: claude_code)
    """
    result = await run_pipeline(
        content=content,
        source=_sanitize_short(source, 32),
    )
    return _pipeline_summary(result)


@mcp.tool()
async def omni_search(query: str) -> list[dict]:
    """Search your OMNI wiki for relevant context, past decisions, or knowledge.

    Args:
        query: What to search for — a name, topic, project, concept, etc.
    """
    wiki = get_wiki_store()
    results = wiki.search(query, limit=5)
    return [
        {
            "title": r.get("title", ""),
            "path": r.get("path", ""),
            "type": r.get("type", ""),
            "summary": r.get("summary", ""),
        }
        for r in results
    ]


@mcp.tool()
async def omni_recall(path: str) -> dict:
    """Get full content of a specific wiki page.

    Args:
        path: Relative path to the page, e.g. wiki/people/john-smith.md
    """
    wiki = get_wiki_store()
    full_path = wiki.root / path
    if not full_path.resolve().is_relative_to(wiki.root.resolve()):
        return {"error": f"Path must be inside the wiki root (got: {path})"}
    page = wiki.read_page(full_path)
    if not page:
        return {"error": "Page not found"}
    return {
        "path": path,
        "frontmatter": page["frontmatter"],
        "body": page["body"],
    }


@mcp.tool()
async def omni_capture(context: str, project: str = "") -> dict:
    """Capture current working context to OMNI — what you're building,
    current file, git branch, key decisions made in this session.

    Args:
        context: Description of current work context — what you're doing and why.
        project: Project name or repo (optional).
    """
    safe_project = _sanitize_short(project, 64)
    structured = (
        f"Working context for {safe_project}:\n\n{context}"
        if safe_project else context
    )
    result = await run_pipeline(
        content=structured,
        source="claude_code",
        context={"project": safe_project} if safe_project else None,
    )
    return _pipeline_summary(result)
