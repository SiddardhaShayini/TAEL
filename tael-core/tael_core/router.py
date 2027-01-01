"""Unified deterministic CapabilityRouter exported via tael-core."""

from __future__ import annotations

import tael_core  # noqa: F401

from ai.router import CapabilityRouter, ReasoningBudget, RouteMode, RoutingDecision

__all__ = [
    "CapabilityRouter",
    "ReasoningBudget",
    "RouteMode",
    "RoutingDecision",
]
