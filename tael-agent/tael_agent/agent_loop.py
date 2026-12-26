"""Sequential TAEL Agent v6.1 execution loop composing tael_core primitives."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from tael_core.database import DatabaseManager
from tael_core.engine import AIEngine
from tael_core.hardware import HardwareMonitor
from tael_core.memory import MemoryManager
from tael_core.rag import RagPipeline
from tael_core.security import PermissionDecision

from tael_agent.planner import AgentPlan, AgentPlanner, MAX_PLAN_STEPS
from tael_agent.state import (
    AgentExecutionContext,
    AgentState,
    InvalidStateTransitionError,
)
from tael_agent.tool_runner import AgentToolRunner, ToolResult


@dataclass
class AgentRunResult:
    """Complete trace of a bounded TAEL Agent v6.1 execution."""

    plan: AgentPlan
    memories_used: List[str] = field(default_factory=list)
    tool_results: List[ToolResult] = field(default_factory=list)
    prepared_prompt: str = ""
    context: Optional[AgentExecutionContext] = None
    state: AgentState = AgentState.COMPLETED
    summary: str = ""
    error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "state": self.state.value,
            "plan": self.plan.to_dict(),
            "memories_used": list(self.memories_used),
            "tool_results": [
                {
                    "tool_name": r.tool_name,
                    "allowed": r.allowed,
                    **r.to_envelope().to_dict(),
                }
                for r in self.tool_results
            ],
            "prepared_prompt": self.prepared_prompt,
            "summary": self.summary,
            "error": self.error,
            "context": self.context.to_dict() if self.context else None,
        }


@dataclass
class _ActiveRun:
    context: AgentExecutionContext
    plan: AgentPlan
    use_rag: bool
    session_id: Optional[str]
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
        max_steps: int = MAX_PLAN_STEPS,
        on_state_change: Optional[Callable[[AgentExecutionContext], None]] = None,
        on_step_event: Optional[Callable[[Dict[str, Any]], None]] = None,
    ) -> None:
        self.db = db
        self.engine = AIEngine(app_config, hardware_monitor=hardware_monitor)
        self.memory = MemoryManager(db, self.engine.config)
        self.rag = RagPipeline(db, self.engine.config, hardware_monitor=self.engine.hardware_monitor)
        agent_cfg = self.engine.config.get("agent", {})
        configured_steps = int(agent_cfg.get("max_steps", max_steps))
        capped_steps = max(1, min(MAX_PLAN_STEPS, configured_steps))
        self.planner = AgentPlanner(self.engine.analyzer, max_steps=capped_steps)
        max_output = int(
            agent_cfg.get(
                "max_tool_output_bytes",
                self.engine.config.get("security", {}).get("max_tool_output_bytes", 16384),
            )
        )
        self.tools = AgentToolRunner(db, max_output_bytes=max_output)
        self._runs: Dict[str, _ActiveRun] = {}
        self._on_state_change = on_state_change
        self._on_step_event = on_step_event

    def _emit_state(self, ctx: AgentExecutionContext) -> None:
        if self._on_state_change is not None:
            self._on_state_change(ctx)

    def _emit_step(self, payload: Dict[str, Any]) -> None:
        if self._on_step_event is not None:
            self._on_step_event(payload)

    def _available_tool_names(self) -> List[str]:
        return [m.name for m in self.tools.list_manifests(enabled_only=True)]

    def start_plan(
        self,
        goal: str,
        *,
        workspace: Optional[str] = None,
        use_rag: bool = False,
        session_id: Optional[str] = None,
        llm_plan_fn: Optional[Callable[[str], str]] = None,
    ) -> Dict[str, Any]:
        """Create a structured plan and transition Idle -> Planning -> WaitingApproval."""
        ctx = AgentExecutionContext(goal=goal.strip(), workspace=workspace)
        ctx.state_machine.transition_to(AgentState.PLANNING, "Generating structured plan")
        self._emit_state(ctx)

        try:
            plan = self.planner.create_plan(
                goal,
                has_rag_context=use_rag,
                workspace=workspace,
                available_tools=self._available_tool_names(),
                llm_plan_fn=llm_plan_fn,
            )
        except Exception as exc:
            ctx.error = str(exc)
            ctx.state_machine.transition_to(AgentState.FAILED, f"Planning failed: {exc}")
            self._emit_state(ctx)
            raise

        ctx.state_machine.transition_to(AgentState.WAITING_APPROVAL, "Plan ready for user approval")
        self._emit_state(ctx)

        run = _ActiveRun(
            context=ctx,
            plan=plan,
            use_rag=use_rag,
            session_id=session_id,
        )
        self._runs[ctx.run_id] = run
        return self.get_run_status(ctx.run_id)

    def regenerate_plan(
        self,
        run_id: str,
        *,
        llm_plan_fn: Optional[Callable[[str], str]] = None,
    ) -> Dict[str, Any]:
        """Regenerate plan while in WaitingApproval."""
        run = self._require_run(run_id)
        ctx = run.context
        if ctx.state_machine.state != AgentState.WAITING_APPROVAL:
            raise InvalidStateTransitionError(ctx.state_machine.state, AgentState.PLANNING)

        ctx.state_machine.transition_to(AgentState.PLANNING, "Regenerating plan")
        self._emit_state(ctx)
        run.plan = self.planner.create_plan(
            ctx.goal,
            has_rag_context=run.use_rag,
            workspace=ctx.workspace,
            available_tools=self._available_tool_names(),
            llm_plan_fn=llm_plan_fn,
        )
        ctx.state_machine.transition_to(AgentState.WAITING_APPROVAL, "Regenerated plan ready")
        self._emit_state(ctx)
        return self.get_run_status(run_id)

    def approve_plan(
        self,
        run_id: str,
        *,
        prompt_callback: Optional[Callable[[str, str, str], PermissionDecision]] = None,
    ) -> AgentRunResult:
        """Approve a WaitingApproval plan and execute steps sequentially (1 tool at a time)."""
        run = self._require_run(run_id)
        ctx = run.context
        if ctx.state_machine.state == AgentState.WAITING_APPROVAL:
            ctx.state_machine.transition_to(AgentState.RUNNING, "User approved plan")
            self._emit_state(ctx)
        elif ctx.state_machine.state == AgentState.PAUSED:
            ctx.state_machine.transition_to(AgentState.RUNNING, "Resumed execution")
            self._emit_state(ctx)
        else:
            raise InvalidStateTransitionError(ctx.state_machine.state, AgentState.RUNNING)

        return self._execute_sequential(run, prompt_callback=prompt_callback)

    def pause_run(self, run_id: str) -> Dict[str, Any]:
        run = self._require_run(run_id)
        ctx = run.context
        ctx.state_machine.transition_to(AgentState.PAUSED, "Paused by user or policy")
        self._emit_state(ctx)
        return self.get_run_status(run_id)

    def resume_run(
        self,
        run_id: str,
        *,
        prompt_callback: Optional[Callable[[str, str, str], PermissionDecision]] = None,
    ) -> AgentRunResult:
        return self.approve_plan(run_id, prompt_callback=prompt_callback)

    def cancel_run(self, run_id: str) -> Dict[str, Any]:
        run = self._require_run(run_id)
        ctx = run.context
        ctx.cancellation_token.cancel()
        if not ctx.state_machine.is_terminal:
            ctx.state_machine.transition_to(AgentState.CANCELLED, "Cancelled by user")
            self._emit_state(ctx)
        return self.get_run_status(run_id)

    def get_run_status(self, run_id: str) -> Dict[str, Any]:
        run = self._require_run(run_id)
        return {
            "run_id": run.context.run_id,
            "state": run.context.state.value,
            "plan": run.plan.to_dict(),
            "context": run.context.to_dict(),
            "memories_used": list(run.memories_used),
            "tool_results": [
                {
                    "tool_name": r.tool_name,
                    "allowed": r.allowed,
                    **r.to_envelope().to_dict(),
                }
                for r in run.tool_results
            ],
            "prepared_prompt": run.prepared_prompt,
        }

    def list_tools(self) -> List[Dict[str, Any]]:
        return [m.to_dict() for m in self.tools.list_manifests(enabled_only=False)]

    def _require_run(self, run_id: str) -> _ActiveRun:
        run = self._runs.get(run_id)
        if run is None:
            raise KeyError(f"Unknown agent run_id: {run_id}")
        return run

    def _pre_step_check(self, run: _ActiveRun, tool_name: Optional[str]) -> Optional[str]:
        ctx = run.context
        if ctx.cancellation_token.is_cancelled:
            return "cancelled"

        hw_tier = self.engine.hardware_monitor.current_policy().tier
        if hw_tier == "emergency":
            return "emergency_ram"

        if tool_name:
            manifest = self.tools.get_manifest(tool_name)
            if manifest and manifest.requires_workspace:
                if not ctx.workspace or not Path(ctx.workspace).exists():
                    return f"Workspace required for tool '{tool_name}' is missing or invalid."
        return None

    def _execute_sequential(
        self,
        run: _ActiveRun,
        *,
        prompt_callback: Optional[Callable[[str, str, str], PermissionDecision]] = None,
    ) -> AgentRunResult:
        ctx = run.context
        if run.plan.analysis.needs_memory and not run.memories_used:
            run.memories_used = self.memory.retrieve_relevant_memories(ctx.goal)
            ctx.memory_refs = list(run.memories_used)

        for step in run.plan.steps:
            if step.step_index in ctx.completed_steps:
                continue

            if ctx.state_machine.state == AgentState.PAUSED:
                return AgentRunResult(
                    plan=run.plan,
                    memories_used=run.memories_used,
                    tool_results=run.tool_results,
                    prepared_prompt=run.prepared_prompt,
                    context=ctx,
                    state=AgentState.PAUSED,
                    summary=ctx.summary,
                    error=ctx.error,
                )

            pre_issue = self._pre_step_check(run, step.tool_name)
            if pre_issue == "cancelled":
                step.status = "skipped"
                if not ctx.state_machine.is_terminal:
                    ctx.state_machine.transition_to(AgentState.CANCELLED, "Cancelled before step")
                    self._emit_state(ctx)
                break
            if pre_issue == "emergency_ram":
                ctx.error = "Paused due to Emergency RAM pressure."
                ctx.state_machine.transition_to(AgentState.PAUSED, ctx.error)
                self._emit_state(ctx)
                return AgentRunResult(
                    plan=run.plan,
                    memories_used=run.memories_used,
                    tool_results=run.tool_results,
                    prepared_prompt=run.prepared_prompt,
                    context=ctx,
                    state=AgentState.PAUSED,
                    error=ctx.error,
                )
            if pre_issue is not None:
                step.status = "failed"
                ctx.error = pre_issue
                ctx.state_machine.transition_to(AgentState.FAILED, pre_issue)
                self._emit_state(ctx)
                return AgentRunResult(
                    plan=run.plan,
                    memories_used=run.memories_used,
                    tool_results=run.tool_results,
                    prepared_prompt=run.prepared_prompt,
                    context=ctx,
                    state=AgentState.FAILED,
                    error=pre_issue,
                )

            ctx.current_step = step.step_index
            step.status = "running"
            self._emit_step({"run_id": ctx.run_id, "step": step.to_dict()})

            if step.tool_name and self.tools.registry.has_tool(step.tool_name):
                res = self.tools.run(
                    step.tool_name,
                    step.args or {"query": ctx.goal},
                    scope=run.session_id or "*",
                    prompt_callback=prompt_callback,
                )
                run.tool_results.append(res)
                ctx.tool_outputs.append({"tool_name": res.tool_name, **res.to_envelope().to_dict()})
                if not res.allowed:
                    step.status = "failed"
                    ctx.error = res.error
                    ctx.state_machine.transition_to(AgentState.FAILED, res.error)
                    self._emit_state(ctx)
                    return AgentRunResult(
                        plan=run.plan,
                        memories_used=run.memories_used,
                        tool_results=run.tool_results,
                        prepared_prompt=run.prepared_prompt,
                        context=ctx,
                        state=AgentState.FAILED,
                        error=res.error,
                    )
                if res.error:
                    step.status = "failed"
                    ctx.error = res.error
                    ctx.state_machine.transition_to(AgentState.FAILED, res.error)
                    self._emit_state(ctx)
                    return AgentRunResult(
                        plan=run.plan,
                        memories_used=run.memories_used,
                        tool_results=run.tool_results,
                        prepared_prompt=run.prepared_prompt,
                        context=ctx,
                        state=AgentState.FAILED,
                        error=res.error,
                    )

            step.status = "completed"
            ctx.completed_steps.append(step.step_index)
            self._emit_step({"run_id": ctx.run_id, "step": step.to_dict()})

        if ctx.state_machine.state == AgentState.RUNNING:
            prepared = self.engine.prepare_prompt(
                ctx.goal,
                memories=run.memories_used,
                rag_pipeline=self.rag if run.use_rag else None,
                use_rag=run.use_rag,
                session_id=run.session_id,
            )
            run.prepared_prompt = prepared.context.rendered_prompt
            ctx.summary = (
                f"Completed {len(ctx.completed_steps)}/{len(run.plan.steps)} steps "
                f"for goal '{ctx.goal}'."
            )
            ctx.state_machine.transition_to(AgentState.COMPLETED, "All steps completed")
            self._emit_state(ctx)

        return AgentRunResult(
            plan=run.plan,
            memories_used=run.memories_used,
            tool_results=run.tool_results,
            prepared_prompt=run.prepared_prompt,
            context=ctx,
            state=ctx.state,
            summary=ctx.summary,
            error=ctx.error,
        )

    def run_goal(
        self,
        goal: str,
        *,
        workspace: Optional[str] = None,
        session_id: Optional[str] = None,
        use_rag: bool = False,
        prompt_callback: Optional[Callable[[str, str, str], PermissionDecision]] = None,
    ) -> AgentRunResult:
        """Plan and execute a goal sequentially within 8 GB hardware & permission bounds."""
        started = self.start_plan(
            goal,
            workspace=workspace,
            use_rag=use_rag,
            session_id=session_id,
        )
        return self.approve_plan(started["run_id"], prompt_callback=prompt_callback)


__all__ = ["AgentRunResult", "TaelAgent"]
