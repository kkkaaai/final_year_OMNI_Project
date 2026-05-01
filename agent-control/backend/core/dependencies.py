"""Shared service instances for route handlers.

Both orchestrate.py and ws_agent.py need an Orchestrator and ExecutorRouter.
This module provides single shared instances to avoid duplicate state.
"""

from functools import lru_cache

from services.orchestra.orchestrator import Orchestrator
from services.executor.router import ExecutorRouter
from services.memory.memory_files import MemoryFiles
from services.memory.memory_search import MemorySearch
from services.skills.execution_log import ExecutionLog
from services.skills.store import SkillStore


@lru_cache(maxsize=1)
def get_execution_log() -> ExecutionLog:
    return ExecutionLog()


@lru_cache(maxsize=1)
def get_orchestrator() -> Orchestrator:
    return Orchestrator(execution_log=get_execution_log())


@lru_cache(maxsize=1)
def get_executor_router() -> ExecutorRouter:
    return ExecutorRouter()


@lru_cache(maxsize=1)
def get_memory_files() -> MemoryFiles:
    return MemoryFiles()


@lru_cache(maxsize=1)
def get_memory_search() -> MemorySearch:
    return MemorySearch()


@lru_cache(maxsize=1)
def get_skill_store() -> SkillStore:
    from config import settings
    db_path = settings.workspace_path / "skills.db"
    return SkillStore(db_path=db_path, embed_fn=None)
