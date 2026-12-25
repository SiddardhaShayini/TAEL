"""Three-Tier Memory System & User Privacy Controls (TAEL_Vision_Plan.md §15 & Milestone 1)."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import re
from typing import Any, Dict, List, Optional, Sequence
import uuid

from ai.memory.extractor import ExtractedFact, extract_facts_deterministic
from database.db_manager import DatabaseManager

SETTING_REMEMBER_CHATS = "memory.remember_chats"
SETTING_REMEMBER_PERSONAL = "memory.remember_personal_info"
SETTING_REMEMBER_LONG_TERM = "memory.remember_long_term"


def _str_to_bool(value: Optional[str], default: bool) -> bool:
    if value is None:
        return default
    return value.strip().lower() in ("1", "true", "yes", "on")


def _tokenize(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) > 2}


def _jaccard_similarity(a: str, b: str) -> float:
    ta = _tokenize(a)
    tb = _tokenize(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


@dataclass
class MemorySettings:
    """Three independent user-controlled memory privacy switches."""

    remember_chats: bool = True
    remember_personal_info: bool = False
    remember_long_term: bool = False

    def to_dict(self) -> Dict[str, bool]:
        return asdict(self)


class ShortTermBuffer:
    """Tier 1: RAM-only working context buffer for active conversations."""

    def __init__(self, max_turns_per_session: int = 30) -> None:
        self._max_turns = max_turns_per_session
        self._sessions: Dict[str, List[Dict[str, str]]] = {}

    def append(self, session_id: str, role: str, content: str) -> None:
        turns = self._sessions.setdefault(session_id, [])
        turns.append({"role": role, "content": content})
        if len(turns) > self._max_turns:
            del turns[: len(turns) - self._max_turns]

    def get(self, session_id: str) -> List[Dict[str, str]]:
        return list(self._sessions.get(session_id, []))

    def clear_session(self, session_id: str) -> None:
        self._sessions.pop(session_id, None)

    def clear_all(self) -> None:
        self._sessions.clear()


class MemoryManager:
    """Coordinates Short-Term, Conversation, and Long-Term/Personal memories with strict switch gating."""

    def __init__(
        self,
        db: DatabaseManager,
        app_config: Optional[Dict[str, Any]] = None,
        *,
        user_id: str = "default",
        embedder: Any = None,
    ) -> None:
        self.db = db
        self.config = app_config or {}
        self.user_id = user_id
        self.embedder = embedder
        self.short_term = ShortTermBuffer()
        self._ephemeral_sessions: Dict[str, Dict[str, Any]] = {}

        self.db.users.ensure_default_user(user_id=self.user_id)
        self._ensure_default_settings()

    def _ensure_default_settings(self) -> None:
        mem_cfg = self.config.get("memory", {})
        defaults = {
            SETTING_REMEMBER_CHATS: str(bool(mem_cfg.get("remember_chats", True))).lower(),
            SETTING_REMEMBER_PERSONAL: str(bool(mem_cfg.get("remember_personal_info", False))).lower(),
            SETTING_REMEMBER_LONG_TERM: str(bool(mem_cfg.get("remember_long_term", False))).lower(),
        }
        for key, val in defaults.items():
            if self.db.settings.get(key) is None:
                self.db.settings.set(key, val)

    def get_settings(self) -> MemorySettings:
        mem_cfg = self.config.get("memory", {})
        return MemorySettings(
            remember_chats=_str_to_bool(
                self.db.settings.get_value(SETTING_REMEMBER_CHATS),
                bool(mem_cfg.get("remember_chats", True)),
            ),
            remember_personal_info=_str_to_bool(
                self.db.settings.get_value(SETTING_REMEMBER_PERSONAL),
                bool(mem_cfg.get("remember_personal_info", False)),
            ),
            remember_long_term=_str_to_bool(
                self.db.settings.get_value(SETTING_REMEMBER_LONG_TERM),
                bool(mem_cfg.get("remember_long_term", False)),
            ),
        )

    def update_settings(
        self,
        *,
        remember_chats: Optional[bool] = None,
        remember_personal_info: Optional[bool] = None,
        remember_long_term: Optional[bool] = None,
    ) -> MemorySettings:
        if remember_chats is not None:
            self.db.settings.set(SETTING_REMEMBER_CHATS, str(bool(remember_chats)).lower())
        if remember_personal_info is not None:
            self.db.settings.set(SETTING_REMEMBER_PERSONAL, str(bool(remember_personal_info)).lower())
        if remember_long_term is not None:
            self.db.settings.set(SETTING_REMEMBER_LONG_TERM, str(bool(remember_long_term)).lower())
        return self.get_settings()

    # ------------------------------------------------------------------
    # Tier 2: Conversation Memory (gated by Remember Chats)
    # ------------------------------------------------------------------

    def create_session(
        self,
        title: str = "New Chat",
        *,
        model_id: Optional[str] = None,
        session_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        settings = self.get_settings()
        if not settings.remember_chats:
            sid = session_id or str(uuid.uuid4())
            session = {
                "id": sid,
                "user_id": self.user_id,
                "title": title,
                "model_id": model_id,
                "ephemeral": True,
            }
            self._ephemeral_sessions[sid] = session
            return dict(session)

        row = self.db.sessions.create(
            self.user_id, title, model_id=model_id, session_id=session_id
        )
        row["ephemeral"] = False
        return row

    def add_message(
        self,
        session_id: str,
        role: str,
        content: str,
        *,
        enhanced_prompt: Optional[str] = None,
        token_count: int = 0,
    ) -> Dict[str, Any]:
        # Always keep short-term RAM working buffer updated for the active session.
        self.short_term.append(session_id, role, content)

        settings = self.get_settings()
        is_ephemeral = session_id in self._ephemeral_sessions
        if not settings.remember_chats or is_ephemeral:
            return {
                "id": str(uuid.uuid4()),
                "session_id": session_id,
                "role": role,
                "content": content,
                "enhanced_prompt": enhanced_prompt,
                "token_count": token_count,
                "ephemeral": True,
            }

        row = self.db.messages.create(
            session_id,
            role,
            content,
            enhanced_prompt=enhanced_prompt,
            token_count=token_count,
        )
        row["ephemeral"] = False
        return row

    def get_conversation_history(self, session_id: str, limit: int = 50) -> List[Dict[str, str]]:
        ram_turns = self.short_term.get(session_id)
        if ram_turns:
            return ram_turns[-limit:]

        settings = self.get_settings()
        if not settings.remember_chats or session_id in self._ephemeral_sessions:
            return []

        rows = self.db.messages.list_by_session(session_id, limit=limit)
        return [{"role": r["role"], "content": r["content"]} for r in rows]

    def list_sessions(self, limit: int = 100) -> List[Dict[str, Any]]:
        """List active sessions; hides persisted DB chats when Remember Chats is OFF."""
        settings = self.get_settings()
        if not settings.remember_chats:
            return [dict(s) for s in self._ephemeral_sessions.values()]
        return self.db.sessions.list_by_user(self.user_id, limit=limit)

    def delete_session(self, session_id: str) -> bool:
        """Delete a session from RAM buffers, ephemeral store, and SQLite."""
        self.short_term.clear_session(session_id)
        ephemeral_removed = self._ephemeral_sessions.pop(session_id, None) is not None
        db_removed = self.db.sessions.delete(session_id)
        return ephemeral_removed or db_removed

    def rename_session(self, session_id: str, title: str) -> Optional[Dict[str, Any]]:
        """Rename an active ephemeral or persisted chat session."""
        cleaned = " ".join(title.strip().split())[:120]
        if not cleaned:
            return None
        if session_id in self._ephemeral_sessions:
            self._ephemeral_sessions[session_id]["title"] = cleaned
            return dict(self._ephemeral_sessions[session_id])
        return self.db.sessions.update(session_id, title=cleaned)

    def export_session(self, session_id: str, fmt: str = "markdown") -> str:
        """Export a session's messages as Markdown or JSON."""
        import json as _json

        title = "TAEL Chat"
        if session_id in self._ephemeral_sessions:
            title = str(self._ephemeral_sessions[session_id].get("title", title))
        else:
            row = self.db.sessions.get(session_id)
            if row:
                title = str(row.get("title", title))

        messages = self.get_conversation_history(session_id, limit=500)
        if fmt.lower() == "json":
            return _json.dumps(
                {"session_id": session_id, "title": title, "messages": messages},
                indent=2,
                ensure_ascii=False,
            )

        lines = [f"# {title}", ""]
        for m in messages:
            role_label = m.get("role", "user").capitalize()
            lines.append(f"## {role_label}")
            lines.append("")
            lines.append(m.get("content", ""))
            lines.append("")
        return "\n".join(lines).strip() + "\n"

    # ------------------------------------------------------------------
    # Tier 3: Personal & Long-Term Memory (strictly gated)
    # ------------------------------------------------------------------

    def is_category_allowed(self, category: str) -> bool:
        settings = self.get_settings()
        if category == "personal":
            return settings.remember_personal_info
        if category in ("long_term", "preference"):
            return settings.remember_long_term
        return False

    def _index_memory_vector(self, memory_id: str, content: str) -> None:
        """Embed and upsert a memory vector if an embedder is configured and ready."""
        if self.embedder is None:
            return
        try:
            vec = self.embedder.embed_texts([content])[0]
            self.db.memory_embeddings.upsert(memory_id, vec)
        except Exception:
            # Never fail memory persistence if embedding weights are unavailable.
            pass

    def save_memory(
        self,
        category: str,
        content: str,
        *,
        source_session_id: Optional[str] = None,
        source_type: str = "auto_pattern",
        confidence: float = 1.0,
    ) -> Optional[Dict[str, Any]]:
        """Persist a memory ONLY if its corresponding privacy switch is ON."""
        cleaned = " ".join(content.strip().split())
        if not cleaned:
            return None
        if not self.is_category_allowed(category):
            return None

        existing = self.db.memories.list_by_user(self.user_id, category=category)
        lowered = cleaned.lower()

        # 1. Exact duplicate check
        for item in existing:
            if item["content"].strip().lower() == lowered:
                return item

        # 2. Near-duplicate check (containment or high Jaccard overlap -> update if richer)
        for item in existing:
            item_lower = item["content"].strip().lower()
            is_contained = (
                len(min(item_lower, lowered, key=len)) >= 12
                and (item_lower in lowered or lowered in item_lower)
            )
            if is_contained or _jaccard_similarity(item["content"], cleaned) >= 0.82:
                if len(cleaned) > len(item["content"].strip()):
                    updated = self.db.memories.update(item["id"], cleaned, category=category)
                    if updated is not None:
                        self._index_memory_vector(updated["id"], cleaned)
                    return updated
                return item

        created = self.db.memories.create(
            self.user_id,
            category,
            cleaned,
            source_session_id=source_session_id,
            source_type=source_type,
            confidence=confidence,
        )
        self._index_memory_vector(created["id"], cleaned)
        return created

    def extract_and_store_from_message(
        self,
        user_message: str,
        *,
        session_id: Optional[str] = None,
        extra_facts: Sequence[ExtractedFact] = (),
    ) -> List[Dict[str, Any]]:
        """Extract candidate personal/long-term facts and store only if switches are ON."""
        text = " ".join(user_message.strip().split())
        if not text and not extra_facts:
            return []

        candidates: List[ExtractedFact] = list(extract_facts_deterministic(text))
        candidates.extend(extra_facts)

        stored: List[Dict[str, Any]] = []
        seen_ids: set[str] = set()
        for fact in candidates:
            if not self.is_category_allowed(fact.category):
                continue
            saved = self.save_memory(
                fact.category,
                fact.content,
                source_session_id=session_id,
                source_type=fact.source_type,
                confidence=fact.confidence,
            )
            if saved is not None and saved["id"] not in seen_ids:
                seen_ids.add(saved["id"])
                stored.append(saved)

        return stored

    def retrieve_relevant_memories(self, query: str, *, max_items: int = 6) -> List[str]:
        """Retrieve bounded memories for ContextBuilder using hybrid vector + keyword + recency."""
        settings = self.get_settings()
        allowed_categories: List[str] = []
        candidates: List[Dict[str, Any]] = []
        if settings.remember_personal_info:
            allowed_categories.append("personal")
            candidates.extend(self.db.memories.list_by_user(self.user_id, category="personal"))
        if settings.remember_long_term:
            allowed_categories.extend(["long_term", "preference"])
            candidates.extend(self.db.memories.list_by_user(self.user_id, category="long_term"))
            candidates.extend(self.db.memories.list_by_user(self.user_id, category="preference"))

        if not candidates:
            return []

        vector_scores: Dict[str, float] = {}
        if self.embedder is not None and query.strip():
            try:
                q_vec = self.embedder.embed_texts([query.strip()])[0]
                vec_hits = self.db.memory_embeddings.search_top_k(
                    q_vec,
                    user_id=self.user_id,
                    categories=allowed_categories,
                    k=max(max_items * 2, 12),
                )
                for hit in vec_hits:
                    # Convert L2/cosine distance to bounded similarity score in (0, 1]
                    vector_scores[hit["memory_id"]] = 1.0 / (1.0 + max(0.0, float(hit["distance"])))
            except Exception:
                pass

        query_words = _tokenize(query)

        def _score(item: Dict[str, Any]) -> tuple[float, str]:
            words = _tokenize(item["content"])
            overlap = len(query_words & words)
            vec_sim = vector_scores.get(item["id"], 0.0)
            combined = (vec_sim * 3.0) + float(overlap)
            return (combined, str(item.get("updated_at", "")))

        ranked = sorted(candidates, key=_score, reverse=True)
        return [item["content"] for item in ranked[:max_items]]

    # ------------------------------------------------------------------
    # User Control CRUD (always available to view, edit, or delete)
    # ------------------------------------------------------------------

    def list_memories(self, category: Optional[str] = None) -> List[Dict[str, Any]]:
        return self.db.memories.list_by_user(self.user_id, category=category)

    def update_memory(
        self, memory_id: str, content: str, category: Optional[str] = None
    ) -> Optional[Dict[str, Any]]:
        cleaned = " ".join(content.strip().split())
        updated = self.db.memories.update(memory_id, cleaned, category=category)
        if updated is not None:
            self._index_memory_vector(updated["id"], cleaned)
        return updated

    def delete_memory(self, memory_id: str) -> bool:
        return self.db.memories.delete(memory_id)

    def close_session_cleanup(self) -> None:
        """Discard all RAM-only working buffers and ephemeral sessions on exit."""
        self.short_term.clear_all()
        self._ephemeral_sessions.clear()
