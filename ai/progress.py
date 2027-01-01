"""Canonical plain-language progress narration mapper for TAEL v6.2.

Translates internal pipeline/tool names into calm, human-readable status lines
so the default UI stays transparent without exposing raw implementation noise.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, Literal, Optional

ProgressScope = Literal["chat", "agent"]
ProgressState = Literal["running", "done", "error"]

PROGRESS_LABELS: Dict[str, str] = {
    "analyze_prompt": "Understanding your request…",
    "analyze_goal": "Understanding your goal…",
    "retrieve_memory": "Checking saved context…",
    "rag_search": "Searching your documents…",
    "rag_research": "Searching your documents…",
    "search_documents": "Searching your documents…",
    "list_dir": "Inspecting workspace structure…",
    "search_code": "Searching project files…",
    "read_file": "Reading project files…",
    "explain_code": "Reading project files…",
    "write_file": "Preparing file changes…",
    "synthesize_response": "Writing summary…",
    "generate_response": "Generating response…",
    "offline_notice": "Offline mode — answering from local knowledge.",
    "completed": "Completed.",
    "cancelled": "Cancelled.",
    "paused": "Paused.",
    "waiting_permission": "Waiting for your approval…",
    "error": "Something went wrong.",
}


def format_progress_label(phase: str, *, state: ProgressState = "running") -> str:
    """Return a calm human-readable status message for any internal phase/tool name."""
    key = (phase or "").strip().lower()
    if state == "done" and key in ("completed", "synthesize_response", "generate_response"):
        return "Completed."
    if state == "error":
        return PROGRESS_LABELS.get(key, "Something went wrong.")
    if key in PROGRESS_LABELS:
        return PROGRESS_LABELS[key]
    return "Working on your request…"


def make_progress_event(
    scope: ProgressScope,
    phase: str,
    *,
    state: ProgressState = "running",
    label: Optional[str] = None,
    detail: Optional[str] = None,
    run_id: Optional[str] = None,
    session_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Build a canonical `progress_event` payload matching shared/ipc_contract.json."""
    resolved_label = label or format_progress_label(phase, state=state)
    payload: Dict[str, Any] = {
        "type": "progress_event",
        "scope": scope,
        "phase": phase,
        "label": resolved_label,
        "state": state,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    if run_id:
        payload["run_id"] = run_id
    if session_id:
        payload["session_id"] = session_id
    if detail:
        payload["detail"] = detail
    return payload


__all__ = [
    "PROGRESS_LABELS",
    "ProgressScope",
    "ProgressState",
    "format_progress_label",
    "make_progress_event",
]
