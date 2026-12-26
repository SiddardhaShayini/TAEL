"""Sequential PermissionGate-enforced Tool Runner for TAEL Agent v6.1."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

from tael_core.database import DatabaseManager
from tael_core.security import PermissionDecision, PermissionGate, RiskLevel

from tael_agent.registry import (
    DEFAULT_MAX_TOOL_OUTPUT_BYTES,
    DEFAULT_TOOL_TIMEOUT_SECONDS,
    ToolManifest,
    ToolRegistry,
    ToolResultEnvelope,
)


@dataclass(frozen=True)
class ToolSpec:
    """Registered agent tool definition (compatible with v6.0 foundation)."""

    name: str
    description: str
    risk_level: RiskLevel
    handler: Callable[[Dict[str, Any]], Any]
    category: str = "general"
    permission: str = "file_read"
    timeout: int = DEFAULT_TOOL_TIMEOUT_SECONDS
    requires_workspace: bool = False
    destructive: bool = False


@dataclass(frozen=True)
class ToolResult:
    """Outcome of a single sequential tool execution."""

    tool_name: str
    allowed: bool
    output: Any = None
    error: str = ""
    success: bool = False
    summary: str = ""
    artifacts: List[str] = field(default_factory=list)
    duration_ms: int = 0

    def to_envelope(self) -> ToolResultEnvelope:
        return ToolResultEnvelope(
            success=self.success and self.allowed and not self.error,
            output=self.output if self.output is not None else "",
            summary=self.summary or (self.error if self.error else f"{self.tool_name} completed"),
            artifacts=list(self.artifacts),
            duration_ms=self.duration_ms,
            error=self.error or None,
        )


class AgentToolRunner:
    """Executes registered tools strictly sequentially behind tael_core PermissionGate."""

    def __init__(
        self,
        db: DatabaseManager,
        *,
        max_output_bytes: int = DEFAULT_MAX_TOOL_OUTPUT_BYTES,
    ) -> None:
        self.db = db
        self.gate = PermissionGate(db)
        self.registry = ToolRegistry(max_output_bytes=max_output_bytes)
        self._tools: Dict[str, ToolSpec] = {}

    def register(self, spec: ToolSpec) -> None:
        manifest = ToolManifest(
            name=spec.name,
            category=spec.category,
            description=spec.description,
            permission=spec.permission,
            risk_level=spec.risk_level,
            timeout=spec.timeout,
            requires_workspace=spec.requires_workspace,
            destructive=spec.destructive,
            enabled=True,
        )
        self.register_manifest(manifest, spec.handler)

    def register_manifest(
        self,
        manifest: ToolManifest,
        handler: Optional[Callable[[Dict[str, Any]], Any]] = None,
    ) -> None:
        self.registry.register(manifest, handler)
        if handler is not None:
            self._tools[manifest.name] = ToolSpec(
                name=manifest.name,
                description=manifest.description,
                risk_level=manifest.risk_level,
                handler=handler,
                category=manifest.category,
                permission=manifest.permission,
                timeout=manifest.timeout,
                requires_workspace=manifest.requires_workspace,
                destructive=manifest.destructive,
            )
        self.db.tools_permissions.register_tool(
            manifest.name, manifest.description, manifest.risk_level, enabled=manifest.enabled
        )

    def list_manifests(self, *, enabled_only: bool = False) -> List[ToolManifest]:
        return self.registry.list_manifests(enabled_only=enabled_only)

    def get_manifest(self, tool_name: str) -> Optional[ToolManifest]:
        return self.registry.get_manifest(tool_name)

    def run(
        self,
        tool_name: str,
        args: Dict[str, Any],
        *,
        scope: str = "*",
        prompt_callback: Optional[Callable[[str, str, str], PermissionDecision]] = None,
    ) -> ToolResult:
        manifest = self.registry.get_manifest(tool_name)
        if manifest is None or self.registry.get_handler(tool_name) is None:
            return ToolResult(
                tool_name=tool_name,
                allowed=False,
                success=False,
                error=f"Unknown tool: {tool_name}",
                summary=f"Unknown tool: {tool_name}",
            )

        if not self.gate.check(tool_name, scope=scope, prompt_callback=prompt_callback):
            err = f"Permission denied for '{tool_name}' (scope='{scope}')."
            return ToolResult(
                tool_name=tool_name,
                allowed=False,
                success=False,
                error=err,
                summary=err,
            )

        envelope = self.registry.execute_envelope(tool_name, args)
        return ToolResult(
            tool_name=tool_name,
            allowed=True,
            output=envelope.output if envelope.success else None,
            error=envelope.error or "",
            success=envelope.success,
            summary=envelope.summary,
            artifacts=list(envelope.artifacts),
            duration_ms=envelope.duration_ms,
        )


__all__ = [
    "AgentToolRunner",
    "ToolManifest",
    "ToolRegistry",
    "ToolResult",
    "ToolResultEnvelope",
    "ToolSpec",
]
