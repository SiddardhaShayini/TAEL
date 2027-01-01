"""Sequential TAEL Agent v6.1 execution loop composing tael_core primitives."""

from __future__ import annotations

from dataclasses import dataclass, field
import json
from pathlib import Path
import re
from typing import Any, Callable, Dict, List, Literal, Optional
import uuid

from tael_core.database import DatabaseManager
from tael_core.engine import AIEngine
from tael_core.hardware import HardwareMonitor
from tael_core.memory import MemoryManager
from tael_core.rag import RagPipeline
from tael_core.security import PermissionDecision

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
    record_agent_event,
)
from tael_agent.planner import AgentPlan, AgentPlanner, MAX_PLAN_STEPS, PlanStep
from tael_agent.state import (
    AgentExecutionContext,
    AgentState,
    InvalidStateTransitionError,
)
from tael_agent.tool_runner import AgentToolRunner, ToolResult
from tael_agent.tools import register_builtin_v61_tools
from tael_agent.workspace import WorkspaceSession

InteractivePermissionChoice = Literal["allow_once", "allow_session", "deny"]

_REDACT_RE = re.compile(
    r"(?i)(api[_-]?key|secret|password|token|authorization|bearer)\s*([=:])\s*([^\s,;'\"]+)"
)


def _synthesize_write_content(goal: str, workspace: Optional[str], tool_results: List[ToolResult]) -> str:
    """Build deterministic plain-text summary content from prior tool observations."""
    lines: List[str] = [
        f"TAEL Workspace Summary",
        f"Goal: {goal}",
    ]
    if workspace:
        lines.append(f"Workspace: {workspace}")
    lines.append("")

    wrote_section = False
    for tr in tool_results:
        if not tr.allowed or tr.error:
            continue
        out = tr.output
        if tr.tool_name == "list_dir" and isinstance(out, dict):
            entries = out.get("entries") or []
            lines.append(f"Directory listing ({out.get('path', '.')}) — {len(entries)} item(s):")
            for entry in entries:
                if isinstance(entry, dict):
                    kind = "DIR " if entry.get("is_dir") else "FILE"
                    lines.append(f"- [{kind}] {entry.get('name', '')}")
                else:
                    lines.append(f"- {entry}")
            lines.append("")
            wrote_section = True
        elif tr.tool_name == "search_code" and isinstance(out, dict):
            matches = out.get("matches") or []
            lines.append(f"Search matches ({len(matches)}):")
            for m in matches[:25]:
                if isinstance(m, dict):
                    lines.append(f"- {m.get('path', '')}:{m.get('line', '')} {str(m.get('text', '')).strip()}")
            lines.append("")
            wrote_section = True

    if not wrote_section:
        lines.append("No workspace tool outputs were available for this summary.")
    return "\n".join(lines).rstrip() + "\n"


def _redact_and_truncate(text: Optional[str], max_bytes: int = 4096) -> Optional[str]:
    if text is None:
        return None
    cleaned = _REDACT_RE.sub(r"\1\2[REDACTED]", str(text))
    raw = cleaned.encode("utf-8", errors="replace")
    if len(raw) > max_bytes:
        return raw[:max_bytes].decode("utf-8", errors="ignore") + "…[truncated]"
    return cleaned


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
    workspace_session: Optional[WorkspaceSession] = None
    memories_used: List[str] = field(default_factory=list)
    tool_results: List[ToolResult] = field(default_factory=list)
    prepared_prompt: str = ""
    interactive_permissions: bool = False
    once_allowed_step: Optional[int] = None


