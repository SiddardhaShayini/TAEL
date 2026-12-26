"""Comprehensive Agent lifecycle audit logging and export helpers (TAEL v6.1 M2)."""

from __future__ import annotations

import csv
import io
import json
from typing import Any, Dict, List, Literal, Optional

from tael_core.database import DatabaseManager

AuditExportFormat = Literal["json", "csv", "markdown"]

# Canonical v6.1 Agent lifecycle audit event names
AUDIT_PLANNING_STARTED = "Planning started"
AUDIT_PLAN_APPROVED = "Plan approved"
AUDIT_PERMISSION_REQUESTED = "Permission requested"
AUDIT_PERMISSION_GRANTED = "Permission granted"
AUDIT_PERMISSION_DENIED = "Permission denied"
AUDIT_TOOL_STARTED = "Tool started"
AUDIT_TOOL_FINISHED = "Tool finished"
AUDIT_TOOL_FAILED = "Tool failed"
AUDIT_AGENT_CANCELLED = "Agent cancelled"
AUDIT_SUMMARY_GENERATED = "Summary generated"


_VALID_AUDIT_DECISIONS = {"allow", "deny", "allow_once", "always_allow"}


def _normalize_audit_decision(decision: str) -> str:
    if decision in _VALID_AUDIT_DECISIONS:
        return decision
    if decision == "allow_session":
        return "always_allow"
    if decision in ("cancelled", "error"):
        return "deny"
    return "allow"


def record_agent_event(
    db: DatabaseManager,
    action: str,
    decision: str,
    *,
    run_id: Optional[str] = None,
    tool_name: Optional[str] = None,
    scope: Optional[str] = None,
    detail: Optional[str] = None,
) -> Dict[str, Any]:
    """Append an Agent lifecycle event to the append-only SQLite audit_log table."""
    normalized = _normalize_audit_decision(decision)
    parts: List[str] = []
    if run_id:
        parts.append(f"run_id={run_id}")
    if normalized != decision:
        parts.append(f"outcome={decision}")
    if detail:
        parts.append(detail)
    full_detail = "; ".join(parts)
    return db.audit_log.record(
        action,
        normalized,
        tool_name=tool_name,
        scope=scope,
        detail=full_detail or None,
    )


def export_audit_log(
    db: DatabaseManager,
    *,
    fmt: AuditExportFormat = "json",
    limit: int = 200,
) -> str:
    """Export recent append-only audit_log entries in JSON, CSV, or Markdown."""
    rows: List[Dict[str, Any]] = db.audit_log.list_recent(limit=max(1, min(1000, int(limit))))
    if fmt == "json":
        return json.dumps({"count": len(rows), "entries": rows}, ensure_ascii=False, indent=2)
    if fmt == "csv":
        buf = io.StringIO()
        fieldnames = ["id", "action", "tool_name", "scope", "decision", "detail", "created_at"]
        writer = csv.DictWriter(buf, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in fieldnames})
        return buf.getvalue()
    if fmt == "markdown":
        lines = [
            "# TAEL Audit Log Export",
            "",
            "| Timestamp | Action | Tool | Decision | Scope | Detail |",
            "|---|---|---|---|---|---|",
        ]
        for row in rows:
            lines.append(
                f"| {row.get('created_at', '')} | {row.get('action', '')} | "
                f"{row.get('tool_name') or '-'} | {row.get('decision', '')} | "
                f"{row.get('scope') or '-'} | {(row.get('detail') or '').replace('|', '/')} |"
            )
        return "\n".join(lines)
    raise ValueError(f"Unsupported audit export format: {fmt!r}")


__all__ = [
    "AUDIT_AGENT_CANCELLED",
    "AUDIT_PERMISSION_DENIED",
    "AUDIT_PERMISSION_GRANTED",
    "AUDIT_PERMISSION_REQUESTED",
    "AUDIT_PLANNING_STARTED",
    "AUDIT_PLAN_APPROVED",
    "AUDIT_SUMMARY_GENERATED",
    "AUDIT_TOOL_FAILED",
    "AUDIT_TOOL_FINISHED",
    "AUDIT_TOOL_STARTED",
    "AuditExportFormat",
    "export_audit_log",
    "record_agent_event",
]
