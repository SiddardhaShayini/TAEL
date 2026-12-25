"""Unit & integration tests for Milestone 1: Memory System Fix & Hybrid Persistence Pipeline."""

from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

from ai.memory import MemoryManager, extract_facts_deterministic
from config import load_config
from database import DatabaseManager


class _StubEmbedder:
    """Deterministic lightweight 384-dim embedder for offline unit tests."""

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for text in texts:
            vec = [0.0] * 384
            lower = text.lower()
            for token in lower.split():
                idx = hash(token) % 384
                vec[idx] += 1.0
            norm = sum(v * v for v in vec) ** 0.5 or 1.0
            vectors.append([v / norm for v in vec])
        return vectors


class TestMilestone1MemoryPipeline(unittest.TestCase):
    def test_expanded_natural_language_extraction_and_false_positive_guards(self) -> None:
        facts = extract_facts_deterministic(
            "I'm Siddardha and I am a software engineer. "
            "I live in Hyderabad. I use Windows 11 with 8GB RAM. "
            "Note that my project uses Tauri v2. Please keep responses concise."
        )
        contents = [f.content for f in facts]
        categories = {f.category for f in facts}
        self.assertIn("personal", categories)
        self.assertIn("long_term", categories)
        self.assertIn("preference", categories)
        self.assertTrue(any("Siddardha" in c for c in contents))
        self.assertTrue(any("software engineer" in c for c in contents))
        self.assertTrue(any("Hyderabad" in c for c in contents))
        self.assertTrue(any("Windows 11" in c for c in contents))
        self.assertTrue(any("Tauri v2" in c for c in contents))
        self.assertTrue(any("concise" in c for c in contents))

        # Transient states and questions must NOT be extracted as facts.
        transient = extract_facts_deterministic(
            "I'm trying to fix a bug. I'm stuck here. What is Python?"
        )
        self.assertEqual(transient, [])

    def test_vector_indexing_deduplication_hybrid_retrieval_and_delete(self) -> None:
        cfg = load_config(user_path=None)
        embedder = _StubEmbedder()
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "tael.db"
            with DatabaseManager(db_path) as db:
                self.assertGreaterEqual(db.schema_version, 2)
                mgr = MemoryManager(db, cfg, embedder=embedder)
                mgr.update_settings(remember_personal_info=True, remember_long_term=True)

                stored = mgr.extract_and_store_from_message(
                    "I'm Siddardha and I'm building TAEL AI on Windows 11. I prefer Rust and Python."
                )
                self.assertGreaterEqual(len(stored), 3)

                # Near-duplicate update should not duplicate row count
                before_count = len(mgr.list_memories())
                mgr.save_memory("long_term", "I'm building TAEL AI on Windows 11 8GB RAM")
                after_count = len(mgr.list_memories())
                self.assertEqual(before_count, after_count)

                # Vector table has entries and hybrid retrieval returns relevant memory
                vec_count = db.conn.execute("SELECT COUNT(*) FROM memory_embeddings").fetchone()[0]
                self.assertGreaterEqual(vec_count, 3)

                retrieved = mgr.retrieve_relevant_memories("What OS am I building TAEL AI on?")
                self.assertTrue(any("TAEL AI" in r for r in retrieved))

                # Deleting memory also cleans up vec0 memory_embeddings
                first_id = mgr.list_memories()[0]["id"]
                self.assertTrue(mgr.delete_memory(first_id))
                remaining_vecs = db.conn.execute(
                    "SELECT COUNT(*) FROM memory_embeddings WHERE memory_id = ?", (first_id,)
                ).fetchone()[0]
                self.assertEqual(remaining_vecs, 0)
