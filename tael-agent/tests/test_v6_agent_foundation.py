"""Foundation tests for TAEL Agent v6 (exclusively inside tael-agent/)."""

from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest

TAEL_AGENT_DIR = Path(__file__).resolve().parents[1]
if str(TAEL_AGENT_DIR) not in sys.path:
    sys.path.insert(0, str(TAEL_AGENT_DIR))

from tael_agent import AgentPlanner, EXPECTED_CORE_API_VERSION, TaelAgent, ToolSpec
import tael_core
from tael_core.database import DatabaseManager
from tael_core.engine import load_config


class TestV6AgentFoundation(unittest.TestCase):
    def test_core_api_version_and_planner(self) -> None:
        self.assertEqual(tael_core.CORE_API_VERSION, EXPECTED_CORE_API_VERSION)
        planner = AgentPlanner(max_steps=4)
        plan = planner.create_plan(
            "Remember my project uses Rust; search this document for SQLite architecture",
            has_rag_context=True,
        )
        actions = [s.action for s in plan.steps]
        self.assertIn("retrieve_memory", actions)
        self.assertIn("search_documents", actions)
        self.assertEqual(actions[-1], "synthesize_response")

    def test_agent_tool_permission_gate_and_run_goal(self) -> None:
        cfg = load_config(user_path=None)
        with tempfile.TemporaryDirectory() as tmp:
            with DatabaseManager(Path(tmp) / "tael_v6.db") as db:
                agent = TaelAgent(db, cfg)
                agent.tools.register(
                    ToolSpec(
                        name="rag_search",
                        description="Search local documents",
                        risk_level="low",
                        handler=lambda args: f"searched:{args.get('query', '')}",
                    )
                )
                agent.tools.register(
                    ToolSpec(
                        name="shell_exec",
                        description="Execute local shell command",
                        risk_level="critical",
                        handler=lambda args: "executed",
                    )
                )

                # Critical tool blocked without confirmation
                denied = agent.tools.run("shell_exec", {"cmd": "dir"})
                self.assertFalse(denied.allowed)

                # Low-risk tool succeeds inside run_goal
                result = agent.run_goal("Search this document for TAEL", use_rag=False)
                self.assertTrue(result.prepared_prompt)
                self.assertTrue(any(r.allowed and "searched:" in str(r.output) for r in result.tool_results))
