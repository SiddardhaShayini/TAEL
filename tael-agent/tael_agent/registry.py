"""Declarative Tool Registry and Standardized Tool Result Envelope for TAEL v6.1."""

from __future__ import annotations

from dataclasses import dataclass, field
import time
from typing import Any, Callable, Dict, List, Optional

from tael_core.security import RiskLevel

DEFAULT_TOOL_TIMEOUT_SECONDS = 15
DEFAULT_MAX_TOOL_OUTPUT_BYTES = 16384


@dataclass(frozen=True)
class ToolManifest:
    """Declarative metadata for a registered TAEL v6.1 Agent tool."""

    name: str
    category: str
    description: str
    permission: str
    risk_level: RiskLevel = "medium"
    timeout: int = DEFAULT_TOOL_TIMEOUT_SECONDS
    requires_workspace: bool = True
    destructive: bool = False
    enabled: bool = True

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "category": self.category,
            "description": self.description,
            "permission": self.permission,
            "risk_level": self.risk_level,
            "timeout": self.timeout,
            "requires_workspace": self.requires_workspace,
            "destructive": self.destructive,
            "enabled": self.enabled,
        }


@dataclass(frozen=True)
class ToolResultEnvelope:
    """Standardized tool execution envelope defined by TAEL v6.1 contracts."""

    success: bool
    output: Any = ""
    summary: str = ""
    artifacts: List[str] = field(default_factory=list)
    duration_ms: int = 0
    error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "success": self.success,
            "output": self.output,
            "summary": self.summary,
            "artifacts": list(self.artifacts),
            "duration_ms": self.duration_ms,
            "error": self.error,
        }


def truncate_output(value: Any, max_bytes: int = DEFAULT_MAX_TOOL_OUTPUT_BYTES) -> Any:
    """Bound string tool output to max_bytes UTF-8 to protect 8 GB RAM and n_ctx."""
    if not isinstance(value, str):
        return value
    raw = value.encode("utf-8", errors="replace")
    if len(raw) <= max_bytes:
        return value
    truncated = raw[:max_bytes].decode("utf-8", errors="ignore")
    return f"{truncated}\n...[truncated at {max_bytes} bytes]"


class ToolRegistry:
    """Stores declarative ToolManifests and enforces v6.1 scope guardrails."""

    def __init__(self, *, max_output_bytes: int = DEFAULT_MAX_TOOL_OUTPUT_BYTES) -> None:
        self._manifests: Dict[str, ToolManifest] = {}
        self._handlers: Dict[str, Callable[[Dict[str, Any]], Any]] = {}
        self.max_output_bytes = max(512, int(max_output_bytes))

    def register(
        self,
        manifest: ToolManifest,
        handler: Optional[Callable[[Dict[str, Any]], Any]] = None,
    ) -> None:
        if manifest.category == "terminal" or manifest.permission == "terminal":
            raise ValueError(
                f"Tool '{manifest.name}' uses terminal execution, which is deferred to v6.2."
            )
        self._manifests[manifest.name] = manifest
        if handler is not None:
            self._handlers[manifest.name] = handler

    def get_manifest(self, name: str) -> Optional[ToolManifest]:
        return self._manifests.get(name)

    def get_handler(self, name: str) -> Optional[Callable[[Dict[str, Any]], Any]]:
        return self._handlers.get(name)

    def has_tool(self, name: str) -> bool:
        return name in self._manifests

    def list_manifests(self, *, enabled_only: bool = False) -> List[ToolManifest]:
        items = list(self._manifests.values())
        if enabled_only:
            return [m for m in items if m.enabled]
        return items

    def execute_envelope(
        self,
        name: str,
        args: Dict[str, Any],
        *,
        summary_builder: Optional[Callable[[Any], str]] = None,
    ) -> ToolResultEnvelope:
        manifest = self._manifests.get(name)
        handler = self._handlers.get(name)
        if manifest is None or handler is None:
            return ToolResultEnvelope(
                success=False,
                output="",
                summary=f"Tool '{name}' is not registered or has no handler.",
                duration_ms=0,
                error=f"Unknown or unbound tool: {name}",
            )
        if not manifest.enabled:
            return ToolResultEnvelope(
                success=False,
                output="",
                summary=f"Tool '{name}' is disabled.",
                duration_ms=0,
                error=f"Tool disabled: {name}",
            )

        started = time.perf_counter()
        try:
            raw_out = handler(args)
            bounded_out = truncate_output(raw_out, self.max_output_bytes)
            elapsed_ms = int((time.perf_counter() - started) * 1000)
            summary = (
                summary_builder(bounded_out)
                if summary_builder is not None
                else f"{name} completed in {elapsed_ms} ms"
            )
            return ToolResultEnvelope(
                success=True,
                output=bounded_out,
                summary=summary,
                artifacts=[],
                duration_ms=elapsed_ms,
                error=None,
            )
        except Exception as exc:
            elapsed_ms = int((time.perf_counter() - started) * 1000)
            return ToolResultEnvelope(
                success=False,
                output="",
                summary=f"{name} failed: {exc}",
                artifacts=[],
                duration_ms=elapsed_ms,
                error=str(exc),
            )


__all__ = [
    "DEFAULT_MAX_TOOL_OUTPUT_BYTES",
    "DEFAULT_TOOL_TIMEOUT_SECONDS",
    "ToolManifest",
    "ToolRegistry",
    "ToolResultEnvelope",
    "truncate_output",
]
