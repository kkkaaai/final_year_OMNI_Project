"""Feedback endpoints — thumbs-down signal from Mac app task result card."""

import logging
from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from services.skills.feedback_store import FeedbackStore, FailureType

router = APIRouter(prefix="/feedback", tags=["feedback"])
logger = logging.getLogger("omnift.routes.feedback")

# Lazily initialized — set by main.py or left None (optional dependency)
_feedback_store: Optional[FeedbackStore] = None


def init_feedback(store: FeedbackStore) -> None:
    global _feedback_store
    _feedback_store = store


def _get_store() -> FeedbackStore:
    if _feedback_store is None:
        raise HTTPException(status_code=503, detail="Feedback system not initialized")
    return _feedback_store


@router.post("/thumbs-down/{execution_id}")
async def thumbs_down(execution_id: int):
    """Get execution summary and failure type options for the thumbs-down UI."""
    store = _get_store()
    info = store.get_execution_info(execution_id)
    if not info:
        raise HTTPException(status_code=404, detail="Execution not found")
    return info


class FeedbackSubmission(BaseModel):
    failure_type: FailureType
    skill_name: Optional[str] = Field(default=None, max_length=100)


@router.post("/submit/{execution_id}")
async def submit_feedback(execution_id: int, body: FeedbackSubmission):
    """Submit thumbs-down feedback with failure type. Applies immediate signals."""
    store = _get_store()
    result = store.submit(
        execution_id=execution_id,
        failure_type=body.failure_type,
        skill_name=body.skill_name,
    )
    if not result["acknowledged"]:
        raise HTTPException(status_code=404, detail=result["action_taken"])
    return result
