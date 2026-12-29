"""Regression tests for TAEL v6.1.1 stability, security, and lifecycle fixes."""

from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parents[1]
for sub in ("tael-core", "tael-agent"):
    p = REPO_ROOT / sub
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from ai.rag.pipeline import RagPipeline
from ai.security.path_guard import PathGuard, UnsafePathError
from ai.security.permission_gate import PermissionDeniedError, PermissionGate
from config import load_config
from database import DatabaseManager
from tael_agent.tools.research_tools import tool_rag_research
from tael_core.updater import check_for_updates, parse_update_manifest


class _StubEmbedder:
    def embed_batch(self, texts: list[str]) -> list[list[float]]:
        out: list[list[float]] = []
        for t in texts:
            vec = [0.0] * 384
            for tok in t.lower().split():
                vec[hash(tok) % 384] += 1.0
            norm = sum(v * v for v in vec) ** 0.5 or 1.0
            out.append([v / norm for v in vec])
        return out

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return self.embed_batch(texts)

    def unload(self) -> None:
        pass


class TestV611StabilityFixes(unittest.TestCase):
    def test_rag_search_alias_and_agent_research_tool(self) -> None:
        cfg = load_config(user_path=None)
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            doc = tmp_path / "resume.txt"
            doc.write_text("Experience with Rust, Python, and local LLM inference.", encoding="utf-8")
            with DatabaseManager(tmp_path / "tael.db") as db:
                rag = RagPipeline(db, cfg, embedder=_StubEmbedder())  # type: ignore[arg-type]
                rag.ingest_file(doc)
                hits = rag.search("Rust Python", top_k=2)
                self.assertGreaterEqual(len(hits), 1)
                self.assertEqual(hits[0]["filename"], "resume.txt")

                res = tool_rag_research({"query": "Rust Python", "top_k": 2}, rag_pipeline=rag)  # type: ignore[arg-type]
                self.assertGreaterEqual(res["count"], 1)
                self.assertEqual(res["citations"][0]["filename"], "resume.txt")
                self.assertIn("Rust", res["citations"][0]["excerpt"])

    def test_migration_creates_backup_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "tael.db"
            # Create an existing file so migration creates a .bak on first apply
            db_path.write_bytes(b"")
            with DatabaseManager(db_path) as db:
                self.assertGreaterEqual(db.schema_version, 5)
            self.assertTrue(db_path.with_suffix(".db.bak").is_file())

    def test_permission_gate_denies_unprompted_medium_and_high(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with DatabaseManager(Path(tmp) / "tael.db") as db:
                gate = PermissionGate(db)
                self.assertTrue(gate.check("document_ingest"))
                self.assertFalse(gate.check("settings_reset"))
                with self.assertRaises(PermissionDeniedError):
                    gate.require("settings_reset")
                self.assertTrue(
                    gate.check("settings_reset", prompt_callback=lambda *_: "allow_once")
                )

    def test_path_guard_rejects_symlinks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "ws"
            outside = Path(tmp) / "outside"
            root.mkdir()
            outside.mkdir()
            secret = outside / "secret.txt"
            secret.write_text("secret", encoding="utf-8")
            link = root / "escape.txt"
            try:
                os.symlink(secret, link)
            except OSError:
                self.skipTest("Symlink creation requires elevated privileges on this Windows host.")

            guard = PathGuard([root])
            with self.assertRaises(UnsafePathError):
                guard.resolve_in_workspace("escape.txt", must_exist=True)

    def test_updater_requires_https(self) -> None:
        res = check_for_updates(
            "6.1.0",
            offline_only=False,
            manifest_url="http://example.com/latest.json",
        )
        self.assertEqual(res["status"], "error")
        self.assertIn("HTTPS", res["message"])

        bad_manifest = json.dumps(
            {
                "version": "6.1.1",
                "download_url": "http://example.com/tael.exe",
                "sha256": "a" * 64,
            }
        )
        with self.assertRaises(ValueError):
            parse_update_manifest(bad_manifest)


if __name__ == "__main__":
    unittest.main()
