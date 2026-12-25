"""Unit & integration tests for Milestone 4: Hybrid Search (FTS5 + sqlite-vec), Citations & Dedup."""

from __future__ import annotations

from pathlib import Path
import tempfile
import unittest
import zipfile

from ai.rag import RagPipeline, SearchService, parse_document
from config import load_config
from database import DatabaseManager


class _ZeroEmbedder:
    """Stub embedder returning deterministic vectors without loading ONNX weights."""

    def embed_batch(self, texts: list[str]) -> list[list[float]]:
        return [[0.01] * 384 for _ in texts]

    def unload(self) -> None:
        pass


class TestMilestone4HybridSearch(unittest.TestCase):
    def test_docx_parser_and_sha256_deduplication(self) -> None:
        cfg = load_config(user_path=None)
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            docx_path = tmp_path / "design_spec.docx"
            xml = (
                '<?xml version="1.0" encoding="UTF-8"?>'
                '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                "<w:body><w:p><w:r><w:t>TAEL_ERR_404_SPEC: Hybrid RRF search works offline.</w:t></w:r></w:p></w:body>"
                "</w:document>"
            )
            with zipfile.ZipFile(docx_path, "w") as zf:
                zf.writestr("word/document.xml", xml)

            text, mime = parse_document(docx_path)
            self.assertIn("TAEL_ERR_404_SPEC", text)
            self.assertIn("wordprocessingml", mime)

            with DatabaseManager(tmp_path / "tael.db") as db:
                self.assertGreaterEqual(db.schema_version, 3)
                rag = RagPipeline(db, cfg, embedder=_ZeroEmbedder())  # type: ignore[arg-type]
                res1 = rag.ingest_file(docx_path)
                self.assertFalse(res1.deduplicated)
                self.assertEqual(res1.chunk_count, 1)

                res2 = rag.ingest_file(docx_path)
                self.assertTrue(res2.deduplicated)
                self.assertEqual(res2.document_id, res1.document_id)
                self.assertEqual(len(db.documents.list_all()), 1)

    def test_hybrid_rrf_citations_and_global_search_privacy(self) -> None:
        cfg = load_config(user_path=None)
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            doc_file = tmp_path / "architecture.md"
            doc_file.write_text(
                "Error code TAEL_ERR_IPC_TIMEOUT indicates the Python worker stalled.",
                encoding="utf-8",
            )

            with DatabaseManager(tmp_path / "tael.db") as db:
                db.users.ensure_default_user()
                rag = RagPipeline(db, cfg, embedder=_ZeroEmbedder())  # type: ignore[arg-type]
                rag.ingest_file(doc_file)

                # Exact-match identifier found via FTS5 + RRF even with constant stub vectors
                hits = rag.retrieve("What does TAEL_ERR_IPC_TIMEOUT: mean?")
                self.assertTrue(len(hits) >= 1)
                self.assertIn("[architecture.md]", hits[0]["citation"])

                # Seed a chat message and a personal memory
                sess = db.sessions.create("default", "Debugging IPC")
                db.messages.create(sess["id"], "user", "Check TAEL_ERR_IPC_TIMEOUT handling")
                db.memories.create("default", "personal", "My name is Siddardha in Hyderabad")

                svc = SearchService(db, embedder=_ZeroEmbedder())
                # With chats ON, personal OFF -> personal memory must NOT appear
                res_no_personal = svc.search_all(
                    "TAEL_ERR_IPC_TIMEOUT Siddardha",
                    remember_chats=True,
                    remember_personal=False,
                    remember_long_term=False,
                )
                kinds = {r["kind"] for r in res_no_personal}
                self.assertIn("document", kinds)
                self.assertIn("chat", kinds)
                self.assertNotIn("memory", kinds)

                # With personal ON -> memory appears
                res_with_personal = svc.search_all(
                    "Siddardha",
                    scope="memories",
                    remember_personal=True,
                )
                self.assertEqual(len(res_with_personal), 1)
                self.assertEqual(res_with_personal[0]["kind"], "memory")
