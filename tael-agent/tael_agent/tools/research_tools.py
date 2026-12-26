"""Local Hybrid RAG Research workflow tool for TAEL Agent v6.1."""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional

from tael_core.rag import RagPipeline


def tool_rag_research(
    args: Dict[str, Any],
    *,
    rag_pipeline: RagPipeline,
    on_rag_refs: Optional[Callable[[List[Dict[str, Any]]], None]] = None,
) -> Dict[str, Any]:
    """Query local indexed documents via Hybrid RAG and return cited excerpts."""
    query = str(args.get("query") or "").strip()
    if not query:
        raise ValueError("'query' is required for rag_research.")

    top_k = max(1, min(10, int(args.get("top_k") or 4)))
    document_id = args.get("document_id")

    hits = rag_pipeline.search(
        query,
        top_k=top_k,
        document_id=str(document_id) if document_id else None,
    )

    citations: List[Dict[str, Any]] = []
    for h in hits:
        citations.append(
            {
                "document_id": getattr(h, "document_id", None),
                "filename": getattr(h, "filename", "unknown"),
                "page_number": getattr(h, "page_number", None),
                "score": round(float(getattr(h, "score", 0.0)), 4),
                "excerpt": str(getattr(h, "content", ""))[:500],
            }
        )

    if on_rag_refs is not None and citations:
        on_rag_refs(citations)

    return {
        "query": query,
        "count": len(citations),
        "citations": citations,
    }
