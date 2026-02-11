"""Internal contracts / data models for Yggdrasil."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class RunStatus(str, Enum):
    SUCCESS = "SUCCESS"
    FAILED = "FAILED"
    BLOCKED = "BLOCKED"


class IterationResult(str, Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    BLOCKED = "BLOCKED"


class PlanStepType(str, Enum):
    CREATE_FILE = "CREATE_FILE"
    MODIFY_FILE = "MODIFY_FILE"
    APPEND_TEXT = "APPEND_TEXT"
    REPLACE_TEXT = "REPLACE_TEXT"
    ADD_TEST = "ADD_TEST"
    UPDATE_DEPENDENCY = "UPDATE_DEPENDENCY"


class FileAction(str, Enum):
    CREATE = "CREATE"
    MODIFY = "MODIFY"
    DELETE = "DELETE"


class AuditEventType(str, Enum):
    RUN_STARTED = "RUN_STARTED"
    CONFIG_LOADED = "CONFIG_LOADED"
    ITERATION_STARTED = "ITERATION_STARTED"
    PLAN_CREATED = "PLAN_CREATED"
    FILE_CHANGED = "FILE_CHANGED"
    COMMAND_STARTED = "COMMAND_STARTED"
    COMMAND_FINISHED = "COMMAND_FINISHED"
    ITERATION_RESULT = "ITERATION_RESULT"
    RUN_FINISHED = "RUN_FINISHED"


# ---------------------------------------------------------------------------
# Plan models
# ---------------------------------------------------------------------------

class PlanStep(BaseModel):
    type: PlanStepType
    target: str
    description: str
    payload: dict[str, Any] = Field(default_factory=dict)


class Plan(BaseModel):
    steps: list[PlanStep] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# FileChange
# ---------------------------------------------------------------------------

class FileChange(BaseModel):
    path: str
    action: FileAction
    before_hash: Optional[str] = None
    after_hash: Optional[str] = None
    diff_unified: str = ""


# ---------------------------------------------------------------------------
# CommandResult
# ---------------------------------------------------------------------------

class CommandResult(BaseModel):
    command: str
    exit_code: int
    stdout: str = ""
    stderr: str = ""
    duration_ms: int = 0


# ---------------------------------------------------------------------------
# Iteration
# ---------------------------------------------------------------------------

class Iteration(BaseModel):
    iteration_index: int
    plan: Plan = Field(default_factory=Plan)
    changes: list[FileChange] = Field(default_factory=list)
    commands_executed: list[CommandResult] = Field(default_factory=list)
    result: IterationResult = IterationResult.FAIL
    failure_analysis: Optional[str] = None
    next_action_reason: Optional[str] = None


# ---------------------------------------------------------------------------
# Run
# ---------------------------------------------------------------------------

def _new_run_id() -> str:
    return str(uuid.uuid4())


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class Run(BaseModel):
    run_id: str = Field(default_factory=_new_run_id)
    started_at: str = Field(default_factory=_now_iso)
    ended_at: Optional[str] = None
    root_path: str = ""
    objective: str = ""
    constraints: list[str] = Field(default_factory=list)
    validation_commands: list[str] = Field(default_factory=list)
    iteration_limit: int = 10
    status: RunStatus = RunStatus.FAILED
    summary: str = ""
    iterations: list[Iteration] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Audit event
# ---------------------------------------------------------------------------

class AuditEvent(BaseModel):
    timestamp: str = Field(default_factory=_now_iso)
    run_id: str = ""
    event_type: AuditEventType
    payload: dict[str, Any] = Field(default_factory=dict)
