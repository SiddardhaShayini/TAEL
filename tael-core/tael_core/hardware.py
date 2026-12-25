"""Core hardware monitoring, resource budgeter, and degradation policy exports."""

from __future__ import annotations

import tael_core  # noqa: F401

from ai.hardware import (
    BudgetCheckResult,
    DegradationPolicy,
    HardwareMonitor,
    HardwareSnapshot,
    ResourceBudgeter,
    evaluate_degradation,
)

__all__ = [
    "BudgetCheckResult",
    "DegradationPolicy",
    "HardwareMonitor",
    "HardwareSnapshot",
    "ResourceBudgeter",
    "evaluate_degradation",
]
