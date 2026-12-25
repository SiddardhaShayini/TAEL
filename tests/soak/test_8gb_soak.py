"""50-turn 8 GB RAM / CPU-only soak test for TAEL AI v5 Stable (Milestone 9)."""

from __future__ import annotations

import gc
from pathlib import Path
import tempfile
import unittest

import psutil

from ai.engine import AIEngine
from ai.memory import MemoryManager
from ai.rag import RagPipeline
from ai.security import PermissionGate
from config import load_config
from database import DatabaseManager


class _SoakStubEmbedder:
    """Fast deterministic 384-dim embedder for 50-turn soak verification."""

    def embed_batch(self, texts: list[str]) -> list[list[float]]:
        out: list[list[float]] = []
        for text in texts:
            vec = [0.0] * 384
            for tok in text.lower().split():
                vec[hash(tok) % 384] += 1.0
            norm = sum(v * v for v in vec) ** 0.5 or 1.0
            out.append([v / norm for v in vec])
        return out

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return self.embed_batch(texts)

    def unload(self) -> None:
        pass


class Test8GbHardwareSoak(unittest.TestCase):
    def test_50_turn_session_rss_stability_and_wal_cleanup(self) -> None:
        cfg = load_config(user_path=None)
        proc = psutil.Process()

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            db_path = tmp_path / "tael_soak.db"
            doc_path = tmp_path / "soak_guide.md"
            doc_path.write_text(
                "\n\n".join(
                    f"Section {i}: TAEL AI v5 operates locally on Windows 11 8GB RAM laptops."
                    for i in range(1, 21)
                ),
                encoding="utf-8",
            )

            with DatabaseManager(db_path) as db:
                embedder = _SoakStubEmbedder()
                mgr = MemoryManager(db, cfg, embedder=embedder)
                mgr.update_settings(remember_personal_info=True, remember_long_term=True)
                rag = RagPipeline(db, cfg, embedder=embedder)  # type: ignore[arg-type]
                gate = PermissionGate(db)
                engine = AIEngine(cfg)

                gate.require("document_ingest", scope=str(doc_path))
                ingest = rag.ingest_file(doc_path)
                self.assertEqual(ingest.status, "indexed")

                sess = mgr.create_session("50-Turn Soak Session")
                rss_after_warmup_mb = 0.0

                for turn in range(1, 51):
                    user_text = (
                        f"Turn {turn}: I prefer concise Python code. "
                        "Explain how TAEL AI v5 handles local RAG on 8GB RAM."
                    )
                    mgr.add_message(sess["id"], "user", user_text)
                    mgr.extract_and_store_from_message(user_text, session_id=sess["id"])

                    draft = engine.create_enhancement_draft(user_text)
                    approved = engine.resolve_draft(draft, "approve", db=db)
                    prepared = engine.prepare_prompt(
                        approved,
                        memory_manager=mgr,
                        rag_pipeline=rag,
                        use_rag=True,
                        session_id=sess["id"],
                    )
                    self.assertLessEqual(
                        prepared.context.total_input_tokens,
                        prepared.context.available_input_budget,
                    )
                    mgr.add_message(sess["id"], "assistant", f"Response for turn {turn}.")

                    if turn == 10:
                        gc.collect()
                        rss_after_warmup_mb = proc.memory_info().rss / (1024 * 1024)

                gc.collect()
                rss_end_mb = proc.memory_info().rss / (1024 * 1024)
                rss_drift_mb = rss_end_mb - rss_after_warmup_mb

                self.assertLess(rss_end_mb, 1500.0, f"Peak RSS too high: {rss_end_mb:.1f} MB")
                self.assertLess(rss_drift_mb, 50.0, f"RSS drift too high: {rss_drift_mb:.1f} MB")

            # Verify SQLite WAL checkpointed cleanly on DatabaseManager exit
            wal_path = Path(f"{db_path}-wal")
            self.assertFalse(wal_path.exists() and wal_path.stat().st_size > 0)