class TaelAgent:
    """Composes tael_core Engine, Memory, RAG, HardwareMonitor, PathGuard, and PermissionGate."""

    def __init__(
        self,
        db: DatabaseManager,
        app_config: Optional[Dict[str, Any]] = None,
        *,
        hardware_monitor: Optional[HardwareMonitor] = None,
        max_steps: int = MAX_PLAN_STEPS,
        on_state_change: Optional[Callable[[AgentExecutionContext], None]] = None,
        on_step_event: Optional[Callable[[Dict[str, Any]], None]] = None,
        on_permission_request: Optional[Callable[[Dict[str, Any]], None]] = None,
        register_builtin_tools: bool = True,
    ) -> None:
        self.db = db
        self.engine = AIEngine(app_config, hardware_monitor=hardware_monitor)
        self.memory = MemoryManager(db, self.engine.config)
        self.rag = RagPipeline(db, self.engine.config, hardware_monitor=self.engine.hardware_monitor)
        self._offline_only = bool(self.engine.config.get("app", {}).get("offline_only", True))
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
        self._current_run: Optional[_ActiveRun] = None
        self._session_permissions: Dict[str, Dict[str, str]] = {}
        self._on_state_change = on_state_change
        self._on_step_event = on_step_event
        self._on_permission_request = on_permission_request
        if register_builtin_tools:
            register_builtin_v61_tools(
                self.tools,
                get_guard=lambda: (
                    self._current_run.workspace_session.guard
                    if self._current_run and self._current_run.workspace_session
                    else None
                ),
                rag_pipeline=self.rag,
                on_rag_refs=lambda refs: (
                    self._current_run.context.rag_refs.extend(refs)
                    if self._current_run is not None
                    else None
                ),
            )

    def _emit_state(self, ctx: AgentExecutionContext) -> None:
        if self._on_state_change is not None:
            self._on_state_change(ctx)

    def _emit_step(self, payload: Dict[str, Any]) -> None:
        if self._on_step_event is not None:
            self._on_step_event(payload)

    def _emit_permission_request(self, payload: Dict[str, Any]) -> None:
        if self._on_permission_request is not None:
            self._on_permission_request(payload)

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
        ws_session: Optional[WorkspaceSession] = None
        if workspace is not None and str(workspace).strip():
            ws_session = WorkspaceSession.from_path(workspace)
            normalized_ws = str(ws_session.root)
        else:
            normalized_ws = None

        ctx = AgentExecutionContext(goal=goal.strip(), workspace=normalized_ws)
        ctx.state_machine.transition_to(AgentState.PLANNING, "Generating structured plan")
        record_agent_event(
            self.db,
            AUDIT_PLANNING_STARTED,
            "started",
            run_id=ctx.run_id,
            scope=session_id or ctx.run_id,
            detail=f"goal={ctx.goal[:120]}",
        )
        self._emit_state(ctx)

        try:
            plan = self.planner.create_plan(
                goal,
                has_rag_context=use_rag,
                workspace=normalized_ws,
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
            workspace_session=ws_session,
        )
        self._runs[ctx.run_id] = run
        self._persist_run(run)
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
        record_agent_event(
            self.db,
            AUDIT_PLANNING_STARTED,
            "regenerated",
            run_id=ctx.run_id,
            scope=run.session_id or ctx.run_id,
        )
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
        self._persist_run(run)
        return self.get_run_status(run_id)

    def approve_plan(
        self,
        run_id: str,
        *,
        prompt_callback: Optional[Callable[[str, str, str], PermissionDecision]] = None,
        interactive_permissions: bool = False,
    ) -> AgentRunResult:
        """Approve a WaitingApproval plan and execute steps sequentially (1 tool at a time)."""
        run = self._require_run(run_id)
        ctx = run.context
        run.interactive_permissions = interactive_permissions
        if ctx.state_machine.state == AgentState.WAITING_APPROVAL:
            ctx.state_machine.transition_to(AgentState.RUNNING, "User approved plan")
            record_agent_event(
                self.db,
                AUDIT_PLAN_APPROVED,
                "allow",
                run_id=ctx.run_id,
                scope=run.session_id or ctx.run_id,
                detail=f"steps={len(run.plan.steps)}",
            )
            self._emit_state(ctx)
            self._persist_run(run)
        elif ctx.state_machine.state == AgentState.PAUSED:
            ctx.state_machine.transition_to(AgentState.RUNNING, "Resumed execution")
            self._emit_state(ctx)
            self._persist_run(run)
        else:
            raise InvalidStateTransitionError(ctx.state_machine.state, AgentState.RUNNING)

        return self._execute_sequential(run, prompt_callback=prompt_callback)

    def resolve_permission(
        self,
        run_id: str,
        decision: InteractivePermissionChoice,
        *,
        prompt_callback: Optional[Callable[[str, str, str], PermissionDecision]] = None,
    ) -> AgentRunResult:
        """Resume or halt a run paused at WaitingPermission."""
        run = self._require_run(run_id)
        ctx = run.context
        if ctx.state_machine.state != AgentState.WAITING_PERMISSION or not ctx.pending_permission:
            raise InvalidStateTransitionError(ctx.state_machine.state, AgentState.RUNNING)

        pending = ctx.pending_permission
        tool_name = str(pending["tool_name"])
        scope = str(pending.get("scope") or run.session_id or ctx.run_id)
        step_index = int(pending["step_index"])
        ctx.pending_permission = None

        if decision == "deny":
            record_agent_event(
                self.db,
                AUDIT_PERMISSION_DENIED,
                "deny",
                run_id=ctx.run_id,
                tool_name=tool_name,
                scope=scope,
                detail=f"step={step_index}",
            )
            for step in run.plan.steps:
                if step.step_index == step_index:
                    step.status = "failed"
            ctx.error = f"Permission denied by user for '{tool_name}'."
            ctx.state_machine.transition_to(AgentState.FAILED, ctx.error)
            self._emit_state(ctx)
            self._persist_run(run)
            return AgentRunResult(
                plan=run.plan,
                memories_used=run.memories_used,
                tool_results=run.tool_results,
                prepared_prompt=run.prepared_prompt,
                context=ctx,
                state=AgentState.FAILED,
                error=ctx.error,
            )

        if decision == "allow_session":
            self._session_permissions.setdefault(scope, {})[tool_name] = "allow_session"
        elif decision == "allow_once":
            run.once_allowed_step = step_index

        record_agent_event(
            self.db,
            AUDIT_PERMISSION_GRANTED,
            decision,
            run_id=ctx.run_id,
            tool_name=tool_name,
            scope=scope,
            detail=f"step={step_index}",
        )
        ctx.state_machine.transition_to(AgentState.RUNNING, f"Permission granted ({decision})")
        self._emit_state(ctx)
        self._persist_run(run)
        return self._execute_sequential(run, prompt_callback=prompt_callback)

    def pause_run(self, run_id: str) -> Dict[str, Any]:
        run = self._require_run(run_id)
        ctx = run.context
        ctx.state_machine.transition_to(AgentState.PAUSED, "Paused by user or policy")
        self._emit_state(ctx)
        self._persist_run(run)
        return self.get_run_status(run_id)

    def resume_run(
        self,
        run_id: str,
        *,
        prompt_callback: Optional[Callable[[str, str, str], PermissionDecision]] = None,
    ) -> AgentRunResult:
        run = self._require_run(run_id)
        return self.approve_plan(
            run_id,
            prompt_callback=prompt_callback,
            interactive_permissions=run.interactive_permissions,
        )

    def cancel_run(self, run_id: str) -> Dict[str, Any]:
        run = self._require_run(run_id)
        ctx = run.context
        ctx.cancellation_token.cancel()
        if not ctx.state_machine.is_terminal:
            ctx.state_machine.transition_to(AgentState.CANCELLED, "Cancelled by user")
            record_agent_event(
                self.db,
                AUDIT_AGENT_CANCELLED,
                "cancelled",
                run_id=ctx.run_id,
                scope=run.session_id or ctx.run_id,
            )
            self._emit_state(ctx)
            self._persist_run(run)
        return self.get_run_status(run_id)

    def list_persisted_runs(self, limit: int = 50) -> List[Dict[str, Any]]:
        if not hasattr(self.db, "agent_runs"):
            return []
        return self.db.agent_runs.list_runs(limit=limit)

    def get_persisted_run(self, run_id: str) -> Optional[Dict[str, Any]]:
        if not hasattr(self.db, "agent_runs"):
            return None
        return self.db.agent_runs.get_run(run_id)

    def delete_persisted_run(self, run_id: str) -> bool:
        self._runs.pop(run_id, None)
        if not hasattr(self.db, "agent_runs"):
            return False
        return bool(self.db.agent_runs.delete_run(run_id))

    def _persist_run(self, run: _ActiveRun) -> None:
        if not hasattr(self.db, "agent_runs"):
            return
        ctx = run.context
        self.db.agent_runs.upsert_run(
            ctx.run_id,
            session_id=run.session_id,
            goal=ctx.goal,
            workspace=ctx.workspace,
            state=ctx.state.value,
            plan_json=run.plan.to_json(),
            summary=_redact_and_truncate(ctx.summary, 4096) or "",
            error=_redact_and_truncate(ctx.error, 2048),
        )
        for step in run.plan.steps:
            self._persist_step(ctx.run_id, step)

    def _persist_step(
        self,
        run_id: str,
        step: PlanStep,
        result_summary: Optional[str] = None,
    ) -> None:
        if not hasattr(self.db, "agent_runs"):
            return
        safe_args = _redact_and_truncate(json.dumps(step.args, ensure_ascii=False), 4096) or "{}"
        safe_result = _redact_and_truncate(result_summary, 4096)
        self.db.agent_runs.upsert_step(
            run_id,
            step.step_index,
            action=step.action,
            tool_name=step.tool_name,
            description=step.description,
            status=step.status,
            args_json=safe_args,
            result_summary=safe_result,
        )

    def _hydrate_run(self, run_id: str) -> Optional[_ActiveRun]:
        if not hasattr(self.db, "agent_runs"):
            return None
        row = self.db.agent_runs.get_run(run_id)
        if row is None:
            return None
        try:
            plan_data = json.loads(row.get("plan_json") or "{}")
            analysis = self.engine.analyzer.analyze(str(row["goal"]))
            steps: List[PlanStep] = []
            for s in row.get("steps", []):
                try:
                    parsed_args = json.loads(s.get("args_json") or "{}")
                    if not isinstance(parsed_args, dict):
                        parsed_args = {}
                except json.JSONDecodeError:
                    parsed_args = {}
                steps.append(
                    PlanStep(
                        step_index=int(s["step_index"]),
                        action=str(s["action"]),
                        description=str(s.get("description") or ""),
                        tool_name=s.get("tool_name"),
                        status=s.get("status") or "pending",  # type: ignore[arg-type]
                        args=parsed_args,
                    )
                )
            if not steps and isinstance(plan_data.get("steps"), list):
                for item in plan_data["steps"]:
                    if isinstance(item, dict):
                        steps.append(
                            PlanStep(
                                step_index=int(item.get("step_index") or item.get("id") or (len(steps) + 1)),
                                action=str(item.get("action") or "synthesize_response"),
                                description=str(item.get("description") or item.get("reason") or ""),
                                tool_name=item.get("tool_name"),
                                status=item.get("status") or "pending",  # type: ignore[arg-type]
                                args=dict(item.get("args") or {}),
                            )
                        )
            plan = AgentPlan(
                goal=str(row["goal"]),
                analysis=analysis,
                steps=steps,
                source=str(plan_data.get("source") or "persisted"),
            )
            ws_str = row.get("workspace")
            ws_session: Optional[WorkspaceSession] = None
            if ws_str and Path(str(ws_str)).is_dir():
                ws_session = WorkspaceSession.from_path(str(ws_str))
            ctx = AgentExecutionContext(
                run_id=str(row["id"]),
                goal=str(row["goal"]),
                workspace=str(ws_str) if ws_str else None,
            )
            ctx.completed_steps = [s.step_index for s in steps if s.status == "completed"]
            ctx.summary = str(row.get("summary") or "")
            ctx.error = row.get("error")
            persisted_state = AgentState(str(row["state"]))
            ctx.state_machine._state = persisted_state  # noqa: SLF001
            run = _ActiveRun(
                context=ctx,
                plan=plan,
                use_rag=False,
                session_id=row.get("session_id"),
                workspace_session=ws_session,
            )
            self._runs[ctx.run_id] = run
            return run
        except Exception:
            return None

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
            run = self._hydrate_run(run_id)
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
            if manifest and self._offline_only and (
                manifest.permission == "internet" or manifest.category == "network"
            ):
                return f"Network tool '{tool_name}' is blocked while Offline Mode is ON."
            if manifest and manifest.requires_workspace:
                if (
                    run.workspace_session is None
                    or not ctx.workspace
                    or not Path(ctx.workspace).is_dir()
                ):
                    return f"Workspace required for tool '{tool_name}' is missing or invalid."
        return None

    def _needs_interactive_permission(
        self,
        run: _ActiveRun,
        tool_name: str,
        step_index: int,
        scope: str,
    ) -> bool:
        if run.once_allowed_step == step_index:
            return False
        if self._session_permissions.get(scope, {}).get(tool_name) == "allow_session":
            return False
        manifest = self.tools.get_manifest(tool_name)
        if manifest is None:
            return False
        perm = self.db.tools_permissions.get_latest_permission(tool_name, scope)
        if perm is None and scope != "*":
            perm = self.db.tools_permissions.get_latest_permission(tool_name, "*")
        if perm is not None and perm["decision"] in ("always_allow", "deny"):
            return False
        return manifest.risk_level in ("medium", "high", "critical") or manifest.permission in (
            "file_write",
            "file_read",
        )

    def _execute_sequential(
        self,
        run: _ActiveRun,
        *,
        prompt_callback: Optional[Callable[[str, str, str], PermissionDecision]] = None,
    ) -> AgentRunResult:
        ctx = run.context
        scope = run.session_id or ctx.run_id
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
                    record_agent_event(
                        self.db,
                        AUDIT_AGENT_CANCELLED,
                        "cancelled",
                        run_id=ctx.run_id,
                        scope=scope,
                    )
                    self._emit_state(ctx)
                break
            if pre_issue == "emergency_ram":
                ctx.error = "Paused due to Emergency RAM pressure."
                ctx.state_machine.transition_to(AgentState.PAUSED, ctx.error)
                self._emit_state(ctx)
                self._persist_run(run)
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
                record_agent_event(
                    self.db,
                    AUDIT_PERMISSION_DENIED,
                    "deny",
                    run_id=ctx.run_id,
                    tool_name=step.tool_name,
                    scope=scope,
                    detail=pre_issue,
                )
                ctx.state_machine.transition_to(AgentState.FAILED, pre_issue)
                self._emit_state(ctx)
                self._persist_run(run)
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

            if step.tool_name and self.tools.registry.has_tool(step.tool_name):
                manifest = self.tools.get_manifest(step.tool_name)
                if (
                    run.interactive_permissions
                    and prompt_callback is None
                    and self._needs_interactive_permission(run, step.tool_name, step.step_index, scope)
                ):
                    req_payload = {
                        "request_id": str(uuid.uuid4()),
                        "run_id": ctx.run_id,
                        "step_index": step.step_index,
                        "tool_name": step.tool_name,
                        "permission": manifest.permission if manifest else "file_read",
                        "risk_level": manifest.risk_level if manifest else "medium",
                        "scope": scope,
                        "workspace": ctx.workspace,
                        "reason": step.description,
                        "args": dict(step.args),
                    }
                    ctx.pending_permission = req_payload
                    record_agent_event(
                        self.db,
                        AUDIT_PERMISSION_REQUESTED,
                        "pending",
                        run_id=ctx.run_id,
                        tool_name=step.tool_name,
                        scope=scope,
                        detail=f"step={step.step_index}",
                    )
                    ctx.state_machine.transition_to(
                        AgentState.WAITING_PERMISSION,
                        f"Awaiting permission for '{step.tool_name}'",
                    )
                    self._emit_permission_request(req_payload)
                    self._emit_state(ctx)
                    self._persist_run(run)
                    return AgentRunResult(
                        plan=run.plan,
                        memories_used=run.memories_used,
                        tool_results=run.tool_results,
                        prepared_prompt=run.prepared_prompt,
                        context=ctx,
                        state=AgentState.WAITING_PERMISSION,
                    )

                step.status = "running"
                self._persist_step(ctx.run_id, step)
                self._emit_step({"run_id": ctx.run_id, "step": step.to_dict()})
                record_agent_event(
                    self.db,
                    AUDIT_TOOL_STARTED,
                    "allow",
                    run_id=ctx.run_id,
                    tool_name=step.tool_name,
                    scope=scope,
                    detail=f"step={step.step_index}",
                )

                effective_callback = prompt_callback
                if (
                    effective_callback is None
                    and (
                        run.once_allowed_step == step.step_index
                        or self._session_permissions.get(scope, {}).get(step.tool_name)
                        == "allow_session"
                    )
                ):
                    effective_callback = lambda _t, _s, _r: "allow_once"

                if run.once_allowed_step == step.step_index:
                    run.once_allowed_step = None

                self._current_run = run
                try:
                    effective_args = dict(step.args) if step.args else {"query": ctx.goal}
                    if step.tool_name == "write_file" and not str(effective_args.get("content") or "").strip():
                        effective_args["content"] = _synthesize_write_content(
                            ctx.goal, ctx.workspace, run.tool_results
                        )
                    res = self.tools.run(
                        step.tool_name,
                        effective_args,
                        scope=run.session_id or "*",
                        prompt_callback=effective_callback,
                    )
                finally:
                    self._current_run = None
                run.tool_results.append(res)
                ctx.tool_outputs.append({"tool_name": res.tool_name, **res.to_envelope().to_dict()})
                if not res.allowed:
                    step.status = "failed"
                    ctx.error = res.error
                    record_agent_event(
                        self.db,
                        AUDIT_PERMISSION_DENIED,
                        "deny",
                        run_id=ctx.run_id,
                        tool_name=step.tool_name,
                        scope=scope,
                        detail=res.error,
                    )
                    ctx.state_machine.transition_to(AgentState.FAILED, res.error)
                    self._emit_state(ctx)
                    self._persist_run(run)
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
                    record_agent_event(
                        self.db,
                        AUDIT_TOOL_FAILED,
                        "error",
                        run_id=ctx.run_id,
                        tool_name=step.tool_name,
                        scope=scope,
                        detail=res.error,
                    )
                    ctx.state_machine.transition_to(AgentState.FAILED, res.error)
                    self._emit_state(ctx)
                    self._persist_run(run)
                    return AgentRunResult(
                        plan=run.plan,
                        memories_used=run.memories_used,
                        tool_results=run.tool_results,
                        prepared_prompt=run.prepared_prompt,
                        context=ctx,
                        state=AgentState.FAILED,
                        error=res.error,
                    )
                record_agent_event(
                    self.db,
                    AUDIT_TOOL_FINISHED,
                    "allow",
                    run_id=ctx.run_id,
                    tool_name=step.tool_name,
                    scope=scope,
                    detail=f"duration_ms={res.duration_ms}",
                )
            else:
                step.status = "running"
                self._persist_step(ctx.run_id, step)
                self._emit_step({"run_id": ctx.run_id, "step": step.to_dict()})

            step.status = "completed"
            ctx.completed_steps.append(step.step_index)
            self._persist_step(ctx.run_id, step)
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
            record_agent_event(
                self.db,
                AUDIT_SUMMARY_GENERATED,
                "completed",
                run_id=ctx.run_id,
                scope=scope,
                detail=ctx.summary,
            )
            ctx.state_machine.transition_to(AgentState.COMPLETED, "All steps completed")
            self._emit_state(ctx)
            self._persist_run(run)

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


__all__ = ["AgentRunResult", "InteractivePermissionChoice", "TaelAgent"]
