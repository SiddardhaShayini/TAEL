# `tael-agent/` — TAEL v6.1 Controlled Sequential Agent

`tael-agent` implements the workspace-scoped, sequential AI Agent engine built on top of `tael-core` (`tael-core/`) and `shared/` contracts.

## Core Modules (v6.1 Milestone 1)
- `tael_agent/state.py`: Explicit Agent state machine (`Idle` → `Planning` → `WaitingApproval` → `Running` → `WaitingPermission` → `Paused` → `Completed` / `Cancelled` / `Failed`), `CancellationToken`, and `AgentExecutionContext`.
- `tael_agent/planner.py`: Structured JSON planner (`2–8` steps) with `PromptAnalyzer` routing and LLM JSON validation/fallback.
- `tael_agent/registry.py`: Declarative `ToolManifest` registry, `ToolResultEnvelope`, bounded output truncation (`16384` bytes), and v6.1 terminal-execution guardrail.
- `tael_agent/tool_runner.py`: Sequential `PermissionGate`-enforced `AgentToolRunner`.
- `tael_agent/agent_loop.py`: Sequential `TaelAgent` execution loop (`start_plan`, `regenerate_plan`, `approve_plan`, `resolve_permission`, `pause_run`, `resume_run`, `cancel_run`, `get_run_status`).
- `tael_agent/workspace.py`: `WorkspaceSession` & `PathGuard` root enforcement (v6.1 Milestone 2).
- `tael_agent/audit.py`: Comprehensive lifecycle `audit_log` recording and JSON/CSV/Markdown export (v6.1 Milestone 2).
- `tael_agent/tools/`: Built-in `PathGuard`-enforced coding tools (`read_file`, `write_file`, `list_dir`, `search_code`, `explain_code`) and Local RAG research tool (`rag_research`) (v6.1 Milestone 3).
