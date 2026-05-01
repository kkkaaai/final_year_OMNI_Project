"""Stats endpoint — execution counts and recent task history for the dashboard."""

from collections import Counter
from datetime import date, timedelta

from fastapi import APIRouter

from core.dependencies import get_execution_log

router = APIRouter(prefix="/stats", tags=["stats"])

_log = get_execution_log()


@router.get("/")
async def get_stats():
    """Return execution stats and the 20 most recent tasks."""
    today = date.today()
    yesterday = today - timedelta(days=1)

    all_entries = _log.list_recent(limit=500)
    today_entries = _log.list_by_date(today, today)
    yesterday_entries = _log.list_by_date(yesterday, yesterday)

    # Top apps across all logged executions (normalize file:// paths)
    app_counter: Counter[str] = Counter()
    for entry in all_entries:
        for app in entry.apps_touched:
            name = "Finder" if app.startswith("file://") else app
            app_counter[name] += 1

    top_apps = [{"app": app, "count": count} for app, count in app_counter.most_common(5)]

    recent = [
        {
            "id": e.id,
            "transcript": e.transcript,
            "action_types": e.action_types,
            "apps_touched": e.apps_touched,
            "summary": e.summary,
            "success": e.success,
            "created_at": e.created_at,
        }
        for e in all_entries[:20]
    ]

    return {
        "total_executions": len(all_entries),
        "today_count": len(today_entries),
        "yesterday_count": len(yesterday_entries),
        "top_apps": top_apps,
        "recent": recent,
    }
