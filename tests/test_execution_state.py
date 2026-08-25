"""
Execution & State — skeleton smoke test.

Not a real business-logic test (there isn't any yet). This proves the
skeleton's shape works end to end, the way the Jira card for this module
implies it should be checkable on its own before Orchestration exists:

  1. store run information for a fake pipeline run
  2. read/write progress for one TASK step and one AGENT step in sequence
     (mirroring parse_story -> generate_plan from the real pipeline
     definition, TABLE 60 in the orchestrator plan)
  3. read the state back and confirm it reflects both steps
  4. exercise the lock/unlock placeholders
  5. finish the run and confirm the terminal status sticks

Run it directly:
    cd intelliq_work
    python -m backend.tests.test_execution_state

Or with unittest / pytest from the same directory.
"""

import unittest

from backend.models.execution import PipelineExecutionStatus, TaskExecutionStatus
from backend.platform.execution_state.state_context_manager import StateContextManager


class TestExecutionStateSkeleton(unittest.TestCase):
    def setUp(self) -> None:
        self.mgr = StateContextManager()

    def test_full_mock_flow(self) -> None:
        # 1. store run information
        execution_id = self.mgr.start_run(
            pipeline_id="test_case_generation",
            pipeline_version="1.0.0",
            flow_id="flow_tcg_main",
            input_payload={
                "upload_id": "3f2b1c88-77aa-4d1e-9f60-2c1b0a5e7d31",
                "project_id": "c1d2e3f4-5a6b-7c8d-9e0f-1a2b3c4d5e6f",
                "locale": "en",
            },
            idempotency_key="upload:3f2b1c88-77aa-4d1e-9f60-2c1b0a5e7d31",
        )
        self.assertTrue(execution_id)

        state = self.mgr.get_state(execution_id)
        self.assertEqual(state.status, PipelineExecutionStatus.RUNNING.value)
        self.assertEqual(state.step_results, {})

        # 2a. read/write progress — a TASK step (parse_story) succeeds
        self.mgr.record(
            execution_id=execution_id,
            task_id="parse_story",
            outcome={"status": "SUCCESS", "payload": {"story_id": "US-123"}},
        )

        # 2b. read/write progress — an AGENT step (generate_plan) succeeds
        self.mgr.record(
            execution_id=execution_id,
            task_id="generate_plan",
            outcome={"status": "SUCCESS", "payload": {"plan_id": "PLAN-456"}},
        )

        # 3. state reflects both steps, most recent as current_task_id
        state = self.mgr.get_state(execution_id)
        self.assertEqual(state.current_task_id, "generate_plan")
        self.assertEqual(state.step_results["parse_story"]["payload"]["story_id"], "US-123")
        self.assertEqual(state.step_results["generate_plan"]["payload"]["plan_id"], "PLAN-456")

        # 4. lock/unlock placeholders don't raise, and are no-ops (not
        #    enforced yet — see execution_store.py docstring)
        self.assertTrue(self.mgr.lock(execution_id))
        self.mgr.unlock(execution_id)

        # 5. finish the run
        self.mgr.finish_run(execution_id, PipelineExecutionStatus.COMPLETED)
        state = self.mgr.get_state(execution_id)
        self.assertEqual(state.status, PipelineExecutionStatus.COMPLETED.value)

    def test_a_failed_outcome_is_still_recorded_not_raised(self) -> None:
        """
        Mirrors §7.2's three-outcome model: FAILED is a legitimate
        business outcome the store must record like any other, not an
        exception. Deciding what happens next (retry / route elsewhere)
        is Orchestration's job, not this module's.
        """
        execution_id = self.mgr.start_run(
            pipeline_id="test_case_generation",
            pipeline_version="1.0.0",
            flow_id="flow_tcg_main",
            input_payload={},
            idempotency_key="upload:demo-2",
        )
        self.mgr.record(
            execution_id=execution_id,
            task_id="review_plan",
            outcome={
                "status": "FAILED",
                "payload": {"gaps": ["missing negative case"], "score": 0.6},
            },
        )
        state = self.mgr.get_state(execution_id)
        self.assertEqual(state.step_results["review_plan"]["status"], TaskExecutionStatus.FAILED.value)


if __name__ == "__main__":
    unittest.main(verbosity=2)
