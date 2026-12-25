"""Sequential PermissionGate-enforced Tool Runner for TAEL Agent v6."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Dict, Optional

from tael_core.database import DatabaseManager
from tael_core.security import PermissionDecision, PermissionGate, RiskLevel


@dataclass(frozen=True)
class ToolSpec:
    """Registered agent tool definition."""

    name: str
    description: str
    risk_level: RiskLevel
    handler: Callable[[Dict[str, Any]], Any]


@dataclass(frozen=True)
class ToolResult:
    """Outcome of a single sequential tool execution."""

    tool_name: str
    allowed: bool
    output: Any = None
    error: str = ""


class AgentToolRunner:
    """Executes registered tools strictly sequentially behind tael_core PermissionGate."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db
        self.gate = PermissionGate(db)
        self._tools: Dict[str, ToolSpec] = {}

    def register(self, spec: ToolSpec) -> None:
        self._tools[spec.name] = spec
        self.db.tools_permissions.register_tool(
            spec.name, spec.description, spec.risk_level, enabled=True
        )

    def run(
        self,
        tool_name: str,
        args: Dict[str, Any],
        *,
        scope: str = "*",
        prompt_callback: Optional[Callable[[str, str, str], PermissionDecision]] = None,
    ) -> ToolResult:
        spec = self._tools.get(tool_name)
        if spec is None:
            return ToolResult(tool_name=tool_name, allowed=False, error=f"Unknown tool: {tool_name}")

        if not self.gate.check(tool_name, scope=scope, prompt_callback=prompt_callback):
            return ToolResult(
                tool_name=tool_name,
                allowed=False,
                error=f"Permission denied for '{tool_name}' (scope='{scope}').",
            )

        try:
            out = spec.handler(args)
            return ToolResult(tool_name=tool_name, allowed=True, output=out)
        except Exception as exc:
            return ToolResult(tool_name=tool_name, allowed=True, error=str(exc))
