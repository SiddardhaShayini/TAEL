"""Sequential TAEL Agent v6 execution loop composing tael_core primitives."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

from tael_core.database import DatabaseManager
from tael_core.engine import AIEngine
from tael_core.hardware import HardwareMonitor
from tael_core.memory import MemoryManager
from tael_core.rag import RagPipeline
from tael_core.security import PermissionDecision

from tael_agent.planner import AgentPlan, AgentPlanner
from tael_agent.tool_runner import AgentToolRunner, ToolResult


@dataclass
class AgentRunResult:
    """Complete trace of a bounded TAEL Agent v6 execution."""

    plan: AgentPlan
    memories_used: List[str] = field(default_factory=list)
    tool_results: List[ToolResult] = field(default_factory=list)
    prepared_prompt: str = ""


class TaelAgent:
    """Composes tael_core Engine, Memory, RAG, HardwareMonitor, and PermissionGate."""

    def __init__(
        self,
        db: DatabaseManager,
        app_config: Optional[Dict[str, Any]] = None,
        *,
        hardware_monitor: Optional[HardwareMonitor] = None,
        max_steps: int = 6,
    ) -> None:
        self.db = db
        self.engine = AIEngine(app_config, hardware_monitor=hardware_monitor)
        self.memory = MemoryManager(db, self.engine.config)
        self.rag = RagPipeline(db, self.engine.config, hardware_monitor=self.engine.hardware_monitor)
        self.planner = AgentPlanner(self.engine.analyzer, max_steps=max_steps)
        self.tools = AgentToolRunner(db)

    def run_goal(
        self,
        goal: str,
        *,
        session_id: Optional[str] = None,
        use_rag: bool = False,
        prompt_callback: Optional[Callable[[str, str, str], PermissionDecision]] = None,
    ) -> AgentRunResult:
        """Plan and prepare a goal sequentially within 8 GB hardware & permission bounds."""
        plan = self.planner.create_plan(goal, has_rag_context=use_rag)
        memories = self.memory.retrieve_relevant_memories(goal) if plan.analysis.needs_memory else []

        tool_results: List[ToolResult] = []
        for step in plan.steps:
            if step.tool_name and step.tool_name in self.tools._tools:
                res = self.tools.run(
                    step.tool_name,
                    {"query": goal},
                    scope=session_id or "*",
                    prompt_callback=prompt_callback,
                )
                tool_results.append(res)

        prepared = self.engine.prepare_prompt(
            goal,
            memories=memories,
            rag_pipeline=self.rag if use_rag else None,
            use_rag=use_rag,
            session_id=session_id,
        )
        return AgentRunResult(
            plan=plan,
            memories_used=memories,
            tool_results=tool_results,
            prepared_prompt=prepared.context.rendered_prompt,
        )
