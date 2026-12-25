"""TAEL AI v5 hardware awareness and graceful degradation package."""

from ai.hardware.budgeter import BudgetCheckResult, ResourceBudgeter
from ai.hardware.monitor import (
    DegradationPolicy,
    DegradationTier,
    HardwareMonitor,
    HardwareSnapshot,
    default_psutil_sampler,
    evaluate_degradation,
)

__all__ = [
    "BudgetCheckResult",
    "DegradationPolicy",
    "DegradationTier",
    "HardwareMonitor",
    "HardwareSnapshot",
    "ResourceBudgeter",
    "default_psutil_sampler",
    "evaluate_degradation",
]
