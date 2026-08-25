"""
Execution & State — State/Context Manager (skeleton).

This is the piece that satisfies the exact contract named in the Module
Breakdown's "Implements" column for this module:

    record(execution_id, task_id, outcome)
    get_state(execution_id) -> ExecutionState

It is a thin façade over ExecutionStore. Per the Boundary column for this
module, Execution & State only tracks state that is handed to it — no
routing, no decisions about what runs next. That stays in Orchestration
(Execution Loop / Error Handling), which is a separate module and, in
this skeleton phase, its own separate task.

Callers, per the module breakdown's "Consumes" column, are direct in-
process calls — never events:
    - Orchestration's Session Manager (the primary caller in the real
      flow — see orchestrator plan §3.6.2)
    - Task runtime and Agent runtime, when they need to read state
      (e.g. a prior step's payload) rather than relying only on the
      dispatch context they're handed
"""

from dataclasses import dataclass
from typing import Any, Optional

from backend.models.execution import PipelineExecutionStatus, TaskExecutionStatus
from backend.platform.execution_state.execution_store import ExecutionStore


@dataclass
class ExecutionState:
    """
    The return shape for get_state(), matching what §6.4.2's addressable
    roots need to be built from later: run-level status/current step,
    plus results so far.
    """

    execution_id: str
    status: str
    current_task_id: Optional[str]
    step_results: dict[str, Any]


class StateContextManager:
    """
    Skeleton scope: wraps ExecutionStore's mocked methods behind the
    module's documented two-method contract. No new logic beyond that
    routing — the real work (and the real safeguards) live in
    ExecutionStore, or later, in the real database.
    """

    def __init__(self, store: Optional[ExecutionStore] = None) -> None:
        self.store = store or ExecutionStore()

    def start_run(
        self,
        pipeline_id: str,
        pipeline_version: str,
        flow_id: str,
        input_payload: dict[str, Any],
        idempotency_key: str,
    ) -> str:
        """
        Convenience entry point used by the Orchestration skeleton to
        kick off a run. Not part of the module's two named contract
        methods, but needed so a caller has a way to create state before
        it can record() anything against it.
        """
        execution = self.store.store_run(
            pipeline_id=pipeline_id,
            pipeline_version=pipeline_version,
            flow_id=flow_id,
            input_payload=input_payload,
            idempotency_key=idempotency_key,
        )
        self.store.set_status(execution.execution_id, PipelineExecutionStatus.RUNNING)
        return execution.execution_id

    def record(
        self,
        execution_id: str,
        task_id: str,
        outcome: dict[str, Any],
        attempt: int = 1,
    ) -> None:
        """
        record(execution_id, task_id, outcome) — the module's documented
        write contract.

        outcome is expected to look like the task.completed shape from
        §4.2 / §7.3 of the orchestrator plan:
            { "status": "SUCCESS" | "FAILED" | "ERROR", "payload": {...} }
        """
        status = TaskExecutionStatus(outcome.get("status", "SUCCESS"))
        payload = outcome.get("payload", {})
        self.store.save_result(
            execution_id=execution_id,
            task_id=task_id,
            attempt=attempt,
            status=status,
            payload=payload,
        )

    def get_state(self, execution_id: str) -> ExecutionState:
        """
        get_state(execution_id) -> ExecutionState — the module's
        documented read contract.
        """
        snapshot = self.store.get_status(execution_id)
        return ExecutionState(
            execution_id=snapshot["execution_id"],
            status=snapshot["status"],
            current_task_id=snapshot["current_task_id"],
            step_results=snapshot["step_results"],
        )

    def finish_run(self, execution_id: str, status: PipelineExecutionStatus) -> None:
        """Convenience helper mirroring the Session Manager's finish()
        operation (orchestrator plan §3.6.2 / TABLE 6) — marks the run
        terminal. Thin pass-through, no new logic."""
        self.store.set_status(execution_id, status)

    # ------------------------------------------------------------------
    # Prevent conflicts — pass-through to the store's placeholders
    # ------------------------------------------------------------------
    def lock(self, execution_id: str) -> bool:
        return self.store.lock(execution_id)

    def unlock(self, execution_id: str) -> None:
        self.store.unlock(execution_id)
