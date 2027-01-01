"""Unit & integration tests for Phase 7: Local RAG Pipeline (pypdf, OCR, bge-small-en-v1.5, sqlite-vec)."""

from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

from PIL import Image
import psutil

from ai.embeddings import BgeSmallEmbedder, DEFAULT_EMBEDDING_MODEL_DIR
from ai.engine import AIEngine
from ai.hardware import HardwareMonitor
from ai.rag import (
    DocumentParseError,
    OcrUnavailableError,
    RagPausedError,
    RagPipeline,
    chunk_text,
    parse_document,
    parse_document_pages,
)
from config import load_config
from database import DatabaseManager

_HAS_BGE_ONNX = (
    (DEFAULT_EMBEDDING_MODEL_DIR / "onnx" / "model.onnx").is_file()
    and (DEFAULT_EMBEDDING_MODEL_DIR / "tokenizer.json").is_file()
)


def _write_minimal_pdf(path: Path, pages_text: list[str]) -> None:
    """Write a minimal valid PDF 1.4 file with pure Python stdlib (no PyMuPDF needed)."""
    objects: list[bytes] = []
    objects.append(b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n")

    kids_refs = " ".join(f"{3 + i * 2} 0 R" for i in range(len(pages_text)))
    objects.append(
        f"2 0 obj\n<< /Type /Pages /Kids [{kids_refs}] /Count {len(pages_text)} >>\nendobj\n".encode("latin-1")
    )

    font_obj_num = 3 + len(pages_text) * 2
    for i, text in enumerate(pages_text):
        page_num = 3 + i * 2
        content_num = page_num + 1
        escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        stream = f"BT /F1 12 Tf 72 720 Td ({escaped}) Tj ET".encode("latin-1", errors="replace")
        objects.append(
            (
                f"{page_num} 0 obj\n"
                f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
                f"/Resources << /Font << /F1 {font_obj_num} 0 R >> >> "
                f"/Contents {content_num} 0 R >>\nendobj\n"
            ).encode("latin-1")
        )
        objects.append(
            f"{content_num} 0 obj\n<< /Length {len(stream)} >>\nstream\n".encode("latin-1")
            + stream
            + b"\nendstream\nendobj\n"
        )

    objects.append(
        f"{font_obj_num} 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n".encode("latin-1")
    )

    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objects:
        offsets.append(len(out))
        out.extend(obj)

    xref_pos = len(out)
    out.extend(f"xref\n0 {len(offsets)}\n".encode("latin-1"))
    out.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("latin-1"))
    out.extend(
        f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("latin-1")
    )
    path.write_bytes(bytes(out))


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

            _write_minimal_pdf(
                pdf_path,
                [
                    "TAEL AI v5 uses SQLite and sqlite-vec for 384-dim vector search.",
                    "The Windows 11 baseline hardware is Intel Core i5 with 8 GB RAM.",
                ],
            )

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
            _write_minimal_pdf(scanned_pdf, [""])

            # Without Tesseract/pypdfium2, empty PDF degrades gracefully without crashing.
            with patch("ai.rag.parsers.resolve_tesseract_cmd", return_value=None):
                pages_empty, mime_empty = parse_document_pages(scanned_pdf)
                self.assertEqual(mime_empty, "application/pdf")
                self.assertEqual(pages_empty, [])

            # Corrupt PDF raises DocumentParseError clearly.
            corrupt_pdf = tmp_path / "corrupt.pdf"
            corrupt_pdf.write_bytes(b"not a real pdf")
            with self.assertRaises(DocumentParseError):
                parse_document_pages(corrupt_pdf)

            # Verify image OCR path deterministically even if optional pytesseract is absent on host.
            fake_tess = types.SimpleNamespace(
                pytesseract=types.SimpleNamespace(tesseract_cmd=""),
                image_to_string=lambda _img: "Scanned OCR text from document",
            )
            with (
                patch.dict(sys.modules, {"pytesseract": fake_tess}),
                patch("ai.rag.parsers.resolve_tesseract_cmd", return_value="C:/mock/tesseract.exe"),
            ):
                txt_img, mime_img = parse_document(img_path)
                self.assertEqual(mime_img, "image/png")
                self.assertIn("Scanned OCR text", txt_img)

                # Verify clear error if tesseract binary is absent when parsing image directly.
                with patch("ai.rag.parsers.resolve_tesseract_cmd", return_value=None):
                    with self.assertRaises(OcrUnavailableError):
                        parse_document(img_path)

    def test_multipage_pdf_preserves_page_numbers(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            pdf_path = Path(tmp) / "multipage.pdf"
            _write_minimal_pdf(
                pdf_path,
                [
                    "Page one content about TAEL local-first architecture.",
                    "Page two content about sqlite-vec hybrid retrieval.",
                ],
            )
            pages, mime = parse_document_pages(pdf_path)
            self.assertEqual(mime, "application/pdf")
            self.assertEqual([p[0] for p in pages], [1, 2])
            self.assertIn("local-first", pages[0][1])
            self.assertIn("sqlite-vec", pages[1][1])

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

            _write_minimal_pdf(
                pdf_path,
                [
                    f"Page {page_num}: TAEL AI v5 processes local PDFs in bounded batches to protect 8GB RAM laptops."
                    for page_num in range(1, 51)
                ],
            )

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
