"""Unit tests for TAEL v6.2 Milestone 1: Unified CapabilityRouter."""

from __future__ import annotations

from pathlib import Path
import statistics
import sys
import time
import unittest
from unittest.mock import MagicMock

REPO_ROOT = Path(__file__).resolve().parents[1]
TAEL_CORE_DIR = REPO_ROOT / "tael-core"
TAEL_AGENT_DIR = REPO_ROOT / "tael-agent"
for _p in (REPO_ROOT, TAEL_CORE_DIR, TAEL_AGENT_DIR):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from ai.engine import AIEngine
from tael_agent.planner import AgentPlanner
from tael_core import CapabilityRouter as CoreCapabilityRouter
from tael_core import RoutingDecision as CoreRoutingDecision
from tael_core.router import CapabilityRouter, RoutingDecision


class TestCapabilityRouter(unittest.TestCase):
    def setUp(self) -> None:
        self.router = CapabilityRouter()

    def test_public_exports(self) -> None:
        self.assertIs(CoreCapabilityRouter, CapabilityRouter)
        self.assertIs(CoreRoutingDecision, RoutingDecision)

    def test_curated_fixture_accuracy_at_least_95_percent(self) -> None:
        # (prompt, kwargs, expected_mode, expected_needs_web_search)
        cases = [
            ("What is Python?", {}, "direct", False),
            ("Explain recursion", {}, "direct", False),
            ("What is SQL?", {}, "direct", False),
            ("How does a hash table work?", {}, "direct", False),
            ("Write a haiku about rain", {}, "direct", False),
            ("Solve 2x + 5 = 15", {}, "direct", False),
            ("Translate hello to Spanish", {}, "direct", False),
            ("Who is the CEO of OpenAI?", {}, "direct", True),
            ("What are GPT-6.3 features?", {}, "direct", True),
            ("What is the weather in Hyderabad today?", {}, "direct", True),
            ("Latest release notes for Python", {}, "direct", True),
            ("What is the current price of Bitcoin?", {}, "direct", True),
            ("Search online for Tauri v2 changelog", {}, "direct", True),
            ("What happened in AI news this week?", {}, "direct", True),
            ("Summarize this PDF", {"use_rag": True}, "rag", False),
            ("According to the document, what is the SLA?", {}, "rag", False),
            ("Find the clause on page 3 of my contract", {}, "rag", False),
            ("From the uploaded file, list key risks", {"has_focused_document": True}, "rag", False),
            ("List files in this repository", {"workspace": "d:/TAEL"}, "agent_handoff", False),
            ("Search code for PermissionGate", {"workspace": "d:/TAEL"}, "agent_handoff", False),
            ("Fix the bug in ai/engine.py", {"workspace": "d:/TAEL"}, "agent_handoff", False),
            ("Refactor the auth module in this project", {"workspace": "d:/TAEL"}, "agent_handoff", False),
        ]

        passed = 0
        failures = []
        for prompt, kwargs, exp_mode, exp_web in cases:
            decision = self.router.route(prompt, **kwargs)
            if decision.mode == exp_mode and decision.needs_web_search == exp_web:
                passed += 1
            else:
                failures.append((prompt, decision.mode, exp_mode, decision.needs_web_search, exp_web))

        accuracy = passed / len(cases)
        self.assertGreaterEqual(
            accuracy,
            0.95,
            f"Routing accuracy {accuracy:.1%} below 95%. Mismatches: {failures}",
        )

    def test_evergreen_minimal_budget(self) -> None:
        decision = self.router.route("What is Python?")
        self.assertEqual(decision.mode, "direct")
        self.assertEqual(decision.complexity, "low")
        self.assertEqual(decision.reasoning_budget, "minimal")
        self.assertFalse(decision.needs_rag)
        self.assertFalse(decision.needs_workspace)
        self.assertFalse(decision.needs_web_search)

    def test_offline_only_blocks_web_search_execution(self) -> None:
        decision = self.router.route(
            "Who is the CEO of OpenAI?",
            offline_only=True,
            allow_network_tools=True,
        )
        self.assertTrue(decision.needs_web_search)
        self.assertFalse(decision.web_search_allowed)
        self.assertTrue(decision.offline_only)
        self.assertIn("temporal_query_offline_suppressed", decision.reasons)

    def test_online_and_network_allowed_sets_signal(self) -> None:
        decision = self.router.route(
            "Who is the CEO of OpenAI?",
            offline_only=False,
            allow_network_tools=True,
        )
        self.assertTrue(decision.needs_web_search)
        self.assertTrue(decision.web_search_allowed)

    def test_memory_disabled_override(self) -> None:
        decision = self.router.route(
            "Remember my preferred coding style is concise Python",
            remember_memory=False,
        )
        self.assertFalse(decision.needs_memory)
        self.assertIn("memory_disabled", decision.reasons)

    def test_doc_reference_overrides_temporal_heuristic(self) -> None:
        decision = self.router.route("According to this document, what are the 2027 goals?")
        self.assertEqual(decision.mode, "rag")
        self.assertTrue(decision.needs_rag)
        self.assertFalse(decision.needs_web_search)

    def test_to_dict_serializable(self) -> None:
        data = self.router.route("Explain recursion").to_dict()
        self.assertIsInstance(data["reasons"], list)
        self.assertEqual(data["mode"], "direct")

    def test_engine_prepare_prompt_bypasses_unused_rag_and_memory(self) -> None:
        engine = AIEngine(
            app_config={
                "app": {"offline_only": True},
                "memory": {"remember_personal_info": False, "remember_long_term": False},
                "security": {"allow_network_tools": False},
                "model": {"context_length": 4096, "max_tokens": 512, "threads": 4, "batch_size": 128},
                "adaptive_parameters": {"enabled": True},
            }
        )
        mem_mgr = MagicMock()
        mem_mgr.get_settings.return_value = {
            "remember_personal_info": False,
            "remember_long_term": False,
        }
        mem_mgr.get_conversation_history.return_value = []
        rag_pipe = MagicMock()

        prepared = engine.prepare_prompt(
            "What is Python?",
            memory_manager=mem_mgr,
            rag_pipeline=rag_pipe,
            use_rag=False,
            session_id="s1",
        )
        mem_mgr.retrieve_relevant_memories.assert_not_called()
        rag_pipe.retrieve_texts.assert_not_called()
        self.assertIsNotNone(prepared.routing)
        assert prepared.routing is not None
        self.assertEqual(prepared.routing.mode, "direct")
        self.assertFalse(prepared.routing.needs_web_search)

    def test_planner_reuses_capability_router(self) -> None:
        planner = AgentPlanner()
        plan = planner.create_plan(
            "Search code for PermissionGate",
            workspace="d:/TAEL",
            available_tools=["list_dir", "search_code", "read_file", "rag_research"],
        )
        actions = [step.action for step in plan.steps]
        self.assertIn("search_code", actions)

        evergreen_plan = planner.create_plan(
            "Explain recursion",
            workspace="d:/TAEL",
            available_tools=["list_dir", "search_code", "read_file", "rag_research"],
        )
        evergreen_actions = [step.action for step in evergreen_plan.steps]
        self.assertNotIn("list_dir", evergreen_actions)
        self.assertNotIn("search_code", evergreen_actions)
        self.assertNotIn("rag_search", evergreen_actions)

    def test_routing_median_latency_under_5ms(self) -> None:
        prompts = [
            "What is Python?",
            "Who is the CEO of OpenAI?",
            "Search code for PermissionGate in this repo",
            "According to the document, summarize key takeaways",
        ]
        samples_ms = []
        for i in range(100):
            prompt = prompts[i % len(prompts)]
            t0 = time.perf_counter()
            self.router.route(prompt, workspace="d:/TAEL")
            samples_ms.append((time.perf_counter() - t0) * 1000.0)
        median_ms = statistics.median(samples_ms)
        self.assertLess(median_ms, 5.0, f"Median routing latency too high: {median_ms:.3f} ms")


if __name__ == "__main__":
    unittest.main()
