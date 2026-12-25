"""Task Planner for TAEL Agent v6 using tael_core PromptAnalyzer."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

from ai.analyzer import PromptAnalysis, PromptAnalyzer


@dataclass(frozen=True)
class PlanStep:
    """Single sequential step in an agent execution plan."""

    step_index: int
    action: str
    description: str
    tool_name: Optional[str] = None


@dataclass
class AgentPlan:
    """Bounded sequential plan generated for a user goal."""

    goal: str
    analysis: PromptAnalysis
    steps: List[PlanStep] = field(default_factory=list)


class AgentPlanner:
    """Routes user goals into bounded sequential steps using tael_core PromptAnalyzer."""

    def __init__(self, analyzer: Optional[PromptAnalyzer] = None, *, max_steps: int = 6) -> None:
        self.analyzer = analyzer or PromptAnalyzer()
        self.max_steps = max(1, int(max_steps))

    def create_plan(self, goal: str, *, has_rag_context: bool = False) -> AgentPlan:
        analysis = self.analyzer.analyze(goal, has_rag_context=has_rag_context)
        steps: List[PlanStep] = []
        idx = 1

        if analysis.needs_memory:
            steps.append(
                PlanStep(
                    step_index=idx,
                    action="retrieve_memory",
                    description="Retrieve relevant user/project memories.",
                )
            )
            idx += 1

        if analysis.needs_rag:
            steps.append(
                PlanStep(
                    step_index=idx,
                    action="search_documents",
                    description="Search local indexed documents via Hybrid RAG.",
                    tool_name="rag_search",
                )
            )
            idx += 1

        steps.append(
            PlanStep(
                step_index=idx,
                action="synthesize_response",
                description=f"Execute primary task ({analysis.primary_intent}).",
            )
        )

        return AgentPlan(
            goal=goal.strip(),
            analysis=analysis,
            steps=steps[: self.max_steps],
        )
