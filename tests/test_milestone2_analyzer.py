"""Unit & integration tests for Milestone 2: Vast Prompt Analyzer & Adaptive Engine v2."""

from __future__ import annotations

import time
import unittest

from ai.analyzer import PromptAnalyzer
from ai.engine import AIEngine
from config import load_config


class TestMilestone2PromptAnalyzer(unittest.TestCase):
    def setUp(self) -> None:
        self.analyzer = PromptAnalyzer()

    def test_all_16_intents_classified_accurately(self) -> None:
        cases = [
            ("Fix this Python traceback error in sqlite3", "debugging"),
            ("Refactor this function to reduce duplication and improve readability", "refactoring"),
            ("Code review this Rust IPC handler for security issues", "code_review"),
            ("Design the system architecture and database schema for a local agent", "architecture_design"),
            ("Implement a TypeScript React hook for debounced search", "code_generation"),
            ("Solve the derivative of 3x^2 + 2x and evaluate at x=4", "math_reasoning"),
            ("Compare SQLite FTS5 vs sqlite-vec pros and cons", "comparison"),
            ("Summarize the key takeaways from this meeting", "summarization"),
            ("Extract all names and dates and convert to JSON", "data_extraction"),
            ("Translate this paragraph into Spanish", "translation"),
            ("According to the uploaded file in this document, what is the SLA?", "document_query"),
            ("Explain how does BGE-small-en-v1.5 generate embeddings", "explanation"),
            ("Proofread and polish this email draft for a professional tone", "writing_editing"),
            ("Brainstorm 10 creative slogan ideas for a local AI app", "brainstorming"),
            ("Who is the creator of SQLite?", "qa_factual"),
            ("Good morning!", "general_chat"),
        ]
        for prompt, expected in cases:
            with self.subTest(prompt=prompt):
                res = self.analyzer.analyze(prompt)
                self.assertEqual(res.primary_intent, expected)

    def test_languages_constraints_complexity_and_ambiguity(self) -> None:
        complex_prompt = (
            "First, design a Rust and SQLite FTS5 search module. "
            "Then, implement error handling and tests. "
            "Return the schema as a markdown table and keep the explanation concise."
        )
        res = self.analyzer.analyze(complex_prompt)
        self.assertIn("Rust", res.detected_languages)
        self.assertIn("SQL", res.detected_languages)
        self.assertIn("format:table", res.constraints)
        self.assertIn("concise", res.constraints)
        self.assertIn("production_grade", res.constraints)
        self.assertEqual(res.complexity, "high")
        self.assertFalse(res.should_enhance)

        vague = self.analyzer.analyze("fix this")
        self.assertEqual(vague.primary_intent, "debugging")
        self.assertLess(vague.clarity_score, 0.7)
        self.assertTrue(len(vague.ambiguity_reasons) >= 1)
        self.assertTrue(vague.should_enhance)

    def test_analyzer_latency_under_5ms_per_prompt(self) -> None:
        sample = "Debug this Python sqlite3 query and return a concise JSON summary."
        t0 = time.perf_counter()
        for _ in range(100):
            self.analyzer.analyze(sample)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        self.assertLess(elapsed_ms / 100.0, 5.0)

    def test_engine_draft_includes_analysis_and_adaptive_params(self) -> None:
        cfg = load_config(user_path=None)
        engine = AIEngine(cfg)
        draft = engine.create_enhancement_draft("Compare Rust vs Python for CLI tools as a table")
        self.assertIsNotNone(draft.analysis)
        assert draft.analysis is not None
        self.assertEqual(draft.analysis["primary_intent"], "comparison")
        self.assertIn("Rust", draft.analysis["detected_languages"])
        self.assertIn("format:table", draft.analysis["constraints"])

        params = engine.adaptive.resolve("Audit this code for security bugs", cfg)
        self.assertIsNotNone(params.analysis)
        self.assertEqual(params.task_type, "programming")
        self.assertLessEqual(params.config.temperature, 0.25)
