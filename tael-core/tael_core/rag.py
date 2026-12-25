"""Core local RAG, embeddings, chunking, and document parser exports."""

from __future__ import annotations

import tael_core  # noqa: F401

from ai.embeddings import BgeSmallEmbedder, DEFAULT_EMBEDDING_MODEL_DIR
from ai.rag import IngestResult, RagPausedError, RagPipeline, chunk_text, parse_document

__all__ = [
    "BgeSmallEmbedder",
    "DEFAULT_EMBEDDING_MODEL_DIR",
    "IngestResult",
    "RagPausedError",
    "RagPipeline",
    "chunk_text",
    "parse_document",
]
