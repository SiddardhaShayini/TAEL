"""End-to-end 100% local RAG pipeline (Parse -> Chunk -> Embed -> Hybrid RRF -> Retrieve)."""

from __future__ import annotations

from dataclasses import dataclass
import gc
import hashlib
from pathlib import Path
from typing import Any, Dict, List, Optional

from ai.embeddings import BgeSmallEmbedder, DEFAULT_EMBEDDING_MODEL_DIR
from ai.hardware import HardwareMonitor
from ai.inference.context_builder import estimate_tokens
from ai.rag.chunker import chunk_text
from ai.rag.hybrid_search import SearchService
from ai.rag.parsers import parse_document_pages
from database.db_manager import DatabaseManager


class RagPausedError(RuntimeError):
    """Raised when background RAG indexing pauses due to Critical/Emergency RAM pressure."""


@dataclass
class IngestResult:
    """Summary of an ingested document."""

    document_id: str
    filename: str
    chunk_count: int
    status: str
    deduplicated: bool = False


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(65536), b""):
            h.update(block)
    return h.hexdigest()


class RagPipeline:
    """Coordinates local document parsing, batched embedding, and hybrid FTS5+vec retrieval."""

    def __init__(
        self,
        db: DatabaseManager,
        app_config: Optional[Dict[str, Any]] = None,
        *,
        embedder: Optional[BgeSmallEmbedder] = None,
        hardware_monitor: Optional[HardwareMonitor] = None,
    ) -> None:
        self.db = db
        self.config = app_config or {}
        self.hardware_monitor = hardware_monitor

        rag_cfg = self.config.get("rag", {})
        paths_cfg = self.config.get("paths", {})

        self.chunk_size_chars = int(rag_cfg.get("chunk_size_chars", 800))
        self.chunk_overlap_chars = int(rag_cfg.get("chunk_overlap_chars", 120))
        self.batch_size = int(rag_cfg.get("embedding_batch_size", 8))
        self.top_k = int(rag_cfg.get("top_k", 4))
        self.tesseract_path = str(paths_cfg.get("tesseract_path", ""))

        if embedder is not None:
            self.embedder = embedder
        else:
            model_base = Path(paths_cfg.get("embeddings_model_dir", "ai/embeddings/models"))
            candidate = model_base / "bge-small-en-v1.5"
            self.embedder = BgeSmallEmbedder(
                candidate if candidate.is_dir() else DEFAULT_EMBEDDING_MODEL_DIR
            )

        self.search_service = SearchService(self.db, embedder=self.embedder)

    def _check_ram_gate(self) -> None:
        if self.hardware_monitor is not None:
            policy = self.hardware_monitor.current_policy()
            if policy.unload_embeddings:
                self.embedder.unload()
            if policy.pause_rag_indexing:
                raise RagPausedError(
                    policy.warning_message
                    or "RAG indexing paused due to Critical/Emergency RAM pressure."
                )

    def ingest_file(self, file_path: Path | str) -> IngestResult:
        """Parse, chunk with page metadata, embed in small batches, and deduplicate by SHA-256."""
        path = Path(file_path)
        self._check_ram_gate()

        file_hash = _sha256_file(path) if path.is_file() else ""
        existing = self.db.documents.find_by_hash(file_hash)
        if existing is not None:
            existing_chunks = self.db.documents.list_chunks(existing["id"])
            return IngestResult(
                document_id=existing["id"],
                filename=existing["filename"],
                chunk_count=len(existing_chunks),
                status="indexed",
                deduplicated=True,
            )

        pages, mime_type = parse_document_pages(path, tesseract_path=self.tesseract_path)
        doc_row = self.db.documents.create(
            filename=path.name,
            file_path=str(path),
            mime_type=mime_type,
            file_size_bytes=path.stat().st_size,
            status="pending",
            file_hash=file_hash,
        )
        doc_id = doc_row["id"]

        try:
            chunk_rows: List[Dict[str, Any]] = []
            chunk_idx = 0
            for page_number, page_text in pages:
                chunks = chunk_text(
                    page_text,
                    chunk_size_chars=self.chunk_size_chars,
                    chunk_overlap_chars=self.chunk_overlap_chars,
                )
                for content in chunks:
                    row = self.db.documents.add_chunk(
                        doc_id,
                        chunk_idx,
                        content,
                        token_count=estimate_tokens(content),
                        page_number=page_number,
                    )
                    chunk_rows.append(row)
                    chunk_idx += 1

            # Embed in small bounded batches so RAM stays flat even on 50+ page PDFs.
            for start in range(0, len(chunk_rows), self.batch_size):
                self._check_ram_gate()
                batch_rows = chunk_rows[start : start + self.batch_size]
                vectors = self.embedder.embed_batch([r["content"] for r in batch_rows])
                for row, vec in zip(batch_rows, vectors):
                    self.db.embeddings.upsert(row["id"], vec)
                gc.collect()

            self.db.documents.update_status(doc_id, "indexed")
            return IngestResult(
                document_id=doc_id,
                filename=path.name,
                chunk_count=len(chunk_rows),
                status="indexed",
                deduplicated=False,
            )
        except Exception:
            self.db.documents.update_status(doc_id, "failed")
            raise

    def retrieve(
        self,
        query: str,
        *,
        top_k: Optional[int] = None,
        document_id: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """Run hybrid FTS5 + sqlite-vec RRF search and return top-K matching document chunks."""
        k = top_k if top_k is not None else self.top_k
        return self.search_service.search_documents(query, top_k=k, document_id=document_id)

    def search(
        self,
        query: str,
        *,
        top_k: Optional[int] = None,
        document_id: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """Alias for ``retrieve()`` for Agent tool and caller compatibility."""
        return self.retrieve(query, top_k=top_k, document_id=document_id)

    def retrieve_texts(
        self,
        query: str,
        *,
        top_k: Optional[int] = None,
        document_id: Optional[str] = None,
    ) -> List[str]:
        """Return formatted chunk strings with citations ready for ContextBuilder."""
        hits = self.retrieve(query, top_k=top_k, document_id=document_id)
        return [f"{h.get('citation', '(' + h['filename'] + ')')} {h['content']}" for h in hits]

    def unload_embedder(self) -> None:
        self.embedder.unload()
