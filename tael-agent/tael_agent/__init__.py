"""TAEL Agent v6.1 — Controlled Sequential AI Agent Platform built on tael-core."""

from __future__ import annotations

from pathlib import Path
import sys

_REPO_ROOT = Path(__file__).resolve().parents[2]
_TAEL_CORE_DIR = _REPO_ROOT / "tael-core"
if _TAEL_CORE_DIR.is_dir() and str(_TAEL_CORE_DIR) not in sys.path:
    sys.path.insert(0, str(_TAEL_CORE_DIR))

import tael_core

EXPECTED_CORE_API_VERSION = "1.0.0"
if tael_core.CORE_API_VERSION != EXPECTED_CORE_API_VERSION:
    raise RuntimeError(
        f"Incompatible tael_core API version: expected {EXPECTED_CORE_API_VERSION}, "
        f"got {tael_core.CORE_API_VERSION}"
    )

from tael_agent.agent_loop import AgentRunResult, InteractivePermissionChoice, TaelAgent
from tael_agent.audit import (
    AUDIT_AGENT_CANCELLED,
    AUDIT_PERMISSION_DENIED,
    AUDIT_PERMISSION_GRANTED,
    AUDIT_PERMISSION_REQUESTED,
    AUDIT_PLANNING_STARTED,
    AUDIT_PLAN_APPROVED,
    AUDIT_SUMMARY_GENERATED,
    AUDIT_TOOL_FAILED,
    AUDIT_TOOL_FINISHED,
    AUDIT_TOOL_STARTED,
    export_audit_log,
    record_agent_event,
)
from tael_agent.planner import (
    AgentPlan,
    AgentPlanner,
    MAX_PLAN_STEPS,
    MIN_PLAN_STEPS,
    PlanStep,
    parse_plan_json,
)
from tael_agent.registry import (
    ToolManifest,
    ToolRegistry,
    ToolResultEnvelope,
)
from tael_agent.state import (
    ALLOWED_TRANSITIONS,
    AgentExecutionContext,
    AgentState,
    AgentStateMachine,
    CancellationToken,
    InvalidStateTransitionError,
    TERMINAL_STATES,
)
from tael_agent.tool_runner import AgentToolRunner, ToolResult, ToolSpec
from tael_agent.workspace import PathGuard, UnsafePathError, WorkspaceSession, validate_workspace_root

__all__ = [
    "ALLOWED_TRANSITIONS",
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
    "AgentExecutionContext",
    "AgentPlan",
    "AgentPlanner",
    "AgentRunResult",
    "AgentState",
    "AgentStateMachine",
    "AgentToolRunner",
    "CancellationToken",
    "EXPECTED_CORE_API_VERSION",
    "InteractivePermissionChoice",
    "InvalidStateTransitionError",
    "MAX_PLAN_STEPS",
    "MIN_PLAN_STEPS",
    "PathGuard",
    "PlanStep",
    "TERMINAL_STATES",
    "TaelAgent",
    "ToolManifest",
    "ToolRegistry",
    "ToolResult",
    "ToolResultEnvelope",
    "ToolSpec",
    "UnsafePathError",
    "WorkspaceSession",
    "export_audit_log",
    "parse_plan_json",
    "record_agent_event",
    "validate_workspace_root",
]
