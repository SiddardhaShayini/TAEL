"""Permission Gate and audit logging foundation for TAEL AI v5 & TAEL Agent v6."""

from __future__ import annotations

from typing import Callable, Dict, Literal, Optional, Tuple

from database.db_manager import DatabaseManager

RiskLevel = Literal["low", "medium", "high", "critical"]
PermissionDecision = Literal["allow_once", "always_allow", "deny"]


class PermissionDeniedError(PermissionError):
    """Raised when an operation is blocked by PermissionGate."""


_BUILTIN_TOOLS: Dict[str, Tuple[str, RiskLevel]] = {
    "document_ingest": ("Ingest and index a local document for RAG", "low"),
    "diagnostics_export": ("Export redacted local diagnostics bundle", "low"),
    "session_export": ("Export chat conversation to Markdown or JSON", "low"),
    "settings_reset": ("Reset application settings to defaults", "medium"),
    "wipe_all_data": ("Delete all local chats, memories, documents, and vectors", "critical"),
}


class PermissionGate:
    """SQLite-backed permission and audit enforcement gate."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db
        self._register_builtins()

    def _register_builtins(self) -> None:
        existing_map = {t["name"]: t for t in self.db.tools_permissions.list_tools()}
        for name, (desc, risk) in _BUILTIN_TOOLS.items():
            existing = existing_map.get(name)
            if existing is None:
                self.db.tools_permissions.register_tool(name, desc, risk, enabled=True)
            elif existing.get("risk_level") != risk or existing.get("description") != desc:
                # Reconcile canonical built-in risk level/description while preserving user enabled flag.
                self.db.tools_permissions.register_tool(
                    name, desc, risk, enabled=bool(existing.get("enabled", 1))
                )

    def set_decision(self, tool_name: str, scope: str, decision: PermissionDecision) -> None:
        self.db.tools_permissions.set_permission(tool_name, scope, decision)
        self.db.audit_log.record(
            "permission_set",
            decision,
            tool_name=tool_name,
            scope=scope,
        )

    def check(
        self,
        tool_name: str,
        scope: str = "*",
        *,
        prompt_callback: Optional[Callable[[str, str, str], PermissionDecision]] = None,
        detail: str = "",
    ) -> bool:
        tools = {t["name"]: t for t in self.db.tools_permissions.list_tools()}
        tool = tools.get(tool_name)
        risk: str = tool["risk_level"] if tool else "high"
        enabled = bool(tool["enabled"]) if tool else True

        if not enabled:
            self.db.audit_log.record(
                "tool_check", "deny", tool_name=tool_name, scope=scope, detail="tool disabled"
            )
            return False

        perm = self.db.tools_permissions.get_latest_permission(tool_name, scope)
        if perm is None and scope != "*":
            perm = self.db.tools_permissions.get_latest_permission(tool_name, "*")

        if perm is not None:
            dec = perm["decision"]
            if dec == "deny":
                self.db.audit_log.record(
                    "tool_check", "deny", tool_name=tool_name, scope=scope, detail=detail
                )
                return False
            if dec == "always_allow":
                self.db.audit_log.record(
                    "tool_check", "always_allow", tool_name=tool_name, scope=scope, detail=detail
                )
                return True

        if risk == "low":
            self.db.audit_log.record(
                "tool_check", "allow", tool_name=tool_name, scope=scope, detail=detail
            )
            return True

        if prompt_callback is not None:
            dec = prompt_callback(tool_name, scope, risk)
            if dec in ("always_allow", "deny"):
                self.db.tools_permissions.set_permission(tool_name, scope, dec)
            self.db.audit_log.record(
                "tool_check", dec, tool_name=tool_name, scope=scope, detail=detail
            )
            return dec in ("allow_once", "always_allow")

        self.db.audit_log.record(
            "tool_check",
            "deny",
            tool_name=tool_name,
            scope=scope,
            detail=f"{risk} risk requires confirmation",
        )
        return False

    def require(
        self,
        tool_name: str,
        scope: str = "*",
        *,
        prompt_callback: Optional[Callable[[str, str, str], PermissionDecision]] = None,
        detail: str = "",
    ) -> None:
        if not self.check(tool_name, scope=scope, prompt_callback=prompt_callback, detail=detail):
            raise PermissionDeniedError(f"Permission denied for '{tool_name}' (scope='{scope}').")
