"""Core SQLite + sqlite-vec database exports."""

from __future__ import annotations

import tael_core  # noqa: F401

from database import DatabaseManager, EMBEDDING_DIM, serialize_f32_vector

__all__ = [
    "DatabaseManager",
    "EMBEDDING_DIM",
    "serialize_f32_vector",
]
