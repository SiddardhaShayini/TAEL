"""Unit tests for TAEL v6.1 Milestone 1: Core Agent Engine & Contracts."""

from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import unittest

TAEL_AGENT_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = TAEL_AGENT_DIR.parent
if str(TAEL_AGENT_DIR) not in sys.path:
    sys.path.insert(0, str(TAEL_AGENT_DIR))

from tael_agent import (
    AgentPlanner,
    AgentState,
    AgentStateMachine,
    InvalidStateTransitionError,
    MAX_PLAN_STEPS,
    TaelAgent,
    ToolManifest,
    ToolRegistry,
    parse_plan_json,
)
from tael_core.contracts import load_ipc_contract
from tael_core.database import DatabaseManager
from tael_core.engine import load_config


class TestV61Milestone1AgentEngine(unittest.TestCase):
    def test_state_machine_transitions_and_guards(self) -> None:
        sm = AgentStateMachine()
        self.assertEqual(sm.state, AgentState.IDLE)

        with self.assertRaises(InvalidStateTransitionError):
            sm.transition_to(AgentState.COMPLETED)

        sm.transition_to(AgentState.PLANNING, "start")
        sm.transition_to(AgentState.WAITING_APPROVAL, "ready")
        sm.transition_to(AgentState.PLANNING, "regenerate")
        sm.transition_to(AgentState.WAITING_APPROVAL, "ready again")
        sm.transition_to(AgentState.RUNNING, "approved")
        sm.transition_to(AgentState.PAUSED, "user pause")
        sm.transition_to(AgentState.RUNNING, "user resume")
        sm.transition_to(AgentState.COMPLETED, "done")
        self.assertTrue(sm.is_terminal)

        with self.assertRaises(InvalidStateTransitionError):
            sm.transition_to(AgentState.RUNNING)

    def test_structured_json_planner_and_llm_fallback(self) -> None:
        planner = AgentPlanner(max_steps=12)
        self.assertEqual(planner.max_steps, MAX_PLAN_STEPS)

        # Valid LLM JSON plan
        valid_json = json.dumps(
            {
                "goal": "Inspect repo",
                "estimated_steps": 2,
                "steps": [
                    {"id": 1, "tool": "list_dir", "reason": "List workspace files", "status": "pending"},
                    {"id": 2, "tool": "synthesize_response", "reason": "Summarize structure", "status": "pending"},
                ],
            }
        )
        plan = planner.create_plan(
            "Inspect repo",
            available_tools=["list_dir"],
            llm_plan_fn=lambda _g: valid_json,
        )
        self.assertEqual(plan.source, "llm_json")
        self.assertEqual(plan.estimated_steps, 2)
        self.assertEqual(plan.steps[0].tool, "list_dir")

        # Malformed LLM output falls back to deterministic structured plan
        fallback_plan = planner.create_plan(
            "Summarize this architecture",
            llm_plan_fn=lambda _g: "not valid json at all",
        )
        self.assertEqual(fallback_plan.source, "deterministic")
        self.assertGreaterEqual(fallback_plan.estimated_steps, 2)
        parsed_roundtrip = json.loads(fallback_plan.to_json())
        self.assertIn("steps", parsed_roundtrip)
        self.assertEqual(parsed_roundtrip["estimated_steps"], len(parsed_roundtrip["steps"]))

        # parse_plan_json rejects disallowed tools
        bad = parse_plan_json(
            json.dumps({"steps": [{"tool": "shell_exec", "reason": "hack"}]}),
            goal="x",
            analysis=fallback_plan.analysis,
            allowed_tools=["list_dir"],
        )
        self.assertIsNone(bad)

    def test_tool_registry_guardrails_and_envelope_truncation(self) -> None:
        registry = ToolRegistry(max_output_bytes=512)
        with self.assertRaises(ValueError):
            registry.register(
                ToolManifest(
                    name="terminal",
                    category="terminal",
                    description="Blocked in v6.1",
                    permission="terminal",
                    risk_level="critical",
                ),
                handler=lambda _a: "nope",
            )

        registry.register(
            ToolManifest(
                name="read_big",
                category="filesystem",
                description="Reads large content",
                permission="file_read",
                risk_level="low",
            ),
            handler=lambda _a: "A" * 2000,
        )
        env = registry.execute_envelope("read_big", {})
        self.assertTrue(env.success)
        self.assertIn("...[truncated at 512 bytes]", env.output)
        self.assertIsNone(env.error)

    def test_sequential_agent_lifecycle_and_workspace_check(self) -> None:
        cfg = load_config(user_path=None)
        with tempfile.TemporaryDirectory() as tmp:
            workspace_dir = Path(tmp) / "workspace"
            workspace_dir.mkdir()
            with DatabaseManager(Path(tmp) / "tael_v61.db") as db:
                events = []
                agent = TaelAgent(
                    db,
                    cfg,
                    on_state_change=lambda ctx: events.append(ctx.state.value),
                )
                agent.tools.register_manifest(
                    ToolManifest(
                        name="list_dir",
                        category="filesystem",
                        description="List files in workspace",
                        permission="file_read",
                        risk_level="low",
                        requires_workspace=True,
                    ),
                    handler=lambda _args: ["README.md", "src/"],
                )

                # Plan -> Regenerate -> Approve -> Completed
                status = agent.start_plan("Explore project files", workspace=str(workspace_dir))
                self.assertEqual(status["state"], "WaitingApproval")
                run_id = status["run_id"]

                regen = agent.regenerate_plan(run_id)
                self.assertEqual(regen["state"], "WaitingApproval")

                res = agent.approve_plan(run_id)
                self.assertEqual(res.state, AgentState.COMPLETED)
                self.assertTrue(res.prepared_prompt)
                self.assertIn("Completed", res.summary)
                self.assertEqual(events[0], "Planning")
                self.assertEqual(events[-1], "Completed")

                # Cancel before approval
                c_status = agent.start_plan("Another task", workspace=str(workspace_dir))
                cancelled = agent.cancel_run(c_status["run_id"])
                self.assertEqual(cancelled["state"], "Cancelled")

                # Missing workspace fails pre-step check for workspace-scoped tool
                bad_status = agent.start_plan(
                    "Explore missing dir",
                    workspace=None,
                    llm_plan_fn=lambda _g: json.dumps(
                        {
                            "goal": "Explore missing dir",
                            "steps": [
                                {"id": 1, "tool": "list_dir", "reason": "List files", "status": "pending"}
                            ],
                        }
                    ),
                )
                bad_res = agent.approve_plan(bad_status["run_id"])
                self.assertEqual(bad_res.state, AgentState.FAILED)
                self.assertIn("Workspace required", bad_res.error or "")

    def test_ipc_contract_contains_v61_agent_commands_and_events(self) -> None:
        contract = load_ipc_contract(REPO_ROOT / "shared" / "ipc_contract.json")
        for cmd in (
            "agent_plan",
            "agent_approve",
            "agent_regenerate",
            "agent_cancel",
            "agent_pause",
            "agent_resume",
            "agent_status",
            "agent_list_tools",
        ):
            self.assertIn(cmd, contract["commands"])
        for evt in ("agent_state", "agent_step", "agent_permission_request"):
            self.assertIn(evt, contract["events"])
