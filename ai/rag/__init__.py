"""Local RAG pipeline (Document Parsers, Chunker, Hybrid Search, and Retrieval)."""

from ai.rag.chunker import chunk_text
from ai.rag.hybrid_search import SearchScope, SearchService, format_citation
from ai.rag.parsers import (
    DocumentParseError,
    OcrUnavailableError,
    parse_document,
    parse_document_pages,
    resolve_tesseract_cmd,
)
from ai.rag.pipeline import IngestResult, RagPausedError, RagPipeline

__all__ = [
    "DocumentParseError",
    "IngestResult",
    "OcrUnavailableError",
    "RagPausedError",
    "RagPipeline",
    "SearchScope",
    "SearchService",
    "chunk_text",
    "format_citation",
    "parse_document",
    "parse_document_pages",
    "resolve_tesseract_cmd",
]
