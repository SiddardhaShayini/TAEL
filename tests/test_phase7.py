"""Unit & integration tests for Phase 7: Local RAG Pipeline (PyMuPDF, OCR, bge-small-en-v1.5, sqlite-vec)."""

from __future__ import annotations

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import pymupdf
from PIL import Image
import psutil

from ai.embeddings import BgeSmallEmbedder, DEFAULT_EMBEDDING_MODEL_DIR
from ai.engine import AIEngine
from ai.hardware import HardwareMonitor
from ai.rag import OcrUnavailableError, RagPausedError, RagPipeline, chunk_text, parse_document
from config import load_config
from database import DatabaseManager

_HAS_BGE_ONNX = (
    (DEFAULT_EMBEDDING_MODEL_DIR / "onnx" / "model.onnx").is_file()
    and (DEFAULT_EMBEDDING_MODEL_DIR / "tokenizer.json").is_file()
)


class TestPhase7RagPipeline(unittest.TestCase):
    def test_chunker_overlap_and_boundaries(self) -> None:
        text = ("Sentence one about local AI. " * 25).strip()
        chunks = chunk_text(text, chunk_size_chars=200, chunk_overlap_chars=40)
        self.assertGreater(len(chunks), 2)
        for ch in chunks:
            self.assertLessEqual(len(ch), 210)

    @unittest.skipUnless(_HAS_BGE_ONNX, "BAAI/bge-small-en-v1.5 ONNX weights not present")
    def test_embedder_on_demand_load_and_unload(self) -> None:
        embedder = BgeSmallEmbedder(threads=2)
        self.assertFalse(embedder.is_loaded)
        vecs = embedder.embed_texts(["TAEL AI runs offline on 8GB RAM laptops."], batch_size=8)
        self.assertTrue(embedder.is_loaded)
        self.assertEqual(len(vecs), 1)
        self.assertEqual(len(vecs[0]), 384)
        embedder.unload()
        self.assertFalse(embedder.is_loaded)

    @unittest.skipUnless(_HAS_BGE_ONNX, "BAAI/bge-small-en-v1.5 ONNX weights not present")
    def test_pdf_ingestion_retrieval_and_ai_engine_context(self) -> None:
        cfg = load_config(user_path=None)
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            pdf_path = tmp_path / "tael_notes.pdf"

            with pymupdf.open() as doc:
                p1 = doc.new_page()
                p1.insert_text((72, 72), "TAEL AI v5 uses SQLite and sqlite-vec for 384-dim vector search.")
                p2 = doc.new_page()
                p2.insert_text((72, 72), "The Windows 11 baseline hardware is Intel Core i5 with 8 GB RAM.")
                doc.save(str(pdf_path))

            with DatabaseManager(tmp_path / "tael.db") as db:
                rag = RagPipeline(db, cfg)
                try:
                    res = rag.ingest_file(pdf_path)
                    self.assertEqual(res.status, "indexed")
                    self.assertGreaterEqual(res.chunk_count, 1)

                    hits = rag.retrieve("What vector database does TAEL use?", top_k=2)
                    self.assertGreater(len(hits), 0)
                    self.assertIn("sqlite-vec", hits[0]["content"])

                    # Focused document_id retrieval returns only chunks from that document
                    other_md = tmp_path / "other.md"
                    other_md.write_text("Completely unrelated notes about cooking.", encoding="utf-8")
                    res2 = rag.ingest_file(other_md)
                    focused_hits = rag.retrieve("summarize it", top_k=2, document_id=res2.document_id)
                    self.assertEqual(len(focused_hits), 1)
                    self.assertIn("cooking", focused_hits[0]["content"])

                    engine = AIEngine(cfg)
                    prepared = engine.prepare_prompt(
                        "What vector database does TAEL use?",
                        rag_pipeline=rag,
                        use_rag=True,
                    )
                    self.assertEqual(prepared.parameters.task_type, "rag_factual")
                    self.assertIn("Retrieved local document context:", prepared.context.messages[0]["content"])
                    self.assertIn("sqlite-vec", prepared.context.messages[0]["content"])
                finally:
                    rag.unload_embedder()

    def test_ocr_fallback_for_scanned_pdf_and_image(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            img_path = tmp_path / "scan.png"
            Image.new("RGB", (200, 60), color="white").save(img_path)

            scanned_pdf = tmp_path / "scanned.pdf"
            with pymupdf.open() as doc:
                page = doc.new_page()
                page.insert_image(pymupdf.Rect(20, 20, 220, 80), filename=str(img_path))
                doc.save(str(scanned_pdf))

            # Verify OCR fallback path deterministically via mocked pytesseract + binary resolution
            with (
                patch("ai.rag.parsers.resolve_tesseract_cmd", return_value="C:/mock/tesseract.exe"),
                patch("pytesseract.image_to_string", return_value="Scanned OCR text from document"),
            ):
                txt_pdf, mime_pdf = parse_document(scanned_pdf)
                self.assertEqual(mime_pdf, "application/pdf")
                self.assertIn("Scanned OCR text", txt_pdf)

                txt_img, mime_img = parse_document(img_path)
                self.assertEqual(mime_img, "image/png")
                self.assertIn("Scanned OCR text", txt_img)

            # Verify clear error if tesseract binary is absent
            with patch("ai.rag.parsers.resolve_tesseract_cmd", return_value=None):
                with self.assertRaises(OcrUnavailableError):
                    parse_document(img_path)

    def test_ram_gate_pauses_rag_on_critical_pressure(self) -> None:
        cfg = load_config(user_path=None)
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            md_path = tmp_path / "notes.md"
            md_path.write_text("# Notes\nLocal RAG test.", encoding="utf-8")

            critical_monitor = HardwareMonitor(
                cfg,
                sampler=lambda: (8192.0, 900.0, 3200.0, 40.0),
            )
            with DatabaseManager(tmp_path / "tael.db") as db:
                rag = RagPipeline(db, cfg, hardware_monitor=critical_monitor)
                with self.assertRaises(RagPausedError):
                    rag.ingest_file(md_path)

    @unittest.skipUnless(_HAS_BGE_ONNX, "BAAI/bge-small-en-v1.5 ONNX weights not present")
    def test_fifty_page_pdf_batch_indexing_ram_safety(self) -> None:
        cfg = load_config(user_path=None)
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            pdf_path = tmp_path / "fifty_pages.pdf"

            with pymupdf.open() as doc:
                for page_num in range(1, 51):
                    page = doc.new_page()
                    page.insert_text(
                        (72, 72),
                        f"Page {page_num}: TAEL AI v5 processes local PDFs in bounded batches to protect 8GB RAM laptops.",
                    )
                doc.save(str(pdf_path))

            with DatabaseManager(tmp_path / "tael.db") as db:
                rag = RagPipeline(db, cfg)
                try:
                    res = rag.ingest_file(pdf_path)
                    self.assertEqual(res.status, "indexed")
                    self.assertGreaterEqual(res.chunk_count, 5)
                    rss_mb = psutil.Process().memory_info().rss / (1024 * 1024)
                    self.assertLess(rss_mb, 1500.0, f"RAG process RSS too high: {rss_mb:.1f} MB")
                finally:
                    rag.unload_embedder()


if __name__ == "__main__":
    unittest.main()
