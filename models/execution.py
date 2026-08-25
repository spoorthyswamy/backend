"""
Execution & State — data models.

These are the "structure only" fields for run tracking referenced by the
Jira skeleton task for the Execution & State module. Field names and types
are taken directly from the Orchestrator Implementation Plan:

  - PipelineExecution  <- §6.1 (doc TABLE 36)
  - TaskExecution      <- §6.2 (doc TABLE 37)
  - step_results shape <- §6.3 (doc TABLE 38)

This is skeleton scope only: no DB, no persistence. Everything below is
just the shape of the data — the ExecutionStore (in this phase) holds it
in memory.
"""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Optional
import uuid


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _new_uuid() -> str:
    return str(uuid.uuid4())


class PipelineExecutionStatus(str, Enum):
    """§6.1 — the run-level status values named in the plan."""

    PENDING = "PENDING"
    RUNNING = "RUNNING"
    WAITING_TASK_COMPLETION = "WAITING_TASK_COMPLETION"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class TaskExecutionStatus(str, Enum):
    """§6.2 — the step-level status values named in the plan."""

    DISPATCHED = "DISPATCHED"
    SUCCESS = "SUCCESS"
    FAILED = "FAILED"
    ERROR = "ERROR"
    TIMED_OUT = "TIMED_OUT"


@dataclass
class StepResult:
    """
    One entry inside PipelineExecution.step_results, keyed by task_id.
    §6.3: "A map of task id to the structured output of completed tasks
    within the current execution."
    """

    status: str
    payload: dict[str, Any] = field(default_factory=dict)


@dataclass
class PipelineExecution:
    """
    §6.1 — one row per pipeline run.

    Real fields per the plan's model table (TABLE 36):
      execution_id, idempotency_key, pipeline_id, pipeline_version,
      flow_id, status, current_task_id, input_payload, step_results,
      error_details, started_at, updated_at, completed_at
    """

    pipeline_id: str
    pipeline_version: str
    flow_id: str
    input_payload: dict[str, Any]
    idempotency_key: str
    execution_id: str = field(default_factory=_new_uuid)
    status: PipelineExecutionStatus = PipelineExecutionStatus.PENDING
    current_task_id: Optional[str] = None
    step_results: dict[str, StepResult] = field(default_factory=dict)
    error_details: Optional[dict[str, Any]] = None
    started_at: datetime = field(default_factory=_utcnow)
    updated_at: datetime = field(default_factory=_utcnow)
    completed_at: Optional[datetime] = None


@dataclass
class TaskExecution:
    """
    §6.2 — one row per attempt of one task/agent within a run.

    Real fields per the plan's model table (TABLE 37):
      task_execution_id, execution_id, task_id, attempt, status,
      request_payload, response_payload, dispatched_at, deadline_at,
      completed_at

    request_payload/response_payload are the agent trace (§3.10.1.1) in
    the real system. In this skeleton they just hold whatever mock input
    and output were passed through.
    """

    execution_id: str
    task_id: str
    attempt: int
    task_execution_id: str = field(default_factory=_new_uuid)
    status: TaskExecutionStatus = TaskExecutionStatus.DISPATCHED
    request_payload: dict[str, Any] = field(default_factory=dict)
    response_payload: dict[str, Any] = field(default_factory=dict)
    dispatched_at: datetime = field(default_factory=_utcnow)
    deadline_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
