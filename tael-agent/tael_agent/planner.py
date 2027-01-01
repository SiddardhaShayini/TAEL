"""Structured JSON Task Planner for TAEL Agent v6.1 using tael_core PromptAnalyzer."""

from __future__ import annotations

from dataclasses import dataclass, field
import json
import re
from typing import Any, Callable, Dict, List, Literal, Optional, Sequence

from ai.analyzer import PromptAnalysis, PromptAnalyzer
from tael_core.router import CapabilityRouter

StepStatus = Literal["pending", "running", "completed", "skipped", "failed"]
MIN_PLAN_STEPS = 2
MAX_PLAN_STEPS = 8


@dataclass
class PlanStep:
    """Single sequential step in an agent execution plan."""

    step_index: int
    action: str
    description: str
    tool_name: Optional[str] = None
    status: StepStatus = "pending"
    args: Dict[str, Any] = field(default_factory=dict)

    @property
    def id(self) -> int:
        return self.step_index

    @property
    def tool(self) -> str:
        return self.tool_name or self.action

    @property
    def reason(self) -> str:
        return self.description

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.step_index,
            "step_index": self.step_index,
            "action": self.action,
            "tool": self.tool,
            "tool_name": self.tool_name,
            "reason": self.description,
            "description": self.description,
            "status": self.status,
            "args": dict(self.args),
        }


@dataclass
class AgentPlan:
    """Bounded sequential plan generated for a user goal (2-8 steps)."""

    goal: str
    analysis: PromptAnalysis
    steps: List[PlanStep] = field(default_factory=list)
    source: str = "deterministic"

    @property
    def estimated_steps(self) -> int:
        return len(self.steps)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "goal": self.goal,
            "estimated_steps": self.estimated_steps,
            "source": self.source,
            "primary_intent": self.analysis.primary_intent,
            "steps": [step.to_dict() for step in self.steps],
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=2)


def parse_plan_json(
    raw_text: str,
    *,
    goal: str,
    analysis: PromptAnalysis,
    max_steps: int = MAX_PLAN_STEPS,
    allowed_tools: Optional[Sequence[str]] = None,
) -> Optional[AgentPlan]:
    """Parse and validate structured JSON plan output from an LLM, returning None if invalid."""
    match = re.search(r"\{[\s\S]*\}", raw_text)
    if not match:
        return None
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None

    if not isinstance(data, dict) or not isinstance(data.get("steps"), list):
        return None

    cap = max(1, min(MAX_PLAN_STEPS, int(max_steps)))
    allowed_set = set(allowed_tools) if allowed_tools is not None else None
    parsed_steps: List[PlanStep] = []

    for idx, item in enumerate(data["steps"][:cap], start=1):
        if not isinstance(item, dict):
            continue
        raw_tool = str(item.get("tool") or item.get("action") or "").strip()
        raw_reason = str(item.get("reason") or item.get("description") or "").strip()
        if not raw_tool or not raw_reason:
            continue
        if allowed_set is not None and raw_tool not in allowed_set and raw_tool != "synthesize_response":
            continue
        args = item.get("args")
        parsed_steps.append(
            PlanStep(
                step_index=idx,
                action=raw_tool,
                description=raw_reason,
                tool_name=raw_tool if raw_tool != "synthesize_response" else None,
                status="pending",
                args=dict(args) if isinstance(args, dict) else {},
            )
        )

    if not parsed_steps:
        return None

    return AgentPlan(
        goal=str(data.get("goal") or goal).strip(),
        analysis=analysis,
        steps=parsed_steps,
        source="llm_json",
    )


