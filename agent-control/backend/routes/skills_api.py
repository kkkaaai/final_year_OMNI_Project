"""Skills endpoint — list active skills for the dashboard."""

from fastapi import APIRouter, HTTPException

from core.dependencies import get_skill_store

router = APIRouter(prefix="/skills", tags=["skills"])

_store = get_skill_store()


@router.get("/")
async def list_skills():
    """Return all active skills."""
    skills = _store.list_all(status="active")
    return [
        {
            "name": s.name,
            "description": s.description,
            "confidence": s.confidence,
            "executions": s.executions,
            "last_used": s.last_used,
            "apps": s.apps,
        }
        for s in skills
    ]


@router.get("/{name}")
async def get_skill(name: str):
    """Return a single skill by name."""
    skill = _store.get(name)
    if not skill:
        raise HTTPException(status_code=404, detail="Skill not found")
    return {
        "name": skill.name,
        "description": skill.description,
        "body": skill.body,
        "confidence": skill.confidence,
        "executions": skill.executions,
        "last_used": skill.last_used,
        "apps": skill.apps,
        "status": skill.status,
        "version": skill.version,
    }
