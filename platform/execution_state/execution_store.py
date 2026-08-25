"""
Execution & State — Execution Store (skeleton).

Per the Module Breakdown, this module's job is:
  "Common execution-state tracking shared across Pipeline, Task, and Agent"

and its Boundary is implicit in its Implements contract: it only tracks
state that Orchestration's Session Manager (and, in principle, Task/Agent
runtimes) hand it. It does not decide *when* to write, what a run should
do next, or apply any workflow logic — that belongs to Orchestration.

Skeleton scope (per the Jira breakdown for this module):
  - Mock: store run information
  - Mock: read/write progress
  - Mock: prevent conflicts (lock/unlock placeholders)

Real behaviour NOT implemented yet, on purpose:
  - No real database — everything lives in an in-memory dict and is lost
    when the process restarts.
  - No real row locking. §9.3 of the Orchestrator Implementation Plan is
    explicit that the row lock is what stops a task.completed message and
    a timeout sweep from advancing the same run down two branches at once.
    lock()/unlock() below exist only as placeholders with that shape —
    wiring them into save_result() so they actually protect a write is
    real logic, out of scope for this skeleton pass.
  - No idempotency-key enforcement on store_run() (§3.6.1 / §9.3 — a
    duplicate trigger should return the existing execution instead of
    creating a second one). Mocked to always create a new record.
"""

from typing import Any, Optional

from backend.models.execution import (
    PipelineExecution,
    PipelineExecutionStatus,
    StepResult,
    TaskExecution,
    TaskExecutionStatus,
    _utcnow,
)


def _log(event: str, **fields: Any) -> None:
    """
    Stand-in for the shared Logging module (platform/logging), which is
    being built as its own skeleton in parallel. §3.10.1 of the
    orchestrator plan requires every line touching a run to carry
    execution_id (and task_execution_id where relevant) so a run can be
    reconstructed from logs alone — this mock keeps that shape even
    though it just prints for now.
    """
    context = " ".join(f"{k}={v}" for k, v in fields.items())
    print(f"[execution_store] {event} | {context}")


class ExecutionStore:
    """In-memory stand-in for the real execution tables."""

    def __init__(self) -> None:
        self._executions: dict[str, PipelineExecution] = {}
        self._task_executions: dict[str, list[TaskExecution]] = {}
        self._locked: set[str] = set()

    # ------------------------------------------------------------------
    # Mock: store run information
    # ------------------------------------------------------------------
    def store_run(
        self,
        pipeline_id: str,
        pipeline_version: str,
        flow_id: str,
        input_payload: dict[str, Any],
        idempotency_key: str,
    ) -> PipelineExecution:
        """
        Create a fake pipeline_execution row and hold it in memory.

        Real version would: check idempotency_key for a unique-violation
        redelivery (§3.6.1) and open this insert inside the session
        manager's transaction. Here we just create it, every time.
        """
        execution = PipelineExecution(
            pipeline_id=pipeline_id,
            pipeline_version=pipeline_version,
            flow_id=flow_id,
            input_payload=input_payload,
            idempotency_key=idempotency_key,
            status=PipelineExecutionStatus.PENDING,
        )
        self._executions[execution.execution_id] = execution
        self._task_executions[execution.execution_id] = []
        _log("run stored", execution_id=execution.execution_id, pipeline_id=pipeline_id)
        return execution

    # ------------------------------------------------------------------
    # Mock: read/write progress — write side
    # ------------------------------------------------------------------
    def save_result(
        self,
        execution_id: str,
        task_id: str,
        attempt: int,
        status: TaskExecutionStatus,
        payload: Optional[dict[str, Any]] = None,
    ) -> TaskExecution:
        """
        Record one task/agent attempt's outcome and fold it into the
        run's step_results, the way §6.3 describes: step_results is
        rewritten on every state transition, keyed by task_id.

        Real version does this inside the row-locked transaction from
        §9.3; this mock just writes straight through.
        """
        execution = self._require_execution(execution_id)
        payload = payload or {}

        task_execution = TaskExecution(
            execution_id=execution_id,
            task_id=task_id,
            attempt=attempt,
            status=status,
            response_payload=payload,
            completed_at=_utcnow(),
        )
        self._task_executions[execution_id].append(task_execution)

        execution.step_results[task_id] = StepResult(status=status.value, payload=payload)
        execution.current_task_id = task_id
        execution.updated_at = _utcnow()

        _log(
            "progress saved",
            execution_id=execution_id,
            task_id=task_id,
            status=status.value,
        )
        return task_execution

    # ------------------------------------------------------------------
    # Mock: read/write progress — read side
    # ------------------------------------------------------------------
    def get_status(self, execution_id: str) -> dict[str, Any]:
        """
        Return the current status, current step, and results so far —
        exactly the three things the Jira sub-task names.
        """
        execution = self._require_execution(execution_id)
        return {
            "execution_id": execution.execution_id,
            "status": execution.status.value,
            "current_task_id": execution.current_task_id,
            "step_results": {
                task_id: {"status": r.status, "payload": r.payload}
                for task_id, r in execution.step_results.items()
            },
        }

    def set_status(self, execution_id: str, status: PipelineExecutionStatus) -> None:
        """Small helper so callers (Orchestration mocks) can move a run
        between PENDING / RUNNING / COMPLETED / FAILED without reaching
        into the store's internals."""
        execution = self._require_execution(execution_id)
        execution.status = status
        execution.updated_at = _utcnow()
        if status in (PipelineExecutionStatus.COMPLETED, PipelineExecutionStatus.FAILED, PipelineExecutionStatus.CANCELLED):
            execution.completed_at = _utcnow()
        _log("status changed", execution_id=execution_id, status=status.value)

    def get_task_executions(self, execution_id: str) -> list[TaskExecution]:
        """All attempts recorded for a run, in the order they happened."""
        self._require_execution(execution_id)
        return list(self._task_executions[execution_id])

    # ------------------------------------------------------------------
    # Mock: prevent conflicts
    # ------------------------------------------------------------------
    def lock(self, execution_id: str) -> bool:
        """
        Placeholder for the row lock in §9.3. Does not actually block a
        concurrent caller yet — it just tracks that a lock was
        "acquired" so the shape exists for the real transactional lock
        to slot into later.
        """
        self._require_execution(execution_id)
        self._locked.add(execution_id)
        _log("locked (placeholder — not enforced)", execution_id=execution_id)
        return True

    def unlock(self, execution_id: str) -> None:
        """Placeholder release. See lock() above."""
        self._locked.discard(execution_id)
        _log("unlocked (placeholder — not enforced)", execution_id=execution_id)

    # ------------------------------------------------------------------
    def _require_execution(self, execution_id: str) -> PipelineExecution:
        execution = self._executions.get(execution_id)
        if execution is None:
            raise KeyError(f"No such execution_id: {execution_id}")
        return execution
