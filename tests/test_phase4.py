"""Unit & integration tests for Phase 4: System Prompt, ContextBuilder, Enhancement, Adaptive Params."""

from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

from ai.engine import AIEngine
from ai.enhancement import PromptEnhancer, PromptNotVerifiedError
from ai.inference import ContextBuilder, estimate_tokens
from ai.parameters import AdaptiveParameterEngine
from ai.prompts import TAEL_SYSTEM_PROMPT
from config import load_config
from database import DatabaseManager


class TestPhase4AIEngine(unittest.TestCase):
    def test_system_prompt_contains_core_identity_and_rules(self) -> None:
        self.assertIn("TAEL", TAEL_SYSTEM_PROMPT)
        self.assertIn("PERSONALITY:", TAEL_SYSTEM_PROMPT)
        self.assertIn("PRIVACY, MEMORY & HONESTY RULES:", TAEL_SYSTEM_PROMPT)
        self.assertIn("Never describe yourself as a human.", TAEL_SYSTEM_PROMPT)

    def test_context_builder_trims_oldest_history_first(self) -> None:
        builder = ContextBuilder()
        history = [
            {"role": "user", "content": f"Old message #{i} " + ("word " * 40)}
            for i in range(12)
        ]
        built = builder.build(
            "Latest question?",
            system_prompt="You are TAEL.",
            memories=["User prefers Python"],
            rag_chunks=["Local SQLite stores vectors."],
            history=history,
            context_length=512,
            reserved_output_tokens=128,
        )
        self.assertLessEqual(built.total_input_tokens, built.available_input_budget)
        self.assertGreater(built.trimmed_history_turns, 0)
        # Newest turn should be retained before older turns
        history_texts = [m["content"] for m in built.messages if m["role"] == "user"]
        self.assertIn("Latest question?", history_texts[-1])
        if len(history_texts) > 1:
            self.assertIn("Old message #11", history_texts[-2])
        self.assertGreater(estimate_tokens("hello"), 0)

    def test_human_verification_gate_and_prompt_history(self) -> None:
        engine = AIEngine(load_config(user_path=None))
        draft = engine.create_enhancement_draft("fix my bug")
        self.assertEqual(draft.status, "pending_review")
        self.assertIn("root cause", draft.enhanced_prompt.lower())

        # Must block dispatch before human verification
        with self.assertRaises(PromptNotVerifiedError):
            engine.prepare_from_draft(draft)

        with tempfile.TemporaryDirectory() as tmp:
            with DatabaseManager(Path(tmp) / "tael.db") as db:
                # Approve path
                approved = engine.resolve_draft(draft, "approve", db=db)
                self.assertEqual(draft.status, "approved")
                prepared = engine.prepare_from_draft(draft)
                self.assertEqual(prepared.approved_prompt, approved)

                # Edit path
                draft_edit = engine.create_enhancement_draft("explain rag")
                edited = engine.resolve_draft(
                    draft_edit, "edit", edited_prompt="Explain local RAG with sqlite-vec.", db=db
                )
                self.assertEqual(draft_edit.status, "edited")
                self.assertEqual(edited, "Explain local RAG with sqlite-vec.")

                # Skip path
                draft_skip = engine.create_enhancement_draft("hello")
                skipped = engine.resolve_draft(draft_skip, "skip", db=db)
                self.assertEqual(draft_skip.status, "skipped")
                self.assertEqual(skipped, "hello")

                rows = db.prompt_history.list_recent(limit=10)
                self.assertEqual(len(rows), 3)
                accepted_flags = sorted(r["accepted"] for r in rows)
                self.assertEqual(accepted_flags, [0, 1, 1])

        # Empty edit must fail
        enhancer = PromptEnhancer()
        d2 = enhancer.enhance("test")
        with self.assertRaises(ValueError):
            enhancer.resolve(d2, "edit", edited_prompt="   ")

    def test_adaptive_parameters_and_manual_override(self) -> None:
        cfg = load_config(user_path=None)
        adaptive = AdaptiveParameterEngine()

        math_res = adaptive.resolve("Solve the integral of x^2 dx", cfg)
        self.assertEqual(math_res.task_type, "math_logic")
        self.assertAlmostEqual(math_res.config.temperature, 0.1)
        self.assertAlmostEqual(math_res.config.top_p, 0.85)
        self.assertEqual(math_res.config.max_tokens, 1536)

        code_res = adaptive.resolve("Debug this Python traceback in sqlite3", cfg)
        self.assertEqual(code_res.task_type, "programming")
        self.assertAlmostEqual(code_res.config.temperature, 0.2)
        self.assertAlmostEqual(code_res.config.top_p, 0.90)
        self.assertEqual(code_res.config.max_tokens, 2048)

        rag_res = adaptive.resolve("Summarize the document findings", cfg, has_rag_context=True)
        self.assertEqual(rag_res.task_type, "rag_factual")
        self.assertAlmostEqual(rag_res.config.temperature, 0.2)
        self.assertEqual(rag_res.config.max_tokens, 1536)

        creative_res = adaptive.resolve("Write a short sci-fi story about a local AI", cfg)
        self.assertEqual(creative_res.task_type, "creative")
        self.assertAlmostEqual(creative_res.config.temperature, 0.8)

        # Disabled adaptive mode falls back to config/manual values
        disabled_res = adaptive.resolve(
            "Solve 2+2",
            cfg,
            adaptive_enabled=False,
            manual_overrides={"temperature": 0.55},
            hardware_caps={"max_context_length": 2048, "max_tokens": 512, "max_threads": 2},
        )
        self.assertFalse(disabled_res.adaptive_enabled)
        self.assertAlmostEqual(disabled_res.config.temperature, 0.55)
        self.assertEqual(disabled_res.config.context_length, 2048)
        self.assertEqual(disabled_res.config.max_tokens, 512)
        self.assertEqual(disabled_res.config.threads, 2)

    def test_prompt_enhancer_code_example_intent_and_overbudget_clipping(self) -> None:
        engine = AIEngine(load_config(user_path=None))
        draft = engine.create_enhancement_draft(
            "give me small example using python code for RAG and simply explain how flow works"
        )
        self.assertNotIn("root cause", draft.enhanced_prompt.lower())
        self.assertIn("runnable code example", draft.enhanced_prompt.lower())

        # Over-budget single user prompt must be clipped to fit available_input_budget
        builder = ContextBuilder()
        huge_prompt = "word " * 500
        built = builder.build(
            huge_prompt,
            system_prompt="You are TAEL.",
            context_length=256,
            reserved_output_tokens=64,
        )
        self.assertLessEqual(built.total_input_tokens, built.available_input_budget)

        # Duplicate trailing user turn in history is deduplicated
        prepared = engine.prepare_prompt(
            "Hello TAEL",
            history=[
                {"role": "user", "content": "Earlier"},
                {"role": "assistant", "content": "Hi"},
                {"role": "user", "content": "Hello TAEL"},
            ],
        )
        user_turns = [m["content"] for m in prepared.context.messages if m["role"] == "user"]
        self.assertEqual(user_turns, ["Earlier", "Hello TAEL"])


if __name__ == "__main__":
    unittest.main()