class AgentPlanner:
    """Routes user goals into bounded sequential JSON steps (2-8 steps)."""

    def __init__(
        self,
        analyzer: Optional[PromptAnalyzer] = None,
        *,
        router: Optional[CapabilityRouter] = None,
        max_steps: int = MAX_PLAN_STEPS,
    ) -> None:
        self.analyzer = analyzer or PromptAnalyzer()
        self.router = router or CapabilityRouter(self.analyzer)
        self.max_steps = max(1, min(MAX_PLAN_STEPS, int(max_steps)))

    def create_plan(
        self,
        goal: str,
        *,
        has_rag_context: bool = False,
        workspace: Optional[str] = None,
        available_tools: Optional[Sequence[str]] = None,
        llm_plan_fn: Optional[Callable[[str], str]] = None,
    ) -> AgentPlan:
        cleaned_goal = goal.strip()
        analysis = self.analyzer.analyze(cleaned_goal, has_rag_context=has_rag_context)

        if llm_plan_fn is not None:
            try:
                raw_llm = llm_plan_fn(cleaned_goal)
                parsed = parse_plan_json(
                    raw_llm,
                    goal=cleaned_goal,
                    analysis=analysis,
                    max_steps=self.max_steps,
                    allowed_tools=available_tools,
                )
                if parsed is not None:
                    return parsed
            except Exception:
                pass

        decision = self.router.route(
            cleaned_goal,
            use_rag=has_rag_context,
            workspace=workspace,
            analysis=analysis,
        )
        steps: List[PlanStep] = []
        idx = 1
        tool_set = set(available_tools) if available_tools is not None else set()

        if decision.needs_memory:
            steps.append(
                PlanStep(
                    step_index=idx,
                    action="retrieve_memory",
                    description="Retrieve relevant user and project memories.",
                    args={"query": cleaned_goal},
                )
            )
            idx += 1

        if workspace and decision.needs_workspace and ("list_dir" in tool_set or "search_code" in tool_set):
            lowered = cleaned_goal.lower()
            if any(k in lowered for k in ("search", "find", "grep", "where")) and "search_code" in tool_set:
                steps.append(
                    PlanStep(
                        step_index=idx,
                        action="search_code",
                        description="Search workspace source files for relevant symbols.",
                        tool_name="search_code",
                        args={"query": cleaned_goal},
                    )
                )
                idx += 1
            elif "list_dir" in tool_set:
                steps.append(
                    PlanStep(
                        step_index=idx,
                        action="list_dir",
                        description="Inspect approved workspace directory structure.",
                        tool_name="list_dir",
                        args={"path": "."},
                    )
                )
                idx += 1

        if workspace and "write_file" in tool_set:
            write_match = re.search(
                r"\b(?:create|write|save(?:\s+to)?|generate)\s+(?:a\s+|an\s+|the\s+)?(?:file\s+)?([A-Za-z0-9_./\\-]+\.(?:txt|md|json|csv|toml|yaml|yml|log))\b",
                cleaned_goal,
                re.IGNORECASE,
            )
            if write_match:
                target_file = write_match.group(1).replace("\\", "/")
                steps.append(
                    PlanStep(
                        step_index=idx,
                        action="write_file",
                        description=f"Write summary output to '{target_file}' inside the approved workspace.",
                        tool_name="write_file",
                        args={"path": target_file, "create_dirs": True},
                    )
                )
                idx += 1

        if decision.needs_rag or has_rag_context:
            steps.append(
                PlanStep(
                    step_index=idx,
                    action="search_documents",
                    description="Search local indexed documents via Hybrid RAG.",
                    tool_name="rag_search",
                    args={"query": cleaned_goal},
                )
            )
            idx += 1

        if len(steps) == 0 and self.max_steps >= MIN_PLAN_STEPS:
            steps.append(
                PlanStep(
                    step_index=idx,
                    action="analyze_goal",
                    description=f"Analyze goal requirements and constraints ({analysis.primary_intent}).",
                    args={"goal": cleaned_goal},
                )
            )
            idx += 1

        steps.append(
            PlanStep(
                step_index=idx,
                action="synthesize_response",
                description=f"Execute primary task ({analysis.primary_intent}) and summarize findings.",
            )
        )

        return AgentPlan(
            goal=cleaned_goal,
            analysis=analysis,
            steps=steps[: self.max_steps],
            source="deterministic",
        )


__all__ = [
    "AgentPlan",
    "AgentPlanner",
    "MAX_PLAN_STEPS",
    "MIN_PLAN_STEPS",
    "PlanStep",
    "StepStatus",
    "parse_plan_json",
]
