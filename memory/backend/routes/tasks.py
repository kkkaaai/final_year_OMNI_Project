"""Task endpoints — list, create, toggle tasks across daily task files.

GET   /tasks          — list all tasks (with optional filters)
POST  /tasks          — append a new task to today (or specified date)
PATCH /tasks/toggle   — flip a task's completion state
"""

import logging
import re
from datetime import date as date_cls, timedelta

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field

from services.wiki.ingest import get_wiki_store

router = APIRouter()
logger = logging.getLogger("omnimemory.tasks")


_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _bucket_for(due: str | None, today: date_cls) -> str:
    """Classify a task by due date relative to today."""
    if not due or not _DATE_RE.match(due):
        return "no_date"
    try:
        d = date_cls.fromisoformat(due)
    except ValueError:
        return "no_date"
    if d < today:
        return "overdue"
    if d == today:
        return "today"
    if d <= today + timedelta(days=7):
        return "this_week"
    return "later"


@router.get("/tasks")
async def list_tasks(
    completed: bool | None = Query(None, description="Filter by completion state"),
    link: str | None = Query(None, description="Filter to tasks linking to this page title"),
    bucket: str | None = Query(
        None,
        description="Filter by due bucket: overdue, today, this_week, later, no_date",
    ),
):
    """List all tasks parsed from tasks/*.md, grouped by due-date bucket."""
    wiki = get_wiki_store()
    tasks = wiki.get_all_tasks()
    today = date_cls.today()

    # Annotate each task with its bucket
    for t in tasks:
        t["bucket"] = _bucket_for(t.get("due_date"), today)

    if completed is not None:
        tasks = [t for t in tasks if t["completed"] is completed]
    if link:
        link_lower = link.lower()
        tasks = [
            t for t in tasks
            if any(l.lower() == link_lower for l in t.get("links", []))
        ]
    if bucket:
        tasks = [t for t in tasks if t["bucket"] == bucket]

    # Group counts (over the full unfiltered set, before the user filters)
    counts = {"overdue": 0, "today": 0, "this_week": 0,
              "later": 0, "no_date": 0, "completed": 0}
    for t in wiki.get_all_tasks():
        if t["completed"]:
            counts["completed"] += 1
        else:
            counts[_bucket_for(t.get("due_date"), today)] += 1

    return {
        "tasks": tasks,
        "total": len(tasks),
        "counts": counts,
        "today": today.isoformat(),
    }


class CreateTaskRequest(BaseModel):
    text: str = Field(..., max_length=500)
    due_date: str | None = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    links: list[str] | None = None
    target_date: str | None = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$")


@router.post("/tasks")
async def create_task(req: CreateTaskRequest):
    """Append a task to a daily task file (defaults to today)."""
    wiki = get_wiki_store()
    task = wiki.append_task(
        text=req.text,
        due_date=req.due_date,
        links=req.links or [],
        target_date=req.target_date,
    )
    wiki.append_log(
        "task",
        f"+ {req.text[:80]}"
        + (f" 📅 {req.due_date}" if req.due_date else "")
        + (f" → {', '.join(req.links)}" if req.links else ""),
    )
    return {"success": True, "task": task}


class ToggleTaskRequest(BaseModel):
    file: str = Field(..., pattern=r"^tasks/[\w\-]+\.md$")
    line: int = Field(..., ge=1)


@router.patch("/tasks/toggle")
async def toggle_task(req: ToggleTaskRequest):
    """Toggle the completion state of a task by file + line number."""
    wiki = get_wiki_store()
    updated = wiki.toggle_task(file=req.file, line=req.line)
    if not updated:
        return {"success": False, "error": "Task not found"}
    state = "completed" if updated["completed"] else "reopened"
    wiki.append_log("task", f"{state}: {updated['text'][:80]}")
    return {"success": True, "task": updated}
