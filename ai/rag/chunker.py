"""Overlap-aware text chunker for local RAG."""

from __future__ import annotations

from typing import List


def chunk_text(
    text: str,
    *,
    chunk_size_chars: int = 800,
    chunk_overlap_chars: int = 120,
) -> List[str]:
    """Split text into overlapping chunks, preferring paragraph/sentence boundaries."""
    cleaned = text.strip()
    if not cleaned:
        return []
    if chunk_size_chars <= 0:
        raise ValueError("chunk_size_chars must be positive")
    if chunk_overlap_chars < 0 or chunk_overlap_chars >= chunk_size_chars:
        raise ValueError("chunk_overlap_chars must be in [0, chunk_size_chars)")

    if len(cleaned) <= chunk_size_chars:
        return [cleaned]

    chunks: List[str] = []
    start = 0
    n = len(cleaned)
    min_break = max(chunk_size_chars // 2, 1)

    while start < n:
        end = min(start + chunk_size_chars, n)
        if end < n:
            window = cleaned[start:end]
            split_at = -1
            for sep in ("\n\n", "\n", ". ", " "):
                pos = window.rfind(sep)
                if pos >= min_break:
                    split_at = start + pos + len(sep)
                    break
            if split_at > start:
                end = split_at

        piece = cleaned[start:end].strip()
        if piece:
            chunks.append(piece)

        if end >= n:
            break
        next_start = max(end - chunk_overlap_chars, start + 1)
        start = next_start

    return chunks
