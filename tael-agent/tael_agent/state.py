"""Explicit Agent State Machine and Shared Execution Context for TAEL v6.1."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
import threading
from typing import Any, Dict, FrozenSet, List, Optional
import uuid


class AgentState(str, Enum):
    """Canonical TAEL v6.1 Agent lifecycle states."""

    IDLE = "Idle"
    PLANNING = "Planning"
    WAITING_APPROVAL = "WaitingApproval"
    RUNNING = "Running"
    WAITING_PERMISSION = "WaitingPermission"
    PAUSED = "Paused"
    COMPLETED = "Completed"
    CANCELLED = "Cancelled"
    FAILED = "Failed"


TERMINAL_STATES: FrozenSet[AgentState] = frozenset(
    {AgentState.COMPLETED, AgentState.CANCELLED, AgentState.FAILED}
)

ALLOWED_TRANSITIONS: Dict[AgentState, FrozenSet[AgentState]] = {
    AgentState.IDLE: frozenset({AgentState.PLANNING, AgentState.CANCELLED, AgentState.FAILED}),
    AgentState.PLANNING: frozenset(
        {AgentState.WAITING_APPROVAL, AgentState.CANCELLED, AgentState.FAILED}
    ),
    AgentState.WAITING_APPROVAL: frozenset(
        {AgentState.PLANNING, AgentState.RUNNING, AgentState.CANCELLED, AgentState.FAILED}
    ),
    AgentState.RUNNING: frozenset(
        {
            AgentState.WAITING_PERMISSION,
            AgentState.PAUSED,
            AgentState.COMPLETED,
            AgentState.CANCELLED,
            AgentState.FAILED,
        }
    ),
    AgentState.WAITING_PERMISSION: frozenset(
        {AgentState.RUNNING, AgentState.PAUSED, AgentState.CANCELLED, AgentState.FAILED}
    ),
    AgentState.PAUSED: frozenset(
        {AgentState.RUNNING, AgentState.CANCELLED, AgentState.FAILED}
    ),
    AgentState.COMPLETED: frozenset(),
    AgentState.CANCELLED: frozenset(),
    AgentState.FAILED: frozenset(),
}


class InvalidStateTransitionError(RuntimeError):
    """Raised when an Agent state transition violates ALLOWED_TRANSITIONS."""

    def __init__(self, current: AgentState, target: AgentState) -> None:
        self.current = current
        self.target = target
        super().__init__(f"Invalid agent state transition: {current.value} -> {target.value}")


class CancellationToken:
    """Thread-safe cancellation token shared across sequential agent steps."""

    def __init__(self) -> None:
        self._event = threading.Event()

    def cancel(self) -> None:
        self._event.set()

    @property
    def is_cancelled(self) -> bool:
        return self._event.is_set()

    def reset(self) -> None:
        self._event.clear()


@dataclass(frozen=True)
class StateTransitionRecord:
    """Audit entry for a single state machine transition."""

    from_state: str
    to_state: str
    reason: str
    timestamp: str


class AgentStateMachine:
    """Deterministic state machine enforcing TAEL v6.1 Agent transitions."""

    def __init__(self, initial: AgentState = AgentState.IDLE) -> None:
        self._state: AgentState = initial
        self._history: List[StateTransitionRecord] = []

    @property
    def state(self) -> AgentState:
        return self._state

    @property
    def is_terminal(self) -> bool:
        return self._state in TERMINAL_STATES

    @property
    def history(self) -> List[StateTransitionRecord]:
        return list(self._history)

    def can_transition(self, target: AgentState) -> bool:
        return target in ALLOWED_TRANSITIONS.get(self._state, frozenset())

    def transition_to(self, target: AgentState, reason: str = "") -> AgentState:
        if not self.can_transition(target):
            raise InvalidStateTransitionError(self._state, target)
        record = StateTransitionRecord(
            from_state=self._state.value,
            to_state=target.value,
            reason=reason,
            timestamp=datetime.now(timezone.utc).isoformat(),
        )
        self._state = target
        self._history.append(record)
        return self._state


@dataclass
class AgentExecutionContext:
    """Shared execution context for a single Agent run."""

    goal: str
    workspace: Optional[str] = None
    run_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    current_step: int = 0
    completed_steps: List[int] = field(default_factory=list)
    tool_outputs: List[Dict[str, Any]] = field(default_factory=list)
    memory_refs: List[str] = field(default_factory=list)
    rag_refs: List[Dict[str, Any]] = field(default_factory=list)
    cancellation_token: CancellationToken = field(default_factory=CancellationToken)
    state_machine: AgentStateMachine = field(default_factory=AgentStateMachine)
    pending_permission: Optional[Dict[str, Any]] = None
    summary: str = ""
    error: Optional[str] = None

    @property
    def state(self) -> AgentState:
        return self._state_value()

    def _state_value(self) -> AgentState:
        return self.state_machine.state

    def to_dict(self) -> Dict[str, Any]:
        return {
            "run_id": self.run_id,
            "goal": self.goal,
            "workspace": self.workspace,
            "state": self.state_machine.state.value,
            "current_step": self.current_step,
            "completed_steps": list(self.completed_steps),
            "tool_outputs": list(self.tool_outputs),
            "memory_refs": list(self.memory_refs),
            "rag_refs": list(self.rag_refs),
            "cancelled": self.cancellation_token.is_cancelled,
            "pending_permission": dict(self.pending_permission) if self.pending_permission else None,
            "summary": self.summary,
            "error": self.error,
            "transitions": [
                {
                    "from": t.from_state,
                    "to": t.to_state,
                    "reason": t.reason,
                    "timestamp": t.timestamp,
                }
                for t in self.state_machine.history
            ],
        }


__all__ = [
    "ALLOWED_TRANSITIONS",
    "AgentExecutionContext",
    "AgentState",
    "AgentStateMachine",
    "CancellationToken",
    "InvalidStateTransitionError",
    "StateTransitionRecord",
    "TERMINAL_STATES",
]
