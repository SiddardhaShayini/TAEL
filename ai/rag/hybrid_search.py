"""Hybrid Search Service (SQLite FTS5 BM25 + sqlite-vec Reciprocal Rank Fusion)."""

from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional

from database.db_manager import DatabaseManager

SearchScope = Literal["all", "documents", "chats", "memories"]


def format_citation(filename: str, page_number: Optional[int] = None, section_title: Optional[str] = None) -> str:
    """Format a compact human-readable citation tag."""
    parts = [filename]
    if page_number is not None:
        parts.append(f"p. {page_number}")
    if section_title:
        parts.append(section_title)
    return f"[{', '.join(parts)}]"


class SearchService:
    """Unified hybrid search across documents, chat history, and memories."""

    def __init__(self, db: DatabaseManager, *, embedder: Any = None, rrf_k: int = 60) -> None:
        self.db = db
        self.embedder = embedder
        self.rrf_k = rrf_k

    def search_documents(
        self,
        query: str,
        *,
        top_k: int = 4,
        document_id: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """Fuse sqlite-vec semantic hits with FTS5 keyword hits using Reciprocal Rank Fusion."""
        cleaned = query.strip()
        if not cleaned or top_k <= 0:
            return []

        candidate_k = max(top_k * 3, 12)
        vec_hits: List[Dict[str, Any]] = []
        if self.embedder is not None:
            try:
                q_vec = self.embedder.embed_batch([cleaned])[0]
                vec_hits = self.db.embeddings.search_top_k(
                    q_vec, k=candidate_k, document_id=document_id
                )
            except Exception:
                vec_hits = []

        fts_hits = self.db.search.search_chunks_fts(
            cleaned, limit=candidate_k, document_id=document_id
        )

        merged: Dict[str, Dict[str, Any]] = {}

        for rank, item in enumerate(vec_hits, start=1):
            cid = item["chunk_id"]
            entry = merged.setdefault(
                cid,
                {
                    "chunk_id": cid,
                    "document_id": item["document_id"],
                    "filename": item["filename"],
                    "chunk_index": item["chunk_index"],
                    "page_number": item.get("page_number"),
                    "section_title": item.get("section_title"),
                    "content": item["content"],
                    "distance": float(item.get("distance", 1.0)),
                    "rrf_score": 0.0,
                },
            )
            entry["rrf_score"] += 1.0 / (self.rrf_k + rank)

        for rank, item in enumerate(fts_hits, start=1):
            cid = item["chunk_id"]
            entry = merged.setdefault(
                cid,
                {
                    "chunk_id": cid,
                    "document_id": item["document_id"],
                    "filename": item["filename"],
                    "chunk_index": item["chunk_index"],
                    "page_number": item.get("page_number"),
                    "section_title": item.get("section_title"),
                    "content": item["content"],
                    "distance": 1.0,
                    "rrf_score": 0.0,
                },
            )
            entry["rrf_score"] += 1.0 / (self.rrf_k + rank)

        ranked = sorted(
            merged.values(),
            key=lambda x: (x["rrf_score"], -float(x["distance"])),
            reverse=True,
        )
        results = ranked[:top_k]
        for r in results:
            r["citation"] = format_citation(
                r["filename"], r.get("page_number"), r.get("section_title")
            )
        return results

    def search_all(
        self,
        query: str,
        *,
        scope: SearchScope = "all",
        limit: int = 12,
        user_id: str = "default",
        remember_chats: bool = True,
        remember_personal: bool = False,
        remember_long_term: bool = False,
    ) -> List[Dict[str, Any]]:
        """Global search across documents, chats, and memories respecting privacy switches."""
        cleaned = query.strip()
        if not cleaned or limit <= 0:
            return []

        results: List[Dict[str, Any]] = []
        per_bucket = max(4, limit // 2)

        if scope in ("all", "documents"):
            for hit in self.search_documents(cleaned, top_k=per_bucket):
                results.append(
                    {
                        "kind": "document",
                        "id": hit["chunk_id"],
                        "title": hit["citation"],
                        "snippet": hit["content"],
                        "session_id": None,
                        "document_id": hit["document_id"],
                        "score": hit["rrf_score"],
                    }
                )

        if scope in ("all", "chats") and remember_chats:
            for msg in self.db.search.search_messages_fts(cleaned, user_id=user_id, limit=per_bucket):
                results.append(
                    {
                        "kind": "chat",
                        "id": msg["message_id"],
                        "title": msg.get("session_title") or "Chat",
                        "snippet": msg["content"],
                        "session_id": msg["session_id"],
                        "document_id": None,
                        "score": 1.0 / (1.0 + abs(float(msg.get("bm25_score", 0.0)))),
                    }
                )

        if scope in ("all", "memories"):
            allowed_cats: List[str] = []
            if remember_personal:
                allowed_cats.append("personal")
            if remember_long_term:
                allowed_cats.extend(["long_term", "preference"])
            if allowed_cats:
                for mem in self.db.search.search_memories_fts(
                    cleaned, user_id=user_id, categories=allowed_cats, limit=per_bucket
                ):
                    results.append(
                        {
                            "kind": "memory",
                            "id": mem["memory_id"],
                            "title": f"Memory ({mem['category']})",
                            "snippet": mem["content"],
                            "session_id": None,
                            "document_id": None,
                            "score": 1.0 / (1.0 + abs(float(mem.get("bm25_score", 0.0)))),
                        }
                    )

        results.sort(key=lambda r: float(r["score"]), reverse=True)
        return results[:limit]
