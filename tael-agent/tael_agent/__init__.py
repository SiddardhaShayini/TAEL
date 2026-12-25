"""TAEL Agent v6 — Autonomous AI Agent Platform built on tael-core."""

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

from tael_agent.agent_loop import AgentRunResult, TaelAgent
from tael_agent.planner import AgentPlan, AgentPlanner, PlanStep
from tael_agent.tool_runner import AgentToolRunner, ToolResult, ToolSpec

__all__ = [
    "AgentPlan",
    "AgentPlanner",
    "AgentRunResult",
    "AgentToolRunner",
    "EXPECTED_CORE_API_VERSION",
    "PlanStep",
    "TaelAgent",
    "ToolResult",
    "ToolSpec",
]
